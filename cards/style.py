"""Card look shared by every card: Vera palette, Poppins, ink outline with a white rim and a hard
offset shadow. Designed at 1080 px canvas width; renderers take a `scale` factor."""

from __future__ import annotations

import math
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Optional

from PIL import Image, ImageChops, ImageDraw, ImageFont

from ..common.fonts import FONT_DIR

INK = (20, 20, 28, 255)
SURFACE = (255, 255, 255, 255)
WHITE = (255, 255, 255, 255)
YELLOW = (255, 205, 60, 255)
GREEN = (46, 170, 90, 255)
GREEN_SOFT = (232, 250, 238, 255)
RED = (226, 60, 60, 255)
RED_SOFT = (255, 236, 236, 255)
MUTED = (92, 92, 102, 255)
GREY_SOFT = (244, 244, 246, 255)
BUBBLE = (236, 236, 240, 255)
TRACK = (230, 230, 234, 255)
GREY_AVATAR = (210, 210, 216, 255)

PALETTE = {"ink": INK, "white": WHITE, "yellow": YELLOW, "green": GREEN, "red": RED, "muted": MUTED}

SS = 2          # supersampling for shapes
STROKE = 6      # ink outline
RIM = 3         # white rim outside the outline
SHADOW = 8      # hard offset shadow (right / bottom)
PAD = 8         # transparent margin around the face
RADIUS = 26

FONT_FILES = {"ExtraBold": "Poppins-ExtraBold.ttf", "Bold": "Poppins-Bold.ttf"}


# ---- colours -------------------------------------------------------------------

def parse_color(value, default=YELLOW) -> tuple[int, int, int, int]:
    """'#RRGGBB', 'RRGGBB', 'yellow' (palette name) or '' / 'auto' -> default."""
    text = str(value or "").strip().lower()
    if not text or text == "auto":
        return default
    if text in PALETTE:
        return PALETTE[text]
    m = re.fullmatch(r"#?([0-9a-f]{6})([0-9a-f]{2})?", text)
    if not m:
        raise ValueError(f"Colour '{value}' is not #RRGGBB or one of {sorted(PALETTE)}")
    raw = m.group(1)
    alpha = int(m.group(2), 16) if m.group(2) else 255
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16), alpha


def soft(color, amount=0.88):
    """A pale tint of a colour (backgrounds)."""
    return tuple(int(c + (255 - c) * amount) for c in color[:3]) + (255,)


def on_color(color) -> tuple:
    """Ink or white text, whichever reads better on `color`."""
    r, g, b = color[:3]
    return INK if (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.55 else WHITE


# ---- text ---------------------------------------------------------------------

@lru_cache(maxsize=256)
def font(weight: str, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / FONT_FILES[weight]), max(1, int(round(size))))


def text_w(text: str, size: float, weight: str = "ExtraBold") -> float:
    return font(weight, size).getlength(text)


def fit_size(text: str, weight: str, size: float, max_w: float, min_size: float = 14) -> float:
    while size > min_size and text_w(text, size, weight) > max_w:
        size -= 1
    return size


def wrap(text: str, weight: str, size: float, max_w: float, max_lines: int = 3,
         min_size: float = 18) -> tuple[list[str], float]:
    """Greedy word wrap; shrinks the size until it fits in max_lines."""
    words = str(text or "").split()
    if not words:
        return [], size
    while True:
        lines, cur = [], ""
        for w in words:
            trial = f"{cur} {w}".strip()
            if text_w(trial, size, weight) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
        widest = max(text_w(line, size, weight) for line in lines)
        if (len(lines) <= max_lines and widest <= max_w) or size <= min_size:
            return lines[:max_lines], size
        size -= 2


def draw_text(im: Image.Image, xy, text: str, size: float, fill=INK, weight: str = "ExtraBold",
              anchor: str = "mm") -> None:
    if text:
        ImageDraw.Draw(im).text(xy, str(text), font=font(weight, size), fill=fill, anchor=anchor)


# ---- shapes -------------------------------------------------------------------

def _rr(d, x, y, w, h, r, fill):
    d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=max(0, r), fill=fill)


def card_sprite(face_w: int, face_h: int, fill=SURFACE, radius: float = RADIUS, stroke: int = STROKE,
                rim: int = RIM, shadow: int = SHADOW, bands: Iterable[tuple] = (),
                outline=INK) -> Image.Image:
    """Card PNG with the face at (PAD, PAD). `bands` = (x0, y0, x1, y1, color) in face coordinates,
    painted inside the outline (header strips, side bars, split halves)."""
    face_w, face_h = int(round(face_w)), int(round(face_h))
    cw, ch = PAD + face_w + shadow + PAD, PAD + face_h + shadow + PAD
    im = Image.new("RGBA", (cw * SS, ch * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = SS
    if shadow:
        _rr(d, (PAD + shadow) * s, (PAD + shadow) * s, face_w * s, face_h * s, radius * s, INK)
    if rim:
        _rr(d, (PAD - rim) * s, (PAD - rim) * s, (face_w + 2 * rim) * s, (face_h + 2 * rim) * s,
            (radius + rim) * s, WHITE)
    _rr(d, PAD * s, PAD * s, face_w * s, face_h * s, radius * s, outline)
    inner_r = max(2, radius - stroke)
    ix, iy, iw, ih = PAD + stroke, PAD + stroke, face_w - 2 * stroke, face_h - 2 * stroke
    _rr(d, ix * s, iy * s, iw * s, ih * s, inner_r * s, fill)
    bands = list(bands)
    if bands:
        inner = Image.new("L", im.size, 0)
        _rr(ImageDraw.Draw(inner), ix * s, iy * s, iw * s, ih * s, inner_r * s, 255)
        for x0, y0, x1, y1, color in bands:
            rect = Image.new("L", im.size, 0)
            ImageDraw.Draw(rect).rectangle([(PAD + x0) * s, (PAD + y0) * s, (PAD + x1) * s - 1,
                                            (PAD + y1) * s - 1], fill=255)
            im.paste(tuple(color), (0, 0, im.width, im.height), ImageChops.multiply(rect, inner))
    return im.resize((cw, ch), Image.Resampling.BOX)


def paste_face(base: Image.Image, sprite: Image.Image, x: float, y: float) -> None:
    """Paste a card_sprite so its face's top-left lands at (x, y) of `base`."""
    base.alpha_composite(sprite, (int(round(x - PAD)), int(round(y - PAD))))


def pill(base: Image.Image, x, y, w, h, fill=YELLOW, radius=None, stroke=4, rim=2, shadow=0, outline=INK):
    sprite = card_sprite(w, h, fill=fill, radius=h / 2 if radius is None else radius, stroke=stroke, rim=rim,
                         shadow=shadow, outline=outline)
    paste_face(base, sprite, x, y)


def checkbox(im: Image.Image, cx, cy, size, on: bool, color=GREEN, pop: float = 1.0) -> None:
    r = size / 2
    pill(im, cx - r, cy - r, size, size, fill=color if on else WHITE, radius=12, stroke=4, rim=2)
    if on and pop > 0:
        s = size * 0.22 * min(1.2, pop)
        ImageDraw.Draw(im).line([(cx - s * 1.1, cy + s * 0.1), (cx - s * 0.2, cy + s * 1.05),
                                 (cx + s * 1.25, cy - s * 0.95)], fill=on_color(color), width=6, joint="curve")


def warning_sign(im: Image.Image, cx, cy, size, fill=YELLOW, mark: str = "!") -> None:
    h, w = size, size * 1.12
    pts = [(cx, cy - h * 0.52), (cx + w * 0.52, cy + h * 0.46), (cx - w * 0.52, cy + h * 0.46)]
    d = ImageDraw.Draw(im)
    d.polygon(pts, fill=fill)
    d.line(pts + [pts[0]], fill=INK, width=5, joint="curve")
    draw_text(im, (cx, cy + size * 0.11), mark, size * 0.6, INK)


def info_dot(im: Image.Image, cx, cy, size, fill=YELLOW, mark: str = "i") -> None:
    r = size / 2
    d = ImageDraw.Draw(im)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill, outline=INK, width=5)
    draw_text(im, (cx, cy + 1), mark, size * 0.55, on_color(fill))


def clock_face(im: Image.Image, cx, cy, radius, minutes_of_day: float) -> None:
    d = ImageDraw.Draw(im)
    d.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=INK, width=5)
    m = minutes_of_day % 720

    def hand(deg, length, width):
        a = math.radians(-90 + deg)
        d.line([(cx, cy), (cx + length * math.cos(a), cy + length * math.sin(a))], fill=INK, width=width)

    hand((minutes_of_day % 60) * 6, radius * 0.62, 4)
    hand(m / 2, radius * 0.42, 5)
    d.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill=INK)


def dashed_line(im: Image.Image, x0, x1, y, dash=8, gap=6, width=2, fill=INK) -> None:
    d = ImageDraw.Draw(im)
    x = x0
    while x < x1:
        d.line([(x, y), (min(x + dash, x1), y)], fill=fill, width=width)
        x += dash + gap


def dotted_leader(im: Image.Image, x0, x1, y, fill=MUTED, step=9) -> None:
    d = ImageDraw.Draw(im)
    x = x0
    while x < x1:
        d.ellipse((x - 1.4, y - 1.4, x + 1.4, y + 1.4), fill=fill)
        x += step


def stamp(text: str, color=RED, angle: float = -18, size: float = 30) -> Image.Image:
    fw = int(text_w(text, size) + 60)
    fh = int(size * 2.6)
    im = card_sprite(fw, fh, fill=soft(color, 0.9), radius=14, stroke=5, rim=0, shadow=0, outline=color)
    draw_text(im, (PAD + fw / 2, PAD + fh / 2 - 1), text, size, color)
    return im.rotate(-angle, expand=True, resample=Image.Resampling.BICUBIC)


def trim(im: Image.Image, margin: int = 0) -> Image.Image:
    box = im.getchannel("A").getbbox()
    if not box:
        return im
    x0, y0, x1, y1 = box
    return im.crop((max(0, x0 - margin), max(0, y0 - margin), min(im.width, x1 + margin),
                    min(im.height, y1 + margin)))


def scaled(im: Image.Image, factor: float) -> Image.Image:
    if abs(factor - 1.0) < 1e-3:
        return im
    w = max(1, int(round(im.width * factor)))
    h = max(1, int(round(im.height * factor)))
    return im.resize((w, h), Image.Resampling.LANCZOS)


# ---- icons (Font Awesome plates from the icon folders, or emoji) ---------------------

_EMOJI_FONTS = [
    r"C:\Windows\Fonts\seguiemj.ttf",
    "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf",
    "/usr/share/fonts/noto/NotoColorEmoji.ttf",
    "/System/Library/Fonts/Apple Color Emoji.ttc",
]


def icon_search_dirs() -> list[str]:
    dirs: list[str] = []
    try:
        from ..common.config import load_config

        dirs += [str(p) for p in load_config().icon_dirs]
    except Exception:
        pass
    extra = os.environ.get("SHORTSKIT_ICON_DIRS", "")
    dirs += [d for d in extra.split(os.pathsep) if d.strip()]
    dirs.append(str(Path(__file__).resolve().parent.parent / "icons"))
    return list(dict.fromkeys(dirs))


def _is_emoji(text: str) -> bool:
    return bool(text) and any(ord(ch) > 0x2000 for ch in text)


def _emoji(text: str, size: int) -> Optional[Image.Image]:
    for path in _EMOJI_FONTS:
        if not Path(path).is_file():
            continue
        for fsize in (size, 109, 136):  # bitmap emoji fonts only load at fixed sizes
            try:
                f = ImageFont.truetype(path, fsize)
            except OSError:
                continue
            im = Image.new("RGBA", (fsize * 2, fsize * 2), (0, 0, 0, 0))
            ImageDraw.Draw(im).text((fsize, fsize), text, font=f, embedded_color=True, anchor="mm")
            im = trim(im)
            if im.getbbox():
                ratio = size / max(im.width, im.height)
                return im.resize((max(1, int(im.width * ratio)), max(1, int(im.height * ratio))),
                                 Image.Resampling.LANCZOS)
    return None


def load_icon(spec: str, size: int, dirs: Optional[list[str]] = None,
              warnings: Optional[list] = None) -> Optional[Image.Image]:
    """'fa-server-plate' (file in the icon folders), 'emoji:🔥' or a bare emoji. None if empty/missing."""
    name = str(spec or "").strip()
    if not name:
        return None
    if name.startswith("emoji:") or _is_emoji(name):
        im = _emoji(name.removeprefix("emoji:").strip(), size)
        if im is None and warnings is not None:
            warnings.append(f"No colour emoji font found for '{name}'; icon skipped.")
        return im
    from ..motion.icons import resolve_icon

    try:
        path = resolve_icon(name, dirs if dirs is not None else icon_search_dirs())
    except FileNotFoundError:
        if warnings is not None:
            warnings.append(f"Icon '{name}' not found in the icon folders; icon skipped.")
        return None
    im = Image.open(path).convert("RGBA")
    ratio = size / max(im.width, im.height)
    return im.resize((max(1, int(im.width * ratio)), max(1, int(im.height * ratio))), Image.Resampling.LANCZOS)


def paste_center(base: Image.Image, im: Optional[Image.Image], cx, cy, alpha: float = 1.0) -> None:
    if im is None:
        return
    if alpha < 1.0:
        im = im.copy()
        im.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
    base.alpha_composite(im, (int(round(cx - im.width / 2)), int(round(cy - im.height / 2))))
