"""Arabic / English narration with Piper (MIT engine, separate voice model).

If Piper or a voice is missing, narration degrades to nothing and the render
still succeeds with subtitles only - the UI reports which one happened.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import wave
from pathlib import Path

VOICES = {
    "ar": {
        "id": "ar_JO-kareem-medium",
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/ar/ar_JO/kareem/medium/ar_JO-kareem-medium.onnx",
        "license": "see rhasspy/piper-voices MODEL_CARD for this voice",
    },
    "en": {
        "id": "en_US-lessac-medium",
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx",
        "license": "see rhasspy/piper-voices MODEL_CARD for this voice",
    },
}


def voice_dir() -> Path:
    return Path(os.environ.get("ZVS_VOICES", str(Path.home() / ".zvs" / "voices")))


def available(lang: str) -> bool:
    v = VOICES.get(lang)
    if not v:
        return False
    d = voice_dir()
    return (d / f"{v['id']}.onnx").exists() and (d / f"{v['id']}.onnx.json").exists()


def _tts_python() -> str | None:
    """Interpreter that can import piper (the engine stays stdlib-only)."""
    import sys
    cands = [os.environ.get("ZVS_TTS_PYTHON"), sys.executable, "/tmp/venv-tts/bin/python",
             str(Path.home() / ".zvs" / "venv" / "bin" / "python")]
    for c in cands:
        if c and Path(c).exists():
            r = subprocess.run([c, "-c", "import piper"], capture_output=True)
            if r.returncode == 0:
                return c
    return None


_SYNTH = """
import sys, wave
from piper import PiperVoice
model, text, out = sys.argv[1], sys.argv[2], sys.argv[3]
v = PiperVoice.load(model, config_path=model + '.json')
with wave.open(out, 'wb') as w:
    v.synthesize_wav(text, w)
"""


def _piper_voice(lang: str):
    """Load a PiperVoice through the piper-tts package if it is installed."""
    try:
        from piper import PiperVoice  # type: ignore
    except Exception:
        return None
    d = voice_dir()
    vid = VOICES[lang]["id"]
    model = d / f"{vid}.onnx"
    cfg = d / f"{vid}.onnx.json"
    if not model.exists():
        return None
    return PiperVoice.load(str(model), config_path=str(cfg) if cfg.exists() else None)


def synthesize(text: str, lang: str, out_wav: str) -> dict:
    """Write narration to out_wav. Returns {ok, reason, duration}."""
    text = (text or "").strip()
    if not text:
        return {"ok": False, "reason": "empty text", "duration": 0.0}
    if not available(lang):
        return {"ok": False, "reason": f"voice {VOICES.get(lang, {}).get('id', lang)} not installed", "duration": 0.0}
    Path(out_wav).parent.mkdir(parents=True, exist_ok=True)
    voice = _piper_voice(lang)
    if voice is not None:
        try:
            with wave.open(out_wav, "wb") as w:
                voice.synthesize_wav(text, w)
            return {"ok": True, "reason": "", "duration": wav_duration(out_wav)}
        except Exception:
            pass  # fall through to the subprocess path
    py = _tts_python()
    if py is None:
        return {"ok": False, "reason": "piper-tts not installed", "duration": 0.0}
    model = str(voice_dir() / f"{VOICES[lang]['id']}.onnx")
    proc = subprocess.run([py, "-c", _SYNTH, model, text, out_wav], capture_output=True, text=True)
    if proc.returncode != 0 or not Path(out_wav).exists():
        return {"ok": False, "reason": f"piper failed: {(proc.stderr or '').strip()[-200:]}", "duration": 0.0}
    return {"ok": True, "reason": "", "duration": wav_duration(out_wav)}


def wav_duration(path: str) -> float:
    with wave.open(path, "rb") as w:
        return w.getnframes() / float(w.getframerate())


def install_voice(lang: str) -> dict:
    """Download a voice model (explicit, logged, outside the repo)."""
    v = VOICES.get(lang)
    if not v:
        return {"ok": False, "reason": "no such language"}
    d = voice_dir()
    d.mkdir(parents=True, exist_ok=True)
    model = d / f"{v['id']}.onnx"
    cfg = d / f"{v['id']}.onnx.json"
    import urllib.request
    for url, dest in ((v["url"], model), (v["url"] + ".json", cfg)):
        if dest.exists():
            continue
        with urllib.request.urlopen(url, timeout=600) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f)
    return {"ok": model.exists(), "path": str(model), "license": v["license"]}
