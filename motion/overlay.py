"""Shared helpers for overlay nodes: PIL sprite drawing and IMAGE/MASK tensor conversion.

Overlays are rendered frame by frame on a transparent RGBA canvas with PIL, then returned as
ComfyUI tensors: IMAGE [B, H, W, 3] (straight colour) and MASK [B, H, W] (alpha, 1 = opaque).
"""

from __future__ import annotations

import math
from typing import Iterable, Optional

import numpy as np
import torch
from PIL import Image, ImageFilter


def hex_rgba(value: str, alpha: int = 255) -> tuple[int, int, int, int]:
    v = str(value).strip().lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    if len(v) == 6:
        return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16), alpha
    if len(v) == 8:
        return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16), int(v[6:8], 16)
    raise ValueError(f"Bad colour '{value}', use #RRGGBB")


def with_shadow(sprite: Image.Image, blur: int = 14, offset: tuple[int, int] = (0, 10),
                opacity: float = 0.45) -> Image.Image:
    """Return the sprite on a larger canvas with a soft drop shadow under it."""
    pad = blur * 3 + max(abs(offset[0]), abs(offset[1]))
    w, h = sprite.size
    out = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    a = sprite.getchannel("A").point(lambda v: int(v * opacity))
    shadow = Image.new("RGBA", sprite.size, (0, 0, 0, 255))
    shadow.putalpha(a)
    out.alpha_composite(shadow, (pad + offset[0], pad + offset[1]))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(sprite, (pad, pad))
    return out


def place(canvas: Image.Image, sprite: Image.Image, cx: float, cy: float, scale: float = 1.0,
          rotation: float = 0.0, alpha: float = 1.0) -> None:
    """Alpha-composite sprite onto canvas centred at (cx, cy) px, scaled, rotated (deg), faded."""
    if alpha <= 0.0 or scale <= 0.0:
        return
    w, h = sprite.size
    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    s = sprite if (nw, nh) == (w, h) else sprite.resize((nw, nh), Image.BICUBIC)
    if abs(rotation) > 0.01:
        s = s.rotate(rotation, resample=Image.BICUBIC, expand=True)
    if alpha < 1.0:
        s = s.copy()
        s.putalpha(s.getchannel("A").point(lambda v: int(v * alpha)))
    x = int(round(cx - s.width / 2))
    y = int(round(cy - s.height / 2))
    # Clip to canvas (alpha_composite needs the source inside the destination).
    sx0, sy0 = max(0, -x), max(0, -y)
    sx1, sy1 = min(s.width, canvas.width - x), min(s.height, canvas.height - y)
    if sx1 <= sx0 or sy1 <= sy0:
        return
    canvas.alpha_composite(s.crop((sx0, sy0, sx1, sy1)), (x + sx0, y + sy0))


def frames_to_tensors(frames: Iterable[Image.Image]) -> tuple[torch.Tensor, torch.Tensor]:
    """RGBA PIL frames -> (IMAGE [B,H,W,3], MASK [B,H,W]) float32 in 0..1."""
    rgb, alpha = [], []
    for f in frames:
        a = np.asarray(f.convert("RGBA"), dtype=np.uint8)
        rgb.append(torch.from_numpy(a[..., :3].copy()))
        alpha.append(torch.from_numpy(a[..., 3].copy()))
    img = torch.stack(rgb).float().div_(255.0)
    mask = torch.stack(alpha).float().div_(255.0)
    return img, mask


def composite_onto(base: torch.Tensor, overlay: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    """Composite overlay (straight alpha) over base IMAGE. Batches are matched by repeating
    the last frame of the shorter one; sizes must match."""
    n = max(base.shape[0], overlay.shape[0])
    def pad(t: torch.Tensor) -> torch.Tensor:
        if t.shape[0] >= n:
            return t[:n]
        return torch.cat([t, t[-1:].expand(n - t.shape[0], *t.shape[1:])], 0)
    b, o, m = pad(base), pad(overlay), pad(mask)
    if b.shape[1:3] != o.shape[1:3]:
        raise ValueError(f"Base frames {tuple(b.shape[1:3])} and overlay {tuple(o.shape[1:3])} differ in size")
    m = m.unsqueeze(-1).to(b.dtype)
    return b * (1.0 - m) + o.to(b.dtype) * m


def blank(h: int, w: int) -> tuple[torch.Tensor, torch.Tensor]:
    return torch.zeros((1, h, w, 3)), torch.zeros((1, h, w))


def ease_sin(t: float, period: float, phase: float = 0.0) -> float:
    return math.sin(2.0 * math.pi * (t / max(1e-6, period)) + phase)
