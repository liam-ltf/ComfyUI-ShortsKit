"""Burn an ASS file onto a video with ffmpeg (re-encode video, copy audio)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def find_ffmpeg(explicit: str | None = None) -> str:
    if explicit:
        path = Path(explicit).expanduser()
        if path.is_file():
            return str(path)
        found = shutil.which(explicit)
        if found:
            return found
        raise FileNotFoundError(f"ffmpeg not found: {explicit}")
    env = os.environ.get("ASS_SUBTITLES_FFMPEG") or os.environ.get("FFMPEG_PATH")
    if env:
        return find_ffmpeg(env)
    found = shutil.which("ffmpeg")
    if not found:
        raise FileNotFoundError(
            "ffmpeg was not found on PATH. Install ffmpeg or pass ffmpeg_path."
        )
    return found


def escape_filter_path(path: str | Path) -> str:
    """Escape a path for use as a value in an ffmpeg filtergraph.

    ffmpeg's filter parser treats `:`, `'`, `\\`, `[`, `]`, and `,` as special.
    Using forward slashes works on Windows as well.
    """
    text = str(Path(path).resolve()).replace("\\", "/")
    text = text.replace("\\", "\\\\").replace("'", r"\'").replace(":", r"\:")
    text = text.replace("[", r"\[").replace("]", r"\]").replace(",", r"\,")
    return text


def burn_ass(
    video: str | Path,
    ass: str | Path,
    out: str | Path,
    *,
    ffmpeg: str | None = None,
    crf: int = 18,
    preset: str = "veryfast",
    fontsdir: str | Path | None = None,
    extra_vf: str | None = None,
) -> Path:
    """Overlay `ass` onto `video` and write `out`. Audio is copied."""
    video = Path(video)
    ass = Path(ass)
    out = Path(out)
    if not video.is_file():
        raise FileNotFoundError(f"Video not found: {video}")
    if not ass.is_file():
        raise FileNotFoundError(f"ASS file not found: {ass}")
    out.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg_bin = find_ffmpeg(ffmpeg)
    filter_value = escape_filter_path(ass)
    vf = f"ass={filter_value}"
    if fontsdir:
        vf += f":fontsdir={escape_filter_path(fontsdir)}"
    if extra_vf:
        vf = f"{extra_vf},{vf}"

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(video),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-crf",
        str(int(crf)),
        "-preset",
        preset,
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        "-movflags",
        "+faststart",
        str(out),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        tail = (result.stderr or result.stdout or "").strip().splitlines()
        detail = "\n".join(tail[-20:])
        raise RuntimeError(f"ffmpeg failed (exit {result.returncode}):\n{detail}")
    return out


def extract_frame(
    video: str | Path,
    time_s: float,
    out: str | Path,
    *,
    ass: str | Path | None = None,
    ffmpeg: str | None = None,
    fontsdir: str | Path | None = None,
) -> Path:
    """Grab a single PNG frame, optionally with an ASS overlay already burned."""
    video = Path(video)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = find_ffmpeg(ffmpeg)
    cmd = [ffmpeg_bin, "-y", "-i", str(video), "-ss", f"{float(time_s):.3f}"]
    if ass is not None:
        vf = f"ass={escape_filter_path(ass)}"
        if fontsdir:
            vf += f":fontsdir={escape_filter_path(fontsdir)}"
        cmd.extend(["-vf", vf])
    cmd.extend(["-frames:v", "1", "-an", str(out)])
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not out.is_file():
        tail = (result.stderr or result.stdout or "").strip().splitlines()
        detail = "\n".join(tail[-20:])
        raise RuntimeError(f"ffmpeg frame extract failed:\n{detail}")
    return out
