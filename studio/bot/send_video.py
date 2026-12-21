#!/usr/bin/env python3
"""Outbound-only Telegram delivery: send one finished MP4 to one chat.

No polling, no webhook, no bot state: this is the delivery leg used by the
acceptance run and by any script that needs to hand a file to the owner.

    python3 bot/send_video.py --chat 123456 --file /tmp/video.mp4 --caption "..."

Token: ZVS_BOT_TOKEN, or ~/.zvs/bot_token (mode 0600). It is read at run time
and never printed, logged or committed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path


def token() -> str:
    tok = os.environ.get("ZVS_BOT_TOKEN", "").strip()
    if tok:
        return tok
    f = Path(os.environ.get("ZVS_BOT_TOKEN_FILE", str(Path.home() / ".zvs" / "bot_token")))
    if f.exists():
        return f.read_text().strip()
    raise SystemExit("no token: set ZVS_BOT_TOKEN or write ~/.zvs/bot_token (chmod 600)")


def send_video(chat_id: str, path: str, caption: str = "") -> dict:
    boundary = "----zvs" + uuid.uuid4().hex
    fields = {"chat_id": str(chat_id), "caption": caption, "supports_streaming": "true"}
    body = b"".join(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
        for k, v in fields.items()
    )
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"video\"; filename=\"video.mp4\"\r\n"
             "Content-Type: video/mp4\r\n\r\n").encode()
    body += Path(path).read_bytes() + b"\r\n" + f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token()}/sendVideo", data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            data = json.loads(r.read())
        res = data.get("result") or {}
        return {"ok": data.get("ok"), "message_id": res.get("message_id"),
                "file_size": (res.get("video") or {}).get("file_size")}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": exc.read().decode()[:300]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chat", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--caption", default="")
    args = ap.parse_args()
    print(json.dumps(send_video(args.chat, args.file, args.caption), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
