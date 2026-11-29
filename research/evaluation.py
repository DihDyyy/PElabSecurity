import platform
import os
import time
from pathlib import Path
import numpy as np
from backend.pelab.explanation import group_contributions, tree_values
from backend.pelab.models import inspect_artifact
from backend.pelab.prediction import scores_and_margins, select_vector
from backend.pelab.util import digest, file_hash, now, read_json, write_json
from .metrics import evaluate_binary
from .splits import validate_splits
from .training import new_run, train_run


def evaluation_rows(meta, hashes, split, manifest, training):
    if meta["role"] == "DikeDataset":
        if split is None or split["manifest_hash"] != manifest.split_manifest_hash:
            raise ValueError("Holdout cần split manifest đúng model đã chốt.")
        _, rows, _ = validate_splits(split, hashes, meta)
        if set(hashes[rows].tolist()) != set(training["holdout_hashes"]):
            raise ValueError("Holdout không khớp training artifact.")
        return rows, "DikeDataset internal holdout 20%"
    if meta["role"] == "EMBER2024-independent":
        if set(hashes.tolist()) & set(training["all_dike_hashes"]):
            raise ValueError("EMBER2024 vẫn trùng SHA-256 với DikeDataset; cần chuẩn hóa/khử trùng lại.")
        if meta["provenance"].get("deduplicated_against_entire_dike_data_sha256") != training["data_sha256"]:
            raise ValueError("EMBER2024 phải được đối chiếu với đúng toàn bộ DikeDataset của model.")
        return np.arange(len(hashes)), "EMBER2024 independent supplied PE subset"
    raise ValueError("Dataset không có vai trò đánh giá hợp lệ.")


def evaluate_model(directory, X, y, hashes, types, meta, schema, split, data_dir):
    manifest, model = inspect_artifact(directory, schema)
    training = read_json(Path(directory) / "training_data.json")
    rows, label = evaluation_rows(meta, hashes, split, manifest, training)
    selected, _ = select_vector(X[rows], manifest)
    scores, _ = scores_and_margins(model, manifest, selected)
    measured = evaluate_binary(y[rows], scores, manifest.threshold)
    outdir, run = new_run(data_dir, "evaluation", label, manifest.model_id)
    run.update(status="completed", source_run_id=manifest.source_run_id, model_version=manifest.created_at,
               schema_hash=schema["schema_hash"], effective_schema_hash=manifest.effective_schema_hash,
               split_manifest_hash=manifest.split_manifest_hash, dataset_manifest=meta,
               evaluation_hashes_sha256=digest(hashes[rows].tolist()), class_order=manifest.class_order,
               type_counts={t: int(np.sum(types[rows] == t)) for t in np.unique(types[rows])}, **measured)
    write_json(outdir / "result.json", run)
    np.savez_compressed(outdir / "predictions.npz", hashes=hashes[rows], labels=y[rows], scores=scores)
    return run


def global_shap(directory, X, y, hashes, meta, schema, split, data_dir, samples=256, seed=2025, partition="training"):
    manifest, model = inspect_artifact(directory, schema)
    training = read_json(Path(directory) / "training_data.json")
    if partition == "training":
        if meta["role"] != "DikeDataset" or split is None or split["manifest_hash"] != manifest.split_manifest_hash:
            raise ValueError("Global SHAP training cần Dike và split đúng model.")
        rows, _, _ = validate_splits(split, hashes, meta)
        label = "DikeDataset training 80% (explanation analysis)"
    else:
        rows, label = evaluation_rows(meta, hashes, split, manifest, training)
    rng = np.random.default_rng(seed)
    chosen = np.sort(rng.choice(rows, min(samples, len(rows)), replace=False))
    selected, _ = select_vector(X[chosen], manifest)
    phi, base, _ = tree_values(model, manifest, selected)
    importance = np.mean(np.abs(phi), axis=0)
    indices = manifest.selected_indices or list(range(schema["dimension"]))
    top = np.argsort(-importance, kind="stable")[:30]
    outdir, run = new_run(data_dir, "global-shap", label, manifest.model_id)
    run.update(status="completed", source_run_id=manifest.source_run_id, schema_hash=schema["schema_hash"],
               n=len(chosen), seed=seed, sampling="uniform without replacement from specified partition",
               sample_hashes_sha256=digest(hashes[chosen].tolist()), model_output="raw", unit="log-odds", base_value=base,
               background="tree_path_dependent; training leaf counts recorded in model; no holdout/EMBER background",
               group_shap=group_contributions(phi, schema, manifest.selected_indices),
               top_features=[{"index": indices[int(i)], "name": schema["feature_names"][indices[int(i)]], "mean_abs_shap": float(importance[i])} for i in top])
    write_json(outdir / "result.json", run)
    return run


def ablation(X, y, hashes, meta, split, schema, algorithm, config, reference_dir, model_dir, data_dir, policy):
    reference, _ = inspect_artifact(reference_dir, schema)
    if reference.algorithm != algorithm or reference.selected_indices is not None or reference.split_manifest_hash != split["manifest_hash"]:
        raise ValueError("Đối chứng phải là model đủ năm nhóm, cùng thuật toán và split.")
    outdir, run = new_run(data_dir, "ablation", "DikeDataset OOF validation", reference.model_id)
    run.update(policy=policy, seed=config["seed"], split_manifest_hash=split["manifest_hash"], schema_hash=schema["schema_hash"],
               source_run_id=reference.source_run_id, threshold_policy="selected separately from each variant OOF", rows=[])
    try:
        for group in [None, *schema["groups"]]:
            indices = None if group is None else [i for i in range(schema["dimension"]) if not group["start"] <= i < group["end_exclusive"]]
            variant = "ablation-full" if group is None else "without-" + group["id"]
            manifest, child = train_run(X, y, hashes, meta, split, schema, algorithm, config, model_dir, data_dir,
                                        variant=variant, fixed_params=reference.hyperparameters if policy == "fixed" else None,
                                        fixed_indices=indices, parent_run=run["run_id"])
            run["rows"].append({"removed_group": "Không bỏ nhóm (đối chứng)" if group is None else group["label"], "model_id": manifest["model_id"],
                                "source_run_id": child["run_id"], "feature_count": manifest["input_features"],
                                "threshold": manifest["threshold"], **manifest["validation"]["metrics"]})
            write_json(outdir / "result.json", run)
        baseline = run["rows"][0]
        for row in run["rows"]:
            row["delta"] = {key: row[key] - baseline[key] if row[key] is not None and baseline[key] is not None else None for key in ("f1", "roc_auc", "fpr")}
        run.update(status="completed", notice="Mỗi hàng huấn luyện lại từ đầu; chưa đọc holdout/EMBER. Thứ hạng không buộc giống SHAP.")
    except Exception as exc:
        run.update(status="failed", error=str(exc)[:400])
        write_json(outdir / "result.json", run)
        raise
    write_json(outdir / "result.json", run)
    return run


def reduced_search(X, y, hashes, meta, split, schema, config, reference_dir, model_dir, data_dir):
    reference, _ = inspect_artifact(reference_dir, schema)
    if reference.selected_indices is not None or reference.split_manifest_hash != split["manifest_hash"]:
        raise ValueError("Cần model full cùng split làm đối chứng.")
    outdir, run = new_run(data_dir, "reduction", "DikeDataset OOF validation", reference.model_id)
    run.update(source_run_id=reference.source_run_id, schema_hash=schema["schema_hash"], split_manifest_hash=split["manifest_hash"],
               policy="fixed inherited parameters; feature selection refitted on train in every fold", criteria={k: config[k] for k in ("reduction_range", "maximum_f1_drop", "maximum_validation_fpr", "pearson_threshold")}, rows=[])
    try:
        # Đối chứng cùng tham số cố định, cùng ngân sách/cách CV với mọi mask.
        # OOF của reference có thể dùng số rounds từ Optuna khác final parameters.
        baseline, baseline_run = train_run(X, y, hashes, meta, split, schema, reference.algorithm, config, model_dir, data_dir,
                                          variant="reduction-full", fixed_params=reference.hyperparameters, parent_run=run["run_id"])
        baseline_f1 = baseline["validation"]["metrics"]["f1"]
        run["baseline"] = {"model_id": baseline["model_id"], "source_run_id": baseline_run["run_id"],
                           "feature_count": baseline["input_features"], "threshold": baseline["threshold"], **baseline["validation"]["metrics"]}
        if baseline_f1 is None:
            raise ValueError("F1 đối chứng không xác định; không thể kết luận tiêu chí giảm chiều.")
        for fraction in config["retained_fractions"]:
            manifest, child = train_run(X, y, hashes, meta, split, schema, reference.algorithm, config, model_dir, data_dir,
                                       variant="reduced-" + str(round(fraction * 100)), fixed_params=reference.hyperparameters,
                                       retained_fraction=fraction, parent_run=run["run_id"])
            metrics = manifest["validation"]["metrics"]
            reduction = 1 - manifest["input_features"] / schema["dimension"]
            f1_drop = baseline_f1 - metrics["f1"] if metrics["f1"] is not None else None
            meets = (f1_drop is not None and config["reduction_range"][0] - 1e-9 <= reduction <= config["reduction_range"][1] + 1e-9
                     and f1_drop <= config["maximum_f1_drop"] and metrics["fpr"] is not None and metrics["fpr"] < config["maximum_validation_fpr"])
            run["rows"].append({"model_id": manifest["model_id"], "source_run_id": child["run_id"], "feature_count": manifest["input_features"],
                                "reduction_fraction": reduction, "f1_drop": f1_drop, "meets_criteria": meets, "threshold": manifest["threshold"], **metrics})
            write_json(outdir / "result.json", run)
        feasible = [r for r in run["rows"] if r["meets_criteria"]]
        best = sorted(feasible, key=lambda r: (r["feature_count"], -r["f1"]))[0] if feasible else None
        run.update(status="completed", achieved=bool(feasible), chosen_model_id=best["model_id"] if best else None,
                   notice="Tiêu chí đạt trên validation có điều kiện sau lựa chọn; cần đánh giá độc lập mô hình đã chốt." if feasible else "Chưa cấu hình nào đạt tiêu chí; giữ nguyên các điểm đánh đổi đã đo.")
    except Exception as exc:
        run.update(status="failed", error=str(exc)[:400])
        write_json(outdir / "result.json", run)
        raise
    write_json(outdir / "result.json", run)
    return run


def measure_latency(directory, X, hashes, meta, schema, data_dir, samples=30, repeats=5, warmup=3, seed=2025, pe_paths=None, timeout=120, split=None, partition="training"):
    from backend.pelab.processes import run_isolated
    from backend.pelab.worker import extraction_worker
    manifest, model = inspect_artifact(directory, schema)
    training = read_json(Path(directory) / "training_data.json")
    if partition == "training":
        if meta["role"] != "DikeDataset" or split is None or split["manifest_hash"] != manifest.split_manifest_hash:
            raise ValueError("Latency mặc định lấy train Dike; cần --split đúng model. EMBER chỉ benchmark với --partition evaluation sau khi chốt.")
        eligible, _, _ = validate_splits(split, hashes, meta)
        dataset_label = "DikeDataset training 80% latency"
    else:
        eligible, dataset_label = evaluation_rows(meta, hashes, split, manifest, training)
    rng = np.random.default_rng(seed)
    chosen = np.sort(rng.choice(eligible, min(samples, len(eligible)), replace=False))
    paths = [Path(p) for p in pe_paths] if pe_paths else None
    if paths and len(paths) != len(chosen):
        raise ValueError("Số --pe-path cần bằng số vector benchmark đã chọn; dùng verify-equivalence trước.")
    measurements = {key: [] for key in ("extraction_ms", "vector_selection_ms", "inference_ms", "shap_ms", "total_ms")}
    for repeat in range(warmup + repeats):
        for pos, row in enumerate(chosen):
            total = time.perf_counter()
            vector = X[row]
            extraction_ms = None
            if paths:
                if file_hash(paths[pos]) != str(hashes[row]):
                    raise ValueError("PE benchmark không khớp hash của vector đã chọn.")
                t = time.perf_counter()
                value = run_isolated(extraction_worker, (str(paths[pos]), schema, 20 * 1024 * 1024), timeout)
                vector = value["vector"]
                if value["metadata"]["sha256"] != str(hashes[row]):
                    raise ValueError("PE benchmark thay đổi giữa các lần đọc.")
                extraction_ms = (time.perf_counter() - t) * 1000
                if not np.allclose(vector, X[row], rtol=0, atol=0):
                    raise ValueError("PE và vector benchmark không tương đương.")
            selected, selection_ms = select_vector(vector, manifest)
            t = time.perf_counter()
            scores_and_margins(model, manifest, selected)
            inference_ms = (time.perf_counter() - t) * 1000
            t = time.perf_counter()
            tree_values(model, manifest, selected)
            shap_ms = (time.perf_counter() - t) * 1000
            total_ms = (time.perf_counter() - total) * 1000
            if repeat >= warmup:
                for key, value in (("extraction_ms", extraction_ms), ("vector_selection_ms", selection_ms), ("inference_ms", inference_ms), ("shap_ms", shap_ms), ("total_ms", total_ms)):
                    if value is not None:
                        measurements[key].append(value)
    outdir, run = new_run(data_dir, "latency", dataset_label, manifest.model_id)
    run.update(status="completed", source_run_id=manifest.source_run_id, feature_count=manifest.input_features,
               schema_hash=schema["schema_hash"], n_samples=len(chosen), repeats=repeats, warmup=warmup, seed=seed,
               n_measurements=len(chosen) * repeats, sample_hashes=hashes[chosen].tolist(), sample_hashes_sha256=digest(hashes[chosen].tolist()), partition=partition,
               machine={"system": platform.platform(), "processor": platform.processor(), "architecture": platform.machine(), "logical_cpu_count": os.cpu_count(), "python": platform.python_version(), "inference_threads": 1},
               timings={k: {"median": float(np.median(v)), "p95": float(np.percentile(v, 95)), "unit": "ms"} if v else None for k, v in measurements.items()},
               extraction_scope="spawn + read + validation + full extraction + IPC" if paths else "Không đo: đầu vào là vector, không đọc PE.",
               model_load_included=False, shap_explainer_construction_included=True,
               notice="Mask giảm chiều không làm extraction nhanh hơn khi vẫn trích xuất đầy đủ. Tổng vector-only không bao gồm extraction.")
    write_json(outdir / "result.json", run)
    return run
