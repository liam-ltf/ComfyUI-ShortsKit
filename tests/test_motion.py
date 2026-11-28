import json

import numpy as np
import pytest
import torch
from PIL import Image

from shortskit.motion.easing import MOTION_EASINGS, ease
from shortskit.motion.icons import item_state, parse_timeline, render_icons
from shortskit.motion.overlay import frames_to_tensors
from shortskit.motion.text_fx import (FONT_NAMES, counter_value, format_number, get_font, render_cost_bars,
                                   render_counter, render_kinetic_text, text_sprite)
from shortskit.motion.words import find_word
from shortskit.motion.nodes import (NODE_CLASS_MAPPINGS, ShortsAnimatedCounter, ShortsAnimatedIcons, ShortsCostBar,
                   ShortsKineticText)

WORDS = [{"word": "three", "start": 0.0, "end": 0.3}, {"word": "nodes,", "start": 1.08, "end": 1.4},
         {"word": "42", "start": 3.52, "end": 3.8}, {"word": "machines", "start": 3.8, "end": 4.3},
         {"word": "control", "start": 5.66, "end": 6.0}, {"word": "planes", "start": 6.0, "end": 6.3},
         {"word": "billed", "start": 6.38, "end": 6.9}]
W, H = 108, 192


@pytest.fixture
def icon_dir(tmp_path):
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    img.paste((255, 0, 0, 255), (16, 16, 48, 48))
    img.save(tmp_path / "box.png")
    return str(tmp_path)


def test_motion_easings_endpoints_and_overshoot():
    for kind in MOTION_EASINGS:
        assert ease(0.0, kind) == pytest.approx(0.0, abs=1e-6)
        assert ease(1.0, kind) == pytest.approx(1.0, abs=1e-6)
    assert max(ease(i / 50, "ease_out_back") for i in range(51)) > 1.0


def test_find_word_punctuation_multiword_nth():
    assert find_word(WORDS, "nodes")["start"] == pytest.approx(1.08)
    hit = find_word(WORDS, "control planes")
    assert hit["start"] == pytest.approx(5.66) and hit["end"] == pytest.approx(6.3)
    assert find_word(WORDS, "nodes", nth=2) is None


def test_parse_timeline_word_keying_and_count():
    items = parse_timeline([{"icon": "box", "word": "nodes", "end_word": "billed", "count": 3,
                             "spacing": 20, "stagger": 0.1, "x": 50}], WORDS)
    assert len(items) == 3
    assert items[0].start == pytest.approx(1.0) and items[2].start == pytest.approx(1.2)
    assert [i.x for i in items] == pytest.approx([30, 50, 70])
    assert all(i.end == pytest.approx(6.38) for i in items)
    d = parse_timeline([{"icon": "box", "start": 1, "duration": 2}])[0]
    assert d.end == pytest.approx(3.0)
    assert parse_timeline([{"icon": "box", "start": 1}], clip_end=9)[0].end == 9


@pytest.mark.parametrize("spec", [{"start": 1}, {"icon": "box"}, {"icon": "box", "word": "zzqx"},
                                  {"icon": "box", "start": 0, "in": "explode"}])
def test_parse_timeline_errors(spec):
    with pytest.raises(ValueError):
        parse_timeline([spec], WORDS)


def test_item_state_in_idle_out():
    it = parse_timeline([{"icon": "box", "start": 1.0, "end": 3.0, "in": "pop", "out": "fade",
                          "idle": "bob"}])[0]
    assert item_state(it, 0.5, W, H) is None
    assert item_state(it, 3.5, W, H) is None
    s_in = item_state(it, 1.05, W, H)
    s_mid = item_state(it, 2.0, W, H)
    s_out = item_state(it, 2.9, W, H)
    assert s_in["scale"] < 1.0 and s_mid["alpha"] == pytest.approx(1.0)
    assert s_out["alpha"] < 1.0


@pytest.mark.parametrize("anim_in", ["pop", "slide", "drop", "fade", "none"])
@pytest.mark.parametrize("idle", ["none", "float", "bob", "wiggle", "pulse", "orbit"])
def test_all_animation_combos_render(icon_dir, anim_in, idle):
    items = parse_timeline([{"icon": "box", "start": 0.0, "end": 0.6, "size": 40, "in": anim_in,
                             "idle": idle, "out": "slide"}])
    frames = list(render_icons(items, 20, W, H, 25.0, 0.0, [icon_dir]))
    assert len(frames) == 20 and frames[0].size == (W, H)


def test_icons_overlay_mask(icon_dir):
    items = parse_timeline([{"icon": "box", "start": 0.0, "end": 1.0, "size": 40, "in": "none",
                             "idle": "none", "out": "none", "x": 50, "y": 50}])
    ov, mask = frames_to_tensors(render_icons(items, 30, W, H, 25.0, 0.0, [icon_dir], shadow=False))
    assert ov.shape == (30, H, W, 3) and mask.shape == (30, H, W)
    assert mask[5, H // 2, W // 2] > 0.99 and mask[5, 2, 2] == 0
    assert ov[5, H // 2, W // 2, 0] > 0.9
    assert mask[29].max() == 0  # after end


def test_icons_node_composite_and_words(icon_dir, tmp_path):
    wpath = tmp_path / "w.json"
    wpath.write_text(json.dumps({"words": WORDS}))
    base = torch.zeros((25, H, W, 3))
    tl = json.dumps([{"icon": "box", "word": "three", "end": 1.0, "size": 40, "in": "none", "idle": "none"}])
    comp, ov, mask = ShortsAnimatedIcons().render(tl, 1080, 1920, 25.0, 0, 0.0, icon_dir, True,
                                                  images=base, words_json=str(wpath), overlay_outputs=False)
    assert comp.shape == base.shape and comp.max() > 0.5
    assert ov.shape[0] == 1 and mask.shape[0] == 1


def test_format_number_and_counter_value():
    assert format_number(1234567, 0, True, "$") == "$1,234,567"
    assert format_number(3.14159, 2, False, "", "%") == "3.14%"
    assert counter_value(0.0, 0, 42, 1.0, 1.0, "linear") == pytest.approx(0)
    assert counter_value(1.5, 0, 42, 1.0, 1.0, "linear") == pytest.approx(21)
    assert counter_value(9.0, 0, 42, 1.0, 1.0, "ease_out_back") == pytest.approx(42)


def test_fonts_bundled_and_sprite_int_size():
    for name in FONT_NAMES:
        spr = text_sprite("3% USED\nBILLED", get_font(name, 61), "#FFFFFF", stroke_width=7, shadow=True)
        assert spr.mode == "RGBA" and spr.width > 0


def _alpha(frames):
    return [np.asarray(f)[..., 3].max() for f in frames]


def test_counter_render_timing():
    fr = list(render_counter(50, W, H, 25.0, 0.0, count_start=0.4, count_duration=0.4, end_time=1.6,
                             font_size=20, stroke_width=2))
    a = _alpha(fr)
    assert len(fr) == 50 and a[0] == 0 and a[20] > 0 and a[49] == 0


@pytest.mark.parametrize("mode", ["slam", "slide", "stagger"])
@pytest.mark.parametrize("exit_", ["fade", "slide", "shrink", "none"])
def test_kinetic_modes(mode, exit_):
    fr = list(render_kinetic_text(40, W, H, 25.0, 0.0, text="3% USED", mode=mode, start=0.2, end_time=1.2,
                                  exit=exit_, font_size=20, stroke_width=2))
    a = _alpha(fr)
    assert a[0] == 0 and a[20] > 0
    if exit_ != "none":
        assert a[39] == 0


def test_kinetic_bad_mode():
    with pytest.raises(ValueError):
        list(render_kinetic_text(2, W, H, mode="spin"))


def test_cost_bars_fill_and_limits():
    bars = [{"label": "CPU", "value": 3, "suffix": "%"}, {"label": "Billed", "value": 100, "suffix": "%"}]
    fr = list(render_cost_bars(50, 216, 384, 25.0, 0.0, bars=json.dumps(bars), start=0.0, fill_duration=0.4,
                               font_size=12, bar_height=10, gap=6))
    assert _alpha(fr)[30] > 0
    with pytest.raises(ValueError):
        list(render_cost_bars(1, W, H, bars=[{"label": str(i), "value": 1} for i in range(4)]))
    with pytest.raises(ValueError):
        list(render_cost_bars(1, W, H, bars=[]))


@pytest.mark.parametrize("cls", [ShortsAnimatedCounter, ShortsKineticText, ShortsCostBar])
def test_text_nodes_defaults(cls):
    node = cls()
    req = cls.INPUT_TYPES()["required"]
    kw = {k: (v[1]["default"] if len(v) > 1 and "default" in v[1] else v[0][0]) for k, v in req.items()}
    kw.update(width=108, height=192, frames=12)
    if "font_size" in kw:
        kw["font_size"] = 16
    comp, ov, mask = node.render(**kw)
    assert comp.shape == (12, 192, 108, 3) and mask.shape == (12, 192, 108)
    base = torch.rand((6, 192, 108, 3))
    kw["frames"] = 0
    comp, _, _ = node.render(**kw, images=base)
    assert comp.shape == base.shape


def test_mappings_complete():
    assert set(NODE_CLASS_MAPPINGS) == {"ShortsAnimatedZoom", "ShortsAnimatedIcons", "ShortsAnimatedCounter",
                                        "ShortsKineticText", "ShortsCostBar"}
