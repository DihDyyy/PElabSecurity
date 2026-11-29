"""Process Python thật, không PE; cancel tiêm KeyboardInterrupt vào vòng đợi."""
import json
import os
from pathlib import Path
import sys
import threading
import time
import pytest
from scripts import evidence


def wait_for(predicate, seconds=8):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.02)
    raise AssertionError("Process kiểm thử chưa tạo bằng chứng đúng hạn")


def alive(pid):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes as w
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        kernel.OpenProcess.restype = w.HANDLE
        kernel.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
        kernel.CloseHandle.argtypes = [w.HANDLE]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        try:
            code = w.DWORD()
            assert kernel.GetExitCodeProcess(handle, ctypes.byref(code))
            return code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def sleeper(tmp_path):
    marker = tmp_path / "owned-grandchild-pid.txt"
    child = tmp_path / "software_child.py"
    child.write_text("import os,time\nfrom pathlib import Path\nPath(" + repr(str(marker)) + ").write_text(str(os.getpid()))\ntime.sleep(30)\n", encoding="utf-8")
    script = "import subprocess,sys,time; subprocess.Popen([sys.executable," + repr(str(child)) + "]); print('ROOT_READY',flush=True); time.sleep(30)"
    return marker, [sys.executable, "-c", script]


def test_streams_partial_unicode_stderr_before_exit_and_keeps_error_code(tmp_path, capsys):
    run = evidence.Run(tmp_path / "run with spaces")
    ack = tmp_path / "output-observed.txt"
    script = ("import sys,time; from pathlib import Path; "
              "sys.stdout.write('Đang chạy — tiếng Việt'); sys.stdout.flush(); "
              "sys.stderr.write(' kiểm tra lỗi\\n' + 'é'*131072); sys.stderr.flush(); "
              "p=Path(" + repr(str(ack)) + "); "
              "exec('while not p.exists():\\n time.sleep(.02)'); sys.exit(7)")
    result = {}
    thread = threading.Thread(target=lambda: result.update(run.command("stream", [sys.executable, "-c", script], timeout=10)))
    thread.start()
    try:
        log = run.directory / "stream.log"
        wait_for(lambda: log.is_file() and "Đang chạy — tiếng Việt" in log.read_text(encoding="utf-8"))
        assert thread.is_alive() and not result
        assert "Đang chạy — tiếng Việt" in capsys.readouterr().out
    finally:
        ack.write_text("observed before process exit", encoding="utf-8")
        thread.join(12)
    assert not thread.is_alive()
    assert result["exit_code"] == 7 and result["outcome"] == "completed"
    assert "é" * 131072 in log.read_text(encoding="utf-8")
    assert "kiểm tra lỗi" in log.read_text(encoding="utf-8")
    assert json.loads(log.with_suffix(".command.json").read_text(encoding="utf-8"))["process_exit_code"] == 7


def test_silent_heartbeat_timeout_kills_only_owned_tree(tmp_path):
    run = evidence.Run(tmp_path / "timeout")
    marker, command = sleeper(tmp_path)
    result = run.command("timeout", command, timeout=2, heartbeat_seconds=.25)
    assert marker.is_file()
    pid = int(marker.read_text())
    wait_for(lambda: not alive(pid))
    assert result["exit_code"] is None and result["timed_out"] and not result["cancelled"]
    assert result["outcome"] == "timed_out" and result["process_exit_code"] is not None
    log = (run.directory / "timeout.log").read_text(encoding="utf-8")
    assert "Đang chạy: timeout" in log and "PROCESS_TIMEOUT" in log


def test_keyboard_interrupt_preserves_cancel_evidence_and_kills_owned_tree(tmp_path, monkeypatch):
    run = evidence.Run(tmp_path / "cancel")
    marker, command = sleeper(tmp_path)
    original = evidence._wait_output
    def interrupt(events, timeout):
        if marker.is_file():
            raise KeyboardInterrupt
        return original(events, timeout)
    monkeypatch.setattr(evidence, "_wait_output", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run.command("cancel", command, timeout=10)
    assert marker.is_file()
    wait_for(lambda: not alive(int(marker.read_text())))
    result = json.loads((run.directory / "cancel.command.json").read_text(encoding="utf-8"))
    assert result["cancelled"] and not result["timed_out"] and result["exit_code"] is None
    assert result["outcome"] == "cancelled" and result["process_exit_code"] is not None
