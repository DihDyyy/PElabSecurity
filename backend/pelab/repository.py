import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from .util import now

TERMINAL = {"completed", "failed", "interrupted"}


class Repository:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS analyses(
                id TEXT PRIMARY KEY, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                display_name TEXT NOT NULL, sha256 TEXT, model_id TEXT, status TEXT NOT NULL,
                label INTEGER, source_kind TEXT NOT NULL, payload TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_analysis_date ON analyses(created_at);
            CREATE INDEX IF NOT EXISTS idx_analysis_status ON analyses(status);
            CREATE TABLE IF NOT EXISTS events(
                seq INTEGER PRIMARY KEY AUTOINCREMENT, analysis_id TEXT NOT NULL,
                state TEXT NOT NULL, at TEXT NOT NULL,
                FOREIGN KEY(analysis_id) REFERENCES analyses(id) ON DELETE CASCADE
            );
            PRAGMA user_version=1;
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=10000")
        try:
            with db:
                yield db
        finally:
            db.close()

    def create(self, analysis_id, display_name, model_id, kind, provenance):
        timestamp = now()
        payload = {"id": analysis_id, "job_id": analysis_id, "display_name": display_name,
                   "model_id": model_id, "source_kind": kind, "provenance": provenance,
                   "status": "queued", "created_at": timestamp, "updated_at": timestamp,
                   "prediction": None, "explanation": {"status": "pending"} if model_id else {"status": "not_requested"},
                   "error": None, "timings": {}}
        with self.connect() as db:
            db.execute("INSERT INTO analyses VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (analysis_id, timestamp, timestamp, display_name, None, model_id, "queued", None, kind, json.dumps(payload, ensure_ascii=False, allow_nan=False)))
            db.execute("INSERT INTO events(analysis_id,state,at) VALUES(?,?,?)", (analysis_id, "queued", timestamp))
        return payload

    def update(self, analysis_id, patch):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload FROM analyses WHERE id=?", (analysis_id,)).fetchone()
            if row is None:
                return
            payload = json.loads(row[0])
            old_status = payload["status"]
            payload.update(patch)
            payload["updated_at"] = now()
            sha = payload.get("metadata", {}).get("sha256")
            label = (payload.get("prediction") or {}).get("label")
            db.execute("UPDATE analyses SET updated_at=?,sha256=?,status=?,label=?,payload=? WHERE id=?",
                       (payload["updated_at"], sha, payload["status"], label, json.dumps(payload, ensure_ascii=False, allow_nan=False), analysis_id))
            if payload["status"] != old_status:
                db.execute("INSERT INTO events(analysis_id,state,at) VALUES(?,?,?)", (analysis_id, payload["status"], payload["updated_at"]))

    def get(self, analysis_id):
        with self.connect() as db:
            row = db.execute("SELECT payload FROM analyses WHERE id=?", (analysis_id,)).fetchone()
            if row is None:
                return None
            payload = json.loads(row[0])
            payload["events"] = [dict(x) for x in db.execute("SELECT state,at FROM events WHERE analysis_id=? ORDER BY seq", (analysis_id,))]
            return payload

    def list(self, page=1, page_size=20, q=None, model_id=None, status=None, label=None, since=None, until=None):
        clauses, params = [], []
        for column, value in (("model_id", model_id), ("status", status), ("label", label)):
            if value is not None and value != "":
                clauses.append(column + "=?")
                params.append(value)
        if q:
            escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            clauses.append("(display_name LIKE ? ESCAPE '\\' OR sha256 LIKE ? ESCAPE '\\')")
            params.extend(["%" + escaped + "%"] * 2)
        if since:
            clauses.append("created_at>=?")
            params.append(since)
        if until:
            clauses.append("created_at<=?")
            params.append(until)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        with self.connect() as db:
            count = db.execute("SELECT COUNT(*) FROM analyses" + where, params).fetchone()[0]
            rows = db.execute("SELECT payload FROM analyses" + where + " ORDER BY created_at DESC LIMIT ? OFFSET ?", [*params, page_size, (page - 1) * page_size])
            items = []
            for row in rows:
                p = json.loads(row[0])
                items.append({k: p.get(k) for k in ("id", "display_name", "source_kind", "provenance", "created_at", "updated_at", "status", "model_id", "prediction", "error")} | {"sha256": p.get("metadata", {}).get("sha256"), "size": p.get("metadata", {}).get("size")})
        return {"items": items, "total": count, "page": page, "page_size": page_size}

    def delete(self, analysis_id):
        with self.connect() as db:
            row = db.execute("SELECT status FROM analyses WHERE id=?", (analysis_id,)).fetchone()
            if row is None:
                return False
            if row[0] not in TERMINAL:
                raise ValueError("Chỉ xóa tác vụ đã kết thúc.")
            db.execute("DELETE FROM analyses WHERE id=?", (analysis_id,))
        return True

    def recover(self):
        with self.connect() as db:
            ids = [r[0] for r in db.execute("SELECT id FROM analyses WHERE status NOT IN ('completed','failed','interrupted')")]
        for analysis_id in ids:
            self.update(analysis_id, {"status": "interrupted", "error": {"code": "ANALYSIS_INTERRUPTED", "message": "Tác vụ bị gián đoạn do dịch vụ khởi động lại; không tự phân tích lại mẫu."}})

    def counts(self):
        with self.connect() as db:
            return {"total": db.execute("SELECT COUNT(*) FROM analyses").fetchone()[0],
                    "by_status": {r[0]: r[1] for r in db.execute("SELECT status,COUNT(*) FROM analyses GROUP BY status")}}
