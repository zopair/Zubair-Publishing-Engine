"""Procedural scene graphics: backgrounds and Arabic/Latin text overlays.

No stock footage, no downloaded images: every background here is generated
from a seed so a job is reproducible and royalty-free.
"""
from __future__ import annotations

import hashlib
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import config

PALETTES = {
    # name: (top, bottom, accent, glow)
    "cinematic": ("#0b1020", "#1b2a4a", "#f5b642", "#ffd479"),
    "noir": ("#0a0a0c", "#232326", "#e8e8ee", "#ffffff"),
    "emerald": ("#04160f", "#0f3b2e", "#37e0a0", "#8bffd0"),
    "crimson": ("#1a0508", "#43101c", "#ff5a5f", "#ffb3b5"),
    "royal": ("#0d0620", "#2b1259", "#b892ff", "#e0ccff"),
    "sand": ("#1c1408", "#3d2c12", "#ffcf70", "#ffe6b0"),
    "ocean": ("#021018", "#083247", "#4ec3ff", "#b8ecff"),
    "graphite": ("#101214", "#2c3238", "#c9d4dd", "#ffffff"),
}

STYLE_PALETTES = {
    "cinematic": ["cinematic", "royal", "ocean"],
    "bold": ["crimson", "emerald", "sand"],
    "clean": ["graphite", "ocean", "royal"],
    "luxury": ["sand", "royal", "noir"],
}


def _seed_int(text: str) -> int:
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:12], 16)


def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


def palette_for(seed_text: str, style: str = "cinematic", index: int = 0) -> dict:
    names = STYLE_PALETTES.get(style, STYLE_PALETTES["cinematic"])
    rnd = random.Random(_seed_int(seed_text) + index * 7919)
    name = names[rnd.randrange(len(names))]
    top, bottom, accent, glow = PALETTES[name]
    return {"name": name, "top": top, "bottom": bottom, "accent": accent, "glow": glow}


def background(width: int, height: int, palette: dict, seed_text: str) -> Image.Image:
    """Vertical gradient + radial light + geometric shapes + grain + vignette."""
    rnd = random.Random(_seed_int(seed_text))
    top = hex_rgb(palette["top"])
    bottom = hex_rgb(palette["bottom"])
    accent = hex_rgb(palette["accent"])

    # vertical gradient built on a 1px column, then stretched (fast, exact)
    col = Image.new("RGB", (1, height))
    cpx = col.load()
    for y in range(height):
        t = y / max(1, height - 1)
        e = t ** 0.85
        cpx[0, y] = (
            int(top[0] + (bottom[0] - top[0]) * e),
            int(top[1] + (bottom[1] - top[1]) * e),
            int(top[2] + (bottom[2] - top[2]) * e),
        )
    base = col.resize((width, height), Image.BILINEAR)

    # radial light source
    glow = Image.new("RGB", (width, height), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx = int(width * rnd.uniform(0.25, 0.75))
    cy = int(height * rnd.uniform(0.18, 0.42))
    radius = int(min(width, height) * rnd.uniform(0.55, 0.85))
    steps = 26
    for i in range(steps, 0, -1):
        f = i / steps
        rr = int(radius * f)
        col_accent = tuple(int(c * (1 - f) ** 1.6 * 0.85) for c in accent)
        gd.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col_accent)
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(4, width // 12)))
    from PIL import ImageChops
    base = ImageChops.add(base, glow)

    # geometric accents: thin diagonal bands
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for _ in range(rnd.randint(2, 4)):
        band_w = rnd.randint(max(2, width // 220), max(4, width // 90))
        x0 = rnd.randint(-width // 3, width)
        slope = rnd.uniform(-0.6, 0.6)
        alpha = rnd.randint(18, 46)
        pts = [
            (x0, 0),
            (x0 + band_w, 0),
            (int(x0 + band_w + slope * height), height),
            (int(x0 + slope * height), height),
        ]
        ld.polygon(pts, fill=accent + (alpha,))
    base = Image.alpha_composite(base.convert("RGBA"), layer)

    # soft bokeh circles
    bok = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bok)
    for _ in range(rnd.randint(6, 14)):
        r = rnd.randint(width // 60, width // 12)
        x = rnd.randint(0, width)
        y = rnd.randint(0, height)
        a = rnd.randint(8, 26)
        bd.ellipse([x - r, y - r, x + r, y + r], fill=accent + (a,))
    bok = bok.filter(ImageFilter.GaussianBlur(radius=width // 40))
    base = Image.alpha_composite(base, bok)

    # vignette
    vign = Image.new("L", (width, height), 0)
    vd = ImageDraw.Draw(vign)
    vd.ellipse(
        [-width // 3, -height // 4, width + width // 3, height + height // 4], fill=255
    )
    vign = vign.filter(ImageFilter.GaussianBlur(radius=width // 8))
    dark = Image.new("RGBA", (width, height), (0, 0, 0, 150))
    base = Image.composite(base, Image.alpha_composite(base, dark), vign)

    # grain
    noise = Image.effect_noise((width, height), 14).convert("L")
    noise = noise.filter(ImageFilter.GaussianBlur(0.4))
    grain = Image.new("RGBA", (width, height), (255, 255, 255, 0))
    grain.putalpha(noise.point(lambda v: int(abs(v - 128) * 0.22)))
    base = Image.alpha_composite(base, grain)
    return base.convert("RGB")


def _font(path: str | None, size: int) -> ImageFont.FreeTypeFont:
    for cand in (path, config.ARABIC_FONT, config.LATIN_FONT):
        if cand and Path(cand).exists():
            try:
                return ImageFont.truetype(cand, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _is_arabic(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" for ch in text)


def wrap(text: str, font: ImageFont.FreeTypeFont, max_width: int, draw: ImageDraw.ImageDraw) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = (cur + " " + w).strip()
        width = draw.textlength(trial, font=font)
        if width <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def text_overlay(
    width: int,
    height: int,
    headline: str,
    kicker: str = "",
    style: str = "cinematic",
    palette: dict | None = None,
) -> Image.Image:
    """Huge, glowing, centred headline with a small kicker above it (RGBA)."""
    palette = palette or PALETTES["cinematic"]
    arabic = _is_arabic(headline)
    font_path = config.ARABIC_FONT if arabic else config.LATIN_FONT
    glow_rgb = hex_rgb(palette["glow"])
    accent_rgb = hex_rgb(palette["accent"])

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    size = int(width * (0.15 if arabic else 0.135))
    for _ in range(12):
        font = _font(font_path, size)
        lines = wrap(headline, font, int(width * 0.86), draw)
        total_h = len(lines) * int(size * 1.22)
        if total_h <= height * 0.62 or size < 30:
            break
        size = int(size * 0.9)

    line_h = int(size * 1.22)
    total_h = len(lines) * line_h
    start_y = int((height - total_h) / 2) - int(height * 0.02)

    # soft dark scrim so the headline stays readable over any background
    scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sd0 = ImageDraw.Draw(scrim)
    band_top = max(0, start_y - int(size * 0.5))
    band_bottom = min(height, start_y + total_h + int(size * 0.5))
    sd0.rectangle([0, band_top, width, band_bottom], fill=(0, 0, 0, 110))
    scrim = scrim.filter(ImageFilter.GaussianBlur(radius=max(10, width // 18)))
    img = Image.alpha_composite(img, scrim)

    # shadow + glow pass
    glow_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow_layer)
    for i, line in enumerate(lines):
        y = start_y + i * line_h
        _centered(gd, line, font, width, y, glow_rgb + (235,), arabic)
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=max(6, width // 55)))
    img = Image.alpha_composite(img, glow_layer)
    img = Image.alpha_composite(img, glow_layer)
    img = Image.alpha_composite(img, glow_layer)
    draw = ImageDraw.Draw(img)

    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    for i, line in enumerate(lines):
        y = start_y + i * line_h + max(3, size // 22)
        _centered(sd, line, font, width, y, (0, 0, 0, 190), arabic)
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=max(2, size // 40)))
    img = Image.alpha_composite(img, shadow)

    draw = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        y = start_y + i * line_h
        _centered(draw, line, font, width, y, (255, 255, 255, 255), arabic)

    if kicker:
        kfont = _font(config.LATIN_FONT if not _is_arabic(kicker) else config.ARABIC_FONT, int(width * 0.035))
        kimg = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        kd = ImageDraw.Draw(kimg)
        kw = kd.textlength(kicker, font=kfont)
        kd.text(((width - kw) / 2, int(height * 0.10)), kicker, font=kfont, fill=accent_rgb + (235,))
        img = Image.alpha_composite(img, kimg)

    return img


def _centered(draw: ImageDraw.ImageDraw, text: str, font, width: int, y: int, fill, arabic: bool) -> None:
    try:
        if arabic:
            draw.text((width / 2, y), text, font=font, fill=fill, anchor="ma", direction="rtl", language="ar")
        else:
            draw.text((width / 2, y), text, font=font, fill=fill, anchor="ma")
    except Exception:
        w = draw.textlength(text, font=font)
        draw.text(((width - w) / 2, y), text, font=font, fill=fill)


def cover_image(path: str, width: int, height: int) -> Image.Image:
    """Crop-to-fill an uploaded image at the target frame size."""
    img = Image.open(path).convert("RGB")
    sw, sh = img.size
    scale = max(width / sw, height / sh)
    img = img.resize((max(1, int(sw * scale)), max(1, int(sh * scale))), Image.LANCZOS)
    left = (img.width - width) // 2
    top = (img.height - height) // 2
    return img.crop((left, top, left + width, top + height))
