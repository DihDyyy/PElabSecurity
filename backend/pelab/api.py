import asyncio
import json
import logging
import re
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote
import anyio
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import ValidationError
from .contracts import FeatureRequest, JobAccepted, Page, validate_feature_request
from .errors import LabError
from .reports import report
from .schema import build_schema
from .util import now

router = APIRouter(prefix="/api")
logger = logging.getLogger("pelab.api")


def detail(request, analysis_id):
    result = request.app.state.repository.get(analysis_id)
    if result is None:
        raise LabError("ANALYSIS_NOT_FOUND", "Không tìm thấy lần phân tích.", 404)
    return result


@router.get("/health", summary="Kiểm tra tiến trình")
def health():
    return {"status": "ok", "service": "PE Insight Lab", "time": now()}


@router.get("/readiness", summary="Khả năng phục vụ thực tế")
async def readiness(request: Request):
    state = request.app.state
    models = await asyncio.to_thread(state.registry.entries)
    runs = await asyncio.to_thread(state.experiments.list)
    ready_models = [m for m in models if m["status"] == "ready"]
    schema = state.schema
    return {"service_ready": True, "status": "ready" if ready_models and state.extractor["ready"] else "degraded",
            "mode": state.settings.mode, "environment": state.settings.environment,
            "extractor": state.extractor,
            "schema": {"ready": schema is not None, "id": schema["schema_id"] if schema else None,
                       "hash": schema["schema_hash"] if schema else None, "dimension": schema["dimension"] if schema else None,
                       "reason": None if schema else "Chạy inspect-schema sau khi cài phụ thuộc trích xuất."},
            "models": models, "inference_ready": bool(ready_models), "metadata_ready": state.extractor["ready"],
            "analyses": state.repository.counts(), "experiment_count": len(runs),
            "frontend": {"built": (state.settings.frontend_dir / "index.html").is_file(), "mode": state.settings.mode},
            "max_upload_bytes": state.settings.max_upload_bytes,
            "next_step": "Có thể phân tích với mô hình đã kiểm tra." if ready_models else "Chưa có mô hình. Có thể đọc phương pháp; chạy pipeline bằng dữ liệu riêng trước khi suy luận."}


@router.get("/schema")
def schema(request: Request):
    if request.app.state.schema is None:
        raise LabError("SCHEMA_NOT_READY", "Chưa có schema. Chạy inspect-schema sau khi cài phụ thuộc.", 503)
    return request.app.state.schema


@router.get("/models")
async def models(request: Request):
    return {"items": await asyncio.to_thread(request.app.state.registry.entries)}


async def limited_body(request, limit):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise LabError("FILE_TOO_LARGE", "Nội dung JSON vượt giới hạn kích thước.", 413)
        body.extend(chunk)
    return bytes(body)


@router.post("/analyses/features", response_model=JobAccepted, status_code=202)
async def create_features(request: Request):
    state = request.app.state
    try:
        raw = await asyncio.wait_for(limited_body(request, min(state.settings.max_upload_bytes, 2 * 1024 * 1024)), timeout=30)
        payload = FeatureRequest.model_validate_json(raw)
    except asyncio.TimeoutError as exc:
        raise LabError("UPLOAD_TIMEOUT", "Quá thời gian đọc JSON.", 408) from exc
    except ValidationError as exc:
        raise LabError("INVALID_FEATURE_JSON", "JSON đặc trưng không hợp lệ. Cần vector số hữu hạn, thứ tự/schema, model_id và provenance đầy đủ.", 422) from exc
    if state.schema is None:
        raise LabError("SCHEMA_NOT_READY", "Chưa có schema để kiểm tra vector.", 503)
    validate_feature_request(payload, state.schema)
    await asyncio.to_thread(state.registry.require, payload.model_id)
    state.jobs.reserve()
    path = state.settings.temp_dir / (uuid.uuid4().hex + ".upload")
    submitted = False
    try:
        async with await anyio.open_file(path, "wb") as f:
            await f.write(raw)
        result = state.jobs.submit_reserved(path, "features", payload.source_id, payload.model_id, payload.provenance.model_dump())
        submitted = True
        return result
    finally:
        if not submitted:
            state.jobs.cleanup(path)
            state.jobs.release()


@router.post("/analyses", response_model=JobAccepted, status_code=202,
             openapi_extra={"requestBody": {"required": True, "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}, "multipart/form-data": {"schema": {"type": "object", "properties": {"file": {"type": "string", "format": "binary"}}, "required": ["file"]}}}}})
async def create_pe(request: Request, model_id: str | None = Query(default=None, max_length=120), known_benign: bool = False):
    state = request.app.state
    if not state.extractor["ready"]:
        raise LabError("EXTRACTOR_NOT_READY", state.extractor["reason"], 503)
    if state.settings.environment == "host-known-benign" and not known_benign:
        raise LabError("HOST_INPUT_POLICY", "Trên máy thật chỉ tiếp nhận tệp do người vận hành xác nhận đã biết lành tính. Tệp chưa rõ/mã độc cần VM.", 422)
    if model_id:
        await asyncio.to_thread(state.registry.require, model_id)
    state.jobs.reserve()
    path = state.settings.temp_dir / (uuid.uuid4().hex + ".upload")
    name = unquote(request.headers.get("x-file-name", "Tệp PE"))
    submitted, upload, multipart_parser = False, None, None
    try:
        size = 0
        async with await anyio.open_file(path, "wb") as output:
            if request.headers.get("content-type", "").startswith("multipart/form-data"):
                try:
                    from starlette.formparsers import MultiPartParser, MultiPartException
                    from python_multipart.exceptions import MultipartParseError
                    multipart_parser = MultiPartParser(request.headers, request.stream(), max_files=1, max_fields=0, max_part_size=state.settings.max_upload_bytes)
                    form = await asyncio.wait_for(multipart_parser.parse(), timeout=30)
                except (AssertionError, ImportError) as exc:
                    raise LabError("DEPENDENCY_NOT_READY", "Cần cài python-multipart theo lock để nhận multipart.", 503) from exc
                except asyncio.TimeoutError as exc:
                    raise LabError("UPLOAD_TIMEOUT", "Quá thời gian đọc multipart; tệp spool đã được đóng.", 408) from exc
                except (MultiPartException, MultipartParseError) as exc:
                    raise LabError("INVALID_UPLOAD", "Multipart không hợp lệ hoặc vượt số trường/tệp cho phép.", 422) from exc
                upload = form.get("file")
                if upload is None or not hasattr(upload, "read"):
                    raise LabError("INVALID_UPLOAD", "Multipart phải có đúng một trường file.", 422)
                name = upload.filename or name
                while chunk := await upload.read(64 * 1024):
                    size += len(chunk)
                    if size > state.settings.max_upload_bytes:
                        raise LabError("FILE_TOO_LARGE", "Tệp vượt giới hạn tải lên.", 413)
                    await output.write(chunk)
            else:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > state.settings.max_upload_bytes:
                        raise LabError("FILE_TOO_LARGE", "Tệp vượt giới hạn tải lên.", 413)
                    await output.write(chunk)
        if not size:
            raise LabError("INVALID_PE", "Tệp rỗng không phải PE.", 422)
        display_name = re.sub(r"[\x00-\x1f\x7f]", "", str(name))[:200] or "Tệp PE"
        provenance = {"source": "operator-upload", "environment": state.settings.environment, "received_at": now(), "known_benign_attestation": known_benign, "analysis_location": "backend-local"}
        result = state.jobs.submit_reserved(path, "pe", display_name, model_id, provenance)
        submitted = True
        return result
    finally:
        try:
            try:
                if upload:
                    await upload.close()
            finally:
                if multipart_parser is not None:
                    # Đóng mọi spool, kể cả receive timeout/BodyGuard/CancelledError.
                    for spool in multipart_parser._files_to_close_on_error:
                        try:
                            spool.close()
                        except OSError:
                            logger.warning("code=MULTIPART_CLOSE_FAILED")
        finally:
            if not submitted:
                try:
                    state.jobs.cleanup(path)
                finally:
                    state.jobs.release()


@router.get("/analyses", response_model=Page)
def analyses(request: Request, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
             q: str | None = Query(None, max_length=200), model_id: str | None = Query(None, max_length=120),
             status: str | None = Query(None, max_length=30), label: int | None = Query(None, ge=0, le=1),
             since: str | None = None, until: str | None = None):
    for date in (since, until):
        if date:
            try:
                datetime.fromisoformat(date)
            except ValueError as exc:
                raise LabError("INVALID_DATE", "Thời gian lọc cần định dạng ISO 8601.", 422) from exc
    return request.app.state.repository.list(page, page_size, q, model_id, status, label, since, until)


@router.get("/analyses/{analysis_id}")
def analysis(request: Request, analysis_id: str):
    return detail(request, analysis_id)


@router.get("/analyses/{analysis_id}/explanation")
def explanation(request: Request, analysis_id: str):
    return detail(request, analysis_id).get("explanation", {"status": "pending"})


@router.delete("/analyses/{analysis_id}", status_code=204)
def delete_analysis(request: Request, analysis_id: str):
    try:
        if not request.app.state.repository.delete(analysis_id):
            raise LabError("ANALYSIS_NOT_FOUND", "Không tìm thấy lần phân tích.", 404)
    except ValueError as exc:
        raise LabError("JOB_ACTIVE", "Chờ tác vụ kết thúc trước khi xóa metadata/kết quả.", 409) from exc
    return Response(status_code=204)


@router.get("/analyses/{analysis_id}/report")
def export_report(request: Request, analysis_id: str, format: str = Query("json", pattern="^(json|csv|html)$")):
    body, media = report(detail(request, analysis_id), format)
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="pe-insight-{analysis_id}.{format}"', "X-Content-Type-Options": "nosniff"})


@router.get("/experiments")
def experiments(request: Request):
    return {"items": request.app.state.experiments.list()}


@router.get("/experiments/{run_id}")
def experiment(request: Request, run_id: str):
    return request.app.state.experiments.get(run_id)
