import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from .util import digest

ROOT = Path(__file__).resolve().parents[2]


def relative_path(value):
    path = Path(value).expanduser()
    return (ROOT / path).resolve() if not path.is_absolute() else path.resolve()


@dataclass(frozen=True)
class Settings:
    mode: str
    data_dir: Path
    model_dir: Path
    schema_file: Path
    max_upload_bytes: int
    timeout_seconds: float
    workers: int
    max_queued: int
    environment: str
    store_vector: bool

    @classmethod
    def from_env(cls):
        try:
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env", override=False)
        except ImportError:
            # .env là tiện ích tùy chọn; các biến môi trường vẫn hoạt động.
            if (ROOT / ".env").exists():
                raise ValueError("Cần cài python-dotenv để đọc .env; hoặc đặt biến môi trường trực tiếp.")
        mode = os.getenv("PELAB_MODE", "development")
        environment = os.getenv("PELAB_ENVIRONMENT", "host-known-benign")
        if mode not in {"development", "demo"}:
            raise ValueError("PELAB_MODE phải là development hoặc demo.")
        if environment not in {"host-known-benign", "vm-isolated"}:
            raise ValueError("PELAB_ENVIRONMENT phải là host-known-benign hoặc vm-isolated.")
        size = int(os.getenv("PELAB_MAX_UPLOAD_MIB", "20"))
        timeout = float(os.getenv("PELAB_TIMEOUT_SECONDS", "120"))
        workers = int(os.getenv("PELAB_WORKERS", "2"))
        queued = int(os.getenv("PELAB_MAX_QUEUED", "8"))
        if not 1 <= size <= 256 or not 0.1 <= timeout <= 3600 or not 1 <= workers <= 8 or not 0 <= queued <= 100:
            raise ValueError("Giới hạn upload, timeout, workers hoặc hàng đợi không hợp lệ.")
        return cls(mode, relative_path(os.getenv("PELAB_DATA_DIR", "data")),
                   relative_path(os.getenv("PELAB_MODEL_DIR", "models")),
                   relative_path(os.getenv("PELAB_SCHEMA_FILE", "configs/pe_fusion5_v1.json")),
                   size * 1024 * 1024, timeout, workers, queued, environment,
                   os.getenv("PELAB_STORE_VECTOR", "false").lower() == "true")

    @property
    def temp_dir(self):
        path = Path(os.getenv("UPLOAD_TMP_DIR") or r"E:\PEInsightData\tmp")
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def frontend_dir(self):
        return ROOT / "frontend" / "dist"
