"""Easing functions mapping t in [0, 1] to [0, 1]."""

from __future__ import annotations

EASINGS = ["linear", "ease_in", "ease_out", "ease_in_out"]
# Easings offered by the overlay nodes (counter, kinetic text, cost bar, icons).
MOTION_EASINGS = ["linear", "ease_out_cubic", "ease_out_back", "ease_in_out"]


def ease(t: float, kind: str = "linear") -> float:
    t = min(1.0, max(0.0, float(t)))
    if kind == "linear":
        return t
    if kind == "ease_in":  # cubic
        return t * t * t
    if kind == "ease_out":  # cubic
        return 1.0 - (1.0 - t) ** 3
    if kind == "ease_in_out":  # smoothstep-like cubic
        return 4.0 * t * t * t if t < 0.5 else 1.0 - (-2.0 * t + 2.0) ** 3 / 2.0
    if kind == "ease_out_cubic":
        return 1.0 - (1.0 - t) ** 3
    if kind == "ease_out_back":  # overshoots ~10 % then settles
        c1 = 1.70158
        c3 = c1 + 1.0
        return 1.0 + c3 * (t - 1.0) ** 3 + c1 * (t - 1.0) ** 2
    if kind == "ease_in_back":  # pulls back a little before leaving
        c1 = 1.70158
        return (c1 + 1.0) * t ** 3 - c1 * t ** 2
    if kind == "ease_out_bounce":
        n1, d1 = 7.5625, 2.75
        if t < 1 / d1:
            return n1 * t * t
        if t < 2 / d1:
            t -= 1.5 / d1
            return n1 * t * t + 0.75
        if t < 2.5 / d1:
            t -= 2.25 / d1
            return n1 * t * t + 0.9375
        t -= 2.625 / d1
        return n1 * t * t + 0.984375
    raise ValueError(f"Unknown easing '{kind}'. Use one of {EASINGS}.")
