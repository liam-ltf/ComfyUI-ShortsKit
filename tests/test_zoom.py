import pytest
import torch

from shortskit.motion.easing import EASINGS, ease
from shortskit.motion.zoom import apply_zoom, punch_multiplier, zoom_curve
from shortskit.motion.nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS, ShortsAnimatedZoom


def frames(b=4, h=32, w=18, c=3, seed=0):
    g = torch.Generator().manual_seed(seed)
    return torch.rand((b, h, w, c), generator=g)


def test_easing_endpoints():
    for kind in EASINGS:
        assert ease(0.0, kind) == pytest.approx(0.0)
        assert ease(1.0, kind) == pytest.approx(1.0)
    assert ease(0.5, "ease_in_out") == pytest.approx(0.5)
    with pytest.raises(ValueError):
        ease(0.5, "bounce")


def test_curve_start_end_and_easing():
    c = zoom_curve(11, 1.0, 1.10, "linear")
    assert c[0] == pytest.approx(1.0) and c[-1] == pytest.approx(1.10)
    assert c[5] == pytest.approx(1.05)
    e = zoom_curve(11, 1.0, 1.10, "ease_in_out")
    assert e[5] == pytest.approx(1.05) and e[1] < c[1]
    assert all(b >= a for a, b in zip(e, e[1:]))


def test_punch_peak_and_release():
    c = zoom_curve(30, 1.0, 1.0, "linear", punch_frame=10, punch_zoom=1.25,
                   punch_attack_frames=3, punch_release_frames=8)
    assert c[9] == pytest.approx(1.0)
    assert c[10] == pytest.approx(1.0)          # starts rising here
    assert c[13] == pytest.approx(1.25)         # peak = punch_frame + attack
    assert max(c) == pytest.approx(1.25)
    assert 1.0 < c[15] < 1.25
    assert c[21] == pytest.approx(1.0)          # back after release
    assert punch_multiplier(5, -1, 1.25, 3, 8) == 1.0


def test_punch_multiplies_push_in():
    c = zoom_curve(21, 1.0, 1.2, "linear", punch_frame=10, punch_zoom=1.5, punch_attack_frames=0)
    assert c[10] == pytest.approx(1.1 * 1.5)


def test_zoom_one_is_identity_and_shape_preserved():
    x = frames()
    y = apply_zoom(x, [1.0] * 4)
    assert y.shape == x.shape and torch.equal(y, x)


@pytest.mark.parametrize("mode", ["bilinear", "bicubic"])
def test_shape_and_range(mode):
    x = frames(b=5)
    y = apply_zoom(x, [1.0, 1.1, 1.3, 2.0, 1.0], interpolation=mode, chunk_size=2)
    assert y.shape == x.shape
    assert float(y.min()) >= 0.0 and float(y.max()) <= 1.0
    assert torch.equal(y[0], x[0]) and torch.equal(y[4], x[4])
    assert not torch.allclose(y[3], x[3])


def test_zoom_two_centered_magnifies_middle():
    # Zoom 2 around the centre: output frame shows the middle half of the input.
    h, w = 16, 16
    x = torch.zeros((1, h, w, 3))
    x[:, 4:12, 4:12, :] = 1.0                     # white centre square (middle half)
    y = apply_zoom(x, [2.0], interpolation="bilinear")
    assert float(y[0, 2:14, 2:14].mean()) == pytest.approx(1.0, abs=1e-5)


def test_center_clamped_to_edges():
    x = torch.zeros((1, 16, 16, 3))
    x[:, :8, :8, 0] = 1.0                         # red top-left quadrant
    y = apply_zoom(x, [2.0], center_x=0.0, center_y=0.0, interpolation="bilinear")
    # Window is clamped to the top-left quadrant (only the last row/col blends the border).
    assert float(y[0, :-1, :-1, 0].mean()) == pytest.approx(1.0, abs=1e-5)


def test_chunking_matches_single_pass():
    x = frames(b=7)
    z = zoom_curve(7, 1.0, 1.3, "ease_out", punch_frame=2, punch_zoom=1.2)
    assert torch.allclose(apply_zoom(x, z, chunk_size=1), apply_zoom(x, z, chunk_size=64), atol=1e-6)


def test_bad_inputs():
    with pytest.raises(ValueError):
        apply_zoom(frames(b=2), [1.0])
    with pytest.raises(ValueError):
        apply_zoom(torch.zeros((4, 4, 3)), [1.0])


def test_node_contract():
    assert NODE_CLASS_MAPPINGS["ShortsAnimatedZoom"] is ShortsAnimatedZoom
    assert NODE_DISPLAY_NAME_MAPPINGS["ShortsAnimatedZoom"] == "Animated Zoom"
    spec = ShortsAnimatedZoom.INPUT_TYPES()
    assert list(spec["required"]) == ["images", "zoom_start", "zoom_end", "easing", "center_x", "center_y"]
    x = frames(b=6)
    out, curve = ShortsAnimatedZoom().zoom(x, 1.0, 1.1, "ease_in_out", 0.5, 0.5,
                                           punch_frame=2, punch_zoom=1.2)
    assert out.shape == x.shape
    assert curve.startswith("0:1.0000") and len(curve.split(", ")) == 6
