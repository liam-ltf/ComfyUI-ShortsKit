"""v0.5 logic without torch: config, sequence discovery, WORDS, Fix Words, fuzzy lookup, editor payloads."""

import json
import os
from pathlib import Path

import pytest

from shortskit.common import config as cfgmod
from shortskit.common import sequences as seqs
from shortskit.common.fix_words import fix_words, parse_rules
from shortskit.common.video import parse_probe
from shortskit.common.word_lookup import WordNotFoundError, lookup_word, parse_word_ref
from shortskit.common.words_type import (load_words_file, make_words, normalize_token, shift_words, transcript,
                                         words_list)
from shortskit.loaders import api

S03 = ("three nodes each just in case that's 42 machines plus 14 control planes built by the hour "
       "before a single app runs").split()


def s03_words():
    return [{"word": w, "start": round(i * 0.3, 2), "end": round(i * 0.3 + 0.25, 2)} for i, w in enumerate(S03)]


def dirs_for(tmp_path):
    d = {k: str(tmp_path / k) for k in ("input", "output", "user", "temp")}
    d["pack"] = str(tmp_path / "pack")
    return d


@pytest.fixture
def tree(tmp_path):
    """A fake ComfyUI layout with two episodes, takes, words files and icons."""
    out = tmp_path / "output" / "vera" / "sequences"
    (out / "ep04").mkdir(parents=True)
    (out / "ep05").mkdir(parents=True)
    for name in ["s01_00001_.mp4", "s02_00001_.mp4", "s02_00002_.mp4", "s02_00003_.mp4", "s10_00001_.mp4",
                 "hook_a_00001_.mp4", "voice.flac", "notes.txt"]:
        (out / "ep04" / name).write_bytes(b"x")
    (out / "ep05" / "s01_00004_.mp4").write_bytes(b"x")
    words_dir = tmp_path / "user" / "default" / "scripts" / "episodes" / "ep04" / "words"
    words_dir.mkdir(parents=True)
    (words_dir / "s02.words.json").write_text(json.dumps({"words": s03_words(), "language": "en"}))
    icons = tmp_path / "input" / "vera" / "icons"
    icons.mkdir(parents=True)
    (icons / "fa-server-plate.png").write_bytes(b"png")
    (icons / "readme.txt").write_text("no")
    cfg = cfgmod.load_config(env={}, dirs=dirs_for(tmp_path))
    return cfg, tmp_path


# ---- config ------------------------------------------------------------------

def test_config_defaults_expand_placeholders(tmp_path):
    cfg = cfgmod.load_config(env={}, dirs=dirs_for(tmp_path))
    assert cfg.sequences_root == tmp_path / "output" / "vera" / "sequences"
    assert cfg.words_root == tmp_path / "user" / "default" / "scripts" / "episodes"
    assert cfg.icon_dirs == [tmp_path / "input" / "icons", tmp_path / "input" / "vera" / "icons"]
    assert cfg.source == "defaults"


def test_config_file_and_env_overrides(tmp_path):
    conf = tmp_path / "my.json"
    conf.write_text(json.dumps({"sequences_root": "{output}/renders", "words_subdir": "", "unknown": 1}))
    env = {"SHORTSKIT_CONFIG": str(conf), "SHORTSKIT_ICON_DIRS": os.pathsep.join(["/a", "/b"])}
    cfg = cfgmod.load_config(env=env, dirs=dirs_for(tmp_path))
    assert cfg.sequences_root == tmp_path / "output" / "renders"
    assert cfg.words_subdir == ""
    assert cfg.icon_dirs == [Path("/a"), Path("/b")]
    assert str(conf) in cfg.source and "env" in cfg.source
    env2 = {"SHORTSKIT_CONFIG": str(conf), "SHORTSKIT_SEQUENCES_ROOT": "{input}/seq"}
    assert cfgmod.load_config(env=env2, dirs=dirs_for(tmp_path)).sequences_root == tmp_path / "input" / "seq"


def test_config_bad_file(tmp_path):
    conf = tmp_path / "bad.json"
    conf.write_text("{nope")
    with pytest.raises(ValueError, match="not valid JSON"):
        cfgmod.load_config(env={"SHORTSKIT_CONFIG": str(conf)}, dirs=dirs_for(tmp_path))


# ---- sequences ---------------------------------------------------------------

def test_split_take():
    assert seqs.split_take("s02_00003_") == ("s02", "00003")
    assert seqs.split_take("hook_a_00001_") == ("hook_a", "00001")
    assert seqs.split_take("plain") == ("plain", "")


def test_discover_takes_and_words(tree):
    cfg, _ = tree
    found = seqs.discover(cfg)
    assert list(found) == ["ep04", "ep05"]
    assert list(found["ep04"]) == ["s01", "s02", "s10", "hook_a"]
    s02 = found["ep04"]["s02"]
    assert s02.ordered_takes() == ["00001", "00002", "00003"] and s02.latest() == "00003"
    assert s02.words is not None and found["ep04"]["s01"].words is None
    assert seqs.all_sequence_names(found)[:3] == ["s01", "s02", "s10"]


def test_resolve_latest_take_and_errors(tree):
    cfg, _ = tree
    seq, take, path = seqs.resolve(cfg, "ep04", "s02", "latest")
    assert take == "00003" and path.name == "s02_00003_.mp4"
    assert seqs.resolve(cfg, "ep04", "s02", "00001")[2].name == "s02_00001_.mp4"
    with pytest.raises(ValueError, match="s02"):
        seqs.resolve(cfg, "ep04", "s02", "00009")
    with pytest.raises(ValueError):
        seqs.resolve(cfg, "ep04", "s99")
    with pytest.raises(ValueError):
        seqs.resolve(cfg, "ep99", "s01")


def test_catalog_and_words_files(tree):
    cfg, _ = tree
    cat = seqs.catalog(cfg)
    assert cat["episodes"]["ep04"]["s02"]["latest"] == "00003"
    assert cat["episodes"]["ep04"]["s02"]["words"]
    assert "ep04/s02.words.json" in cat["words_files"]
    ids = [i for i, _ in seqs.words_files(cfg)]
    assert ids == ["ep04/s02.words.json"]
    assert seqs.resolve_words_file(cfg, "ep04/s02.words.json").name == "s02.words.json"
    with pytest.raises(ValueError):
        seqs.resolve_words_file(cfg, "../../etc/passwd")


def test_save_upload_validates_and_lists(tree):
    cfg, _ = tree
    file_id = seqs.save_upload(cfg, "../My Words!.json", json.dumps({"words": s03_words()}).encode())
    assert file_id.startswith("uploads/") and "/" not in file_id[len("uploads/"):]
    assert file_id in [i for i, _ in seqs.words_files(cfg)]
    assert seqs.resolve_words_file(cfg, file_id).parent == cfg.uploads_dir
    with pytest.raises(ValueError):
        seqs.save_upload(cfg, "bad.json", b"not json")


# ---- WORDS type ----------------------------------------------------------------

def test_words_type_roundtrip(tmp_path):
    w = make_words(s03_words(), source="test", meta={"a": 1})
    assert words_list(w)[0]["word"] == "three"
    assert words_list(s03_words())[1]["word"] == "nodes"
    assert words_list(json.dumps({"words": s03_words()}))[2]["word"] == "each"
    p = tmp_path / "w.json"
    p.write_text(json.dumps({"words": s03_words(), "language": "en"}))
    loaded = load_words_file(p)
    assert loaded["meta"].get("language") == "en"
    assert words_list(str(p))[0]["word"] == "three"
    shifted = shift_words(w, 1.0)
    assert words_list(shifted)[1]["start"] == pytest.approx(1.3)
    assert transcript(w).startswith("three nodes each")
    assert normalize_token("Built,") == "built" and normalize_token("42%") == "42%"


# ---- Fix Words -------------------------------------------------------------------

def test_fix_words_basic_case_insensitive_keeps_timing():
    words = s03_words()
    fixed, changes, unmatched = fix_words(words, "BUILT=billed")
    i = S03.index("built")
    assert fixed[i]["word"] == "billed" and fixed[i]["start"] == words[i]["start"]
    assert fixed[i]["end"] == words[i]["end"] and changes and not unmatched
    assert len(fixed) == len(words)


def test_fix_words_occurrence_comments_unmatched():
    words = [{"word": w, "start": i, "end": i + 0.5} for i, w in enumerate("built it, Built again built.".split())]
    fixed, _, unmatched = fix_words(words, "# comment\n// another\nbuilt#2=billed\nzzz=yyy")
    assert [w["word"] for w in fixed] == ["built", "it,", "Billed", "again", "built."]
    assert unmatched and "zzz" in unmatched[0]
    fixed, _, _ = fix_words(words, "built=billed")
    assert [w["word"] for w in fixed] == ["billed", "it,", "Billed", "again", "billed."]


def test_fix_words_multi_token_split_and_delete():
    words = [{"word": w, "start": float(i), "end": i + 1.0} for i, w in enumerate("cube cuttle is great".split())]
    fixed, _, _ = fix_words(words, "cube cuttle -> kubectl")
    assert [w["word"] for w in fixed] == ["kubectl", "is", "great"]
    assert fixed[0]["start"] == 0.0 and fixed[0]["end"] == 2.0
    fixed, _, _ = fix_words(words, "great=really great")
    assert [w["word"] for w in fixed][-2:] == ["really", "great"]
    assert fixed[-2]["start"] == 3.0 and fixed[-1]["end"] == 4.0 and fixed[-2]["end"] <= fixed[-1]["start"]
    fixed, _, _ = fix_words(words, "is=")
    assert [w["word"] for w in fixed] == ["cube", "cuttle", "great"]


def test_parse_rules_errors():
    assert len(parse_rules("a=b\n\n c -> d ")) == 2
    with pytest.raises(ValueError):
        parse_rules("no separator here")


# ---- fuzzy word lookup -----------------------------------------------------------

def test_lookup_exact_nth_and_multiword():
    words = s03_words()
    hit = lookup_word(words, "control planes")
    assert hit.exact and hit.start == words[S03.index("control")]["start"]
    words2 = [{"word": w, "start": float(i), "end": i + 0.5} for i, w in enumerate("go go go".split())]
    assert lookup_word(words2, "go#3").start == 2.0
    assert lookup_word(words2, "go", nth=2).start == 1.0
    assert parse_word_ref("billed#2") == ("billed", 2)
    with pytest.raises(WordNotFoundError):
        lookup_word(words2, "go#4")


def test_lookup_fuzzy_warns_and_errors_list_words():
    words = s03_words()
    hit = lookup_word(words, "billed")
    assert not hit.exact and hit.matched == "built"
    assert "billed" in hit.warning and "built" in hit.warning and "Fix Words" in hit.warning
    with pytest.raises(WordNotFoundError) as err:
        lookup_word(words, "zzqx")
    assert "nodes" in str(err.value) and "machines" in str(err.value)


# ---- probe parsing -----------------------------------------------------------------

def test_parse_probe():
    text = """Input #0, mov,mp4,m4a,3gp,3g2,mj2, from 'x.mp4':
  Duration: 00:00:07.84, start: 0.000000, bitrate: 3000 kb/s
  Stream #0:0[0x1](und): Video: h264 (High) (avc1 / 0x31637661), yuv420p(progressive), 1080x1920 [SAR 1:1 DAR 9:16], 2900 kb/s, 25 fps, 25 tbr, 12800 tbn (default)
  Stream #0:1[0x2](und): Audio: aac (LC) (mp4a / 0x6134706D), 44100 Hz, stereo, fltp, 128 kb/s (default)"""
    info = parse_probe(text)
    assert (info.width, info.height) == (1080, 1920)
    assert info.fps == pytest.approx(25.0) and info.duration == pytest.approx(7.84)
    assert info.audio_rate == 44100 and info.audio_channels == 2 and info.has_audio


# ---- editor payloads (routes) --------------------------------------------------------

def test_words_payload_with_fixes_and_offset(tree):
    cfg, _ = tree
    data = api.words_payload(cfg, episode="ep04", sequence="s02", fixes="built=billed", offset=1.0)
    assert not data["error"] and "billed" in data["transcript"] and data["changes"]
    assert data["words"][0]["start"] == pytest.approx(1.0)
    data = api.words_payload(cfg, file_id="ep04/s02.words.json")
    assert data["words"] and "built" in data["transcript"]
    missing = api.words_payload(cfg, episode="ep04", sequence="s01")
    assert missing["error"] and not missing["words"]
    off = api.words_payload(cfg, episode="ep04", sequence="s02", words_choice="none")
    assert not off["words"]


def test_icon_listing_and_allowlist(tree):
    cfg, tmp = tree
    listing = api.icon_listing(cfg, "auto")
    names = [i["name"] for i in listing["icons"]]
    assert names == ["fa-server-plate"]
    icon_dir = str(tmp / "input" / "vera" / "icons")
    assert icon_dir in api.icon_dir_choices(cfg)
    assert api.icon_file(cfg, icon_dir, "fa-server-plate.png") is not None
    assert api.icon_file(cfg, icon_dir, "../../../user/x.png") is None
    assert api.icon_file(cfg, icon_dir, "readme.txt") is None
    assert api.icon_file(cfg, str(tmp), "anything.png") is None
