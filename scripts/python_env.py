"""Chọn/kiểm tra interpreter; không tải Python và không sửa PATH/môi trường cũ."""
import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROBE = "import sys,struct,json,sysconfig,importlib.util; print(json.dumps({'version':list(sys.version_info[:3]),'bits':struct.calcsize('P')*8,'platform':sysconfig.get_platform(),'venv':sys.prefix!=sys.base_prefix,'executable':sys.executable,'prefix':sys.prefix,'base_prefix':sys.base_prefix,'can_venv':importlib.util.find_spec('venv') is not None,'can_ensurepip':importlib.util.find_spec('ensurepip') is not None}))"


def target_path(value=None):
    path = Path(value or os.getenv("PELAB_VENV", ".venv")).expanduser()
    return (ROOT / path).resolve() if not path.is_absolute() else path.resolve()


def venv_python(path):
    return Path(path) / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def probe(command):
    argv = [str(x) for x in command] if isinstance(command, (list, tuple)) else [str(command)]
    result = subprocess.run([*argv, "-I", "-c", PROBE], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=15)
    if result.returncode:
        raise ValueError("Interpreter không chạy được; đặt PELAB_PYTHON đến Python 3.11 x64 hợp lệ.")
    return json.loads(result.stdout.strip())


def require_target(info):
    if info.get("version", [])[:2] != [3, 11] or info.get("bits") != 64 or "arm" in info.get("platform", "").lower():
        raise ValueError("BLOCKED_ENVIRONMENT: cần Python 3.11 x64; không dùng interpreter khác để cài stack ML. Đặt PELAB_PYTHON tới interpreter đã cài, hoặc dùng py -3.11.")


def check_venv(path):
    executable = venv_python(path)
    if not executable.is_file():
        raise ValueError("Chưa có venv đúng cấu trúc. Chạy scripts\\setup.cmd dev/runtime; dùng PELAB_VENV nếu chọn thư mục khác.")
    info = probe(executable)
    require_target(info)
    cfg = Path(path) / "pyvenv.cfg"
    text = cfg.read_text(encoding="utf-8") if cfg.is_file() else ""
    if not info["venv"] or "include-system-site-packages = false" not in text.lower():
        raise ValueError("Venv không cô lập hoặc thiếu pyvenv.cfg. Giữ nguyên môi trường cũ và chọn --venv/PELAB_VENV sang thư mục mới.")
    return info


def validate_runtime(path):
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise ValueError("BLOCKED_ENVIRONMENT: executable đã cấu hình không tồn tại.")
    info = probe(path)
    require_target(info)
    if not info.get("can_venv") or not info.get("can_ensurepip"):
        raise ValueError("BLOCKED_ENVIRONMENT: cần bản CPython đầy đủ có venv/ensurepip, không dùng bản embeddable.")
    return info


def registered_managers():
    """Chỉ gói manager liên quan của tài khoản hiện tại; không kiểm kê ứng dụng khác."""
    command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
               "[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new(); @(Get-AppxPackage -Name PythonSoftwareFoundation.PythonManager -ErrorAction Stop | Select-Object Name,InstallLocation) | ConvertTo-Json -Compress"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
        if result.returncode or not result.stdout.strip():
            return []
        rows = json.loads(result.stdout.lstrip("\ufeff"))
        rows = [rows] if isinstance(rows, dict) else rows
        return [Path(r["InstallLocation"]) / "pymanager.exe" for r in rows
                if r.get("Name") == "PythonSoftwareFoundation.PythonManager" and r.get("InstallLocation")]
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def manager_paths(explicit=None):
    configured = explicit or os.getenv("PELAB_PYMANAGER")
    if configured:
        path = Path(configured).expanduser().resolve()
        if not path.is_file():
            raise ValueError("BLOCKED_ENVIRONMENT: PELAB_PYMANAGER/--manager không tồn tại; không tự dùng manager khác.")
        return [path]
    alias = shutil.which("pymanager.exe")
    values = ([Path(alias)] if alias else []) + registered_managers()
    found = []
    for path in values:
        try:
            if path.is_file():
                found.append(path.resolve())
        except OSError:
            continue  # Alias hỏng không ngăn thử executable từ gói đã đăng ký.
    return list(dict.fromkeys(found))


def registry_runtimes():
    if os.name != "nt":
        return []
    import winreg
    result = []
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, r"Software\Python\PythonCore\3.11\InstallPath", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
                result.append(Path(winreg.QueryValue(key, None)) / "python.exe")
        except OSError:
            continue
    return result


def discover_runtime(explicit=None, manager=None):
    """Tìm có giới hạn, không tải. Explicit sai luôn lỗi, không fallback âm thầm."""
    configured = explicit or os.getenv("PELAB_PYTHON")
    if configured:
        return validate_runtime(configured), [{"source": "explicit", "path": str(Path(configured))}]
    env = os.environ.copy()
    env["PYTHON_MANAGER_AUTOMATIC_INSTALL"] = "false"
    env.pop("PYLAUNCHER_ALLOW_INSTALL", None)
    candidates, observations = [], []
    for executable in manager_paths(manager):
        command = [str(executable), "list", "--format=exe", "--one", "3.11"]
        try:
            r = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15, env=env)
            observations.append({"source": "manager", "command": command, "exit_code": r.returncode})
            if r.returncode == 0:
                candidates.extend(("manager", Path(s.strip())) for s in r.stdout.splitlines() if s.strip())
        except (OSError, subprocess.SubprocessError) as exc:
            observations.append({"source": "manager", "reason": str(exc)})
    if shutil.which("py"):
        try:
            r = subprocess.run(["py", "-3.11", "-I", "-c", "import sys; print(sys.executable)"], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=15, env=env)
            observations.append({"source": "launcher", "exit_code": r.returncode})
            if r.returncode == 0:
                candidates.extend(("launcher", Path(s.strip())) for s in r.stdout.splitlines() if s.strip())
        except (OSError, subprocess.SubprocessError) as exc:
            observations.append({"source": "launcher", "reason": str(exc)})
    candidates.extend(("registry", p) for p in registry_runtimes())
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    candidates.extend(("known_location", p) for p in (venv_python(target_path()), ROOT / ".venv311/Scripts/python.exe",
        local / "Programs/Python/Python311/python.exe", local / "Python/pythoncore-3.11-64/python.exe", Path("C:/Python311/python.exe")))
    for source, path in dict.fromkeys(candidates):
        if not path.is_file():
            continue
        try:
            return validate_runtime(path), observations + [{"source": source, "path": str(path)}]
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            observations.append({"source": source, "reason": str(exc)})
    return None, observations


def main(argv=None):
    p = argparse.ArgumentParser(description="Kiểm tra Python 3.11 x64/venv trước khi cài hoặc khởi động.")
    p.add_argument("--venv", default=None)
    p.add_argument("--resolve", action="store_true", help="Chỉ in executable 3.11 x64 đã xác minh; không tải hoặc tạo venv")
    args = p.parse_args(argv)
    try:
        if args.resolve:
            info, _ = discover_runtime()
            if info is None:
                raise ValueError("BLOCKED_ENVIRONMENT: chưa tìm thấy runtime 3.11 x64. Dùng --installer cục bộ của install-python311.cmd hoặc đặt PELAB_PYTHON.")
            print(info["executable"])
            return 0
        info = check_venv(target_path(args.venv))
        print(json.dumps({"status": "passed", **info}, ensure_ascii=False))
        return 0
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
