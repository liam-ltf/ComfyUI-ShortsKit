"""Animated icons: PNG icons that pop, slide or drop in, keep moving while on screen
(float, bob, wiggle, pulse, orbit) and leave (fade, shrink, slide), optionally timed on
spoken keywords from a words.json.

Timeline = JSON list of items, e.g.
  {"icon": "fa-server-plate", "word": "nodes", "x": 50, "y": 28, "size": 180,
   "in": "pop", "idle": "bob", "out": "shrink", "end_word": "42", "count": 3, "spacing": 25}
See README for every key.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence

from PIL import Image

from .easing import ease
from .overlay import place, with_shadow
from .words import load_words, lookup_word

IN_ANIMS = ["pop", "slide", "drop", "fade", "none"]
IDLE_ANIMS = ["none", "float", "bob", "wiggle", "pulse", "orbit"]
OUT_ANIMS = ["fade", "shrink", "slide", "none"]
DIRECTIONS = {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}


@dataclass
class IconItem:
    icon: str
    start: float
    end: float
    x: float = 50.0          # centre, % of width
    y: float = 30.0          # centre, % of height
    size: int = 180          # icon width in px
    anim_in: str = "pop"
    anim_idle: str = "float"
    anim_out: str = "fade"
    in_dur: float = 0.35
    out_dur: float = 0.3
    from_dir: str = "left"
    to_dir: str = "right"
    idle_amp: float = 1.0
    rotation: float = 0.0
    phase: float = 0.0
    extra: dict = field(default_factory=dict)
    src: int = -1            # index of the timeline entry this item comes from
    dx: float = 0.0          # x offset (%) of this copy from the entry's x (count rows)


def _time(spec: dict, key_time: str, key_word: str, words: list[dict],
          warnings: Optional[list] = None) -> Optional[float]:
    """Seconds from an explicit time key, or from a keyword (its start + offset).

    A keyword may carry an occurrence ("billed#2"); a missing word falls back to
    the closest spoken word and adds a warning.
    """
    if spec.get(key_time) is not None:
        return float(spec[key_time])
    if spec.get(key_word):
        is_start = key_word == "word"
        nth = spec.get("nth" if is_start else "end_nth")
        hit = lookup_word(words, str(spec[key_word]), int(nth) if nth else None)
        if hit.warning and warnings is not None:
            warnings.append(hit.warning)
        offset = float(spec.get("offset", -0.08) if is_start else spec.get("end_offset", 0.0))
        return hit.start + offset
    return None


def parse_timeline(timeline: Any, words_source: Any = None, clip_end: Optional[float] = None,
                   warnings: Optional[list] = None) -> list[IconItem]:
    """Parse the JSON timeline into IconItems; 'count' expands into a staggered row."""
    if isinstance(timeline, str) and not timeline.strip():
        return []
    data = json.loads(timeline) if isinstance(timeline, str) else timeline
    if isinstance(data, dict):
        data = data.get("items", [])
    words = load_words(words_source) if words_source else []
    items: list[IconItem] = []
    for idx, spec in enumerate(data or []):
        if "icon" not in spec:
            raise ValueError(f"Timeline item {idx} has no 'icon'")
        start = _time(spec, "start", "word", words, warnings)
        if start is None:
            raise ValueError(f"Item {idx} ({spec['icon']}) needs 'start' (seconds) or 'word'")
        end = _time(spec, "end", "end_word", words, warnings)
        if end is None and spec.get("duration") is not None:
            end = start + float(spec["duration"])
        if end is None:
            end = clip_end if clip_end is not None else start + 2.0
        count = max(1, int(spec.get("count", 1)))
        spacing = float(spec.get("spacing", 22.0))
        stagger = float(spec.get("stagger", 0.12))
        for k in range(count):
            dx = (k - (count - 1) / 2.0) * spacing
            anim_in = spec.get("in", "pop")
            anim_idle = spec.get("idle", "float")
            anim_out = spec.get("out", "fade")
            for name, val, allowed in (("in", anim_in, IN_ANIMS), ("idle", anim_idle, IDLE_ANIMS),
                                       ("out", anim_out, OUT_ANIMS)):
                if val not in allowed:
                    raise ValueError(f"Item {idx}: '{name}' must be one of {allowed}, got '{val}'")
            items.append(IconItem(
                icon=spec["icon"], start=start + k * stagger, end=end,
                x=float(spec.get("x", 50.0)) + dx, y=float(spec.get("y", 30.0)),
                size=int(spec.get("size", 180)), anim_in=anim_in, anim_idle=anim_idle,
                anim_out=anim_out, in_dur=float(spec.get("in_dur", 0.35)),
                out_dur=float(spec.get("out_dur", 0.3)), from_dir=spec.get("from", "left"),
                to_dir=spec.get("to", spec.get("from", "left") if anim_out == "slide" else "right"),
                idle_amp=float(spec.get("idle_amp", 1.0)), rotation=float(spec.get("rotation", 0.0)),
                phase=float(spec.get("phase", (len(items)) * 1.3)), extra=spec, src=idx, dx=dx))
    items.sort(key=lambda it: it.start)
    return items


def resolve_icon(name: str, icon_dirs: Sequence[str]) -> Path:
    p = Path(name)
    if p.is_absolute() and p.exists():
        return p
    cands = [name] if p.suffix else [name + ".png", name]
    for d in icon_dirs:
        for c in cands:
            q = Path(d) / c
            if q.exists():
                return q
    raise FileNotFoundError(f"Icon '{name}' not found in {list(icon_dirs)}")


class SpriteCache:
    def __init__(self, icon_dirs: Sequence[str], shadow: bool = True,
                 extra: Optional[dict[str, Image.Image]] = None):
        """extra: named RGBA sprites (cards: 'card:1'...) used instead of icon files, never shadowed
        (cards carry their own hard shadow)."""
        self.icon_dirs, self.shadow, self._c = list(icon_dirs), shadow, {}
        self.extra = dict(extra or {})

    def get(self, name: str, size: int) -> tuple[Image.Image, float]:
        """Sprite (with shadow padding) and the ratio sprite_width / icon_width."""
        key = (name, size)
        if key not in self._c and name in self.extra:
            im = self.extra[name].convert("RGBA")
            h = max(1, round(im.height * size / im.width))
            self._c[key] = im if im.width == size else im.resize((size, h), Image.LANCZOS)
        if key not in self._c:
            im = Image.open(resolve_icon(name, self.icon_dirs)).convert("RGBA")
            h = max(1, round(im.height * size / im.width))
            im = im.resize((size, h), Image.LANCZOS)
            if self.shadow:
                im = with_shadow(im, blur=max(4, size // 14), offset=(0, max(3, size // 18)))
            self._c[key] = im
        return self._c[key], 1.0


# Every number used by item_state. The editor preview fetches this table (/shortskit/anim_spec)
# and runs the same formulas in JS (web/js/shortskit_anim.js), so the preview matches the render.
ANIM_PARAMS: dict[str, Any] = {
    "ramp_easing": "ease_in_out",
    "in": {
        "pop": {"scale_easing": "ease_out_back", "alpha_rate": 3.0},
        "slide": {"easing": "ease_out_cubic", "distance": 2.5},
        "drop": {"easing": "ease_out_bounce"},
        "fade": {},
        "none": {},
    },
    "idle": {
        "none": {},
        "float": {"y_amp": 0.010, "y_period": 2.6, "x_amp": 0.006, "x_period": 3.7,
                  "rot_amp": 2.0, "rot_period": 3.1},
        "bob": {"amp": 0.014, "half_period": 0.55},
        "wiggle": {"rot_amp": 7.0, "period": 0.42},
        "pulse": {"amp": 0.07, "period": 0.8},
        "orbit": {"x_amp": 0.025, "y_amp": 0.012, "period": 3.0},
    },
    "out": {
        "fade": {},
        "shrink": {"easing": "ease_in_back"},
        "slide": {"distance": 3.0, "power": 3.0},
        "none": {},
    },
    "directions": {k: list(v) for k, v in DIRECTIONS.items()},
}


def item_state(it: IconItem, t: float, w: int, h: int) -> Optional[dict]:
    """Position/scale/rotation/alpha of an item at time t (s), or None when off screen."""
    if t < it.start or t > it.end:
        return None
    P = ANIM_PARAMS
    u, r = t - it.start, it.end - t
    cx, cy = it.x / 100.0 * w, it.y / 100.0 * h
    scale, rot, alpha = 1.0, it.rotation, 1.0
    pi = min(1.0, u / it.in_dur) if it.in_dur > 0 else 1.0
    q = P["in"].get(it.anim_in, {})
    if it.anim_in == "pop":
        scale *= max(0.0, ease(pi, q["scale_easing"]))
        alpha *= min(1.0, pi * q["alpha_rate"])
    elif it.anim_in == "slide":
        dx, dy = DIRECTIONS.get(it.from_dir, (-1, 0))
        dist = it.size * q["distance"]
        k = 1.0 - ease(pi, q["easing"])
        cx += dx * dist * k
        cy += dy * dist * k
        alpha *= pi
    elif it.anim_in == "drop":
        cy -= (cy + it.size) * (1.0 - ease(pi, q["easing"]))
    elif it.anim_in == "fade":
        alpha *= pi
    # Idle motion ramps in with the entrance so nothing jumps.
    a, ph, ramp = it.idle_amp, it.phase, ease(pi, P["ramp_easing"])
    q = P["idle"].get(it.anim_idle, {})
    if it.anim_idle == "float":
        cy += ramp * a * q["y_amp"] * h * math.sin(2 * math.pi * u / q["y_period"] + ph)
        cx += ramp * a * q["x_amp"] * w * math.sin(2 * math.pi * u / q["x_period"] + ph)
        rot += ramp * a * q["rot_amp"] * math.sin(2 * math.pi * u / q["rot_period"] + ph)
    elif it.anim_idle == "bob":
        cy -= ramp * a * q["amp"] * h * abs(math.sin(math.pi * u / q["half_period"] + ph))
    elif it.anim_idle == "wiggle":
        rot += ramp * a * q["rot_amp"] * math.sin(2 * math.pi * u / q["period"] + ph)
    elif it.anim_idle == "pulse":
        scale *= 1.0 + ramp * a * q["amp"] * math.sin(2 * math.pi * u / q["period"] + ph)
    elif it.anim_idle == "orbit":
        cx += ramp * a * q["x_amp"] * w * math.cos(2 * math.pi * u / q["period"] + ph)
        cy += ramp * a * q["y_amp"] * h * math.sin(2 * math.pi * u / q["period"] + ph)
    if it.out_dur > 0 and r < it.out_dur and it.anim_out != "none":
        po = 1.0 - r / it.out_dur
        q = P["out"].get(it.anim_out, {})
        if it.anim_out == "fade":
            alpha *= 1.0 - po
        elif it.anim_out == "shrink":
            scale *= max(0.0, 1.0 - ease(po, q["easing"]))
        elif it.anim_out == "slide":
            dx, dy = DIRECTIONS.get(it.to_dir, (1, 0))
            k = po ** q["power"]
            cx += dx * it.size * q["distance"] * k
            cy += dy * it.size * q["distance"] * k
            alpha *= 1.0 - po
    return {"cx": cx, "cy": cy, "scale": scale, "rotation": rot, "alpha": max(0.0, min(1.0, alpha))}


def item_to_dict(it: IconItem) -> dict:
    """JSON-friendly resolved item for the editor preview."""
    return {"icon": it.icon, "start": it.start, "end": it.end, "x": it.x, "y": it.y, "size": it.size,
            "in": it.anim_in, "idle": it.anim_idle, "out": it.anim_out, "in_dur": it.in_dur,
            "out_dur": it.out_dur, "from": it.from_dir, "to": it.to_dir, "idle_amp": it.idle_amp,
            "rotation": it.rotation, "phase": it.phase, "src": it.src, "dx": it.dx}


def render_icons(items: list[IconItem], frames: int, width: int, height: int, fps: float = 25.0,
                 time_offset: float = 0.0, icon_dirs: Sequence[str] = (), shadow: bool = True,
                 extra: Optional[dict[str, Image.Image]] = None) -> Iterable[Image.Image]:
    """Yield one transparent RGBA frame per video frame. extra = named sprites such as cards."""
    cache = SpriteCache(icon_dirs, shadow, extra)
    for f in range(frames):
        t = f / fps + time_offset
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        for it in items:
            st = item_state(it, t, width, height)
            if st is None:
                continue
            sprite, _ = cache.get(it.icon, it.size)
            place(canvas, sprite, st["cx"], st["cy"], st["scale"], st["rotation"], st["alpha"])
        yield canvas


def auto_frames(items: list[IconItem], fps: float, time_offset: float = 0.0) -> int:
    end = max((it.end for it in items), default=1.0)
    return max(1, int(math.ceil((end - time_offset) * fps)))
