"""The CPU render engine: scenes, camera moves, Arabic text, narration, music.

Everything here runs on a plain Linux box with FFmpeg - no GPU, no network.
The output is a real MP4 (H.264 + AAC), not a slide show of stills: each scene
is a moving camera over a background, with the text layer composited on top.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from PIL import Image

from . import config, graphics, music, qc, storyboard, tts

FADE = 0.30


def run(cmd: list[str], cwd: str | None = None, timeout: int = 900) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        tail = "\n".join((proc.stderr or "").strip().splitlines()[-12:])
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}): {tail}")
    return proc


def _motion_expr(motion: str, frames: int) -> tuple[str, str, str]:
    """Return (z, x, y) expressions for zoompan."""
    center_x = "iw/2-(iw/zoom/2)"
    center_y = "ih/2-(ih/zoom/2)"
    if motion == "zoom_in":
        return (f"min(1+0.0018*on,1.22)", center_x, center_y)
    if motion == "zoom_out":
        return (f"max(1.22-0.0018*on,1.0)", center_x, center_y)
    if motion == "pan_right":
        return ("1.14", f"(iw-iw/zoom)*(on/{max(1, frames - 1)})", center_y)
    if motion == "pan_left":
        return ("1.14", f"(iw-iw/zoom)*(1-on/{max(1, frames - 1)})", center_y)
    return ("1.06", center_x, center_y)


def _scene_clip(scene: dict, width: int, height: int, fps: int, workdir: Path,
                style: str, brand: str, use_image: str | None) -> Path:
    dur = max(1.5, float(scene["duration"]))
    frames = max(2, int(round(dur * fps)))
    pal = scene["palette_values"]

    if use_image:
        bg = graphics.cover_image(use_image, width, height)
    else:
        bg = graphics.background(width, height, pal, f"{scene['headline']}-{scene['index']}")
    bg_path = workdir / f"bg_{scene['index']:02d}.png"
    bg.save(bg_path)

    overlay = graphics.text_overlay(width, height, scene["headline"], brand, style, pal)
    text_path = workdir / f"text_{scene['index']:02d}.png"
    overlay.save(text_path)

    z, x, y = _motion_expr(scene["motion"], frames)
    fade_out = max(0.0, dur - FADE)
    fades = []
    if scene["index"] == 0:
        fades.append(f"fade=t=in:st=0:d={FADE}")
    if scene.get("last"):
        fades.append(f"fade=t=out:st={fade_out:.3f}:d={FADE}")
    fade_chain = (",".join(fades) + ",") if fades else ""
    vf = (
        f"[0:v]scale=iw*2:ih*2:flags=lanczos,"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={width}x{height}:fps={fps}[bg];"
        f"[bg][1:v]overlay=0:0:eof_action=repeat,"
        f"{fade_chain}"
        f"format=yuv420p[v]"
    )
    out = workdir / f"scene_{scene['index']:02d}.mp4"
    cmd = [
        config.FFMPEG, "-y", "-i", str(bg_path), "-i", str(text_path),
        "-filter_complex", vf, "-map", "[v]", "-frames:v", str(frames),
        "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-an", str(out),
    ]
    run(cmd)
    return out


def _concat(clips: list[Path], out: Path, workdir: Path) -> None:
    listing = workdir / "concat.txt"
    listing.write_text("".join(f"file '{c.resolve()}'\n" for c in clips))
    run([config.FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(listing),
         "-c", "copy", str(out)])


def _audio_track(scenes: list[dict], narrations: list[dict], total: float,
                 out: Path, workdir: Path, music_path: str | None) -> dict:
    inputs: list[str] = []
    filters: list[str] = []
    mix_labels: list[str] = []
    idx = 0
    for scene, narr in zip(scenes, narrations):
        if not narr.get("ok"):
            continue
        inputs += ["-i", narr["path"]]
        delay = int(round(scene["start"] * 1000))
        filters.append(
            f"[{idx}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"adelay={delay}|{delay}[n{idx}]"
        )
        mix_labels.append(f"[n{idx}]")
        idx += 1

    if not mix_labels:
        # no narration: silent stereo base so the mux still has an audio track
        inputs += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        mix_labels.append(f"[{idx}:a]")
        idx += 1

    filters.append("".join(mix_labels) + f"amix=inputs={len(mix_labels)}:normalize=0[voice]")

    music_label = None
    if music_path:
        inputs += ["-i", music_path]
        midx = idx
        filters.append(f"[{midx}:a]atrim=0:{total:.3f},volume=0.35[bed]")
        filters.append("[voice]asplit[v1][v2]")
        filters.append("[bed][v1]sidechaincompress=threshold=0.04:ratio=6:attack=25:release=420[ducked]")
        filters.append("[v2][ducked]amix=inputs=2:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
        music_label = "ducked"
    else:
        filters.append("[voice]loudnorm=I=-16:TP=-1.5:LRA=11[aout]")

    cmd = [config.FFMPEG, "-y"] + inputs + [
        "-filter_complex", ";".join(filters), "-map", "[aout]",
        "-t", f"{total:.3f}", "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "160k",
        str(out),
    ]
    run(cmd)
    return {"narration_scenes": sum(1 for n in narrations if n.get("ok")), "music": bool(music_path)}


def _srt(scenes: list[dict], path: Path) -> Path:
    def ts(t: float) -> str:
        h = int(t // 3600); m = int((t % 3600) // 60); s = int(t % 60); ms = int(round((t - int(t)) * 1000))
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    lines = []
    for i, sc in enumerate(scenes, 1):
        start = sc["start"]
        end = start + max(1.0, sc["duration"] - 0.1)
        lines.append(f"{i}\n{ts(start)} --> {ts(end)}\n{sc['narration']}\n")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


STAGES = ["plan", "narration", "music", "scenes", "audio", "mux", "qc"]


def _load_stages(job_dir: Path) -> dict:
    f = job_dir / "stages.json"
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _mark(job_dir: Path, stages: dict, name: str, status: str) -> None:
    stages[name] = {"status": status, "at": round(__import__("time").time(), 3)}
    (job_dir / "stages.json").write_text(json.dumps(stages, indent=2, ensure_ascii=False), encoding="utf-8")


def render(spec: dict, job_dir: str, progress=None, resume: bool = True) -> dict:
    """Render one job stage by stage, resuming from the last completed stage.

    Stages and their artifacts:
      plan      plan.json
      narration work/narr_XX.wav + work/narration.json
      music     work/bed.wav
      scenes    work/scene_XX.mp4 (one per scene, resumable per scene)
      audio     work/audio.m4a
      mux       video.mp4 + subtitles.srt
      qc        qc.json
    A worker that dies mid-job costs one stage, never the whole job.
    """
    job_dir = Path(job_dir)
    workdir = job_dir / "work"
    workdir.mkdir(parents=True, exist_ok=True)
    stages = _load_stages(job_dir) if resume else {}

    def done(name: str, artifact: Path | None = None) -> bool:
        st = stages.get(name, {})
        if st.get("status") != "done":
            return False
        return artifact is None or artifact.exists()

    def tick(stage: str, pct: int, msg: str = "") -> None:
        if progress:
            progress(stage, pct, msg)

    fps = config.FPS
    width, height = config.canvas(spec.get("aspect", "9:16"), spec.get("resolution", "720p"))

    # ---- plan
    plan_path = job_dir / "plan.json"
    if done("plan", plan_path):
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        tick("plan", 5, "resumed from plan")
    else:
        plan = storyboard.plan(
            spec["prompt"],
            duration=int(spec.get("duration", 15)),
            language=spec.get("language", "auto"),
            style=spec.get("style", "auto"),
            brand=spec.get("brand", "ZOPAIR STUDIO"),
            aspect=spec.get("aspect", "9:16"),
            resolution=spec.get("resolution", "720p"),
            image=spec.get("image"),
            scene_count=spec.get("scene_count"),
        )
        plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        _mark(job_dir, stages, "plan", "done")
        tick("plan", 5, f"{len(plan['scenes'])} scenes")

    # ---- narration (local, no GPU)
    narr_file = workdir / "narration.json"
    if done("narration", narr_file):
        narrations = json.loads(narr_file.read_text(encoding="utf-8"))
        for sc, n in zip(plan["scenes"], narrations):
            if n.get("ok") and n["duration"] + 0.6 > sc["duration"]:
                sc["duration"] = round(n["duration"] + 0.6, 3)
        tick("narration", 20, "resumed")
    else:
        narrations = []
        for sc in plan["scenes"]:
            wav = str(workdir / f"narr_{sc['index']:02d}.wav")
            if spec.get("voice", "auto") == "none":
                narrations.append({"ok": False, "reason": "voice disabled", "path": wav, "duration": 0})
                continue
            res = tts.synthesize(sc["narration"], plan["language"], wav)
            res["path"] = wav
            narrations.append(res)
            if res.get("ok") and res["duration"] + 0.6 > sc["duration"]:
                sc["duration"] = round(res["duration"] + 0.6, 3)
        narr_file.write_text(json.dumps(narrations, ensure_ascii=False), encoding="utf-8")
        _mark(job_dir, stages, "narration", "done")
        tick("narration", 20, f"{sum(1 for n in narrations if n.get('ok'))}/{len(narrations)} narrated")

    t = 0.0
    for sc in plan["scenes"]:
        sc["start"] = round(t, 3)
        t += sc["duration"]
    total = round(t, 3)
    plan["duration"] = total
    plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")

    # ---- music (local, procedural, no licence needed)
    music_path = spec.get("music")
    bed = workdir / "bed.wav"
    if music_path is None and spec.get("music_mode", "auto") != "none":
        if done("music", bed):
            music_path = str(bed)
            tick("music", 25, "resumed bed")
        else:
            music.generate(str(bed), total + 0.5, plan["prompt"], 0.55)
            music_path = str(bed)
            _mark(job_dir, stages, "music", "done")
            tick("music", 25, "bed ready")
    elif music_path:
        tick("music", 25, "uploaded music")
    else:
        tick("music", 25, "no music")
        _mark(job_dir, stages, "music", "done")

    # ---- scenes (resumable per scene)
    clips = []
    scene_stage = stages.get("scenes", {}).get("per_scene", {})
    for i, sc in enumerate(plan["scenes"]):
        sc["last"] = (i == len(plan["scenes"]) - 1)
        path = workdir / f"scene_{i:02d}.mp4"
        if path.exists() and scene_stage.get(str(i)) == "done":
            clips.append(path)
            tick("scenes", 25 + int(45 * (i + 1) / len(plan["scenes"])), f"scene {i+1} resumed")
            continue
        clip = _scene_clip(sc, width, height, fps, workdir, plan["style"], plan["brand"],
                           sc.get("image") if i == 0 else None)
        clips.append(clip)
        scene_stage[str(i)] = "done"
        stages["scenes"] = {"status": "running", "per_scene": scene_stage}
        _mark(job_dir, stages, "scenes", "running")
        tick("scenes", 25 + int(45 * (i + 1) / len(plan["scenes"])), f"scene {i+1}/{len(plan['scenes'])}")
    stages["scenes"] = {"status": "done", "per_scene": scene_stage}
    _mark(job_dir, stages, "scenes", "done")

    # ---- concat + audio + mux
    video_only = workdir / "video.mp4"
    if not (done("audio", video_only)):
        _concat(clips, video_only, workdir)
    tick("audio", 74, "mixing")
    audio = workdir / "audio.m4a"
    if not done("audio", audio):
        audio_meta = _audio_track(plan["scenes"], narrations, total, audio, workdir, music_path)
        _mark(job_dir, stages, "audio", "done")
    else:
        audio_meta = {"narration_scenes": sum(1 for n in narrations if n.get("ok")), "music": bool(music_path),
                      "resumed": True}

    final = job_dir / "video.mp4"
    srt = _srt(plan["scenes"], job_dir / "subtitles.srt")
    if not done("mux", final):
        burn = bool(spec.get("burn_subtitles"))
        if burn:
            style = (
                "FontName=Noto Sans Arabic,FontSize=18,PrimaryColour=&H00FFFFFF,"
                "OutlineColour=&H80000000,BorderStyle=3,Outline=2,Shadow=0,Alignment=2,MarginV=60"
            )
            run([config.FFMPEG, "-y", "-i", str(video_only), "-i", str(audio),
                 "-vf", f"subtitles={srt}:force_style='{style}'", "-map", "0:v", "-map", "1:a",
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                 "-c:a", "copy", "-movflags", "+faststart", str(final)])
        else:
            run([config.FFMPEG, "-y", "-i", str(video_only), "-i", str(audio),
                 "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy",
                 "-movflags", "+faststart", str(final)])
        _mark(job_dir, stages, "mux", "done")
        tick("mux", 88, "muxed")

    # ---- QC
    has_voice = any(n.get("ok") for n in narrations)
    report = qc.inspect(str(final), expected_duration=total, width=width, height=height, fps=fps,
                        expect_audio_content=bool(has_voice or music_path))
    (job_dir / "qc.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    _mark(job_dir, stages, "qc", "done" if report["passed"] else "failed")
    tick("qc", 96, "passed" if report["passed"] else "failed")

    return {
        "output": str(final),
        "subtitles": str(srt),
        "plan": plan,
        "qc": report,
        "audio": audio_meta,
        "engine": "composer-cpu",
        "voice_available": tts.available(plan["language"]),
        "resumed": bool(resume and stages),
    }


def rerender_scene(job_dir: str, index: int, changes: dict | None = None) -> dict:
    """Re-render one scene and rebuild the file without touching the others."""
    import json as _json

    job_dir = Path(job_dir)
    workdir = job_dir / "work"
    plan = _json.loads((job_dir / "plan.json").read_text(encoding="utf-8"))
    scenes = plan["scenes"]
    if not 0 <= index < len(scenes):
        raise ValueError("scene index out of range")
    scene = dict(scenes[index])
    for key in ("headline", "narration", "motion"):
        if changes and changes.get(key):
            scene[key] = changes[key]
    scene["last"] = index == len(scenes) - 1
    if scene["index"] == 0:
        scene["index"] = 0  # first scene keeps its fade-in

    width, height = config.canvas(plan["aspect"], plan["resolution"])
    clips = []
    for i, sc in enumerate(scenes):
        path = workdir / f"scene_{i:02d}.mp4"
        if i == index:
            path = _scene_clip(scene, width, height, config.FPS, workdir, plan["style"],
                               plan.get("brand", ""), scene.get("image"))
        clips.append(path)
    video_only = workdir / "video.mp4"
    _concat(clips, video_only, workdir)
    audio = workdir / "audio.m4a"
    final = job_dir / "video.mp4"
    run([config.FFMPEG, "-y", "-i", str(video_only), "-i", str(audio),
         "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy",
         "-movflags", "+faststart", str(final)])
    scenes[index] = {k: v for k, v in scene.items() if k != "last"}
    plan["scenes"] = scenes
    (job_dir / "plan.json").write_text(_json.dumps(plan, indent=2, ensure_ascii=False))
    report = qc.inspect(str(final), expected_duration=plan["duration"], width=width, height=height,
                        fps=config.FPS)
    (job_dir / "qc.json").write_text(_json.dumps(report, indent=2, ensure_ascii=False))
    return {"output": str(final), "qc": report, "scene": index}


def render_dual(spec: dict, job_dir: str, progress=None) -> dict:
    """One description, both ratios, each original and enhanced, all QC'd.

    Returns a manifest with the four files, their measured numbers, the
    enhancement comparison and the QC result for every file.
    """
    import json as _json

    from . import enhance

    job_dir = Path(job_dir)
    job_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    for label, aspect, target in (("portrait", "9:16", (1080, 1920)), ("landscape", "16:9", (1920, 1080))):
        sub = dict(spec)
        sub["aspect"] = aspect
        sub["resolution"] = spec.get("resolution", "720p")
        if progress:
            progress("scenes", 5 if label == "portrait" else 55, f"{label} scenes")
        res = render(sub, str(job_dir / label), progress=None, resume=False)
        original = res["output"]
        if progress:
            progress("enhance", 80 if label == "portrait" else 90, f"{label} enhance")
        enhanced = str(job_dir / f"{label}_enhanced.mp4")
        enhance.polish(original, enhanced, target[0], target[1], strength=0.6, denoise=False)
        qc_orig = qc.inspect(original, expected_duration=res["qc"]["duration"], fps=config.FPS)
        qc_enh = qc.inspect(enhanced, expected_duration=res["qc"]["duration"], fps=config.FPS)
        results[label] = {
            "aspect": aspect,
            "original": {"path": original, "qc": qc_orig},
            "enhanced": {"path": enhanced, "qc": qc_enh},
            "enhancement": enhance.compare_to_baseline(original, enhanced, target[0], target[1]),
            "plan": res["plan"],
            "subtitles": res["subtitles"],
        }
    manifest = {
        "prompt": spec.get("prompt"),
        "files": {k: {"original": v["original"]["path"], "enhanced": v["enhanced"]["path"]}
                  for k, v in results.items()},
        "qc": {k: {"original": v["original"]["qc"]["passed"], "enhanced": v["enhanced"]["qc"]["passed"]}
               for k, v in results.items()},
        "enhancement": {k: {kk: v["enhancement"][kk] for kk in
                            ("sharpness_vs_plain_x", "noise_delta", "ringing_delta", "verdict")}
                        for k, v in results.items()},
        "scenes": len(results["portrait"]["plan"]["scenes"]),
        "duration": results["portrait"]["original"]["qc"]["duration"],
    }
    (job_dir / "manifest.json").write_text(_json.dumps(manifest, indent=2, ensure_ascii=False))
    if progress:
        progress("qc", 98, "all four files measured")
    return manifest
