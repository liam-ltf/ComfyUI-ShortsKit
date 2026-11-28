import re

from pathlib import Path

from shortskit.captions.core import ass_time, build_ass, escape_ass_text
from shortskit.captions.presets import load_preset
from shortskit.captions.style import CaptionStyle, hex_to_ass
from shortskit.captions.words import Word

EXTRAS_FILE = Path(__file__).resolve().parent.parent / "examples" / "extra_presets.json"


def test_ass_time_format_and_rounding():
    assert ass_time(0) == "0:00:00.00"
    assert ass_time(7.48) == "0:00:07.48"
    assert ass_time(61.029) == "0:01:01.03"
    assert ass_time(-1) == "0:00:00.00"
    assert ass_time(3600) == "1:00:00.00"


def test_escape_ass_text():
    assert escape_ass_text("foo {bar} \\ baz") == r"foo \{bar\} \\ baz"


def test_hex_to_ass_rgb_and_opacity():
    # White, opaque → alpha 00, BGR FFFFFF
    assert hex_to_ass("#FFFFFF") == "&H00FFFFFF"
    # Red #FF0000 → &H000000FF
    assert hex_to_ass("#FF0000") == "&H000000FF"
    # Black box at 0.75 opacity → alpha ≈ 0x40
    tag = hex_to_ass("#000000", opacity=0.75)
    assert tag.startswith("&H")
    assert tag.endswith("000000")
    alpha = int(tag[2:4], 16)
    assert 60 <= alpha <= 70  # 255 * 0.25 = 63.75


def test_document_has_required_sections():
    words = [Word("Hello", 0.0, 0.3), Word("world.", 0.3, 0.7)]
    document = build_ass(words, CaptionStyle(play_res_x=1080, play_res_y=1920, font_size=86))
    assert "ScriptType: v4.00+" in document
    assert "PlayResX: 1080" in document
    assert "PlayResY: 1920" in document
    assert "[V4+ Styles]" in document
    assert "[Events]" in document
    assert "Dialogue:" in document
    # Style row has 23 comma-separated fields after 'Style: '
    style_line = next(line for line in document.splitlines() if line.startswith("Style: "))
    # First field is the name, so splitting on comma is enough here (font names in tests have no comma).
    assert len(style_line.split(",")) == 23


def test_current_highlight_uses_override_colour():
    style = load_preset("Spotlight")
    words = [Word("Hello", 0.0, 0.3), Word("world", 0.3, 0.7)]
    document = build_ass(words, style)
    assert "\\c&H00" in document or "\\c&H" in document
    assert hex_to_ass(style.highlight_colour) in document
    # One event per word in the group.
    assert document.count("Dialogue:") == 2


def test_karaoke_uses_k_tags_and_single_event_per_group():
    style = load_preset("Karaoke fill", EXTRAS_FILE)
    words = [Word("Hello", 0.0, 0.3), Word("world", 0.3, 0.7)]
    document = build_ass(words, style)
    assert "\\k" in document
    assert document.count("Dialogue:") == 1


def test_boxed_style_uses_border_style_3():
    style = load_preset("Boxed (background pill behind text)", EXTRAS_FILE)
    document = build_ass([Word("Hello", 0.0, 0.4)], style)
    style_line = next(line for line in document.splitlines() if line.startswith("Style: "))
    # BorderStyle is the 16th value (index 15) in the comma-separated fields
    # Name is field 0 after "Style: ".
    fields = style_line[len("Style: "):].split(",")
    # Format: Name, Fontname, Fontsize, Primary, Secondary, Outline, Back,
    # Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle,
    # BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
    assert fields[15] == "3"


def test_letter_case_upper_and_lower():
    words = [Word("Hello", 0.0, 0.3), Word("Kubernetes", 0.3, 0.8)]
    upper = build_ass(words, CaptionStyle(letter_case="upper", highlight_mode="none"))
    lower = build_ass(words, CaptionStyle(letter_case="lower", highlight_mode="none"))
    assert "HELLO" in upper
    assert "KUBERNETES" in upper
    assert "hello" in lower
    assert "kubernetes" in lower


def test_pop_in_word_by_word_hides_upcoming_words():
    style = load_preset("Pop-in word by word (scale animation)", EXTRAS_FILE)
    words = [Word("Hello", 0.0, 0.3), Word("world", 0.3, 0.7), Word("now", 0.7, 1.0)]
    document = build_ass(words, style)
    events = [line for line in document.splitlines() if line.startswith("Dialogue:")]
    assert len(events) == 3
    first_text = events[0].split(",,", 1)[-1] if ",," in events[0] else events[0]
    # First event should not yet show "world" or "now" as spoken words.
    # The Format ends with Effect, Text — text is the last field.
    text = events[0].split(",", 9)[-1]
    assert "world" not in text.lower()
    assert "now" not in text.lower()
    last_text = events[-1].split(",", 9)[-1]
    assert "Hello" in last_text or "hello" in last_text
    assert "world" in last_text.lower()
    assert "now" in last_text.lower()
    assert "\\t(" in document  # pop scale animation


def test_glow_emits_two_layers():
    style = load_preset("Neon glow", EXTRAS_FILE)
    document = build_ass([Word("Hello", 0.0, 0.4), Word("there", 0.4, 0.8)], style)
    layers = [line.split(":")[1].split(",")[0].strip() for line in document.splitlines() if line.startswith("Dialogue:")]
    assert "0" in layers and "1" in layers
    assert "\\blur" in document


def test_anchor_places_margin_v_in_lower_middle():
    style = CaptionStyle(play_res_y=1920, font_size=86, outline=7, anchor_pct=76, margin_v=None, box=False)
    margin_v = style.resolved_margin_v()
    # Top of the line should sit around 76% (1460 px); bottom a little lower.
    # MarginV is the gap from the bottom of the frame to the bottom of the text.
    assert 250 <= margin_v <= 450


def test_merged_number_renders_as_one_word(tmp_path):
    from shortskit.captions.core import words_to_ass
    from shortskit.captions.words import merge_tokens

    payload = {
        "words": [
            {"word": "saved", "start": 0.0, "end": 0.3},
            {"word": "1", "start": 0.3, "end": 0.5},
            {"word": ",400", "start": 0.5, "end": 0.9},
            {"word": "clusters.", "start": 0.9, "end": 1.2},
        ]
    }
    src = tmp_path / "s.json"
    out = tmp_path / "out.ass"
    import json

    src.write_text(json.dumps(payload), encoding="utf-8")
    words_to_ass(f"{src}:0.0", out, CaptionStyle(highlight_mode="none"))
    text = out.read_text(encoding="utf-8")
    assert "1,400" in text
    assert ",400" not in text.replace("1,400", "")


def test_events_do_not_overlap_across_groups():
    words = [
        Word("Picture", 0.0, 0.3),
        Word("a", 0.3, 0.45),
        Word("scale-up", 0.45, 0.86),
        Word("where", 0.86, 1.0),
        Word("every", 1.0, 1.28),
        Word("team", 1.28, 1.52),
        Word("gets", 1.52, 1.72),
    ]
    document = build_ass(words, CaptionStyle(hold_last=0.12, highlight_mode="current"))
    times = []
    for line in document.splitlines():
        if not line.startswith("Dialogue:"):
            continue
        fields = line.split(",", 4)
        # Dialogue: layer, start, end, style, ...
        start, end = fields[1], fields[2]
        times.append((start, end))
    # Convert back via ass_time equality: just compare as strings which are zero-padded.
    prev_end = "0:00:00.00"
    for start, end in times:
        assert start >= prev_end, f"{start} starts before previous end {prev_end}"
        assert end > start
        prev_end = end
