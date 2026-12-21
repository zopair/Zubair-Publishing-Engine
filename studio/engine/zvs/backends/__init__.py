"""Generation backends behind one interface.

`composer-cpu` is available everywhere. The diffusion engines are registered
here with their real requirements and licences, marked unavailable until a GPU
host exists: the UI reads this registry, so it never offers a button that
cannot run.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

BACKENDS = [
    {
        "id": "composer-cpu",
        "label": "Composer (CPU)",
        "kind": "procedural",
        "available": True,
        "needs_gpu": False,
        "vram_gb": 0,
        "notes": "Scenes, camera moves, Arabic text, Piper narration, music, FFmpeg mux. Real MP4, no AI footage.",
        "license": "our code MIT; FFmpeg LGPL/GPL; Piper MIT + voice model licence",
    },
    {
        "id": "wan22-t2v",
        "label": "Wan 2.2 T2V (14B)",
        "kind": "diffusion",
        "available": False,
        "needs_gpu": True,
        "vram_gb": 80,
        "notes": "Official Wan2.2 text-to-video. Needs a datacentre GPU; Apache-2.0 code, weights under the Wan licence.",
        "license": "code Apache-2.0; weights: Wan community licence (check commercial terms)",
        "repo": "https://github.com/Wan-Video/Wan2.2",
    },
    {
        "id": "ltx2",
        "label": "LTX-2 / LTX-Video",
        "kind": "diffusion",
        "available": False,
        "needs_gpu": True,
        "vram_gb": 24,
        "notes": "Fast DiT video model from Lightricks; the lightest of the real video engines.",
        "license": "code Apache-2.0; weights: LTX licence (separate terms)",
        "repo": "https://github.com/Lightricks/LTX-Video",
    },
    {
        "id": "hunyuanvideo",
        "label": "HunyuanVideo",
        "kind": "diffusion",
        "available": False,
        "needs_gpu": True,
        "vram_gb": 60,
        "notes": "Tencent text-to-video; strong quality, heavy.",
        "license": "code: Tencent Hunyuan Community Licence (territory limits); weights same",
        "repo": "https://github.com/Tencent-Hunyuan/HunyuanVideo",
    },
    {
        "id": "cogvideox",
        "label": "CogVideoX",
        "kind": "diffusion",
        "available": False,
        "needs_gpu": True,
        "vram_gb": 18,
        "notes": "THUDM text/image-to-video; 2B variant runs on smaller cards.",
        "license": "code Apache-2.0; weights: CogVideoX licence for 5B",
        "repo": "https://github.com/THUDM/CogVideo",
    },
]


def _gpu_present() -> bool:
    return Path("/dev/nvidia0").exists() or bool(shutil.which("nvidia-smi"))


def registry() -> list[dict]:
    """Backends with availability recomputed for this host."""
    gpu = _gpu_present()
    out = []
    for b in BACKENDS:
        b = dict(b)
        if b["needs_gpu"]:
            enabled = os.environ.get(f"ZVS_ENABLE_{b['id'].upper().replace('-', '_')}") == "1"
            b["available"] = bool(gpu and enabled)
            if not gpu:
                b["reason"] = "no GPU on this host"
            elif not enabled:
                b["reason"] = "GPU present; set the enable flag after installing the model"
        out.append(b)
    return out
