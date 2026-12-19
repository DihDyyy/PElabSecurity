import time
import hashlib
from pathlib import Path
from .contracts import FeatureRequest, validate_feature_request
from .errors import LabError
from .extraction import extract, validate_pe
from .explanation import explain_local
from .models import ModelRegistry, load_native
from .prediction import predict, select_vector
from .processes import emit
from .schema import build_schema, load_schema
from .util import read_json


def analysis_worker(connection, path, kind, model_id, settings):
    started = time.perf_counter()
    emit(connection, {"status": "validating"})
    schema = load_schema(settings.schema_file)
    if kind == "pe":
        # Model schema phải phù hợp extractor đang cài, không chỉ JSON snapshot.
        if build_schema()["schema_hash"] != schema["schema_hash"]:
            raise LabError("SCHEMA_MISMATCH", "Implementation extractor khác schema đã chốt.", 409)
        t = time.perf_counter()
        try:
            bytez = Path(path).read_bytes()
        except OSError as exc:
            raise LabError(
                "UPLOAD_UNAVAILABLE",
                "Backend khong doc duoc file upload. File co the da bi he thong bao mat cach ly, xoa hoac chan truy cap. Khong the tiep tuc phan tich mau nay.",
                409,
            ) from exc
        if len(bytez) > settings.max_upload_bytes:
            raise LabError("FILE_TOO_LARGE", "Tệp vượt giới hạn kích thước.", 413)
        pe = validate_pe(bytez)
        validation_ms = (time.perf_counter() - t) * 1000
        emit(connection, {"status": "extracting"})
        t = time.perf_counter()
        vector, metadata, _ = extract(bytez, schema, parsed_pe=pe)
        del bytez
        timings = {"validation_ms": validation_ms, "extraction_ms": (time.perf_counter() - t) * 1000}
    else:
        request = FeatureRequest.model_validate(read_json(path, settings.max_upload_bytes))
        validate_feature_request(request, schema)
        vector = request.vector
        metadata = {"source_id": request.source_id, "feature_count": len(vector), "parser_status": "not_applicable",
                    "note": "Phân tích từ đặc trưng được cung cấp; không đọc PE gốc."}
        timings = {"extraction_ms": None, "extraction_reason": "Nguồn vector; không đọc PE gốc."}
    emit(connection, {"metadata": metadata, "schema_id": schema["schema_id"], "schema_hash": schema["schema_hash"], "timings": timings})
    if not model_id:
        timings["total_ms"] = (time.perf_counter() - started) * 1000
        return {"status": "completed", "metadata": metadata, "prediction": None,
                "notice": "Chỉ có metadata. Chưa có mô hình, chưa có nhãn hoặc điểm dự đoán.", "timings": timings,
                "explanation": {"status": "not_requested", "reason": "Chưa chọn model."}}
    emit(connection, {"status": "predicting"})
    registry = ModelRegistry(settings.model_dir, schema)
    directory, manifest = registry.require(model_id)
    t = time.perf_counter()
    model = load_native(directory, manifest)
    timings["model_load_ms"] = (time.perf_counter() - t) * 1000
    X, timings["vector_selection_ms"] = select_vector(vector, manifest)
    prediction = predict(model, manifest, X)
    timings["inference_ms"] = prediction["inference_ms"]
    emit(connection, {"prediction": prediction, "timings": timings, "status": "explaining", "explanation": {"status": "processing"}})
    try:
        explanation = explain_local(model, manifest, X, schema)
        timings["shap_ms"] = explanation["shap_ms"]
    except Exception:
        explanation = {"status": "failed", "error": {"code": "EXPLANATION_FAILED", "message": "Prediction đã có; TreeSHAP chưa tạo được giải thích hợp lệ."}}
        timings["shap_ms"] = None
    timings["total_ms"] = (time.perf_counter() - started) * 1000
    result = {"status": "completed", "prediction": prediction, "explanation": explanation, "metadata": metadata, "timings": timings}
    if settings.store_vector:
        result["vector"] = [float(x) for x in vector]
    return result


def extraction_worker(connection, path, schema, max_bytes):
    path = Path(path)
    if path.stat().st_size > max_bytes:
        raise LabError("FILE_TOO_LARGE", "Tệp vượt giới hạn trích xuất.", 413)
    vector, metadata, _ = extract(path.read_bytes(), schema)
    return {"vector": vector.tolist(), "metadata": metadata}


def validation_worker(connection, path, max_bytes):
    from .extraction import validate_pe
    path = Path(path)
    if path.stat().st_size > max_bytes:
        return {"status": "too_large"}
    bytez = path.read_bytes()
    observed = hashlib.sha256(bytez).hexdigest()
    if bytez.startswith(bytes([208, 207, 17, 224, 161, 177, 26, 225])):
        return {"status": "ole", "observed_sha256": observed}
    if not bytez.startswith(b"MZ"):
        return {"status": "not_pe", "observed_sha256": observed}
    try:
        pe = validate_pe(bytez)
        pe_type = ".NET" if len(pe.OPTIONAL_HEADER.DATA_DIRECTORY) > 14 and pe.OPTIONAL_HEADER.DATA_DIRECTORY[14].VirtualAddress else ("Win64" if pe.OPTIONAL_HEADER.Magic == 0x20B else "Win32")
        pe.close()
        return {"status": "valid_pe", "pe_type": pe_type, "observed_sha256": observed}
    except LabError as exc:
        if exc.code == "EXTRACTOR_NOT_READY":
            raise
        return {"status": "corrupt_pe", "code": exc.code, "observed_sha256": observed}


def equivalence_worker(connection, path, schema, repeats=3, atol=0.0, rtol=0.0):
    from .roundtrip import verify_file
    return verify_file(path, schema, repeats, atol, rtol)
