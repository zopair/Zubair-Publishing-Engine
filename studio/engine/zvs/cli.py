"""Command line entry points: env audit, render, serve, voices."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import config, render, tts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="zvs", description="ZOPAIR AI VIDEO STUDIO engine")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("env", help="measured environment audit as JSON")

    r = sub.add_parser("render", help="render one video from a description")
    r.add_argument("--prompt", required=True)
    r.add_argument("--out", default="out.mp4")
    r.add_argument("--duration", type=int, default=15)
    r.add_argument("--aspect", default="9:16")
    r.add_argument("--resolution", default="720p")
    r.add_argument("--language", default="auto")
    r.add_argument("--style", default="auto")
    r.add_argument("--brand", default="ZOPAIR STUDIO")
    r.add_argument("--image")
    r.add_argument("--music", default=None)
    r.add_argument("--voice", default="auto")
    r.add_argument("--burn-subtitles", action="store_true")

    s = sub.add_parser("serve", help="run the job API (and optionally the Mini App)")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8080)
    s.add_argument("--ui", default=None, help="path to the mini-app directory to serve")

    v = sub.add_parser("voice", help="install or check a narration voice")
    v.add_argument("--lang", default="ar")
    v.add_argument("--install", action="store_true")

    e = sub.add_parser("engines", help="list generation backends and availability")

    args = ap.parse_args(argv)

    if args.cmd == "env":
        print(json.dumps(config.env_report(), indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "engines":
        from .backends import registry
        print(json.dumps(registry(), indent=2, ensure_ascii=False))
        return 0
    if args.cmd == "voice":
        if args.install:
            print(json.dumps(tts.install_voice(args.lang), indent=2, ensure_ascii=False))
        print(json.dumps({"lang": args.lang, "available": tts.available(args.lang)}, indent=2))
        return 0
    if args.cmd == "render":
        spec = {
            "prompt": args.prompt, "duration": args.duration, "aspect": args.aspect,
            "resolution": args.resolution, "language": args.language, "style": args.style,
            "brand": args.brand, "image": args.image, "music": args.music,
            "voice": args.voice, "burn_subtitles": args.burn_subtitles,
        }
        out = Path(args.out)
        job_dir = out.parent if str(out.parent) not in ("", ".") else Path(".")
        def prog(stage, pct, msg):
            print(f"[{pct:3d}%] {stage}: {msg}", file=sys.stderr, flush=True)
        res = render.render(spec, str(job_dir), progress=prog)
        print(json.dumps({"output": res["output"], "qc": res["qc"]}, indent=2, ensure_ascii=False))
        return 0 if res["qc"]["passed"] else 2
    if args.cmd == "serve":
        from .api import serve
        serve(args.host, args.port, args.ui)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
