"""Subtitles from the actual audio, not from the plan.

faster-whisper (MIT) transcribes the narration track and returns segment
timings; those timings are what the SRT uses, so the text matches what is heard
rather than what was written. Falls back to the plan-based SRT when the model is
not installed, and says which one it used.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from . import config

DEFAULT_MODEL = "base"


def available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


def narration_timeline(job_dir: str, out_wav: str) -> str | None:
    """Mix the per-scene narration onto one timeline with the plan's delays."""
    job_dir = Path(job_dir)
    plan = json.loads((job_dir / "plan.json").read_text(encoding="utf-8"))
    work = job_dir / "work"
    inputs, filters, labels = [], [], []
    for i, sc in enumerate(plan["scenes"]):
        wav = work / f"narr_{i:02d}.wav"
        if not wav.exists():
            continue
        idx = len(labels)
        inputs += ["-i", str(wav)]
        filters.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=mono,"
                       f"adelay={int(sc['start'] * 1000)}[n{idx}]")
        labels.append(f"[n{idx}]")
    if not labels:
        return None
    filters.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0[out]")
    proc = subprocess.run([config.FFMPEG, "-y"] + inputs + ["-filter_complex", ";".join(filters),
                                                           "-map", "[out]", "-ar", "16000", "-ac", "1", out_wav],
                          capture_output=True, text=True)
    return out_wav if proc.returncode == 0 else None


def _ts(t: float) -> str:
    h, m, s = int(t // 3600), int((t % 3600) // 60), t % 60
    return f"{h:02d}:{m:02d}:{int(s):02d},{int(round((s - int(s)) * 1000)):03d}"


def from_audio(job_dir: str, srt_path: str, model_size: str = DEFAULT_MODEL,
               language: str = "ar") -> dict:
    """Transcribe the narration and write a timed SRT. Returns the evidence."""
    if not available():
        return {"ok": False, "reason": "faster-whisper not installed", "source": "plan"}
    tmp = str(Path(job_dir) / "work" / "narration_timeline.wav")
    if not narration_timeline(job_dir, tmp):
        return {"ok": False, "reason": "no narration audio", "source": "plan"}
    from faster_whisper import WhisperModel
    model = WhisperModel(model_size, device="cpu", compute_type="int8",
                         download_root=str(Path.home() / ".zvs" / "whisper"))
    segments, info = model.transcribe(tmp, language=language, vad_filter=False)
    rows = [(s.start, s.end, s.text.strip()) for s in segments]
    lines = [f"{i}\n{_ts(a)} --> {_ts(b)}\n{t}\n" for i, (a, b, t) in enumerate(rows, 1)]
    Path(srt_path).write_text("\n".join(lines), encoding="utf-8")
    plan = json.loads((Path(job_dir) / "plan.json").read_text(encoding="utf-8"))
    expected = [sc["start"] for sc in plan["scenes"]]
    offsets = []
    for (a, _b, _t), exp in zip(rows, expected):
        offsets.append(round(a - exp, 2))
    return {"ok": True, "source": "audio", "model": model_size,
            "language": info.language, "language_probability": round(info.language_probability, 3),
            "segments": [{"start": round(a, 2), "end": round(b, 2), "text": t} for a, b, t in rows],
            "expected_scene_starts": [round(e, 2) for e in expected],
            "start_offsets_s": offsets}
