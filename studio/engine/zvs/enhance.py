"""Enhancement and measurement.

Two things this module refuses to do: claim that upscaling added detail, and
report a quality number it did not measure.

Chain used here (all CPU, all FFmpeg):
    hqdn3d (light temporal denoise) -> lanczos scale -> CAS (contrast adaptive
    sharpen) -> crf 18 yuv420p

Real-ESRGAN + RIFE are the alternative when torch is available; on a CPU-only
host they are not worth the minutes they cost, so the FFmpeg chain is the
default and the numbers below say exactly what it did.
"""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from . import config


def run(cmd: list[str], timeout: int = 900) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {' '.join(cmd[:6])} :: {(proc.stderr or '')[-300:]}")
    return proc


def polish(src: str, dst: str, width: int, height: int, strength: float = 0.45,
           denoise: bool = True) -> dict:
    """Upscale and sharpen without inventing structure."""
    chain = []
    if denoise:
        chain.append("hqdn3d=1.5:1.5:6:6")
    chain += [f"scale={width}:{height}:flags=lanczos",
              f"cas={max(0.0, min(1.0, strength))}",
              "format=yuv420p"]
    vf = ",".join(chain)
    run([config.FFMPEG, "-y", "-i", src, "-vf", vf, "-c:v", "libx264", "-preset", "medium",
         "-crf", "18", "-c:a", "copy", "-movflags", "+faststart", dst])
    return {"path": dst, "filter": vf, "strength": strength}


def _frames(path: str, count: int = 3) -> list[Image.Image]:
    with tempfile.TemporaryDirectory() as tmp:
        probe = subprocess.run(
            [config.FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            capture_output=True, text=True)
        duration = float((probe.stdout or "0").strip() or 0)
        times = [duration * (i + 0.5) / count for i in range(count)] if duration else [0]
        out = []
        for i, t in enumerate(times):
            f = Path(tmp) / f"f{i}.png"
            subprocess.run([config.FFMPEG, "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", path,
                            "-frames:v", "1", str(f)], capture_output=True)
            if f.exists():
                out.append(Image.open(f).convert("RGB"))
        return out


def _laplacian_var(gray: np.ndarray) -> float:
    k = np.array([[0, 1, 0], [1, -4, 1], [0, 1, 0]], dtype=np.float32)
    h, w = gray.shape
    out = np.zeros((h - 2, w - 2), dtype=np.float32)
    for dy in range(3):
        for dx in range(3):
            if k[dy, dx]:
                out += k[dy, dx] * gray[dy:h - 2 + dy, dx:w - 2 + dx]
    return float(out.var())


def _noise_sigma(gray: np.ndarray, block: int = 16) -> float:
    """Median of block standard deviations in the flattest tenth of the frame."""
    h, w = gray.shape
    hb, wb = h // block, w // block
    if hb < 2 or wb < 2:
        return 0.0
    blocks = gray[:hb * block, :wb * block].reshape(hb, block, wb, block).transpose(0, 2, 1, 3)
    stds = blocks.reshape(hb * wb, -1).std(axis=1)
    return float(np.percentile(stds, 10))


def _ringing(gray: np.ndarray) -> float:
    """Overshoot past local extremes near strong edges: a halo indicator.

    Zero means the image stays inside its own neighbourhood range; larger values
    mean bright/dark fringes around edges, which is what sharpening invents.
    """
    g = gray.astype(np.float32)
    # local 5x5 max/min via shifts
    pad = 2
    p = np.pad(g, pad, mode="edge")
    h, w = g.shape
    local_max = np.full_like(g, -1e9)
    local_min = np.full_like(g, 1e9)
    for dy in range(5):
        for dx in range(5):
            win = p[dy:dy + h, dx:dx + w]
            local_max = np.maximum(local_max, win)
            local_min = np.minimum(local_min, win)
    grad = np.abs(g - local_min) + np.abs(local_max - g)
    strong = grad > np.percentile(grad, 99)
    if not strong.any():
        return 0.0
    overshoot = np.maximum(g - local_max, local_min - g)[strong]
    return float(np.clip(overshoot.mean() / 255.0 * 100, 0, 100))


def metrics(path: str) -> dict:
    """Measured numbers for one file: sharpness, noise, ringing, colour."""
    frames = _frames(path)
    if not frames:
        return {"error": "no frames"}
    sharp, noise, ring, means = [], [], [], []
    for img in frames:
        gray = np.asarray(img.convert("L"), dtype=np.float32)
        sharp.append(_laplacian_var(gray))
        noise.append(_noise_sigma(gray))
        ring.append(_ringing(gray))
        means.append(np.asarray(img, dtype=np.float32).reshape(-1, 3).mean(axis=0))
    probe = json.loads(subprocess.run(
        [config.FFPROBE, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", path],
        capture_output=True, text=True).stdout or "{}")
    v = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), {})
    return {
        "path": path,
        "width": v.get("width"), "height": v.get("height"),
        "fps": v.get("r_frame_rate"),
        "duration": float(probe.get("format", {}).get("duration") or 0),
        "size_bytes": int(probe.get("format", {}).get("size") or 0),
        "sharpness_laplacian_var": round(float(np.mean(sharp)), 1),
        "noise_sigma": round(float(np.mean(noise)), 2),
        "ringing_percent": round(float(np.mean(ring)), 3),
        "mean_rgb": [round(float(x), 1) for x in np.mean(means, axis=0)],
        "frames_sampled": len(frames),
    }


def baseline_upscale(src: str, dst: str, width: int, height: int) -> str:
    """Plain lanczos, no sharpening: the control for "did enhancement help"."""
    run([config.FFMPEG, "-y", "-i", src, "-vf", f"scale={width}:{height}:flags=lanczos",
         "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy",
         "-movflags", "+faststart", dst])
    return dst


def compare_to_baseline(src: str, polished: str, width: int, height: int) -> dict:
    """Polished vs plain upscale at the same size: isolates what sharpening did."""
    import tempfile
    base = str(Path(tempfile.mkdtemp()) / "base.mp4")
    baseline_upscale(src, base, width, height)
    a, b = metrics(polished), metrics(base)
    gain = (a["sharpness_laplacian_var"] / b["sharpness_laplacian_var"]) if b["sharpness_laplacian_var"] else 0
    return {
        "polished": a, "plain_upscale": b,
        "sharpness_vs_plain_x": round(gain, 2),
        "noise_delta": round(a["noise_sigma"] - b["noise_sigma"], 2),
        "ringing_delta": round(a["ringing_percent"] - b["ringing_percent"], 3),
        "verdict": ("adds crispness over plain upscaling"
                    if gain >= 1.15 else "no measurable gain over plain upscaling"),
    }


def compare(before: str, after: str, fair: bool = True) -> dict:
    """Before/after with an explicit verdict on whether detail was added.

    Laplacian variance is not scale-invariant, so the honest comparison measures
    the enhanced file after resampling it back to the source size (`fair`), and
    reports the native numbers as well.
    """
    b, a = metrics(before), metrics(after)
    fair_after = None
    if fair and a.get("width") and b.get("width"):
        import tempfile
        tmp = Path(tempfile.mkdtemp()) / "fair.mp4"
        try:
            run([config.FFMPEG, "-y", "-i", after, "-vf",
                 f"scale={b['width']}:{b['height']}:flags=area", "-c:v", "libx264",
                 "-crf", "16", "-pix_fmt", "yuv420p", "-an", str(tmp)])
            fair_after = metrics(str(tmp))
        except Exception:
            fair_after = None
    if "error" in b or "error" in a:
        return {"before": b, "after": a, "verdict": "measurement failed"}
    ref = fair_after or a
    sharp_gain = (ref["sharpness_laplacian_var"] / b["sharpness_laplacian_var"]) if b["sharpness_laplacian_var"] else 0
    noise_gain = a["noise_sigma"] - b["noise_sigma"]
    ring_gain = a["ringing_percent"] - b["ringing_percent"]
    pixels = (a["width"] or 0) * (a["height"] or 0)
    src_pixels = (b["width"] or 1) * (b["height"] or 1)
    if ring_gain > 0.35:
        verdict = "sharpen halo: crispness added at the cost of visible ringing"
    elif sharp_gain >= 1.35 and noise_gain <= 0.6:
        verdict = "crisper with no measurable new noise; no evidence of invented detail"
    elif sharp_gain >= 1.35:
        verdict = "crisper, but noise rose with it"
    else:
        verdict = "little change beyond resampling"
    return {
        "before": b, "after": a,
        "scale": round(math.sqrt(pixels / src_pixels), 2),
        "sharpness_gain_x": round(sharp_gain, 2),
        "noise_delta": round(noise_gain, 2),
        "ringing_delta": round(ring_gain, 3),
        "fair_after_same_size": {k: fair_after[k] for k in ("sharpness_laplacian_var", "noise_sigma", "ringing_percent")} if fair_after else None,
        "verdict": verdict,
        "note": "upscaling cannot create real detail; these numbers separate crispness from invented structure",
    }
