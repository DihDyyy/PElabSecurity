"""Cài đúng Python 3.11 x64; không xóa venv cũ hoặc tải mẫu/model."""
import argparse
import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path
from scripts.evidence import Run, check, save, sha256
from scripts.python_env import ROOT, check_venv, probe, require_target, target_path, venv_python

LOCKS = {"web": "requirements-web.lock", "runtime": "requirements-inference.lock", "dev": "requirements-dev.lock"}


def ensure_venv(target):
    require_target(probe(sys.executable))
    if target.exists():
        check_venv(target)
    else:
        venv.EnvBuilder(with_pip=True, system_site_packages=False).create(target)
        check_venv(target)
    return venv_python(target)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Cài PE Insight Lab từ locks; Python 3.11 x64, không tải mẫu.")
    p.add_argument("profile", nargs="?", choices=list(LOCKS), default="dev")
    p.add_argument("--venv", help="Venv mới/đã kiểm tra; tương đương PELAB_VENV, mặc định .venv")
    p.add_argument("--wheelhouse", type=Path, help="Wheelhouse đúng nền tảng và checksum, hoàn toàn offline")
    p.add_argument("--skip-frontend", action="store_true", help="Chỉ cài Python; không tính là nghiệm thu frontend")
    p.add_argument("--replace-schema", action="store_true", help="Chủ động thay schema khác; có thể làm model cũ không tương thích")
    p.add_argument("--ml-only", action="store_true", help="Dev: cài đúng locks để kiểm thử ML RAM; chưa cài thrember/inspect-schema/npm, không nhận web/extractor đã sẵn sàng")
    args = p.parse_args(argv)
    if args.ml_only and args.profile != "dev":
        p.error("--ml-only cần profile dev (pytest trong requirements-dev.lock).")
    run = Run()
    target = target_path(args.venv)
    existed = target.exists()
    try:
        python = ensure_venv(target)
        run.set("python311", check("passed", "PYTHON311_READY", "Interpreter/venv 3.11 x64 cô lập đã kiểm tra."))
        env = os.environ.copy()
        env.update(PYTHONUTF8="1", PIP_DISABLE_PIP_VERSION_CHECK="1", PIP_CACHE_DIR=str(target / ".pip-cache"))

        def execute(name, command, cwd=ROOT):
            result = run.command(name, command, cwd=cwd, timeout=1800, env=env)
            if result["exit_code"] != 0:
                raise RuntimeError(f"{name} thất bại. Xem {result['log']}; kiểm tra mạng/dependency. Không bỏ pip check hoặc nâng hàng loạt pins.")
            return result

        if args.wheelhouse:
            from scripts.wheelhouse import install_offline
            install_offline(args.wheelhouse.resolve(), "ml" if args.ml_only else args.profile, python, run, env)
        else:
            execute("install-build", [python, "-m", "pip", "install", "--no-deps", "-r", "requirements-build.lock"])
            execute("install-dependencies", [python, "-m", "pip", "install", "--no-deps", "-r", LOCKS[args.profile]])
            if args.profile != "web" and not args.ml_only:
                execute("install-thrember", [python, "-m", "pip", "install", "--no-deps", "--no-build-isolation", "-r", "requirements-thrember.lock"])
        execute("pip-check", [python, "-m", "pip", "check"])
        run.set("dependencies", check("passed", "PIP_CHECK_PASSED", "Đã cài locks và pip check thành công.", evidence=["pip-check.log"]))
        if args.ml_only:
            execute("verify-ml", [python, "-m", "scripts.verify_ml", "--output", run.directory / "ml-verification.json"])
        elif args.profile != "web":
            command = [python, "-m", "research.cli", "inspect-schema"]
            if args.replace_schema:
                command.append("--replace")
            execute("inspect-schema", command)
            execute("preflight", [python, "-m", "scripts.preflight", "--profile", args.profile, "--output", run.directory / "preflight.json"])
        if args.profile == "dev" and not args.skip_frontend and not args.ml_only:
            npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
            if not npm or not (ROOT / "frontend/src/main.tsx").is_file():
                raise ValueError("Dev cần Node >=22.12 và gói source có frontend/src. Gói runtime dùng setup.cmd runtime.")
            command = [npm, "ci", "--no-audit", "--no-fund"]
            if args.wheelhouse:
                command.append("--offline")
            execute("npm-ci", command, ROOT / "frontend")
        receipt = {"status": "passed", "profile": args.profile, "python": probe(python), "fresh_venv": not existed,
                   "locks": {f.name: sha256(f) for f in ROOT.glob("requirements-*.lock")},
                   "evidence": str(run.directory.relative_to(ROOT)), "frontend_skipped": args.skip_frontend or args.ml_only,
                   "ml_only": args.ml_only, "extractor_schema_verified": args.profile != "web" and not args.ml_only}
        save(target / "pelab-install.json", receipt)
        print("Cài đặt/kiểm tra thành công. Log: " + str(run.directory.relative_to(ROOT)))
        print("ML RAM đã kiểm tra riêng; cài dev đầy đủ trước khi nhận extractor sẵn sàng." if args.ml_only else "Dev: start-backend.cmd + start-frontend.cmd; demo: start-demo.cmd. Tiếp theo chạy scripts\\acceptance.cmd.")
        return 0
    except (ValueError, OSError, subprocess.SubprocessError, RuntimeError) as exc:
        run.set("installation", check("blocked" if "BLOCKED_ENVIRONMENT" in str(exc) else "failed", "SETUP_NOT_COMPLETE", str(exc)))
        print(str(exc) + "\nBằng chứng: " + str(run.directory.relative_to(ROOT)), file=sys.stderr)
        return 3 if "BLOCKED_ENVIRONMENT" in str(exc) else 2


if __name__ == "__main__":
    sys.exit(main())
