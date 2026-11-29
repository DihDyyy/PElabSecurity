"""Wheelhouse thư viện Windows/Python 3.11 riêng; không đưa vào source/runtime zip."""
import argparse
import email
import importlib.metadata as metadata
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from scripts.evidence import ROOT, Run, check, save, sha256, utc
from scripts.python_env import probe, require_target

COMMIT = "0ef753e81d98bf209f71b03cd331dfc190b5b54d"
SOURCE_URL = "https://github.com/FutureComputing4AI/EMBER2024/archive/" + COMMIT + ".zip"
PROFILE_LOCK = {"web": "requirements-web.lock", "runtime": "requirements-inference.lock", "dev": "requirements-dev.lock", "ml": "requirements-dev.lock"}


def normalized(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def pins(path, seen=None):
    path = Path(path).resolve()
    seen = set() if seen is None else seen
    if path in seen:
        return {}
    seen.add(path)
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("-r "):
            rows = pins(path.parent / line[3:].strip(), seen)
        else:
            match = re.fullmatch(r"([a-zA-Z0-9_.-]+)==([^\s;]+)", line)
            if not match:
                raise ValueError("Lock phải gồm exact pins và -r local: " + path.name)
            rows = {normalized(match[1]): match[2]}
        for name, version in rows.items():
            if name in result and result[name] != version:
                raise ValueError("Pins mâu thuẫn: " + name)
            result[name] = version
    return result


def required_pins(profile):
    return {**pins(ROOT / "requirements-build.lock"), **pins(ROOT / PROFILE_LOCK[profile])}


def platform_id(info=None):
    info = info or probe(sys.executable)
    require_target(info)
    if os.name != "nt":
        raise ValueError("Wheelhouse này phải chuẩn bị/cài trên Windows x64, không lấy wheel Linux cho VM Windows.")
    return {"os": "win32", "architecture": "AMD64", "python": "3.11", "bits": 64}


def wheel_info(path):
    with zipfile.ZipFile(path) as archive:
        names = [n for n in archive.namelist() if n.endswith(".dist-info/METADATA")]
        if len(names) != 1:
            raise ValueError("Wheel không có một distribution metadata duy nhất.")
        meta = email.message_from_bytes(archive.read(names[0]))
        feature = archive.read("thrember/features.py") if "thrember/features.py" in archive.namelist() else None
        return {"name": normalized(meta["Name"]), "version": meta["Version"],
                "features_sha256": __import__("hashlib").sha256(feature).hexdigest() if feature is not None else None}


def dependency_issues(directory, by_name, info):
    # Parser thuộc build tooling hoặc pip full CPython; không chạy code trong wheel.
    try:
        from packaging.requirements import Requirement
        from packaging.specifiers import SpecifierSet
        from packaging.markers import default_environment
        from packaging.tags import cpython_tags, compatible_tags
        from packaging.utils import parse_wheel_filename
        from packaging.version import Version
    except ImportError:
        from pip._vendor.packaging.requirements import Requirement
        from pip._vendor.packaging.specifiers import SpecifierSet
        from pip._vendor.packaging.markers import default_environment
        from pip._vendor.packaging.tags import cpython_tags, compatible_tags
        from pip._vendor.packaging.utils import parse_wheel_filename
        from pip._vendor.packaging.version import Version
    version = ".".join(str(v) for v in info["version"][:3])
    env = default_environment()
    env.update(python_version="3.11", python_full_version=version, implementation_name="cpython", implementation_version=version,
               platform_python_implementation="CPython", os_name="nt", sys_platform="win32", platform_system="Windows", platform_machine="AMD64", extra="")
    supported = set(cpython_tags((3, 11), abis=["cp311"], platforms=["win_amd64"]))
    supported.update(compatible_tags((3, 11), interpreter="cp311", platforms=["win_amd64"]))
    issues, requirements = [], {}
    for package, row in by_name.items():
        try:
            name, file_version, _, tags = parse_wheel_filename(row["file"])
            if normalized(name) != package or file_version != Version(row["distribution"]["version"]) or not tags & supported:
                issues.append(package + ": filename/version/wheel tags không phù hợp Windows x64 CPython 3.11")
            with zipfile.ZipFile(Path(directory) / row["file"]) as archive:
                member = next(i for i in archive.infolist() if i.filename.endswith(".dist-info/METADATA"))
                if member.file_size > 2 * 1024 * 1024:
                    raise ValueError("metadata vượt 2 MiB")
                meta = email.message_from_bytes(archive.read(member))
            if meta.get("Requires-Python") and version not in SpecifierSet(meta["Requires-Python"]):
                issues.append(package + ": Requires-Python " + meta["Requires-Python"])
            requirements[package] = [Requirement(raw) for raw in meta.get_all("Requires-Dist", [])]
        except (ValueError, KeyError, StopIteration) as exc:
            issues.append(package + ": metadata không hợp lệ: " + str(exc))
    # Lan truyền extras trước khi kiểm tra closure; không bỏ dependency bắc cầu có marker extra.
    extras = {name: {""} for name in by_name}
    changed = True
    while changed:
        changed = False
        for package, rows in requirements.items():
            for req in rows:
                if req.marker is not None and not any(req.marker.evaluate({**env, "extra": ex}) for ex in extras[package]):
                    continue
                key = normalized(req.name)
                if key in extras:
                    previous = len(extras[key])
                    extras[key].update(req.extras)
                    changed = changed or len(extras[key]) != previous
    for package, rows in requirements.items():
        for req in rows:
            if req.marker is not None and not any(req.marker.evaluate({**env, "extra": ex}) for ex in extras[package]):
                continue
            dependency = by_name.get(normalized(req.name))
            if req.url:
                issues.append(package + ": dependency URL không được tự tải trong wheelhouse offline: " + req.name)
            elif dependency is None:
                issues.append(package + " thiếu dependency " + str(req))
            elif dependency["distribution"]["version"] not in req.specifier:
                issues.append(package + " không thỏa " + str(req) + "; có " + dependency["distribution"]["version"])
    return sorted(set(issues))


def verify(directory, profile, info=None):
    directory = Path(directory).resolve()
    info = info or probe(sys.executable)
    manifest = json.loads((directory / "wheelhouse-manifest.json").read_text(encoding="utf-8"))
    if manifest.get("platform") != platform_id(info):
        raise ValueError("Wheelhouse khác OS/kiến trúc/Python mục tiêu.")
    if manifest.get("format_version") != 1 or set(manifest.get("locks", {})) != {p.name for p in ROOT.glob("requirements-*.lock")}:
        raise ValueError("Wheelhouse phải ghi đầy đủ các lock của dự án.")
    for name, expected in manifest["locks"].items():
        if not (ROOT / name).is_file() or sha256(ROOT / name) != expected:
            raise ValueError("Lock của wheelhouse khác dự án: " + name)
    by_name, files = {}, set()
    for row in manifest["wheels"]:
        name = row["file"]
        if Path(name).name != name or "/" in name or "\\" in name or not name.endswith(".whl") or name in files:
            raise ValueError("Tên wheel không an toàn/trùng lặp.")
        files.add(name)
        path = directory / name
        if path.is_symlink() or sha256(path) != row["sha256"] or wheel_info(path) != row["distribution"]:
            raise ValueError("Checksum/metadata wheel không khớp: " + name)
        package = row["distribution"]["name"]
        if package in by_name:
            raise ValueError("Wheelhouse có nhiều phiên bản cùng package.")
        by_name[package] = row
    if {p.name for p in directory.iterdir()} != files | {"wheelhouse-manifest.json"}:
        raise ValueError("Wheelhouse có file ngoài danh sách đã kiểm toán.")
    expected = required_pins(profile)
    problems = ["thiếu pin đúng " + name + "==" + version for name, version in expected.items()
                if name not in by_name or by_name[name]["distribution"]["version"] != version]
    problems.extend(dependency_issues(directory, by_name, info))
    if problems:
        raise ValueError("WHEELHOUSE_INCOMPLETE_OR_INCOMPATIBLE: " + "; ".join(problems))
    if profile not in {"web", "ml"}:
        origin = manifest.get("thrember_source", {})
        if origin.get("commit") != COMMIT or origin.get("url") != SOURCE_URL or "thrember" not in by_name:
            raise ValueError("Thiếu provenance nguồn thrember đã ghim.")
        if by_name["thrember"]["distribution"]["features_sha256"] != origin.get("features_sha256"):
            raise ValueError("Source features.py trong wheel khác provenance.")
    return manifest, by_name


def prepare(directory, profile, run):
    platform = platform_id()
    if sys.prefix == sys.base_prefix:
        raise ValueError("Chuẩn bị wheelhouse từ venv đã setup; không sửa thư viện Python global.")
    directory = Path(directory).resolve()
    if directory.is_relative_to(ROOT):
        raise ValueError("Wheelhouse phải nằm ngoài repository/phát hành; thư viện native không phải mẫu phân tích.")
    if directory.exists() and any(directory.iterdir()):
        raise ValueError("Chọn thư mục wheelhouse rỗng mới; không xóa dữ liệu cũ.")
    directory.mkdir(parents=True, exist_ok=True)
    for name in ("setuptools", "setuptools-scm", "wheel", "packaging"):
        if metadata.version(name) != pins(ROOT / "requirements-build.lock")[normalized(name)]:
            raise ValueError("Build tooling khác lock; chạy setup trước.")
    for label, lock in (("build", "requirements-build.lock"), ("dependencies", PROFILE_LOCK[profile])):
        result = run.command("wheel-" + label, [sys.executable, "-m", "pip", "wheel", "--no-deps", "--only-binary=:all:", "--wheel-dir", directory, "-r", lock], timeout=1800)
        if result["exit_code"] != 0:
            raise ValueError("Chuẩn bị wheel thất bại; xem " + result["log"])
    origin = None
    if profile not in {"web", "ml"}:
        from backend.pelab.schema import official_module
        module = official_module()
        result = run.command("wheel-thrember", [sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--wheel-dir", directory, "-r", "requirements-thrember.lock"], timeout=1800)
        if result["exit_code"] != 0:
            raise ValueError("Không build được thư viện thrember từ nguồn ghim; xem " + result["log"])
        origin = {"commit": COMMIT, "url": SOURCE_URL, "features_sha256": sha256(module.__file__)}
    manifest = {"format_version": 1, "created_at": utc(), "profile": profile, "platform": platform,
                "locks": {p.name: sha256(p) for p in ROOT.glob("requirements-*.lock")},
                "thrember_source": origin, "wheels": [{"file": p.name, "sha256": sha256(p), "distribution": wheel_info(p)} for p in sorted(directory.glob("*.whl"))],
                "scope": "Thư viện chính thức; không chứa dữ liệu/mẫu PE để phân tích."}
    save(directory / "wheelhouse-manifest.json", manifest)
    verify(directory, profile)
    return manifest


def install_offline(directory, profile, python, run, env):
    manifest, by_name = verify(directory, profile, probe(python))
    required = required_pins(profile)
    if profile not in {"web", "ml"}:
        required["thrember"] = by_name["thrember"]["distribution"]["version"]
    rows = [f"{name}=={version} --hash=sha256:{by_name[name]['sha256']}" for name, version in sorted(required.items())]
    install_lock = run.directory / "offline-install.txt"
    install_lock.write_text("\n".join(rows) + "\n", encoding="utf-8")
    result = run.command("offline-install", [python, "-m", "pip", "install", "--no-index", "--no-deps", "--require-hashes", "--find-links", directory, "-r", install_lock], env=env, timeout=1800)
    if result["exit_code"] != 0:
        raise ValueError("Cài wheelhouse thất bại, xem " + result["log"])
    if profile not in {"web", "ml"}:
        # Không giả direct_url nguồn HTTP khi thực tế đã cài wheel local.
        info = subprocess.run([str(python), "-I", "-c", "import importlib.metadata as m; print(m.distribution('thrember').locate_file('thrember/features.py'))"], capture_output=True, text=True, encoding="utf-8", check=True)
        source = Path(info.stdout.strip())
        if sha256(source) != manifest["thrember_source"]["features_sha256"]:
            raise ValueError("Source đã cài không khớp wheelhouse.")
        save(source.parent / "pelab-source.json", {**manifest["thrember_source"], "wheel_sha256": by_name["thrember"]["sha256"],
              "wheelhouse_manifest_sha256": sha256(directory / "wheelhouse-manifest.json")})


def main(argv=None):
    p = argparse.ArgumentParser(description="Chuẩn bị/kiểm tra wheelhouse Windows x64 CPython 3.11, không có mẫu PE.")
    p.add_argument("action", choices=["prepare", "verify"])
    p.add_argument("--directory", type=Path, required=True)
    p.add_argument("--profile", choices=list(PROFILE_LOCK), default="runtime")
    p.add_argument("--metadata-only", action="store_true", help="Chỉ verify metadata cho target Windows x64/3.11; không chứng minh native imports/cài thành công")
    args = p.parse_args(argv)
    run = Run()
    try:
        if args.metadata_only and args.action != "verify":
            raise ValueError("--metadata-only chỉ dùng với verify.")
        target = {"version": [3, 11, 0], "bits": 64, "platform": "win-amd64"} if args.metadata_only else None
        value = prepare(args.directory, args.profile, run) if args.action == "prepare" else verify(args.directory, args.profile, target)[0]
        run.set("wheelhouse", check("passed", "WHEELHOUSE_METADATA_VERIFIED" if args.metadata_only else "WHEELHOUSE_VERIFIED",
            "Chỉ metadata/checksum/closure/tags cho target khai báo Windows x64/3.11; chưa cài hoặc import native." if args.metadata_only else "Metadata nền tảng/locks/checksum thư viện đã kiểm tra; chưa chứng minh native imports.",
            packages=len(value["wheels"]), metadata_only=args.metadata_only, native_imports_verified=False))
        print(json.dumps({"status": "passed", "packages": len(value["wheels"]), "manifest_sha256": sha256(args.directory / "wheelhouse-manifest.json"), "metadata_only": args.metadata_only, "native_imports_verified": False}, ensure_ascii=False))
        return 0
    except (ValueError, KeyError, OSError, subprocess.SubprocessError, metadata.PackageNotFoundError) as exc:
        run.set("wheelhouse", check("blocked" if "BLOCKED_ENVIRONMENT" in str(exc) else "failed", "WHEELHOUSE_NOT_READY", str(exc)))
        print(str(exc), file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
