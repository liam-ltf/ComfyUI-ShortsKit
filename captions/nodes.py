"""ComfyUI nodes for building and burning word-highlight captions (ASS).

These classes are imported only when the pack is loaded as a custom node.
The core library (the rest of the captions package) does not import ComfyUI.
"""

from __future__ import annotations

import tempfile
import uuid
from pathlib import Path
from typing import Any

from .burn import burn_ass, burn_frames_ass, find_ffmpeg
from .core import build_ass, caption_line_at, words_to_ass
from .presets import list_presets, load_preset, preset_summary
from .style import CaptionStyle, apply_overrides
from .words import load_words, merge_tokens, resolve_caption_words
from ..common.words_type import WORDS_TYPE, words_list

CATEGORY = "ShortsKit/Captions"
CATEGORY_LEGACY = "ShortsKit/Captions/legacy"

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


def _temp_dir() -> Path:
    try:
        import folder_paths  # type: ignore

        return Path(folder_paths.get_temp_directory())
    except Exception:
        return Path(tempfile.gettempdir())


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


def _style_override_inputs() -> dict:
    return {
        "font_name": (
            "STRING",
            {"default": "", "tooltip": "Font family name (must be installed or in fontsdir). Empty = use preset."},
        ),
        "font_size": (
            "INT",
            {"default": 0, "min": 0, "max": 300, "tooltip": "Type size in PlayRes pixels. 0 = use preset. On Burn Captions this is driven by the visual editor."},
        ),
        "text_colour": (
            "STRING",
            {"default": "", "tooltip": "Hex colour for idle / default text, e.g. #FFFFFF. Empty = use preset."},
        ),
        "highlight_colour": (
            "STRING",
            {"default": "", "tooltip": "Hex colour for the spoken word. Empty = use preset."},
        ),
        "outline_colour": (
            "STRING",
            {"default": "", "tooltip": "Hex colour for the text outline. Empty = use preset."},
        ),
        "outline_width": (
            "FLOAT",
            {
                "default": -1.0,
                "min": -1.0,
                "max": 30.0,
                "step": 0.5,
                "tooltip": "Outline thickness in PlayRes pixels. -1 = use preset.",
            },
        ),
        "shadow": (
            "FLOAT",
            {
                "default": -1.0,
                "min": -1.0,
                "max": 20.0,
                "step": 0.5,
                "tooltip": "Drop-shadow distance in PlayRes pixels. -1 = use preset.",
            },
        ),
        "box": (
            _BOX_CHOICES,
            {"default": _FROM_PRESET, "tooltip": "Draw a background box behind the line. 'from preset' keeps the preset."},
        ),
        "box_colour": (
            "STRING",
            {"default": "", "tooltip": "Hex colour for the background box. Empty = use preset."},
        ),
        "box_opacity": (
            "FLOAT",
            {
                "default": -1.0,
                "min": -1.0,
                "max": 1.0,
                "step": 0.05,
                "tooltip": "Box opacity from 0 (invisible) to 1 (solid). -1 = use preset.",
            },
        ),
        "box_padding": (
            "FLOAT",
            {
                "default": -1.0,
                "min": -1.0,
                "max": 48.0,
                "step": 1.0,
                "tooltip": "Box padding around the text, in PlayRes pixels. -1 = use preset. On Burn Captions this is driven by the visual editor when the box is on.",
            },
        ),
        "letter_case": (
            _CASE_CHOICES,
            {"default": _FROM_PRESET, "tooltip": "Force upper/lowercase, or leave 'from preset'."},
        ),
        "max_words": (
            "INT",
            {"default": 0, "min": 0, "max": 12, "tooltip": "Maximum words per caption line. 0 = use preset."},
        ),
        "anchor_pct": (
            "FLOAT",
            {
                "default": 0.0,
                "min": 0.0,
                "max": 100.0,
                "step": 0.5,
                "tooltip": "Vertical position of the top of the line, in percent from the top of the frame. 0 = use preset. On Burn Captions this is driven by the visual editor.",
            },
        ),
        "animation": (
            _ANIM_CHOICES,
            {"default": _FROM_PRESET, "tooltip": "Line entrance: none, pop, or fade. 'from preset' keeps the preset."},
        ),
        "highlight_palette": (
            "STRING",
            {
                "default": "",
                "tooltip": "Comma-separated highlight colours, e.g. #C6FF00,#FFD400,#FF3B30. Empty = use preset / highlight_colour.",
            },
        ),
        "palette_cycle": (
            _CYCLE_CHOICES,
            {"default": _FROM_PRESET, "tooltip": "Advance the highlight palette per word or per group. 'from preset' keeps the preset."},
        ),
        "keywords": (
            "STRING",
            {
                "multiline": True,
                "default": "",
                "tooltip": "Words always emphasised (case and punctuation insensitive). Comma or newline separated. Empty = use preset.",
            },
        ),
        "keyword_colour": (
            "STRING",
            {"default": "", "tooltip": "Hex colour for keywords. Empty = use preset."},
        ),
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
            {"default": _FROM_PRESET, "tooltip": "Emphasise numbers, currency and percentages. 'from preset' keeps the preset."},
        ),
    }


def _ffmpeg_widget() -> tuple:
    return (
        "STRING",
        {
            "default": "",
            "tooltip": "Empty = auto-detect (PATH, then imageio_ffmpeg). Full path to override.",
        },
    )


def _explicit_ffmpeg(ffmpeg_path: str) -> str | None:
    text = (ffmpeg_path or "").strip()
    if not text or text.lower() in {"ffmpeg", "auto", "default"}:
        return None
    return text


WORDS_JSON_CONFLICT = "words_json is connected; clear words_spec"
IMAGES_VIDEO_CONFLICT = "images and video are both connected; use one"

# Style override widgets that live on Caption Style in v0.3. They stay in
# BurnCaptions.INPUT_TYPES (hidden by the frontend) so v0.2 workflows still
# restore their saved values.
BURN_HIDDEN_STYLE_WIDGETS = (
    "font_name",
    "text_colour",
    "highlight_colour",
    "outline_colour",
    "outline_width",
    "shadow",
    "box",
    "box_colour",
    "box_opacity",
    "letter_case",
    "max_words",
    "animation",
    "highlight_palette",
    "palette_cycle",
    "keywords",
    "keyword_colour",
    "keyword_scale",
    "auto_keywords_numbers",
)


def write_png_rgb(path: Path, arr: Any) -> Path:
    """Write an HxWx3 (or HxWx4) uint8 array as a PNG. Stdlib only (no Pillow)."""
    import struct
    import zlib

    import numpy as np

    img = np.ascontiguousarray(arr)
    if img.ndim != 3 or img.shape[-1] not in (3, 4):
        raise ValueError(f"write_png_rgb expects HxWx3 or HxWx4, got {getattr(img, 'shape', None)}")
    if img.shape[-1] == 4:
        img = img[..., :3]
    if img.dtype != np.uint8:
        img = np.clip(img, 0, 255).astype(np.uint8)
    height, width = img.shape[:2]
    raw = b"".join(b"\x00" + img[row].tobytes() for row in range(height))

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    payload = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(raw, 9))
        + _chunk(b"IEND", b"")
    )
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(payload)
    return out


def select_preview_index(n_frames: int, preview: bool, preview_frame: int) -> int | None:
    """Return the clamped frame index when preview is on, else None (full batch)."""
    if not preview:
        return None
    if n_frames <= 0:
        return 0
    return max(0, min(int(preview_frame), int(n_frames) - 1))


def resolve_words_inputs(
    words_spec: str = "",
    words_json: str = "",
    words_file: str = "",
) -> tuple[str, str]:
    """Return (path_spec, raw_json). Error if a file path and words_json are both set.

    words_file is an alias for words_spec (v0.3). The required widget name
    stays words_spec so v0.2 workflows keep their saved path.
    """
    path = (words_file or "").strip() or (words_spec or "").strip()
    raw = (words_json or "").strip()
    if raw and path:
        raise ValueError(WORDS_JSON_CONFLICT)
    return path, raw


def resolve_burn_words(words=None, words_spec: str = "", words_json: str = "", words_file: str = "",
                       time_offset: float = 0.0):
    """Caption words. A connected, non-empty WORDS input wins over the path / JSON widgets."""
    items = words_list(words) if words is not None else []
    if items:
        collected = merge_tokens(load_words(items))
        if time_offset:
            collected = [w.shifted(float(time_offset)) for w in collected]
        return collected
    path_spec, raw_json = resolve_words_inputs(words_spec=words_spec, words_json=words_json, words_file=words_file)
    found = resolve_caption_words(path_spec, raw_json, offset=float(time_offset or 0.0))
    if not found:
        if words is not None:
            note = (words.get("meta", {}) or {}).get("note", "") if isinstance(words, dict) else ""
            raise ValueError("The words input is empty" + (f" ({note})" if note else "")
                             + ". Pick a words file on Load Sequence / Load Words.")
        raise ValueError("No words provided. Connect words (Load Sequence / Load Words), "
                         "or set words_spec to a words.json path.")
    return found


def images_and_video_connected(images, video) -> bool:
    """True when a real IMAGE batch and a VIDEO object are both present."""
    return video is not None and not _is_empty_image(images)


def _safe_node_id(unique_id: Any) -> str:
    text = "node" if unique_id is None or unique_id == "" else str(unique_id)
    cleaned = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in text)
    return (cleaned or "node")[:80]


def _send_preview_sync(event: str, payload: dict) -> None:
    try:
        from server import PromptServer  # type: ignore

        inst = getattr(PromptServer, "instance", None)
        if inst is not None:
            inst.send_sync(event, payload)
    except Exception:
        pass


def _preview_ui_payload(
    *,
    editor_frame,
    burned_frame,
    caption: str,
    style,
    unique_id: Any,
    preview_index: int,
) -> dict:
    """Save the raw editor still and build a ui payload without ui['images'].

    BurnCaptions has a VIDEO output. ComfyUI 1.59's Vue VideoPreview treats
    nodeOutputs.images as <video> src URLs, which turns a PNG still into
    "Video failed to load / Invalid URL / Error loading video". The editor
    reads editor_images (and the shorts_captions_preview event) instead.
    burned_frame is accepted for call-site compatibility but is not published
    under the images key.
    """
    del burned_frame  # not published as ui.images
    temp_dir = _temp_dir()
    temp_dir.mkdir(parents=True, exist_ok=True)
    nid = _safe_node_id(unique_id)
    editor_name = f"shortscaptions_editor_{nid}.png"
    write_png_rgb(temp_dir / editor_name, editor_frame)
    height, width = editor_frame.shape[0], editor_frame.shape[1]
    editor_ref = {"filename": editor_name, "subfolder": "", "type": "temp"}
    ui = {
        "editor_images": [editor_ref],
        "caption": [caption],
        "anchor_pct": [float(style.anchor_pct)],
        "pos_x_pct": [float(style.pos_x_pct)],
        "font_size": [int(style.font_size)],
        "box": [bool(style.box)],
        "box_padding": [float(style.box_padding)],
        "box_colour": [str(style.box_colour)],
        "box_opacity": [float(style.box_opacity)],
        "text_colour": [str(style.text_colour)],
        "outline_colour": [str(style.outline_colour)],
        "play_res_x": [int(style.play_res_x)],
        "play_res_y": [int(style.play_res_y)],
        "frame_width": [int(width)],
        "frame_height": [int(height)],
        "preview_frame": [int(preview_index)],
    }
    sync = {k: (v[0] if isinstance(v, list) and v else v) for k, v in ui.items()}
    sync["node_id"] = unique_id
    _send_preview_sync("shorts_captions_preview", sync)
    return ui




def _images_to_uint8(images: Any):
    import numpy as np

    if hasattr(images, "detach"):
        arr = images.detach().cpu().numpy()
    else:
        arr = np.asarray(images)
    if arr.ndim == 3:
        arr = arr[None, ...]
    if arr.ndim != 4:
        raise ValueError(f"images must be (N, H, W, C), got {arr.shape}")
    if arr.shape[-1] == 1:
        arr = np.repeat(arr, 3, axis=-1)
    if arr.dtype == np.uint8:
        return np.ascontiguousarray(arr)
    return np.ascontiguousarray(np.clip(arr, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)


def _uint8_to_images(arr: Any, like: Any):
    import numpy as np

    out = np.ascontiguousarray(arr.astype(np.float32) / 255.0)
    if hasattr(like, "detach"):
        import torch

        tensor = torch.from_numpy(out)
        return tensor.to(device=like.device, dtype=like.dtype)
    return out


def _extract_video_components(video: Any) -> tuple[Any, Any, float]:
    """Best-effort unpack of a ComfyUI VIDEO object into images, audio, fps."""
    if video is None:
        raise ValueError("video is empty.")
    components = None
    if hasattr(video, "get_components"):
        components = video.get_components()
    elif hasattr(video, "components"):
        components = video.components
    if components is not None:
        images = getattr(components, "images", None)
        audio = getattr(components, "audio", None)
        fps = (
            getattr(components, "frame_rate", None)
            or getattr(components, "fps", None)
            or getattr(components, "frame_rate_hz", None)
        )
        if images is None and isinstance(components, (tuple, list)) and components:
            images = components[0]
            audio = components[1] if len(components) > 1 else None
            fps = components[2] if len(components) > 2 else fps
        if images is not None:
            return images, audio, float(fps or 0.0)
    if isinstance(video, dict):
        images = video.get("images") or video.get("image")
        audio = video.get("audio")
        fps = video.get("frame_rate") or video.get("fps") or 0.0
        if images is not None:
            return images, audio, float(fps or 0.0)
    raise ValueError("Could not read frames from the VIDEO input.")


def _try_make_video(images: Any, audio: Any, fps: float) -> Any:
    """Build a native VIDEO value when the ComfyUI video helpers are importable."""
    constructors = []
    try:
        from comfy_api.input_impl import VideoFromComponents  # type: ignore
        from comfy_api.util import VideoComponents  # type: ignore

        constructors.append((VideoFromComponents, VideoComponents))
    except Exception:
        pass
    try:
        from comfy_api.latest._input_impl.video_types import VideoFromComponents as VFC2  # type: ignore
        from comfy_api.latest._util.video_types import VideoComponents as VC2  # type: ignore

        constructors.append((VFC2, VC2))
    except Exception:
        pass
    for ctor, comp in constructors:
        try:
            kwargs = {}
            # VideoComponents historically takes (images, audio, frame_rate).
            try:
                return ctor(comp(images=images, audio=audio, frame_rate=fps))
            except TypeError:
                pass
            try:
                return ctor(comp(images, audio, fps))
            except TypeError:
                kwargs = {}
            return ctor(comp(images, audio, fps, **kwargs))
        except Exception:
            continue
    return None


class ASSStylePreset:
    """Pick a CapCut-like caption preset and optionally override its fields."""

    @classmethod
    def INPUT_TYPES(cls):
        names = _preset_names()
        default = "Spotlight" if "Spotlight" in names else names[0]
        return {
            "required": {
                "preset": (
                    names,
                    {
                        "default": default,
                        "tooltip": "Base caption look. Colour, outline, box, keywords and other style overrides live on this node.",
                    },
                ),
            },
            "optional": dict(_style_override_inputs()),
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


class BurnCaptions:
    """Burn word-level captions onto an image batch (and optional audio / VIDEO).

    Connect frames from Load Video → Get Video Components, or from a VHS path
    loader. The captioned IMAGE + AUDIO + fps go to VHS Video Combine or
    native Create Video + Save Video. Temp .ass files are written under the
    ComfyUI temp directory and deleted afterwards.

    Style colours / outline / box-on are set on the Caption Style node (or
    the preset). This node keeps position and size widgets for the visual
    editor, plus a preview toggle that burns a single frame.
    """

    @classmethod
    def INPUT_TYPES(cls):
        names = _preset_names()
        default = "Spotlight" if "Spotlight" in names else names[0]
        optional = {
            "audio": (
                "AUDIO",
                {"tooltip": "Optional audio, passed through unchanged to Video Combine / Create Video."},
            ),
            "video": (
                "VIDEO",
                {
                    "tooltip": "Optional native VIDEO. Used for frames if images is empty, and for audio / fps when those are missing.",
                },
            ),
            "style": (
                "ASS_STYLE",
                {"tooltip": "Optional output of Caption Style. Overrides the preset, then this node's position/size widgets apply."},
            ),
            "words_json": (
                "STRING",
                {
                    "forceInput": True,
                    "multiline": True,
                    "default": "",
                    "tooltip": "Raw words.json text (socket). Do not also fill words_spec / words_file — that raises an error.",
                },
            ),
            "time_offset": (
                "FLOAT",
                {
                    "default": 0.0,
                    "min": -3600.0,
                    "max": 3600.0,
                    "step": 0.01,
                    "tooltip": "Seconds added to every word time, on top of any path:offset suffix in words_spec.",
                },
            ),
        }
        optional.update(_style_override_inputs())
        optional["ffmpeg_path"] = _ffmpeg_widget()
        optional["fontsdir"] = (
            "STRING",
            {
                "default": "",
                "tooltip": "Optional folder of .ttf/.otf fonts for libass. Empty = system / user fonts. Advanced.",
            },
        )
        # New v0.3 widgets are appended so v0.2 widgets_values stay aligned.
        optional["pos_x_pct"] = (
            "FLOAT",
            {
                "default": -1.0,
                "min": -1.0,
                "max": 100.0,
                "step": 0.5,
                "tooltip": "Horizontal position of the caption centre, in percent of frame width (0 = left, 50 = centre). -1 = centred. Driven by the visual editor.",
            },
        )
        optional["preview"] = (
            "BOOLEAN",
            {
                "default": False,
                "tooltip": "When on, burn only preview_frame and send that frame to the visual editor. When off, burn the full clip.",
            },
        )
        optional["preview_frame"] = (
            "INT",
            {
                "default": 0,
                "min": 0,
                "max": 100000,
                "step": 1,
                "display": "slider",
                "tooltip": "Frame index to burn when preview is on (0 = first frame). Clamped to the batch length.",
            },
        )
        optional["words_file"] = (
            "STRING",
            {
                "default": "",
                "tooltip": "Optional alias for words_spec (path to a words.json, optional :offset suffix). Leave empty and use words_spec unless you prefer this name.",
            },
        )
        # v0.5: WORDS socket from Load Sequence / Load Words / Fix Words (wins over the path widgets).
        optional["words"] = (
            WORDS_TYPE,
            {"tooltip": "Preferred: transcript from Load Sequence, Load Words or Fix Words. When connected, words_spec / words_json are ignored."},
        )
        return {
            "required": {
                "images": (
                    "IMAGE",
                    {"tooltip": "Frame batch to caption (from Get Video Components or VHS Load Video Path)."},
                ),
                "fps": (
                    "FLOAT",
                    {
                        "default": 25.0,
                        "min": 1.0,
                        "max": 120.0,
                        "step": 0.01,
                        "tooltip": "Frame rate of the input batch. Use 25 for Vera sequences.",
                    },
                ),
                "words_spec": (
                    "STRING",
                    {
                        "multiline": True,
                        "default": "",
                        "tooltip": "Legacy: path to a words.json file. Prefer connecting words (Load Sequence / Load Words), which wins when connected. Optional :offset or @offset suffix is the clip's start on the timeline. Leave empty if you connect words_json. Do not fill both.",
                    },
                ),
                "preset": (
                    names,
                    {
                        "default": default,
                        "tooltip": "Caption look when no Caption Style is connected. Style colours live on Caption Style; this node keeps position and size for the editor.",
                    },
                ),
            },
            "optional": optional,
            "hidden": {"unique_id": "UNIQUE_ID"},
        }

    RETURN_TYPES = ("IMAGE", "AUDIO", "FLOAT", "VIDEO")
    RETURN_NAMES = ("images", "audio", "fps", "video")
    FUNCTION = "burn"
    CATEGORY = CATEGORY
    OUTPUT_NODE = False

    def burn(
        self,
        images,
        fps: float = 25.0,
        words_spec: str = "",
        preset: str = "Spotlight",
        audio=None,
        video=None,
        style=None,
        words_json: str = "",
        time_offset: float = 0.0,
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
        ffmpeg_path: str = "",
        fontsdir: str = "",
        pos_x_pct: float = -1.0,
        preview: bool = False,
        preview_frame: int = 0,
        words_file: str = "",
        words=None,
        unique_id=None,
    ):
        # A connected VIDEO can supply frames / audio / fps when the IMAGE
        # socket is empty (Comfy may still pass an unused required IMAGE in
        # some graphs; we prefer an explicit IMAGE batch when it has frames).
        source_images = images
        source_audio = audio
        source_fps = float(fps) if fps else 0.0
        if images_and_video_connected(source_images, video):
            raise ValueError(IMAGES_VIDEO_CONFLICT)
        if video is not None:
            try:
                vid_images, vid_audio, vid_fps = _extract_video_components(video)
            except ValueError:
                vid_images, vid_audio, vid_fps = None, None, 0.0
            if _is_empty_image(source_images) and vid_images is not None:
                source_images = vid_images
            if source_audio is None and vid_audio is not None:
                source_audio = vid_audio
            if source_fps <= 0 and vid_fps:
                source_fps = vid_fps
        if _is_empty_image(source_images):
            raise ValueError("Connect an IMAGE batch, or a VIDEO source.")
        if source_fps <= 0:
            source_fps = 25.0

        words = resolve_burn_words(
            words,
            words_spec=words_spec,
            words_json=words_json,
            words_file=words_file,
            time_offset=float(time_offset or 0.0),
        )

        resolved = _resolve_style(
            preset,
            style,
            font_name=font_name,
            font_size=font_size,
            text_colour=text_colour,
            highlight_colour=highlight_colour,
            outline=outline_width,
            shadow=shadow,
            box=box,
            box_colour=box_colour,
            box_opacity=box_opacity,
            box_padding=box_padding,
            letter_case=letter_case,
            max_words=max_words,
            anchor_pct=anchor_pct,
            pos_x_pct=pos_x_pct,
            animation=animation,
            highlight_palette=highlight_palette,
            palette_cycle=palette_cycle,
            keywords=keywords,
            keyword_colour=keyword_colour,
            keyword_scale=keyword_scale,
            auto_keywords_numbers=auto_keywords_numbers,
        )

        frames = _images_to_uint8(source_images)
        index = select_preview_index(frames.shape[0], bool(preview), int(preview_frame or 0))
        if index is not None:
            work_frames = frames[index : index + 1]
            preview_index = index
        else:
            work_frames = frames
            preview_index = 0

        at_time = float(preview_index) / float(source_fps)
        caption_text, cap_start, cap_end = caption_line_at(words, resolved, at_time=at_time)
        # A single-frame pipe starts at t=0 in ffmpeg. Shift the ASS so the
        # caption that belongs on this frame (or the first line if none) covers t=0.
        if index is not None:
            if cap_start <= at_time < max(cap_end, cap_start + 0.04) or abs(at_time - cap_start) < 1e-9:
                ass_offset = -at_time
            else:
                ass_offset = -cap_start
        else:
            ass_offset = 0.0

        temp_dir = _temp_dir()
        temp_dir.mkdir(parents=True, exist_ok=True)
        ass_path = temp_dir / f"shortscaptions_{uuid.uuid4().hex}.ass"
        captioned = None
        burned = None
        try:
            ass_path.write_text(build_ass(words, resolved, offset=ass_offset), encoding="utf-8")
            burned = burn_frames_ass(
                work_frames,
                ass_path,
                source_fps,
                ffmpeg=_explicit_ffmpeg(ffmpeg_path),
                fontsdir=(fontsdir or "").strip() or None,
            )
            captioned = _uint8_to_images(burned, source_images)
        finally:
            try:
                ass_path.unlink(missing_ok=True)
            except OSError:
                pass

        video_out = _try_make_video(captioned, source_audio, source_fps)
        result = (captioned, source_audio, source_fps, video_out)
        try:
            raw_preview = work_frames[0]
            burned_preview = burned[0] if burned is not None else raw_preview
            ui = _preview_ui_payload(
                editor_frame=raw_preview,
                burned_frame=burned_preview,
                caption=caption_text,
                style=resolved,
                unique_id=unique_id,
                preview_index=preview_index,
            )
            return {"ui": ui, "result": result}
        except Exception:
            return result


def _is_empty_image(images: Any) -> bool:
    if images is None:
        return True
    try:
        if hasattr(images, "numel") and int(images.numel()) == 0:
            return True
        if hasattr(images, "shape") and (len(images.shape) == 0 or images.shape[0] == 0):
            return True
    except Exception:
        return False
    return False


class WordsJsonToASS:
    """Convert one or more words.json files (with timeline offsets) into a styled .ass file."""

    @classmethod
    def INPUT_TYPES(cls):
        names = _preset_names()
        default = "Spotlight" if "Spotlight" in names else names[0]
        out_dir = _default_output_dir()
        optional = {"style": ("ASS_STYLE",)}
        optional.update(_style_override_inputs())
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
            "optional": optional,
        }

    RETURN_TYPES = ("STRING", "STRING")
    RETURN_NAMES = ("ass_path", "summary")
    FUNCTION = "build"
    CATEGORY = CATEGORY_LEGACY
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
    """Burn an .ass file onto a video with ffmpeg. Audio is copied. Legacy file-based node."""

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
                "ffmpeg_path": _ffmpeg_widget(),
                "crf": ("INT", {"default": 18, "min": 10, "max": 32}),
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("video_path",)
    FUNCTION = "burn"
    CATEGORY = CATEGORY_LEGACY
    OUTPUT_NODE = True

    def burn(
        self,
        ass_path: str,
        output_path: str,
        video_path: str = "",
        vhs_filenames: Any = None,
        ffmpeg_path: str = "",
        crf: int = 18,
    ):
        source = (video_path or "").strip()
        if not source:
            if vhs_filenames is None:
                raise ValueError("Provide video_path or connect a VHS Filenames output.")
            source = video_path_from_input(vhs_filenames)
        if not (ass_path or "").strip():
            raise ValueError("ass_path is empty.")
        if not (output_path or "").strip():
            raise ValueError("output_path is empty.")
        path = burn_ass(
            source,
            ass_path,
            output_path,
            ffmpeg=_explicit_ffmpeg(ffmpeg_path),
            crf=int(crf),
        )
        return (str(path),)


NODE_CLASS_MAPPINGS = {
    "BurnCaptions": BurnCaptions,
    "ASSStylePreset": ASSStylePreset,
    "WordsJsonToASS": WordsJsonToASS,
    "BurnASSSubtitles": BurnASSSubtitles,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "BurnCaptions": "Burn Captions",
    "ASSStylePreset": "Caption Style",
    "WordsJsonToASS": "Words JSON to ASS (Legacy)",
    "BurnASSSubtitles": "Burn ASS Subtitles (Legacy)",
}
