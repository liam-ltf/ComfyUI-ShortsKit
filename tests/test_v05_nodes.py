"""v0.5 nodes: Load Sequence on a real tiny mp4, WORDS precedence, word fields, warnings, examples, JS."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("PIL")

from shortskit.captions.nodes import resolve_burn_words  # noqa: E402
from shortskit.common.words_type import make_words, words_list  # noqa: E402
from shortskit.loaders.nodes import ShortsFixWords, ShortsLoadSequence, ShortsLoadWords  # noqa: E402
from shortskit.motion import nodes as motion  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
WORDS = [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.3}
         for i, w in enumerate("three nodes each that's 42 machines plus 14 control planes built by".split())]
FFMPEG = shutil.which("ffmpeg")


def defaults(cls, **overrides):
    """Keyword arguments for a node function from its INPUT_TYPES defaults."""
    kwargs = {}
    for section in ("required", "optional"):
        for name, spec in cls.INPUT_TYPES().get(section, {}).items():
            opts = spec[1] if len(spec) > 1 else {}
            if "default" in opts:
                kwargs[name] = opts["default"]
            elif isinstance(spec[0], list):
                kwargs[name] = spec[0][0]
    kwargs.update(overrides)
    return kwargs


@pytest.fixture
def seq_env(tmp_path, monkeypatch):
    if not FFMPEG:
        pytest.skip("ffmpeg not available")
    ep = tmp_path / "seq" / "ep01"
    ep.mkdir(parents=True)
    video = ep / "s01_00002_.mp4"
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=64x112:rate=10:duration=1",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=16000:duration=1",
                    "-shortest", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-c:a", "aac", str(video)], check=True)
    shutil.copy(video, ep / "s01_00001_.mp4")
    words_dir = tmp_path / "words" / "ep01" / "words"
    words_dir.mkdir(parents=True)
    (words_dir / "s01.words.json").write_text(json.dumps({"words": WORDS}))
    monkeypatch.setenv("SHORTSKIT_SEQUENCES_ROOT", str(tmp_path / "seq"))
    monkeypatch.setenv("SHORTSKIT_WORDS_ROOT", str(tmp_path / "words"))
    monkeypatch.setenv("SHORTSKIT_CONFIG", str(tmp_path / "missing.json"))
    return tmp_path


def test_load_sequence_real_video(seq_env):
    inputs = ShortsLoadSequence.INPUT_TYPES()["required"]
    assert inputs["episode"][0] == ["ep01"] and inputs["sequence"][0] == ["s01"]
    assert inputs["take"][0] == ["latest", "00001", "00002"]
    assert ShortsLoadSequence.VALIDATE_INPUTS("new_ep", "new_seq", "00009", "auto") is True
    images, audio, fps, count, words, path = ShortsLoadSequence().load("ep01", "s01", "latest", "auto")
    assert path.endswith("s01_00002_.mp4")
    assert images.shape[1:] == (112, 64, 3) and images.dtype == torch.float32 and 0 <= images.min() <= images.max() <= 1
    assert count == images.shape[0] and 9 <= count <= 11 and fps == pytest.approx(10.0)
    assert audio["sample_rate"] == 16000 and audio["waveform"].shape[0] == 1 and audio["waveform"].shape[-1] > 8000
    assert words_list(words)[1]["word"] == "nodes"
    capped = ShortsLoadSequence().load("ep01", "s01", "00001", "none", max_frames=3)
    assert capped[0].shape[0] == 3 and capped[3] == 3 and words_list(capped[4]) == []
    assert ShortsLoadSequence.IS_CHANGED("ep01", "s01", "latest", "auto") != ShortsLoadSequence.IS_CHANGED(
        "ep01", "s01", "00001", "auto")


def test_load_words_and_fix_words_ui(seq_env):
    files = ShortsLoadWords.INPUT_TYPES()["required"]["words_file"][0]
    assert files == ["ep01/s01.words.json"]
    out = ShortsLoadWords().load(files[0], time_offset=0.5)
    words, text = out["result"]
    assert words_list(words)[0]["start"] == pytest.approx(0.5) and text.startswith("three nodes")
    fixed = ShortsFixWords().fix(words, "built=billed\nnothing=here")
    assert "billed" in fixed["result"][1]
    assert any("no match" in line for line in fixed["ui"]["shortskit_changes"])
    assert fixed["ui"]["shortskit_transcript"][0] == fixed["result"][1]


def test_burn_words_precedence(tmp_path):
    path = tmp_path / "w.json"
    path.write_text(json.dumps({"words": [{"word": "fromfile", "start": 0.0, "end": 0.5}]}))
    got = resolve_burn_words(make_words(WORDS), words_spec=str(path), words_json='{"words": []}')
    assert got[0].text.lower().startswith("three")
    got = resolve_burn_words(None, words_spec=str(path))
    assert got[0].text == "fromfile"
    got = resolve_burn_words(make_words([]), words_spec=str(path))
    assert got[0].text == "fromfile"
    with pytest.raises(ValueError, match="Load Sequence"):
        resolve_burn_words(make_words([], meta={"note": "words disabled"}))
    shifted = resolve_burn_words(make_words(WORDS), time_offset=1.0)
    assert shifted[0].start == pytest.approx(1.0)


def test_word_time_and_warnings():
    warnings = []
    assert motion.word_time(WORDS, "", warnings) is None
    assert motion.word_time(WORDS, "42", warnings, lead=-0.1) == pytest.approx(1.6 - 0.1)
    assert motion.word_time(WORDS, "billed", warnings) == pytest.approx(WORDS[10]["start"])
    assert warnings and "built" in warnings[0]
    out = motion.with_warnings(("x",), warnings, "Test")
    assert out["result"] == ("x",) and out["ui"]["shortskit_warnings"] == warnings
    assert motion.with_warnings(("x",), [], "Test") == ("x",)


def test_zoom_punch_word():
    cls = motion.ShortsAnimatedZoom
    images = torch.rand((30, 32, 18, 3))

    def curve(**extra):
        out = cls().zoom(**defaults(cls, images=images, fps=10.0, punch_frame=-1, **extra))
        result = out["result"] if isinstance(out, dict) else out
        assert result[0].shape == images.shape
        return {int(k): float(v) for k, v in (p.split(":") for p in result[1].split(", "))}

    plain = curve()
    punched = curve(words=make_words(WORDS), punch_word="42")  # '42' at 1.6 s -> punch at frame 16
    assert punched[16] == pytest.approx(plain[16])
    assert punched[17] > plain[17] + 0.1
    assert max(abs(plain[i + 1] - plain[i]) for i in range(29)) < 0.01


def test_text_nodes_start_word_and_fuzzy_warning():
    words = make_words(WORDS)
    counter = motion.ShortsAnimatedCounter
    out = counter().render(**defaults(counter, words=words, count_start_word="42", end_word="billed",
                                      width=108, height=192, frames=30, fps=10.0))
    assert isinstance(out, dict) and "built" in out["ui"]["shortskit_warnings"][0]
    assert out["result"][0].shape[0] == 30
    kinetic = motion.ShortsKineticText
    out = kinetic().render(**defaults(kinetic, words=words, start_word="machines", width=108, height=192,
                                      frames=20, fps=10.0))
    assert not isinstance(out, dict)
    bars = motion.ShortsCostBar
    with pytest.raises(ValueError, match="nodes"):
        bars().render(**defaults(bars, words=words, start_word="zzqx", width=108, height=192, frames=10, fps=10.0))


def test_icons_words_socket_wins_and_warns(tmp_path):
    from PIL import Image

    Image.new("RGBA", (32, 32), (255, 0, 0, 255)).save(tmp_path / "box.png")
    tl = json.dumps([{"icon": "box", "word": "billed", "size": 40, "in": "none", "idle": "none"}])
    cls = motion.ShortsAnimatedIcons
    out = cls().render(**defaults(cls, timeline_json=tl, width=108, height=192, fps=10.0, frames=60,
                                  icon_dir=str(tmp_path), words=make_words(WORDS),
                                  words_json="/does/not/exist.json", overlay_outputs=False))
    assert isinstance(out, dict) and "billed" in out["ui"]["shortskit_warnings"][0]
    assert cls.VALIDATE_INPUTS(icon_dir="anything") is True
    assert cls.INPUT_TYPES()["required"]["icon_dir"][0][0] == "auto"


def test_sequence_pipeline_example_wired():
    data = json.loads((EXAMPLES / "sequence_pipeline_workflow.json").read_text())
    nodes = {n["id"]: n for n in data["nodes"]}
    types_ = [n["type"] for n in data["nodes"]]
    for needed in ("ShortsLoadSequence", "ShortsFixWords", "BurnCaptions", "ShortsAnimatedIcons", "VHS_VideoCombine"):
        assert needed in types_
    linked = set()
    for link_id, src, sslot, dst, dslot, kind in data["links"]:
        assert nodes[src]["outputs"][sslot]["type"] == kind
        assert nodes[dst]["inputs"][dslot]["link"] == link_id
        assert link_id in nodes[src]["outputs"][sslot]["links"]
        linked.update((src, dst))
    real = {n["id"] for n in data["nodes"] if n["type"] != "Note"}
    assert real <= linked, "orphan nodes"
    words_targets = {nodes[dst]["type"] for _, _, _, dst, _, kind in data["links"] if kind == "WORDS"}
    assert words_targets == {"ShortsFixWords", "BurnCaptions", "ShortsAnimatedIcons"}
    notes = [n for n in data["nodes"] if n["type"] == "Note"]
    assert len(notes) == len(data["groups"]) == 5
    for n in data["nodes"]:
        if n["type"] in ("ShortsLoadSequence", "ShortsFixWords", "BurnCaptions", "ShortsAnimatedIcons"):
            assert isinstance(n["widgets_values"], list)


def test_examples_have_no_brand_icons():
    for path in EXAMPLES.glob("*.json"):
        text = path.read_text().lower()
        assert "aws-" not in text and "k8s-" not in text, path.name
    assert "aws-" not in json.dumps(motion.ShortsAnimatedIcons.INPUT_TYPES()["required"]["timeline_json"])


def test_js_extensions_present():
    for name in ("shortskit_shared.js", "shortskit_loaders.js", "shortskit_icons_editor.js",
                 "burn_captions_editor.js"):
        assert (ROOT / "web" / "js" / name).is_file()
    editor = (ROOT / "web" / "js" / "shortskit_icons_editor.js").read_text()
    assert "/shortskit/" not in editor or "timeline_json" in editor
    assert "ShortsAnimatedIcons" in editor
