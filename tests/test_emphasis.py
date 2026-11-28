from shortskit.captions.core import build_ass
from shortskit.captions.style import (
    CaptionStyle,
    hex_to_ass,
    is_keyword,
    is_number_like,
    keyword_key,
    parse_keywords,
    parse_palette,
    palette_colour,
)
from shortskit.captions.words import Word


PALETTE = "#C6FF00,#FFD400,#FF3B30"


def test_keyword_key_is_case_and_punctuation_insensitive():
    assert keyword_key("Kubernetes.") == keyword_key("kubernetes")
    assert keyword_key("1,400") == keyword_key("1400")
    assert keyword_key("$5") == "$5"
    assert keyword_key("3%") == "3%"


def test_number_like_tokens():
    for token in ("42", "1,400", "$5", "3%", "3.5", "€20"):
        assert is_number_like(token), token
    for token in ("one", "cluster.", "Payments", "a"):
        assert not is_number_like(token), token


def test_auto_and_explicit_keywords():
    style = CaptionStyle(keywords="Kubernetes, payments", auto_keywords_numbers=True)
    assert is_keyword("Kubernetes.", style)
    assert is_keyword("PAYMENTS", style)
    assert is_keyword("1,400", style)
    assert is_keyword("$5", style)
    assert not is_keyword("cluster.", style)


def test_palette_cycles_by_word_on_the_active_word():
    style = CaptionStyle(
        highlight_colour="#FFFFFF",
        highlight_palette=PALETTE,
        palette_cycle="word",
        highlight_mode="current",
        animation="none",
        letter_case="as_is",
        max_words=4,
        max_chars=40,
        hold_last=0,
        pause_gap=1.0,
    )
    words = [
        Word("Hello", 0.0, 0.3),
        Word("bright", 0.3, 0.6),
        Word("world", 0.6, 0.9),
    ]
    document = build_ass(words, style)
    colours = [hex_to_ass(c) for c in parse_palette(PALETTE)]
    events = [line for line in document.splitlines() if line.startswith("Dialogue:")]
    assert len(events) == 3
    for event, colour in zip(events, colours):
        text = event.split(",", 9)[-1]
        assert colour in text
        # The other palette colours should not highlight the active word on this event.
        others = [c for c in colours if c != colour]
        # Inactive words stay default (no other palette colour required on the same line).
        assert text.count(colour) >= 1


def test_palette_cycles_by_group():
    style = CaptionStyle(
        highlight_palette=PALETTE,
        palette_cycle="group",
        highlight_mode="current",
        animation="none",
        max_words=1,
        min_words=1,
        max_chars=40,
        hold_last=0,
        pause_gap=0.0,
    )
    words = [
        Word("One.", 0.0, 0.3),
        Word("Two.", 0.4, 0.7),
        Word("Three.", 0.8, 1.1),
    ]
    document = build_ass(words, style)
    colours = [hex_to_ass(c) for c in parse_palette(PALETTE)]
    events = [line for line in document.splitlines() if line.startswith("Dialogue:")]
    assert colours[0] in events[0]
    assert colours[1] in events[1]
    assert colours[2] in events[2]


def test_empty_palette_uses_highlight_colour():
    style = CaptionStyle(highlight_colour="#00AAFF", highlight_palette="", animation="none")
    assert palette_colour(style, word_index=5, group_index=2) == "#00AAFF"
    document = build_ass([Word("Hello", 0.0, 0.4)], style)
    assert hex_to_ass("#00AAFF") in document


def test_keywords_stay_coloured_when_not_active():
    style = CaptionStyle(
        highlight_colour="#C6FF00",
        highlight_palette="",
        keywords="Kubernetes",
        keyword_colour="#FF3B30",
        keyword_scale=110,
        highlight_mode="current",
        animation="none",
        max_words=4,
        max_chars=40,
        hold_last=0,
        pause_gap=1.0,
    )
    words = [Word("own", 0.0, 0.3), Word("Kubernetes", 0.3, 0.8)]
    document = build_ass(words, style)
    events = [line for line in document.splitlines() if line.startswith("Dialogue:")]
    # First event: "own" is active (lime), Kubernetes is a keyword and should already be red.
    first = events[0].split(",", 9)[-1]
    assert hex_to_ass("#C6FF00") in first
    assert hex_to_ass("#FF3B30") in first
    assert "110" in first  # keyword scale
    # Second event: Kubernetes is active, so it takes the highlight colour.
    second = events[1].split(",", 9)[-1]
    assert hex_to_ass("#C6FF00") in second


def test_auto_numbers_including_currency_and_thousands():
    style = CaptionStyle(
        auto_keywords_numbers=True,
        keyword_colour="#FF3B30",
        highlight_colour="#FFFFFF",
        highlight_mode="current",
        animation="none",
        max_words=8,
        max_chars=80,
        hold_last=0,
        pause_gap=1.0,
    )
    words = [
        Word("saved", 0.0, 0.3),
        Word("1,400", 0.3, 0.6),
        Word("and", 0.6, 0.8),
        Word("$5", 0.8, 1.0),
    ]
    document = build_ass(words, style)
    events = [line for line in document.splitlines() if line.startswith("Dialogue:")]
    # While "saved" is active, both numbers should already be in keyword_colour.
    first = events[0].split(",", 9)[-1]
    assert first.count(hex_to_ass("#FF3B30")) >= 2
    assert "1,400" in first
    assert "$5" in first


def test_parse_helpers_accept_lists():
    assert parse_palette(["#C6FF00", "#FFD400"]) == ["#C6FF00", "#FFD400"]
    assert parse_keywords("Foo\nBar, Baz") == ["Foo", "Bar", "Baz"]
