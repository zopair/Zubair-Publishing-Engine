#!/usr/bin/env python3
"""ZOPAIR AI VIDEO STUDIO - Telegram bot (stdlib only, long polling).

The bot is a thin client: it collects a description, submits a job to the
engine, shows the stage, and sends the finished MP4 back into the chat. It
never talks to a model and never names a worker driver.

Token: ZVS_BOT_TOKEN in the environment, or the file ~/.zvs/bot_token (mode
0600). Never in the repo, never in logs.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

API = "https://api.telegram.org/bot{token}/{method}"
ENGINE = os.environ.get("ZVS_ENGINE_URL", "").rstrip("/")
MINIAPP = os.environ.get("ZVS_MINIAPP_URL", "").rstrip("/")
STATE_DIR = Path(os.environ.get("ZVS_BOT_STATE", str(Path.home() / ".zvs-bot")))
STATE_DIR.mkdir(parents=True, exist_ok=True)

TOOLS = [
    ("text2video", "🎬 إنشاء فيديو من وصف نصي"),
    ("image2video", "🖼️ تحويل صورة إلى فيديو"),
    ("multiscene", "🎞️ فيديو من عدة مشاهد"),
    ("animate", "💫 تحريك شخصية أو صورة"),
    ("avatar", "🗣️ مذيع / Avatar"),
    ("voiceover", "🎙️ تعليق صوتي ودبلجة"),
    ("smartedit", "✂️ المونتاج الذكي"),
    ("subtitles", "💬 الترجمة التلقائية"),
    ("enhance", "✨ تحسين الفيديو"),
    ("quicktools", "⚡ أدوات الفيديو السريعة"),
]

STAGE_AR = {
    "dispatch": "إرسال للمحرك", "plan": "تحليل الفكرة وتقسيم المشاهد", "narration": "التعليق الصوتي",
    "music": "الموسيقى", "scenes": "توليد المشاهد", "audio": "المونتاج الصوتي", "mux": "تجميع الفيديو",
    "qc": "فحص الجودة", "done": "تم", "start": "بدء", "generate": "توليد المشاهد",
    "assemble": "تجميع المشاهد", "voice": "التعليق الصوتي",
}


def token() -> str:
    tok = os.environ.get("ZVS_BOT_TOKEN", "").strip()
    if tok:
        return tok
    f = Path(os.environ.get("ZVS_BOT_TOKEN_FILE", str(Path.home() / ".zvs" / "bot_token")))
    if f.exists():
        return f.read_text().strip()
    raise SystemExit("no bot token: set ZVS_BOT_TOKEN or write ~/.zvs/bot_token (chmod 600)")


TOKEN = token()


def call(method: str, **params):
    data = json.dumps(params).encode()
    req = urllib.request.Request(API.format(token=TOKEN, method=method), data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=70) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": exc.read().decode()[:300]}


def send_video(chat_id: int, path: str, caption: str, reply_to: int | None = None) -> dict:
    """Multipart upload with the standard library only."""
    boundary = "----zvs" + uuid.uuid4().hex
    fields = {"chat_id": str(chat_id), "caption": caption, "supports_streaming": "true"}
    if reply_to:
        fields["reply_to_message_id"] = str(reply_to)
    body = b"".join(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
        for k, v in fields.items()
    )
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"video\"; filename=\"video.mp4\"\r\n"
             "Content-Type: video/mp4\r\n\r\n").encode()
    body += Path(path).read_bytes() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(API.format(token=TOKEN, method="sendVideo"), data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error": exc.read().decode()[:300]}


def engine(path: str, body: dict | None = None, method: str = "GET"):
    if not ENGINE:
        raise RuntimeError("ZVS_ENGINE_URL is not configured")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(ENGINE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or b"{}")


def main_menu(chat_id: int, reply_to: int | None = None):
    rows = []
    if MINIAPP:
        rows.append([{"text": "🎬 استوديو الفيديو — افتح الواجهة", "web_app": {"url": MINIAPP}}])
    pair = []
    for tid, label in TOOLS:
        if MINIAPP:
            pair.append({"text": label, "web_app": {"url": f"{MINIAPP}?mode={tid}"}})
        else:
            pair.append({"text": label, "callback_data": f"mode:{tid}"})
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    rows.append([{"text": "ℹ️ المساعدة", "callback_data": "help"}])
    call("sendMessage", chat_id=chat_id, text=(
        "ZOPAIR AI VIDEO STUDIO\n\n"
        "اكتب وصف الفيديو في رسالة واحدة وأنا أنفّذه، أو افتح الواجهة من الزرار.\n"
        "مثال: أنشئ إعلانًا سينمائيًا لمنتج جديد، مشاهد واقعية، تعليق صوتي عربي، 9:16."
    ), reply_markup={"inline_keyboard": rows}, reply_to_message_id=reply_to)


def progress_text(stage: str, pct: int, msg: str) -> str:
    label = STAGE_AR.get(stage, stage)
    bar = "█" * int(pct / 10) + "░" * (10 - int(pct / 10))
    return f"{bar} {pct}%\n{label}" + (f"\n{msg}" if msg else "")


def run_job(chat_id: int, spec: dict, reply_to: int | None):
    status = call("sendMessage", chat_id=chat_id, text="⏳ جاري الإنشاء…", reply_to_message_id=reply_to)
    mid = (status.get("result") or {}).get("message_id")
    try:
        job = engine("/api/jobs", spec, "POST")
    except Exception as exc:
        call("sendMessage", chat_id=chat_id, text=f"تعذّر الاتصال بالمحرك: {exc}")
        return
    jid = job["id"]
    last = ""
    for _ in range(1200):
        time.sleep(4)
        try:
            st = engine(f"/api/jobs/{jid}")
        except Exception:
            continue
        text = progress_text(st.get("stage") or "", int(st.get("progress") or 0), st.get("message") or "")
        if text != last and mid:
            call("editMessageText", chat_id=chat_id, message_id=mid, text=text)
            last = text
        if st.get("status") == "done":
            path = STATE_DIR / f"{jid}.mp4"
            try:
                with urllib.request.urlopen(f"{ENGINE}/api/jobs/{jid}/video", timeout=300) as r:
                    path.write_bytes(r.read())
            except Exception as exc:
                call("sendMessage", chat_id=chat_id, text=f"تم الإنشاء لكن التنزيل فشل: {exc}")
                return
            qc = st.get("qc") or {}
            caption = (f"✅ {qc.get('duration', 0):.1f}s · {int(qc.get('size_bytes', 0)/1048576)}MB · "
                       f"QC {'passed' if qc.get('passed') else 'failed'}")
            send_video(chat_id, str(path), caption, reply_to)
            if mid:
                call("deleteMessage", chat_id=chat_id, message_id=mid)
            return
        if st.get("status") in ("failed", "cancelled"):
            if mid:
                call("editMessageText", chat_id=chat_id, message_id=mid,
                     text=f"❌ فشل: {st.get('message') or st.get('status')}")
            return


def spec_from_text(text: str) -> dict:
    spec = {"prompt": text, "duration": 15, "aspect": "9:16", "resolution": "720p",
            "language": "auto", "style": "auto", "brand": "ZOPAIR STUDIO", "engine": "local"}
    if "16:9" in text:
        spec["aspect"] = "16:9"
    elif "1:1" in text:
        spec["aspect"] = "1:1"
    low = text.lower()
    if "30 ث" in text or "30s" in low:
        spec["duration"] = 30
    elif "60 ث" in text or "60s" in low:
        spec["duration"] = 60
    return spec


def handle(update: dict):
    msg = update.get("message") or update.get("edited_message")
    cb = update.get("callback_query")
    if cb:
        data = cb.get("data") or ""
        chat_id = cb["message"]["chat"]["id"]
        call("answerCallbackQuery", callback_query_id=cb["id"])
        if data == "help":
            call("sendMessage", chat_id=chat_id, text=(
                "ابعت وصف الفيديو كرسالة عادية وأنفّذه فورًا.\n"
                "المحرك الحالي: " + (ENGINE or "غير مضبوط") + "\n"
                "الواجهة: " + (MINIAPP or "غير مضبوطة")
            ))
        return
    if not msg:
        return
    chat_id = msg["chat"]["id"]
    text = (msg.get("text") or "").strip()
    if text in ("/start", "/menu"):
        return main_menu(chat_id, msg.get("message_id"))
    if text == "/help":
        return call("sendMessage", chat_id=chat_id,
                    text="اكتب وصف الفيديو مباشرة. أوامر: /start للقائمة، /help للمساعدة.")
    if text.startswith("/"):
        return
    if len(text) < 8:
        return call("sendMessage", chat_id=chat_id, text="اكتب وصفًا أطول شوية للفيديو.")
    run_job(chat_id, spec_from_text(text), msg.get("message_id"))


def main():
    print(f"bot up · engine={ENGINE or '-'} · miniapp={MINIAPP or '-'}", flush=True)
    offset = 0
    while True:
        try:
            url = API.format(token=TOKEN, method="getUpdates") + f"?timeout=50&offset={offset}"
            with urllib.request.urlopen(urllib.request.Request(url), timeout=70) as r:
                data = json.loads(r.read() or b"{}")
        except Exception as exc:
            print("poll error", exc, flush=True)
            time.sleep(5)
            continue
        for update in data.get("result", []):
            offset = update["update_id"] + 1
            try:
                handle(update)
            except Exception as exc:
                print("handler error", exc, flush=True)


if __name__ == "__main__":
    main()
