"""TikTok / CapCut-style word-highlight subtitles in ASS format.

This package is pure Python (stdlib only) plus an optional ffmpeg binary
for burning subtitles into a video. It does not import ComfyUI, so the same
code can run from a CLI, a test suite, or a custom node.
"""

from .style import CaptionStyle
from .presets import list_presets, load_preset, load_presets_file, presets_for_frontend
from .words import (
    Word,
    group_words,
    load_words,
    merge_tokens,
    parse_words_json,
    parse_words_spec,
    resolve_caption_words,
)
from .core import build_ass, caption_line_at, words_to_ass
from .burn import burn_ass, burn_frames_ass, find_ffmpeg

__all__ = [
    "CaptionStyle",
    "Word",
    "build_ass",
    "caption_line_at",
    "burn_ass",
    "burn_frames_ass",
    "find_ffmpeg",
    "group_words",
    "list_presets",
    "load_preset",
    "load_presets_file",
    "presets_for_frontend",
    "load_words",
    "merge_tokens",
    "parse_words_json",
    "parse_words_spec",
    "resolve_caption_words",
    "words_to_ass",
]

from ..common import __version__  # noqa: E402
