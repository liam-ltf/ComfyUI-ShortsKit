from shortskit.captions.core import ass_time, build_ass
from shortskit.captions.words import Word, compute_offsets, parse_words_spec, split_path_offset


def test_compute_offsets_without_crossfade():
    assert compute_offsets([3.0, 5.0, 2.0], crossfade=0.0) == [0.0, 3.0, 8.0]


def test_compute_offsets_with_crossfade():
    # Each next clip starts 0.2 s before the previous clip ends.
    offsets = compute_offsets([3.68, 7.56, 4.0], crossfade=0.2)
    assert offsets[0] == 0.0
    assert abs(offsets[1] - 3.48) < 1e-6
    assert abs(offsets[2] - (3.48 + 7.56 - 0.2)) < 1e-6


def test_split_path_offset_colon_and_at():
    assert split_path_offset("a.json:3.48") == ("a.json", 3.48)
    assert split_path_offset("a.json@1.5") == ("a.json", 1.5)
    assert split_path_offset("a.json") == ("a.json", 0.0)


def test_windows_drive_letter_is_preserved():
    path, offset = split_path_offset(r"C:\subs\s02.words.json")
    assert path.lower().startswith("c:")
    assert offset == 0.0
    path, offset = split_path_offset(r"C:\subs\s02.words.json:4.2")
    assert path.endswith("s02.words.json")
    assert offset == 4.2


def test_parse_words_spec_mixed_separators():
    items = parse_words_spec("a.json:0.0\nb.json:3.48  c.json@8.1")
    assert items == [("a.json", 0.0), ("b.json", 3.48), ("c.json", 8.1)]


def test_build_ass_applies_offset_to_dialogue_times():
    words = [
        Word(text="Hello", start=0.10, end=0.40),
        Word(text="world.", start=0.40, end=0.80),
    ]
    document = build_ass(words, offset=3.48)
    # First word should start at 3.58 s → 0:00:03.58
    assert "0:00:03.58" in document
    assert ass_time(3.48 + 0.10) == "0:00:03.58"
    # Raw unshifted time must not appear as a Dialogue start.
    assert "Dialogue: 0,0:00:00.10," not in document
