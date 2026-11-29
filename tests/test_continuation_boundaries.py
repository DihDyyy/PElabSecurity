"""Ranh giới phần mềm, toàn bộ số/nhãn trong RAM; không phải dữ liệu nghiên cứu."""
from dataclasses import replace
from pathlib import Path
import time
import numpy as np
import pytest
from backend.pelab.errors import LabError


def test_python_selection_refuses_wrong_version_and_preserves_old_venv(tmp_path, monkeypatch):
    from scripts import python_env, setup
    with pytest.raises(ValueError, match="BLOCKED_ENVIRONMENT"):
        python_env.require_target({"version": [3, 14, 0], "bits": 64})
    with pytest.raises(ValueError):
        python_env.require_target({"version": [3, 11, 9], "bits": 32})
    python_env.require_target({"version": [3, 11, 9], "bits": 64})
    old = tmp_path / "existing environment with spaces"
    old.mkdir()
    marker = old / "keep.txt"
    marker.write_text("User environment must survive a rejected setup", encoding="utf-8")
    monkeypatch.setattr(setup, "probe", lambda _: {"version": [3, 11, 9], "bits": 64})
    with pytest.raises(ValueError, match="Chưa có venv"):
        setup.ensure_venv(old)
    assert marker.is_file()


def test_dataset_labels_validated_before_lossy_cast(tiny_schema):
    from research.data import validate_arrays
    X = np.zeros((2, 10), dtype=np.float32)
    hashes = ["a" * 64, "b" * 64]
    validate_arrays(X, [0, 1], hashes, ["Win32", "Win64"], tiny_schema)
    for y in ([0.2, 1], [True, False], [0, 256], [0, float("nan")]):
        with pytest.raises(ValueError):
            validate_arrays(X, y, hashes, ["Win32", "Win64"], tiny_schema)
    for bad in (["a" * 64, "a" * 64], ["missing", "b" * 64], ["a" * 64]):
        with pytest.raises(ValueError):
            validate_arrays(X, [0, 1], bad, ["Win32", "Win64"], tiny_schema)


def test_conflicting_hashes_removed_before_reservoir(monkeypatch, tiny_schema):
    from research import data
    rows = [{"sha256": f"{i:064x}", "file_type": "Win32", "label": 0, "vector": [float(i)] * 10} for i in range(12)]
    rows.append({**rows[-1], "label": 1})  # Mâu thuẫn được phát hiện sau mọi ứng viên khác.
    monkeypatch.setattr(data, "json_rows", lambda paths: ((Path("operator.jsonl"), i, row, None) for i, row in enumerate(rows, 1)))
    eligible, counts, _, conflicts = data.feature_inventory(["operator.jsonl"])
    assert rows[-1]["sha256"] not in eligible and len(eligible) == 11
    assert counts["conflicting_hashes"] == 1 and conflicts == [rows[-1]["sha256"]]
    monkeypatch.setattr(data, "external_path", lambda p: Path(p))
    monkeypatch.setattr(data, "file_hash", lambda p: "e" * 64)
    captured = {}
    def capture(path, X, y, hashes, types, schema, role, provenance):
        captured.update(hashes=hashes, provenance=provenance)
        return provenance
    monkeypatch.setattr(data, "save_dataset", capture)
    data.prepare_features(["operator.jsonl"], "unused.npz", tiny_schema, "EMBER2024-independent", {},
                          lambda row: row["vector"], per_stratum=5, seed=7)
    assert len(captured["hashes"]) == 5
    assert not set(captured["hashes"]) & set(conflicts)
    assert captured["provenance"]["after_sampling"] == 5


def test_roundtrip_comparison_shape_dtype_finite_groups_and_tolerance(tiny_schema):
    from backend.pelab.roundtrip import compare_vectors
    values = np.arange(10, dtype=np.float32)
    assert compare_vectors(values, values.copy(), tiny_schema)["passed"]
    changed = values.copy()
    changed[3] += 0.125
    result = compare_vectors(values, changed, tiny_schema)
    assert not result["passed"] and result["mismatched_dimensions"] == 1
    assert not result["groups"][1]["passed"]
    assert compare_vectors(values, changed, tiny_schema, atol=0.125)["passed"]
    for bad in (values[:2], values.astype(np.float64), np.full(10, np.inf, dtype=np.float32)):
        with pytest.raises(LabError, match="Roundtrip"):
            compare_vectors(values, bad, tiny_schema)


def test_groups_reject_nonfinite_duplicate_mask_and_overlap(tiny_schema):
    from backend.pelab.explanation import group_contributions
    for values, mask in ((np.full(10, np.nan), None), (np.ones(2), [0, 0]), (np.ones(2), [-1, 0]), (np.empty((0, 10)), None)):
        with pytest.raises(ValueError):
            group_contributions(values, tiny_schema, mask)
    with pytest.raises(ValueError):
        group_contributions(np.ones(10), {**tiny_schema, "groups": tiny_schema["groups"] * 2})


@pytest.mark.parametrize("exception", [LabError("ANALYSIS_TIMEOUT", "Quá thời gian khi giải thích.", 408), RuntimeError("IPC software failure")])
def test_prediction_survives_worker_failure_during_explanation(tmp_path, monkeypatch, exception):
    from backend.pelab import jobs
    from backend.pelab.config import Settings
    from backend.pelab.repository import Repository
    settings = replace(Settings.from_env(), data_dir=tmp_path / "state", workers=1, max_queued=0)
    repo = Repository(settings.data_dir / "test.sqlite3")
    service = jobs.JobService(settings, repo)
    def fail(target, args, timeout, on_event, cancel):
        on_event({"status": "explaining", "prediction": {"label": 1, "source": "RAM software spy only"}})
        raise exception
    monkeypatch.setattr(jobs, "run_isolated", fail)
    service.start()
    path = settings.temp_dir / "text.upload"
    path.write_text("not a PE; coordinator software check", encoding="utf-8")
    try:
        service.reserve()
        result = service.submit_reserved(path, "features", "software check", None, {})
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            row = repo.get(result["id"])
            if row.get("temporary_file_cleanup") == "completed":
                break
            time.sleep(.01)
        assert row["status"] == "completed" and row["prediction"]["label"] == 1
        assert row["explanation"]["error"]["code"] == "EXPLANATION_FAILED"
        assert row.get("error") is None and not path.exists()
        service.reserve()
        service.release()
    finally:
        service.close()


def test_coordinator_keeps_capacity_when_cleanup_record_fails(tmp_path, monkeypatch):
    from backend.pelab import jobs
    from backend.pelab.config import Settings
    from backend.pelab.repository import Repository
    settings = replace(Settings.from_env(), data_dir=tmp_path / "state", workers=1, max_queued=0)
    repo = Repository(settings.data_dir / "test.sqlite3")
    original = repo.update
    def update(key, patch):
        if "temporary_file_cleanup" in patch:
            raise OSError("software database fault")
        return original(key, patch)
    monkeypatch.setattr(repo, "update", update)
    monkeypatch.setattr(jobs, "run_isolated", lambda *args: {"status": "completed"})
    service = jobs.JobService(settings, repo)
    service.start()
    try:
        for i in range(2):
            path = settings.temp_dir / f"text-{i}.upload"
            path.write_text("not a PE", encoding="utf-8")
            service.reserve()
            row = service.submit_reserved(path, "features", "software check", None, {})
            deadline = time.monotonic() + 4
            while service.queue.unfinished_tasks and time.monotonic() < deadline:
                time.sleep(.01)
            assert not service.queue.unfinished_tasks and not path.exists()
            assert repo.get(row["id"])["status"] == "completed"
            assert service.threads[0].is_alive()
    finally:
        service.close()


def test_reduction_compares_against_retrained_full_with_same_budget(monkeypatch, tiny_schema):
    from research import evaluation
    from types import SimpleNamespace
    reference = SimpleNamespace(selected_indices=None, split_manifest_hash="software-split", source_run_id="reference",
                                algorithm="lightgbm", model_id="software-reference", hyperparameters={"n_estimators": 12},
                                validation={"metrics": {"f1": .95}})
    monkeypatch.setattr(evaluation, "inspect_artifact", lambda *args: (reference, None))
    monkeypatch.setattr(evaluation, "new_run", lambda *args: (Path("never-written"), {"run_id": "software-run"}))
    monkeypatch.setattr(evaluation, "write_json", lambda *args: None)
    calls = []
    def train(*args, **kwargs):
        calls.append(kwargs)
        baseline = kwargs["variant"] == "reduction-full"
        return {"model_id": "RAM-full" if baseline else "RAM-reduced", "input_features": 10 if baseline else 5,
                "threshold": .5, "validation": {"metrics": {"f1": .8 if baseline else .795, "fpr": .005}}}, {"run_id": "RAM-child"}
    monkeypatch.setattr(evaluation, "train_run", train)
    config = {"reduction_range": [.3, .5], "maximum_f1_drop": .01, "maximum_validation_fpr": .01,
              "pearson_threshold": .95, "retained_fractions": [.5]}
    result = evaluation.reduced_search(np.zeros((10, 10)), np.array([0, 1] * 5), np.arange(10), {},
                                      {"manifest_hash": "software-split"}, tiny_schema, config, Path("reference"), Path("models"), Path("state"))
    assert calls[0]["variant"] == "reduction-full"
    assert all(c["fixed_params"] == reference.hyperparameters for c in calls)
    assert result["baseline"]["f1"] == .8 and result["rows"][0]["f1_drop"] == pytest.approx(.005)
    assert result["achieved"] is True  # Chỉ kiểm tra nhánh điều phối bằng spy RAM.


def test_feature_only_import_requires_label_and_schema_provenance(monkeypatch, tiny_schema):
    from research import data
    config = {"seed": 11, "label_policy": {"threshold": .4, "conflicts": "exclude"}}
    provenance = {"dataset": "DikeDataset", "schema_id": tiny_schema["schema_id"], "schema_hash": tiny_schema["schema_hash"],
                  "label_policy": config["label_policy"], "source_id": "software-contract-only", "source": "RAM spy",
                  "prepared_by": "pytest", "prepared_at": "software-check", "label_source": "RAM labels", "order": "schema"}
    monkeypatch.setattr(data, "external_path", lambda p: Path(p))
    monkeypatch.setattr(data, "file_hash", lambda p: "a" * 64)
    monkeypatch.setattr(data, "read_json", lambda p: provenance)
    monkeypatch.setattr(data, "prepare_features", lambda *a, **k: k["provenance"])
    result = data.import_dike_features([], "never-written.npz", tiny_schema, "never-read.json", config)
    assert result["input_kind"].startswith("feature-only")
    for key in ("label_source", "schema_hash", "label_policy", "order"):
        old = provenance.pop(key)
        with pytest.raises(ValueError, match="Provenance"):
            data.import_dike_features([], "never-written.npz", tiny_schema, "never-read.json", config)
        provenance[key] = old
