import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from .api import router
from .config import Settings
from .errors import LabError
from .experiments import ExperimentService
from .jobs import JobService
from .models import ModelRegistry
from .repository import Repository
from .schema import build_schema, load_schema

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


class InstanceLock:
    def __init__(self, path):
        self.file = Path(path).open("a+b")
        self.file.seek(0)
        self.file.write(b"0")
        self.file.flush()
        self.file.seek(0)
        try:
            import msvcrt
            msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            self.windows = True
        except ImportError:
            import fcntl
            fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.windows = False
        except OSError as exc:
            self.file.close()
            raise RuntimeError("Đã có backend khác sử dụng cùng PELAB_DATA_DIR. Chỉ chạy một Uvicorn worker.") from exc

    def close(self):
        self.file.seek(0)
        if self.windows:
            import msvcrt
            msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.file.fileno(), fcntl.LOCK_UN)
        self.file.close()


class BodyGuard:
    def __init__(self, app, limit, origins):
        self.app, self.limit, self.origins = app, limit, origins

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        origin = headers.get(b"origin", b"").decode(errors="replace")
        if origin and origin not in self.origins:
            return await JSONResponse({"error": {"code": "ORIGIN_REJECTED", "message": "Origin không được phép; mở ứng dụng tại localhost đã cấu hình."}}, 403)(scope, receive, send)
        try:
            if int(headers.get(b"content-length", b"0")) > self.limit:
                raise LabError("FILE_TOO_LARGE", "Request vượt giới hạn kích thước.", 413)
        except ValueError:
            return await JSONResponse({"error": {"code": "INVALID_REQUEST", "message": "Content-Length không hợp lệ."}}, 400)(scope, receive, send)
        except LabError as exc:
            return await JSONResponse({"error": exc.as_dict()}, exc.status)(scope, receive, send)
        size = 0
        async def guarded_receive():
            nonlocal size
            try:
                message = await asyncio.wait_for(receive(), timeout=30)
            except asyncio.TimeoutError as exc:
                raise LabError("UPLOAD_TIMEOUT", "Quá thời gian đọc request.", 408) from exc
            if message["type"] == "http.request":
                size += len(message.get("body", b""))
                if size > self.limit:
                    raise LabError("FILE_TOO_LARGE", "Request streaming vượt giới hạn kích thước.", 413)
            return message
        await self.app(scope, guarded_receive, send)


def create_app(settings=None):
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app):
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        lock = InstanceLock(settings.data_dir / "service.lock")
        try:
            app.state.settings = settings
            app.state.repository = Repository(settings.data_dir / "pelab.sqlite3")
            try:
                app.state.schema = await asyncio.to_thread(load_schema, settings.schema_file)
            except Exception:
                app.state.schema = None
            try:
                actual = await asyncio.to_thread(build_schema)
                if app.state.schema is None or actual["schema_hash"] != app.state.schema["schema_hash"]:
                    raise LabError("SCHEMA_MISMATCH", "Schema JSON khác implementation; chạy inspect-schema và kiểm tra model.", 409)
                app.state.extractor = {"ready": True, "reason": None, "equivalence_on_user_pe": "chưa kiểm chứng nếu chưa chạy verify-equivalence"}
            except LabError as exc:
                app.state.extractor = {"ready": False, "reason": exc.message, "code": exc.code}
            except Exception:
                app.state.extractor = {"ready": False, "reason": "Phụ thuộc trích xuất chưa hợp lệ; cài dependency locks.", "code": "EXTRACTOR_NOT_READY"}
            app.state.registry = ModelRegistry(settings.model_dir, app.state.schema)
            app.state.experiments = ExperimentService(settings.data_dir)
            app.state.jobs = JobService(settings, app.state.repository)
            app.state.jobs.start()
            try:
                yield
            finally:
                await asyncio.to_thread(app.state.jobs.close)
        finally:
            lock.close()

    app = FastAPI(title="PE Insight Lab API", version="1.0.0", description="Phân tích tĩnh PE; không thực thi nội dung mẫu.",
                  docs_url=None, redoc_url=None, openapi_url="/api/openapi.json", lifespan=lifespan)
    origins = ["http://127.0.0.1:8000"] + (["http://127.0.0.1:5173"] if settings.mode == "development" else [])
    app.add_middleware(BodyGuard, limit=settings.max_upload_bytes + 1024 * 1024, origins=origins)
    if settings.mode == "development":
        app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:5173"], allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type", "X-File-Name"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.exception_handler(LabError)
    async def lab_error(request, exc):
        return JSONResponse({"error": exc.as_dict()}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return JSONResponse({"error": {"code": "INVALID_REQUEST", "message": "Tham số request không hợp lệ; xem schema trong /api/openapi.json."}}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request, exc):
        return JSONResponse({"error": {"code": "INVALID_REQUEST" if exc.status_code != 404 else "NOT_FOUND", "message": "Request hoặc multipart không hợp lệ." if exc.status_code != 404 else "Không tìm thấy tài nguyên."}}, status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def unknown_error(request, exc):
        logging.getLogger("pelab.api").error("path=%s code=INTERNAL_ERROR type=%s", request.url.path, type(exc).__name__)
        return JSONResponse({"error": {"code": "INTERNAL_ERROR", "message": "Lỗi nội bộ; kiểm tra log local theo mã tác vụ."}}, status_code=500)

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
        return response

    app.include_router(router)
    assets = settings.frontend_dir / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path == "api" or path.startswith("api/") or "." in Path(path).name or ".." in Path(path).parts:
            return JSONResponse({"error": {"code": "NOT_FOUND", "message": "Không tìm thấy tài nguyên."}}, status_code=404)
        index = settings.frontend_dir / "index.html"
        if index.is_file():
            return FileResponse(index)
        return HTMLResponse("<html lang='vi'><meta charset='utf-8'><title>PE Insight Lab</title><h1>PE Insight Lab</h1><p>Backend đang chạy. Development: mở http://127.0.0.1:5173. Demo: chạy npm.cmd run build tại frontend trước.</p></html>")

    return app


app = create_app()
