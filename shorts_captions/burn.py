"""Burn ASS subtitles onto a video file or a raw frame batch with ffmpeg.

This module is stdlib + numpy (optional). It does not import ComfyUI or torch.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from pathlib import Path

_AUTO_NAMES = frozenset({"", "ffmpeg", "auto", "default"})


def _which_ffmpeg(value: str) -> str | None:
    path = Path(value).expanduser()
    if path.is_file():
        return str(path)
    return shutil.which(value)


def find_ffmpeg(explicit: str | None = None) -> str:
    """Locate an ffmpeg binary.

    Search order:
    1. Explicit path / name (ignored when empty, 'ffmpeg', 'auto', or 'default')
    2. SHORTS_CAPTIONS_FFMPEG, ASS_SUBTITLES_FFMPEG, or FFMPEG_PATH
    3. ``ffmpeg`` on PATH
    4. ``imageio_ffmpeg.get_ffmpeg_exe()`` (often present in a ComfyUI venv)
    """
    if explicit is not None and str(explicit).strip().lower() not in _AUTO_NAMES:
        found = _which_ffmpeg(str(explicit).strip())
        if found:
            return found
        raise FileNotFoundError(f"ffmpeg not found: {explicit}")

    for env_key in ("SHORTS_CAPTIONS_FFMPEG", "ASS_SUBTITLES_FFMPEG", "FFMPEG_PATH"):
        env = os.environ.get(env_key)
        if env and str(env).strip():
            found = _which_ffmpeg(str(env).strip())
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
        "Install ffmpeg, or set ffmpeg_path / SHORTS_CAPTIONS_FFMPEG."
    )


def escape_filter_path(path: str | Path) -> str:
    """Escape a path for use as a value in an ffmpeg filtergraph.

    ffmpeg's filter parser treats `:`, `'`, `\\`, `[`, `]`, and `,` as special.
    Using forward slashes works on Windows as well. The value is wrapped in
    single quotes so a Windows drive colon is not parsed as an option separator
    (``ass=C\\:/...`` without quotes fails on common Windows ffmpeg builds).
    """
    text = str(Path(path).resolve()).replace("\\", "/")
    text = text.replace("\\", "\\\\").replace("'", r"\'").replace(":", r"\:")
    text = text.replace("[", r"\[").replace("]", r"\]").replace(",", r"\,")
    return f"'{text}'"


def _ass_vf(ass: str | Path, fontsdir: str | Path | None = None) -> str:
    vf = f"ass={escape_filter_path(ass)}"
    if fontsdir:
        vf += f":fontsdir={escape_filter_path(fontsdir)}"
    return vf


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
    vf = _ass_vf(ass, fontsdir)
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
        cmd.extend(["-vf", _ass_vf(ass, fontsdir)])
    cmd.extend(["-frames:v", "1", "-an", str(out)])
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not out.is_file():
        tail = (result.stderr or result.stdout or "").strip().splitlines()
        detail = "\n".join(tail[-20:])
        raise RuntimeError(f"ffmpeg frame extract failed:\n{detail}")
    return out


def burn_frames_ass(
    frames,
    ass: str | Path,
    fps: float,
    *,
    ffmpeg: str | None = None,
    fontsdir: str | Path | None = None,
    chunk_frames: int = 32,
):
    """Burn an ASS file onto an RGB uint8 frame batch with a streaming ffmpeg pipe.

    `frames` is a numpy array of shape (N, H, W, 3) or (N, H, W, 4), dtype uint8.
    Returns a new uint8 array of shape (N, H, W, 3).

    Frames are streamed to ffmpeg stdin as raw RGB and read back from stdout
    (``rawvideo -> ass filter -> rawvideo``) in chunks so we never materialise
    a third full-size video file. A single ffmpeg process is used so ASS
    timestamps stay continuous. `chunk_frames` only controls the stdin write
    size (pipe back-pressure is handled by a writer thread).
    """
    import numpy as np

    ass = Path(ass)
    if not ass.is_file():
        raise FileNotFoundError(f"ASS file not found: {ass}")
    if fps <= 0:
        raise ValueError(f"fps must be positive, got {fps}")

    arr = np.ascontiguousarray(frames)
    if arr.ndim != 4 or arr.shape[-1] not in (3, 4):
        raise ValueError(f"frames must have shape (N, H, W, 3 or 4), got {arr.shape}")
    if arr.dtype != np.uint8:
        raise ValueError(f"frames must be uint8, got {arr.dtype}")
    if arr.shape[-1] == 4:
        arr = np.ascontiguousarray(arr[..., :3])

    n, height, width, _ = arr.shape
    if n == 0:
        return arr

    ffmpeg_bin = find_ffmpeg(ffmpeg)
    vf = _ass_vf(ass, fontsdir)
    cmd = [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(float(fps)),
        "-i",
        "pipe:0",
        "-an",
        "-vf",
        vf,
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "pipe:1",
    ]

    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert proc.stdin is not None and proc.stdout is not None and proc.stderr is not None

    stderr_chunks: list[bytes] = []
    write_error: list[BaseException] = []
    step = max(1, int(chunk_frames) or 32)

    def _write() -> None:
        try:
            for start in range(0, n, step):
                proc.stdin.write(np.ascontiguousarray(arr[start : start + step]).tobytes())
            proc.stdin.close()
        except BrokenPipeError:
            pass
        except BaseException as exc:  # noqa: BLE001 — surface in the main thread
            write_error.append(exc)
            try:
                proc.stdin.close()
            except Exception:
                pass

    def _read_err() -> None:
        try:
            stderr_chunks.append(proc.stderr.read() or b"")
        except Exception:
            pass

    writer = threading.Thread(target=_write, name="shorts-captions-ffmpeg-stdin")
    err_reader = threading.Thread(target=_read_err, name="shorts-captions-ffmpeg-stderr")
    writer.start()
    err_reader.start()

    frame_bytes = height * width * 3
    out = np.empty((n, height, width, 3), dtype=np.uint8)
    try:
        for i in range(n):
            buf = bytearray()
            while len(buf) < frame_bytes:
                chunk = proc.stdout.read(frame_bytes - len(buf))
                if not chunk:
                    break
                buf.extend(chunk)
            if len(buf) != frame_bytes:
                writer.join(timeout=5)
                err_reader.join(timeout=5)
                proc.wait()
                detail = b"".join(stderr_chunks).decode("utf-8", "replace").strip()
                extra = f"\n{write_error[0]}" if write_error else ""
                raise RuntimeError(
                    f"ffmpeg frame pipe ended early at frame {i}/{n} "
                    f"({len(buf)}/{frame_bytes} bytes).{extra}\n{detail[-2000:]}"
                )
            out[i] = np.frombuffer(buf, dtype=np.uint8).reshape(height, width, 3)
    finally:
        try:
            proc.stdout.close()
        except Exception:
            pass
        writer.join(timeout=30)
        err_reader.join(timeout=5)
        try:
            proc.wait(timeout=30)
        except Exception:
            proc.kill()

    if write_error:
        raise RuntimeError(f"ffmpeg stdin write failed: {write_error[0]}") from write_error[0]
    if proc.returncode not in (0, None):
        detail = b"".join(stderr_chunks).decode("utf-8", "replace").strip()
        raise RuntimeError(f"ffmpeg frame pipe failed (exit {proc.returncode}):\n{detail[-2000:]}")
    return out
