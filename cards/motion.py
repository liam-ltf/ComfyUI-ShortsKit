"""Card animation: an in/out envelope (same formulas as Animated Icons, idle off) around a sprite that
changes with time (lines appearing, ticks, a running clock...)."""

from __future__ import annotations

from typing import Callable, Hashable, Iterable

from PIL import Image

from ..motion.easing import ease
from ..motion.icons import IconItem, item_state
from ..motion.overlay import place
from .style import scaled

DESIGN_WIDTH = 1080.0
FADE = 0.22  # seconds for a line / bubble to fade in


def ramp(t: float, t0: float, dur: float = FADE, kind: str = "ease_out_cubic") -> float:
    """0 before t0, eased 0..1 over dur, then 1."""
    if t <= t0:
        return 0.0
    if dur <= 0 or t >= t0 + dur:
        return 1.0
    return ease((t - t0) / dur, kind)


def q(value: float) -> float:
    """Quantise a state value so the sprite cache can reuse renders."""
    return round(float(value), 2)


SpriteFn = Callable[[float], tuple[Hashable, Callable[[], Image.Image]]]


def card_frames(n: int, w: int, h: int, fps: float, time_offset: float, sprite_at: SpriteFn, start: float,
                end: float, x: float, y: float, scale: float, anim_in: str, anim_out: str,
                in_dur: float = 0.35, out_dur: float = 0.3) -> Iterable[Image.Image]:
    """Yield RGBA frames with the card placed at (x %, y %) of the canvas."""
    k = w / DESIGN_WIDTH * float(scale)
    cache: dict = {}
    for f in range(n):
        t = f / fps + time_offset
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        it = IconItem(icon="card", start=start, end=end, x=x, y=y, size=int(160 * w / DESIGN_WIDTH),
                      anim_in=anim_in, anim_idle="none", anim_out=anim_out, in_dur=in_dur, out_dur=out_dur,
                      from_dir="bottom", to_dir="right")
        st = item_state(it, t, w, h)
        if st is not None:
            key, make = sprite_at(t)
            if key not in cache:
                if len(cache) > 96:
                    cache.clear()
                cache[key] = scaled(make(), k)
            place(canvas, cache[key], st["cx"], st["cy"], st["scale"], st["rotation"], st["alpha"])
        yield canvas
