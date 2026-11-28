"""Caption style model and ASS colour helpers."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, fields, replace
from typing import Any, Mapping

# ASS colour is &HAABBGGRR (alpha, blue, green, red). Alpha 00 = opaque, FF = transparent.


def _clamp_byte(value: int) -> int:
    return max(0, min(255, int(value)))


def parse_hex_colour(value: str) -> tuple[int, int, int, int]:
    """Return (a, r, g, b) with a=0 meaning opaque.

    Accepts #RGB, #RRGGBB, #AARRGGBB, RRGGBB, or an existing &HAABBGGRR tag.
    """
    raw = (value or "").strip()
    if not raw:
        return (0, 255, 255, 255)
    if raw.startswith("&H") or raw.startswith("&h"):
        hexpart = raw[2:].rstrip("&")
        hexpart = hexpart.zfill(8)[-8:]
        a = int(hexpart[0:2], 16)
        b = int(hexpart[2:4], 16)
        g = int(hexpart[4:6], 16)
        r = int(hexpart[6:8], 16)
        return (a, r, g, b)
    h = raw[1:] if raw.startswith("#") else raw
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) == 6:
        r = int(h[0:2], 16)
        g = int(h[2:4], 16)
        b = int(h[4:6], 16)
        return (0, r, g, b)
    if len(h) == 8:
        a = int(h[0:2], 16)
        r = int(h[2:4], 16)
        g = int(h[4:6], 16)
        b = int(h[6:8], 16)
        return (a, r, g, b)
    raise ValueError(f"Unrecognised colour: {value!r}")


def hex_to_ass(colour: str, opacity: float | None = None) -> str:
    """Convert a CSS-like colour to an ASS &HAABBGGRR tag.

    opacity is 0..1 (1 = fully opaque). When omitted, the colour's own alpha
    is kept (and treated as opaque if the input had no alpha).
    """
    a, r, g, b = parse_hex_colour(colour)
    if opacity is not None:
        op = max(0.0, min(1.0, float(opacity)))
        a = _clamp_byte(round((1.0 - op) * 255))
    return f"&H{a:02X}{b:02X}{g:02X}{r:02X}"


def opacity_to_ass_alpha(opacity: float) -> str:
    """Return an &HAA& alpha tag (00 opaque, FF transparent) from 0..1 opacity."""
    op = max(0.0, min(1.0, float(opacity)))
    a = _clamp_byte(round((1.0 - op) * 255))
    return f"&H{a:02X}&"


@dataclass
class CaptionStyle:
    """All visual and grouping options for a caption render.

    Colours are CSS hex (#RRGGBB). Set margin_v to a non-negative int to pin
    the ASS MarginV directly; otherwise it is derived from anchor_pct so the
    top of the line sits around that percentage of the frame height.
    """

    font_name: str = "Montserrat"
    font_size: int = 100
    bold: bool = True
    italic: bool = False
    text_colour: str = "#FFFFFF"
    highlight_colour: str = "#FFD400"
    highlight_palette: str = ""  # comma-separated colours; empty = use highlight_colour only
    palette_cycle: str = "word"  # word | group
    keywords: str = ""  # comma or newline separated; always emphasised
    keyword_colour: str = "#FF3B30"
    keyword_scale: int = 0  # 0 or 100 = no extra scale; e.g. 110 = 10% bigger
    auto_keywords_numbers: bool = False
    inactive_colour: str = ""  # when set, non-current words in the line use this (Spotlight)
    outline_colour: str = "#000000"
    shadow_colour: str = "#000000"
    outline: float = 9.0
    shadow: float = 2.0
    spacing: float = 1.0
    blur: float = 0.0
    play_res_x: int = 1080
    play_res_y: int = 1920
    alignment: int = 2
    margin_l: int = 70
    margin_r: int = 70
    margin_v: int | None = None
    anchor_pct: float = 78.0
    pos_x_pct: float = 50.0  # horizontal centre of the line, 0 = left, 50 = centre
    letter_case: str = "as_is"  # as_is | upper | lower
    min_words: int = 2
    max_words: int = 4
    max_chars: int = 18
    pause_gap: float = 0.35
    box: bool = False
    box_colour: str = "#000000"
    box_opacity: float = 0.7
    box_padding: float = 16.0
    highlight_mode: str = "current"  # current | karaoke | none
    animation: str = "none"  # none | pop | fade
    reveal_mode: str = "group"  # group | word
    glow: bool = False
    glow_colour: str = "#FF2BD6"
    glow_radius: float = 8.0
    hold_last: float = 0.12
    pop_scale: int = 114
    fade_ms: int = 80

    def line_height(self) -> int:
        """Approximate line height in PlayRes pixels (font + box/outline)."""
        return int(
            self.font_size * 1.2
            + (self.box_padding * 2 if self.box else self.outline * 2)
        )

    def resolved_margin_v(self) -> int:
        if self.margin_v is not None and int(self.margin_v) >= 0:
            return int(self.margin_v)
        top = self.play_res_y * (float(self.anchor_pct) / 100.0)
        bottom = top + self.line_height()
        return max(0, int(round(self.play_res_y - bottom)))

    def alignment_point(self) -> tuple[int, int]:
        """ASS Alignment 2 (bottom-centre) point in PlayRes pixels."""
        x = int(round(self.play_res_x * float(self.pos_x_pct) / 100.0))
        y = int(round(self.play_res_y * float(self.anchor_pct) / 100.0 + self.line_height()))
        return x, y

    def apply_case(self, text: str) -> str:
        mode = (self.letter_case or "as_is").lower()
        if mode in ("upper", "uppercase"):
            return text.upper()
        if mode in ("lower", "lowercase"):
            return text.lower()
        return text

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> "CaptionStyle":
        if not data:
            return cls()
        allowed = {f.name for f in fields(cls)}
        clean = {k: v for k, v in data.items() if k in allowed and k != "name"}
        if isinstance(clean.get("highlight_palette"), (list, tuple)):
            clean["highlight_palette"] = ",".join(str(c).strip() for c in clean["highlight_palette"] if str(c).strip())
        if isinstance(clean.get("keywords"), (list, tuple)):
            clean["keywords"] = ",".join(str(c).strip() for c in clean["keywords"] if str(c).strip())
        if "auto_keywords_numbers" in clean and isinstance(clean["auto_keywords_numbers"], str):
            clean["auto_keywords_numbers"] = clean["auto_keywords_numbers"].strip().lower() in {"1", "true", "yes", "on"}
        # JSON null for margin_v is fine; skip unknown extras such as id/description.
        return cls(**clean)


# Values that mean "leave the preset / base style unchanged".
_UNSET_STRINGS = {"", "from preset", "from_preset", "default", "auto", "none-override"}


def is_unset(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and value.strip().lower() in _UNSET_STRINGS:
        return True
    return False


def apply_overrides(base: CaptionStyle, **overrides: Any) -> CaptionStyle:
    """Return a copy of base with any provided, non-unset overrides applied.

    Numeric overrides of 0 (font_size, max_words, anchor_pct) or -1
    (outline, shadow, box_opacity, box_padding, pos_x_pct) are treated
    as unset so a ComfyUI widget can default to "use the preset".
    pos_x_pct uses -1 as unset because 0 is a valid left-edge position.
    """
    current = base.to_dict()
    bool_fields = {"bold", "italic", "box", "glow", "auto_keywords_numbers"}
    minus_one_unset = {
        "outline",
        "shadow",
        "box_opacity",
        "box_padding",
        "blur",
        "glow_radius",
        "margin_v",
        "spacing",
        "hold_last",
        "keyword_scale",
        "pos_x_pct",
    }
    zero_unset = {"font_size", "max_words", "min_words", "max_chars", "anchor_pct", "pop_scale", "fade_ms"}

    for key, value in overrides.items():
        if key not in current:
            continue
        if is_unset(value):
            continue
        if key in minus_one_unset and isinstance(value, (int, float)) and value < 0:
            continue
        if key in zero_unset and isinstance(value, (int, float)) and value == 0:
            continue
        if key in bool_fields and isinstance(value, str):
            low = value.strip().lower()
            if low in ("on", "true", "yes", "1"):
                value = True
            elif low in ("off", "false", "no", "0"):
                value = False
            else:
                continue
        current[key] = value
    return CaptionStyle(**current)


def replace_style(base: CaptionStyle, **changes: Any) -> CaptionStyle:
    return replace(base, **changes)


_WRAP_PUNCT = ".,:;!?\"'()[]{}"
_NUMBER_LIKE = re.compile(
    r"^(?:"
    r"[$€£¥]?\d[\d.,]*\s*%?"
    r"|"
    r"\d[\d.,]*\s*[$€£¥%]"
    r")$"
)


def parse_palette(value: Any) -> list[str]:
    """Split a palette string or list into colour tokens."""
    if not value:
        return []
    if isinstance(value, (list, tuple)):
        items = [str(part) for part in value]
    else:
        items = re.split(r"[,;\s]+", str(value).strip())
    return [part.strip() for part in items if part and part.strip()]


def parse_keywords(value: Any) -> list[str]:
    """Split a comma / newline keyword list."""
    if not value:
        return []
    if isinstance(value, (list, tuple)):
        items = [str(part) for part in value]
    else:
        items = re.split(r"[,\n]+", str(value))
    return [part.strip() for part in items if part and part.strip()]


def keyword_key(text: str) -> str:
    """Case- and punctuation-insensitive key (1,400 == 1400, Kubernetes. == kubernetes)."""
    raw = (text or "").strip().lower().strip(_WRAP_PUNCT)
    return re.sub(r"[,'\s\-]", "", raw)


def is_number_like(text: str) -> bool:
    """True for tokens such as 42, 1,400, $5, 3%, 3.5."""
    raw = (text or "").strip().strip(_WRAP_PUNCT)
    if not raw:
        return False
    return bool(_NUMBER_LIKE.match(raw))


def is_keyword(text: str, style: CaptionStyle) -> bool:
    if style.auto_keywords_numbers and is_number_like(text):
        return True
    key = keyword_key(text)
    if not key:
        return False
    return any(keyword_key(item) == key for item in parse_keywords(style.keywords))


def palette_colour(style: CaptionStyle, *, word_index: int = 0, group_index: int = 0) -> str:
    """Colour for the active word, cycling the palette or falling back to highlight_colour."""
    colours = parse_palette(style.highlight_palette)
    if not colours:
        return style.highlight_colour
    cycle = (style.palette_cycle or "word").strip().lower()
    if cycle == "group":
        return colours[int(group_index) % len(colours)]
    return colours[int(word_index) % len(colours)]
