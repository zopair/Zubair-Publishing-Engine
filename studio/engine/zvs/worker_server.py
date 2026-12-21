"""GPU worker server: the other end of HttpWorkerDriver.

Run this on any box with a GPU (or on the CPU for a protocol test):

    python -m zvs.worker_server --port 8090 --token <optional bearer token>

It exposes exactly the job protocol the adapter expects, keeps its state on
disk so a dropped connection does not lose a finished file, and reports the GPU
it actually found plus the model it chose for that memory.
"""
from __future__ import annotations

import argparse
import json
import os
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import config, models, qc as qc_mod, render, storyboard

ROOT = Path(os.environ.get("ZVS_WORKER_DIR", str(Path.home() / ".zvs-worker")))
TOKEN = os.environ.get("ZVS_WORKER_TOKEN", "")
JOBS: dict[str, dict] = {}
LOCK = threading.Lock()


def _job_dir(job_id: str) -> Path:
    d = ROOT / job_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def run_job(job_id: str, spec: dict) -> None:
    d = _job_dir(job_id)
    state = JOBS[job_id]
    try:
        hw = models.probe()
        model = models.choose(hw.get("vram_gb", 0)) if hw.get("gpu") else None
        state.update(gpu=hw, model=(model or {}).get("id"))

        def progress(stage, pct, msg=""):
            state.update(stage=stage, progress=int(pct), message=msg)

        if model is None:
            spec = dict(spec)
            spec["engine"] = "local"
            res = render.render(spec, str(d), progress=progress)
            state.update(status="complete", stage="done", progress=100, message="composed on CPU")
            (d / "qc.json").write_text(json.dumps(res["qc"], indent=2, ensure_ascii=False))
            return

        plan = storyboard.plan(spec["prompt"], duration=int(spec.get("duration", 15)),
                               language=spec.get("language", "auto"))
        clips = []
        for i, scene in enumerate(plan["scenes"]):
            progress("generate", 10 + int(70 * i / max(1, len(plan["scenes"]))), f"scene {i+1}")
            out = d / f"scene_{i:02d}.mp4"
            models.generate(scene.get("narration") or scene["headline"], str(out), 704, 1280, 5, model)
            clips.append(str(out))
        progress("assemble", 85, "concatenating")
        listing = d / "concat.txt"
        listing.write_text("".join(f"file '{c}'\n" for c in clips))
        final = d / "video.mp4"
        render.run([config.FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
                    "-c", "copy", str(final)])
        report = qc_mod.inspect(str(final))
        (d / "qc.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
        state.update(status="complete", stage="done", progress=100, message=f"{model['id']}")
    except Exception as exc:
        state.update(status="failed", stage="failed", message=str(exc)[:400],
                     error=traceback.format_exc()[-1200:])


class Handler(BaseHTTPRequestHandler):
    server_version = "ZVSWorker/1.0"

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _auth(self) -> bool:
        if not TOKEN:
            return True
        return self.headers.get("Authorization") == f"Bearer {TOKEN}"

    def do_GET(self):
        path = self.path.split("?")[0]
        if not self._auth():
            return self._json({"error": "unauthorized"}, 401)
        if path == "/health":
            hw = models.probe()
            return self._json({"ok": True, "gpu": hw.get("gpu"), "vram_gb": hw.get("vram_gb"),
                               "model": (models.choose(hw.get("vram_gb", 0)) or {}).get("id")})
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 2 and parts[0] == "jobs":
            jid = parts[1]
            if len(parts) == 2:
                return self._json(JOBS.get(jid, {"status": "unknown"}))
            if parts[2] == "artifacts":
                d = _job_dir(jid)
                return self._json({"files": [f.name for f in d.iterdir() if f.is_file()]})
            if parts[2] == "file" and len(parts) >= 4:
                f = _job_dir(jid) / parts[3]
                if not f.exists():
                    return self._json({"error": "not found"}, 404)
                data = f.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4" if f.suffix == ".mp4" else "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
        return self._json({"error": "not found"}, 404)

    def do_POST(self):
        path = self.path.split("?")[0]
        if not self._auth():
            return self._json({"error": "unauthorized"}, 401)
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}") if length else {}
        parts = [p for p in path.split("/") if p]
        if path == "/jobs":
            jid = body.get("id") or "job"
            with LOCK:
                JOBS[jid] = {"status": "running", "stage": "start", "progress": 0, "message": "accepted"}
            threading.Thread(target=run_job, args=(jid, body.get("spec") or {}), daemon=True).start()
            return self._json({"remote_id": jid, "driver": "http-worker"})
        if len(parts) >= 3 and parts[0] == "jobs" and parts[2] == "cancel":
            jid = parts[1]
            if jid in JOBS:
                JOBS[jid].update(status="cancelled", message="cancelled")
            return self._json({"cancelled": True})
        return self._json({"error": "not found"}, 404)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8090)
    args = ap.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    print(json.dumps(models.report(), indent=2, ensure_ascii=False), flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
