"""Fixtures thiết lập chỉ chứa văn bản/metadata; không tạo PE, không cài phần mềm thật."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile
import pytest
from scripts import python_env, runtime311, wheelhouse
from scripts.evidence import sha256


class Recorder:
    def __init__(self, code=0):
        self.calls = []
        self.code = code
        self.value = {}
        self.directory = Path("software-spy-log-not-written")

    def command(self, name, command, **kwargs):
        self.calls.append(command)
        return {"exit_code": self.code, "log": "software-fixture-only.log"}

    def write(self):
        self.written = True


def args(**kwargs):
    return argparse.Namespace(**({"python": None, "manager": None, "installer": None, "sha256": None, "target": None, "check_only": False} | kwargs))


def test_explicit_missing_or_wrong_python_never_falls_back(tmp_path, monkeypatch):
    monkeypatch.delenv("PELAB_PYTHON", raising=False)
    monkeypatch.setattr(python_env, "manager_paths", lambda *_: pytest.fail("Không được fallback khi explicit sai"))
    with pytest.raises(ValueError, match="không tồn tại"):
        python_env.discover_runtime(str(tmp_path / "missing path/python.exe"))
    file = tmp_path / "python.exe"
    file.write_text("not an executable; software validation fixture", encoding="utf-8")
    monkeypatch.setattr(python_env, "probe", lambda _: {"version": [3, 14, 0], "bits": 64})
    with pytest.raises(ValueError, match="3.11"):
        python_env.discover_runtime(str(file))


def test_registered_manager_works_without_alias_or_winget(tmp_path, monkeypatch):
    manager = tmp_path / "registered manager with spaces/pymanager.exe"
    manager.parent.mkdir()
    manager.write_text("text-only fixture, not run", encoding="utf-8")
    python = tmp_path / "runtime/python.exe"
    python.parent.mkdir()
    python.write_text("text-only fixture, not run", encoding="utf-8")
    monkeypatch.delenv("PELAB_PYTHON", raising=False)
    monkeypatch.delenv("PELAB_PYMANAGER", raising=False)
    monkeypatch.setattr(python_env.shutil, "which", lambda _: None)
    monkeypatch.setattr(python_env, "registered_managers", lambda: [manager])
    calls = []
    def invoke(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout=str(python) + "\n")
    monkeypatch.setattr(python_env.subprocess, "run", invoke)
    monkeypatch.setattr(python_env, "registry_runtimes", lambda: [])
    monkeypatch.setattr(python_env, "validate_runtime", lambda p: {"executable": str(p), "version": [3, 11, 9], "bits": 64})
    info, _ = python_env.discover_runtime()
    assert info["executable"] == str(python)
    assert calls[0] == [str(manager), "list", "--format=exe", "--one", "3.11"]
    assert all("winget" not in c and "install" not in c for c in calls)


def test_no_manager_no_input_does_not_download_or_install(monkeypatch):
    monkeypatch.delenv("PELAB_PYTHON_INSTALLER", raising=False)
    monkeypatch.setattr(runtime311, "discover_runtime", lambda *a: (None, []))
    monkeypatch.setattr(runtime311, "manager_paths", lambda *_: [])
    run = Recorder()
    with pytest.raises(ValueError, match="--installer"):
        runtime311.ensure(args(), run)
    assert not run.calls


def installer(tmp_path, monkeypatch, signature="Valid"):
    monkeypatch.setattr(runtime311, "ROOT", tmp_path / "project")
    file = tmp_path / "download area/python-3.11.9-amd64.exe"
    file.parent.mkdir()
    file.write_text("invalid non-PE text fixture; signature is a unit spy", encoding="utf-8")
    monkeypatch.setattr(runtime311, "signature_metadata", lambda _: {"status": signature, "subject": "O=Python Software Foundation",
        "product": "Python 3.11.9 (64-bit)", "version": "3.11.9"})
    return file


def test_local_installer_hash_signature_and_existing_target(tmp_path, monkeypatch):
    file = installer(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="CHECKSUM"):
        runtime311.installer_metadata(file, "0" * 64)
    path, meta = runtime311.installer_metadata(file, sha256(file))
    run = Recorder()
    target = tmp_path / "user tools/Python311"
    target.mkdir(parents=True)
    marker = target / "keep.txt"
    marker.write_text("preserve", encoding="utf-8")
    with pytest.raises(ValueError, match="TARGET_EXISTS"):
        runtime311.install_local(path, meta, target, run)
    assert marker.read_text() == "preserve" and not run.calls
    monkeypatch.setattr(runtime311, "signature_metadata", lambda _: {"status": "NotTrusted", "subject": "O=Python Software Foundation", "product": "Python", "version": "3.11.9"})
    with pytest.raises(ValueError, match="UNTRUSTED"):
        runtime311.installer_metadata(file)


def test_local_installer_zero_exit_still_requires_real_runtime_probe(tmp_path, monkeypatch):
    file = installer(tmp_path, monkeypatch)
    path, meta = runtime311.installer_metadata(file)
    run = Recorder()
    def no_runtime(_):
        raise ValueError("BLOCKED_ENVIRONMENT: installer chưa tạo runtime thật")
    monkeypatch.setattr(runtime311, "validate_runtime", no_runtime)
    with pytest.raises(ValueError, match="runtime thật"):
        runtime311.install_local(path, meta, tmp_path / "fresh runtime with spaces", run)
    command = run.calls[0]
    assert command[0] == str(file) and "InstallAllUsers=0" in command and "PrependPath=0" in command
    assert "/norestart" in command
    assert "Include_launcher=0" in command and not any("uninstall" in p for p in command)


def test_msix_check_only_checks_identity_hash_without_running_package(tmp_path, monkeypatch):
    monkeypatch.setattr(runtime311, "ROOT", tmp_path / "project")
    monkeypatch.setattr(runtime311, "discover_runtime", lambda *a: (None, []))
    file = tmp_path / "python-manager.msix"
    with zipfile.ZipFile(file, "w") as archive:
        archive.writestr("AppxManifest.xml", '<Package><Identity Name="PythonSoftwareFoundation.PythonManager" Publisher="CN=Python Software Foundation" ProcessorArchitecture="x64" Version="26.4.0.0"/></Package>')
    run = Recorder()
    result = runtime311.ensure(args(installer=file, sha256=sha256(file), check_only=True), run)
    assert result["runtime_action"] == "installer_validated_only" and result["python"] is None and not result["ml_ready"]
    assert not run.calls
    with pytest.raises(ValueError, match="sha256"):
        runtime311.installer_metadata(file)


def test_msix_or_manager_install_failure_stays_blocked(tmp_path, monkeypatch):
    file = tmp_path / "manager.msix"
    file.write_text("non-PE metadata fixture", encoding="utf-8")
    run = Recorder(code=1)
    with pytest.raises(ValueError, match="Add-AppxPackage"):
        runtime311.install_local(file, {"sha256": sha256(file), "kind": "manager-msix"}, None, run)
    command = run.calls[0]
    assert "Add-AppxPackage" in command[-1] and "AllowUnsigned" not in command[-1] and "ExecutionPolicy" not in command
    monkeypatch.delenv("PELAB_PYTHON_INSTALLER", raising=False)
    monkeypatch.setattr(runtime311, "discover_runtime", lambda *a, **k: (None, []))
    monkeypatch.setattr(runtime311, "manager_paths", lambda *_: [Path("configured manager/pymanager.exe")])
    with pytest.raises(ValueError, match="full installer offline"):
        runtime311.ensure(args(), run)
    assert run.calls[-1] == [Path("configured manager/pymanager.exe"), "install", "3.11"]


def test_existing_interpreter_skips_all_installation(monkeypatch):
    info = {"executable": "verified-runtime", "version": [3, 11, 9], "bits": 64}
    monkeypatch.setattr(runtime311, "discover_runtime", lambda *a: (info, []))
    run = Recorder()
    result = runtime311.ensure(args(), run)
    assert result["runtime_action"] == "existing_verified" and result["python"] is info and not result["ml_ready"]
    assert not run.calls


def make_wheel(directory, name="software_meta", tag="py3-none-any", deps=(), requires=None):
    path = directory / f"{name}-1.0-{tag}.whl"
    text = f"Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n"
    text += "".join("Requires-Dist: " + d + "\n" for d in deps)
    text += "Requires-Python: " + requires + "\n" if requires else ""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"{name}-1.0.dist-info/METADATA", text)
    return {"file": path.name, "sha256": sha256(path), "distribution": wheelhouse.wheel_info(path)}


def test_wheelhouse_transitive_extras_tags_python_and_all_missing_pins(tmp_path, monkeypatch):
    info = {"version": [3, 11, 9], "bits": 64, "platform": "win-amd64"}
    a = make_wheel(tmp_path, deps=["software_dep[opt]>=1"])
    b = make_wheel(tmp_path, "software_dep", deps=['missing_addon>=2; extra == "opt"'])
    issues = wheelhouse.dependency_issues(tmp_path, {"software-meta": a, "software-dep": b}, info)
    assert any("missing_addon" in issue for issue in issues)
    c = make_wheel(tmp_path, "wrong_abi", tag="cp314-cp314-win_amd64", requires=">=3.12")
    issues = wheelhouse.dependency_issues(tmp_path, {"wrong-abi": c}, info)
    assert any("tags" in i for i in issues) and any("Requires-Python" in i for i in issues)
    manifest = {"format_version": 1, "platform": wheelhouse.platform_id(info),
                "locks": {p.name: sha256(p) for p in wheelhouse.ROOT.glob("requirements-*.lock")}, "wheels": [a, b, c]}
    (tmp_path / "wheelhouse-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setattr(wheelhouse, "required_pins", lambda _: {"missing-a": "1", "missing-b": "2"})
    with pytest.raises(ValueError) as exc:
        wheelhouse.verify(tmp_path, "ml", info)
    assert all(name in str(exc.value) for name in ("missing-a", "missing-b", "missing_addon", "tags"))
