import numpy as np
import pytest
from backend.pelab.util import digest
from research.metrics import choose_threshold, evaluate_binary
from research.splits import validate_splits


def test_fpr_and_auc_use_continuous_scores():
    y = np.array([0, 0, 1, 1])
    result = evaluate_binary(y, [.1, .7, .4, .9], .5)
    assert result["confusion_matrix"] == [[1, 1], [1, 1]]
    assert result["metrics"]["fpr"] == .5
    assert result["metrics"]["roc_auc"] == .75
    assert result["metrics"]["roc_auc"] != .5
    assert result["fpr_confidence_interval"]["benign_n"] == 2


def test_metric_edge_cases():
    empty = evaluate_binary([], [], .5)
    assert all(v is None for v in empty["metrics"].values())
    no_benign = evaluate_binary([1, 1], [.2, .7], .5)
    assert no_benign["metrics"]["fpr"] is None and no_benign["metrics"]["roc_auc"] is None
    no_predictions = evaluate_binary([0, 0], [.1, .2], .5)
    assert no_predictions["metrics"]["precision"] is None
    assert no_predictions["metrics"]["f1"] is None
    assert no_predictions["metrics"]["fpr"] == 0
    assert evaluate_binary([0, 1], [.5, .5], .5)["metrics"]["roc_auc"] == .5


def test_threshold_from_oof_exact_ties():
    y = [0, 0, 1, 1]
    scores = [.1, .2, .7, .8]
    assert choose_threshold(y, scores) == .7
    with pytest.raises(ValueError):
        choose_threshold([1, 1], [.2, .3])


def split_contract():
    hashes = np.array([str(i).zfill(64) for i in range(10)])
    meta = {"role": "DikeDataset", "data_sha256": "test-data", "schema_hash": "test-schema"}
    content = {"role": "DikeDataset", "data_sha256": meta["data_sha256"], "schema_hash": meta["schema_hash"], "seed": 7,
               "train_hashes": hashes[:8].tolist(), "holdout_hashes": hashes[8:].tolist(), "folds_n": 2,
               "folds": [{"train_hashes": hashes[:4].tolist(), "validation_hashes": hashes[4:8].tolist()},
                         {"train_hashes": hashes[4:8].tolist(), "validation_hashes": hashes[:4].tolist()}]}
    return {**content, "manifest_hash": digest(content)}, hashes, meta


def test_split_hash_overlap_and_ember_exclusion():
    split, hashes, meta = split_contract()
    train, holdout, folds = validate_splits(split, hashes, meta)
    assert not set(train) & set(holdout)
    assert all(not set(a) & set(holdout) and not set(b) & set(holdout) for a, b in folds)
    with pytest.raises(ValueError):
        validate_splits(split, hashes, {**meta, "role": "EMBER2024-independent"})
    split["folds"][0]["train_hashes"].append(hashes[8])
    split["manifest_hash"] = digest({k: v for k, v in split.items() if k != "manifest_hash"})
    with pytest.raises(ValueError, match="Fold"):
        validate_splits(split, hashes, meta)


def test_cv_only_passes_train_partition_to_selection_and_fit(monkeypatch):
    # Spy thuật toán điều phối; dữ liệu số trong RAM, không artifact/model sử dụng.
    pytest.importorskip("pydantic")
    from research import training
    split, hashes, meta = split_contract()
    X = np.arange(20, dtype=float).reshape(10, 2)
    y = np.array([0, 1] * 5)
    fitted, selected_on = [], []
    def fit(algorithm, params, train_X, train_y, config, validation=None):
        fitted.extend(train_X[:, 0].tolist())
        return object(), 2
    def selector(train_X, train_y, *args):
        selected_on.extend(train_X[:, 0].tolist())
        return [0], {}
    monkeypatch.setattr(training, "fit_model", fit)
    monkeypatch.setattr(training, "shap_pearson_indices", selector)
    monkeypatch.setattr(training, "scores_and_margins", lambda model, manifest, values: (np.linspace(.2, .8, len(values)), np.zeros(len(values))))
    training.cross_validate(X, y, hashes, meta, split, "lightgbm", {}, {}, retained_fraction=.5)
    assert set(fitted) <= set(X[:8, 0]) and set(selected_on) <= set(X[:8, 0])
    assert not set(fitted) & set(X[8:, 0])


def test_ember_overlap_rechecked_at_evaluation():
    pytest.importorskip("pydantic")
    from research.evaluation import evaluation_rows
    from types import SimpleNamespace
    meta = {"role": "EMBER2024-independent", "provenance": {"deduplicated_against_entire_dike_data_sha256": "dike"}}
    training = {"all_dike_hashes": ["a"], "data_sha256": "dike"}
    with pytest.raises(ValueError, match="trùng"):
        evaluation_rows(meta, np.array(["a", "b"]), None, SimpleNamespace(), training)
