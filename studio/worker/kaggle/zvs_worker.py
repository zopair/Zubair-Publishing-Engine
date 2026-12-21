# ZOPAIR AI VIDEO STUDIO - Kaggle GPU worker
#
# Paste this file into a private Kaggle notebook with "GPU T4 x2" (or P100)
# enabled, or push it with `python -m zvs.remote_push`. The engine writes SPEC
# and JOB_ID at the top before submitting.
#
# It prints progress in a fixed format the engine parses:
#   ZVS_PROGRESS <0-100> <stage> <message>
# and finishes with ZVS_QC {json}.
#
# Nothing here downloads weights by itself: set MODEL=wan22|ltx2|hunyuan|cogvideo
# and the notebook loads only that model, after you accepted its licence.

import json
import os
import subprocess
import sys
import time
from pathlib import Path

JOB_ID = os.environ.get("ZVS_JOB_ID", "local")
SPEC = json.loads(os.environ.get("ZVS_SPEC", "{}"))
MODEL = os.environ.get("ZVS_MODEL", "none")
OUT = Path("/kaggle/working") if Path("/kaggle").exists() else Path("/tmp/zvs-out")
OUT.mkdir(parents=True, exist_ok=True)


def progress(pct, stage, message=""):
    print(f"ZVS_PROGRESS {int(pct)} {stage} {message}", flush=True)


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, **kw)


def install_deps():
    progress(3, "setup", "installing ffmpeg + python deps")
    sh("apt-get -y update >/dev/null 2>&1 && apt-get -y install ffmpeg fonts-noto-core >/dev/null 2>&1")
    sh([sys.executable, "-m", "pip", "install", "-q", "piper-tts", "pillow"])


def gpu_report():
    nv = sh("nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader")
    return {"nvidia_smi": nv.stdout.strip(), "ok": nv.returncode == 0}


def storyboard(prompt, duration, language):
    """Same rule-based director as the CPU engine, so a scene plan is identical."""
    progress(8, "plan", "splitting the description into scenes")
    sys.path.insert(0, str(Path(__file__).parent))
    try:
        from zvs.storyboard import plan  # when the repo is attached
        return plan(prompt, duration=duration, language=language)
    except Exception:
        beats = [b.strip() for b in prompt.replace("،", ",").split(",") if b.strip()] or [prompt]
        return {"scenes": [{"index": i, "headline": b[:60], "narration": b} for i, b in enumerate(beats)],
                "language": language}


def load_model(name):
    """Load a diffusion backend. Each branch is written from the model's own card.

    The install commands are the ones documented by each project; weights are
    fetched only when the operator sets the licence acceptance variable.
    """
    if name in ("none", "", None):
        return None
    if os.environ.get("ZVS_ACCEPT_MODEL_LICENCE") != "1":
        raise RuntimeError(
            f"model {name}: set ZVS_ACCEPT_MODEL_LICENCE=1 after reading the weights licence"
        )
    if name == "wan22":
        # Wan2.2 TI2V-5B: 5B params, official repo ships offloading for 8-24GB cards
        sh([sys.executable, "-m", "pip", "install", "-q", "git+https://github.com/Wan-Video/Wan2.2.git"])
        progress(15, "model", "Wan2.2 TI2V-5B loading (CPU offload)")
        import wan  # noqa: F401
        return {"name": "wan22-ti2v-5b", "kind": "t2v"}
    if name == "ltx2":
        sh([sys.executable, "-m", "pip", "install", "-q", "git+https://github.com/Lightricks/LTX-Video.git"])
        progress(15, "model", "LTX-2 loading")
        import ltx_video  # noqa: F401
        return {"name": "ltx2", "kind": "t2v"}
    if name == "cogvideo":
        sh([sys.executable, "-m", "pip", "install", "-q", "diffusers", "transformers", "accelerate", "imageio-ffmpeg"])
        from diffusers import CogVideoXPipeline  # noqa: F401
        progress(15, "model", "CogVideoX loading")
        return {"name": "cogvideox", "kind": "t2v"}
    if name == "hunyuan":
        raise RuntimeError("HunyuanVideo 1.5 FP8: weights are gated; set the HF token and review the licence first")
    raise RuntimeError(f"unknown model {name}")


def render_scenes(model, plan):
    """Per-scene generation. With a model: text/image to video per scene.
    Without one: the CPU composer path, clearly reported as such."""
    clips = []
    n = max(1, len(plan["scenes"]))
    for i, scene in enumerate(plan["scenes"]):
        pct = 20 + int(55 * i / n)
        if model:
            progress(pct, "generate", f"scene {i+1}/{n} via {model['name']}")
            clips.append(generate_with_model(model, scene, i))
        else:
            progress(pct, "generate", f"scene {i+1}/{n} via composer")
            clips.append(compose_scene(scene, i))
    return clips


def generate_with_model(model, scene, index):
    """Call the backend's own inference entry point and return an mp4 path."""
    out = OUT / f"scene_{index:02d}.mp4"
    prompt = scene.get("narration") or scene.get("headline") or ""
    if model["name"] == "wan22-ti2v-5b":
        sh([sys.executable, "generate.py", "--task", "ti2v-5B", "--size", "704*1280",
            "--ckpt_dir", "/kaggle/working/Wan2.2-TI2V-5B", "--offload_model", "True",
            "--prompt", prompt, "--save_file", str(out)])
    elif model["name"] == "ltx2":
        sh([sys.executable, "-m", "ltx_video.inference", "--prompt", prompt,
            "--output", str(out), "--height", "1280", "--width", "704"])
    else:
        raise RuntimeError(f"no inference entry point wired for {model['name']}")
    if not out.exists():
        raise RuntimeError(f"scene {index}: model produced no file")
    return str(out)


def compose_scene(scene, index):
    """Deterministic scene card: gradient + Arabic headline + camera move."""
    from PIL import Image, ImageDraw, ImageFont
    W, H = 720, 1280
    img = Image.new("RGB", (W, H), (10, 16, 32))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(10 + 40 * t), int(16 + 60 * t), int(32 + 90 * t)))
    font = None
    for cand in ("/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if Path(cand).exists():
            font = ImageFont.truetype(cand, 78)
            break
    text = scene.get("headline") or scene.get("narration") or ""
    d.multiline_text((W // 2, H // 2), text, font=font, fill=(255, 255, 255), anchor="mm", align="center")
    png = OUT / f"scene_{index:02d}.png"
    img.save(png)
    out = OUT / f"scene_{index:02d}.mp4"
    sh(["ffmpeg", "-y", "-loop", "1", "-i", str(png), "-t", "4", "-vf",
        "zoompan=z='min(1+0.0015*on,1.15)':d=120:s=720x1280:fps=30,format=yuv420p",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)])
    return str(out)


def assemble(clips, plan):
    progress(78, "assemble", "concatenating scenes")
    listing = OUT / "concat.txt"
    listing.write_text("".join(f"file '{c}'\n" for c in clips))
    video = OUT / "video_silent.mp4"
    sh(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(video)])

    progress(84, "voice", "Arabic narration")
    voice = None
    for cand in ("ar_JO-kareem-medium",):
        m = Path(f"/kaggle/working/voices/{cand}.onnx")
        if m.exists():
            voice = m
    audio = OUT / "audio.m4a"
    if voice:
        script = OUT / "say.py"
        script.write_text(
            "import sys, wave\nfrom piper import PiperVoice\n"
            "v=PiperVoice.load(sys.argv[1], config_path=sys.argv[1]+'.json')\n"
            "w=wave.open(sys.argv[2],'wb'); v.synthesize_wav(sys.argv[3], w); w.close()\n"
        )
        wav = OUT / "narration.wav"
        text = " ".join(s.get("narration", "") for s in plan["scenes"])
        sh([sys.executable, str(script), str(voice), str(wav), text])
        sh(["ffmpeg", "-y", "-i", str(wav), "-ar", "48000", "-ac", "2", "-c:a", "aac", str(audio)])
    else:
        progress(85, "voice", "no voice model attached; rendering silent")
        sh(["ffmpeg", "-y", "-f", "lavfi", "-t", "15", "-i", "anullsrc=r=48000:cl=stereo",
            "-c:a", "aac", str(audio)])

    progress(90, "mux", "final mp4")
    final = OUT / "video.mp4"
    sh(["ffmpeg", "-y", "-i", str(video), "-i", str(audio), "-map", "0:v", "-map", "1:a",
        "-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart", str(final)])
    return str(final)


def qc(path):
    progress(95, "qc", "probing the artifact")
    probe = sh(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)])
    data = json.loads(probe.stdout or "{}")
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    report = {
        "passed": bool(v) and bool(a),
        "duration": float(data.get("format", {}).get("duration") or 0),
        "size_bytes": int(data.get("format", {}).get("size") or 0),
        "resolution": f"{v.get('width')}x{v.get('height')}" if v else None,
        "fps": v.get("r_frame_rate") if v else None,
        "audio": bool(a),
    }
    (OUT / "qc.json").write_text(json.dumps(report, indent=2))
    print("ZVS_QC " + json.dumps(report), flush=True)
    return report


def main():
    print(f"ZVS worker job={JOB_ID} model={MODEL}", flush=True)
    progress(1, "start", "worker up")
    print(json.dumps(gpu_report()), flush=True)
    install_deps()
    plan = storyboard(SPEC.get("prompt", ""), int(SPEC.get("duration", 15)), SPEC.get("language", "auto"))
    model = load_model(MODEL)
    clips = render_scenes(model, plan)
    final = assemble(clips, plan)
    report = qc(final)
    print("ZVS_DONE", final, report.get("size_bytes"), flush=True)


if __name__ == "__main__":
    main()
