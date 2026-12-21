"""Remote GPU worker protocol.

The UI and the bot never talk to a model directly: they submit a job to the
engine, and the engine dispatches it to a backend. A backend is either the
local CPU composer or a remote worker (today: a Kaggle notebook with a free
GPU). Every backend implements the same three calls, so the rest of the system
does not care where the pixels come from:

    submit(job_id, spec, workdir) -> {"remote_id": ...}
    poll(job_id)                  -> {"status", "stage", "progress", "message"}
    fetch(job_id, dest)           -> {"video": path, "qc": dict|None, "log": path}

Progress travels as log lines on the worker:
    ZVS_PROGRESS <0-100> <stage> <message>
    ZVS_QC {json}
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import qc as qc_mod

PROGRESS_RE = re.compile(r"ZVS_PROGRESS\s+(\d{1,3})\s+(\S+)\s*(.*)")
QC_RE = re.compile(r"ZVS_QC\s+(\{.*\})")


class Transport:
    name = "base"

    def submit(self, job_id: str, spec: dict, workdir: Path) -> dict:
        raise NotImplementedError

    def poll(self, job_id: str) -> dict:
        raise NotImplementedError

    def fetch(self, job_id: str, dest: Path) -> dict:
        raise NotImplementedError


class LocalStubTransport(Transport):
    """Runs the same job shape on this box.

    This is the acceptance path when no GPU host is reachable: the protocol
    (submit -> poll -> fetch -> QC) is exercised for real, the pixels come from
    the CPU composer, and the UI labels them as such.
    """

    name = "local-stub"

    def __init__(self, render_fn):
        self.render_fn = render_fn
        self._state: dict[str, dict] = {}

    def submit(self, job_id: str, spec: dict, workdir: Path) -> dict:
        import threading

        state = {"status": "running", "stage": "start", "progress": 0, "message": "", "result": None}
        self._state[job_id] = state

        def progress(stage, pct, msg=""):
            state.update(stage=stage, progress=int(pct), message=msg)

        def run():
            try:
                res = self.render_fn(spec, str(workdir), progress=progress)
                state.update(status="complete", stage="done", progress=100, message="rendered", result=res)
            except Exception as exc:
                state.update(status="failed", stage="failed", message=str(exc)[:400])

        threading.Thread(target=run, daemon=True).start()
        return {"remote_id": job_id, "transport": self.name}

    def poll(self, job_id: str) -> dict:
        s = self._state.get(job_id, {})
        return {k: s.get(k) for k in ("status", "stage", "progress", "message")}

    def fetch(self, job_id: str, dest: Path) -> dict:
        res = (self._state.get(job_id) or {}).get("result") or {}
        return {"video": res.get("output"), "qc": res.get("qc"), "log": None}


class KaggleTransport(Transport):
    """Push a Kaggle kernel that renders the job, poll it, download artifacts.

    Credentials come from KAGGLE_USERNAME / KAGGLE_KEY in the environment or
    ~/.kaggle/kaggle.json. Nothing is written into the repo. Untested from this
    environment (no Kaggle API key here) - the code path is exercised with the
    local stub instead; see docs/PROTOCOL.md.
    """

    name = "kaggle"
    API = "https://www.kaggle.com/api/v1"

    def __init__(self, kernel: str = "zvs-video-worker"):
        self.username, self.key = self._credentials()
        self.kernel = kernel
        self.owner = self.username

    @staticmethod
    def _credentials() -> tuple[str, str]:
        user = os.environ.get("KAGGLE_USERNAME", "")
        key = os.environ.get("KAGGLE_KEY", "")
        if user and key:
            return user, key
        path = Path(os.environ.get("KAGGLE_CONFIG_DIR", str(Path.home() / ".kaggle"))) / "kaggle.json"
        if path.exists():
            data = json.loads(path.read_text())
            return data.get("username", ""), data.get("key", "")
        return "", ""

    def available(self) -> bool:
        return bool(self.username and self.key)

    def _request(self, method: str, path: str, body: dict | None = None, raw: bool = False):
        url = f"{self.API}{path}"
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        token = base64.b64encode(f"{self.username}:{self.key}".encode()).decode()
        req.add_header("Authorization", f"Basic {token}")
        req.add_header("Content-Type", "application/json")
        req.add_header("User-Agent", "zvs/1.0")
        with urllib.request.urlopen(req, timeout=120) as r:
            payload = r.read()
        return payload if raw else json.loads(payload or b"{}")

    def submit(self, job_id: str, spec: dict, workdir: Path) -> dict:
        if not self.available():
            raise RuntimeError("Kaggle credentials missing (KAGGLE_USERNAME / KAGGLE_KEY)")
        notebook = self._notebook(job_id, spec)
        slug = f"{self.kernel}-{job_id.replace('_', '-')}"
        body = {
            "slug": f"{self.owner}/{slug}",
            "newTitle": f"ZVS {job_id}",
            "text": notebook,
            "language": "python",
            "kernelType": "notebook",
            "isPrivate": True,
            "enableGpu": True,
            "enableInternet": True,
            "datasetDataSources": [],
            "competitionDataSources": [],
            "kernelDataSources": [],
        }
        try:
            self._request("POST", "/kernels/push", body)
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"kaggle push failed: {exc.code} {exc.read()[:300]!r}")
        return {"remote_id": f"{self.owner}/{slug}", "transport": self.name}

    def poll(self, job_id: str) -> dict:
        remote_id = f"{self.owner}/{self.kernel}-{job_id.replace('_', '-')}"
        owner, slug = remote_id.split("/")
        try:
            data = self._request("GET", f"/kernels/status?userName={owner}&kernelSlug={slug}")
        except urllib.error.HTTPError:
            return {"status": "unknown", "stage": "poll", "progress": 0, "message": "status unavailable"}
        status = (data.get("status") or "").lower()
        log = ""
        try:
            log = self._log(owner, slug)
        except Exception:
            pass
        stage, progress, message = "queued", 0, ""
        for line in log.splitlines()[::-1]:
            m = PROGRESS_RE.search(line)
            if m:
                progress, stage, message = int(m.group(1)), m.group(2), m.group(3).strip()
                break
        mapped = {"running": "running", "queued": "queued", "complete": "complete",
                  "error": "failed", "cancelacknowledged": "failed"}.get(status, "running")
        return {"status": mapped, "stage": stage, "progress": progress, "message": message or status}

    def _log(self, owner: str, slug: str) -> str:
        raw = self._request("GET", f"/kernels/output?userName={owner}&kernelSlug={slug}&fileName=log.txt", raw=True)
        return raw.decode("utf-8", "replace")

    def fetch(self, job_id: str, dest: Path) -> dict:
        remote_id = f"{self.owner}/{self.kernel}-{job_id.replace('_', '-')}"
        owner, slug = remote_id.split("/")
        dest.mkdir(parents=True, exist_ok=True)
        files = {}
        for name in ("video.mp4", "qc.json", "subtitles.srt", "log.txt"):
            try:
                raw = self._request(
                    "GET", f"/kernels/output?userName={owner}&kernelSlug={slug}&fileName={name}", raw=True
                )
                (dest / name).write_bytes(raw)
                files[name] = str(dest / name)
            except urllib.error.HTTPError:
                continue
        qc_data = None
        if (dest / "qc.json").exists():
            try:
                qc_data = json.loads((dest / "qc.json").read_text())
            except Exception:
                qc_data = None
        return {"video": files.get("video.mp4"), "qc": qc_data, "log": files.get("log.txt")}

    @staticmethod
    def _notebook(job_id: str, spec: dict) -> str:
        here = Path(__file__).resolve().parents[2]
        src = (here / "worker" / "kaggle" / "zvs_worker.py").read_text(encoding="utf-8")
        header = (
            f"JOB_ID = {job_id!r}\nSPEC = json.loads({json.dumps(json.dumps(spec, ensure_ascii=False))!r})\n"
        )
        lines = src.splitlines()
        body = "\n".join(
            (line if line.startswith(("import", "from", "def ", "class ", "    ", ")", "#", "@")) or not line.strip()
             else line) for line in lines
        )
        return header + "\n" + body


def run(engine: str, spec: dict, job_id: str, job_dir: Path, progress=None) -> dict:
    """Dispatch a job to a remote transport, then QC the artifact locally."""
    from . import render

    transport: Transport
    if engine in ("local", "composer-cpu", ""):
        transport = LocalStubTransport(render.render)
    else:
        transport = KaggleTransport()
        if not transport.available():
            raise RuntimeError("remote engine requested but no Kaggle credentials are configured")

    if progress:
        progress("dispatch", 5, f"engine {engine} via {transport.name}")
    info = transport.submit(job_id, spec, job_dir)
    deadline = time.time() + float(spec.get("timeout_seconds", 3600))
    while time.time() < deadline:
        st = transport.poll(job_id)
        if progress:
            progress(st.get("stage") or "running", int(st.get("progress") or 0), st.get("message") or "")
        if st.get("status") == "complete":
            break
        if st.get("status") == "failed":
            raise RuntimeError(f"remote job failed: {st.get('message')}")
        time.sleep(5)
    else:
        raise RuntimeError("remote job timed out")

    out_dir = job_dir / "remote"
    files = transport.fetch(job_id, out_dir)
    if not files.get("video"):
        raise RuntimeError("remote job finished without a video artifact")
    final = job_dir / "video.mp4"
    shutil.copyfile(files["video"], final)
    report = files.get("qc") or qc_mod.inspect(str(final))
    (job_dir / "qc.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return {"output": str(final), "subtitles": str(job_dir / "subtitles.srt"), "qc": report,
            "engine": engine, "remote": info}
