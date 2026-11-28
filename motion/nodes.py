"""ComfyUI nodes for the ShortsKit motion group.

These classes are imported only when the pack is loaded as a custom node.
The rest of the motion package does not import ComfyUI.
"""

from __future__ import annotations

from pathlib import Path

from .easing import EASINGS
from .icons import auto_frames, parse_timeline, render_icons
from .easing import MOTION_EASINGS
from .overlay import blank, composite_onto, frames_to_tensors
from .text_fx import (EXITS, FONT_NAMES, KINETIC_MODES, VERA, render_cost_bars,
                                   render_counter, render_kinetic_text)
from .zoom import INTERPOLATIONS, apply_zoom, zoom_curve
from ..common.config import load_config
from ..common.word_lookup import lookup_word
from ..common.words_type import WORDS_TYPE, words_list

_PACK = Path(__file__).resolve().parent.parent  # pack root

CATEGORY = "ShortsKit/Motion"


def _work_device():
    try:
        import comfy.model_management as mm  # type: ignore

        return mm.get_torch_device()
    except Exception:
        return None


_WORDS_TIP = ("Transcript (WORDS) from Load Sequence, Load Words or Fix Words. Preferred over words_json; "
              "word fields such as start_word use it to find times.")


def _words_socket() -> tuple:
    return (WORDS_TYPE, {"tooltip": _WORDS_TIP})


def _word_field(tip: str) -> tuple:
    return ("STRING", {"default": "", "tooltip": tip + " Needs the words input. 'billed#2' = 2nd occurrence. "
                                                   "Empty = use the seconds widget."})


def word_time(words, ref: str, warnings: list, lead: float = 0.0):
    """Start time of a spoken word (+ lead), or None when ref is empty."""
    if not str(ref or "").strip():
        return None
    hit = lookup_word(words_list(words), str(ref))
    if hit.warning:
        warnings.append(hit.warning)
    return hit.start + lead


def with_warnings(result: tuple, warnings: list, node_name: str):
    """Attach warnings to the node UI (and the console) when there are any."""
    if not warnings:
        return result
    warnings = list(dict.fromkeys(warnings))  # the same fallback can be hit by several items
    for line in warnings:
        print(f"[ShortsKit] {node_name}: {line}")
    return {"ui": {"shortskit_warnings": list(warnings)}, "result": result}


class ShortsAnimatedZoom:
    """Smooth per-frame zoom (push-in) with easing and an optional punch-in on one frame."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "images": ("IMAGE", {"tooltip": "Video frames (IMAGE batch). Output keeps the same size."}),
                "zoom_start": ("FLOAT", {"default": 1.0, "min": 1.0, "max": 4.0, "step": 0.01,
                                         "tooltip": "Zoom on the first frame. 1.0 = full frame."}),
                "zoom_end": ("FLOAT", {"default": 1.08, "min": 1.0, "max": 4.0, "step": 0.01,
                                       "tooltip": "Zoom on the last frame. 1.08 = 8 % closer."}),
                "easing": (EASINGS, {"default": "linear",
                                     "tooltip": "How the zoom moves from start to end."}),
                "center_x": ("FLOAT", {"default": 0.5, "min": 0.0, "max": 1.0, "step": 0.01,
                                       "tooltip": "Focus point across the frame. 0.5 = middle."}),
                "center_y": ("FLOAT", {"default": 0.5, "min": 0.0, "max": 1.0, "step": 0.01,
                                       "tooltip": "Focus point down the frame. 0.5 = middle, 0.35 = face height."}),
            },
            "optional": {
                "punch_frame": ("INT", {"default": -1, "min": -1, "max": 100000, "step": 1,
                                        "tooltip": "Frame index where the punch-in starts. -1 = off."}),
                "punch_zoom": ("FLOAT", {"default": 1.25, "min": 1.0, "max": 4.0, "step": 0.01,
                                         "tooltip": "Extra zoom at the punch peak, multiplied on top of the push-in."}),
                "punch_attack_frames": ("INT", {"default": 3, "min": 0, "max": 1000, "step": 1,
                                                "tooltip": "Frames to reach the peak (fast ease-out)."}),
                "punch_release_frames": ("INT", {"default": 8, "min": 0, "max": 1000, "step": 1,
                                                 "tooltip": "Frames to ease back after the peak."}),
                "interpolation": (INTERPOLATIONS, {"default": "bicubic"}),
                "chunk_size": ("INT", {"default": 16, "min": 1, "max": 512, "step": 1,
                                       "tooltip": "Frames processed at once. Lower it if you run out of VRAM."}),
                "words": _words_socket(),
                "punch_word": _word_field("Spoken word where the punch-in starts (overrides punch_frame)."),
                "fps": ("FLOAT", {"default": 25.0, "min": 1.0, "max": 120.0, "step": 1.0,
                                  "tooltip": "Frame rate, used to turn punch_word into a frame."}),
            },
        }

    RETURN_TYPES = ("IMAGE", "STRING")
    RETURN_NAMES = ("images", "zoom_curve")
    FUNCTION = "zoom"
    CATEGORY = CATEGORY
    DESCRIPTION = "Smooth animated zoom for shorts: eased push-in plus an optional punch-in."

    def zoom(self, images, zoom_start, zoom_end, easing, center_x, center_y,
             punch_frame=-1, punch_zoom=1.25, punch_attack_frames=3, punch_release_frames=8,
             interpolation="bicubic", chunk_size=16, words=None, punch_word="", fps=25.0):
        warnings: list = []
        t = word_time(words, punch_word, warnings, lead=-0.04)
        if t is not None:
            punch_frame = max(0, int(round(t * float(fps or 25.0))))
        curve = zoom_curve(images.shape[0], zoom_start, zoom_end, easing, punch_frame,
                           punch_zoom, punch_attack_frames, punch_release_frames)
        out = apply_zoom(images, curve, center_x, center_y, interpolation, chunk_size,
                         device=_work_device())
        result = (out, ", ".join(f"{i}:{z:.4f}" for i, z in enumerate(curve)))
        return with_warnings(result, warnings, "Animated Zoom")


def _input_dir() -> Path | None:
    try:
        import folder_paths  # type: ignore

        return Path(folder_paths.get_input_directory())
    except Exception:
        return None


def default_icon_dirs(extra: str = "") -> list[str]:
    """Search order: icon_dir widget (a folder, or ';'-separated folders; 'auto' = none), the configured
    icon_dirs, ComfyUI input/icons, input/vera/icons, input/, pack icons/."""
    raw = str(extra or "").strip()
    dirs = [] if raw.lower() in ("", "auto") else [d.strip() for d in raw.split(";") if d.strip()]
    try:
        dirs += [str(d) for d in load_config().icon_dirs]
    except Exception:
        pass
    inp = _input_dir()
    if inp is not None:
        dirs += [str(inp / "icons"), str(inp / "vera" / "icons"), str(inp)]
    dirs.append(str(_PACK / "icons"))
    return list(dict.fromkeys(dirs))


def _icon_dir_choices() -> list[str]:
    try:
        from ..loaders.api import icon_dir_choices

        return icon_dir_choices(load_config())
    except Exception:
        return ["auto"]


def _resolve_canvas(images, width, height, frames, fps, time_offset, auto):
    if images is not None:
        height, width = int(images.shape[1]), int(images.shape[2])
        if frames <= 0:
            frames = int(images.shape[0])
    if frames <= 0:
        frames = auto(fps, time_offset)
    return width, height, frames


def _finish(frames_iter, images, overlay_outputs, h, w):
    overlay, mask = frames_to_tensors(frames_iter)
    composite = composite_onto(images, overlay, mask) if images is not None else overlay
    if not overlay_outputs and images is not None:
        overlay, mask = blank(h, w)
    return composite, overlay, mask


def _resolve_words(words_json: str):
    """words_json may be inline JSON, an absolute path, or a path relative to ComfyUI's input folder."""
    text = (words_json or "").strip()
    if not text or text[0] in "[{" or Path(text).is_file():
        return text or None
    base = _input_dir()
    if base is not None and (base / text).is_file():
        return str(base / text)
    raise FileNotFoundError(f"words_json '{text}' not found (absolute, or relative to the input folder)")


_OVERLAY_TOOLTIP = ("Off = return a 1-frame blank overlay/mask to save RAM when you only need the composite "
                    "(only applies when images are connected).")

_ICONS_EXAMPLE = """[
  {"icon": "fa-server-plate", "word": "nodes", "end_word": "42", "count": 3, "spacing": 25,
   "x": 50, "y": 30, "size": 170, "in": "pop", "idle": "bob", "out": "shrink"},
  {"icon": "fa-users-plate", "word": "machines", "end_word": "14", "x": 28, "y": 32, "size": 190,
   "in": "slide", "from": "left", "idle": "float", "out": "slide"},
  {"icon": "fa-fire-plate", "word": "control planes", "end_word": "billed", "x": 72, "y": 32,
   "size": 190, "in": "drop", "idle": "pulse", "out": "fade"},
  {"icon": "fa-credit-card-plate", "word": "billed", "x": 50, "y": 32, "size": 230,
   "in": "pop", "idle": "wiggle", "out": "shrink"}
]"""


CARD_TYPE = "SHORTS_CARD"


def card_sprites(cards, canvas_w: int = 1080) -> dict:
    """{'card:N': PIL RGBA} for the connected card inputs (cards are designed for a 1080-wide canvas)."""
    import numpy as np
    from PIL import Image

    out = {}
    for i, card in enumerate(cards, 1):
        if card is None:
            continue
        im = Image.fromarray(np.asarray(card["rgba"], dtype=np.uint8), "RGBA")
        k = canvas_w / 1080.0
        if abs(k - 1.0) > 1e-3:
            im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        out[f"card:{i}"] = im
    return out


def apply_card_sizes(items, cards: dict) -> None:
    """Card items without an explicit size keep the card's own width; missing cards are an error."""
    for it in items:
        if not str(it.icon).startswith("card:"):
            continue
        if it.icon not in cards:
            raise ValueError(f"Timeline uses '{it.icon}' but the {it.icon.replace(':', '_')} input is not connected")
        if "size" not in (it.extra or {}):
            it.size = cards[it.icon].width


class ShortsAnimatedIcons:
    """Icons that pop/slide/drop in, keep moving (float, bob, wiggle, pulse, orbit) and leave,
    timed in seconds or on spoken keywords. Outputs a composite plus an IMAGE+MASK overlay."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "timeline_json": ("STRING", {"multiline": True, "default": _ICONS_EXAMPLE,
                                             "tooltip": "JSON list of icon items (see README): icon, start|word, "
                                                        "end|end_word|duration, x, y (%), size (px), in, idle, out, count..."}),
                "width": ("INT", {"default": 1080, "min": 16, "max": 8192, "step": 2,
                                  "tooltip": "Canvas width (ignored when images are connected)."}),
                "height": ("INT", {"default": 1920, "min": 16, "max": 8192, "step": 2}),
                "fps": ("FLOAT", {"default": 25.0, "min": 1.0, "max": 120.0, "step": 1.0}),
                "frames": ("INT", {"default": 0, "min": 0, "max": 100000, "step": 1,
                                   "tooltip": "0 = as many frames as the images input, else up to the last icon's end."}),
                "time_offset": ("FLOAT", {"default": 0.0, "min": -3600.0, "max": 3600.0, "step": 0.01,
                                          "tooltip": "Seconds added to the frame time (frame 0 = this time in the timeline)."}),
                "icon_dir": (_icon_dir_choices(), {"default": "auto",
                                                   "tooltip": "auto = all configured icon folders (input/icons, "
                                                              "input/vera/icons, ...). Pick one folder to limit the "
                                                              "editor's icon list."}),
                "shadow": ("BOOLEAN", {"default": True, "tooltip": "Soft drop shadow under each icon."}),
            },
            "optional": {
                "images": ("IMAGE", {"tooltip": "Footage to draw the icons on. Size and frame count follow it."}),
                "words_json": ("STRING", {"multiline": True, "default": "",
                                          "tooltip": "Legacy: path to a words.json (or its JSON). Prefer the words "
                                                     "input (Load Sequence / Load Words), which wins when connected."}),
                "overlay_outputs": ("BOOLEAN", {"default": True, "tooltip": _OVERLAY_TOOLTIP}),
                "words": _words_socket(),
                # v0.6: cards (Story Card, Alert Card, Run Timer, Card from Image) used as "icon": "card:N".
                **{f"card_{i}": (CARD_TYPE, {"tooltip": f"Card used by timeline items with \"icon\": \"card:{i}\". "
                                                        "Without a size, the card keeps its own width."})
                   for i in range(1, 5)},
            },
        }

    @classmethod
    def VALIDATE_INPUTS(cls, icon_dir):
        return True

    RETURN_TYPES = ("IMAGE", "IMAGE", "MASK")
    RETURN_NAMES = ("composite", "overlay", "mask")
    FUNCTION = "render"
    CATEGORY = CATEGORY
    DESCRIPTION = "Moving icons while someone talks: pop/slide/drop in, idle motion, exit; keyword-timed."

    def render(self, timeline_json, width, height, fps, frames, time_offset, icon_dir, shadow,
               images=None, words_json="", overlay_outputs=True, words=None,
               card_1=None, card_2=None, card_3=None, card_4=None):
        clip_end = None
        if images is not None:
            clip_end = time_offset + images.shape[0] / fps
        elif frames > 0:
            clip_end = time_offset + frames / fps
        source = words_list(words) if words is not None and words_list(words) else _resolve_words(words_json)
        warnings: list = []
        items = parse_timeline(timeline_json, source, clip_end, warnings=warnings)
        w, h, n = _resolve_canvas(images, width, height, frames, fps, time_offset,
                                  lambda f, o: auto_frames(items, f, o))
        cards = card_sprites((card_1, card_2, card_3, card_4), w)
        apply_card_sizes(items, cards)
        it = render_icons(items, n, w, h, fps, time_offset, default_icon_dirs(icon_dir), shadow, cards)
        return with_warnings(_finish(it, images, overlay_outputs, h, w), warnings, "Animated Icons")


def _canvas_inputs(default_frames: int = 0) -> dict:
    return {
        "width": ("INT", {"default": 1080, "min": 16, "max": 8192, "step": 2,
                          "tooltip": "Canvas width (ignored when images are connected)."}),
        "height": ("INT", {"default": 1920, "min": 16, "max": 8192, "step": 2}),
        "fps": ("FLOAT", {"default": 25.0, "min": 1.0, "max": 120.0, "step": 1.0}),
        "frames": ("INT", {"default": default_frames, "min": 0, "max": 100000, "step": 1,
                           "tooltip": "0 = frame count of the images input (or a default length without images)."}),
        "time_offset": ("FLOAT", {"default": 0.0, "min": -3600.0, "max": 3600.0, "step": 0.01,
                                  "tooltip": "Seconds added to the frame time (frame 0 = this time)."}),
    }


def _style_inputs(font="Archivo Black", size=180, color="#FFFFFF") -> dict:
    return {
        "font": (FONT_NAMES, {"default": font}),
        "font_size": ("INT", {"default": size, "min": 8, "max": 1000, "step": 1}),
        "color": ("STRING", {"default": color, "tooltip": "Text colour #RRGGBB."}),
        "stroke_color": ("STRING", {"default": VERA["ink"]}),
        "stroke_width": ("INT", {"default": 10, "min": 0, "max": 60, "step": 1}),
        "x": ("FLOAT", {"default": 50.0, "min": -50.0, "max": 150.0, "step": 0.5, "tooltip": "Centre, % of width."}),
        "y": ("FLOAT", {"default": 38.0, "min": -50.0, "max": 150.0, "step": 0.5, "tooltip": "Centre, % of height."}),
    }


def _optional_common(start_word: str = "start_word", start_tip: str = "Spoken word where it starts.") -> dict:
    # New inputs are appended after the v0.4 ones so saved widgets_values stay aligned.
    return {
        "images": ("IMAGE", {"tooltip": "Footage to draw on. Size and frame count follow it."}),
        "font_path": ("STRING", {"default": "", "tooltip": "Optional .ttf/.otf path; overrides 'font'."}),
        "overlay_outputs": ("BOOLEAN", {"default": True, "tooltip": _OVERLAY_TOOLTIP}),
        "words": _words_socket(),
        start_word: _word_field(start_tip),
        "end_word": _word_field("Spoken word where it leaves (overrides end_time)."),
    }


def _run(renderer, images, width, height, fps, frames, time_offset, default_seconds, overlay_outputs, **kw):
    w, h, n = _resolve_canvas(images, width, height, frames, fps, time_offset,
                              lambda f, o: max(1, int(round(default_seconds * f))))
    return _finish(renderer(n, w, h, fps, time_offset, **kw), images, overlay_outputs, h, w)


_OUT = ("IMAGE", "IMAGE", "MASK")
_OUT_NAMES = ("composite", "overlay", "mask")


class ShortsAnimatedCounter:
    """Number that counts from A to B with easing, prefix/suffix, pop on landing, optional colour shift."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "start_value": ("FLOAT", {"default": 0.0, "min": -1e12, "max": 1e12, "step": 1.0}),
                "end_value": ("FLOAT", {"default": 42.0, "min": -1e12, "max": 1e12, "step": 1.0}),
                "decimals": ("INT", {"default": 0, "min": 0, "max": 6}),
                "prefix": ("STRING", {"default": "", "tooltip": "e.g. '$'"}),
                "suffix": ("STRING", {"default": " machines", "tooltip": "e.g. '%', ' machines'"}),
                "thousands_separator": ("BOOLEAN", {"default": True}),
                "count_start": ("FLOAT", {"default": 0.2, "min": -3600.0, "max": 3600.0, "step": 0.01,
                                          "tooltip": "Seconds when the counter appears and starts counting."}),
                "count_duration": ("FLOAT", {"default": 1.2, "min": 0.0, "max": 600.0, "step": 0.05}),
                "end_time": ("FLOAT", {"default": -1.0, "min": -1.0, "max": 3600.0, "step": 0.05,
                                       "tooltip": "Seconds when it fades out. -1 = stays to the end."}),
                "easing": (MOTION_EASINGS, {"default": "ease_out_cubic"}),
                "pop": ("BOOLEAN", {"default": True, "tooltip": "Scale bounce when the count lands."}),
                "color_shift": ("BOOLEAN", {"default": False, "tooltip": "Fade to end_color over the last 40 %."}),
                "end_color": ("STRING", {"default": VERA["red"]}),
                **_style_inputs("Archivo Black", 160, "#FFFFFF"),
                **_canvas_inputs(),
            },
            "optional": _optional_common("count_start_word", "Spoken word where counting starts (overrides count_start)."),
        }

    RETURN_TYPES, RETURN_NAMES, FUNCTION, CATEGORY = _OUT, _OUT_NAMES, "render", CATEGORY
    DESCRIPTION = "Animated counter (0 -> 42 machines, $1,400, 3%) with pop and colour shift."

    def render(self, start_value, end_value, decimals, prefix, suffix, thousands_separator, count_start,
               count_duration, end_time, easing, pop, color_shift, end_color, font, font_size, color,
               stroke_color, stroke_width, x, y, width, height, fps, frames, time_offset,
               images=None, font_path="", overlay_outputs=True, words=None, count_start_word="", end_word=""):
        warnings: list = []
        t = word_time(words, count_start_word, warnings, lead=-0.1)
        count_start = count_start if t is None else t
        t = word_time(words, end_word, warnings, lead=-0.05)
        end_time = end_time if t is None else t
        default_s = (end_time if end_time > 0 else count_start + count_duration + 1.5) - time_offset
        return with_warnings(_run(render_counter, images, width, height, fps, frames, time_offset, default_s, overlay_outputs,
                    start_value=start_value, end_value=end_value, decimals=decimals, prefix=prefix,
                    suffix=suffix, thousands=thousands_separator, count_start=count_start,
                    count_duration=count_duration, end_time=end_time, easing=easing, x=x, y=y, font=font,
                    font_size=font_size, font_path=font_path, color=color, stroke_color=stroke_color,
                    stroke_width=stroke_width, pop=pop, color_shift=color_shift, end_color=end_color),
                             warnings, "Animated Counter")


class ShortsKineticText:
    """Big word or short phrase: slam (scale down with overshoot), slide-in, or per-letter stagger pop,
    optional impact shake, hold, then fade/slide/shrink out."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "text": ("STRING", {"default": "3% USED", "multiline": True, "tooltip": "Use a new line for 2 rows."}),
                "mode": (KINETIC_MODES, {"default": "slam"}),
                "start": ("FLOAT", {"default": 0.2, "min": -3600.0, "max": 3600.0, "step": 0.01}),
                "enter_duration": ("FLOAT", {"default": 0.3, "min": 0.0, "max": 10.0, "step": 0.01}),
                "end_time": ("FLOAT", {"default": -1.0, "min": -1.0, "max": 3600.0, "step": 0.05,
                                       "tooltip": "-1 = stays to the end."}),
                "exit": (EXITS, {"default": "fade"}),
                "exit_duration": ("FLOAT", {"default": 0.3, "min": 0.0, "max": 10.0, "step": 0.01}),
                "easing": (MOTION_EASINGS, {"default": "ease_out_back"}),
                "slam_scale": ("FLOAT", {"default": 2.0, "min": 1.0, "max": 6.0, "step": 0.05}),
                "stagger": ("FLOAT", {"default": 0.05, "min": 0.0, "max": 1.0, "step": 0.01,
                                      "tooltip": "Seconds between letters (stagger mode)."}),
                "from_dir": (["left", "right"], {"default": "left"}),
                "shake": ("BOOLEAN", {"default": True, "tooltip": "Shake on impact (after the entrance)."}),
                "shake_strength": ("FLOAT", {"default": 24.0, "min": 0.0, "max": 200.0, "step": 1.0}),
                **_style_inputs("Archivo Black", 180, VERA["yellow"]),
                **_canvas_inputs(),
            },
            "optional": _optional_common(),
        }

    RETURN_TYPES, RETURN_NAMES, FUNCTION, CATEGORY = _OUT, _OUT_NAMES, "render", CATEGORY
    DESCRIPTION = "Kinetic text: slam, slide or per-letter stagger, impact shake, exit."

    def render(self, text, mode, start, enter_duration, end_time, exit, exit_duration, easing, slam_scale,
               stagger, from_dir, shake, shake_strength, font, font_size, color, stroke_color, stroke_width,
               x, y, width, height, fps, frames, time_offset, images=None, font_path="", overlay_outputs=True,
               words=None, start_word="", end_word=""):
        warnings: list = []
        t = word_time(words, start_word, warnings, lead=-0.08)
        start = start if t is None else t
        t = word_time(words, end_word, warnings)
        end_time = end_time if t is None else t
        default_s = (end_time if end_time > 0 else start + 2.5) - time_offset
        return with_warnings(_run(render_kinetic_text, images, width, height, fps, frames, time_offset, default_s,
                    overlay_outputs, text=text, mode=mode, start=start, enter_duration=enter_duration,
                    end_time=end_time, exit=exit, exit_duration=exit_duration, easing=easing, x=x, y=y,
                    font=font, font_size=font_size, font_path=font_path, color=color,
                    stroke_color=stroke_color, stroke_width=stroke_width, shake=shake,
                    shake_strength=shake_strength, slam_scale=slam_scale, stagger=stagger, from_dir=from_dir),
                             warnings, "Kinetic Text")


_BARS_EXAMPLE = """[
  {"label": "CPU used", "value": 3, "suffix": "%", "color": "#2EAA5A"},
  {"label": "Billed", "value": 100, "suffix": "%", "color": "#E5484D"}
]"""


class ShortsCostBar:
    """1-3 horizontal bars filling to a value with label + animated amount, on a white rounded card."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bars_json": ("STRING", {"multiline": True, "default": _BARS_EXAMPLE,
                                         "tooltip": "1-3 bars: label, value, suffix/prefix/decimals or fixed 'amount', color."}),
                "max_value": ("FLOAT", {"default": 100.0, "min": 0.0001, "max": 1e12, "step": 1.0,
                                        "tooltip": "Value of a full bar."}),
                "start": ("FLOAT", {"default": 0.2, "min": -3600.0, "max": 3600.0, "step": 0.01}),
                "fill_duration": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 60.0, "step": 0.05}),
                "stagger": ("FLOAT", {"default": 0.35, "min": 0.0, "max": 10.0, "step": 0.05,
                                      "tooltip": "Delay between bars."}),
                "end_time": ("FLOAT", {"default": -1.0, "min": -1.0, "max": 3600.0, "step": 0.05}),
                "easing": (MOTION_EASINGS, {"default": "ease_out_cubic"}),
                "panel": ("BOOLEAN", {"default": True, "tooltip": "White rounded card behind the bars (card style)."}),
                "panel_width": ("FLOAT", {"default": 86.0, "min": 10.0, "max": 100.0, "step": 0.5,
                                          "tooltip": "% of canvas width."}),
                "bar_height": ("INT", {"default": 48, "min": 4, "max": 400}),
                "gap": ("INT", {"default": 30, "min": 0, "max": 400}),
                "corner_radius": ("INT", {"default": 24, "min": 0, "max": 200}),
                "font": (FONT_NAMES, {"default": "Poppins ExtraBold"}),
                "font_size": ("INT", {"default": 44, "min": 8, "max": 400}),
                "label_color": ("STRING", {"default": VERA["ink"]}),
                "track_color": ("STRING", {"default": VERA["track"]}),
                "panel_color": ("STRING", {"default": VERA["surface"]}),
                "x": ("FLOAT", {"default": 50.0, "min": -50.0, "max": 150.0, "step": 0.5}),
                "y": ("FLOAT", {"default": 39.0, "min": -50.0, "max": 150.0, "step": 0.5}),
                **_canvas_inputs(),
            },
            "optional": _optional_common(),
        }

    RETURN_TYPES, RETURN_NAMES, FUNCTION, CATEGORY = _OUT, _OUT_NAMES, "render", CATEGORY
    DESCRIPTION = "Cost bars: 'CPU used 3%' vs 'Billed 100%', staggered fill, card style."

    def render(self, bars_json, max_value, start, fill_duration, stagger, end_time, easing, panel, panel_width,
               bar_height, gap, corner_radius, font, font_size, label_color, track_color, panel_color, x, y,
               width, height, fps, frames, time_offset, images=None, font_path="", overlay_outputs=True,
               words=None, start_word="", end_word=""):
        warnings: list = []
        t = word_time(words, start_word, warnings, lead=-0.1)
        start = start if t is None else t
        t = word_time(words, end_word, warnings)
        end_time = end_time if t is None else t
        default_s = (end_time if end_time > 0 else start + fill_duration + 2.5) - time_offset
        return with_warnings(_run(render_cost_bars, images, width, height, fps, frames, time_offset, default_s,
                    overlay_outputs, bars=bars_json, max_value=max_value, start=start,
                    fill_duration=fill_duration, stagger=stagger, end_time=end_time, easing=easing, x=x, y=y,
                    panel_width=panel_width, bar_height=bar_height, gap=gap, corner_radius=corner_radius,
                    panel=panel, font=font, font_size=font_size, font_path=font_path, label_color=label_color,
                    track_color=track_color, panel_color=panel_color),
                             warnings, "Cost Bar")


NODE_CLASS_MAPPINGS = {
    "ShortsAnimatedZoom": ShortsAnimatedZoom,
    "ShortsAnimatedIcons": ShortsAnimatedIcons,
    "ShortsAnimatedCounter": ShortsAnimatedCounter,
    "ShortsKineticText": ShortsKineticText,
    "ShortsCostBar": ShortsCostBar,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "ShortsAnimatedZoom": "Animated Zoom",
    "ShortsAnimatedIcons": "Animated Icons",
    "ShortsAnimatedCounter": "Animated Counter",
    "ShortsKineticText": "Kinetic Text",
    "ShortsCostBar": "Cost Bar",
}
