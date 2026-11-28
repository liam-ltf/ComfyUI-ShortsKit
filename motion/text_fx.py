"""Text-based overlay animations: animated counter, kinetic text and cost bars.

Every renderer yields transparent RGBA PIL frames (one per video frame); nodes.py turns them
into IMAGE + MASK tensors. Times are in seconds on the overlay timeline
(frame f is at t = f / fps + time_offset).
"""

from __future__ import annotations

import json
import math
import random
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Optional

from PIL import Image, ImageDraw, ImageFont

from .easing import ease
from .overlay import hex_rgba, place

from ..common.fonts import BUNDLED_FONTS as FONTS, FONT_DIR  # noqa: E402  (shared bundled fonts)
FONT_NAMES = list(FONTS)

# Default palette (dark ink, white card, yellow accent) + one alarm red for "billed" moments.
VERA = {"ink": "#14141C", "surface": "#FFFFFF", "yellow": "#FFCD3C", "success": "#2EAA5A",
        "muted": "#5C5C66", "track": "#E6E6EA", "red": "#E5484D"}

KINETIC_MODES = ["slam", "slide", "stagger"]
EXITS = ["fade", "slide", "shrink", "none"]


@lru_cache(maxsize=64)
def get_font(name: str, size: int, font_path: str = "") -> ImageFont.FreeTypeFont:
    path = font_path.strip() or str(FONT_DIR / FONTS.get(name, name))
    return ImageFont.truetype(path, max(1, int(size)))


def text_sprite(text: str, font: ImageFont.FreeTypeFont, fill: str, stroke: str = "#14141C",
                stroke_width: int = 0, shadow: bool = True, align: str = "center") -> Image.Image:
    """Render (multi-line) text to a tight RGBA sprite with optional outline and soft shadow."""
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    l, t, r, b = probe.multiline_textbbox((0, 0), text, font=font, stroke_width=stroke_width, align=align)
    l, t, r, b = math.floor(l), math.floor(t), math.ceil(r), math.ceil(b)
    pad = stroke_width + 4 + (int(font.size * 0.12) if shadow else 0)
    w, h = r - l + 2 * pad, b - t + 2 * pad
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if shadow:
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        off = max(2, font.size // 22)
        ImageDraw.Draw(sh).multiline_text((pad - l, pad - t + off), text, font=font, fill=(0, 0, 0, 120),
                                          stroke_width=stroke_width, stroke_fill=(0, 0, 0, 120), align=align)
        from PIL import ImageFilter
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(max(2, font.size // 25))))
    d.multiline_text((pad - l, pad - t), text, font=font, fill=hex_rgba(fill), align=align,
                     stroke_width=stroke_width, stroke_fill=hex_rgba(stroke))
    return img


def _lerp_hex(a: str, b: str, k: float) -> str:
    ca, cb = hex_rgba(a), hex_rgba(b)
    return "#%02X%02X%02X" % tuple(int(round(ca[i] + (cb[i] - ca[i]) * k)) for i in range(3))


def _env(t: float, start: float, end: Optional[float], fade_in: float, fade_out: float) -> float:
    if t < start or (end is not None and t > end):
        return 0.0
    a = min(1.0, (t - start) / fade_in) if fade_in > 0 else 1.0
    if end is not None and fade_out > 0:
        a = min(a, (end - t) / fade_out)
    return max(0.0, min(1.0, a))


# --------------------------------------------------------------------------- counter
def format_number(v: float, decimals: int = 0, thousands: bool = True, prefix: str = "",
                  suffix: str = "") -> str:
    s = f"{v:,.{decimals}f}" if thousands else f"{v:.{decimals}f}"
    return f"{prefix}{s}{suffix}"


def counter_value(t: float, start_value: float, end_value: float, count_start: float,
                  count_duration: float, easing: str) -> float:
    p = 1.0 if count_duration <= 0 else (t - count_start) / count_duration
    return start_value + (end_value - start_value) * ease(min(1.0, max(0.0, p)), easing)


def render_counter(frames: int, width: int, height: int, fps: float = 25.0, time_offset: float = 0.0, *,
                   start_value: float = 0, end_value: float = 42, decimals: int = 0, prefix: str = "",
                   suffix: str = "", thousands: bool = True, count_start: float = 0.0,
                   count_duration: float = 1.5, end_time: float = -1.0, easing: str = "ease_out_cubic",
                   x: float = 50, y: float = 35, font: str = "Archivo Black", font_size: int = 200,
                   font_path: str = "", color: str = "#FFFFFF", stroke_color: str = "#14141C",
                   stroke_width: int = 10, pop: bool = True, color_shift: bool = False,
                   end_color: str = "#E5484D") -> Iterable[Image.Image]:
    f = get_font(font, font_size, font_path)
    end = None if end_time < 0 else end_time
    for i in range(frames):
        t = i / fps + time_offset
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        alpha = _env(t, count_start, end, 0.15, 0.3)
        if alpha > 0:
            v = counter_value(t, start_value, end_value, count_start, count_duration, easing)
            p = 1.0 if count_duration <= 0 else min(1.0, max(0.0, (t - count_start) / count_duration))
            col = _lerp_hex(color, end_color, ease(max(0.0, (p - 0.6) / 0.4), "ease_in_out")) if color_shift else color
            scale = 0.6 + 0.4 * ease(min(1.0, (t - count_start) / 0.25), "ease_out_back")
            after = t - (count_start + count_duration)
            if pop and 0 <= after < 0.45:  # bounce when the count lands
                q = after / 0.45
                scale *= 1.0 + 0.28 * math.sin(math.pi * q) * (1.0 - q) ** 0.5
            spr = text_sprite(format_number(v, decimals, thousands, prefix, suffix), f, col, stroke_color, stroke_width)
            place(canvas, spr, x / 100 * width, y / 100 * height, scale, 0.0, alpha)
        yield canvas


# --------------------------------------------------------------------------- kinetic text
def _shake(t_since: float, strength: float, duration: float = 0.35, seed: int = 0) -> tuple[float, float, float]:
    if t_since < 0 or t_since > duration or strength <= 0:
        return 0.0, 0.0, 0.0
    rng = random.Random(seed * 1000 + int(t_since * 100))
    k = strength * (1.0 - t_since / duration) ** 2
    return rng.uniform(-1, 1) * k, rng.uniform(-1, 1) * k, rng.uniform(-1, 1) * k * 0.08


def render_kinetic_text(frames: int, width: int, height: int, fps: float = 25.0, time_offset: float = 0.0, *,
                        text: str = "3% USED", mode: str = "slam", start: float = 0.0, enter_duration: float = 0.3,
                        end_time: float = -1.0, exit: str = "fade", exit_duration: float = 0.3,
                        easing: str = "ease_out_back", x: float = 50, y: float = 35, font: str = "Archivo Black",
                        font_size: int = 180, font_path: str = "", color: str = "#FFFFFF",
                        stroke_color: str = "#14141C", stroke_width: int = 10, shake: bool = True,
                        shake_strength: float = 24.0, slam_scale: float = 2.0, stagger: float = 0.05,
                        from_dir: str = "left", seed: int = 0) -> Iterable[Image.Image]:
    if mode not in KINETIC_MODES:
        raise ValueError(f"mode must be one of {KINETIC_MODES}")
    f = get_font(font, font_size, font_path)
    whole = text_sprite(text, f, color, stroke_color, stroke_width)
    end = None if end_time < 0 else end_time
    # Per-letter layout for stagger (single line per '\n' row, centred).
    letters = []
    if mode == "stagger":
        lines = text.split("\n")
        lh = f.size * 1.15
        for li, line in enumerate(lines):
            lw = f.getlength(line)
            for ci, ch in enumerate(line):
                if ch.strip():
                    cx = -lw / 2 + f.getlength(line[:ci]) + f.getlength(ch) / 2
                    cy = (li - (len(lines) - 1) / 2) * lh
                    letters.append((ch, cx, cy, len(letters)))
        sprites = {ch: text_sprite(ch, f, color, stroke_color, stroke_width) for ch, *_ in letters}
    impact = start + enter_duration + (len(letters) * stagger if mode == "stagger" else 0.0)
    for i in range(frames):
        t = i / fps + time_offset
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        if t < start or (end is not None and t > end):
            yield canvas
            continue
        cx, cy = x / 100 * width, y / 100 * height
        scale, alpha, rot = 1.0, 1.0, 0.0
        if end is not None and exit != "none" and t > end - exit_duration:
            q = (t - (end - exit_duration)) / exit_duration
            if exit == "fade":
                alpha *= 1 - q
            elif exit == "slide":
                cx += width * ease(q, "ease_in") * 0.8
                alpha *= 1 - q * 0.5
            elif exit == "shrink":
                scale *= max(0.0, 1 - ease(q, "ease_in_back"))
        sx, sy, sr = _shake(t - impact, shake_strength if shake else 0.0, seed=seed)
        cx, cy, rot = cx + sx, cy + sy, rot + sr * 10
        p = min(1.0, (t - start) / enter_duration) if enter_duration > 0 else 1.0
        if mode == "slam":
            s = slam_scale + (1.0 - slam_scale) * ease(p, easing)
            place(canvas, whole, cx, cy, scale * s, rot, alpha * min(1.0, p * 4))
        elif mode == "slide":
            dx = {"left": -1, "right": 1}.get(from_dir, -1)
            off = dx * (width / 2 + whole.width / 2) * (1 - ease(p, easing if easing != "ease_out_back" else "ease_out_cubic"))
            place(canvas, whole, cx + off, cy, scale, rot, alpha)
        else:
            for ch, lx, ly, k in letters:
                pk = (t - start - k * stagger) / enter_duration if enter_duration > 0 else 1.0
                if pk <= 0:
                    continue
                s = max(0.0, ease(min(1.0, pk), "ease_out_back"))
                place(canvas, sprites[ch], cx + lx * scale, cy + ly * scale, s * scale, rot, alpha * min(1.0, pk * 3))
        yield canvas


# --------------------------------------------------------------------------- cost bars
DEFAULT_BARS = [
    {"label": "CPU used", "value": 3, "suffix": "%", "color": VERA["success"]},
    {"label": "Billed", "value": 100, "suffix": "%", "color": VERA["red"]},
]


def _rounded(d: ImageDraw.ImageDraw, box, r, fill):
    x0, y0, x1, y1 = box
    if x1 - x0 < 1:
        return
    d.rounded_rectangle((x0, y0, x1, y1), radius=min(r, (x1 - x0) / 2, (y1 - y0) / 2), fill=fill)


def render_cost_bars(frames: int, width: int, height: int, fps: float = 25.0, time_offset: float = 0.0, *,
                     bars: Any = None, max_value: float = 100.0, start: float = 0.0, fill_duration: float = 1.0,
                     stagger: float = 0.35, end_time: float = -1.0, easing: str = "ease_out_cubic",
                     x: float = 50, y: float = 36, panel_width: float = 86, bar_height: int = 64,
                     gap: int = 46, corner_radius: int = 32, panel: bool = True,
                     font: str = "Poppins ExtraBold", font_size: int = 54, font_path: str = "",
                     label_color: str = "#14141C", track_color: str = "#E6E6EA",
                     panel_color: str = "#FFFFFF") -> Iterable[Image.Image]:
    if bars is None or bars == "":
        bars = DEFAULT_BARS
    if isinstance(bars, str):
        bars = json.loads(bars)
    bars = list(bars)
    if not 1 <= len(bars) <= 3:
        raise ValueError("bars needs 1 to 3 entries")
    f = get_font(font, font_size, font_path)
    pw = int(panel_width / 100 * width)
    pad = int(font_size * 0.8)
    row_h = int(font_size * 1.25) + bar_height
    ph = pad * 2 + row_h * len(bars) + gap * (len(bars) - 1)
    end = None if end_time < 0 else end_time
    for i in range(frames):
        t = i / fps + time_offset
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        alpha = _env(t, start, end, 0.12, 0.3)
        if alpha <= 0:
            yield canvas
            continue
        card = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        d = ImageDraw.Draw(card)
        if panel:
            _rounded(d, (0, 0, pw - 1, ph - 1), corner_radius + 8, hex_rgba(panel_color))
        tw = pw - 2 * pad
        for k, bar in enumerate(bars):
            top = pad + k * (row_h + gap)
            bt = start + 0.2 + k * stagger
            p = ease(min(1.0, max(0.0, (t - bt) / fill_duration)), easing) if fill_duration > 0 else 1.0
            val = float(bar.get("value", 0))
            shown = val * p
            label = str(bar.get("label", ""))
            amount = bar.get("amount") or format_number(shown, int(bar.get("decimals", 0)), True,
                                                        str(bar.get("prefix", "")), str(bar.get("suffix", "")))
            col = bar.get("color", VERA["yellow"])
            d.text((pad, top), label, font=f, fill=hex_rgba(label_color))
            aw = f.getlength(amount)
            d.text((pad + tw - aw, top), amount, font=f, fill=hex_rgba(col if panel else label_color))
            by = top + int(font_size * 1.25)
            _rounded(d, (pad, by, pad + tw, by + bar_height), corner_radius, hex_rgba(track_color))
            fw = tw * max(0.0, min(1.0, shown / max_value)) if max_value else 0
            if fw > 0:
                _rounded(d, (pad, by, pad + max(fw, bar_height * 0.5 * (p > 0)), by + bar_height), corner_radius,
                         hex_rgba(col))
        pop = 0.85 + 0.15 * ease(min(1.0, (t - start) / 0.3), "ease_out_back")
        from .overlay import with_shadow
        spr = with_shadow(card, blur=18, offset=(0, 12), opacity=0.35) if panel else card
        place(canvas, spr, x / 100 * width, y / 100 * height, pop, 0.0, alpha)
        yield canvas
