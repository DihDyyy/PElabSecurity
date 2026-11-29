import numpy as np
import pytest
from backend.pelab.errors import LabError
from backend.pelab.extraction import validate_pe
from backend.pelab.explanation import group_contributions, normalize_shap


@pytest.mark.parametrize("data", [b"text only", b"MZ", b"MZ truncated DOS header", b"MZ" + b"not a valid PE file " * 8])
def test_non_pe_and_truncated_rejected(data):
    # Không tạo PE hợp lệ hoặc ghi binary mẫu xuống đĩa.
    with pytest.raises(LabError) as exc:
        validate_pe(data)
    assert exc.value.code == "INVALID_PE"


def test_parser_failure_does_not_become_zero_vector(monkeypatch, tiny_schema):
    from backend.pelab import extraction
    def fail(_):
        raise LabError("INVALID_PE", "Parser thất bại.", 422)
    monkeypatch.setattr(extraction, "validate_pe", fail)
    with pytest.raises(LabError):
        extraction.extract(b"invalid, non-PE software test", tiny_schema)


def test_positive_class_and_supported_shapes():
    negative = -np.arange(6, dtype=float).reshape(2, 3)
    positive = -negative
    for values in ([negative, positive], np.stack([negative, positive], axis=-1)):
        phi, base = normalize_shap(values, [-4.0, 4.0], 2, 3, [0, 1])
        np.testing.assert_array_equal(phi, positive)
        assert base == 4.0
    phi, base = normalize_shap(positive, [2.0], 2, 3, [0, 1])
    assert base == 2.0
    with pytest.raises((ValueError, LabError)):
        normalize_shap(positive, [2], 2, 3, [1, 0])


def test_local_global_group_formulas_and_zero(tiny_schema):
    phi = np.array([[1, -3, 0, 2, 0, 0, -1, 1, 0, 0], [-2, 2, 0, 0, 1, 1, 0, 0, 3, -3]], dtype=float)
    local = group_contributions(phi[:1], tiny_schema)
    assert local["groups"][0]["mean_absolute_sum"] == 4
    assert local["groups"][0]["signed_sum"] == -2
    assert sum(g["magnitude_percent"] for g in local["groups"]) == pytest.approx(100)
    global_values = group_contributions(phi, tiny_schema)
    assert global_values["groups"][0]["mean_absolute_sum"] == 4
    assert global_values["groups"][0]["signed_sum"] == -1
    zero = group_contributions(np.zeros((2, 10)), tiny_schema)
    assert zero["status"] == "no_nonzero_contribution"
    assert all(g["magnitude_percent"] is None for g in zero["groups"])
    reduced = group_contributions(np.array([[2, -1]]), tiny_schema, [8, 0])
    assert reduced["groups"][4]["signed_sum"] == 2
    assert reduced["groups"][0]["signed_sum"] == -1


@pytest.mark.ml
@pytest.mark.parametrize("algorithm", ["lightgbm", "catboost"])
def test_real_small_tree_shap_in_ram_only(algorithm):
    from research.ml_checks import run_backend
    result = run_backend(algorithm)
    assert result["status"] == "passed"
    assert result["model_saved"] is False
    # Thiếu thư viện là lỗi trong lượt ML đầy đủ. Lượt phần mềm độc lập dùng
    # -m "not ml" và ghi hai backend là blocked, không đổi test thành skip.
