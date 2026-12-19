"""Mỗi tác vụ có process riêng; terminate + join khi timeout, hỗ trợ Windows spawn."""
import multiprocessing as mp
import time
from .errors import LabError


def _entry(connection, target, args):
    try:
        result = target(connection, *args)
        connection.send({"type": "result", "value": result})
    except LabError as exc:
        connection.send({"type": "error", "error": exc.as_dict(), "http_status": exc.status})
    except Exception:
        import traceback
        traceback.print_exc()
        connection.send({"type": "error", "error": {"code": "ANALYSIS_FAILED", "message": "Xử lý thất bại trong worker; kiểm tra dependency và cấu hình local."}, "http_status": 500})
    finally:
        connection.close()


def run_isolated(target, args=(), timeout=120, on_event=None, cancel=None):
    context = mp.get_context("spawn")
    parent, child = context.Pipe(duplex=False)
    process = context.Process(target=_entry, args=(child, target, args), daemon=True)
    started = time.monotonic()
    process.start()
    child.close()
    try:
        while True:
            if (cancel is not None and cancel.is_set()) or time.monotonic() - started >= timeout:
                raise LabError("ANALYSIS_TIMEOUT", "Tác vụ quá thời gian hoặc dịch vụ đang dừng; worker đã được kết thúc.", 408)
            if parent.poll(0.05):
                try:
                    message = parent.recv()
                except EOFError as exc:
                    raise LabError("WORKER_FAILED", "Worker dừng trước khi trả kết quả.", 500) from exc
                if message["type"] == "result":
                    return message["value"]
                if message["type"] == "error":
                    error = message["error"]
                    raise LabError(error["code"], error["message"], message["http_status"])
                if on_event:
                    on_event(message["value"])
            elif not process.is_alive():
                raise LabError("WORKER_FAILED", "Worker kết thúc bất thường.", 500)
    finally:
        if process.is_alive():
            process.terminate()
        process.join(timeout=3)
        if process.is_alive():
            process.kill()
            process.join(timeout=3)
        parent.close()


def emit(connection, patch):
    connection.send({"type": "event", "value": patch})
