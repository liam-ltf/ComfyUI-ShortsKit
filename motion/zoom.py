"""Per-frame zoom (Ken Burns push-in plus an optional punch-in) on ComfyUI IMAGE batches.

ComfyUI IMAGE tensors are float32 [B, H, W, C] in 0..1. Every frame is resampled with
torch grid_sample, so zoom changes are sub-pixel smooth (no stepping or jitter).
"""

from __future__ import annotations

from typing import Optional, Sequence

import torch
import torch.nn.functional as F

from .easing import ease

INTERPOLATIONS = ["bicubic", "bilinear"]


def punch_multiplier(i: int, punch_frame: int, punch_zoom: float,
                     attack: int, release: int) -> float:
    """Extra zoom factor at frame i for a punch-in.

    The punch starts rising at punch_frame, peaks (= punch_zoom) at punch_frame + attack
    (cubic ease-out, snappy), then eases back to 1.0 over `release` frames (smooth ease-in-out).
    punch_frame < 0 disables it.
    """
    if punch_frame < 0 or punch_zoom == 1.0:
        return 1.0
    attack = max(0, int(attack))
    release = max(0, int(release))
    peak = punch_frame + attack
    if i < punch_frame:
        return 1.0
    if i < peak:
        k = ease((i - punch_frame) / attack, "ease_out")
    elif i == peak:
        k = 1.0
    elif release > 0 and i < peak + release:
        k = 1.0 - ease((i - peak) / release, "ease_in_out")
    else:
        return 1.0
    return 1.0 + (punch_zoom - 1.0) * k


def zoom_curve(frames: int, zoom_start: float = 1.0, zoom_end: float = 1.08,
               easing: str = "linear", punch_frame: int = -1, punch_zoom: float = 1.25,
               punch_attack_frames: int = 3, punch_release_frames: int = 8) -> list[float]:
    """Zoom factor for every frame (1.0 = untouched, 1.25 = 25 % closer)."""
    out = []
    for i in range(frames):
        t = i / (frames - 1) if frames > 1 else 0.0
        base = zoom_start + (zoom_end - zoom_start) * ease(t, easing)
        out.append(base * punch_multiplier(i, punch_frame, punch_zoom,
                                           punch_attack_frames, punch_release_frames))
    return out


def _theta(zooms: torch.Tensor, cx: float, cy: float) -> torch.Tensor:
    """Affine matrices (N, 2, 3) mapping output coords to the zoomed source window."""
    s = 1.0 / zooms.clamp(min=1.0)
    # Focus point in [-1, 1]; clamp so the window never leaves the frame.
    fx = torch.full_like(s, cx * 2.0 - 1.0)
    fy = torch.full_like(s, cy * 2.0 - 1.0)
    lim = 1.0 - s
    tx = torch.maximum(torch.minimum(fx, lim), -lim)
    ty = torch.maximum(torch.minimum(fy, lim), -lim)
    zero = torch.zeros_like(s)
    return torch.stack([torch.stack([s, zero, tx], 1), torch.stack([zero, s, ty], 1)], 1)


def apply_zoom(images: torch.Tensor, zooms: Sequence[float], center_x: float = 0.5,
               center_y: float = 0.5, interpolation: str = "bicubic", chunk_size: int = 16,
               device: Optional[torch.device] = None) -> torch.Tensor:
    """Zoom each frame of images [B, H, W, C] by zooms[i] around (center_x, center_y).

    Frames are processed `chunk_size` at a time on `device` (default: the images' device)
    and written into a CPU-side output of the same shape, to keep VRAM use bounded.
    """
    if images.ndim != 4:
        raise ValueError(f"Expected an IMAGE batch [B, H, W, C], got shape {tuple(images.shape)}")
    b, h, w, c = images.shape
    if len(zooms) != b:
        raise ValueError(f"Got {len(zooms)} zoom values for {b} frames")
    if interpolation not in INTERPOLATIONS:
        raise ValueError(f"interpolation must be one of {INTERPOLATIONS}")
    device = device or images.device
    chunk_size = max(1, int(chunk_size))
    out = torch.empty_like(images)
    z_all = torch.tensor([float(z) for z in zooms], dtype=torch.float32)
    for start in range(0, b, chunk_size):
        end = min(b, start + chunk_size)
        z = z_all[start:end]
        if torch.all(z <= 1.0):  # exact identity, skip resampling
            out[start:end] = images[start:end]
            continue
        x = images[start:end].to(device=device, dtype=torch.float32).permute(0, 3, 1, 2)
        theta = _theta(z, center_x, center_y).to(device)
        grid = F.affine_grid(theta, list(x.shape), align_corners=False)
        y = F.grid_sample(x, grid, mode=interpolation, padding_mode="border", align_corners=False)
        # Frames with zoom 1.0 inside a mixed chunk stay bit-exact.
        same = (z <= 1.0).to(device)
        if same.any():
            y[same] = x[same]
        out[start:end] = y.clamp_(0.0, 1.0).permute(0, 2, 3, 1).to(out.device, out.dtype)
    return out
