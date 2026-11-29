import importlib.metadata as metadata
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from backend.pelab.explanation import tree_values
from backend.pelab.prediction import scores_and_margins
from backend.pelab.schema import reduced_hash
from backend.pelab.util import file_hash, now, write_json
from .metrics import choose_threshold, evaluate_binary
from .splits import validate_splits

PRODUCER = "pe-insight-lab/research-v1"


def new_run(data_dir, kind, dataset, model_id=None):
    run_id = kind + "-" + time.strftime("%Y%m%d-%H%M%S", time.gmtime()) + "-" + uuid.uuid4().hex[:8]
    directory = Path(data_dir) / "experiments" / run_id
    directory.mkdir(parents=True, exist_ok=False)
    run = {"producer": PRODUCER, "run_id": run_id, "kind": kind, "dataset": dataset, "model_id": model_id, "created_at": now(), "status": "running"}
    write_json(directory / "result.json", run)
    return directory, run


def binary_context(algorithm):
    return SimpleNamespace(algorithm=algorithm, class_order=[0, 1], malware_class=1)


def balanced_weights(y):
    counts = np.bincount(np.asarray(y, dtype=int), minlength=2)
    if counts.min() == 0:
        raise ValueError("Fold huấn luyện thiếu một lớp.")
    return {i: float(len(y) / (2 * counts[i])) for i in (0, 1)}


def fit_model(algorithm, params, X, y, config, validation=None):
    weights = balanced_weights(y)
    if algorithm == "lightgbm":
        import lightgbm as lgb
        model = lgb.LGBMClassifier(**params, objective="binary", random_state=config["seed"], n_jobs=config["threads"],
                                  class_weight=weights, verbosity=-1, deterministic=True, force_col_wise=True)
        kwargs = {}
        if validation is not None:
            kwargs = {"eval_set": [validation], "eval_metric": "auc", "callbacks": [lgb.early_stopping(config["early_stopping_rounds"], verbose=False)]}
        model.fit(X, y, **kwargs)
        if list(model.classes_) != [0, 1]:
            raise ValueError("Class mapping LightGBM không đúng.")
        rounds = int(model.best_iteration_ or params["n_estimators"])
        return model.booster_, rounds
    if algorithm == "catboost":
        from catboost import CatBoostClassifier
        model = CatBoostClassifier(**params, loss_function="Logloss", eval_metric="AUC", random_seed=config["seed"],
                                   thread_count=config["threads"], class_weights=[weights[0], weights[1]],
                                   task_type="CPU", allow_writing_files=False, verbose=False)
        if validation is None:
            model.fit(X, y)
        else:
            model.fit(X, y, eval_set=validation, early_stopping_rounds=config["early_stopping_rounds"], use_best_model=True)
        if list(model.classes_) != [0, 1]:
            raise ValueError("Class mapping CatBoost không đúng.")
        return model, int(model.tree_count_)
    raise ValueError("Thuật toán phải là lightgbm hoặc catboost.")


def suggest(trial, algorithm):
    if algorithm == "lightgbm":
        depth = trial.suggest_int("max_depth", 3, 10)
        return {"learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
                "n_estimators": trial.suggest_int("n_estimators", 300, 1500, step=100), "max_depth": depth,
                "num_leaves": trial.suggest_int("num_leaves", 8, 128),
                "min_child_samples": trial.suggest_int("min_child_samples", 10, 80),
                "reg_alpha": trial.suggest_float("reg_alpha", 1e-4, 10, log=True),
                "reg_lambda": trial.suggest_float("reg_lambda", 1e-4, 10, log=True),
                "colsample_bytree": trial.suggest_float("colsample_bytree", 0.7, 1.0)}
    return {"learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
            "iterations": trial.suggest_int("iterations", 300, 1200, step=100),
            "depth": trial.suggest_int("depth", 4, 8),
            "l2_leaf_reg": trial.suggest_float("l2_leaf_reg", 0.1, 30, log=True),
            "random_strength": trial.suggest_float("random_strength", 0.0, 2.0),
            "bagging_temperature": trial.suggest_float("bagging_temperature", 0.0, 2.0), "bootstrap_type": "Bayesian"}


def shap_pearson_indices(X, y, algorithm, params, config, target):
    """Học selection chỉ từ tập train được truyền vào, không nhận validation/holdout."""
    model, _ = fit_model(algorithm, params, X, y, config)
    rng = np.random.default_rng(config["seed"])
    rows = np.sort(rng.choice(len(X), min(len(X), config["selection_shap_samples"]), replace=False))
    phi, _, _ = tree_values(model, binary_context(algorithm), X[rows])
    importance = np.mean(np.abs(phi), axis=0)
    rank = np.argsort(-importance, kind="stable")
    deviation = np.std(X.astype(np.float64), axis=0)
    eligible = np.isfinite(deviation) & (deviation > 1e-12)
    selected = []
    for j in rank:
        j = int(j)
        if not eligible[j]:
            continue
        if selected:
            a = X[:, j].astype(np.float64)
            B = X[:, selected].astype(np.float64)
            correlation = ((a - a.mean())[:, None] * (B - B.mean(axis=0))).mean(axis=0) / (deviation[j] * deviation[selected])
            if not np.isfinite(correlation).all() or np.any(np.abs(correlation) >= config["pearson_threshold"]):
                continue
        selected.append(j)
        if len(selected) >= target:
            break
    if not selected:
        raise ValueError("Không còn đặc trưng sau khi loại cột hằng/tương quan không xác định.")
    return selected, {"requested": target, "retained": len(selected), "constant_or_undefined": int((~eligible).sum()),
                      "pearson_threshold": config["pearson_threshold"], "shap_samples": len(rows),
                      "sampling": "seeded uniform without replacement from corresponding training partition",
                      "order": "descending mean absolute training SHAP; greedy abs Pearson pruning"}


def cross_validate(X, y, hashes, meta, split, algorithm, params, config, fixed_indices=None, retained_fraction=None):
    train, _, folds = validate_splits(split, hashes, meta)
    oof = np.full(len(y), np.nan, dtype=float)
    fold_records, rounds = [], []
    for number, (fit_rows, val_rows) in enumerate(folds, 1):
        if np.unique(y[fit_rows]).size != 2 or np.unique(y[val_rows]).size != 2:
            raise ValueError("Fold thiếu một lớp; giảm số fold hoặc bổ sung dữ liệu.")
        selected = fixed_indices
        selection_info = None
        if retained_fraction is not None:
            selected, selection_info = shap_pearson_indices(X[fit_rows], y[fit_rows], algorithm, params, config,
                                                          max(1, int(round(X.shape[1] * retained_fraction))))
        if selected is None:
            selected = list(range(X.shape[1]))
        # Chỉ hai tập con train/validation trong fold được truyền vào fit.
        model, best_round = fit_model(algorithm, params, X[fit_rows][:, selected], y[fit_rows], config,
                                     (X[val_rows][:, selected], y[val_rows]))
        scores, _ = scores_and_margins(model, binary_context(algorithm), X[val_rows][:, selected])
        oof[val_rows] = scores
        measured = evaluate_binary(y[val_rows], scores, 0.5)
        fold_records.append({"fold": number, "fit_n": len(fit_rows), "validation_n": len(val_rows), "best_round": best_round,
                             "class_weights_from_fold_train": balanced_weights(y[fit_rows]), "metrics_at_0_5": measured["metrics"],
                             "selected_indices": selected if retained_fraction is not None else fixed_indices, "selection": selection_info})
        rounds.append(best_round)
    if not np.isfinite(oof[train]).all():
        raise ValueError("OOF chưa phủ toàn bộ tập train.")
    return oof[train], fold_records, rounds, train


def train_run(X, y, hashes, meta, split, schema, algorithm, config, model_dir, data_dir,
              variant="full", fixed_params=None, fixed_indices=None, retained_fraction=None, parent_run=None):
    if meta["role"] != "DikeDataset":
        raise ValueError("Không dùng EMBER2024 để fit/tối ưu/chọn ngưỡng.")
    train, holdout, _ = validate_splits(split, hashes, meta)
    if config["seed"] != split["seed"] or config["folds"] != split["folds_n"]:
        raise ValueError("Seed/folds config phải giữ nguyên với split manifest.")
    if config["label_policy"] != meta["provenance"]["label_policy"]:
        raise ValueError("Label policy khác dataset đã trích xuất; audit/extract lại nếu đổi chính sách nhãn.")
    directory, run = new_run(data_dir, "training", "DikeDataset OOF validation")
    run.update(algorithm=algorithm, variant=variant, source_run_id=parent_run,
               config=config, split_manifest_hash=split["manifest_hash"], schema_hash=schema["schema_hash"],
               budget_policy="fixed hyperparameters" if fixed_params else "TPE optimization per variant")
    write_json(directory / "result.json", run)
    started = time.perf_counter()
    try:
        if fixed_params is None:
            import optuna
            sampler = optuna.samplers.TPESampler(seed=config["seed"], n_startup_trials=10, multivariate=True)
            storage = "sqlite:///" + (directory / "study.sqlite3").resolve().as_posix()
            study = optuna.create_study(direction="maximize", sampler=sampler, study_name=run["run_id"], storage=storage)
            def objective(trial):
                params = suggest(trial, algorithm)
                scores, folds, _, rows = cross_validate(X, y, hashes, meta, split, algorithm, params, config, fixed_indices, retained_fraction)
                trial.set_user_attr("folds", folds)
                return float(np.mean([f["metrics_at_0_5"]["roc_auc"] for f in folds]))
            study.optimize(objective, n_trials=config["trials"], n_jobs=1)
            # CatBoost bootstrap_type là hằng cấu hình, không có trong best_params.
            params = dict(study.best_params)
            if algorithm == "catboost":
                params["bootstrap_type"] = "Bayesian"
            run["optimization"] = {"sampler": "Optuna TPESampler (Tree-structured Parzen Estimator)", "objective": "mean fold ROC-AUC",
                                   "trials": len(study.trials), "best_value": study.best_value,
                                   "trials_artifact": "study.sqlite3", "sampler_seed": config["seed"]}
            write_json(directory / "trials.json", [{"number": t.number, "value": t.value, "state": t.state.name, "params": t.params,
                        "folds": t.user_attrs.get("folds"), "duration_seconds": t.duration.total_seconds() if t.duration else None} for t in study.trials])
        else:
            params = dict(fixed_params)
            run["optimization"] = {"sampler": None, "trials": 0, "policy": "fixed inherited hyperparameters; retrained from scratch"}
        oof, folds, rounds, train = cross_validate(X, y, hashes, meta, split, algorithm, params, config, fixed_indices, retained_fraction)
        threshold = choose_threshold(y[train], oof)
        validation = evaluate_binary(y[train], oof, threshold)
        validation.update(source="DikeDataset OOF validation", fold_scores=folds,
                          note="OOF được dùng chọn siêu tham số/ngưỡng; đây không phải ước lượng kiểm thử độc lập.")
        selected = fixed_indices
        selection = None
        if retained_fraction is not None:
            selected, selection = shap_pearson_indices(X[train], y[train], algorithm, params, config, max(1, int(round(X.shape[1] * retained_fraction))))
            selection.update(fit_partition="entire Dike training 80%, excluding holdout", frozen_before_testing=True,
                             fraction_requested=retained_fraction)
        final_params = dict(params)
        final_params["n_estimators" if algorithm == "lightgbm" else "iterations"] = max(1, int(np.median(rounds)))
        used = selected if selected is not None else list(range(X.shape[1]))
        final_model, final_rounds = fit_model(algorithm, final_params, X[train][:, used], y[train], config)
        model_id = algorithm + "-" + variant + "-" + uuid.uuid4().hex[:10]
        artifact = Path(model_dir) / model_id
        artifact.mkdir(parents=True, exist_ok=False)
        native = "model.txt" if algorithm == "lightgbm" else "model.cbm"
        if algorithm == "lightgbm":
            final_model.save_model(str(artifact / native))
        else:
            final_model.save_model(str(artifact / native), format="cbm")
        training = {"role": "DikeDataset", "data_sha256": meta["data_sha256"], "split_manifest_hash": split["manifest_hash"],
                    "schema_hash": schema["schema_hash"], "train_hashes": hashes[train].tolist(),
                    "holdout_hashes": hashes[holdout].tolist(), "all_dike_hashes": hashes.tolist(),
                    "provenance": meta["provenance"], "seed": config["seed"]}
        write_json(artifact / "training_data.json", training)
        write_json(artifact / "schema.json", schema)
        manifest = {"format_version": 1, "model_id": model_id, "algorithm": algorithm, "algorithm_version": metadata.version(algorithm),
                    "created_at": now(), "seed": config["seed"], "label_mapping": {"0": "Lành tính", "1": "Mã độc"}, "class_order": [0, 1], "malware_class": 1,
                    "schema_id": schema["schema_id"], "schema_hash": schema["schema_hash"], "input_features": len(used), "selected_indices": selected,
                    "effective_schema_hash": schema["schema_hash"] if selected is None else reduced_hash(schema, selected),
                    "native_file": native, "native_sha256": file_hash(artifact / native), "hyperparameters": final_params,
                    "threshold": threshold, "threshold_source": "DikeDataset OOF validation", "calibrated": False,
                    "model_output": "raw", "explanation_unit": "log-odds", "training_data_manifest_hash": file_hash(artifact / "training_data.json"),
                    "split_manifest_hash": split["manifest_hash"], "label_policy": meta["provenance"]["label_policy"],
                    "validation": validation, "source_run_id": run["run_id"], "variant": variant, "selection": selection}
        from backend.pelab.contracts import ModelManifest, validate_model_schema
        valid = ModelManifest.model_validate(manifest)
        validate_model_schema(valid, schema)
        # Manifest chỉ xuất hiện sau khi model native + schema đã sẵn sàng.
        write_json(artifact / "manifest.json", manifest)
        np.savez_compressed(directory / "oof.npz", hashes=hashes[train], labels=y[train], scores=oof)
        run.update(status="completed", model_id=model_id, validation=validation, feature_count=len(used), threshold=threshold,
                   final_rounds=final_rounds, selection=selection, elapsed_seconds=time.perf_counter() - started)
        write_json(directory / "result.json", run)
        return manifest, run
    except Exception as exc:
        run.update(status="failed", error=type(exc).__name__ + ": " + str(exc)[:400], elapsed_seconds=time.perf_counter() - started)
        write_json(directory / "result.json", run)
        raise
