from pathlib import Path

from shortskit.captions.core import build_ass
from shortskit.captions.presets import list_presets, load_preset, load_presets_file
from shortskit.captions.style import apply_overrides, hex_to_ass
from shortskit.captions.words import Word

REQUIRED = [
    "Classic white outline",
    "Hormozi bold uppercase",
    "Spotlight",
]

EXTRAS_FILE = Path(__file__).resolve().parent.parent / "examples" / "extra_presets.json"

# Presets meant to read clearly on a 1080x1920 phone, using Hormozi (~104) as the scale reference.
MOBILE_MIN_SIZE = 96
MOBILE_MIN_SIZE_COMPACT = 86  # only Minimal lowercase (in extras) may sit below MOBILE_MIN_SIZE


def test_default_presets_are_exactly_the_three_clean_styles():
    names = list_presets()
    assert names == REQUIRED
    assert len(names) == len(set(names))
    catalog = load_presets_file()
    assert "yellow_highlight" not in catalog
    assert "punch" not in catalog


def test_every_preset_builds_valid_ass():
    words = [
        Word("Picture", 0.0, 0.3),
        Word("a", 0.3, 0.45),
        Word("scale-up", 0.45, 0.8),
        Word("today.", 0.8, 1.1),
    ]
    for name in list_presets():
        style = load_preset(name)
        document = build_ass(words, style)
        assert "PlayResX: 1080" in document
        assert "PlayResY: 1920" in document
        assert "Dialogue:" in document
        assert document.strip().startswith("[Script Info]")


def test_overrides_do_not_replace_preset_when_unset():
    base = load_preset("Spotlight")
    same = apply_overrides(
        base,
        font_name="",
        font_size=0,
        outline=-1,
        animation="from preset",
        box="from preset",
        letter_case="from preset",
        anchor_pct=0,
    )
    assert same.font_name == base.font_name
    assert same.font_size == base.font_size
    assert same.outline == base.outline
    assert same.animation == base.animation
    assert same.box == base.box
    assert same.highlight_colour == base.highlight_colour


def test_overrides_apply_when_set():
    base = load_preset("Spotlight")
    changed = apply_overrides(
        base,
        font_name="Arial",
        font_size=70,
        highlight_colour="#00FF00",
        box="on",
        animation="pop",
        letter_case="upper",
        max_words=3,
        anchor_pct=80,
    )
    assert changed.font_name == "Arial"
    assert changed.font_size == 70
    assert changed.highlight_colour == "#00FF00"
    assert changed.box is True
    assert changed.animation == "pop"
    assert changed.letter_case == "upper"
    assert changed.max_words == 3
    assert changed.anchor_pct == 80


def test_lookup_by_id_as_well_as_name():
    catalog = load_presets_file()
    assert "spotlight" in catalog
    style = load_preset("spotlight")
    assert style.highlight_colour.upper() == "#FFD400"
    assert load_preset("hormozi").letter_case == "upper"


def test_extra_presets_are_opt_in_and_still_valid():
    extras = list_presets(EXTRAS_FILE)
    assert "Punch" in extras
    assert "Spotlight" not in extras
    assert "Classic white outline" not in extras
    words = [Word("Hello", 0.0, 0.3), Word("world.", 0.3, 0.8)]
    for name in extras:
        document = build_ass(words, load_preset(name, EXTRAS_FILE))
        assert "Dialogue:" in document


def test_mobile_font_sizes_are_legible():
    for name in list_presets():
        style = load_preset(name)
        assert style.font_size >= MOBILE_MIN_SIZE, f"{name} font_size={style.font_size} is too small for a phone"
        assert style.play_res_x == 1080 and style.play_res_y == 1920


def test_captions_sit_in_tiktok_lower_safe_zone():
    """Single-line captions stay below a typical talking-head mouth (~65%) and above the bottom UI."""
    for name in list_presets():
        style = load_preset(name)
        margin_v = style.resolved_margin_v()
        line_h = int(
            style.font_size * 1.2
            + (style.box_padding * 2 if style.box else style.outline * 2)
        )
        bottom = style.play_res_y - margin_v
        top = bottom - line_h
        assert top >= style.play_res_y * 0.68, f"{name}: line top at {top / style.play_res_y:.2%} would cover the face"
        assert margin_v >= 220, f"{name}: MarginV={margin_v} sits too close to the bottom UI"
        two_line_top = bottom - 2 * line_h
        assert two_line_top >= style.play_res_y * 0.58, f"{name}: a 2-line wrap would climb onto the face"


def test_hormozi_is_uppercase_with_lime_pop():
    style = load_preset("Hormozi bold uppercase")
    assert style.letter_case == "upper"
    assert style.animation == "pop"
    document = build_ass([Word("They", 0.0, 0.3), Word("scroll", 0.3, 0.8)], style)
    assert "THEY" in document
    assert hex_to_ass(style.highlight_colour) in document


def test_punch_extra_is_uppercase_short_lines_with_green_pop():
    style = load_preset("Punch", EXTRAS_FILE)
    assert style.letter_case == "upper"
    assert style.max_words <= 2
    assert style.font_size >= 100
    assert style.animation == "pop"
    document = build_ass([Word("They", 0.0, 0.3), Word("scroll", 0.3, 0.8)], style)
    assert "THEY" in document
    assert hex_to_ass(style.highlight_colour) in document


def test_karaoke_sweep_extra_is_lowercase_fill():
    style = load_preset("Karaoke Sweep", EXTRAS_FILE)
    assert style.letter_case == "lower"
    assert style.highlight_mode == "karaoke"
    document = build_ass(
        [Word("They", 0.0, 0.3), Word("scroll", 0.3, 0.6), Word("right", 0.6, 0.9)],
        style,
    )
    assert "\\k" in document
    assert "they" in document
    assert "THEY" not in document
    assert document.count("Dialogue:") == 1


def test_spotlight_dims_inactive_words():
    style = load_preset("Spotlight")
    assert style.inactive_colour
    assert style.letter_case == "upper"
    document = build_ass(
        [Word("They", 0.0, 0.3), Word("scroll", 0.3, 0.7), Word("right", 0.7, 1.0)],
        style,
    )
    inactive = hex_to_ass(style.inactive_colour)
    highlight = hex_to_ass(style.highlight_colour)
    events = [line for line in document.splitlines() if line.startswith("Dialogue:")]
    mid = events[1]
    assert highlight in mid
    assert inactive in mid
    assert "SCROLL" in mid
    assert "THEY" in mid
    assert "RIGHT" in mid


def test_hormozi_enables_palette_and_auto_numbers_by_default():
    style = load_preset("Hormozi bold uppercase")
    from shortskit.captions.style import parse_palette

    colours = parse_palette(style.highlight_palette)
    assert colours == ["#C6FF00", "#FFD400", "#FF3B30"]
    assert style.palette_cycle == "word"
    assert style.auto_keywords_numbers is True
    classic = load_preset("Classic white outline")
    spotlight = load_preset("Spotlight")
    assert not classic.highlight_palette
    assert classic.auto_keywords_numbers is False
    assert not spotlight.highlight_palette
    assert spotlight.auto_keywords_numbers is False
