# Environment audit (measured)

Measured with `python3 -m zvs.cli env` on the build machine, 2026-12-21.
Nothing here is assumed.

| Item | Value |
| --- | --- |
| OS | Linux 7.3.4, x86_64, glibc 2.35 |
| CPU | Intel Xeon 6975P-C, **1 vCPU** |
| RAM | **1,993 MB** total, 0 swap |
| Disk | 504 GB, ~532 GB free |
| GPU | **none** (`/dev/dri` absent, `nvidia-smi` absent, no CUDA) |
| Python | 3.10.12 |
| FFmpeg | 8.1.3 with libx264, libx265, libass, freetype, fribidi, harfbuzz, aac |
| Pillow | 12.3.0, libraqm present (Arabic shaping works) |

## What that means in practice

- The whole **CPU pipeline runs**: scene graphics, Arabic text shaping, Piper
  narration, procedural music, FFmpeg mux, QC.
- Measured here: a 15 s 720x1280 video (4 scenes, Arabic narration, music)
  renders in **~17 s wall clock**; a 10 s job in ~12 s; Piper Arabic narration
  runs at roughly **0.07x real time** (9.75 s of speech in 0.7 s on one core);
  the music bed costs ~2 s for 15 s of audio.
- Diffusion video models **cannot run here at all**. There is no GPU and no way
  to emulate one; that is a hard boundary, not a tuning problem.

## What a GPU would need

From the projects' own documentation (see docs/ENGINES.md): the smallest
practical card is **8 GB** (LTX-Video 2B, 720x480x121 under a minute on an RTX
4060; CogVideoX-2B at 4 GB FP16 via diffusers), **14 GB** is the
HunyuanVideo-1.5 minimum with offloading, and **24 GB** is the comfortable
point for Wan 2.2 TI2V-5B. The 14B Wan 2.2 variant asks for 80 GB.

## What was not available

- No GPU host was reachable from this environment.
- No Kaggle API credentials were present (and Kaggle's policy is a separate
  question: docs/POLICY-KAGGLE.md).
- No process survives a run here, so the engine is started on demand and the
  Mini App points at whatever host runs it.
