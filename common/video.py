"""Read a video file with ffmpeg: probe, frames, audio, one still (no extra Python packages)."""

from __future__ import annotations

import hashlib
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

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
    return out
