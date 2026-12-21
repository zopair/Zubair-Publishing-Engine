"""GPU Worker Adapter.

One interface for "put this job on some compute and give me the file back":

    adapter.submit(job_id, spec)      -> {"remote_id": ...}
    adapter.status(job_id)            -> {status, stage, progress, message}
    adapter.result(job_id, dest)      -> {video, qc, log}
    adapter.cancel(job_id)            -> bool

Drivers underneath are pluggable: a local stub, an HTTP worker on any GPU box,
Kaggle, Colab. The bot and the Mini App never name a driver: they only see the
job API, so swapping a driver changes nothing above this file.

Policy note (see docs/POLICY-KAGGLE.md): Kaggle's staff have stated that
"image generation services" and general service hosting are not an appropriate
use of their no-cost compute, so the Kaggle driver ships disabled by default.
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import qc as qc_mod


class Driver:
    name = "base"
    kind = "generic"

    def available(self) -> tuple[bool, str]:
        return (False, "not implemented")

    def submit(self, job_id: str, spec: dict, workdir: Path) -> dict:
        raise NotImplementedError

    def status(self, job_id: str) -> dict:
        raise NotImplementedError

    def result(self, job_id: str, dest: Path) -> dict:
        raise NotImplementedError

    def cancel(self, job_id: str) -> bool:
        return False


class LocalStubDriver(Driver):
    """Runs the job on this machine through the same state machine.

    The acceptance path when no GPU is reachable: the protocol is exercised for
    real, the pixels come from the CPU composer, and the UI is told so.
    """

    name = "local-stub"
    kind = "cpu"

    def __init__(self, render_fn=None):
        self._render = render_fn
        self._state: dict[str, dict] = {}
        self._cancel: set[str] = set()

    def _render_fn(self):
        if self._render is None:
            from . import render
            self._render = render.render
        return self._render

    def available(self) -> tuple[bool, str]:
        return True, "always"

    def submit(self, job_id: str, spec: dict, workdir: Path) -> dict:
        state = {"status": "running", "stage": "start", "progress": 0, "message": "", "result": None}
        self._state[job_id] = state

        def progress(stage, pct, msg=""):
            if job_id in self._cancel:
                raise RuntimeError("cancelled")
            state.update(stage=stage, progress=int(pct), message=msg)

        def run():
            try:
                res = self._render_fn()(spec, str(workdir), progress=progress)
                state.update(status="complete", stage="done", progress=100, message="rendered", result=res)
            except Exception as exc:
                state.update(status="cancelled" if job_id in self._cancel else "failed",
                             stage="cancelled" if job_id in self._cancel else "failed",
                             message=str(exc)[:400])

        threading.Thread(target=run, daemon=True).start()
        return {"remote_id": job_id, "driver": self.name}

    def status(self, job_id: str) -> dict:
        s = self._state.get(job_id, {})
        return {k: s.get(k) for k in ("status", "stage", "progress", "message")}

    def result(self, job_id: str, dest: Path) -> dict:
        res = (self._state.get(job_id) or {}).get("result") or {}
        return {"video": res.get("output"), "qc": res.get("qc"), "log": None}

    def cancel(self, job_id: str) -> bool:
        self._cancel.add(job_id)
        return True


class HttpWorkerDriver(Driver):
    """Any GPU box running `python -m zvs.worker_server`.

    This is the driver to use with a free GPU host that permits background
    compute, or with your own machine once it has a card. Credentials are a
    bearer token read from the environment at wiring time, never stored in the
    repo or in job rows.
    """

    name = "http-worker"
    kind = "gpu"

    def __init__(self, base_url: str | None = None, token: str | None = None):
        self.base = (base_url or os.environ.get("ZVS_WORKER_URL", "")).rstrip("/")
        self.token = token or os.environ.get("ZVS_WORKER_TOKEN", "")

    def available(self) -> tuple[bool, str]:
        if not self.base:
            return False, "ZVS_WORKER_URL is not set"
        try:
            with urllib.request.urlopen(self.base + "/health", timeout=8) as r:
                info = json.loads(r.read() or b"{}")
            return True, f"worker up: {info.get('gpu') or 'no gpu'}"
        except Exception as exc:
            return False, f"worker unreachable: {exc}"

    def _req(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read() or b"{}")

    def submit(self, job_id: str, spec: dict, workdir: Path) -> dict:
        return self._req("POST", "/jobs", {"id": job_id, "spec": spec})

    def status(self, job_id: str) -> dict:
        try:
            return self._req("GET", f"/jobs/{job_id}")
        except Exception as exc:
            return {"status": "running", "stage": "poll", "progress": 0, "message": f"{exc}"}

    def result(self, job_id: str, dest: Path) -> dict:
        dest.mkdir(parents=True, exist_ok=True)
        meta = self._req("GET", f"/jobs/{job_id}/artifacts")
        for name in ("video.mp4", "qc.json", "subtitles.srt", "log.txt"):
            if name not in (meta.get("files") or []):
                continue
            url = f"{self.base}/jobs/{job_id}/file/{name}"
            req = urllib.request.Request(url)
            if self.token:
                req.add_header("Authorization", f"Bearer {self.token}")
            with urllib.request.urlopen(req, timeout=300) as r, open(dest / name, "wb") as f:
                shutil.copyfileobj(r, f)
        qc_data = None
        if (dest / "qc.json").exists():
            try:
                qc_data = json.loads((dest / "qc.json").read_text())
            except Exception:
                qc_data = None
        return {"video": str(dest / "video.mp4") if (dest / "video.mp4").exists() else None,
                "qc": qc_data, "log": str(dest / "log.txt") if (dest / "log.txt").exists() else None}

    def cancel(self, job_id: str) -> bool:
        try:
            self._req("POST", f"/jobs/{job_id}/cancel")
            return True
        except Exception:
            return False


class KaggleDriver(Driver):
    """Kaggle notebook driver. Disabled by default for policy reasons.

    Kaggle documents the Kernels API for pushing notebook versions, and its GPU
    guide recommends the API over interactive sessions. But Kaggle staff have
    said non-data-science workloads - explicitly including "image generation
    services" - are not an appropriate use of the free compute and may be
    stopped. Enabling this driver is a decision the owner makes with that in
    view; the code stays here, the switch stays off.
    """

    name = "kaggle"
    kind = "gpu"
    API = "https://www.kaggle.com/api/v1"
    POLICY = "disabled: Kaggle AUP/staff guidance excludes image-generation services"

    def __init__(self, kernel: str = "zvs-video-worker"):
        self.username = os.environ.get("KAGGLE_USERNAME", "")
        self.key = os.environ.get("KAGGLE_KEY", "")
        if not (self.username and self.key):
            cfg = Path(os.environ.get("KAGGLE_CONFIG_DIR", str(Path.home() / ".kaggle"))) / "kaggle.json"
            if cfg.exists():
                data = json.loads(cfg.read_text())
                self.username, self.key = data.get("username", ""), data.get("key", "")
        self.kernel = kernel

    def available(self) -> tuple[bool, str]:
        if os.environ.get("ZVS_ENABLE_KAGGLE") != "1":
            return False, self.POLICY
        if not (self.username and self.key):
            return False, "no Kaggle credentials (vault wiring step not done)"
        return True, "kaggle api ready"

    def _req(self, method: str, path: str, body: dict | None = None, raw: bool = False):
        import base64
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

    def _slug(self, job_id: str) -> str:
        return f"{self.kernel}-{job_id.replace('_', '-')}"

    def submit(self, job_id: str, spec: dict, workdir: Path) -> dict:
        if not self.available()[0]:
            raise RuntimeError(self.available()[1])
        from .worker.kaggle_notebook import build_notebook
        body = {
            "slug": f"{self.username}/{self._slug(job_id)}",
            "newTitle": f"ZVS {job_id}",
            "text": build_notebook(job_id, spec),
            "language": "python",
            "kernelType": "notebook",
            "isPrivate": True,
            "enableGpu": True,
            "enableInternet": True,
        }
        self._req("POST", "/kernels/push", body)
        return {"remote_id": f"{self.username}/{self._slug(job_id)}", "driver": self.name}

    def status(self, job_id: str) -> dict:
        slug = self._slug(job_id)
        try:
            data = self._req("GET", f"/kernels/status?userName={self.username}&kernelSlug={slug}")
        except Exception as exc:
            return {"status": "running", "stage": "poll", "progress": 0, "message": str(exc)[:200]}
        state = (data.get("status") or "").lower()
        mapped = {"complete": "complete", "error": "failed", "cancelacknowledged": "cancelled"}.get(state, "running")
        return {"status": mapped, "stage": state or "running", "progress": 50 if mapped == "running" else 100,
                "message": state}

    def result(self, job_id: str, dest: Path) -> dict:
        slug = self._slug(job_id)
        dest.mkdir(parents=True, exist_ok=True)
        for name in ("video.mp4", "qc.json", "subtitles.srt", "log.txt"):
            try:
                raw = self._req("GET", f"/kernels/output?userName={self.username}&kernelSlug={slug}&fileName={name}",
                                raw=True)
                (dest / name).write_bytes(raw)
            except urllib.error.HTTPError:
                continue
        qc_data = None
        if (dest / "qc.json").exists():
            try:
                qc_data = json.loads((dest / "qc.json").read_text())
            except Exception:
                qc_data = None
        return {"video": str(dest / "video.mp4") if (dest / "video.mp4").exists() else None,
                "qc": qc_data, "log": str(dest / "log.txt") if (dest / "log.txt").exists() else None}

    def cancel(self, job_id: str) -> bool:
        try:
            self._req("POST", "/kernels/cancel", {"slug": f"{self.username}/{self._slug(job_id)}"})
            return True
        except Exception:
            return False


class ColabDriver(Driver):
    """Colab has no supported automation API: it is a manual driver by design."""

    name = "colab"
    kind = "gpu"

    def available(self) -> tuple[bool, str]:
        return False, "Colab offers no supported API for automated runs; open the notebook by hand"

    def submit(self, job_id, spec, workdir):
        raise RuntimeError(self.available()[1])

    def status(self, job_id):
        return {"status": "failed", "stage": "manual", "progress": 0, "message": self.available()[1]}

    def result(self, job_id, dest):
        return {"video": None, "qc": None, "log": None}


def _zerogpu():
    from .zerogpu import ZeroGPUSpaceDriver
    return ZeroGPUSpaceDriver()


DRIVERS = {
    "local-stub": LocalStubDriver,
    "zerogpu": _zerogpu,
    "http-worker": HttpWorkerDriver,
    "kaggle": KaggleDriver,
    "colab": ColabDriver,
}


def driver_for(name: str) -> Driver:
    if name in ("local", "composer-cpu", "", None):
        return LocalStubDriver()
    cls = DRIVERS.get(name)
    if not cls:
        raise RuntimeError(f"unknown worker driver: {name}")
    return cls() if not callable(cls) or isinstance(cls, type) else cls()


def registry() -> list[dict]:
    """What the UI shows: drivers, availability and the reason when unavailable."""
    out = []
    for name, cls in DRIVERS.items():
        d = cls()
        ok, why = d.available()
        out.append({"id": name, "kind": d.kind, "available": ok, "reason": why})
    return out


class WorkerAdapter:
    """The single object the engine talks to. Never leaks the driver upward."""

    def __init__(self, driver: str | None = None):
        self.driver_name = driver or os.environ.get("ZVS_WORKER_DRIVER", "local-stub")
        self.driver = driver_for(self.driver_name)
        self._active: dict[str, str] = {}

    def run(self, job_id: str, spec: dict, job_dir: Path, progress=None) -> dict:
        ok, why = self.driver.available()
        if not ok:
            raise RuntimeError(f"driver {self.driver.name} unavailable: {why}")
        if progress:
            progress("dispatch", 3, f"{self.driver.name}: {why}")
        info = self.driver.submit(job_id, spec, job_dir)
        deadline = time.time() + float(spec.get("timeout_seconds", 7200))
        while time.time() < deadline:
            st = self.driver.status(job_id)
            if progress:
                progress(st.get("stage") or "running", int(st.get("progress") or 0), st.get("message") or "")
            if st.get("status") == "complete":
                break
            if st.get("status") in ("failed", "cancelled"):
                raise RuntimeError(f"worker {st.get('status')}: {st.get('message')}")
            time.sleep(float(spec.get("poll_seconds", 4)))
        else:
            self.driver.cancel(job_id)
            raise RuntimeError("worker timed out; job cancelled")

        dest = job_dir / "remote"
        files = self.driver.result(job_id, dest)
        if not files.get("video"):
            raise RuntimeError("worker finished without a video artifact")
        final = job_dir / "video.mp4"
        src = Path(files["video"])
        if src.resolve() != final.resolve():
            shutil.copyfile(src, final)
        report = files.get("qc") or qc_mod.inspect(str(final))
        (job_dir / "qc.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
        return {"output": str(final), "subtitles": str(job_dir / "subtitles.srt"),
                "qc": report, "engine": self.driver.name, "remote": info}

    def cancel(self, job_id: str) -> bool:
        return self.driver.cancel(job_id)
