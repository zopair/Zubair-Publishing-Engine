# What is left, in build order

The acceptance bar (owner, 2026-12-21): a real 10 s+ clip, 1080p target, both
16:9 and 9:16, generated footage (not a montage, not a stills pan), consistent
characters, Arabic voice, lip sync, publishable to platforms, with enhancement
measured before/after. Nothing is "complete" until a real AI video is delivered
through Telegram.

## 1. ZeroGPU Space driver (default fast lane)

Built: `engine/zvs/zerogpu.py` (driver registered as `zerogpu`), quota maths
(`quota_plan`), Space metadata probe, endpoint/parameter mapping, video
extraction. Available only with `ZVS_HF_TOKEN`.

Still to do:
- Create the Space under the owner's account (LTX-Video distilled first, then
  LTX-2 fp8 inside the 48 GB budget) and run one real job through it.
- Show the quota maths in the UI before a job starts (2 clips for a 10 s video;
  ~300 s free per day, ~45 s per 5 s clip).
- Multi-clip assembly: two generated clips plus the enhancement chain, then the
  existing mux and QC.

Anonymous access, measured 2026-12-21: Space metadata is readable without a
token, and the Space API layer answers an anonymous client (the only failure
seen was the Space's own RUNTIME_ERROR). ZeroGPU quota is per signed-in
account, so a token is still required for driver one and for our own Space.

## 2. Enhancement with numbers  — PARTLY BUILT

Built: `engine/zvs/enhance.py` (polish chain + measured metrics: Laplacian
variance, noise sigma in flat blocks, ringing/overshoot near strong edges),
`render.render_dual()` (one description -> 9:16 and 16:9, each original and
enhanced, QC on all four). Measured on the four delivered files: 1.25-1.27x
sharpness against a plain upscale, noise +0.05..+0.09, ringing 0.0. Honest
finding: at the same size the polished file is not sharper than the original
(denoise + Lanczos soften), so upscaling adds crispness, not detail.
Real-ESRGAN + RIFE were not used: no torch on this host, and on this content
they would cost minutes for the same class of result.
Still to do: the LTX-2 upscaler pass once a GPU lane runs, and a per-file
"invented detail" check on real generated footage.


- LTX-2's own x2 spatial and x2 temporal upscalers first; Real-ESRGAN video mode
  plus RIFE only as fallback polish.
- Report sharpness, detail and artefact metrics before and after, and state any
  invented detail, halo, ringing or temporal wobble. If upscaling only inflates
  the file, say so.
- Keep original and enhanced side by side, both downloadable.

## 3. Arabic voice and subtitles  — NOT BUILT

Built: `engine/zvs/subtitles.py` — faster-whisper 1.2.1 (MIT) transcribes the
narration timeline and writes a timed SRT from the audio. Measured on the
delivered 9:16 job: Arabic detected with probability 1.0, two segments at
0.00-5.50 and 6.00-12.00 against expected scene starts 0.00 and 5.96, so start
offsets of 0.00 s and 0.04 s. Text at the `base` model is not clean enough for
production ("سنمائي" for "سينمائي", "تعلق سوتي" for "تعليق صوتي"); use `small`
or `medium` before shipping subtitles.

Not built: Habibi-TTS. Piper is still the voice.

- Habibi-TTS (Egyptian weights, Apache-2.0, CPU) instead of Piper.
- faster-whisper for subtitles and timing.

## 4. Lip sync

- MuseTalk (MIT, 4 GB) on talking-head shots only, queued separately from
  generation because it is slow.

## 5. Character consistency  — NOT BUILT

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
