"""Job store and single-worker queue (SQLite, no external service).

One render at a time, by design: two FFmpeg jobs on one CPU core only make
both slower, and the queue keeps job history and lets a failed job be retried
without losing the files of the previous attempt.
"""
from __future__ import annotations

import json
import queue
import threading
import time
import traceback
import uuid
from pathlib import Path

from . import adapter, config, render

SQL = """
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY,
  status TEXT NOT NULL,
  spec TEXT NOT NULL,
  created REAL, started REAL, finished REAL,
  stage TEXT, progress INTEGER DEFAULT 0, message TEXT,
  output TEXT, qc TEXT, error TEXT, attempts INTEGER DEFAULT 0,
  retry_of TEXT, stages TEXT, driver TEXT
);
"""


class JobStore:
    def __init__(self, db_path: str | None = None):
        import sqlite3
        config.ensure_dirs()
        self.db_path = db_path or str(config.DB_PATH)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(SQL)
        self._conn.commit()

    def create(self, spec: dict, retry_of: str | None = None) -> str:
        jid = "job_" + uuid.uuid4().hex[:12]
        with self._lock:
            self._conn.execute(
                "INSERT INTO jobs (id,status,spec,created,progress,message,retry_of) VALUES (?,?,?,?,?,?,?)",
                (jid, "queued", json.dumps(spec, ensure_ascii=False), time.time(), 0, "queued", retry_of),
            )
            self._conn.commit()
        return jid

    def update(self, jid: str, **fields) -> None:
        if not fields:
            return
        cols = ", ".join(f"{k}=?" for k in fields)
        with self._lock:
            self._conn.execute(f"UPDATE jobs SET {cols} WHERE id=?", (*fields.values(), jid))
            self._conn.commit()

    def get(self, jid: str) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
        return self._row(row) if row else None

    def list(self, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM jobs ORDER BY created DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row(r) for r in rows]

    @staticmethod
    def _row(row) -> dict:
        d = dict(row)
        for key in ("spec", "qc"):
            if d.get(key):
                try:
                    d[key] = json.loads(d[key])
                except Exception:
                    pass
        return d


class Worker(threading.Thread):
    """Pulls jobs off the queue and renders them one at a time."""

    def __init__(self, store: JobStore):
        super().__init__(daemon=True)
        self.store = store
        self.q: "queue.Queue[str]" = queue.Queue()
        self.current: str | None = None

    def submit(self, jid: str) -> None:
        self.q.put(jid)

    def run(self) -> None:
        while True:
            jid = self.q.get()
            if jid is None:
                return
            job = self.store.get(jid)
            if not job:
                continue
            self.current = jid
            self.store.update(jid, status="running", started=time.time(), stage="start", progress=1,
                              message="starting", attempts=(job.get("attempts") or 0) + 1)
            job_dir = config.JOBS_DIR / jid
            job_dir.mkdir(parents=True, exist_ok=True)

            def progress(stage: str, pct: int, msg: str = "", _jid=jid, _dir=job_dir) -> None:
                self.store.update(_jid, stage=stage, progress=int(pct), message=msg)
                sf = _dir / "stages.json"
                if sf.exists():
                    try:
                        self.store.update(_jid, stages=sf.read_text(encoding="utf-8"))
                    except Exception:
                        pass

            try:
                driver = (job["spec"].get("engine") or "local").strip()
                if driver in ("local", "composer-cpu", ""):
                    driver = "local-stub"
                wa = adapter.WorkerAdapter(driver)
                self.store.update(jid, driver=wa.driver.name)
                result = wa.run(jid, job["spec"], job_dir, progress=progress)
                self.store.update(
                    jid, status="done", finished=time.time(), progress=100, stage="done",
                    message="rendered", output=result["output"],
                    qc=json.dumps(result["qc"], ensure_ascii=False),
                )
            except Exception as exc:
                tb = traceback.format_exc(limit=3)
                self.store.update(jid, status="failed", finished=time.time(), stage="failed",
                                  message=str(exc)[:400], error=tb[-1500:])
            finally:
                self.current = None
                self.q.task_done()


class Service:
    _instance = None

    def __init__(self):
        self.store = JobStore()
        self.worker = Worker(self.store)
        self.worker.start()

    @classmethod
    def get(cls) -> "Service":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def submit(self, spec: dict) -> str:
        jid = self.store.create(spec)
        self.worker.submit(jid)
        return jid

    def resume_interrupted(self) -> list[str]:
        """Re-queue jobs a dead session left behind; render resumes per stage."""
        resumed = []
        for job in self.store.list(200):
            if job["status"] in ("running", "queued"):
                self.store.update(job["id"], status="queued", message="resuming")
                self.worker.submit(job["id"])
                resumed.append(job["id"])
        return resumed

    def cancel(self, jid: str) -> bool:
        job = self.store.get(jid)
        if not job:
            return False
        try:
            adapter.driver_for((job.get("driver") or "local-stub")).cancel(jid)
        except Exception:
            pass
        self.store.update(jid, status="cancelled", message="cancelled by user")
        return True

    def retry(self, jid: str) -> str | None:
        job = self.store.get(jid)
        if not job:
            return None
        new_id = self.store.create(job["spec"], retry_of=jid)
        self.worker.submit(new_id)
        return new_id
