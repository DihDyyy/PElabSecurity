import multiprocessing as mp
import time
from dataclasses import replace
import pytest
from backend.pelab.config import Settings
from backend.pelab.errors import LabError
from backend.pelab.processes import run_isolated
from backend.pelab.reports import report, safe_csv
from backend.pelab.repository import Repository


def slow_worker(connection, *args):
    time.sleep(15)
    return {"unexpected": True}


def test_repository_pagination_filters_sql_parameters_and_recovery(tmp_path):
    repo = Repository(tmp_path / "test.sqlite3")
    for i in range(7):
        repo.create(str(i), f"tệp-{i}", "m-a" if i % 2 else "m-b", "features", {"environment": "feature-only"})
        repo.update(str(i), {"status": "completed", "prediction": {"label": i % 2}, "metadata": {"sha256": str(i).zfill(64)}})
    assert len(repo.list(page=2, page_size=3)["items"]) == 3
    assert repo.list(model_id="m-a", label=1)["total"] == 3
    assert repo.list(q="' OR 1=1 --")["total"] == 0
    assert repo.list(q="tệp-3")["total"] == 1
    repo.create("active", "dở dang", None, "pe", {})
    with pytest.raises(ValueError):
        repo.delete("active")
    repo.recover()
    assert repo.get("active")["status"] == "interrupted"
    assert repo.delete("3") and repo.get("3") is None
    assert repo.counts()["total"] == 7


def test_reports_escape_markup_csv_and_exclude_vector():
    payload = {"id": "software-test", "display_name": '=HYPERLINK("x")', "metadata": {"text": '<script>alert("x")</script>'},
               "vector": [1, 2], "provenance": {"environment": "feature-only"}, "prediction": {"threshold": .4}, "explanation": {"unit": "log-odds"}}
    html, _ = report(payload, "html")
    assert '<script>alert' not in html and '&lt;script&gt;' in html
    csv, _ = report(payload, "csv")
    assert "'=HYPERLINK" in csv
    assert safe_csv("  +1") == "'  +1"
    assert safe_csv("@SUM(A1)").startswith("'")
    json, _ = report(payload, "json")
    assert '"vector"' not in json and "log-odds" in json and "threshold" in json
    assert "base64" not in json


def test_timeout_kills_child_process():
    before = {p.pid for p in mp.active_children()}
    with pytest.raises(LabError) as exc:
        run_isolated(slow_worker, timeout=.2)
    assert exc.value.code == "ANALYSIS_TIMEOUT"
    assert not {p.pid for p in mp.active_children()} - before


def test_job_timeout_and_startup_cleanup(tmp_path, monkeypatch):
    pytest.importorskip("pydantic")
    from backend.pelab import jobs
    settings = replace(Settings.from_env(), data_dir=tmp_path / "state", timeout_seconds=.2, workers=1, max_queued=0)
    repo = Repository(settings.data_dir / "test.sqlite3")
    settings.temp_dir.mkdir(parents=True, exist_ok=True)
    stale = settings.temp_dir / "old.upload"
    stale.write_text("non-PE text for cleanup test", encoding="utf-8")
    monkeypatch.setattr(jobs, "analysis_worker", slow_worker)
    service = jobs.JobService(settings, repo)
    service.start()
    assert not stale.exists()
    path = settings.temp_dir / "test.upload"
    path.write_text("non-PE text for timeout test", encoding="utf-8")
    try:
        service.reserve()
        with pytest.raises(LabError) as exc:
            service.reserve()
        assert exc.value.code == "QUEUE_FULL"
        result = service.submit_reserved(path, "pe", "software timeout check", None, {"environment": "test"})
        end = time.monotonic() + 6
        while time.monotonic() < end and repo.get(result["id"])["status"] != "failed":
            time.sleep(.05)
        assert repo.get(result["id"])["error"]["code"] == "ANALYSIS_TIMEOUT"
        end = time.monotonic() + 2
        while path.exists() and time.monotonic() < end:
            time.sleep(.01)
        assert not path.exists()
    finally:
        service.close()


def test_cleanup_retry_does_not_lose_worker_capacity(tmp_path, monkeypatch):
    pytest.importorskip("pydantic")
    from pathlib import Path
    from backend.pelab.jobs import JobService
    settings = replace(Settings.from_env(), data_dir=tmp_path / "state")
    repo = Repository(settings.data_dir / "test.sqlite3")
    service = JobService(settings, repo)
    path = tmp_path / "text.upload"
    path.write_text("software-only non-PE text", encoding="utf-8")
    original = Path.unlink
    attempts = []
    def temporarily_locked(self, *args, **kwargs):
        if self == path and not attempts:
            attempts.append(1)
            raise PermissionError("software simulation of a temporary lock")
        return original(self, *args, **kwargs)
    monkeypatch.setattr(Path, "unlink", temporarily_locked)
    assert not service.cleanup(path)
    service.retry_cleanup()
    assert not path.exists() and not service.cleanup_pending
