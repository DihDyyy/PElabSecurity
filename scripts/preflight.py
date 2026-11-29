"""Preflight offline: Python, locks, native imports, schema/model/build, ML chỉ RAM."""
import argparse
import importlib.metadata as metadata
import json
import subprocess
import sys
from pathlib import Path
from scripts.evidence import ROOT, Run, check, save
from scripts.python_env import probe, require_target
from scripts.wheelhouse import PROFILE_LOCK, pins

NATIVE = ("numpy", "scipy", "sklearn", "lightgbm", "catboost", "shap", "pefile")


def inspect(profile="runtime", software_only=False, output=None, skip_ml=False):
    run = Run(Path(output).parent if output else None)
    target_ok = True
    try:
        require_target(probe(sys.executable))
        run.set("python311", check("passed", "PYTHON311_READY", "Đúng interpreter 3.11 x64."))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        target_ok = False
        run.set("python311", check("blocked", "BLOCKED_ENVIRONMENT", str(exc)))
    expected = pins(ROOT / PROFILE_LOCK[profile])
    actual, mismatch = {}, []
    for name, version in expected.items():
        try:
            actual[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            actual[name] = None
        if actual[name] != version:
            mismatch.append({"package": name, "expected": version, "actual": actual[name]})
    run.set("dependencies", check("passed" if not mismatch and target_ok else "blocked", "LOCKS_MATCH" if not mismatch and target_ok else "BLOCKED_ENVIRONMENT",
                                  "So sánh phiên bản cài thực tế với locks; không suy ra cài sạch từ một import thành công.", expected=expected, actual=actual, mismatches=mismatch))
    imports = {}
    if target_ok:
        modules = ("fastapi", "pydantic", "uvicorn", "numpy", "pefile") if profile == "web" else NATIVE
        for module in modules:
            result = run.command("import-" + module, [sys.executable, "-I", "-c", f"import {module}; print('IMPORT_OK')"], timeout=40)
            imports[module] = check("passed" if result["exit_code"] == 0 else "failed", "NATIVE_IMPORT", "Import thư viện thực trong process riêng.", result["command"], [result["log"]], exit_code=result["exit_code"])
    else:
        imports = {name: check("blocked", "BLOCKED_ENVIRONMENT", "Chưa có Python 3.11; không ép stack ML sang 3.14.") for name in NATIVE}
    run.value["native_imports"] = imports
    if target_ok:
        result = run.command("pip-check", [sys.executable, "-m", "pip", "check"], timeout=60)
        run.set("pip_check", check("passed" if result["exit_code"] == 0 else "failed", "DEPENDENCY_CONSISTENCY",
                                   "pip check toàn bộ môi trường hiện tại.", result["command"], [result["log"]]))
    else:
        run.set("pip_check", check("blocked", "BLOCKED_ENVIRONMENT", "Chưa chạy pip check của stack 3.11."))
    for algorithm in ("lightgbm", "catboost"):
        if skip_ml:
            item = check("not_run", "DEFERRED_TO_ACCEPTANCE_TESTS", "TreeSHAP sẽ được chạy riêng bằng hai test có tên trong acceptance.")
        elif not target_ok or mismatch or software_only:
            item = check("blocked", "BLOCKED_ENVIRONMENT", "Chưa đủ môi trường khóa Python 3.11 hoặc lượt này chỉ kiểm tra phần mềm; chưa chạy backend TreeSHAP.")
        elif profile == "web":
            item = check("not_run", "WEB_PROFILE", "Profile web không có stack ML.")
        else:
            command = [sys.executable, "-c", f"import json; from research.ml_checks import run_backend; print(json.dumps(run_backend('{algorithm}')))" ]
            result = run.command("ml-" + algorithm, command, timeout=180)
            item = check("passed" if result["exit_code"] == 0 else "failed", "ML_RAM_CONTRACT", "Model nhỏ chỉ RAM; không là bằng chứng chất lượng phát hiện mã độc.", command, [result["log"]], exit_code=result["exit_code"])
        run.set("ml_" + algorithm, item)
    try:
        from backend.pelab.config import Settings
        settings = Settings.from_env()
        built = (settings.frontend_dir / "index.html").is_file()
        run.set("frontend_build", check("passed" if built else "not_run", "BUILD_PRESENT" if built else "BUILD_REQUIRED", "Đường dẫn build theo project root.", built=built))
        if not target_ok or mismatch or profile == "web":
            run.set("schema_runtime", check("blocked", "BLOCKED_ENVIRONMENT", "Chưa chạy schema bằng stack khóa đầy đủ."))
            run.set("real_model", check("blocked", "MODEL_REQUIRED", "Chưa xác minh model native trong lượt preflight này."))
        else:
            from backend.pelab.schema import build_schema, load_schema
            from backend.pelab.models import ModelRegistry
            actual_schema = build_schema()
            configured = load_schema(settings.schema_file)
            if actual_schema["schema_hash"] != configured["schema_hash"]:
                raise ValueError("Schema cấu hình khác implementation. Không ghi đè tự động; kiểm tra --replace có chủ đích.")
            run.set("schema_runtime", check("passed", "SCHEMA_VERIFIED", "Schema từ nguồn/thư viện cài thật.", schema_id=actual_schema["schema_id"], schema_hash=actual_schema["schema_hash"], dimension=actual_schema["dimension"], versions=actual_schema["versions"]))
            entries = ModelRegistry(settings.model_dir, actual_schema).entries()
            state = "passed" if entries and all(m["status"] == "ready" for m in entries) else "failed" if entries else "blocked"
            run.set("real_model", check(state, "MODEL_REQUIRED" if not entries else "MODEL_REGISTRY", "Model thiếu không ngăn web khởi động; model nhỏ trong RAM không được đăng ký.", models=entries))
    except Exception as exc:
        run.set("schema_runtime", check("failed", "SCHEMA_NOT_READY", type(exc).__name__ + ": " + str(exc)))
    run.write()
    if output:
        save(output, run.value)
    return run.value


def main(argv=None):
    p = argparse.ArgumentParser(description="Preflight thật, không cần PE hoặc dữ liệu nghiên cứu.")
    p.add_argument("--profile", choices=list(PROFILE_LOCK), default="runtime")
    p.add_argument("--software-only", action="store_true", help="Ghi giới hạn môi trường, không chạy ML trên interpreter khác 3.11")
    p.add_argument("--output", type=Path)
    p.add_argument("--skip-ml", action="store_true", help="Chỉ dùng khi acceptance chạy riêng hai test ML; ghi not_run trong preflight")
    p.add_argument("--ml-only", action="store_true", help="Chạy nghiệm thu ML RAM riêng, không phụ thuộc thrember/schema/model registry")
    args = p.parse_args(argv)
    if args.ml_only or args.profile == "ml":
        if args.skip_ml or args.software_only:
            p.error("--ml-only không kết hợp --skip-ml/--software-only; thiếu môi trường sẽ ghi blocked.")
        from scripts.verify_ml import main as verify_main
        return verify_main(["--output", str(args.output)] if args.output else [])
    value = inspect(args.profile, args.software_only, args.output, args.skip_ml)
    print(json.dumps(value, ensure_ascii=False, indent=2))
    required = ["python311", "dependencies", "pip_check"] + ([] if args.profile == "web" else ["schema_runtime"] + ([] if args.skip_ml else ["ml_lightgbm", "ml_catboost"]))
    if any(item["status"] != "passed" for item in value["native_imports"].values()):
        return 3
    return 0 if all(value["checks"].get(k, {}).get("status") == "passed" for k in required) else 3


if __name__ == "__main__":
    sys.exit(main())
