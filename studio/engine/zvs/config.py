"""Runtime configuration and environment discovery for ZOPAIR AI VIDEO STUDIO."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def _first_existing(*cands):
    for c in cands:
        if not c:
            continue
        p = Path(c)
        if p.exists():
            return str(p)
    return None

def find_ffmpeg() -> str:
    return _first_existing(
        os.environ.get("ZVS_FFMPEG"),
        shutil.which("ffmpeg"),
        "/opt/instinct/media/bin/ffmpeg",
        "/usr/bin/ffmpeg",
    ) or "ffmpeg"

def find_ffprobe() -> str:
    return _first_existing(
        os.environ.get("ZVS_FFPROBE"),
        shutil.which("ffprobe"),
        "/opt/instinct/media/bin/ffprobe",
        "/usr/bin/ffprobe",
    ) or "ffprobe"

ARABIC_FONT = _first_existing(
    os.environ.get("ZVS_ARABIC_FONT"),
    str(ROOT / "assets/fonts/NotoSansArabic-Bold.ttf"),
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
)

LATIN_FONT = _first_existing(
    os.environ.get("ZVS_LATIN_FONT"),
    str(ROOT / "assets/fonts/Inter-Bold.ttf"),
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)

DATA_DIR = Path(os.environ.get("ZVS_DATA", str(Path.home() / ".zvs")))
JOBS_DIR = DATA_DIR / "jobs"
DB_PATH = DATA_DIR / "zvs.sqlite3"

FFMPEG = find_ffmpeg()
FFPROBE = find_ffprobe()

ASPECTS = {"9:16": (9, 16), "16:9": (16, 9), "1:1": (1, 1)}

RESOLUTIONS = {
    # name -> (short side height for vertical, width for horizontal)
    "480p": 480,
    "720p": 720,
    "1080p": 1080,
}

FPS = 30

def canvas(aspect: str = "9:16", resolution: str = "720p") -> tuple[int, int]:
    """Return (width, height) even integers for the requested frame."""
    aw, ah = ASPECTS.get(aspect, ASPECTS["9:16"])
    short = RESOLUTIONS.get(resolution, 720)
    if ah >= aw:  # portrait / square: width is the short side
        w = short
        h = int(round(short * ah / aw))
    else:  # landscape: height is the short side
        h = short
        w = int(round(short * aw / ah))
    w -= w % 2
    h -= h % 2
    return w, h

def ensure_dirs() -> None:
    JOBS_DIR.mkdir(parents=True, exist_ok=True)

def env_report() -> dict:
    """Measured facts about this host. Used by `python -m zvs.cli env`."""
    import platform
    import subprocess

    def read(path, default=""):
        try:
            return Path(path).read_text().strip()
        except Exception:
            return default

    mem_kb = 0
    for line in read("/proc/meminfo").splitlines():
        if line.startswith("MemTotal:"):
            mem_kb = int(line.split()[1])
            break
    cpu_model = ""
    for line in read("/proc/cpuinfo").splitlines():
        if line.startswith("model name"):
            cpu_model = line.split(":", 1)[1].strip()
            break
    gpu = []
    for p in ("/dev/nvidia0", "/dev/kfd", "/dev/dri"):
        if Path(p).exists():
            gpu.append(p)
    disk = shutil.disk_usage(str(DATA_DIR if DATA_DIR.exists() else Path.home()))
    ff = subprocess.run([FFMPEG, "-version"], capture_output=True, text=True).stdout.splitlines()[:1]
    return {
        "os": platform.platform(),
        "kernel": platform.release(),
        "python": platform.python_version(),
        "cpu_model": cpu_model or platform.processor(),
        "cpu_count": os.cpu_count(),
        "mem_total_mb": round(mem_kb / 1024),
        "disk_free_gb": round(disk.free / 1e9, 1),
        "gpu_devices": gpu,
        "cuda": bool(shutil.which("nvidia-smi")),
        "ffmpeg": ff[0] if ff else "missing",
        "ffmpeg_path": FFMPEG,
    }
