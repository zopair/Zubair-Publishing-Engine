"""Turn a free-text description into a scene plan.

This is a deterministic, rule-based director (no language model): it splits the
description into beats, gives every beat a headline, a narration line, a look
and a camera move. It is deliberately explainable, so the UI can show the plan
before rendering and a scene can be re-rendered on its own.
"""
from __future__ import annotations

import re

from . import graphics

AR_RE = re.compile(r"[\u0600-\u06ff]")

MOTIONS = ["zoom_in", "pan_right", "zoom_out", "pan_left", "zoom_in"]

STYLE_WORDS = {
    "luxury": ["فخم", "فخامة", "راقي", "luxury", "premium", "elegant"],
    "bold": ["جريء", "قوي", "صادم", "bold", "loud", "viral", "ترند"],
    "clean": ["بسيط", "نظيف", "هادئ", "clean", "minimal", "simple"],
    "cinematic": ["سينمائي", "سينمائية", "درامي", "cinematic", "dramatic", "film"],
}

STOP_HEAD = {
    "ar": ["أنشئ", "انشئ", "اعمل", "اصنع", "اريد", "أريد", "فيديو", "اعلان", "إعلان", "عن", "مع"],
    "en": ["create", "make", "a", "an", "the", "video", "about", "with", "for"],
}

SPLIT_RE = re.compile(r"[.!?؟\n]+|،|؛|;\s")

# technical directives are not story beats
TECH_RE = re.compile(
    r"(بنسبة|بمقاس|مقاس|نسبة العرض|دقة|ريزوليوشن|aspect ratio|resolution|\d+\s*[:x×]\s*\d+|\d+\s*(ثانية|ثواني|sec|secs|second|seconds|دقيقة|minutes?))",
    re.IGNORECASE,
)


def detect_language(text: str) -> str:
    return "ar" if len(AR_RE.findall(text)) >= max(1, len(text) // 12) else "en"


def detect_style(text: str) -> str:
    low = text.lower()
    for style, words in STYLE_WORDS.items():
        if any(w in low for w in words):
            return style
    return "cinematic"


def _beats(prompt: str) -> list[str]:
    cleaned = TECH_RE.sub(" ", prompt)
    raw = [b.strip(" .،؛,;") for b in SPLIT_RE.split(cleaned) if b and b.strip(" .،؛,;")]
    raw = [b for b in raw if len(b.split()) >= 2] or [prompt.strip()]
    if not raw:
        raw = [prompt.strip()]
    # very long beats get split on commas or on a word budget
    out: list[str] = []
    for b in raw:
        if len(b.split()) > 18:
            parts = [p.strip() for p in re.split(r"[,،]", b) if p.strip()]
            out.extend(parts or [b])
        else:
            out.append(b)
    return out


def _headline(beat: str, lang: str, max_words: int = 5) -> str:
    words = beat.split()
    while words and words[0].lower() in STOP_HEAD.get(lang, []):
        words = words[1:]
    if not words:
        words = beat.split()
    head = " ".join(words[:max_words])
    return head.strip(" .،,;")


def plan(prompt: str, duration: int = 15, language: str = "auto", style: str = "auto",
         brand: str = "", aspect: str = "9:16", resolution: str = "720p",
         image: str | None = None, scene_count: int | None = None) -> dict:
    """Return a deterministic scene plan for a description."""
    prompt = (prompt or "").strip()
    if not prompt:
        raise ValueError("prompt is empty")
    lang = detect_language(prompt) if language in ("auto", "", None) else language
    st = detect_style(prompt) if style in ("auto", "", None) else style

    beats = _beats(prompt)
    if scene_count:
        n = max(1, min(8, int(scene_count)))
    else:
        n = max(2, min(6, round(max(duration, 6) / 4)))
    # split the longest beats until there are enough scenes to fill the duration
    while len(beats) < n:
        order = sorted(range(len(beats)), key=lambda i: len(beats[i].split()), reverse=True)
        i = order[0]
        words = beats[i].split()
        if len(words) < 6:
            break
        cut = len(words) // 2
        beats = beats[:i] + [" ".join(words[:cut]), " ".join(words[cut:])] + beats[i + 1:]
    n = max(1, min(n, len(beats)))
    # fold beats to match the scene count
    if len(beats) > n:
        per = len(beats) / n
        beats = [" ".join(beats[int(i * per): int((i + 1) * per)]) for i in range(n)]
    while len(beats) < n:
        beats.append(beats[-1])

    per_scene = max(2.0, duration / n)
    scenes = []
    for i, beat in enumerate(beats):
        pal = graphics.palette_for(prompt, st, i)
        scenes.append({
            "index": i,
            "start": round(i * per_scene, 3),
            "duration": round(per_scene, 3),
            "headline": _headline(beat, lang),
            "narration": beat.strip(),
            "visual": f"procedural {pal['name']} background with {MOTIONS[i % len(MOTIONS)]}",
            "motion": MOTIONS[i % len(MOTIONS)],
            "palette": pal["name"],
            "palette_values": pal,
            "image": image if (image and i == 0) else None,
        })
    return {
        "prompt": prompt,
        "language": lang,
        "style": st,
        "brand": brand,
        "aspect": aspect,
        "resolution": resolution,
        "duration": round(sum(s["duration"] for s in scenes), 2),
        "scenes": scenes,
        "engine": "composer-cpu",
    }
