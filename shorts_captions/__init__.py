"""TikTok / CapCut-style word-highlight subtitles in ASS format.

This package is pure Python (stdlib only) plus an optional ffmpeg binary
for burning subtitles into a video. It does not import ComfyUI, so the same
code can run from a CLI, a test suite, or a custom node.
"""

from .style import CaptionStyle
from .presets import list_presets, load_preset, load_presets_file
from .words import Word, group_words, load_words, merge_tokens, parse_words_spec
from .core import build_ass, words_to_ass
from .burn import burn_ass

__all__ = [
    "CaptionStyle",
    "Word",
    "build_ass",
    "burn_ass",
    "group_words",
    "list_presets",
    "load_preset",
    "load_presets_file",
    "load_words",
    "merge_tokens",
    "parse_words_spec",
    "words_to_ass",
]

__version__ = "0.1.0"
