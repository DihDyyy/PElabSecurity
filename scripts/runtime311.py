"""Chọn runtime hoặc cài từ bộ cài PSF cục bộ; chỉ stdlib, không tải tệp."""
import argparse
import json
import os
import re
import subprocess
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from scripts.evidence import ROOT, Run, check, save, sha256
from scripts.python_env import discover_runtime, manager_paths, validate_runtime


def powershell_json(script, path=None):
    env = os.environ.copy()
    if path is not None:
        env["PELAB_SETUP_INPUT"] = str(path)
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                             "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new(); $ErrorActionPreference='Stop'; " + script],
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, env=env)
    if result.returncode:
        raise ValueError("BLOCKED_ENVIRONMENT: Windows chưa xác minh được bộ cài. " + result.stderr.strip()[:700])
    return json.loads(result.stdout.lstrip("\ufeff"))


def signature_metadata(path):
    return powershell_json("$s=Get-AuthenticodeSignature -LiteralPath $env:PELAB_SETUP_INPUT; "
        "$v=(Get-Item -LiteralPath $env:PELAB_SETUP_INPUT).VersionInfo; "
        "@{status=[string]$s.Status;subject=[string]$s.SignerCertificate.Subject;product=[string]$v.ProductName;version=[string]$v.ProductVersion} | ConvertTo-Json -Compress", path)


def installer_metadata(path, expected_sha=None):
    original = Path(path).expanduser()
    if original.is_symlink() or str(original).startswith(("\\\\", "//")):
        raise ValueError("INSTALLER_REQUIRED: chọn tệp cục bộ, không dùng symlink hoặc network share.")
    path = original.resolve()
    if not path.is_file():
        raise ValueError("INSTALLER_REQUIRED: --installer phải là tệp cục bộ đã chuẩn bị, không phải URL/symlink.")
    if path.is_relative_to(ROOT):
        raise ValueError("Bộ cài phải nằm ngoài repository/release, không trộn với source hoặc dữ liệu phân tích.")
    digest = sha256(path)
    if expected_sha and (not re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha) or digest != expected_sha.lower()):
        raise ValueError("INSTALLER_CHECKSUM_MISMATCH: SHA-256 bộ cài không khớp.")
    meta = {"name": path.name, "sha256": digest, "size": path.stat().st_size}
    if path.suffix.lower() == ".exe":
        if not re.fullmatch(r"python-3\.11\.\d+-amd64\.exe", path.name, flags=re.I):
            raise ValueError("Chọn full installer CPython 3.11 x64 tên chính thức python-3.11.PATCH-amd64.exe.")
        signed = signature_metadata(path)
        if (signed.get("status") != "Valid" or "Python Software Foundation" not in signed.get("subject", "")
                or not signed.get("version", "").startswith("3.11.") or "Python" not in signed.get("product", "")
                or "32-bit" in signed.get("product", "").lower() or "arm" in signed.get("product", "").lower()):
            raise ValueError("INSTALLER_UNTRUSTED: cần chữ ký Windows Valid của Python Software Foundation và product/version 3.11; không bỏ qua lỗi chữ ký.")
        meta.update(kind="cpython-exe", signature=signed)
    elif path.suffix.lower() == ".msix":
        if not expected_sha:
            raise ValueError("MSIX cần --sha256 đối chiếu nguồn python.org; Windows còn phải kiểm tra chữ ký khi Add-AppxPackage.")
        with zipfile.ZipFile(path) as archive:
            entries = [i for i in archive.infolist() if i.filename.lower() == "appxmanifest.xml"]
            if len(entries) != 1 or entries[0].file_size > 1024 * 1024:
                raise ValueError("MSIX thiếu manifest duy nhất hoặc manifest quá lớn.")
            data = archive.read(entries[0])
        if b"<!DOCTYPE" in data.upper():
            raise ValueError("MSIX manifest không được có DTD.")
        tree = ET.fromstring(data)
        identity = next((n for n in tree if n.tag.rsplit("}", 1)[-1] == "Identity"), None)
        if (identity is None or identity.get("Name") != "PythonSoftwareFoundation.PythonManager"
                or "Python Software Foundation" not in identity.get("Publisher", "")
                or identity.get("ProcessorArchitecture") not in ("x64", "neutral")):
            raise ValueError("MSIX không phải Python Install Manager từ PSF cho x64/neutral được hỗ trợ.")
        meta.update(kind="manager-msix", identity=dict(identity.attrib), signature="Windows Add-AppxPackage phải xác minh, chưa chạy")
    else:
        raise ValueError("Chỉ hỗ trợ full CPython .exe hoặc manager .msix chính thức; không dùng archive/embeddable/bundle tùy ý.")
    return path, meta


def install_local(path, meta, target, run):
    if sha256(path) != meta["sha256"]:
        raise ValueError("INSTALLER_CHANGED: tệp đổi sau khi xác minh.")
    if meta["kind"] == "cpython-exe":
        if target is None:
            raise ValueError("Full installer cần --target thư mục runtime mới, ví dụ đường dẫn công cụ riêng của bạn.")
        target = Path(target).expanduser().resolve()
        if target.exists():
            # Không merge/repair một thư mục khác hoặc xóa runtime cũ.
            if not (target / "python.exe").is_file():
                raise ValueError("TARGET_EXISTS: thư mục target đã có và không phải runtime 3.11 đã xác minh; chọn thư mục mới, không xóa/ghi đè.")
            info = validate_runtime(target / "python.exe")
            info["installation_performed"] = False
            return info
        if target.is_relative_to(ROOT):
            raise ValueError("Runtime cài đặt phải nằm ngoài repository/release; venv có thể nằm tại .venv311.")
        command = [str(path), "/quiet", "/norestart", "/log", str(run.directory / "cpython-installer.log"), "InstallAllUsers=0", "TargetDir=" + str(target), "Include_pip=1",
                   "Include_launcher=0", "InstallLauncherAllUsers=0", "PrependPath=0", "AppendPath=0",
                   "AssociateFiles=0", "Shortcuts=0", "Include_doc=0", "Include_test=0"]
        result = run.command("local-cpython-installer", command, timeout=1800)
        if result["exit_code"] not in (0, 3010):
            raise ValueError("BLOCKED_ENVIRONMENT: full installer thất bại, mã " + str(result["exit_code"]) + "; xem " + result["log"])
        info = validate_runtime(target / "python.exe")
        info["installer_reboot_requested"] = result["exit_code"] == 3010
        info["installation_performed"] = True
        return info
    env = os.environ.copy()
    env["PELAB_SETUP_INPUT"] = str(path)
    result = run.command("local-manager-msix", ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
        "$ErrorActionPreference='Stop'; Add-AppxPackage -Path $env:PELAB_SETUP_INPUT -ErrorAction Stop"], timeout=300, env=env)
    if result["exit_code"] != 0:
        raise ValueError("BLOCKED_ENVIRONMENT: Add-AppxPackage không thành công; xem " + result["log"] + ". Không cài chứng chỉ tự ký, không thay policy để vượt lỗi.")
    return None


def ensure(args, run):
    info, observations = discover_runtime(args.python, args.manager)
    run.value["discovery"] = observations
    run.write()
    if info:
        return {"status": "passed", "runtime_action": "existing_verified", "python": info, "ml_ready": False}
    installer = args.installer or os.getenv("PELAB_PYTHON_INSTALLER")
    if installer:
        path, meta = installer_metadata(installer, args.sha256 or os.getenv("PELAB_INSTALLER_SHA256"))
        run.value["installer"] = meta
        run.write()
        if args.check_only:
            return {"status": "passed", "runtime_action": "installer_validated_only", "python": None, "ml_ready": False}
        info = install_local(path, meta, args.target or os.getenv("PELAB_PYTHON_TARGET"), run)
        if info:
            return {"status": "passed", "runtime_action": "local_full_installer" if info.get("installation_performed") else "existing_verified_target", "python": info, "ml_ready": False}
    managers = manager_paths(args.manager)
    if not managers:
        raise ValueError("BLOCKED_ENVIRONMENT: chưa có runtime hoặc manager được xác minh. Cung cấp PELAB_PYTHON, hoặc --installer full CPython 3.11 x64 đã tải từ python.org và --target; không cần winget/pymanager.")
    if args.check_only:
        raise ValueError("BLOCKED_ENVIRONMENT: manager có sẵn nhưng runtime 3.11 chưa có; check-only không tự tải.")
    manager = managers[0]
    env = os.environ.copy()
    env["PYTHON_MANAGER_AUTOMATIC_INSTALL"] = "false"
    result = run.command("manager-install-311", [manager, "install", "3.11"], env=env, timeout=1800)
    if result["exit_code"] != 0:
        raise ValueError("BLOCKED_ENVIRONMENT: manager không cài được runtime, xem " + result["log"] + "; có thể dùng full installer offline.")
    info, observations = discover_runtime(manager=str(manager))
    run.value["post_install_discovery"] = observations
    if info is None:
        raise ValueError("BLOCKED_ENVIRONMENT: manager trả về nhưng chưa có executable 3.11 x64/venv được xác minh; không coi cài thành công.")
    return {"status": "passed", "runtime_action": "manager_installed_verified", "python": info, "ml_ready": False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--python", help="Executable đã có; tương đương PELAB_PYTHON")
    p.add_argument("--manager", help="Executable manager đã cài/đăng ký; tương đương PELAB_PYMANAGER")
    p.add_argument("--installer", type=Path, help="Full CPython .exe hoặc PSF manager .msix cục bộ, ngoài repository")
    p.add_argument("--sha256", help="SHA-256 từ nguồn chính thức; bắt buộc với MSIX")
    p.add_argument("--target", type=Path, help="Thư mục mới cài full runtime, ngoài repository; không phải venv")
    p.add_argument("--check-only", action="store_true", help="Chỉ xác minh đầu vào, không cài hoặc tải runtime")
    p.add_argument("--output", type=Path)
    args = p.parse_args(argv)
    run = Run()
    try:
        value = ensure(args, run)
        run.value["runtime_result"] = value
        if value["python"] is None:
            run.set("installer_input", check("passed", "INSTALLER_INPUT_VERIFIED", "Chỉ xác minh bộ cài; chưa chạy cài đặt.", result=value))
            run.set("python311_runtime", check("blocked", "CHECK_ONLY_NOT_INSTALLED", "Chưa có executable 3.11 được xác minh; check-only không cài runtime/ML."))
        else:
            run.set("python311_runtime", check("passed", "RUNTIME_EXECUTABLE_VERIFIED", "Executable/version/arch/venv module đã xác minh; chưa chứng minh môi trường ML.", result=value))
        if args.output:
            save(args.output, run.value)
        print(json.dumps({**value, "evidence": str(run.path)}, ensure_ascii=False))
        return 0
    except (ValueError, OSError, subprocess.SubprocessError, ET.ParseError, zipfile.BadZipFile) as exc:
        run.set("python311_runtime", check("blocked" if "BLOCKED_ENVIRONMENT" in str(exc) or "INSTALLER_REQUIRED" in str(exc) else "failed", "RUNTIME_NOT_READY", str(exc)))
        if args.output:
            save(args.output, run.value)
        print(str(exc) + "\nBằng chứng: " + str(run.path), file=sys.stderr)
        return 3 if run.value["checks"]["python311_runtime"]["status"] == "blocked" else 2


if __name__ == "__main__":
    sys.exit(main())
