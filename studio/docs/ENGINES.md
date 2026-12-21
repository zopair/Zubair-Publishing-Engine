# Generation engines: what fits, what it costs, what it is licensed under

Checked 2026-12-21 against each project's own repository (README and licence
files fetched through the GitHub API), not against blog posts. VRAM numbers are
quoted from the projects' own cards.

## Video generation

| Model | Min VRAM (source) | Code licence | Weights licence | Duration / FPS | Arabic prompt |
| --- | --- | --- | --- | --- | --- |
| **CogVideoX-2B** | 4 GB minimum, FP16 via diffusers (README table) | Apache-2.0 | Apache-2.0 (2B weights were relicensed; 5B stays under the CogVideoX licence) | 6 s, 8 fps, 720x480 | English prompts (T5 encoder) |
| **LTX-Video 2B** | 8 GB (README: 720x480x121 under a minute on an RTX 4060 8 GB) | Apache-2.0 | LTX-2 Community License / OpenRAIL-M; commercial use via ltx.io | up to 8 s, 24 fps | English prompts |
| **Wan 2.2 TI2V-5B** | 8 GB minimum with offloading, 24 GB comfortable (README: the 14B command needs 80 GB) | Apache-2.0 | Apache-2.0 — the README states the models in the repo are Apache-2.0 | 5 s, 24 fps, 704x1280 | multilingual umt5 encoder; Arabic accepted, quality varies |
| **CogVideoX-5B** | 10 GB BF16 via diffusers (README table) | Apache-2.0 | CogVideoX License (non-standard, review before commercial use) | 6 s, 8 fps | English prompts |
| **HunyuanVideo 1.5** | 14 GB with offloading (README); 6 GB via Wan2GP | Tencent Hunyuan Community License (territory limits) | same, gated download | 5 s, 24 fps | bilingual (mT5) |

Selection in code (`engine/zvs/models.py`) is by **measured** VRAM from
`nvidia-smi`: best quality that fits, in this order Wan 2.2 5B → Hunyuan 1.5 →
CogVideoX-5B → LTX 2B → CogVideoX-2B. Below 4 GB nothing is chosen and the
worker falls back to the CPU composer, which is labelled as such in QC.

## Supporting tools

| Tool | Licence (code) | Role | Arabic |
| --- | --- | --- | --- |
| FFmpeg | LGPL-2.1+ / GPL (build-dependent) | scenes, mux, filters, QC probes | shaping via fribidi + harfbuzz |
| Piper | MIT (engine; repository archived 2025-08) | local TTS | `ar_JO-kareem-medium`; **the voice licence is not a standard open licence** — its model card points at the training data's own terms, so confirm before commercial distribution |
| faster-whisper | MIT | transcription, subtitles | Arabic supported; not installed here |
| Whisper | MIT | same | same |
| Coqui TTS / XTTS | MPL-2.0 code; **XTTS weights are CPML, non-commercial** | voice cloning | not used in this build |
| Real-ESRGAN | BSD-3-Clause | upscaling | n/a |
| RIFE | MIT | frame interpolation | n/a |
| rembg | MIT | background removal | n/a |
| auto-editor | Unlicense | automatic cutting | n/a |
| SadTalker | NOASSERTION (custom) | talking head | not verified |
| LatentSync | Apache-2.0 | lip sync | not verified |
| MuseTalk | MIT | lip sync | not verified |
| ComfyUI | GPL-3.0 | graph runner | n/a |
| Remotion | Remotion company licence (not OSI) | React video | n/a |

## The ZeroGPU lane

Hugging Face ZeroGPU Spaces are the only free card that has produced real
motion for this project: a measured 5.1 s 1152x768 image-to-video run in 46 s
end to end on a signed-in free account, about 15% of a 300 s daily budget.

- Driver: `engine/zvs/zerogpu.py`, registered as `zerogpu`, token via
  `ZVS_HF_TOKEN`, Space via `ZVS_HF_SPACE`.
- Quota maths before the job: a 10 s deliverable is two 5 s clips, ~90 s of the
  free daily 300 s.
- Weights persist per Space, so there is no download per job.
- Anonymous Space metadata is readable without a token; inference needs a
  signed-in account because ZeroGPU quota is per user.

## What actually ran, and what was only read

**Ran (measured):**
- The CPU composer end to end: scenes, camera moves, Arabic text, Piper Arabic
  narration, procedural music, mux, 13-check QC — real MP4s, inspected frame by
  frame.
- The full job protocol over HTTP against a real worker process.
- Stage resume after a completed run.

**Read only (no GPU present):**
- Every diffusion model above. The code path exists (`engine/zvs/models.py`,
  `worker/kaggle/zvs_worker.py`) and has never executed.
- Lip sync, talking-head, upscaling and frame interpolation tools: listed with
  licences, not integrated.
