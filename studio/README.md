# ZOPAIR AI VIDEO STUDIO

Telegram-native video production. You describe a video in Arabic or English,
press one button, and a real MP4 comes back into the chat.

Owner and author: **ALY HUSSEIN ZOPAIR — علي حسين زبير**

Status: **proof of concept, running end to end on CPU**. GPU generation is
implemented behind a worker adapter and has not been executed here (no GPU was
available); see [docs/ENGINES.md](docs/ENGINES.md) for what ran and what was
only read.

**Single user, own content only.** The free compute lanes this project can use
(ZeroGPU Spaces, Kaggle) are personal-use lanes. This studio is built for one
owner producing their own videos: it is not a service for other people, and it
must not be exposed as one.

---

## The problem and the solution

Making a short video normally means a desktop editor, a paid model API, or an
account on a cloud studio. This project keeps it in Telegram and on free
software: one interface, one job queue, one quality gate, and a render engine
you can swap without touching the interface.

- **The interface never knows where the pixels came from.** The Mini App and the
  bot talk to a job API. The engine dispatches the job to a worker adapter, and
  the adapter picks a driver (local CPU composer, an HTTP GPU worker, Kaggle,
  Colab).
- **The queue is the source of truth.** Every job keeps its state and its
  per-stage artifacts in SQLite and on disk, so a dropped worker costs one
  stage, not the job.
- **Nothing is called finished until QC says so.** Duration, resolution, FPS,
  codec, pixel format, audio stream, A/V offset, decode errors, black frames and
  audio level are measured on the final file.

## Features

| Area | What works |
| --- | --- |
| Interface | Telegram Mini App, Arabic RTL first with an EN toggle, phone-first, ten tool buttons, one generate screen |
| Bot | Long polling, menu of the same ten tools, or send a description as a message and get the video back |
| Scenario | Description to scene plan: beats, headlines, narration lines, look, camera move |
| Scenes | Per-scene render, per-scene regenerate, camera moves (zoom in/out, pan left/right), fade in/out |
| Arabic | Text shaping with raqm, RTL layout, Arabic narration with Piper, Arabic SRT |
| Audio | Narration per scene, procedural royalty-free music bed, ducking, loudness normalisation to -16 LUFS |
| Video | H.264 + AAC, 9:16 / 16:9 / 1:1, 480p / 720p / 1080p, 30 fps, `+faststart` |
| QC | 13 checks on the produced file, results stored next to it |
| Ops | Single-worker queue, job history, retry, cancel, stage resume, artifact download |

## Architecture

```mermaid
flowchart LR
  U[Telegram user] --> B[Bot<br/>stdlib long polling]
  U --> M[Mini App<br/>static, phone-first]
  B --> A[Engine API<br/>jobs, plan, files]
  M --> A
  A --> Q[(SQLite<br/>queue + history)]
  Q --> W[Worker adapter<br/>submit / status / result / cancel]
  W --> D1[local-stub driver<br/>CPU composer]
  W --> D2[http-worker driver<br/>any GPU box]
  W --> D3[kaggle driver<br/>disabled by policy]
  W --> D4[colab driver<br/>manual only]
  D1 --> F[FFmpeg<br/>scenes, audio, mux]
  D2 --> F
  F --> C[QC<br/>ffprobe + decode + blackdetect]
  C --> A
```

Local stages (no GPU): scenario, scene splitting, translation, TTS, music,
editing, mux, QC. Only generation stages go to a GPU worker.

## Run it

Requirements: Python 3.10+, FFmpeg with libx264, libass, freetype, fribidi and
harfbuzz, plus Pillow. No third-party Python packages are needed for the engine.

```bash
# 1. environment audit (measured, not assumed)
python3 -m zvs.cli env            # with engine/ on PYTHONPATH

# 2. optional Arabic narration voice (~63 MB, kept outside the repo)
python3 -m zvs.cli voice --lang ar --install

# 3. the engine + the Mini App on one port
python3 -m zvs.cli serve --host 0.0.0.0 --port 8080 --ui mini-app

# 4. one render from the command line
python3 -m zvs.cli render --prompt "إعلان سينمائي لمنتج جديد، تعليق صوتي عربي، 9:16" \
    --duration 15 --out /tmp/out.mp4
```

A GPU worker, on any box that has a card:

```bash
python3 -m zvs.worker_server --port 8090 --token "$ZVS_WORKER_TOKEN"
# then on the engine:
export ZVS_WORKER_URL=https://that-box:8090 ZVS_WORKER_TOKEN=...
# and in the Mini App pick the engine, or POST engine:"http-worker"
```

The bot (token never in the repo):

```bash
printf '%s' "$BOT_TOKEN" > ~/.zvs/bot_token && chmod 600 ~/.zvs/bot_token
ZVS_ENGINE_URL=http://127.0.0.1:8080 ZVS_MINIAPP_URL=https://<pages>/studio/ \
  python3 bot/bot.py
```

## Supported generation engines

| Model | Min VRAM | Code licence | Weights licence |
| --- | --- | --- | --- |
| CogVideoX-2B | 8 GB | Apache-2.0 | Apache-2.0 (2B only) |
| LTX-Video 2B | 12 GB | Apache-2.0 | LTX Open Weights / LTX-2 Community |
| Wan 2.2 TI2V-5B | 12 GB | Apache-2.0 | Apache-2.0 |
| CogVideoX-5B | 18 GB | Apache-2.0 | CogVideoX License |
| HunyuanVideo 1.5 | 24 GB | Tencent Hunyuan Community License | same |

The worker probes the card with `nvidia-smi` and picks by measured memory, not
by a leaderboard. Full table, Arabic notes and sources: [docs/ENGINES.md](docs/ENGINES.md).

## What this does not reach yet

The current deliverable is a 720p-class composed video with Arabic narration,
not a 1080p AI-generated film. Against the acceptance bar (10 s+, 1080p, real
generated footage, character consistency, lip sync, 16:9 and 9:16), the gaps
are: no GPU has run a diffusion model yet, there is no enhancement chain with
measured before/after metrics, no lip sync, and no reference-still character
consistency.

## Hardware limits

This build was measured on **1 vCPU, 2 GB RAM, no GPU**. That is enough for the
whole CPU pipeline (a 15 s 720x1280 video renders in about 17 s) and nothing
else. Diffusion video models need a GPU: the smallest practical option is 8 GB,
and 24 GB is the realistic comfort point. See [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md).

## Licences

Our code: MIT (see `LICENSE`). Third-party components keep their own licences
and are listed in [docs/ENGINES.md](docs/ENGINES.md). Open-source models are not
ours and are not presented as ours.

## Proof of concept, and readiness for customisation

This is a PoC: the pipeline, protocol, queue, QC and interface are real and
tested; the GPU generation path is implemented but unproven on hardware. The
seams that matter for customisation are already separated (job API, worker
adapter, driver per host, model catalog), so a client-specific model, host or
branding goes in one place.

## Changelog

- **2026-12-21** — first build: engine (scenes, Arabic text, Piper narration,
  procedural music, mux, 13-check QC), job queue with stage resume, worker
  adapter with four drivers, Mini App (ten tools, generate screen, history,
  settings), Telegram bot, tests, docs.
