"""ComfyUI nodes for the ShortsKit cards group (category ShortsKit/Cards).

Static cards (Story Card, Alert) output IMAGE + MASK + SHORTS_CARD. The SHORTS_CARD socket plugs into
Animated Icons (card_1..card_4) so cards can be placed and timed like icons. MASK = card opacity
(1 = card), the same convention as every ShortsKit overlay mask.

Motion cards output composite / overlay / mask like Cost Bar and Counter.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

from . import build as B
from .motion import card_frames, q, ramp
from .render import ALERT_STYLES, SEVERITIES, STORY_LAYOUTS
from ..common.word_lookup import lookup_word
from ..common.words_type import WORDS_TYPE, words_list
from ..motion.easing import ease
from ..motion.icons import IN_ANIMS, OUT_ANIMS
from ..motion.nodes import _OVERLAY_TOOLTIP, _canvas_inputs, _finish, _resolve_canvas, with_warnings
from ..motion.overlay import frames_to_tensors

CATEGORY = "ShortsKit/Cards"
CARD_TYPE = "SHORTS_CARD"
STAYS = 1.0e9  # end time when a card stays to the end of the clip

_ACCENT_TIP = "Accent colour: auto (card default), yellow, green, red, ink, white or #RRGGBB."
_WORDS_TIP = "Transcript (WORDS) from Load Sequence, Load Words or Fix Words; word fields use it for timing."


def make_card(rgba: Image.Image, name: str, kind: str, params: dict) -> dict:
    """SHORTS_CARD value: a plain dict with the RGBA pixels."""
    return {"rgba": np.asarray(rgba.convert("RGBA"), dtype=np.uint8).copy(), "name": name, "kind": kind,
            "params": dict(params)}


def card_image(card: dict) -> Image.Image:
    return Image.fromarray(np.asarray(card["rgba"], dtype=np.uint8), "RGBA")


def word_at(words, ref: str, warnings: list, lead: float = 0.0):
    """Start of a spoken word (+ lead); None when ref is empty or no transcript is connected."""
    ref = str(ref or "").strip()
    if not ref:
        return None
    if not words_list(words):
        warnings.append(f"Word '{ref}' ignored: connect words (Load Sequence / Load Words) to time on speech.")
        return None
    hit = lookup_word(words_list(words), ref)
    if hit.warning:
        warnings.append(hit.warning)
    return hit.start + lead


def _static_outputs(sprite: Image.Image):
    img, mask = frames_to_tensors([sprite])
    return img, mask


def _size_inputs(width: int) -> dict:
    return {
        "card_width": ("INT", {"default": width, "min": 200, "max": 1080, "step": 2,
                               "tooltip": "Card face width in px at 1080-wide design size."}),
        "scale": ("FLOAT", {"default": 1.0, "min": 0.1, "max": 4.0, "step": 0.05,
                            "tooltip": "Output size multiplier (static image)."}),
    }


def _place_inputs(y: float, anim_in: str = "pop", anim_out: str = "fade", start: float = 0.3) -> dict:
    return {
        "x": ("FLOAT", {"default": 50.0, "min": -50.0, "max": 150.0, "step": 0.5, "tooltip": "Centre, % of width."}),
        "y": ("FLOAT", {"default": y, "min": -50.0, "max": 150.0, "step": 0.5,
                        "tooltip": "Centre, % of height. Default sits in the TikTok safe zone above Vera's head."}),
        "scale": ("FLOAT", {"default": 1.0, "min": 0.1, "max": 4.0, "step": 0.05,
                            "tooltip": "Card size; 1.0 = design size on a 1080-wide canvas."}),
        "anim_in": (IN_ANIMS, {"default": anim_in}),
        "anim_out": (OUT_ANIMS, {"default": anim_out}),
        "start": ("FLOAT", {"default": start, "min": -3600.0, "max": 3600.0, "step": 0.05,
                            "tooltip": "Seconds when the card appears (start_word overrides)."}),
        "end_time": ("FLOAT", {"default": -1.0, "min": -1.0, "max": 3600.0, "step": 0.05,
                               "tooltip": "Seconds when it leaves. -1 = stays to the end (end_word overrides)."}),
    }


def _optional_motion() -> dict:
    return {
        "images": ("IMAGE", {"tooltip": "Footage to draw on. Size and frame count follow it."}),
        "overlay_outputs": ("BOOLEAN", {"default": True, "tooltip": _OVERLAY_TOOLTIP}),
        "words": (WORDS_TYPE, {"tooltip": _WORDS_TIP}),
        "start_word": ("STRING", {"default": "", "tooltip": "Spoken word where the card appears (overrides start)."}),
        "end_word": ("STRING", {"default": "", "tooltip": "Spoken word where it leaves (overrides end_time)."}),
    }


def _envelope(words, start, end_time, start_word, end_word, warnings):
    t = word_at(words, start_word, warnings, lead=-0.1)
    t0 = float(start) if t is None else t
    t = word_at(words, end_word, warnings)
    t1 = (float(end_time) if end_time > 0 else STAYS) if t is None else t
    return t0, t1


def _render_motion(sprite_at, events_end, t0, t1, kw, warnings, name):
    """Shared tail of every motion card node."""
    images, width, height = kw.get("images"), kw["width"], kw["height"]
    fps, frames, offset = float(kw["fps"]), int(kw["frames"]), float(kw["time_offset"])
    default_end = (t1 if t1 < STAYS else max(events_end, t0) + 1.5)
    w, h, n = _resolve_canvas(images, width, height, frames, fps, offset,
                              lambda f, o: max(1, int(round((default_end - o) * f))))
    it = card_frames(n, w, h, fps, offset, sprite_at, t0, t1, kw["x"], kw["y"], kw["scale"],
                     kw["anim_in"], kw["anim_out"])
    return with_warnings(_finish(it, images, kw.get("overlay_outputs", True), h, w), warnings, name)


_OUT = ("IMAGE", "IMAGE", "MASK")
_OUT_NAMES = ("composite", "overlay", "mask")


# ---- static -------------------------------------------------------------------------------

class ShortsStoryCard:
    """Story beat card: a big number, a hook, a pill, a fix, a punchline or a call to action."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "layout": (STORY_LAYOUTS, {"default": "number",
                                           "tooltip": "number = big value + label + band; hook = big title; "
                                                      "pill = chip; fix = header band + text; punch = dark card; "
                                                      "cta = call to action."}),
                "title": ("STRING", {"default": "machines", "tooltip": "Main text (label under the number)."}),
                "value": ("STRING", {"default": "42", "tooltip": "Big value (number, punch), header (fix) or "
                                                                 "arrow text (cta)."}),
                "subtitle": ("STRING", {"default": "billed by the hour", "tooltip": "Band / second line."}),
                "icon": ("STRING", {"default": "", "tooltip": "Optional: fa-server-plate (icon folders) or an "
                                                              "emoji (emoji:🔥)."}),
                "accent": ("STRING", {"default": "auto", "tooltip": _ACCENT_TIP}),
                **_size_inputs(840),
            },
        }

    RETURN_TYPES = ("IMAGE", "MASK", CARD_TYPE)
    RETURN_NAMES = ("image", "mask", "card")
    FUNCTION = "render"
    CATEGORY = CATEGORY
    DESCRIPTION = "Static story card (RGBA, trimmed). Plug 'card' into Animated Icons to animate it."

    def render(self, layout, title, value, subtitle, icon, accent, card_width, scale):
        warnings: list = []
        params = dict(layout=layout, title=title, value=value, subtitle=subtitle, icon=icon, accent=accent,
                      card_width=card_width, scale=scale)
        sprite = B.final_card("ShortsStoryCard", params, warnings)
        img, mask = _static_outputs(sprite)
        card = make_card(sprite, f"Story: {value or title}".strip(), "story", params)
        return with_warnings((img, mask, card), warnings, "Story Card")


class ShortsAlertCard:
    """Alert / notification card (toast or phone banner)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "title": ("STRING", {"default": "Cost anomaly"}),
                "body": ("STRING", {"default": "+85%", "tooltip": "Big line (toast) or message (banner)."}),
                "time": ("STRING", {"default": "vs last month", "tooltip": "Small text on the right ('now', '2m')."}),
                "severity": (SEVERITIES, {"default": "warn",
                                          "tooltip": "info = yellow dot, warn = warning sign, critical = red."}),
                "style": (ALERT_STYLES, {"default": "toast",
                                         "tooltip": "toast = card with side bar; banner = phone notification."}),
                "icon": ("STRING", {"default": "", "tooltip": "Optional icon replacing the badge (fa-… or emoji)."}),
                "accent": ("STRING", {"default": "auto", "tooltip": _ACCENT_TIP}),
                **_size_inputs(840),
            },
        }

    RETURN_TYPES = ("IMAGE", "MASK", CARD_TYPE)
    RETURN_NAMES = ("image", "mask", "card")
    FUNCTION = "render"
    CATEGORY = CATEGORY
    DESCRIPTION = "Static alert / notification card (RGBA, trimmed). Plug 'card' into Animated Icons."

    def render(self, title, body, time, severity, style, icon, accent, card_width, scale):
        warnings: list = []
        params = dict(title=title, body=body, time=time, severity=severity, style=style, icon=icon,
                      accent=accent, card_width=card_width, scale=scale)
        sprite = B.final_card("ShortsAlertCard", params, warnings)
        img, mask = _static_outputs(sprite)
        card = make_card(sprite, f"Alert: {title}", "alert", params)
        return with_warnings((img, mask, card), warnings, "Alert Card")


class ShortsCardFromImage:
    """Any RGBA picture as a card for Animated Icons (e.g. a PNG from Load Image)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "image": ("IMAGE",),
                "name": ("STRING", {"default": "custom card"}),
                "invert_mask": ("BOOLEAN", {"default": True,
                                            "tooltip": "Load Image gives MASK = transparency (1 = hole): keep on. "
                                                       "Turn off for ShortsKit masks (1 = visible)."}),
            },
            "optional": {"mask": ("MASK",)},
        }

    RETURN_TYPES = (CARD_TYPE,)
    RETURN_NAMES = ("card",)
    FUNCTION = "build"
    CATEGORY = CATEGORY
    DESCRIPTION = "Wrap an IMAGE (+ optional MASK) as a SHORTS_CARD for Animated Icons."

    def build(self, image, name, invert_mask, mask=None):
        rgb = (image[0].clamp(0, 1).cpu().numpy() * 255.0 + 0.5).astype(np.uint8)
        if mask is not None:
            m = mask[0].clamp(0, 1).cpu().numpy()
            if invert_mask:
                m = 1.0 - m
            if m.shape != rgb.shape[:2]:
                m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize((rgb.shape[1], rgb.shape[0])),
                               dtype=np.float32) / 255.0
            a = (m * 255.0 + 0.5).astype(np.uint8)
        else:
            a = np.full(rgb.shape[:2], 255, np.uint8)
        im = Image.fromarray(np.dstack([rgb, a]), "RGBA")
        return (make_card(im, name, "image", {}),)


# ---- motion -------------------------------------------------------------------------------

class ShortsRunTimer:
    """Clock badge: static card, or a clock that runs between start_word and end_word ('billed: 37h')."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "mode": (["motion", "static"], {"default": "motion",
                                                "tooltip": "static = one card image (also on 'card'); "
                                                           "motion = frames with a running clock."}),
                "start_clock": ("STRING", {"default": "FRI 23:00", "tooltip": "Clock at the start: 'FRI 23:00'."}),
                "hours": ("FLOAT", {"default": 37.0, "min": 0.0, "max": 10000.0, "step": 0.5,
                                    "tooltip": "Hours the clock advances."}),
                "label": ("STRING", {"default": "billed: {h}h", "tooltip": "{h} = hours elapsed so far."}),
                "count_duration": ("FLOAT", {"default": 2.0, "min": 0.05, "max": 600.0, "step": 0.05,
                                             "tooltip": "Seconds the clock runs (when end_word is empty)."}),
                "easing": (["ease_in_out", "linear", "ease_out_cubic", "ease_in"], {"default": "ease_in_out"}),
                "accent": ("STRING", {"default": "auto", "tooltip": _ACCENT_TIP}),
                "card_width": ("INT", {"default": 620, "min": 300, "max": 1080, "step": 2}),
                **_place_inputs(22.0),
                **_canvas_inputs(),
            },
            "optional": {**_optional_motion(),
                         "hold_word": ("STRING", {"default": "", "tooltip": "Spoken word where the card leaves "
                                                                            "(end_word = where the clock stops)."})},
        }

    RETURN_TYPES = _OUT + (CARD_TYPE,)
    RETURN_NAMES = _OUT_NAMES + ("card",)
    FUNCTION = "render"
    CATEGORY = CATEGORY
    DESCRIPTION = "Run timer card: 'FRI 23:00 → SUN 12:00, billed: 37h'. Static or animated."

    def render(self, mode, start_clock, hours, label, count_duration, easing, accent, card_width, x, y, scale,
               anim_in, anim_out, start, end_time, width, height, fps, frames, time_offset, images=None,
               overlay_outputs=True, words=None, start_word="", end_word="", hold_word=""):
        warnings: list = []
        params = dict(start_clock=start_clock, hours=hours, label=label, accent=accent, card_width=card_width)
        final = B.finish(B.timer(params, 1.0), {"scale": scale})
        card = make_card(final, f"Timer: {start_clock}", "timer", params)
        if mode == "static":
            img, mask = _static_outputs(final)
            return with_warnings((img, img, mask, card), warnings, "Run Timer")
        t = word_at(words, start_word, warnings, lead=-0.1)
        t0 = float(start) if t is None else t
        c0 = t0 + 0.35
        t = word_at(words, end_word, warnings)
        c1 = c0 + float(count_duration) if t is None else max(c0 + 0.05, t)
        t = word_at(words, hold_word, warnings)
        t1 = (float(end_time) if end_time > 0 else STAYS) if t is None else t

        def sprite_at(tt):
            frac = ease(max(0.0, min(1.0, (tt - c0) / (c1 - c0))), easing)
            minute = round(frac * float(hours) * 60.0)
            return minute, lambda: B.timer(params, minute / (float(hours) * 60.0) if hours else 1.0)

        result = _render_motion(sprite_at, c1, t0, t1, dict(locals(), **{"images": images}), warnings, "Run Timer")
        if isinstance(result, dict):
            result["result"] = result["result"] + (card,)
            return result
        return result + (card,)


class ShortsInvoiceCard:
    """Invoice / receipt: lines appear on their words, then the total, then a stamp."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "header": ("STRING", {"default": "CLOUD INVOICE"}),
                "meta_left": ("STRING", {"default": "MON 9:00"}),
                "meta_right": ("STRING", {"default": "INV-04"}),
                "lines": ("STRING", {"multiline": True,
                                     "default": "Control planes x14 = $1,022 @ control\n"
                                                "Worker nodes x42 = $3,780 @ machines\n"
                                                "Idle load balancers x6 = $414 @ hour",
                                     "tooltip": "One per line: 'label xQTY = amount @ word'. Qty and '@ word' "
                                                "are optional."}),
                "total": ("STRING", {"default": "$5,216"}),
                "total_word": ("STRING", {"default": "", "tooltip": "Spoken word where the total appears."}),
                "stamp_text": ("STRING", {"default": "PAST DUE", "tooltip": "Empty = no stamp."}),
                "stamp_word": ("STRING", {"default": "", "tooltip": "Spoken word where the stamp slams down."}),
                "line_stagger": ("FLOAT", {"default": 0.45, "min": 0.0, "max": 10.0, "step": 0.05,
                                           "tooltip": "Seconds between lines without a word."}),
                "accent": ("STRING", {"default": "auto", "tooltip": _ACCENT_TIP}),
                "card_width": ("INT", {"default": 780, "min": 400, "max": 1080, "step": 2}),
                **_place_inputs(29.5),
                **_canvas_inputs(),
            },
            "optional": _optional_motion(),
        }

    RETURN_TYPES, RETURN_NAMES, FUNCTION, CATEGORY = _OUT, _OUT_NAMES, "render", CATEGORY
    DESCRIPTION = "Animated invoice: lines on spoken words, total, PAST DUE stamp."

    def render(self, header, meta_left, meta_right, lines, total, total_word, stamp_text, stamp_word,
               line_stagger, accent, card_width, x, y, scale, anim_in, anim_out, start, end_time, width, height,
               fps, frames, time_offset, images=None, overlay_outputs=True, words=None, start_word="",
               end_word=""):
        warnings: list = []
        params = dict(header=header, meta_left=meta_left, meta_right=meta_right, lines=lines, total=total,
                      stamp_text=stamp_text, accent=accent, card_width=card_width)
        t0, t1 = _envelope(words, start, end_time, start_word, end_word, warnings)
        parsed = B.invoice_lines(params, warnings)
        times, prev = [], t0 + 0.25
        for i, ln in enumerate(parsed):
            t = word_at(words, ln.word, warnings, lead=-0.05)
            prev = (prev + (line_stagger if i else 0.0)) if t is None else t
            times.append(prev)
        t = word_at(words, total_word, warnings, lead=-0.05)
        t_total = (prev + line_stagger) if t is None else t
        t = word_at(words, stamp_word, warnings, lead=-0.05)
        t_stamp = (t_total + 0.6) if t is None else t

        def sprite_at(tt):
            la = tuple(q(ramp(tt, ti)) for ti in times)
            ta = q(ramp(tt, t_total)) if total else 0.0
            sp = q(ramp(tt, t_stamp, 0.25, "linear")) if stamp_text else 0.0
            return (la, ta, sp), lambda: B.invoice(params, list(la), ta, sp)

        end = max([t_stamp if stamp_text else t_total] + times)
        return _render_motion(sprite_at, end + 0.3, t0, t1, locals(), warnings, "Invoice Card")


class ShortsBeforeAfterCard:
    """Before / after comparison: split (after fades in) or reveal (divider sweeps)."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "title": ("STRING", {"default": "", "tooltip": "Optional header bar."}),
                "before_label": ("STRING", {"default": "BEFORE"}),
                "before_value": ("STRING", {"default": "3"}),
                "before_unit": ("STRING", {"default": "nodes"}),
                "after_label": ("STRING", {"default": "AFTER"}),
                "after_value": ("STRING", {"default": "80"}),
                "after_unit": ("STRING", {"default": "nodes"}),
                "mode": (["split", "reveal"], {"default": "split",
                                               "tooltip": "split = both halves, AFTER fades in; reveal = the "
                                                          "divider sweeps to uncover AFTER."}),
                "reveal_word": ("STRING", {"default": "", "tooltip": "Spoken word where AFTER appears."}),
                "reveal_delay": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 600.0, "step": 0.05,
                                           "tooltip": "Seconds after start when AFTER appears (no reveal_word)."}),
                "accent": ("STRING", {"default": "auto", "tooltip": _ACCENT_TIP + " Colours the AFTER side."}),
                "card_width": ("INT", {"default": 840, "min": 400, "max": 1080, "step": 2}),
                **_place_inputs(24.6),
                **_canvas_inputs(),
            },
            "optional": _optional_motion(),
        }

    RETURN_TYPES, RETURN_NAMES, FUNCTION, CATEGORY = _OUT, _OUT_NAMES, "render", CATEGORY
    DESCRIPTION = "Animated before/after card (split or reveal)."

    def render(self, title, before_label, before_value, before_unit, after_label, after_value, after_unit, mode,
               reveal_word, reveal_delay, accent, card_width, x, y, scale, anim_in, anim_out, start, end_time,
               width, height, fps, frames, time_offset, images=None, overlay_outputs=True, words=None,
               start_word="", end_word=""):
        warnings: list = []
        params = dict(title=title, before_label=before_label, before_value=before_value, before_unit=before_unit,
                      after_label=after_label, after_value=after_value, after_unit=after_unit, accent=accent,
                      card_width=card_width)
        t0, t1 = _envelope(words, start, end_time, start_word, end_word, warnings)
        t = word_at(words, reveal_word, warnings, lead=-0.05)
        tr = (t0 + float(reveal_delay)) if t is None else t

        def sprite_at(tt):
            if mode == "reveal":
                d = q(1.0 - 0.5 * ramp(tt, tr, 0.45, "ease_in_out"))
                return ("r", d), lambda: B.before_after(params, divider=d)
            a = q(ramp(tt, tr, 0.3))
            return ("s", a), lambda: B.before_after(params, after_alpha=a)

        return _render_motion(sprite_at, tr + 0.5, t0, t1, locals(), warnings, "Before / After")


class ShortsChecklistCard:
    """Checklist: one box ticks per spoken word ('Share clusters @ share')."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "title": ("STRING", {"default": "FIXES"}),
                "items": ("STRING", {"multiline": True,
                                     "default": "Share clusters @ share\nCap idle nodes @ idle\n"
                                                "Autoscale to zero @ zero",
                                     "tooltip": "3-5 items, one per line: 'label @ word' ('@ word' optional)."}),
                "tick_stagger": ("FLOAT", {"default": 0.6, "min": 0.0, "max": 10.0, "step": 0.05,
                                           "tooltip": "Seconds between ticks without a word."}),
                "accent": ("STRING", {"default": "auto", "tooltip": _ACCENT_TIP}),
                "card_width": ("INT", {"default": 840, "min": 400, "max": 1080, "step": 2}),
                **_place_inputs(25.0),
                **_canvas_inputs(),
            },
            "optional": _optional_motion(),
        }

    RETURN_TYPES, RETURN_NAMES, FUNCTION, CATEGORY = _OUT, _OUT_NAMES, "render", CATEGORY
    DESCRIPTION = "Animated checklist: boxes tick on spoken words."

    def render(self, title, items, tick_stagger, accent, card_width, x, y, scale, anim_in, anim_out, start,
               end_time, width, height, fps, frames, time_offset, images=None, overlay_outputs=True, words=None,
               start_word="", end_word=""):
        warnings: list = []
        params = dict(title=title, items=items, accent=accent, card_width=card_width)
        t0, t1 = _envelope(words, start, end_time, start_word, end_word, warnings)
        rows = B.parse_items(items, warnings)
        times, prev = [], t0 + 0.6
        for i, (_, word) in enumerate(rows):
            t = word_at(words, word, warnings, lead=-0.05)
            prev = (prev + (tick_stagger if i else 0.0)) if t is None else t
            times.append(prev)

        def sprite_at(tt):
            ticks = tuple(q(ease(ramp(tt, ti, 0.25, "linear"), "ease_out_back")) if tt > ti else 0.0
                          for ti in times)
            return ticks, lambda: B.checklist(params, list(ticks))

        return _render_motion(sprite_at, max(times or [t0]) + 0.3, t0, t1, locals(), warnings, "Checklist")


class ShortsSeriesProgress:
    """Series pill + chapter progress bar over the whole sequence."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "series": ("STRING", {"default": "Vera the CTO"}),
                "episode": ("STRING", {"default": "ep04"}),
                "chapters": ("STRING", {"default": "BILL|FIX", "tooltip": "Chapter labels separated by |."}),
                "chapter_words": ("STRING", {"default": "", "tooltip": "Spoken words where chapters 2, 3... start, "
                                                                       "separated by | (e.g. 'single'). "
                                                                       "Empty = linear progress."}),
                "accent": ("STRING", {"default": "auto", "tooltip": _ACCENT_TIP}),
                "bar_width": ("INT", {"default": 520, "min": 120, "max": 1000, "step": 2}),
                **_place_inputs(16.0, anim_in="fade", anim_out="none", start=0.0),
                **_canvas_inputs(),
            },
            "optional": _optional_motion(),
        }

    RETURN_TYPES, RETURN_NAMES, FUNCTION, CATEGORY = _OUT, _OUT_NAMES, "render", CATEGORY
    DESCRIPTION = "Series name + episode pill with a chapter progress bar (top of the frame, safe zone)."

    def render(self, series, episode, chapters, chapter_words, accent, bar_width, x, y, scale, anim_in, anim_out,
               start, end_time, width, height, fps, frames, time_offset, images=None, overlay_outputs=True,
               words=None, start_word="", end_word=""):
        warnings: list = []
        params = dict(series=series, episode=episode, chapters=chapters, accent=accent, bar_width=bar_width)
        t0, t1 = _envelope(words, start, end_time, start_word, end_word, warnings)
        names = B.parse_chapters(chapters) or [""]
        n_ch = len(names)
        # Clip end: images length, frames, or end_time.
        if images is not None:
            clip_end = float(time_offset) + images.shape[0] / float(fps)
        elif frames > 0:
            clip_end = float(time_offset) + frames / float(fps)
        else:
            clip_end = t1 if t1 < STAYS else t0 + 10.0
        refs = [r.strip() for r in str(chapter_words or "").split("|") if r.strip()]
        bounds = None
        if refs:
            starts = [word_at(words, r, warnings) for r in refs[: n_ch - 1]]
            if all(s is not None for s in starts) and len(starts) == n_ch - 1:
                bounds = [t0] + starts + [clip_end]
            elif refs:
                warnings.append("chapter_words: not enough words found; progress is linear.")

        def progress(tt):
            if bounds is None:
                return max(0.0, min(1.0, (tt - t0) / max(1e-6, clip_end - t0)))
            for k in range(n_ch):
                a, b = bounds[k], bounds[k + 1]
                if tt < b or k == n_ch - 1:
                    return max(0.0, min(1.0, (k + max(0.0, min(1.0, (tt - a) / max(1e-6, b - a)))) / n_ch))
            return 1.0

        def sprite_at(tt):
            p = round(progress(tt), 3)
            active = min(n_ch - 1, int(p * n_ch - 1e-9)) if p > 0 else 0
            return (p, active), lambda: B.series(params, p, active)

        return _render_motion(sprite_at, clip_end, t0, t1, locals(), warnings, "Series Progress")


class ShortsTeamChat:
    """Team chat card: 2-4 bubbles pop in on their words ('A: did you see the invoice? @ invoice')."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "title": ("STRING", {"default": "Team chat"}),
                "messages": ("STRING", {"multiline": True,
                                        "default": "A: did you see the invoice? @ invoice\n"
                                                   "S: the weekend one?\nA: up 85% vs last month",
                                        "tooltip": "One bubble per line: 'Speaker: text @ word'. The first speaker "
                                                   "gets the accent avatar."}),
                "bubble_stagger": ("FLOAT", {"default": 0.8, "min": 0.0, "max": 10.0, "step": 0.05,
                                             "tooltip": "Seconds between bubbles without a word."}),
                "accent": ("STRING", {"default": "auto", "tooltip": _ACCENT_TIP}),
                "card_width": ("INT", {"default": 780, "min": 400, "max": 1080, "step": 2}),
                **_place_inputs(23.0),
                **_canvas_inputs(),
            },
            "optional": _optional_motion(),
        }

    RETURN_TYPES, RETURN_NAMES, FUNCTION, CATEGORY = _OUT, _OUT_NAMES, "render", CATEGORY
    DESCRIPTION = "Animated team chat bubbles timed on spoken words."

    def render(self, title, messages, bubble_stagger, accent, card_width, x, y, scale, anim_in, anim_out, start,
               end_time, width, height, fps, frames, time_offset, images=None, overlay_outputs=True, words=None,
               start_word="", end_word=""):
        warnings: list = []
        params = dict(title=title, messages=messages, accent=accent, card_width=card_width)
        t0, t1 = _envelope(words, start, end_time, start_word, end_word, warnings)
        msgs = B.R.parse_chat(messages)[: B.MAX_ITEMS]
        times, prev = [], t0 + 0.35
        for i, m in enumerate(msgs):
            t = word_at(words, m.word, warnings, lead=-0.05)
            prev = (prev + (bubble_stagger if i else 0.0)) if t is None else t
            times.append(prev)

        def sprite_at(tt):
            shown = tuple(q(ramp(tt, ti)) for ti in times)
            return shown, lambda: B.chat(params, list(shown), warnings)

        return _render_motion(sprite_at, max(times or [t0]) + 0.3, t0, t1, locals(), warnings, "Team Chat")


NODE_CLASS_MAPPINGS = {
    "ShortsStoryCard": ShortsStoryCard,
    "ShortsAlertCard": ShortsAlertCard,
    "ShortsCardFromImage": ShortsCardFromImage,
    "ShortsRunTimer": ShortsRunTimer,
    "ShortsInvoiceCard": ShortsInvoiceCard,
    "ShortsBeforeAfterCard": ShortsBeforeAfterCard,
    "ShortsChecklistCard": ShortsChecklistCard,
    "ShortsSeriesProgress": ShortsSeriesProgress,
    "ShortsTeamChat": ShortsTeamChat,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "ShortsStoryCard": "Story Card",
    "ShortsAlertCard": "Alert Card",
    "ShortsCardFromImage": "Card from Image",
    "ShortsRunTimer": "Run Timer",
    "ShortsInvoiceCard": "Invoice Card",
    "ShortsBeforeAfterCard": "Before / After Card",
    "ShortsChecklistCard": "Checklist Card",
    "ShortsSeriesProgress": "Series + Progress",
    "ShortsTeamChat": "Team Chat Card",
}
