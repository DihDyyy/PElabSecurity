"""Đối chiếu có PE riêng; chỉ trả thống kê, không ghi bytes/raw/vector của mẫu."""
import hashlib
import math
from pathlib import Path
from .errors import LabError
from .util import now


def compare_vectors(reference, actual, schema, atol=0.0, rtol=0.0):
    import numpy as np
    for vector in (reference, actual):
        if vector.shape != (schema["dimension"],) or vector.dtype != np.dtype("float32") or not np.isfinite(vector).all():
            raise LabError("SCHEMA_MISMATCH", "Roundtrip sai shape/dtype hoặc chứa số không hữu hạn.", 409)
    delta = np.abs(reference.astype(np.float64) - actual.astype(np.float64))
    ok = np.isclose(reference, actual, atol=atol, rtol=rtol)
    return {"passed": bool(ok.all()), "max_absolute_error": float(delta.max(initial=0)),
            "mismatched_dimensions": int((~ok).sum()),
            "groups": [{"id": g["id"], "start": g["start"], "end_exclusive": g["end_exclusive"],
                        "max_absolute_error": float(delta[g["start"]:g["end_exclusive"]].max(initial=0)),
                        "passed": bool(ok[g["start"]:g["end_exclusive"]].all())} for g in schema["groups"]]}


def verify_file(path, schema, repeats=3, atol=0.0, rtol=0.0):
    import numpy as np
    from .extraction import extract, validate_pe, vectorize_raw
    from .schema import official_module, validate_schema
    validate_schema(schema)
    if not 2 <= repeats <= 10 or not all(math.isfinite(v) and v >= 0 for v in (atol, rtol)):
        raise ValueError("Cần 2–10 lần lặp và tolerance hữu hạn, không âm.")
    path = Path(path)
    with path.open("rb") as stream:
        bytez = stream.read(20 * 1024 * 1024 + 1)
    if len(bytez) > 20 * 1024 * 1024:
        raise LabError("FILE_TOO_LARGE", "PE đối chiếu vượt 20 MiB.", 413)
    module = official_module()
    pe = validate_pe(bytez)
    try:
        raw, block_vectors = {}, []
        for item in schema["blocks"]:
            block = getattr(module, item["class"])()
            raw[item["raw_key"]] = block.raw_features(bytez, pe)
            block_vectors.append(np.asarray(block.feature_vector(bytez, pe), dtype=np.float32))
        reference = vectorize_raw(raw, schema)
        per_block = np.concatenate(block_vectors).astype(np.float32)
    finally:
        pe.close()
    comparisons = [{"path": "official block.feature_vector", **compare_vectors(reference, per_block, schema, atol, rtol)}]
    first = None
    parser_status = None
    for i in range(repeats):
        # Đường backend/research thật; mỗi lần tự parse bytes mới, không tái dùng raw.
        direct, metadata, _ = extract(bytez, schema)
        parser_status = metadata["parser_status"]
        comparisons.append({"path": f"production extract lần {i + 1}", **compare_vectors(reference, direct, schema, atol, rtol)})
        if first is None:
            first = direct.copy()
        else:
            comparisons.append({"path": f"stability lần 1/{i + 1}", **compare_vectors(first, direct, schema, atol, rtol)})
    passed = all(c["passed"] for c in comparisons)
    return {"status": "passed" if passed else "failed", "code": "PE_ROUNDTRIP_VERIFIED" if passed else "SCHEMA_MISMATCH",
            "checked_at": now(), "sha256": hashlib.sha256(bytez).hexdigest(), "size": len(bytez),
            "schema_id": schema["schema_id"], "schema_hash": schema["schema_hash"], "commit": schema["commit"],
            "versions": schema["versions"], "dimension": len(reference), "dtype": str(reference.dtype),
            "parser_status": parser_status, "finite": True, "repeats": repeats,
            "tolerance": {"atol": atol, "rtol": rtol, "definition": "abs(a-b) <= atol + rtol*abs(b); mặc định chính xác vì cùng encoder float32"},
            "comparisons": comparisons, "binary_raw_or_vector_in_report": False}
