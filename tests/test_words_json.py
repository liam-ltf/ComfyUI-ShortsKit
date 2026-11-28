import json
from pathlib import Path

from shortskit.captions.words import parse_words_json, resolve_caption_words


SAMPLE = {
    "words": [
        {"word": "Hello", "start": 0.0, "end": 0.4},
        {"word": "world", "start": 0.4, "end": 0.8},
    ]
}


def test_parse_words_json_object_and_list():
    words = parse_words_json(json.dumps(SAMPLE))
    assert [w.text for w in words] == ["Hello", "world"]
    assert words[0].start == 0.0
    bare = parse_words_json(json.dumps(SAMPLE["words"]))
    assert [w.text for w in bare] == ["Hello", "world"]


def test_parse_words_json_empty():
    assert parse_words_json("") == []
    assert parse_words_json("   ") == []


def test_resolve_caption_words_from_path_spec(tmp_path):
    path = tmp_path / "s.words.json"
    path.write_text(json.dumps(SAMPLE), encoding="utf-8")
    words = resolve_caption_words(f"{path}:1.5", offset=0.25)
    assert [w.text for w in words] == ["Hello", "world"]
    assert abs(words[0].start - 1.75) < 1e-6
    assert abs(words[1].start - 2.15) < 1e-6


def test_resolve_caption_words_from_json_socket_and_offset():
    words = resolve_caption_words("", json.dumps(SAMPLE), offset=2.0)
    assert [w.text for w in words] == ["Hello", "world"]
    assert abs(words[0].start - 2.0) < 1e-6
    assert abs(words[1].end - 2.8) < 1e-6


def test_resolve_caption_words_combines_spec_and_json(tmp_path):
    path = tmp_path / "s.words.json"
    path.write_text(json.dumps(SAMPLE), encoding="utf-8")
    extra = {"words": [{"word": "later", "start": 3.0, "end": 3.4}]}
    words = resolve_caption_words(f"{path}:0.0", json.dumps(extra), offset=0.0)
    assert [w.text for w in words] == ["Hello", "world", "later"]
