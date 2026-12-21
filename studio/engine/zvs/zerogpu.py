"""ZeroGPU Space driver: call a video model that runs on Hugging Face ZeroGPU.

Why this lane: it is the only free card that has actually produced real motion
for this project (a measured 5.1 s 1152x768 image-to-video run in 46 s on a
signed-in free account). It needs no card, and the weights stay warm inside the
Space, so there is no model download per job.

Two modes, in order of preference:

1. ``space`` - our own Space (Space API through gradio_client). Weights persist
   per Space, quota belongs to the owner's account, and the Space can carry the
   full chain later (LTX-2 fp8, its own upscalers).
2. ``public`` - a public Space. Metadata is readable anonymously, but ZeroGPU
   quota is per signed-in account, so inference needs the owner's token.

Quota maths is done before a job starts: a 10 s deliverable needs two 5 s clips
plus the enhancement pass, and the free ZeroGPU budget is roughly 300 s/day.

Token: ZVS_HF_TOKEN, read at run time only. Never in the repo, never in logs.
"""
from __future__ import annotations

import math
import os
import shutil
import threading
import time
from pathlib import Path

from .adapter import Driver


def Client_for(space: str, hf_token: str | None):
    """Indirection so the driver can try several Spaces without re-importing."""
    from gradio_client import Client
    return Client(space, hf_token=hf_token or None, verbose=False)

# Measured on the owner's free account, 2026-12-21: 5.1 s clip at 1152x768 in
# 46 s end to end, about 15% of a 300 s daily budget.
# Measured 2026-12-21 against Lightricks/LTX-2-3 (ZeroGPU, zero-a10g): a 10 s
# clip at 768x512 requests ~112 s of GPU; a 5 s clip measured 46 s wall on a
# signed-in free account; the free daily budget is 300 s. Anonymous quota is a
# smaller separate pool: this host had 35 s left and was refused.
FREE_DAILY_SECONDS = 300
SECONDS_PER_5S_CLIP = 45
SECONDS_PER_10S_CLIP = 112


def token() -> str:
    return os.environ.get("ZVS_HF_TOKEN", "").strip()


def default_space() -> str:
    return os.environ.get("ZVS_HF_SPACE", "Lightricks/LTX-2-3")


def candidates() -> list[str]:
    """Spaces to try, in order: the configured one first, then known public ones."""
    configured = [s.strip() for s in os.environ.get("ZVS_HF_SPACES", "").split(",") if s.strip()]
    first = default_space()
    defaults = ["Lightricks/LTX-2-3", "Lightricks/ltx-2", "THUDM/CogVideoX-5b"]
    out = [first] + configured + defaults
    seen, ordered = set(), []
    for s in out:
        if s and s not in seen:
            seen.add(s)
            ordered.append(s)
    return ordered


def quota_plan(duration_s: int, scene_count: int, clip_seconds: int = 5) -> dict:
    """How many Space calls a job needs, and whether today's free budget covers it."""
    clips = max(scene_count, math.ceil(duration_s / max(1, clip_seconds)))
    estimated = clips * SECONDS_PER_5S_CLIP
    return {
        "clips": clips,
        "estimated_seconds": estimated,
        "free_daily_seconds": FREE_DAILY_SECONDS,
        "fits_free_budget": estimated <= FREE_DAILY_SECONDS,
        "note": ("fits in one free day" if estimated <= FREE_DAILY_SECONDS
                 else "needs more than one free day; split the job"),
    }


class ZeroGPUSpaceDriver(Driver):
    """Submit a job to a ZeroGPU Space and collect the produced clip."""

    name = "zerogpu"
    kind = "gpu"

    def __init__(self, space: str | None = None, hf_token: str | None = None):
        self.space = space or default_space()
        self.hf_token = hf_token if hf_token is not None else token()
        self._state: dict[str, dict] = {}

    # ---------- availability
    def available(self) -> tuple[bool, str]:
        try:
            import gradio_client  # noqa: F401
        except Exception:
            return False, "gradio_client is not installed (pip install gradio_client)"
        if not self.space:
            return False, "no Space configured (ZVS_HF_SPACE)"
        if not self.hf_token:
            return False, ("no Hugging Face token: public Space metadata is readable anonymously, "
                           "but ZeroGPU quota needs a signed-in account")
        return True, f"space {self.space} with a token"

    def _client(self, space: str | None = None):
        from gradio_client import Client
        return Client(space or self.space, hf_token=self.hf_token or None, verbose=False)

    # ---------- protocol
    def submit(self, job_id: str, spec: dict, workdir: Path) -> dict:
        ok, why = self.available()
        if not ok:
            raise RuntimeError(why)
        plan = quota_plan(int(spec.get("duration", 10)), len(spec.get("scenes") or [1]))
        state = {"status": "running", "stage": "queued", "progress": 2, "message": plan["note"]}
        self._state[job_id] = state

        def run():
            try:
                client = api = endpoint = None
                last_error = ""
                for space in candidates():
                    try:
                        client = Client_for(space, self.hf_token)
                        api = client.view_api(return_format="dict", print_info=False)
                        endpoint = self._pick_endpoint(api)
                        state.update(message=f"{space}")
                        break
                    except Exception as exc:
                        last_error = f"{space}: {str(exc)[:120]}"
                        client = None
                if client is None:
                    raise RuntimeError(f"no usable Space ({last_error})")
                state.update(stage="generate", progress=10, message=f"{endpoint} on {client.space_id if hasattr(client, 'space_id') else self.space}")
                kwargs = self._build_kwargs(api, endpoint, spec)
                result = client.predict(api_name=endpoint, **kwargs)
                path = self._extract_video(result)
                if not path:
                    raise RuntimeError(f"Space returned no video: {str(result)[:200]}")
                dest = Path(workdir) / "remote" / "video.mp4"
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, dest)
                state.update(status="complete", stage="done", progress=100, message=f"clip from {self.space}")
            except Exception as exc:
                state.update(status="failed", stage="failed", message=str(exc)[:400])

        threading.Thread(target=run, daemon=True).start()
        return {"remote_id": job_id, "driver": self.name, "quota": plan}

    def status(self, job_id: str) -> dict:
        s = self._state.get(job_id, {})
        return {k: s.get(k) for k in ("status", "stage", "progress", "message")}

    def result(self, job_id: str, dest: Path) -> dict:
        path = Path(dest) / "video.mp4"
        if not path.exists():
            alt = Path(dest).parent / "remote" / "video.mp4"
            path = alt if alt.exists() else path
        return {"video": str(path) if path.exists() else None, "qc": None, "log": None}

    def cancel(self, job_id: str) -> bool:
        if job_id in self._state:
            self._state[job_id].update(status="cancelled", message="cancelled")
        return True

    # ---------- Space plumbing
    @staticmethod
    def _pick_endpoint(api: dict) -> str:
        named = list((api.get("named_endpoints") or {}).keys())
        for want in ("/generate_video", "/video", "/generate", "/infer", "/predict"):
            if want in named:
                return want
        if named:
            return named[0]
        raise RuntimeError("Space exposes no named endpoint")

    @staticmethod
    def _build_kwargs(api: dict, endpoint: str, spec: dict) -> dict:
        """Fill the endpoint's parameters by name; unknown ones take defaults."""
        params = ((api.get("named_endpoints") or {}).get(endpoint) or {}).get("parameters") or []
        prompt = spec.get("prompt", "")
        kwargs = {}
        for p in params:
            name = (p.get("parameter_name") or "").strip()
            if not name:
                continue
            low = name.lower()
            if "prompt" in low:
                kwargs[name] = prompt
            elif "negative" in low:
                kwargs[name] = "blurry, low quality, distorted, watermark, text artifacts"
            elif "duration" in low or "seconds" in low:
                kwargs[name] = float(min(10, int(spec.get("duration", 10))))
            elif low == "width":
                kwargs[name] = 512 if spec.get("aspect", "9:16") == "9:16" else 768
            elif low == "height":
                kwargs[name] = 768 if spec.get("aspect", "9:16") == "9:16" else 512
            elif "seed" in low:
                kwargs[name] = 10
            elif "randomize" in low:
                kwargs[name] = True
            elif "enhance" in low:
                kwargs[name] = True
            elif "image" in low:
                kwargs[name] = spec.get("image") or None
            elif "resolution" in low or low == "size":
                continue
        return kwargs

    @staticmethod
    def _extract_video(result):
        """gradio returns a filepath, a tuple, or a dict depending on the Space."""
        def walk(obj):
            if isinstance(obj, str) and obj.lower().endswith((".mp4", ".webm", ".mov")):
                return obj
            if isinstance(obj, dict):
                for key in ("video", "path", "name"):
                    if key in obj:
                        found = walk(obj[key])
                        if found:
                            return found
                for v in obj.values():
                    found = walk(v)
                    if found:
                        return found
            if isinstance(obj, (list, tuple)):
                for v in obj:
                    found = walk(v)
                    if found:
                        return found
            return None
        return walk(result)


def probe(space: str | None = None) -> dict:
    """Read a Space's public metadata without a token (what an anonymous call can see)."""
    import json
    import urllib.error
    import urllib.request
    sid = space or default_space()
    try:
        with urllib.request.urlopen(f"https://huggingface.co/api/spaces/{sid}", timeout=15) as r:
            data = json.loads(r.read())
        runtime = data.get("runtime") or {}
        hw = runtime.get("hardware") or {}
        return {"id": data.get("id"), "sdk": data.get("sdk"), "private": data.get("private"),
                "stage": runtime.get("stage"), "hardware": hw.get("current") or hw.get("requested"),
                "anonymous_metadata": True}
    except urllib.error.HTTPError as exc:
        return {"id": sid, "error": f"HTTP {exc.code}", "anonymous_metadata": False}
    except Exception as exc:
        return {"id": sid, "error": str(exc)[:120], "anonymous_metadata": False}
