import math
import pytest
pytest.importorskip("pydantic")
from pydantic import ValidationError
from backend.pelab.contracts import FeatureRequest, ModelManifest, validate_feature_request, validate_model_schema
from backend.pelab.errors import LabError
from backend.pelab.schema import reduced_hash, validate_schema


def request(schema, vector=None):
    return {"source_id": "software-test-in-memory", "schema_id": schema["schema_id"], "schema_hash": schema["schema_hash"],
            "order": "schema", "vector": vector if vector is not None else list(range(10)), "model_id": "contract-only",
            "provenance": {"source": "software unit test, not research data", "prepared_by": "pytest", "prepared_at": "test", "environment": "feature-only"}}


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, "2", True])
def test_reject_nonfinite_and_nonnumeric(tiny_schema, bad):
    with pytest.raises(ValidationError):
        FeatureRequest.model_validate(request(tiny_schema, [bad] * 10))


def test_schema_dimension_order_and_provenance(tiny_schema):
    valid = FeatureRequest.model_validate(request(tiny_schema))
    validate_feature_request(valid, tiny_schema)
    for patch in ({"schema_hash": "f" * 64}, {"vector": [1.0]}, {"feature_names": ["wrong"]}):
        with pytest.raises(LabError, match="khớp"):
            validate_feature_request(valid.model_copy(update=patch), tiny_schema)
    for patch in ({"provenance": {}}, {"label": 1}, {"order": None}):
        with pytest.raises(ValidationError):
            FeatureRequest.model_validate(request(tiny_schema) | patch)


def manifest_dict(schema):
    return {"format_version": 1, "model_id": "invalid-contract-test", "algorithm": "lightgbm", "algorithm_version": "test-contract",
            "created_at": "test", "seed": 1, "label_mapping": {"0": "Lành tính", "1": "Mã độc"}, "class_order": [0, 1], "malware_class": 1,
            "schema_id": schema["schema_id"], "schema_hash": schema["schema_hash"], "input_features": 10, "selected_indices": None,
            "effective_schema_hash": schema["schema_hash"], "native_file": "model.txt", "native_sha256": "0" * 64, "hyperparameters": {},
            "threshold": 0.5, "threshold_source": "DikeDataset OOF validation", "calibrated": False, "model_output": "raw", "explanation_unit": "log-odds",
            "training_data_manifest_hash": "0" * 64, "split_manifest_hash": "0" * 64, "label_policy": {}, "validation": {}, "source_run_id": "software-test", "variant": "test"}


def test_manifest_class_order_and_indices(tiny_schema):
    manifest = ModelManifest.model_validate(manifest_dict(tiny_schema))
    validate_model_schema(manifest, tiny_schema)
    for patch in ({"class_order": [1, 0]}, {"label_mapping": {"0": "Mã độc", "1": "Lành tính"}}, {"native_file": "model.cbm"}):
        with pytest.raises(ValidationError):
            ModelManifest.model_validate(manifest_dict(tiny_schema) | patch)
    for selected in ([0, 0], [-1, 2], [10, 2]):
        bad = manifest.model_copy(update={"selected_indices": selected, "input_features": 2, "effective_schema_hash": reduced_hash(tiny_schema, selected)})
        with pytest.raises(LabError):
            validate_model_schema(bad, tiny_schema)
    # Thứ tự mask được giữ và tham gia hash; không tự sort.
    selected = [9, 0, 3]
    valid = manifest.model_copy(update={"selected_indices": selected, "input_features": 3, "effective_schema_hash": reduced_hash(tiny_schema, selected)})
    validate_model_schema(valid, tiny_schema)
    assert reduced_hash(tiny_schema, selected) != reduced_hash(tiny_schema, sorted(selected))


def test_schema_hash_covers_content_and_group_partition(tiny_schema):
    from backend.pelab.util import digest
    from backend.pelab.config import ROOT
    from backend.pelab.util import read_json
    spec = read_json(ROOT / "configs/schema-spec.json")
    probe = read_json(ROOT / "docs/upstream-source-inspection.json")
    blocks = [{"class": b["class"], "start": b["start"], "end_exclusive": b["end_exclusive"],
               "dimension": b["declared_dimension"]} for b in probe["selected_blocks"]]
    by_name = {b["class"]: b for b in blocks}
    groups = [{"id": g["id"], "label": g["label"], "start": by_name[g["blocks"][0]]["start"],
               "end_exclusive": by_name[g["blocks"][-1]]["end_exclusive"],
               "dimension": sum(by_name[c]["dimension"] for c in g["blocks"])} for g in spec["groups"]]
    # Kiểm tra cấu trúc schema trong RAM; tên kiểm thử không phải schema dùng ML.
    value = {"schema_id": spec["schema_id"], "commit": spec["commit"], "dtype": "float32",
             "dimension": probe["fusion_dimension"], "blocks": blocks, "groups": groups,
             "feature_names": [f"contract_dimension_{i}" for i in range(probe["fusion_dimension"])]}
    value["schema_hash"] = digest(value)
    validate_schema(value)
    changed = {**value, "feature_names": list(reversed(value["feature_names"]))}
    with pytest.raises(LabError):
        validate_schema(changed)
    bad = {**value, "groups": value["groups"] + [value["groups"][0]]}
    bad["schema_hash"] = digest({k: v for k, v in bad.items() if k != "schema_hash"})
    with pytest.raises(LabError):
        validate_schema(bad)
