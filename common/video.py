"""Read a video file with ffmpeg: probe, frames, audio, one still (no extra Python packages)."""

from __future__ import annotations

import hashlib
import re
import subprocess
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from .ffmpeg import find_ffmpeg

_CREATE_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass
class VideoInfo:
    width: int
    height: int
    fps: float
    duration: float
    audio_rate: int = 0
    audio_channels: int = 0

    @property
    def has_audio(self) -> bool:
        return self.audio_rate > 0


def parse_probe(text: str) -> VideoInfo:
    """Parse the stream summary that `ffmpeg -i file` prints on stderr."""
    video = re.search(r"Stream #\S+.*?: Video: .*?(\d{2,5})x(\d{2,5})", text)
    if not video:
        raise ValueError("No video stream found")
    fps_m = re.search(r"Video: .*?(\d+(?:\.\d+)?) fps", text) or re.search(r"Video: .*?(\d+(?:\.\d+)?) tbr", text)
    dur_m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", text)
    audio = re.search(r"Stream #\S+.*?: Audio: .*?(\d+) Hz, ([^,\n]+)", text)
    duration = 0.0
    if dur_m:
        duration = int(dur_m.group(1)) * 3600 + int(dur_m.group(2)) * 60 + float(dur_m.group(3))
    rate, channels = 0, 0
    if audio:
        rate = int(audio.group(1))
        layout = audio.group(2).strip().lower()
        m = re.match(r"(\d+) channels", layout)
        channels = 1 if layout.startswith("mono") else int(m.group(1)) if m else 2
        channels = min(channels, 2)
    return VideoInfo(width=int(video.group(1)), height=int(video.group(2)),
                     fps=float(fps_m.group(1)) if fps_m else 25.0, duration=duration,
                     audio_rate=rate, audio_channels=channels)


def probe(path: str | Path, ffmpeg: Optional[str] = None) -> VideoInfo:
    exe = ffmpeg or find_ffmpeg()
    proc = subprocess.run([exe, "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                          errors="replace", creationflags=_CREATE_FLAGS)
    try:
        return parse_probe(proc.stderr)
    except ValueError as exc:
        raise ValueError(f"Cannot read video {path}: {exc}") from exc


def decode_frames(path: str | Path, info: VideoInfo, ffmpeg: Optional[str] = None, max_frames: int = 0):
    """uint8 array (N, H, W, 3)."""
    import numpy as np

    exe = ffmpeg or find_ffmpeg()
    cmd = [exe, "-v", "error", "-i", str(path)]
    if max_frames > 0:
        cmd += ["-frames:v", str(int(max_frames))]
    cmd += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.run(cmd, capture_output=True, creationflags=_CREATE_FLAGS)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg could not decode {path}: {proc.stderr.decode(errors='replace')[-400:]}")
    frame_bytes = info.width * info.height * 3
    count = len(proc.stdout) // frame_bytes
    if count == 0:
        raise RuntimeError(f"No frames decoded from {path}")
    return np.frombuffer(proc.stdout[: count * frame_bytes], dtype=np.uint8).reshape(
        count, info.height, info.width, 3)


def decode_audio(path: str | Path, info: VideoInfo, ffmpeg: Optional[str] = None,
                 max_seconds: float = 0.0):
    """float32 array (channels, samples), or None when the file has no audio."""
    import numpy as np

    if not info.has_audio:
        return None
    exe = ffmpeg or find_ffmpeg()
    channels = max(1, info.audio_channels)
    cmd = [exe, "-v", "error", "-i", str(path), "-vn"]
    if max_seconds > 0:
        cmd += ["-t", f"{max_seconds:.4f}"]
    cmd += ["-f", "f32le", "-acodec", "pcm_f32le", "-ac", str(channels), "-ar", str(info.audio_rate), "-"]
    proc = subprocess.run(cmd, capture_output=True, creationflags=_CREATE_FLAGS)
    if proc.returncode != 0 or not proc.stdout:
        return None
    samples = np.frombuffer(proc.stdout, dtype=np.float32)
    usable = (len(samples) // channels) * channels
    return samples[:usable].reshape(-1, channels).T.copy()


def still_jpeg(path: str | Path, seconds: float, cache_dir: str | Path, width: int = 540,
               ffmpeg: Optional[str] = None) -> Path:
    """A cached JPEG of the frame at `seconds` (for the editors)."""
    src = Path(path)
    stamp = src.stat().st_mtime_ns if src.exists() else 0
    key = hashlib.sha1(f"{src.resolve()}|{stamp}|{seconds:.3f}|{width}".encode()).hexdigest()[:20]
    out_dir = Path(cache_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"still_{key}.jpg"
    if out.is_file() and out.stat().st_size > 0:
        return out
    exe = ffmpeg or find_ffmpeg()
    cmd = [exe, "-v", "error", "-y", "-ss", f"{max(0.0, seconds):.3f}", "-i", str(src),
           "-frames:v", "1", "-vf", f"scale={int(width)}:-2", "-q:v", "4", str(out)]
    proc = subprocess.run(cmd, capture_output=True, creationflags=_CREATE_FLAGS)
    if proc.returncode != 0 or not out.is_file():
        raise RuntimeError(f"ffmpeg could not grab a frame: {proc.stderr.decode(errors='replace')[-300:]}")
    prune_cache(out_dir, max_files=1500, pattern="still_*.jpg")
    return out


# ---- editor helpers: cached probe, frame-exact stills, low-res strip ---------------

_PROBE_CACHE: dict[tuple[str, int], VideoInfo] = {}


def probe_cached(path: str | Path, ffmpeg: Optional[str] = None) -> VideoInfo:
    """probe() memoised on (path, mtime) so scrubbing does not re-run ffmpeg -i."""
    src = Path(path)
    key = (str(src.resolve()), src.stat().st_mtime_ns)
    info = _PROBE_CACHE.get(key)
    if info is None:
        info = probe(src, ffmpeg)
        if len(_PROBE_CACHE) > 256:
            _PROBE_CACHE.clear()
        _PROBE_CACHE[key] = info
    return info


def frame_time(info: VideoInfo, seconds: float) -> float:
    """Snap a time to the start of its frame, inside the clip (stable cache keys)."""
    fps = info.fps if info.fps > 0 else 25.0
    last = max(0.0, (info.duration or 0.0) - 1.0 / fps) if info.duration else float("inf")
    t = min(max(0.0, float(seconds or 0.0)), last)
    return round(t * fps) / fps


def clamp_width(width: Any, default: int = 360) -> int:
    try:
        value = int(float(width))
    except (TypeError, ValueError):
        value = default
    value = max(64, min(1080, value))
    return value - value % 2


class BytesLRU:
    """Small in-memory LRU of encoded images, bounded by total bytes."""

    def __init__(self, max_bytes: int = 48 * 1024 * 1024):
        self.max_bytes = max_bytes
        self.size = 0
        self._data: "OrderedDict[str, bytes]" = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Optional[bytes]:
        value = self._data.get(key)
        if value is None:
            self.misses += 1
            return None
        self._data.move_to_end(key)
        self.hits += 1
        return value

    def put(self, key: str, value: bytes) -> None:
        if key in self._data:
            self.size -= len(self._data.pop(key))
        self._data[key] = value
        self.size += len(value)
        while self.size > self.max_bytes and len(self._data) > 1:
            _, old = self._data.popitem(last=False)
            self.size -= len(old)

    def __len__(self) -> int:
        return len(self._data)


def prune_cache(cache_dir: str | Path, max_files: int = 1500, pattern: str = "*.jpg") -> int:
    """Delete the oldest cached images beyond max_files. Returns how many were removed."""
    folder = Path(cache_dir)
    try:
        files = sorted(folder.glob(pattern), key=lambda p: p.stat().st_mtime)
    except OSError:
        return 0
    extra = len(files) - max_files
    removed = 0
    for old in files[:max(0, extra)]:
        try:
            old.unlink()
            removed += 1
        except OSError:
            pass
    return removed


def strip_layout(info: VideoInfo, step: float = 0.5, width: int = 180, max_tiles: int = 120,
                 columns: int = 10) -> dict:
    """Tile grid for a low-res strip: one frame every `step` seconds."""
    duration = max(info.duration or 0.0, 1.0 / (info.fps or 25.0))
    step = max(0.1, float(step or 0.5))
    if duration / step + 1 > max_tiles:
        step = duration / (max_tiles - 1)
    count = int(duration / step) + 1
    cols = max(1, min(count, columns))
    rows = -(-count // cols)
    tile_w = clamp_width(width, 180)
    aspect = (info.height / info.width) if info.width else 16 / 9
    tile_h = max(2, int(round(tile_w * aspect / 2.0)) * 2)
    return {"step": step, "count": count, "cols": cols, "rows": rows, "tile_w": tile_w, "tile_h": tile_h,
            "times": [round(k * step, 4) for k in range(count)], "duration": info.duration, "fps": info.fps,
            "width": info.width, "height": info.height}


def strip_jpeg(path: str | Path, info: VideoInfo, cache_dir: str | Path, step: float = 0.5, width: int = 180,
               ffmpeg: Optional[str] = None) -> tuple[Path, dict]:
    """A cached sprite sheet (JPEG grid) of low-res frames, plus its layout."""
    src = Path(path)
    layout = strip_layout(info, step, width)
    key = hashlib.sha1(f"{src.resolve()}|{src.stat().st_mtime_ns}|{layout['step']:.4f}|{layout['tile_w']}"
                       .encode()).hexdigest()[:20]
    out_dir = Path(cache_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"strip_{key}.jpg"
    if not (out.is_file() and out.stat().st_size > 0):
        exe = ffmpeg or find_ffmpeg()
        vf = (f"fps=1/{layout['step']:.4f},scale={layout['tile_w']}:{layout['tile_h']},"
              f"tile={layout['cols']}x{layout['rows']}")
        cmd = [exe, "-v", "error", "-y", "-i", str(src), "-vf", vf, "-frames:v", "1", "-q:v", "5", str(out)]
        proc = subprocess.run(cmd, capture_output=True, creationflags=_CREATE_FLAGS)
        if proc.returncode != 0 or not out.is_file():
            raise RuntimeError(f"ffmpeg could not build the strip: {proc.stderr.decode(errors='replace')[-300:]}")
        prune_cache(out_dir, max_files=200, pattern="strip_*.jpg")
    return out, layout
