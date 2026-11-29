"""Native model tạm từ ma trận số, provenance SOFTWARE_TEST_ONLY, không đăng ký ứng dụng."""
import importlib.metadata as metadata
import numpy as np
import pytest
from backend.pelab.contracts import ModelManifest, validate_model_schema
from backend.pelab.errors import LabError
from backend.pelab.explanation import explain_local
from backend.pelab.models import inspect_artifact, load_native
from backend.pelab.prediction import scores_and_margins, select_vector
from backend.pelab.schema import build_schema, reduced_hash
from backend.pelab.util import digest, file_hash, write_json
from research.training import fit_model, binary_context


@pytest.mark.ml
@pytest.mark.parametrize("algorithm", ["lightgbm", "catboost"])
def test_native_save_load_predict_and_shap_only_in_temporary_directory(algorithm, tmp_path):
    schema = build_schema()
    selected = [2013, 74, 0, 1757, 1356, 2268, 1355, 73, 1756, 1580]
    X = np.asarray([[(i*(j+1)+j*j) % (7+j) for j in range(10)] for i in range(80)], dtype=np.float32)
    y = np.asarray([int(i % 5 >= 2) for i in range(80)], dtype=np.int8)
    full = np.zeros((8, schema["dimension"]), dtype=np.float32)
    full[:, selected] = X[:8]
    params = {"n_estimators": 12, "num_leaves": 5, "min_child_samples": 2, "learning_rate": .2} if algorithm == "lightgbm" else {"iterations": 12, "depth": 3, "learning_rate": .2}
    model, _ = fit_model(algorithm, params, X, y, {"seed": 11, "threads": 1, "early_stopping_rounds": 3})
    before_scores, before_margin = scores_and_margins(model, binary_context(algorithm), X[:8])
    native = "model.txt" if algorithm == "lightgbm" else "model.cbm"
    if algorithm == "lightgbm":
        model.save_model(str(tmp_path / native))
    else:
        model.save_model(str(tmp_path / native), format="cbm")
    write_json(tmp_path / "training_data.json", {"role": "SOFTWARE_TEST_ONLY", "source": "deterministic numeric matrix; no dataset/PE", "pe_quality_evaluated": False})
    manifest = ModelManifest.model_validate({
        "format_version": 1, "model_id": "software-native-roundtrip", "algorithm": algorithm,
        "algorithm_version": metadata.version(algorithm), "created_at": "software-test-only", "seed": 11,
        "label_mapping": {"0": "Lành tính", "1": "Mã độc"}, "class_order": [0, 1], "malware_class": 1,
        "schema_id": schema["schema_id"], "schema_hash": schema["schema_hash"], "input_features": len(selected),
        "selected_indices": selected, "effective_schema_hash": reduced_hash(schema, selected),
        "native_file": native, "native_sha256": file_hash(tmp_path / native), "hyperparameters": params,
        # Literal của contract sản phẩm, không là bằng chứng OOF: provenance SOFTWARE_TEST_ONLY
        # bên trên buộc registry từ chối fixture. Không có metric/threshold nghiên cứu được tạo.
        "threshold": .5, "threshold_source": "DikeDataset OOF validation", "calibrated": False,
        "model_output": "raw", "explanation_unit": "log-odds",
        "training_data_manifest_hash": file_hash(tmp_path / "training_data.json"),
        "split_manifest_hash": digest("software-only-not-a-dataset-split"), "label_policy": {}, "validation": {},
        "source_run_id": "software-test-only", "variant": "software-test-only"})
    write_json(tmp_path / "manifest.json", manifest.model_dump())
    write_json(tmp_path / "schema.json", schema)
    validate_model_schema(manifest, schema)
    loaded = load_native(tmp_path, manifest)
    masked, _ = select_vector(full, manifest)
    np.testing.assert_array_equal(masked, X[:8])
    scores, margins = scores_and_margins(loaded, manifest, masked)
    np.testing.assert_allclose(scores, before_scores, rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(margins, before_margin, rtol=1e-12, atol=1e-12)
    explanation = explain_local(loaded, manifest, masked[:1], schema)
    assert explanation["malware_class"] == 1 and explanation["model_output"] == "raw"
    assert explanation["unit"] == "log-odds" and explanation["additivity_checked"]
    np.testing.assert_allclose(explanation["base_value"] + explanation["sum_shap"], margins[0], rtol=1e-4, atol=1e-5)
    groups = explanation["group_shap"]["groups"]
    assert len(groups) == 5
    np.testing.assert_allclose(sum(g["signed_sum"] for g in groups), explanation["sum_shap"], rtol=1e-8, atol=1e-8)
    assert sum(g["magnitude_percent"] for g in groups) == pytest.approx(100)
    # Fixture có native/schema thật vẫn không được nhận thành model nghiên cứu DikeDataset.
    with pytest.raises(LabError, match="Nguồn huấn luyện"):
        inspect_artifact(tmp_path, schema)
    with pytest.raises(LabError) as wrong_schema:
        validate_model_schema(manifest, {**schema, "schema_hash": "0" * 64})
    assert wrong_schema.value.code == "SCHEMA_MISMATCH"
    with (tmp_path / native).open("ab") as stream:
        stream.write(b"software tamper probe")
    with pytest.raises(LabError, match="SHA-256"):
        load_native(tmp_path, manifest)
