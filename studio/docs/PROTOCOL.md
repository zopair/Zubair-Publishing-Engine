# Job protocol

One protocol, four drivers. The Mini App and the bot never name a driver.

## Engine API (what the interface talks to)

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | engine up, host facts, whether a voice is installed |
| GET | `/api/engines` | drivers with availability and reason, model catalog, measured GPU |
| POST | `/api/plan` | scene plan for a description, no render |
| POST | `/api/jobs` | create a job |
| GET | `/api/jobs` | recent jobs |
| GET | `/api/jobs/{id}` | status, stage, progress, message, QC |
| GET | `/api/jobs/{id}/video` | the MP4 |
| GET | `/api/jobs/{id}/subtitles` | the SRT |
| GET | `/api/jobs/{id}/plan` | the scene plan of a finished job |
| POST | `/api/jobs/{id}/retry` | new job from the same spec |
| POST | `/api/jobs/{id}/cancel` | cancel |
| POST | `/api/jobs/{id}/scenes/{n}` | re-render one scene, rebuild the file |

## Worker adapter (what the engine talks to)

```
submit(job_id, spec, workdir) -> {remote_id, driver}
status(job_id)                -> {status, stage, progress, message}
result(job_id, dest)          -> {video, qc, log}
cancel(job_id)                -> bool
```

| Driver | State | Notes |
| --- | --- | --- |
| `local-stub` | available | the CPU composer, same state machine, used to prove the protocol |
| `http-worker` | available when `ZVS_WORKER_URL` is set | `python -m zvs.worker_server` on any GPU box; bearer token from the environment |
| `kaggle` | **disabled** | see docs/POLICY-KAGGLE.md |
| `colab` | unavailable | no supported automation API; manual by design |

## Stages and resume

Each stage writes an artifact:

1. `plan` → `plan.json`
2. `narration` → `work/narr_XX.wav`, `work/narration.json`
3. `music` → `work/bed.wav`
4. `scenes` → `work/scene_XX.mp4`, **per scene**
5. `audio` → `work/audio.m4a`
6. `mux` → `video.mp4`, `subtitles.srt`
7. `qc` → `qc.json`

`stages.json` records what is done. On a restart `render()` skips any stage
whose artifact is present, so a worker that dies costs one stage, not the job.
The queue row keeps the same state, so `/api/jobs/{id}` still reports progress.

## Progress on a remote worker

```
ZVS_PROGRESS <0-100> <stage> <message>
ZVS_QC {json}
ZVS_DONE <path> <bytes>
```

## Credentials

`ZVS_WORKER_TOKEN`, `ZVS_BOT_TOKEN`, `KAGGLE_USERNAME`/`KAGGLE_KEY` are read
from the environment or a private file at run time. They are never written into
the repo, into job rows, into logs or into error messages.
