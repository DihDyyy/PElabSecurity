import logging
import queue
import threading
import time
import uuid
from .errors import LabError
from .processes import run_isolated
from .worker import analysis_worker

logger = logging.getLogger("pelab.jobs")


class JobService:
    def __init__(self, settings, repository):
        self.settings = settings
        self.repository = repository
        self.queue = queue.Queue()
        self.stop = threading.Event()
        self.capacity = threading.BoundedSemaphore(settings.workers + settings.max_queued)
        self.threads = []
        self.cleanup_pending = set()
        self.cleanup_jobs = {}
        self.cleanup_lock = threading.Lock()

    def cleanup(self, path, analysis_id=None):
        try:
            path.unlink(missing_ok=True)
            with self.cleanup_lock:
                self.cleanup_pending.discard(path)
                pending_id = self.cleanup_jobs.pop(path, None)
            if pending_id:
                try:
                    self.repository.update(pending_id, {"temporary_file_cleanup": "completed"})
                except Exception:
                    logger.error("job=%s code=CLEANUP_RECORD_FAILED", pending_id)
            return True
        except OSError:
            with self.cleanup_lock:
                self.cleanup_pending.add(path)
                if analysis_id:
                    self.cleanup_jobs[path] = analysis_id
            logger.warning("code=TEMP_CLEANUP_PENDING")
            return False

    def retry_cleanup(self):
        with self.cleanup_lock:
            paths = list(self.cleanup_pending)
        for path in paths:
            self.cleanup(path)

    def start(self):
        self.settings.temp_dir.mkdir(parents=True, exist_ok=True)
        self.repository.recover()
        for path in self.settings.temp_dir.glob("*.upload"):
            self.cleanup(path)
        for i in range(self.settings.workers):
            thread = threading.Thread(target=self._loop, name=f"pelab-coordinator-{i}", daemon=True)
            thread.start()
            self.threads.append(thread)

    def reserve(self):
        if self.stop.is_set() or not self.capacity.acquire(blocking=False):
            raise LabError("QUEUE_FULL", "Hàng đợi đã đầy; thử lại sau khi tác vụ hiện tại hoàn tất.", 429)

    def release(self):
        self.capacity.release()

    def submit_reserved(self, path, kind, name, model_id, provenance):
        analysis_id = str(uuid.uuid4())
        self.repository.create(analysis_id, name, model_id, kind, provenance)
        self.queue.put((analysis_id, path, kind, model_id))
        return {"id": analysis_id, "job_id": analysis_id, "status": "queued"}

    def _loop(self):
        while not self.stop.is_set():
            try:
                analysis_id, path, kind, model_id = self.queue.get(timeout=0.2)
            except queue.Empty:
                self.retry_cleanup()
                continue
            start = time.perf_counter()
            try:
                result = run_isolated(analysis_worker, (str(path), kind, model_id, self.settings),
                                      self.settings.timeout_seconds, lambda p: self.repository.update(analysis_id, p), self.stop)
                self.repository.update(analysis_id, result)
                logger.info("job=%s state=completed", analysis_id)
            except LabError as exc:
                self._record_failure(analysis_id, exc, start)
                logger.warning("job=%s code=%s", analysis_id, exc.code)
            except Exception:
                self._record_failure(analysis_id, LabError("ANALYSIS_FAILED", "Lỗi điều phối tác vụ.", 500), start)
                logger.error("job=%s code=ANALYSIS_FAILED", analysis_id)
            finally:
                try:
                    cleaned = self.cleanup(path, analysis_id)
                    self.repository.update(analysis_id, {"temporary_file_cleanup": "completed" if cleaned else "pending_retry"})
                except Exception:
                    logger.error("job=%s code=CLEANUP_RECORD_FAILED", analysis_id)
                finally:
                    self.capacity.release()
                    self.queue.task_done()

    def _record_failure(self, analysis_id, error, start):
        try:
            existing = self.repository.get(analysis_id) or {}
            patch = {"status": "failed", "error": error.as_dict(), "worker_elapsed_ms": (time.perf_counter() - start) * 1000}
            # Worker/IPC hoặc timeout khi explaining đều phải giữ prediction đã đo.
            if existing.get("prediction"):
                patch.update(status="completed", error=None,
                             explanation={"status": "failed", "error": {"code": "EXPLANATION_FAILED", "message": error.message}})
            self.repository.update(analysis_id, patch)
        except Exception:
            logger.error("job=%s code=JOB_RECORD_FAILED", analysis_id)

    def close(self):
        self.stop.set()
        for thread in self.threads:
            thread.join(timeout=8)
        while True:
            try:
                analysis_id, path, _, _ = self.queue.get_nowait()
            except queue.Empty:
                break
            try:
                self.cleanup(path, analysis_id)
                self.repository.update(analysis_id, {"status": "interrupted", "error": {"code": "ANALYSIS_INTERRUPTED", "message": "Dịch vụ đã dừng trước khi xử lý."}})
            finally:
                self.capacity.release()
                self.queue.task_done()
        self.retry_cleanup()
