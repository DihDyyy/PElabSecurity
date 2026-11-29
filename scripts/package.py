import hashlib
import json
import re
import struct
import zipfile
from pathlib import Path, PurePosixPath
from backend.pelab.config import ROOT, Settings
from backend.pelab.util import now, read_json, write_json

ROOT_FILES = ["README.md", "DESIGN.md", ".gitignore", ".env.example", "pyproject.toml", "requirements-web.lock", "requirements-inference.lock", "requirements-research.lock", "requirements-thrember.lock", "requirements-dev.lock", "requirements-build.lock"]
FORBIDDEN_SUFFIXES = {".exe", ".dll", ".sys", ".scr", ".com", ".msi", ".docm", ".xlsm", ".ole", ".joblib", ".pkl", ".pickle", ".upload", ".npz", ".npy", ".dat", ".sqlite", ".sqlite3", ".7z", ".rar", ".zip", ".gz", ".tar", ".bin"}


def content_issues(name, data):
    issues = []
    suffix = PurePosixPath(name).suffix.lower()
    if suffix in FORBIDDEN_SUFFIXES:
        issues.append("đuôi file không được phát hành")
    if PurePosixPath(name).name.startswith(".env") and PurePosixPath(name).name != ".env.example":
        issues.append("cấu hình môi trường riêng")
    if data.startswith(bytes([208, 207, 17, 224, 161, 177, 26, 225])):
        issues.append("OLE compound document")
    # Quét PE cả ở đầu file và nhúng tại offset bất kỳ; không chỉ lọc đuôi.
    offset = 0
    while (offset := data.find(b"MZ", offset)) >= 0:
        if offset == 0:
            issues.append("nội dung bắt đầu bằng MZ")
        if offset + 64 <= len(data):
            pe_offset = struct.unpack_from("<I", data, offset + 60)[0]
            end = offset + pe_offset
            if pe_offset >= 64 and data[end:end + 4] == b"PE\x00\x00":
                issues.append("chữ ký PE nhúng")
        offset += 2
    if data.startswith((b"PK\x03\x04", b"7z\xbc\xaf", b"Rar!", b"\x1f\x8b")):
        issues.append("archive lồng bên trong gói")
    if suffix not in {".cbm"}:
        if re.search(rb"[A-Za-z0-9+/]{2048,}={0,2}", data) or re.search(rb"(?:\\x[0-9a-fA-F]{2}){512,}", data):
            issues.append("chuỗi mã hóa dài cần kiểm toán, không tự cho qua")
    if re.search(rb"[A-Za-z]:[\\/]Users[\\/]", data):
        issues.append("đường dẫn tài khoản Windows riêng")
    if str(ROOT).encode() in data or str(ROOT).replace("\\", "/").encode() in data:
        issues.append("đường dẫn máy xây dựng")
    return sorted(set(issues))


def scan_package(path, require_manifest=False):
    issues, files = [], []
    with zipfile.ZipFile(path) as archive:
        if len(set(n.casefold() for n in archive.namelist())) != len(archive.namelist()):
            issues.append({"file": "archive", "reasons": ["entry trùng hoặc khác nhau chỉ bởi hoa/thường trên Windows"]})
        for entry in archive.infolist():
            pure = PurePosixPath(entry.filename)
            if pure.is_absolute() or ".." in pure.parts or "\\" in entry.filename or ":" in entry.filename:
                issues.append({"file": entry.filename, "reasons": ["đường dẫn archive không hợp lệ"]})
                continue
            if entry.file_size > 512 * 1024 * 1024:
                issues.append({"file": entry.filename, "reasons": ["entry vượt giới hạn kiểm toán"]})
                continue
            data = archive.read(entry)
            reasons = content_issues(entry.filename, data)
            if reasons:
                issues.append({"file": entry.filename, "reasons": reasons})
            files.append({"path": entry.filename, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        present = "package-manifest.json" in archive.namelist()
        if require_manifest and not present:
            issues.append({"file": "archive", "reasons": ["thiếu package-manifest.json"]})
        if present:
            manifest = json.loads(archive.read("package-manifest.json"))
            expected = {f["path"]: f for f in manifest["files"]}
            measured = {f["path"]: f for f in files if f["path"] != "package-manifest.json"}
            if expected != measured or len(expected) != len(manifest["files"]):
                issues.append({"file": "package-manifest.json", "reasons": ["nội dung/checksum khác manifest hoặc entry trùng"]})
    report = {"status": "passed" if not issues else "failed", "checked_at": now(), "files_checked": len(files), "issues": issues,
              "package_sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(), "package_bytes": Path(path).stat().st_size,
              "manifest_verified": present,
              "checks": ["allowlist export", "archive paths/duplicates", "manifest checksums when present", "PE signatures including embedded offsets", "OLE", "nested archives", "long encoded strings", "private environment/path patterns"],
              "limit": "Kiểm toán nội dung/chữ ký không phải bằng chứng toán học phát hiện mọi encoding tùy ý."}
    if issues:
        raise ValueError("Gói không đạt kiểm toán: " + str(issues[:10]))
    return report


def export_package(output, runtime=False, include_models=None):
    selected = {}
    def add(path, name=None):
        path = Path(path)
        if path.is_symlink():
            raise ValueError("Không đóng gói symlink: " + path.name)
        if path.is_file():
            selected[name or path.relative_to(ROOT).as_posix()] = path
    for name in ROOT_FILES:
        if not (ROOT / name).is_file():
            raise ValueError("Thiếu file bắt buộc khi đóng gói: " + name)
        add(ROOT / name)
    for folder in ("backend", "research", "configs", "scripts", "docs", *(() if runtime else ("tests",))):
        for path in (ROOT / folder).rglob("*"):
            if "__pycache__" not in path.parts and path.suffix not in {".pyc", ".tmp"}:
                add(path)
    for folder in ("data", "models", "artifacts"):
        add(ROOT / folder / "README.md")
    for name in ("package.json", "package-lock.json", "tsconfig.json", "vite.config.ts", "index.html"):
        if not (ROOT / "frontend" / name).is_file():
            raise ValueError("Thiếu frontend contract/lock: " + name)
        add(ROOT / "frontend" / name)
    if runtime:
        if not (ROOT / "frontend/dist/index.html").is_file():
            raise ValueError("Chưa build frontend. Chạy scripts/build.cmd trước khi xuất runtime.")
        for path in (ROOT / "frontend/dist").rglob("*"):
            add(path)
    else:
        if not (ROOT / "frontend/src/main.tsx").is_file():
            raise ValueError("Gói source cần có frontend/src/main.tsx.")
        for path in (ROOT / "frontend/src").rglob("*"):
            add(path)
    settings = Settings.from_env()
    if settings.schema_file.is_file():
        add(settings.schema_file, "configs/pe_fusion5_v1.json")
    if include_models:
        from backend.pelab.schema import load_schema
        from backend.pelab.models import ModelRegistry, inspect_artifact
        schema = load_schema(settings.schema_file)
        registry = ModelRegistry(settings.model_dir, schema)
        for model_id in include_models:
            directory, _ = registry.require(model_id)
            manifest, _ = inspect_artifact(directory, schema)
            for name in (manifest.native_file, "manifest.json", "schema.json", "training_data.json"):
                add(directory / name, f"models/{model_id}/{name}")
    contents = {}
    for name, path in sorted(selected.items()):
        data = path.read_bytes()
        reasons = content_issues(name, data)
        if reasons:
            raise ValueError(f"Không đóng gói {name}: {', '.join(reasons)}")
        contents[name] = data
    if runtime:
        html = contents["frontend/dist/index.html"].decode("utf-8")
        for ref in re.findall(r'(?:src|href)="([^"]+)"', html):
            if ref.startswith(("http:", "https:", "//")):
                raise ValueError("Frontend có tài nguyên từ xa.")
            if ref.startswith("/assets/") and "frontend/dist" + ref not in contents:
                raise ValueError("Frontend thiếu asset trong runtime.")
    manifest = {"format_version": 1, "kind": "runtime" if runtime else "source", "created_at": now(),
                "included_model_ids": include_models or [], "samples_included": False,
                "files": [{"path": k, "sha256": hashlib.sha256(v).hexdigest(), "size": len(v)} for k, v in contents.items()]}
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in contents.items():
            archive.writestr(name, data)
        archive.writestr("package-manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    result = scan_package(output, require_manifest=True)
    write_json(output.with_suffix(".audit.json"), result)
    return {**result, "package": output.name, "kind": manifest["kind"], "included_model_ids": include_models or []}
