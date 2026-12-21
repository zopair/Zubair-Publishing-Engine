# What is left, in build order

The acceptance bar (owner, 2026-12-21): a real 10 s+ clip, 1080p target, both
16:9 and 9:16, generated footage (not a montage, not a stills pan), consistent
characters, Arabic voice, lip sync, publishable to platforms, with enhancement
measured before/after. Nothing is "complete" until a real AI video is delivered
through Telegram.

## 1. ZeroGPU Space driver (default fast lane)

- A Space of our own calling LTX-Video distilled (then LTX-2 fp8 if the 48 GB
  budget allows), driven through the Space API so the queue submits jobs and
  collects the MP4.
- Weights persist per Space: no re-download per run.
- Quota maths in the UI before a job starts: ~6 clips/day at 5 s; a 10 s
  multi-scene video therefore consumes 2 clips plus the enhancement chain.

## 2. Enhancement with numbers

- LTX-2's own x2 spatial and x2 temporal upscalers first; Real-ESRGAN video mode
  plus RIFE only as fallback polish.
- Report sharpness, detail and artefact metrics before and after, and state any
  invented detail, halo, ringing or temporal wobble. If upscaling only inflates
  the file, say so.
- Keep original and enhanced side by side, both downloadable.

## 3. Arabic voice and subtitles

- Habibi-TTS (Egyptian weights, Apache-2.0, CPU) instead of Piper.
- faster-whisper for subtitles and timing.

## 4. Lip sync

- MuseTalk (MIT, 4 GB) on talking-head shots only, queued separately from
  generation because it is slow.

## 5. Character consistency

- One reference still per character, reused as the first frame of every shot.
- Report drift within a shot (expect degradation after ~5 s) and between shots.

## 6. Lanes and limits

- Kaggle: bulk fallback. T4/P100 are compute 7.5/6.0 and refuse bf16, so a 5B
  class model in fp16 at 480-768p plus upscaling is the ceiling there; cache
  weights as a Kaggle Dataset.
- Modal: driver written, disabled behind a flag (needs a card).
- No Colab driver (free Colab bans automated/distributed workers).
- GitHub Actions is orchestration only, never compute.
- Single user, own content only; not a service for other people.

## 7. Already done (do not rebuild)

Engine, queue with stage resume, worker adapter with drivers, QC, Mini App,
bot, tests, docs. See README.md and docs/PROTOCOL.md.
