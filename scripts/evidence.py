"""Bằng chứng phần mềm theo từng lượt; không chứa dữ liệu nghiên cứu/mẫu."""
import hashlib
import codecs
import io
import json
import os
import platform
import queue
import signal
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUSES = {"passed", "failed", "blocked", "not_run"}


class _ProcessScope:
    """Chỉ sở hữu cây process của một command, không tìm/kill theo tên ứng dụng."""
    def __init__(self):
        self.job = None
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes as w
            size = ctypes.c_size_t

            class Basic(ctypes.Structure):
                _fields_ = [("process_time", ctypes.c_longlong), ("job_time", ctypes.c_longlong),
                            ("flags", w.DWORD), ("min_ws", size), ("max_ws", size),
                            ("active", w.DWORD), ("affinity", size), ("priority", w.DWORD), ("scheduling", w.DWORD)]

            class IO(ctypes.Structure):
                _fields_ = [(n, ctypes.c_ulonglong) for n in ("read_ops", "write_ops", "other_ops", "read_bytes", "write_bytes", "other_bytes")]

            class Extended(ctypes.Structure):
                _fields_ = [("basic", Basic), ("io", IO), ("process_mem", size), ("job_mem", size), ("peak_process", size), ("peak_job", size)]

            self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            for name, args, result in (
                ("CreateJobObjectW", [ctypes.c_void_p, w.LPCWSTR], w.HANDLE),
                ("SetInformationJobObject", [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD], w.BOOL),
                ("AssignProcessToJobObject", [w.HANDLE, w.HANDLE], w.BOOL),
                ("CloseHandle", [w.HANDLE], w.BOOL),
            ):
                function = getattr(self.kernel, name)
                function.argtypes, function.restype = args, result
            self.job = self.kernel.CreateJobObjectW(None, None)
            if not self.job:
                raise ctypes.WinError(ctypes.get_last_error())
            limits = Extended()
            limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not self.kernel.SetInformationJobObject(self.job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
                error = ctypes.get_last_error()
                self.close()
                raise ctypes.WinError(error)

    def attach(self, process):
        if self.job and not self.kernel.AssignProcessToJobObject(self.job, int(process._handle)):
            import ctypes
            error = ctypes.get_last_error()
            # Không tiếp tục một command mà không quản lý được cây process.
            if process.poll() is None:
                subprocess.run(["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            raise ctypes.WinError(error)

    def close(self):
        if self.job:
            self.kernel.CloseHandle(self.job)
            self.job = None

    def stop(self, process):
        if os.name == "nt":
            self.close()
        else:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def _pump_output(pipe, events):
    decoder = io.IncrementalNewlineDecoder(codecs.getincrementaldecoder("utf-8")(errors="replace"), translate=True)
    try:
        while chunk := pipe.read1(4096):
            text = decoder.decode(chunk)
            if text:
                events.put(text)
        tail = decoder.decode(b"", final=True)
        if tail:
            events.put(tail)
    except (OSError, ValueError) as exc:
        events.put("\nOUTPUT_READ_ERROR: " + str(exc) + "\n")
    finally:
        events.put(None)


def _wait_output(events, timeout):
    return events.get(timeout=timeout)


def utc():
    return datetime.now(timezone.utc).isoformat()


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temp.replace(path)


def environment():
    cfg = Path(sys.prefix) / "pyvenv.cfg"
    isolated = cfg.is_file() and "include-system-site-packages = false" in cfg.read_text(encoding="utf-8").lower()
    return {"scope": "execution_environment", "python": platform.python_version(),
            "os": platform.platform(), "architecture": platform.machine(),
            "venv": sys.prefix != sys.base_prefix, "isolated_venv": isolated,
            "note": "Chỉ môi trường của tiến trình kiểm tra; không kiểm kê toàn bộ máy của người dùng."}


def check(status, code, reason, command=None, evidence=None, **details):
    if status not in STATUSES:
        raise ValueError("Trạng thái nghiệm thu không hợp lệ.")
    return {"status": status, "code": code, "reason": reason, "checked_at": utc(),
            "environment": environment(), "command": command, "evidence": evidence or [], **details}


class Run:
    def __init__(self, directory=None):
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]
        self.directory = Path(directory or ROOT / "artifacts" / "acceptance" / run_id).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "status.json"
        if self.path.is_file():
            self.value = json.loads(self.path.read_text(encoding="utf-8"))
            return
        self.value = {"format_version": 2, "run_id": self.directory.name, "started_at": utc(),
                      "scope": "software_acceptance_not_model_quality", "environment": environment(), "checks": {}}
        self.write()

    def write(self):
        save(self.path, self.value)

    def set(self, name, item):
        self.value["checks"][name] = item
        self.write()

    def command(self, name, argv, cwd=ROOT, timeout=300, env=None, heartbeat_seconds=12):
        if timeout <= 0 or heartbeat_seconds <= 0:
            raise ValueError("Timeout và khoảng thông báo phải dương.")
        started = utc()
        tick = time.monotonic()
        command = [str(x) for x in argv]
        log = self.directory / (name + ".log")
        process = scope = reader = None
        events = queue.Queue()
        code, outcome, interrupted = None, "launch_error", False
        child_env = os.environ.copy() if env is None else dict(env)
        child_env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        last_activity = tick
        output_ended = False

        with log.open("w", encoding="utf-8") as stream:
            def emit(text):
                stream.write(text)
                stream.flush()
                sys.stdout.write(text)
                sys.stdout.flush()

            emit(f"[{started}] Bắt đầu: {name}\n")
            try:
                scope = _ProcessScope()
                options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
                process = subprocess.Popen(command, cwd=cwd, env=child_env, stdout=subprocess.PIPE,
                                           stderr=subprocess.STDOUT, **options)
                scope.attach(process)
                reader = threading.Thread(target=_pump_output, args=(process.stdout, events), daemon=True)
                reader.start()
                while True:
                    if process.poll() is not None:
                        # Đóng job cũng kết thúc descendant còn giữ pipe sau khi root dừng.
                        if os.name == "nt":
                            scope.close()
                        if output_ended:
                            code, outcome = process.returncode, "completed"
                            break
                    elapsed = time.monotonic() - tick
                    if elapsed >= timeout:
                        outcome = "timed_out"
                        emit("\nPROCESS_TIMEOUT: " + name + "\n")
                        break
                    try:
                        item = _wait_output(events, min(.2, timeout - elapsed))
                        if item is None:
                            output_ended = True
                        else:
                            emit(item)
                            last_activity = time.monotonic()
                    except queue.Empty:
                        pass
                    if time.monotonic() - last_activity >= heartbeat_seconds:
                        emit(f"\n[{utc()}] Đang chạy: {name} — {time.monotonic() - tick:.1f} giây; chưa có output mới.\n")
                        last_activity = time.monotonic()
            except KeyboardInterrupt:
                interrupted, outcome = True, "cancelled"
                emit("\nPROCESS_CANCELLED: " + name + " (Ctrl+C/KeyboardInterrupt)\n")
            except OSError as exc:
                emit("\n" + type(exc).__name__ + ": " + str(exc) + "\n")
            finally:
                if process is not None and scope is not None:
                    scope.stop(process)
                if scope is not None:
                    scope.close()
                if reader is not None:
                    reader.join(timeout=3)
                    while True:
                        try:
                            remaining = events.get_nowait()
                        except queue.Empty:
                            break
                        if remaining is not None:
                            emit(remaining)
                if process is not None and process.stdout is not None:
                    process.stdout.close()
                emit(f"\n[{utc()}] Kết thúc: {name}; {outcome}; mã={code}; {time.monotonic() - tick:.1f} giây.\n")
        result = {"exit_code": code, "command": command, "started_at": started,
                  "finished_at": utc(), "log": str(log.relative_to(ROOT)) if log.is_relative_to(ROOT) else str(log),
                  "outcome": outcome, "timed_out": outcome == "timed_out", "cancelled": interrupted,
                  "process_exit_code": process.returncode if process is not None else None,
                  "process_cleanup": "owned_windows_job" if os.name == "nt" else "owned_process_group"}
        save(log.with_suffix(".command.json"), result)
        if interrupted:
            raise KeyboardInterrupt
        return result
