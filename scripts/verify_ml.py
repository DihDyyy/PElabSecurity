"""Nghiệm thu riêng hai backend TreeSHAP trên số trong RAM, không cần PE/schema runtime."""
import argparse
import importlib.metadata as metadata
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from scripts.evidence import ROOT, Run, check, save
from scripts.python_env import PROBE, check_venv, probe
from scripts.wheelhouse import pins

BASE_PACKAGES = ("numpy", "pefile", "shap", "scikit-learn", "scipy", "pandas", "numba", "llvmlite",
                 "slicer", "cloudpickle", "packaging", "tqdm", "matplotlib", "pytest")
ALGORITHMS = ("lightgbm", "catboost")
NODE_IDS = {name: "tests/test_extraction_and_shap.py::test_real_small_tree_shap_in_ram_only[" + name + "]" for name in ALGORITHMS}


def junit_counts(path):
    tree = ET.parse(path).getroot()
    suites = [tree] if tree.tag == "testsuite" else tree.findall("testsuite")
    return {key: sum(int(s.get(key, 0)) for s in suites) for key in ("tests", "failures", "errors", "skipped")}


def inspect(output=None, run=None, regression=False):
    run = run or Run()
    expected = pins(ROOT / "requirements-dev.lock")
    actual = {}
    for name in (*BASE_PACKAGES, *ALGORITHMS):
        try:
            actual[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            actual[name] = None
    run.value.update(scope="ml_ram_contract_not_pe_quality", expected_ml_versions={n: expected[n] for n in actual},
                     observed_distribution_versions=actual, tests_use_pe=False, test_models_saved=False,
                     extractor_schema_readiness_claimed=False)
    info, target_ok = None, False
    try:
        info = check_venv(Path(sys.prefix))
        # Kiểm tra executable thật bên cạnh prefix, không suy ra phiên bản từ tên thư mục.
        current = probe(sys.executable)
        if current["prefix"] != info["prefix"]:
            raise ValueError("Interpreter hiện tại không thuộc venv đã kiểm tra.")
        target_ok = True
        run.set("python311", check("passed", "PYTHON311_ISOLATED", "Đúng venv 3.11 x64, không dùng system-site-packages.",
                                   [sys.executable, "-I", "-c", PROBE], interpreter=current))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        run.set("python311", check("blocked", "BLOCKED_ENVIRONMENT", str(exc),
                                   [sys.executable, "-I", "-c", PROBE], observer_python=sys.version.split()[0], observer_executable=sys.executable))
    env = os.environ.copy()
    env.update(PYTHONUTF8="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("PYTHONOPTIMIZE", None)
    if target_ok:
        result = run.command("ml-pip-check", [sys.executable, "-m", "pip", "check"], timeout=60, env=env)
        consistent = result["exit_code"] == 0
        run.set("ml_dependency_consistency", check("passed" if consistent else "failed", "PIP_CHECK", "pip check của venv thực.", result["command"], [result["log"]]))
    else:
        consistent = False
        run.set("ml_dependency_consistency", check("blocked", "BLOCKED_ENVIRONMENT", "Chưa có venv 3.11 để kiểm tra dependencies."))
    for algorithm in ALGORITHMS:
        mismatches = {name: {"expected": expected[name], "actual": actual[name]} for name in (*BASE_PACKAGES, algorithm) if actual[name] != expected[name]}
        name = "ml_" + algorithm
        node = NODE_IDS[algorithm]
        command = [sys.executable, "-m", "pytest", node, "-q", "--strict-markers", "--tb=short", "--junitxml=" + str(run.directory / (name + ".xml"))]
        if not target_ok or mismatches or not consistent:
            run.set(name, check("blocked", "BLOCKED_ENVIRONMENT", "Không chạy bài ML bằng interpreter sai hoặc stack mới cài một phần; cần venv 3.11/pins/pip check hợp lệ.",
                                command, tests_executed=False, mismatches=mismatches, node_id=node))
            continue
        # Native import thật trong process riêng, không import thrember hoặc schema từ PE.
        modules = ["numpy", "pefile", "scipy", "sklearn", "pandas", "numba", "llvmlite", algorithm, "shap"]
        source = "import importlib,json,sys; names=" + repr(modules) + "; mods={n:importlib.import_module(n) for n in names}; print(json.dumps({'executable':sys.executable,'versions':{n:getattr(m,'__version__',None) for n,m in mods.items()},'files':{n:getattr(m,'__file__',None) for n,m in mods.items()}}))"
        result = run.command("native-" + algorithm, [sys.executable, "-I", "-c", source], timeout=90, env=env)
        run.set("native_" + algorithm, check("passed" if result["exit_code"] == 0 else "failed", "NATIVE_IMPORT", "Import backend + SHAP thật và ghi phiên bản module đã nạp.", result["command"], [result["log"]]))
        if result["exit_code"] != 0:
            run.set(name, check("blocked", "NATIVE_IMPORT_FAILED", "Native import chưa đạt; xem log, chưa chạy test.", command, [result["log"]], tests_executed=False, node_id=node))
            continue
        if (ROOT / "tests/test_extraction_and_shap.py").is_file():
            result = run.command(name, command, timeout=180, env=env)
            xml = run.directory / (name + ".xml")
            counts = junit_counts(xml) if xml.is_file() else None
            passed = result["exit_code"] == 0 and counts == {"tests": 1, "failures": 0, "errors": 0, "skipped": 0}
            run.set(name, check("passed" if passed else "failed", "ML_RAM_TEST", "Một node ID thực, không -m loại ML, không skipped; model chỉ trong RAM.",
                                command, [result["log"], str(xml)], tests_executed=True, counts=counts, node_id=node, model_output="raw", unit="log-odds"))
        else:
            # Runtime package không chứa tests; ghi rõ function contract, không bịa pytest counts.
            command = [sys.executable, "-c", "import json; from research.ml_checks import run_backend; print(json.dumps(run_backend('" + algorithm + "')))" ]
            result = run.command(name, command, timeout=180, env=env)
            run.set(name, check("passed" if result["exit_code"] == 0 else "failed", "ML_RAM_FUNCTION", "Runtime chạy function contract thật, không phải một lượt pytest.",
                                command, [result["log"]], tests_executed=True, pytest_counts=None, model_output="raw", unit="log-odds"))
    both_passed = all(run.value["checks"]["ml_" + a]["status"] == "passed" for a in ALGORITHMS)
    if regression and both_passed and (ROOT / "tests").is_dir():
        xml = run.directory / "backend-full.xml"
        # Không dùng -m/-k, toàn bộ backend gồm cả hai bài ML.
        command = [sys.executable, "-m", "pytest", "-q", "--strict-markers", "--tb=short", "--basetemp=" + str(run.directory / "backend-tmp"), "--junitxml=" + str(xml)]
        result = run.command("backend-full", command, timeout=300, env=env)
        counts = junit_counts(xml) if xml.is_file() else None
        passed = result["exit_code"] == 0 and counts and counts["tests"] > 0 and all(counts[k] == 0 for k in ("failures", "errors", "skipped"))
        run.set("backend_full", check("passed" if passed else "failed", "BACKEND_FULL", "Lượt backend đầy đủ sau khi cả hai ML đạt; số lượng từ JUnit thực.", command, [result["log"], str(xml)], counts=counts))
    elif regression:
        run.set("backend_full", check("blocked", "ML_PREREQUISITE", "Chưa chạy lượt backend đầy đủ vì cả hai backend ML chưa đạt hoặc runtime không có tests."))
    run.write()
    if output:
        save(output, run.value)
    return run.value


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, help="Bản JSON kết quả; log luôn nằm trong artifacts/acceptance/<run>")
    p.add_argument("--run-dir", type=Path, help="Thư mục bằng chứng riêng cho lượt này")
    p.add_argument("--regression", action="store_true", help="Sau khi hai ML đạt, chạy toàn bộ backend không loại ML")
    args = p.parse_args(argv)
    run = Run(args.run_dir)
    value = inspect(args.output, run, args.regression)
    print(json.dumps({"run_id": run.directory.name, "interpreter": sys.executable,
                      "results": {a: value["checks"]["ml_" + a]["status"] for a in ALGORITHMS}, "evidence": str(run.path)}, ensure_ascii=False))
    if any(c["status"] == "failed" for c in value["checks"].values()):
        return 2
    required = ["ml_" + a for a in ALGORITHMS] + (["backend_full"] if args.regression else [])
    return 0 if all(value["checks"].get(name, {}).get("status") == "passed" for name in required) else 3


if __name__ == "__main__":
    sys.exit(main())
