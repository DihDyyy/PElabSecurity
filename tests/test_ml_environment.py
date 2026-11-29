"""Kiểm tra điều phối môi trường bằng spy; không phải chạy native model/TreeSHAP."""
from pathlib import Path
from scripts import verify_ml
from scripts.wheelhouse import pins


class MemoryRun:
    def __init__(self, directory):
        self.directory = directory
        self.path = directory / "status.json"
        self.value = {"checks": {}}
        self.calls = []

    def set(self, name, value):
        self.value["checks"][name] = value

    def write(self):
        self.writes = getattr(self, "writes", 0) + 1

    def command(self, name, command, **kwargs):
        self.calls.append((name, command))
        if name.startswith("ml_"):
            # XML hợp đồng chỉ ở tmp test, không là bằng chứng ML hoặc nghiên cứu.
            (self.directory / (name + ".xml")).write_text('<testsuites><testsuite tests="1" failures="0" errors="0" skipped="0"/></testsuites>', encoding="utf-8")
        return {"exit_code": 0, "command": command, "log": "software-spy-only.log"}


def test_wrong_python_blocks_both_without_training_or_import_native(tmp_path, monkeypatch):
    run = MemoryRun(tmp_path)
    def wrong(_):
        raise ValueError("BLOCKED_ENVIRONMENT: 3.14 không phải 3.11")
    monkeypatch.setattr(verify_ml, "check_venv", wrong)
    value = verify_ml.inspect(run=run)
    assert not run.calls
    assert not value["extractor_schema_readiness_claimed"]
    for algorithm in verify_ml.ALGORITHMS:
        result = value["checks"]["ml_" + algorithm]
        assert result["status"] == "blocked" and not result["tests_executed"]


def ready_target(monkeypatch):
    info = {"prefix": "software-only-venv", "version": [3, 11, 0], "bits": 64}
    monkeypatch.setattr(verify_ml, "check_venv", lambda _: info)
    monkeypatch.setattr(verify_ml, "probe", lambda _: info)


def test_exact_node_runs_even_if_other_backend_pin_is_missing(tmp_path, monkeypatch):
    ready_target(monkeypatch)
    expected = pins(verify_ml.ROOT / "requirements-dev.lock")
    monkeypatch.setattr(verify_ml.metadata, "version", lambda n: "not-installed" if n == "catboost" else expected[n])
    run = MemoryRun(tmp_path)
    value = verify_ml.inspect(run=run)
    lgb = value["checks"]["ml_lightgbm"]
    assert lgb["status"] == "passed" and lgb["counts"]["tests"] == 1
    assert value["checks"]["ml_catboost"]["status"] == "blocked"
    command = next(command for name, command in run.calls if name == "ml_lightgbm")
    assert verify_ml.NODE_IDS["lightgbm"] in command and "-k" not in command
    assert command.count("-m") == 1 and command[command.index("-m") + 1] == "pytest"
    assert not any(name == "native-catboost" for name, _ in run.calls)


def test_zero_or_skipped_junit_never_counts_as_ml_pass(tmp_path, monkeypatch):
    ready_target(monkeypatch)
    expected = pins(verify_ml.ROOT / "requirements-dev.lock")
    monkeypatch.setattr(verify_ml.metadata, "version", lambda n: expected[n])
    run = MemoryRun(tmp_path)
    execute = run.command
    def no_actual_test(name, command, **kwargs):
        result = execute(name, command, **kwargs)
        if name.startswith("ml_"):
            count, skip = (0, 0) if name == "ml_lightgbm" else (1, 1)
            (tmp_path / (name + ".xml")).write_text(f'<testsuite tests="{count}" failures="0" errors="0" skipped="{skip}"/>', encoding="utf-8")
        return result
    run.command = no_actual_test
    value = verify_ml.inspect(run=run)
    assert all(value["checks"]["ml_" + name]["status"] == "failed" for name in verify_ml.ALGORITHMS)


def test_junit_counts_root_suite_and_nested_suites(tmp_path):
    file = tmp_path / "software-counts.xml"
    file.write_text('<testsuites><testsuite tests="2" failures="1" errors="0" skipped="1"/><testsuite tests="1" failures="0" errors="1" skipped="0"/></testsuites>', encoding="utf-8")
    assert verify_ml.junit_counts(file) == {"tests": 3, "failures": 1, "errors": 1, "skipped": 1}


def test_windows_bootstrap_missing_explicit_path_returns_clean_error(tmp_path):
    import os
    import subprocess
    env = os.environ.copy()
    env.update(PELAB_PYTHON=str(tmp_path / "missing interpreter with spaces" / "python.exe"), PYTHONUTF8="1")
    result = subprocess.run(["cmd.exe", "/d", "/c", "scripts\\bootstrap-python.cmd"], cwd=verify_ml.ROOT,
                            env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
    assert result.returncode == 3
    assert "BLOCKED_ENVIRONMENT" in result.stdout and "PELAB_PYTHON" in result.stdout
    assert "not recognized" not in result.stdout + result.stderr
    assert not result.stderr


def test_windows_cmd_files_keep_crlf_for_utf8_batch_parser():
    for file in (verify_ml.ROOT / "scripts").glob("*.cmd"):
        data = file.read_bytes()
        assert b"\n" not in data.replace(b"\r\n", b""), file.name


def test_requested_regression_blocked_cannot_return_cli_success(tmp_path, monkeypatch):
    run = MemoryRun(tmp_path)
    value = {"checks": {"ml_lightgbm": {"status": "passed"}, "ml_catboost": {"status": "passed"}, "backend_full": {"status": "blocked"}}}
    monkeypatch.setattr(verify_ml, "Run", lambda _: run)
    monkeypatch.setattr(verify_ml, "inspect", lambda *args: value)
    assert verify_ml.main(["--regression"]) == 3
