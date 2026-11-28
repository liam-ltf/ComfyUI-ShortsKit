from pathlib import Path

import numpy as np
import pytest

from shortskit.captions.burn import burn_frames_ass, find_ffmpeg
from shortskit.captions.core import build_ass, words_to_ass
from shortskit.captions.style import CaptionStyle
from shortskit.captions.words import Word, resolve_caption_words


def _ffmpeg_or_skip() -> str:
    try:
        return find_ffmpeg()
    except FileNotFoundError:
        pytest.skip("ffmpeg is not available")


def test_burn_frames_ass_changes_pixels(tmp_path):
    _ffmpeg_or_skip()
    # Small portrait batch; PlayRes stays 1080x1920 and libass scales it down.
    n, h, w = 6, 192, 108
    fps = 25.0
    frames = np.zeros((n, h, w, 3), dtype=np.uint8)
    frames[:] = (10, 20, 30)

    style = CaptionStyle(font_name="DejaVu Sans", font_size=140, bold=True, outline=0, shadow=0)
    words = [
        Word(text="HELLO", start=0.0, end=1.0),
        Word(text="WORLD", start=0.0, end=1.0),
    ]
    ass = tmp_path / "t.ass"
    ass.write_text(build_ass(words, style), encoding="utf-8")

    out = burn_frames_ass(frames, ass, fps)
    assert out.shape == (n, h, w, 3)
    assert out.dtype == np.uint8
    # Captions should lighten some pixels versus the dark background.
    assert int(out.max()) > int(frames.max())
    assert not np.array_equal(out, frames)


def test_burn_frames_ass_from_sample_words_and_json_socket(tmp_path):
    _ffmpeg_or_skip()
    sample = Path(__file__).resolve().parents[1] / "examples" / "sample.words.json"
    words = resolve_caption_words(f"{sample}:0.0", "", offset=0.0)
    assert words
    style = CaptionStyle(font_name="DejaVu Sans", font_size=120)
    ass = words_to_ass(words, tmp_path / "s.ass", style)
    frames = np.full((4, 192, 108, 3), 8, dtype=np.uint8)
    out = burn_frames_ass(frames, ass, 25.0)
    assert out.shape == frames.shape
