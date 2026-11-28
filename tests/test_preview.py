import json
from pathlib import Path

import numpy as np
import pytest

from shortskit.captions.nodes import (
    BURN_HIDDEN_STYLE_WIDGETS,
    WORDS_JSON_CONFLICT,
    BurnCaptions,
    resolve_words_inputs,
    select_preview_index,
    write_png_rgb,
)
from shortskit.captions import __version__
from shortskit.captions.core import build_ass, caption_line_at
from shortskit.captions.style import CaptionStyle, apply_overrides
from shortskit.captions.words import Word


def test_version_is_0_6_0():
    assert __version__ == "0.6.0"
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    assert 'version = "0.6.0"' in pyproject.read_text(encoding="utf-8")


def test_web_directory_exported():
    import importlib

    pack = importlib.import_module("importlib.machinery")
    root = Path(__file__).resolve().parents[1]
    init_text = (root / "__init__.py").read_text(encoding="utf-8")
    assert 'WEB_DIRECTORY = "./web"' in init_text
    js = root / "web" / "js" / "burn_captions_editor.js"
    assert js.is_file()
    text = js.read_text(encoding="utf-8")
    assert "ShortsCaptions.BurnCaptionsEditor" in text
    assert "addDOMWidget" in text
    assert "hideOutputImages" in text
    assert "FontFace" in text
    assert "/shorts_captions/presets" in text
    presets = root / "web" / "presets.json"
    assert presets.is_file()
    data = json.loads(presets.read_text(encoding="utf-8"))
    names = [item["name"] for item in data["presets"]]
    assert "Hormozi bold uppercase" in names
    assert "Spotlight" in names
    hormozi = next(item for item in data["presets"] if item["name"] == "Hormozi bold uppercase")
    assert hormozi["style"]["letter_case"] == "upper"
    assert hormozi["style"]["font_name"] == "Archivo Black"
    fonts = root / "web" / "fonts"
    assert (fonts / "ArchivoBlack-Regular.ttf").is_file()
    assert (fonts / "Montserrat-Bold.ttf").is_file()


def test_resolve_words_inputs_conflict():
    with pytest.raises(ValueError, match="words_json is connected; clear words_spec"):
        resolve_words_inputs(words_spec="clip.words.json", words_json='{"words":[]}')
    with pytest.raises(ValueError, match=WORDS_JSON_CONFLICT):
        resolve_words_inputs(words_file="clip.words.json", words_json='{"words":[]}')
    path, raw = resolve_words_inputs(words_spec="", words_json='{"words":[]}')
    assert path == ""
    assert raw.startswith("{")
    path, raw = resolve_words_inputs(words_file="a.json", words_spec="ignored.json", words_json="")
    assert path == "a.json"
    assert raw == ""
    path, raw = resolve_words_inputs(words_spec="b.json:0.0", words_file="", words_json="")
    assert path == "b.json:0.0"


def test_select_preview_index():
    assert select_preview_index(10, False, 3) is None
    assert select_preview_index(10, True, 3) == 3
    assert select_preview_index(10, True, -2) == 0
    assert select_preview_index(10, True, 99) == 9
    assert select_preview_index(0, True, 5) == 0


def test_caption_line_at_picks_group_or_first():
    words = [
        Word(text="three", start=0.0, end=0.3),
        Word(text="nodes", start=0.3, end=0.6),
        Word(text="later", start=2.0, end=2.3),
        Word(text="on", start=2.3, end=2.6),
    ]
    style = CaptionStyle(max_words=2, min_words=1, letter_case="upper")
    text, start, end = caption_line_at(words, style, at_time=0.1)
    assert "THREE" in text
    assert start == 0.0
    text, start, _ = caption_line_at(words, style, at_time=2.1)
    assert "LATER" in text
    # Gap with no caption: fall back to the first line.
    text, start, _ = caption_line_at(words, style, at_time=1.2)
    assert "THREE" in text
    assert start == 0.0
    empty_text, _, _ = caption_line_at([], style, at_time=0.0)
    assert empty_text == "SAMPLE CAPTION"


def test_pos_x_pct_emits_pos_tag_when_not_centred():
    words = [Word(text="HELLO", start=0.0, end=0.5), Word(text="WORLD", start=0.0, end=0.5)]
    centred = CaptionStyle(pos_x_pct=50.0, anchor_pct=78.0)
    shifted = CaptionStyle(pos_x_pct=30.0, anchor_pct=78.0, font_size=100)
    centred_doc = build_ass(words, centred)
    shifted_doc = build_ass(words, shifted)
    assert r"\pos(" not in centred_doc
    assert r"\pos(" in shifted_doc
    x, y = shifted.alignment_point()
    assert f"\\pos({x},{y})" in shifted_doc


def test_pos_x_pct_override_unset_and_zero():
    base = CaptionStyle(pos_x_pct=50.0)
    assert apply_overrides(base, pos_x_pct=-1).pos_x_pct == 50.0
    assert apply_overrides(base, pos_x_pct=0).pos_x_pct == 0.0
    assert apply_overrides(base, pos_x_pct=25).pos_x_pct == 25


def test_write_png_rgb_roundtrip(tmp_path):
    arr = np.zeros((4, 6, 3), dtype=np.uint8)
    arr[1, 2] = (10, 20, 30)
    path = write_png_rgb(tmp_path / "t.png", arr)
    data = path.read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    assert path.stat().st_size > 32


def test_burn_captions_v03_schema():
    types = BurnCaptions.INPUT_TYPES()
    required = types["required"]
    optional = types["optional"]
    assert "words_spec" in required
    assert "tooltip" in required["words_spec"][1]
    assert "tooltip" in required["images"][1]
    assert "tooltip" in required["preset"][1]
    assert "preview" in optional
    assert optional["preview"][0] == "BOOLEAN"
    assert optional["preview"][1]["default"] is False
    assert "preview_frame" in optional
    assert optional["preview_frame"][0] == "INT"
    assert optional["pos_x_pct"][1]["default"] == -1.0
    assert "words_file" in optional
    # v0.2 style widgets remain (hidden in the frontend) for saved workflows.
    for name in BURN_HIDDEN_STYLE_WIDGETS:
        if name == "words_file":
            continue
        assert name in optional, name
    # Every input has a tooltip.
    for name, spec in {**required, **optional}.items():
        opts = spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else None
        assert opts and opts.get("tooltip"), f"missing tooltip on {name}"
    assert types["hidden"]["unique_id"] == "UNIQUE_ID"


def test_burn_preview_returns_one_frame(tmp_path):
    from shortskit.captions.burn import find_ffmpeg

    try:
        find_ffmpeg()
    except FileNotFoundError:
        pytest.skip("ffmpeg is not available")

    sample = Path(__file__).resolve().parents[1] / "examples" / "sample.words.json"
    frames = np.full((6, 192, 108, 3), 8, dtype=np.uint8)
    node = BurnCaptions()
    result = node.burn(
        frames,
        fps=25.0,
        words_spec=str(sample),
        preset="Spotlight",
        preview=True,
        preview_frame=4,
        font_name="DejaVu Sans",
        unique_id="testnode",
    )
    if isinstance(result, dict):
        images, audio, fps, video = result["result"]
        ui = result["ui"]
        assert ui["caption"]
        assert ui["preview_frame"][0] == 4
        assert ui["editor_images"][0]["filename"].endswith(".png")
        assert "images" not in ui
    else:
        images, audio, fps, video = result
    arr = np.asarray(images)
    assert arr.shape[0] == 1
    assert float(fps) == 25.0


def test_burn_words_conflict_error():
    frames = np.zeros((1, 8, 8, 3), dtype=np.uint8)
    node = BurnCaptions()
    with pytest.raises(ValueError, match="words_json is connected; clear words_spec"):
        node.burn(
            frames,
            fps=25.0,
            words_spec="clip.words.json",
            words_json='{"words":[{"word":"x","start":0,"end":0.2}]}',
            preview=True,
        )


def test_images_and_video_conflict():
    from shortskit.captions.nodes import IMAGES_VIDEO_CONFLICT, images_and_video_connected

    frames = np.zeros((2, 8, 8, 3), dtype=np.uint8)
    assert images_and_video_connected(frames, object()) is True
    assert images_and_video_connected(frames, None) is False
    assert images_and_video_connected(np.zeros((0, 8, 8, 3), dtype=np.uint8), object()) is False
    node = BurnCaptions()
    with pytest.raises(ValueError, match="images and video are both connected; use one"):
        node.burn(
            frames,
            fps=25.0,
            words_spec="",
            words_json='{"words":[{"word":"x","start":0,"end":0.2}]}',
            video=object(),
            preview=True,
        )
    assert IMAGES_VIDEO_CONFLICT == "images and video are both connected; use one"


def test_frontend_presets_and_font_routes():
    from shortskit.captions.presets import presets_for_frontend
    from shortskit.captions.routes import font_path, presets_payload

    payload = presets_payload()
    assert payload == presets_for_frontend()
    names = [item["name"] for item in payload["presets"]]
    assert names == ["Classic white outline", "Hormozi bold uppercase", "Spotlight"]
    assert font_path("ArchivoBlack-Regular.ttf") is not None
    assert font_path("Montserrat-Bold.ttf") is not None
    assert font_path("../secrets") is None
    assert font_path("nope.ttf") is None
