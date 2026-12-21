"""GPU model layer: probe the card, pick what fits, generate one scene.

Nothing here runs on a CPU-only box. Every entry states the VRAM it needs and
the licences it carries, so the choice is made from measured memory rather than
from a leaderboard.

STATUS: written against each project's own documented API, NOT executed in this
build (no GPU was reachable). Treat it as untested until a GPU host runs it.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

CATALOG = {
    "cogvideox-2b": {
        "repo": "https://github.com/THUDM/CogVideo",
        "pipeline": "diffusers:CogVideoXPipeline:THUDM/CogVideoX-2b",
        "min_vram_gb": 4, "recommended_vram_gb": 8,
        "code_license": "Apache-2.0",
        "weights_license": "Apache-2.0 for the 2B weights; README: 4GB FP16 diffusers minimum",
        "max_seconds": 6, "fps": 8, "resolutions": ["720x480"],
        "arabic_prompt": "English prompts only (T5 encoder); translate first",
    },
    "cogvideox-5b": {
        "repo": "https://github.com/THUDM/CogVideo",
        "pipeline": "diffusers:CogVideoXPipeline:THUDM/CogVideoX-5b",
        "min_vram_gb": 10, "recommended_vram_gb": 18,
        "code_license": "Apache-2.0",
        "weights_license": "CogVideoX License (5B); README: 10GB BF16 diffusers",
        "max_seconds": 6, "fps": 8, "resolutions": ["720x480"],
        "arabic_prompt": "English prompts only",
    },
    "ltx-video-2b": {
        "repo": "https://github.com/Lightricks/LTX-Video",
        "pipeline": "diffusers:LTXPipeline:Lightricks/LTX-Video",
        "min_vram_gb": 8, "recommended_vram_gb": 12,
        "code_license": "Apache-2.0",
        "weights_license": "LTX-2 Community License / OpenRAIL-M; commercial licensing via ltx.io",
        "max_seconds": 8, "fps": 24, "resolutions": ["768x512", "1280x704"],
        "arabic_prompt": "English prompts only",
    },
    "wan22-ti2v-5b": {
        "repo": "https://github.com/Wan-Video/Wan2.2",
        "pipeline": "wan:ti2v-5B",
        "min_vram_gb": 8, "recommended_vram_gb": 24,
        "code_license": "Apache-2.0",
        "weights_license": "Apache-2.0 (models in the repo, per README); the 14B variant needs 80GB",
        "max_seconds": 5, "fps": 24, "resolutions": ["704x1280", "1280x704"],
        "arabic_prompt": "multilingual text encoder (umt5); Arabic prompts accepted, quality varies",
    },
    "hunyuanvideo-1.5-fp8": {
        "repo": "https://github.com/Tencent-Hunyuan/HunyuanVideo",
        "pipeline": "diffusers:HunyuanVideoPipeline:tencent/HunyuanVideo",
        "min_vram_gb": 14, "recommended_vram_gb": 24,
        "code_license": "Tencent Hunyuan Community License (territory limits)",
        "weights_license": "Tencent Hunyuan Community License; README: 14GB with offloading",
        "max_seconds": 5, "fps": 24, "resolutions": ["1280x720"],
        "arabic_prompt": "bilingual encoder (mT5); Arabic prompts accepted",
    },
}


def probe() -> dict:
    """What GPU is actually attached, measured - not assumed."""
    info = {"gpu": None, "vram_gb": 0, "driver": None, "source": "none"}
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=20,
        )
        if out.returncode == 0 and out.stdout.strip():
            name, mem, drv = [x.strip() for x in out.stdout.strip().splitlines()[0].split(",")]
            info.update(gpu=name, vram_gb=round(float(mem.replace("MiB", "").strip()) / 1024, 1),
                        driver=drv, source="nvidia-smi")
            return info
    except Exception:
        pass
    try:
        import torch  # type: ignore
        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            info.update(gpu=props.name, vram_gb=round(props.total_memory / 1e9, 1), source="torch")
    except Exception:
        pass
    return info


def choose(vram_gb: float) -> dict | None:
    """Best quality model that fits the measured memory, with headroom."""
    fits = [(k, v) for k, v in CATALOG.items() if vram_gb >= v["recommended_vram_gb"]]
    if not fits:
        fits = [(k, v) for k, v in CATALOG.items() if vram_gb >= v["min_vram_gb"]]
    if not fits:
        return None
    order = ["wan22-ti2v-5b", "hunyuanvideo-1.5-fp8", "cogvideox-5b", "ltx-video-2b", "cogvideox-2b"]
    fits.sort(key=lambda kv: order.index(kv[0]) if kv[0] in order else 99)
    key, spec = fits[0]
    return dict(spec, id=key)


def generate(prompt: str, out_path: str, width: int, height: int, seconds: int, model: dict) -> str:
    """Run one scene through the chosen pipeline. Untested without a GPU."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if model["id"].startswith("wan22"):
        repo = Path(os.environ.get("ZVS_WAN_DIR", "/opt/wan2.2"))
        cmd = [
            "python3", str(repo / "generate.py"), "--task", "ti2v-5B",
            "--size", f"{width}*{height}", "--ckpt_dir", os.environ.get("ZVS_WAN_CKPT", ""),
            "--offload_model", "True", "--convert_model_dtype",
            "--prompt", prompt, "--save_file", str(out),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        if proc.returncode != 0:
            raise RuntimeError(f"wan22 failed: {proc.stderr[-400:]}")
        return str(out)

    import torch  # type: ignore
    from diffusers import DiffusionPipeline  # type: ignore
    from diffusers.utils import export_to_video  # type: ignore

    repo_id = model["pipeline"].split(":")[-1]
    pipe = DiffusionPipeline.from_pretrained(repo_id, torch_dtype=torch.float16, variant="fp16")
    pipe.enable_model_cpu_offload()
    pipe.enable_vae_slicing()
    frames = pipe(
        prompt=prompt, height=height - (height % 16), width=width - (width % 16),
        num_frames=max(8, seconds * model["fps"]), num_inference_steps=30,
    ).frames[0]
    export_to_video(frames, str(out), fps=model["fps"])
    return str(out)


def report() -> dict:
    info = probe()
    chosen = choose(info.get("vram_gb", 0)) if info.get("gpu") else None
    return {"hardware": info, "chosen": chosen,
            "catalog": {k: {kk: v[kk] for kk in ("min_vram_gb", "recommended_vram_gb", "code_license",
                                                  "weights_license", "max_seconds", "fps")}
                        for k, v in CATALOG.items()}}


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, ensure_ascii=False))
