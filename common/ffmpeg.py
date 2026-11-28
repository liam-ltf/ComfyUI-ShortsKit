"""ffmpeg discovery shared by the nodes that shell out to ffmpeg."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

_AUTO_NAMES = frozenset({"", "ffmpeg", "auto", "default"})


def which_ffmpeg(value: str) -> str | None:
    """Return a runnable path for an explicit file or a command name on PATH."""
    path = Path(value).expanduser()
    if path.is_file():
        return str(path)
    return shutil.which(value)


def is_auto(value: str | None) -> bool:
    """True when a widget value means "auto-detect" (empty, ffmpeg, auto, default)."""
    return value is None or str(value).strip().lower() in _AUTO_NAMES


def find_ffmpeg(explicit: str | None = None) -> str:
    """Locate an ffmpeg binary.

    Search order:
    1. Explicit path / name (ignored when empty, 'ffmpeg', 'auto', or 'default')
    2. SHORTS_CAPTIONS_FFMPEG, SHORTSKIT_FFMPEG, ASS_SUBTITLES_FFMPEG, or FFMPEG_PATH
    3. ``ffmpeg`` on PATH
    4. ``imageio_ffmpeg.get_ffmpeg_exe()`` (often present in a ComfyUI venv)
    """
    if explicit is not None and not is_auto(explicit):
        found = which_ffmpeg(str(explicit).strip())
        if found:
            return found
        raise FileNotFoundError(f"ffmpeg not found: {explicit}")

    for env_key in ("SHORTSKIT_FFMPEG", "SHORTS_CAPTIONS_FFMPEG", "ASS_SUBTITLES_FFMPEG", "FFMPEG_PATH"):
        env = os.environ.get(env_key)
        if env and str(env).strip():
            found = which_ffmpeg(str(env).strip())
            if found:
                return found

    found = shutil.which("ffmpeg")
    if found:
        return found

    try:
        from imageio_ffmpeg import get_ffmpeg_exe

        exe = get_ffmpeg_exe()
        if exe and Path(exe).is_file():
            return str(exe)
    except Exception:
        pass

    raise FileNotFoundError(
        "ffmpeg was not found on PATH or via imageio_ffmpeg. "
        "Install ffmpeg, or set ffmpeg_path / SHORTSKIT_FFMPEG."
    )
