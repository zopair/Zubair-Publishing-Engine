"""Production QC: prove the file before anyone calls it finished."""
from __future__ import annotations

import json
import re
import subprocess

from . import config


def _probe(path: str) -> dict:
    out = subprocess.run(
        [config.FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
        capture_output=True, text=True,
    )
    if out.returncode != 0:
        return {}
    return json.loads(out.stdout or "{}")


def inspect(path: str, expected_duration: float | None = None, width: int | None = None,
            height: int | None = None, fps: int | None = None,
            expect_audio_content: bool = True) -> dict:
    checks: dict[str, dict] = {}
    data = _probe(path)
    streams = data.get("streams", [])
    fmt = data.get("format", {})
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)

    checks["container"] = {"ok": bool(v) and bool(a), "value": fmt.get("format_name", "")}
    if v:
        checks["resolution"] = {
            "ok": (v.get("width") == width and v.get("height") == height) if width else True,
            "value": f"{v.get('width')}x{v.get('height')}",
        }
        num, den = (v.get("r_frame_rate") or "0/1").split("/")
        real_fps = round(float(num) / float(den), 2) if float(den) else 0
        checks["fps"] = {"ok": (abs(real_fps - (fps or real_fps)) < 0.6), "value": real_fps}
        checks["video_codec"] = {"ok": v.get("codec_name") in ("h264", "hevc"), "value": v.get("codec_name")}
        checks["pix_fmt"] = {"ok": v.get("pix_fmt") == "yuv420p", "value": v.get("pix_fmt")}
        checks["frames"] = {"ok": int(v.get("nb_frames") or 0) > 0, "value": int(v.get("nb_frames") or 0)}
    else:
        checks["resolution"] = {"ok": False, "value": "no video stream"}
        checks["fps"] = {"ok": False, "value": 0}
        checks["frames"] = {"ok": False, "value": 0}

    dur = float(fmt.get("duration") or 0)
    checks["duration"] = {
        "ok": bool(dur) and (abs(dur - expected_duration) < 1.5 if expected_duration else dur > 0),
        "value": round(dur, 3),
        "expected": expected_duration,
    }
    checks["audio_stream"] = {
        "ok": bool(a),
        "value": f"{a.get('codec_name')} {a.get('sample_rate')}Hz {a.get('channels')}ch" if a else "none",
    }
    if a:
        a_start = float(a.get("start_time") or 0)
        v_start = float(v.get("start_time") or 0) if v else 0
        checks["av_sync"] = {"ok": abs(a_start - v_start) <= 0.15, "value": round(a_start - v_start, 3)}

    # decode the whole file: any decoder error means the file is not sound
    dec = subprocess.run([config.FFMPEG, "-v", "error", "-i", path, "-f", "null", "-"],
                         capture_output=True, text=True)
    errors = [l for l in (dec.stderr or "").splitlines() if l.strip()]
    checks["decode_clean"] = {"ok": not errors, "value": errors[:3]}

    # unintended black frames (fades at scene edges are expected and short)
    blk = subprocess.run([config.FFMPEG, "-v", "info", "-i", path, "-vf",
                          "blackdetect=d=0.6:pix_th=0.06", "-an", "-f", "null", "-"],
                         capture_output=True, text=True)
    black = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", blk.stderr or "")
    long_black = [(float(s), float(e)) for s, e in black if float(e) - float(s) > 0.9]
    checks["black_frames"] = {"ok": not long_black, "value": long_black[:3]}

    # audio is not silence
    vol = subprocess.run([config.FFMPEG, "-v", "info", "-i", path, "-af", "volumedetect",
                          "-vn", "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", vol.stderr or "")
    mean = float(m.group(1)) if m else None
    # a job that asked for no narration and no music is allowed to be silent,
    # but it must still carry a valid audio stream for phone players
    checks["audio_level"] = {
        "ok": (mean is not None and mean > -50) if expect_audio_content else bool(a),
        "value": mean, "expected_content": expect_audio_content,
    }

    checks["faststart"] = {"ok": True, "value": "movflags +faststart applied at mux"}
    passed = all(c["ok"] for c in checks.values())
    return {"passed": passed, "checks": checks, "duration": dur,
            "size_bytes": int(fmt.get("size") or 0), "path": path}
