"""Nghiệm thu lặp lại, tách phần mềm khỏi ML/dữ liệu/VM và giữ log theo run."""
import argparse
import json
import os
import shutil
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from scripts.evidence import ROOT, Run, check, save, sha256


def junit(path):
    suites = ET.parse(path).getroot()
    if suites.tag == "testsuite":
        suites = [suites]
    return {key: sum(int(s.get(key, 0)) for s in suites) for key in ("tests", "failures", "errors", "skipped")}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-dir", type=Path, help="Thư mục evidence riêng; không ghi đè báo cáo của lượt trước")
    p.add_argument("--profile", choices=["dev", "runtime"], default="dev")
    p.add_argument("--software-only", action="store_true", help="Cho phép kiểm tra độc lập trên interpreter hiện có; không nghiệm thu stack ML")
    p.add_argument("--skip-frontend", action="store_true", help="Runtime không chứa frontend source/node_modules; chỉ smoke bản build")
    p.add_argument("--skip-http", action="store_true", help="Ghi not_run; hữu ích khi cổng đang do người dùng sử dụng")
    p.add_argument("--runtime-package", type=Path, help="Kiểm toán và thử relocation ZIP đã xuất; không cài venv trong lượt relocation")
    args = p.parse_args(argv)
    run = Run(args.run_dir)
    env = os.environ.copy()
    env.update(PYTHONUTF8="1", DO_NOT_TRACK="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("PYTHONOPTIMIZE", None)
    print("Bằng chứng lượt này: " + str(run.directory), flush=True)
    preflight_file = run.directory / "preflight.json"
    command = [sys.executable, "-m", "scripts.preflight", "--profile", args.profile, "--skip-ml", "--output", preflight_file]
    if args.software_only:
        command.append("--software-only")
    result = run.command("preflight-command", command, timeout=240, env=env)
    preflight = json.loads(preflight_file.read_text(encoding="utf-8")) if preflight_file.is_file() else {"checks": {}}
    # Preflight ghi riêng file và status; nạp lại để không mất những mục vừa ghi.
    run = Run(run.directory)
    run.value["native_imports"] = preflight.get("native_imports", {})
    for key, item in preflight["checks"].items():
        if not key.startswith("ml_"):
            run.set(key, item)
    ready = result["exit_code"] == 0 and not args.software_only
    receipt = Path(sys.prefix) / "pelab-install.json"
    try:
        value = json.loads(receipt.read_text(encoding="utf-8"))
        matching = value["locks"] == {f.name: sha256(f) for f in ROOT.glob("requirements-*.lock")}
        clean = ready and value["status"] == "passed" and value["fresh_venv"] and matching and value["python"]["version"][:2] == [3, 11]
        run.set("python311_clean_install", check("passed" if clean else "blocked", "CLEAN_INSTALL_RECEIPT" if clean else "CLEAN_INSTALL_NOT_VERIFIED",
                                               "Cài sạch chỉ được nhận khi setup tạo venv mới, cài locks và preflight đúng stack.", evidence=[str(receipt)], receipt=value))
    except (OSError, ValueError, KeyError):
        # Giữ nguyên bằng chứng network failure nếu đã có trong run môi trường.
        if "python311_clean_install" not in run.value["checks"]:
            run.set("python311_clean_install", check("blocked", "BLOCKED_ENVIRONMENT", "Chưa có receipt cài sạch Python 3.11; xem setup/preflight."))

    def execute(name, command, cwd=ROOT, timeout=300, xml=None):
        result = run.command(name, command, cwd=cwd, timeout=timeout, env=env)
        counts = junit(xml) if xml and Path(xml).is_file() else None
        passed = result["exit_code"] == 0 and (xml is None or (counts is not None and counts["tests"] > 0
                 and not any(counts[k] for k in ("failures", "errors", "skipped"))
                 and (not name.startswith("ml_") or counts["tests"] == 1)))
        run.set(name, check("passed" if passed else "failed", "SOFTWARE_CHECK", "Kết quả của lệnh thực tế; không phải chất lượng mô hình PE.",
                            result["command"], [result["log"]] + ([str(xml)] if xml else []), exit_code=result["exit_code"], counts=counts))
        print(name + ": " + ("passed" if passed else "failed"), flush=True)

    if (ROOT / "tests").is_dir():
        xml = run.directory / "backend-tests.xml"
        execute("backend_tests", [sys.executable, "-m", "pytest", "-m", "not ml", "-q", "--tb=short",
                                  "--basetemp=" + str(run.directory / ("pytest-" + uuid.uuid4().hex)), "--junitxml=" + str(xml)], xml=xml)
    else:
        run.set("backend_tests", check("not_run", "SOURCE_PACKAGE_REQUIRED", "Gói runtime không chứa tests; chạy acceptance ở gói source để kiểm thử toàn bộ."))
    for algorithm in ("lightgbm", "catboost"):
        if not ready:
            run.set("ml_" + algorithm, check("blocked", "BLOCKED_ENVIRONMENT", "Chưa có Python 3.11/dependencies đúng khóa hoặc lượt software-only. Không chạy/skip test để báo đạt."))
        elif (ROOT / "tests").is_dir():
            xml = run.directory / ("ml-" + algorithm + ".xml")
            name = "tests/test_extraction_and_shap.py::test_real_small_tree_shap_in_ram_only[" + algorithm + "]"
            execute("ml_" + algorithm, [sys.executable, "-m", "pytest", name, "-q", "--tb=short", "--junitxml=" + str(xml)], xml=xml, timeout=180)
        else:
            execute("ml_" + algorithm, [sys.executable, "-c", "import json; from research.ml_checks import run_backend; print(json.dumps(run_backend('" + algorithm + "')))"], timeout=180)
    if args.skip_frontend:
        for name in ("frontend_tests", "frontend_build"):
            run.set(name, check("not_run", "FRONTEND_BUILD_ONLY", "Không chạy frontend source; smoke API/SPA kiểm tra tài nguyên build."))
    else:
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        if not npm:
            run.set("frontend_tests", check("blocked", "NODE_REQUIRED", "Cần Node/npm để kiểm thử và build frontend source."))
            run.set("frontend_build", check("blocked", "NODE_REQUIRED", "Chưa build trong lượt này."))
        else:
            execute("frontend_tests", [npm, "test", "--", "--reporter=json", "--outputFile=" + str(run.directory / "frontend-tests.json")], ROOT / "frontend")
            execute("frontend_build", [npm, "run", "build"], ROOT / "frontend")
    if args.skip_http:
        run.set("api_spa_smoke", check("not_run", "HTTP_NOT_RUN", "Đã chủ động bỏ lượt HTTP; không tính là đạt smoke."))
    else:
        command = [sys.executable, "-m", "scripts.http_smoke", "--output", run.directory / "http-smoke.json"]
        if not args.skip_frontend:
            command.append("--proxy")
        execute("api_spa_smoke", command, timeout=80)
    if args.runtime_package:
        execute("runtime_relocation", [sys.executable, "-m", "scripts.portable_check", "--package", args.runtime_package,
                                        "--output", run.directory / "portable-check.json"], timeout=90)
    else:
        run.set("runtime_relocation", check("not_run", "PACKAGE_REQUIRED", "Chạy lại với --runtime-package sau khi export runtime."))
    for key, code, reason in (
        ("pe_roundtrip", "PE_INPUT_REQUIRED", "Chưa có PE riêng được cung cấp rõ ràng để chạy roundtrip thật."),
        ("training", "DATA_REQUIRED", "Chưa có dữ liệu DikeDataset có provenance; không tạo model thay thế."),
        ("global_shap", "MODEL_REQUIRED", "Cần model thật và tập phân tích được chỉ định."),
        ("ablation", "DATA_REQUIRED", "Cần dữ liệu/split/model full để huấn luyện lại."),
        ("reduction", "DATA_REQUIRED", "Cần training/validation thật; chưa đo tiêu chí."),
        ("independent_evaluation", "DATA_REQUIRED", "Cần model đã chốt và EMBER2024 PE riêng, đã khử trùng."),
        ("latency", "MODEL_REQUIRED", "Chưa có model và đầu vào thật để đo latency."),
        ("offline_wheelhouse", "BLOCKED_ENVIRONMENT", "Chuẩn bị/verify wheelhouse phải thực hiện trên Windows/Python 3.11 có mạng."),
        ("vmware", "VMWARE_NOT_RUN", "Không có lượt chạy VMware; relocation không thay thế nghiệm thu VM."),
    ):
        if key not in run.value["checks"]:
            run.set(key, check("not_run" if key == "vmware" else "blocked", code, reason))
    run.write()
    print("Trạng thái chi tiết: " + str(run.path))
    required = ["backend_tests", "frontend_tests", "frontend_build", "api_spa_smoke"] if args.profile == "dev" else ["api_spa_smoke"]
    if args.skip_frontend:
        required = [k for k in required if not k.startswith("frontend_")]
    if args.skip_http:
        required = [k for k in required if k != "api_spa_smoke"]
    if any(run.value["checks"].get(k, {}).get("status") != "passed" for k in required):
        return 2
    if not args.software_only and any(run.value["checks"].get(k, {}).get("status") != "passed" for k in ("python311", "dependencies", "pip_check", "schema_runtime", "ml_lightgbm", "ml_catboost")):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
