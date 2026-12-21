"""HTTP job API for the Mini App (stdlib only, CORS enabled).

Endpoints
  GET  /api/health                 engine + host facts
  GET  /api/engines                backend registry (what can run here)
  POST /api/jobs                   {"prompt": ...} -> {"id": ...}
  GET  /api/jobs                   recent jobs
  GET  /api/jobs/<id>              status, stage, progress, qc
  GET  /api/jobs/<id>/video         the MP4
  GET  /api/jobs/<id>/subtitles     the SRT
  POST /api/jobs/<id>/retry        new job from the same spec
"""
from __future__ import annotations

import json
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from . import config, jobs
from .backends import registry

UI_DIR: str | None = None


class Handler(BaseHTTPRequestHandler):
    server_version = "ZVS/1.0"

    def log_message(self, fmt, *args):  # keep the console readable
        pass

    # ---------- helpers
    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: str, download_name: str | None = None):
        p = Path(path)
        if not p.exists():
            return self._json({"error": "not found"}, 404)
        data = p.read_bytes()
        ctype = mimetypes.guess_type(str(p))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode())
        except Exception:
            return {}

    # ---------- routes
    def do_OPTIONS(self):
        self._json({}, 204)

    def do_GET(self):
        path = urlparse(self.path).path
        svc = jobs.Service.get()
        if path == "/api/health":
            return self._json({
                "ok": True,
                "engine": "composer-cpu",
                "env": config.env_report(),
                "voice_ar": __import__("zvs.tts", fromlist=["tts"]).available("ar"),
                "jobs": len(svc.store.list(200)),
            })
        if path == "/api/engines":
            from . import adapter, models
            return self._json({"drivers": adapter.registry(), "models": models.CATALOG,
                               "hardware": models.probe()})
        if path == "/api/jobs":
            return self._json({"jobs": svc.store.list(50)})
        if path.startswith("/api/jobs/"):
            parts = [p for p in path.split("/") if p]
            jid = parts[2] if len(parts) > 2 else ""
            job = svc.store.get(jid)
            if not job:
                return self._json({"error": "no such job"}, 404)
            if len(parts) >= 4 and parts[3] == "plan":
                plan_path = Path(config.JOBS_DIR / jid / "plan.json")
                if plan_path.exists():
                    return self._json(json.loads(plan_path.read_text(encoding="utf-8")))
                return self._json({"error": "no plan"}, 404)
            if len(parts) >= 4 and parts[3] == "video":
                return self._file(job.get("output") or "", f"{jid}.mp4")
            if len(parts) >= 4 and parts[3] == "subtitles":
                srt = Path(config.JOBS_DIR / jid / "subtitles.srt")
                return self._file(str(srt), f"{jid}.srt")
            return self._json(job)
        return self._static(path)

    def do_POST(self):
        path = urlparse(self.path).path
        svc = jobs.Service.get()
        if path == "/api/jobs":
            spec = self._body()
            if not (spec.get("prompt") or "").strip():
                return self._json({"error": "prompt required"}, 400)
            spec.setdefault("duration", 15)
            spec.setdefault("aspect", "9:16")
            spec.setdefault("resolution", "720p")
            jid = svc.submit(spec)
            return self._json({"id": jid, "status": "queued"}, 202)
        if path == "/api/plan":
            from . import storyboard
            body = self._body()
            if not (body.get("prompt") or "").strip():
                return self._json({"error": "prompt required"}, 400)
            plan = storyboard.plan(
                body["prompt"], duration=int(body.get("duration", 15)),
                language=body.get("language", "auto"), style=body.get("style", "auto"),
                brand=body.get("brand", "ZOPAIR STUDIO"), aspect=body.get("aspect", "9:16"),
                resolution=body.get("resolution", "720p"),
            )
            return self._json(plan)
        if path.startswith("/api/jobs/") and path.endswith("/cancel"):
            jid = [p for p in path.split("/") if p][2]
            return self._json({"cancelled": svc.cancel(jid)})
        if path.startswith("/api/jobs/") and "/scenes/" in path:
            parts = [p for p in path.split("/") if p]
            jid, idx = parts[2], int(parts[4])
            from . import render
            try:
                res = render.rerender_scene(str(config.JOBS_DIR / jid), idx, self._body())
            except Exception as exc:
                return self._json({"error": str(exc)[:300]}, 400)
            return self._json(res)
        if path.startswith("/api/jobs/") and path.endswith("/retry"):
            jid = [p for p in path.split("/") if p][2]
            new_id = svc.retry(jid)
            if not new_id:
                return self._json({"error": "no such job"}, 404)
            return self._json({"id": new_id, "status": "queued"}, 202)
        return self._json({"error": "not found"}, 404)

    # ---------- static Mini App
    def _static(self, path: str):
        if not UI_DIR:
            return self._json({"error": "not found"}, 404)
        rel = path.lstrip("/") or "index.html"
        target = (Path(UI_DIR) / rel).resolve()
        if not str(target).startswith(str(Path(UI_DIR).resolve())):
            return self._json({"error": "forbidden"}, 403)
        if target.is_dir():
            target = target / "index.html"
        if not target.exists():
            target = Path(UI_DIR) / "index.html"
        return self._file(str(target))


def serve(host: str = "127.0.0.1", port: int = 8080, ui: str | None = None) -> None:
    global UI_DIR
    UI_DIR = os.path.abspath(ui) if ui else None
    jobs.Service.get()
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"ZVS engine on http://{host}:{port}  (ui: {UI_DIR or 'off'})", flush=True)
    httpd.serve_forever()
