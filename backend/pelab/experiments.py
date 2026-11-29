import re
from pathlib import Path
from .errors import LabError
from .util import read_json


class ExperimentService:
    def __init__(self, data_dir):
        self.directory = Path(data_dir) / "experiments"

    def list(self):
        if not self.directory.exists():
            return []
        result = []
        for path in sorted(self.directory.glob("*/result.json"), reverse=True):
            if path.parent.is_symlink() or path.is_symlink():
                continue
            try:
                run = read_json(path)
                if run.get("producer") == "pe-insight-lab/research-v1" and run.get("run_id") == path.parent.name:
                    result.append({k: run.get(k) for k in ("run_id", "kind", "created_at", "dataset", "model_id", "status", "source_run_id")})
            except (ValueError, OSError):
                continue
        return result

    def get(self, run_id):
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,120}", run_id):
            raise LabError("RUN_NOT_FOUND", "Run ID không hợp lệ.", 404)
        path = self.directory / run_id / "result.json"
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
            raise LabError("RUN_NOT_FOUND", "Chưa có kết quả thực nghiệm này.", 404)
        result = read_json(path)
        if result.get("producer") != "pe-insight-lab/research-v1" or result.get("run_id") != run_id:
            raise LabError("RUN_INVALID", "Kết quả không có provenance của pipeline.", 409)
        return result
