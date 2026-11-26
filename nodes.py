"""ComfyUI nodes for building and burning word-highlight captions (ASS).

These classes are imported only when the pack is loaded as a custom node.
The core library (shorts_captions) does not import ComfyUI.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from shorts_captions.burn import burn_ass
from shorts_captions.core import words_to_ass
from shorts_captions.presets import list_presets, load_preset, preset_summary
from shorts_captions.style import CaptionStyle, apply_overrides

CATEGORY = "ShortsCaptions"

_FROM_PRESET = "from preset"
_BOX_CHOICES = [_FROM_PRESET, "on", "off"]
_CASE_CHOICES = [_FROM_PRESET, "as_is", "upper", "lower"]
_ANIM_CHOICES = [_FROM_PRESET, "none", "pop", "fade"]
_CYCLE_CHOICES = [_FROM_PRESET, "word", "group"]
_AUTO_CHOICES = [_FROM_PRESET, "on", "off"]


def _preset_names() -> list[str]:
    try:
        names = list_presets()
    except (OSError, ValueError):
        names = ["Spotlight"]
    return names or ["Spotlight"]


def _default_output_dir() -> str:
    try:
        import folder_paths  # type: ignore

        return str(Path(folder_paths.get_output_directory()) / "shorts_captions")
    except Exception:
        return "output/shortscaptions"


def video_path_from_input(value: Any) -> str:
    """Accept a plain path, or a Video Helper Suite VHS_FILENAMES value."""
    if value is None:
        raise ValueError("No video path was provided.")
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValueError("Video path is empty.")
        return text
    if isinstance(value, dict):
        for key in ("filename", "filenames", "video", "path", "file"):
            if key in value:
                return video_path_from_input(value[key])
        raise ValueError(f"Could not find a video path in dict keys: {list(value)}")
    if isinstance(value, (list, tuple)):
        # VHS_FILENAMES is typically (save_output: bool, filenames: list).
        if len(value) == 2 and isinstance(value[0], bool):
            return video_path_from_input(value[1])
        for item in reversed(value):
            if isinstance(item, (list, tuple, dict)):
                try:
                    return video_path_from_input(item)
                except ValueError:
                    continue
            if isinstance(item, (str, Path)):
                text = str(item)
                if text.lower().endswith((".mp4", ".webm", ".mov", ".mkv", ".avi")):
                    return text
        if value:
            return video_path_from_input(value[-1])
        raise ValueError("Empty filename list.")
    return str(value)


def _resolve_style(
    preset: str,
    style: CaptionStyle | dict | None,
    **overrides: Any,
) -> CaptionStyle:
    if isinstance(style, CaptionStyle):
        base = style
    elif isinstance(style, dict):
        # A connected ASS Style node wins over the preset dropdown, then widgets override both.
        base = CaptionStyle.from_dict(style)
    else:
        try:
            base = load_preset(preset)
        except KeyError:
            base = load_preset(_preset_names()[0])
    return apply_overrides(base, **overrides)


class ASSStylePreset:
    """Pick a CapCut-like caption preset and optionally override its fields."""

    @classmethod
    def INPUT_TYPES(cls):
        names = _preset_names()
        default = "Spotlight" if "Spotlight" in names else names[0]
        return {
            "required": {
                "preset": (names, {"default": default}),
            },
            "optional": {
                "font_name": ("STRING", {"default": "", "tooltip": "Empty = use preset."}),
                "font_size": ("INT", {"default": 0, "min": 0, "max": 300, "tooltip": "0 = use preset."}),
                "text_colour": ("STRING", {"default": "", "tooltip": "Hex colour, e.g. #FFFFFF."}),
                "highlight_colour": ("STRING", {"default": ""}),
                "outline_colour": ("STRING", {"default": ""}),
                "outline_width": ("FLOAT", {"default": -1.0, "min": -1.0, "max": 30.0, "step": 0.5}),
                "shadow": ("FLOAT", {"default": -1.0, "min": -1.0, "max": 20.0, "step": 0.5}),
                "box": (_BOX_CHOICES, {"default": _FROM_PRESET}),
                "box_colour": ("STRING", {"default": ""}),
                "box_opacity": ("FLOAT", {"default": -1.0, "min": -1.0, "max": 1.0, "step": 0.05}),
                "box_padding": ("FLOAT", {"default": -1.0, "min": -1.0, "max": 48.0, "step": 1.0}),
                "letter_case": (_CASE_CHOICES, {"default": _FROM_PRESET}),
                "max_words": ("INT", {"default": 0, "min": 0, "max": 12, "tooltip": "Words per line. 0 = use preset."}),
                "anchor_pct": (
                    "FLOAT",
                    {
                        "default": 0.0,
                        "min": 0.0,
                        "max": 100.0,
                        "step": 0.5,
                        "tooltip": "Vertical position from the top, in percent. 0 = use preset (around 76).",
                    },
                ),
                "animation": (_ANIM_CHOICES, {"default": _FROM_PRESET}),
                "highlight_palette": (
                    "STRING",
                    {
                        "default": "",
                        "tooltip": "Comma-separated highlight colours, e.g. #C6FF00,#FFD400,#FF3B30. Empty = use preset / highlight_colour.",
                    },
                ),
                "palette_cycle": (_CYCLE_CHOICES, {"default": _FROM_PRESET}),
                "keywords": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "",
                        "tooltip": "Words always emphasised (case and punctuation insensitive). Comma or newline separated.",
                    },
                ),
                "keyword_colour": ("STRING", {"default": "", "tooltip": "Hex colour for keywords. Empty = use preset."}),
                "keyword_scale": (
                    "INT",
                    {
                        "default": -1,
                        "min": -1,
                        "max": 200,
                        "tooltip": "Keyword size in percent (110 = 10% bigger). -1 = use preset.",
                    },
                ),
                "auto_keywords_numbers": (
                    _AUTO_CHOICES,
                    {"default": _FROM_PRESET, "tooltip": "Emphasise numbers, currency and percentages."},
                ),
            },
        }

    RETURN_TYPES = ("ASS_STYLE", "STRING")
    RETURN_NAMES = ("style", "summary")
    FUNCTION = "build"
    CATEGORY = CATEGORY

    def build(
        self,
        preset: str,
        font_name: str = "",
        font_size: int = 0,
        text_colour: str = "",
        highlight_colour: str = "",
        outline_colour: str = "",
        outline_width: float = -1.0,
        shadow: float = -1.0,
        box: str = _FROM_PRESET,
        box_colour: str = "",
        box_opacity: float = -1.0,
        box_padding: float = -1.0,
        letter_case: str = _FROM_PRESET,
        max_words: int = 0,
        anchor_pct: float = 0.0,
        animation: str = _FROM_PRESET,
        highlight_palette: str = "",
        palette_cycle: str = _FROM_PRESET,
        keywords: str = "",
        keyword_colour: str = "",
        keyword_scale: int = -1,
        auto_keywords_numbers: str = _FROM_PRESET,
    ):
        style = _resolve_style(
            preset,
            None,
            font_name=font_name,
            font_size=font_size,
            text_colour=text_colour,
            highlight_colour=highlight_colour,
            outline_colour=outline_colour,
            outline=outline_width,
            shadow=shadow,
            box=box,
            box_colour=box_colour,
            box_opacity=box_opacity,
            box_padding=box_padding,
            letter_case=letter_case,
            max_words=max_words,
            anchor_pct=anchor_pct,
            animation=animation,
            highlight_palette=highlight_palette,
            palette_cycle=palette_cycle,
            keywords=keywords,
            keyword_colour=keyword_colour,
            keyword_scale=keyword_scale,
            auto_keywords_numbers=auto_keywords_numbers,
        )
        try:
            summary = preset_summary(preset)
        except Exception:
            summary = preset
        return (style, summary)


class WordsJsonToASS:
    """Convert one or more words.json files (with timeline offsets) into a styled .ass file."""

    @classmethod
    def INPUT_TYPES(cls):
        names = _preset_names()
        default = "Spotlight" if "Spotlight" in names else names[0]
        out_dir = _default_output_dir()
        return {
            "required": {
                "words_spec": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "s01.words.json:0.0\ns02.words.json:3.48",
                        "tooltip": (
                            "One path:offset (or path@offset) per line or space. "
                            "The offset is this sequence's start time on the final timeline, "
                            "already accounting for any crossfade overlap."
                        ),
                    },
                ),
                "output_path": (
                    "STRING",
                    {
                        "default": str(Path(out_dir) / "captions.ass"),
                        "tooltip": "Where to write the .ass file.",
                    },
                ),
                "preset": (names, {"default": default}),
            },
            "optional": {
                "style": ("ASS_STYLE",),
                "font_name": ("STRING", {"default": "", "tooltip": "Empty = use preset."}),
                "font_size": ("INT", {"default": 0, "min": 0, "max": 300, "tooltip": "0 = use preset."}),
                "text_colour": ("STRING", {"default": "", "tooltip": "Hex, e.g. #FFFFFF."}),
                "highlight_colour": ("STRING", {"default": ""}),
                "outline_colour": ("STRING", {"default": ""}),
                "outline_width": ("FLOAT", {"default": -1.0, "min": -1.0, "max": 30.0, "step": 0.5}),
                "shadow": ("FLOAT", {"default": -1.0, "min": -1.0, "max": 20.0, "step": 0.5}),
                "box": (_BOX_CHOICES, {"default": _FROM_PRESET}),
                "box_colour": ("STRING", {"default": ""}),
                "box_opacity": ("FLOAT", {"default": -1.0, "min": -1.0, "max": 1.0, "step": 0.05}),
                "box_padding": ("FLOAT", {"default": -1.0, "min": -1.0, "max": 48.0, "step": 1.0}),
                "letter_case": (_CASE_CHOICES, {"default": _FROM_PRESET}),
                "max_words": (
                    "INT",
                    {
                        "default": 0,
                        "min": 0,
                        "max": 12,
                        "tooltip": "Words per line. 0 = use preset (typically 3–4).",
                    },
                ),
                "anchor_pct": (
                    "FLOAT",
                    {
                        "default": 0.0,
                        "min": 0.0,
                        "max": 100.0,
                        "step": 0.5,
                        "tooltip": "Vertical position from the top, in percent. 0 = use preset (~76, below a typical talking-head face).",
                    },
                ),
                "animation": (_ANIM_CHOICES, {"default": _FROM_PRESET}),
                "highlight_palette": (
                    "STRING",
                    {
                        "default": "",
                        "tooltip": "Comma-separated highlight colours, e.g. #C6FF00,#FFD400,#FF3B30. Empty = use preset / highlight_colour.",
                    },
                ),
                "palette_cycle": (_CYCLE_CHOICES, {"default": _FROM_PRESET}),
                "keywords": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "",
                        "tooltip": "Words always emphasised (case and punctuation insensitive). Comma or newline separated.",
                    },
                ),
                "keyword_colour": ("STRING", {"default": "", "tooltip": "Hex colour for keywords. Empty = use preset."}),
                "keyword_scale": (
                    "INT",
                    {
                        "default": -1,
                        "min": -1,
                        "max": 200,
                        "tooltip": "Keyword size in percent (110 = 10% bigger). -1 = use preset.",
                    },
                ),
                "auto_keywords_numbers": (
                    _AUTO_CHOICES,
                    {"default": _FROM_PRESET, "tooltip": "Emphasise numbers, currency and percentages."},
                ),
            },
        }

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("ass_path", "summary")
    FUNCTION = "build"
    CATEGORY = CATEGORY
    OUTPUT_NODE = False

    def build(
        self,
        words_spec: str,
        output_path: str,
        preset: str,
        style: Any = None,
        font_name: str = "",
        font_size: int = 0,
        text_colour: str = "",
        highlight_colour: str = "",
        outline_colour: str = "",
        outline_width: float = -1.0,
        shadow: float = -1.0,
        box: str = _FROM_PRESET,
        box_colour: str = "",
        box_opacity: float = -1.0,
        box_padding: float = -1.0,
        letter_case: str = _FROM_PRESET,
        max_words: int = 0,
        anchor_pct: float = 0.0,
        animation: str = _FROM_PRESET,
        highlight_palette: str = "",
        palette_cycle: str = _FROM_PRESET,
        keywords: str = "",
        keyword_colour: str = "",
        keyword_scale: int = -1,
        auto_keywords_numbers: str = _FROM_PRESET,
    ):
        resolved = _resolve_style(
            preset,
            style,
            font_name=font_name,
            font_size=font_size,
            text_colour=text_colour,
            highlight_colour=highlight_colour,
            outline_colour=outline_colour,
            outline=outline_width,
            shadow=shadow,
            box=box,
            box_colour=box_colour,
            box_opacity=box_opacity,
            box_padding=box_padding,
            letter_case=letter_case,
            max_words=max_words,
            anchor_pct=anchor_pct,
            animation=animation,
            highlight_palette=highlight_palette,
            palette_cycle=palette_cycle,
            keywords=keywords,
            keyword_colour=keyword_colour,
            keyword_scale=keyword_scale,
            auto_keywords_numbers=auto_keywords_numbers,
        )
        if not (words_spec or "").strip():
            raise ValueError("words_spec is empty. Add one or more path:offset lines.")
        if not (output_path or "").strip():
            raise ValueError("output_path is empty.")
        path = words_to_ass(words_spec, output_path, resolved)
        n_events = path.read_text(encoding="utf-8").count("\nDialogue:")
        summary = f"{path}  ({n_events} events, preset={preset})"
        return (str(path), summary)


class BurnASSSubtitles:
    """Burn an .ass file onto a video with ffmpeg. Audio is copied."""

    @classmethod
    def INPUT_TYPES(cls):
        out_dir = _default_output_dir()
        return {
            "required": {
                "ass_path": ("STRING", {"default": "", "tooltip": "Path to the .ass file."}),
                "output_path": (
                    "STRING",
                    {
                        "default": str(Path(out_dir) / "captioned.mp4"),
                    },
                ),
            },
            "optional": {
                "video_path": (
                    "STRING",
                    {
                        "default": "",
                        "tooltip": "Path to the input video. Optional if you connect a VHS Filenames output.",
                    },
                ),
                "vhs_filenames": ("VHS_FILENAMES",),
                "ffmpeg_path": (
                    "STRING",
                    {
                        "default": "ffmpeg",
                        "tooltip": "ffmpeg executable name or full path. Leave as 'ffmpeg' if it is on PATH.",
                    },
                ),
                "crf": ("INT", {"default": 18, "min": 10, "max": 32}),
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("video_path",)
    FUNCTION = "burn"
    CATEGORY = CATEGORY
    OUTPUT_NODE = True

    def burn(
        self,
        ass_path: str,
        output_path: str,
        video_path: str = "",
        vhs_filenames: Any = None,
        ffmpeg_path: str = "ffmpeg",
        crf: int = 18,
    ):
        source = (video_path or "").strip()
        if not source:
            if vhs_filenames is None:
                raise ValueError("Provide video_path or connect a VHS Filenames output.")
            source = video_path_from_input(vhs_filenames)
        else:
            source = video_path_from_input(source)
        if not (ass_path or "").strip():
            raise ValueError("ass_path is empty.")
        if not (output_path or "").strip():
            raise ValueError("output_path is empty.")
        ffmpeg = None if not ffmpeg_path or ffmpeg_path.strip() in {"ffmpeg", ""} else ffmpeg_path
        path = burn_ass(source, ass_path, output_path, ffmpeg=ffmpeg, crf=int(crf))
        return (str(path),)


NODE_CLASS_MAPPINGS = {
    "WordsJsonToASS": WordsJsonToASS,
    "BurnASSSubtitles": BurnASSSubtitles,
    "ASSStylePreset": ASSStylePreset,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "WordsJsonToASS": "Words JSON to ASS",
    "BurnASSSubtitles": "Burn ASS Subtitles",
    "ASSStylePreset": "Caption Style",
}
