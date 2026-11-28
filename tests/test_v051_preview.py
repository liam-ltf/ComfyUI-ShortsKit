"""v0.5.1 editor preview: frame-snapped cached stills, strip sprite, resolved timeline, routes, JS parity."""

import asyncio
import json
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("PIL")

from shortskit.common import config as cfgmod  # noqa: E402
from shortskit.common import video  # noqa: E402
from shortskit.loaders import api  # noqa: E402
from shortskit.motion.icons import ANIM_PARAMS, item_state, parse_timeline  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FFMPEG = shutil.which("ffmpeg")
NODE = shutil.which("node")
WORDS = [{"word": w, "start": round(i * 0.4, 2), "end": round(i * 0.4 + 0.3, 2)}
         for i, w in enumerate("three nodes each that's 42 machines plus 14 control planes built by".split())]


@pytest.fixture
def seq_cfg(tmp_path):
    if not FFMPEG:
        pytest.skip("ffmpeg not available")
    ep = tmp_path / "output" / "vera" / "sequences" / "ep01"
    ep.mkdir(parents=True)
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=90x160:rate=25:duration=3",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", str(ep / "s01_00001_.mp4")], check=True)
    dirs = {k: str(tmp_path / k) for k in ("input", "output", "user", "temp")}
    cfg = cfgmod.load_config(env={}, dirs=dirs)
    api.STILL_CACHE = video.BytesLRU()
    return cfg


# ---- pure helpers -------------------------------------------------------------------

def test_frame_time_and_width():
    info = video.VideoInfo(width=1080, height=1920, fps=25.0, duration=9.0)
    assert video.frame_time(info, 1.013) == pytest.approx(1.0)
    assert video.frame_time(info, 1.03) == pytest.approx(1.04)
    assert video.frame_time(info, -3) == 0.0
    assert video.frame_time(info, 99) == pytest.approx(8.96)
    assert video.clamp_width("abc") == 360 and video.clamp_width(5000) == 1080 and video.clamp_width(10) == 64
    assert video.clamp_width(361) == 360


def test_bytes_lru_evicts_oldest():
    lru = video.BytesLRU(max_bytes=10)
    lru.put("a", b"1234")
    lru.put("b", b"1234")
    assert lru.get("a") == b"1234"  # a is now most recent
    lru.put("c", b"1234")
    assert lru.get("b") is None and lru.get("a") and lru.get("c") and lru.size <= 10
    assert lru.hits >= 2 and lru.misses == 1


def test_prune_cache(tmp_path):
    import os
    import time

    for i in range(6):
        p = tmp_path / f"still_{i}.jpg"
        p.write_bytes(b"x")
        os.utime(p, (time.time() + i, time.time() + i))
    assert video.prune_cache(tmp_path, max_files=4, pattern="still_*.jpg") == 2
    assert sorted(p.name for p in tmp_path.iterdir()) == [f"still_{i}.jpg" for i in range(2, 6)]


def test_strip_layout_caps_tiles():
    info = video.VideoInfo(width=1080, height=1920, fps=25.0, duration=9.0)
    lay = video.strip_layout(info, step=0.5, width=180)
    assert lay["count"] == 19 and lay["cols"] == 10 and lay["rows"] == 2
    assert lay["tile_w"] == 180 and lay["tile_h"] == 320 and lay["times"][1] == 0.5
    long = video.strip_layout(video.VideoInfo(1080, 1920, 25.0, 600.0), step=0.5)
    assert long["count"] <= 120 and long["step"] > 0.5


# ---- real video: stills, cache, strip -----------------------------------------------------

def test_still_bytes_snaps_and_caches(seq_cfg, monkeypatch):
    data, t = api.still_bytes(seq_cfg, "ep01", "s01", "latest", 1.013, 120)
    assert data[:2] == b"\xff\xd8" and t == pytest.approx(1.0)
    stills = list((seq_cfg.temp_dir / "shortskit_stills").glob("still_*.jpg"))
    assert len(stills) == 1
    # Same frame (1.005 snaps to 1.00) comes from memory: ffmpeg must not run again.
    monkeypatch.setattr(video.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("ffmpeg ran")))
    again, t2 = api.still_bytes(seq_cfg, "ep01", "s01", "latest", 1.005, 120)
    assert again == data and t2 == t and api.STILL_CACHE.hits == 1
    # Memory cleared: still served from the disk cache without ffmpeg.
    api.STILL_CACHE = video.BytesLRU()
    assert api.still_bytes(seq_cfg, "ep01", "s01", "latest", 1.0, 120)[0] == data


def test_still_widths_differ(seq_cfg):
    from PIL import Image

    small = api.still_for(seq_cfg, "ep01", "s01", "latest", 0.5, 64)
    big = api.still_for(seq_cfg, "ep01", "s01", "latest", 0.5, 90)
    assert Image.open(small).size[0] == 64 and Image.open(big).size[0] == 90


def test_sequence_info_and_strip(seq_cfg):
    from PIL import Image

    info = api.sequence_info(seq_cfg, "ep01", "s01")
    assert info["fps"] == pytest.approx(25.0) and info["duration"] == pytest.approx(3.0, abs=0.1)
    assert (info["width"], info["height"]) == (90, 160) and info["take"] == "00001"
    path, layout = api.strip_for(seq_cfg, "ep01", "s01", "latest", 0.5, 64)
    assert layout["count"] == 7 and layout["cols"] == 7 and layout["rows"] == 1
    im = Image.open(path)
    assert im.size == (layout["cols"] * layout["tile_w"], layout["rows"] * layout["tile_h"])
    again, _ = api.strip_for(seq_cfg, "ep01", "s01", "latest", 0.5, 64)
    assert again == path
    with pytest.raises(ValueError):
        api.strip_for(seq_cfg, "ep01", "nope")


# ---- resolved timeline -------------------------------------------------------------------

def test_icons_preview_resolves_like_the_node():
    tl = json.dumps([
        {"icon": "a", "word": "nodes", "end_word": "42", "count": 3, "spacing": 20, "stagger": 0.1, "x": 50},
        {"icon": "b", "word": "billed", "in": "slide", "out": "slide"},
    ])
    data = api.icons_preview(tl, {"words": WORDS}, clip_end=6.0)
    assert not data["error"] and len(data["items"]) == 4
    rows = [it for it in data["items"] if it["src"] == 0]
    assert [round(it["dx"], 3) for it in rows] == [-20.0, 0.0, 20.0]
    assert rows[1]["start"] == pytest.approx(0.4 - 0.08 + 0.1)
    billed = [it for it in data["items"] if it["src"] == 1][0]
    assert billed["end"] == 6.0 and billed["start"] == pytest.approx(4.0 - 0.08)
    assert any("built" in w for w in data["warnings"])
    dup = api.icons_preview('[{"icon": "a", "word": "billed"}, {"icon": "b", "word": "billed"}]', {"words": WORDS})
    assert len(dup["warnings"]) == 1
    assert api.icons_preview("not json")["error"]
    assert api.icons_preview("", None)["items"] == []
    assert api.icons_preview("[{\"icon\": \"a\", \"word\": \"zzqx\"}]", {"words": WORDS})["error"]


def test_anim_spec_is_python_table():
    spec = api.anim_spec()
    assert spec["params"] is ANIM_PARAMS and "orbit" in spec["idle"]
    json.dumps(spec)


# ---- routes (fake aiohttp / PromptServer, no network) ------------------------------------

class _Resp:
    def __init__(self, body=None, status=200, content_type="", headers=None, json_data=None, path=None):
        self.body, self.status, self.content_type = body, status, content_type
        self.headers, self.json_data, self.path = headers or {}, json_data, path


class _Routes:
    def __init__(self):
        self.handlers = {}

    def get(self, path):
        return lambda fn: self.handlers.setdefault(("GET", path), fn)

    def post(self, path):
        return lambda fn: self.handlers.setdefault(("POST", path), fn)


class _Request:
    def __init__(self, query=None, body=None):
        self.rel_url = types.SimpleNamespace(query=query or {})
        self._body = body

    async def json(self):
        return self._body


@pytest.fixture
def routes(monkeypatch, seq_cfg):
    web = types.ModuleType("aiohttp.web")
    web.json_response = lambda data, status=200: _Resp(json_data=data, status=status)
    web.Response = lambda body=None, status=200, content_type="", headers=None, text=None: _Resp(
        body if body is not None else text, status, content_type, headers)
    web.FileResponse = lambda path, headers=None: _Resp(path=path, headers=headers)
    aiohttp = types.ModuleType("aiohttp")
    aiohttp.web = web
    table = _Routes()
    server = types.ModuleType("server")
    server.PromptServer = types.SimpleNamespace(instance=types.SimpleNamespace(routes=table))
    monkeypatch.setitem(sys.modules, "aiohttp", aiohttp)
    monkeypatch.setitem(sys.modules, "aiohttp.web", web)
    monkeypatch.setitem(sys.modules, "server", server)
    monkeypatch.setattr(api, "config", lambda: seq_cfg)
    from shortskit.loaders import routes as routes_mod

    assert routes_mod.register_routes() is True
    return table.handlers


def _call(handlers, method, path, **kw):
    return asyncio.run(handlers[(method, path)](_Request(**kw)))


def test_routes_still_strip_info_spec_preview(routes):
    for key in [("GET", "/shortskit/still"), ("GET", "/shortskit/strip"), ("GET", "/shortskit/sequence_info"),
                ("GET", "/shortskit/anim_spec"), ("POST", "/shortskit/icons_preview")]:
        assert key in routes
    seq = {"episode": "ep01", "sequence": "s01", "take": "latest"}
    still = _call(routes, "GET", "/shortskit/still", query={**seq, "t": "0.52", "width": "64"})
    assert still.status == 200 and still.content_type == "image/jpeg" and still.body[:2] == b"\xff\xd8"
    assert still.headers["X-ShortsKit-Time"] == "0.5200"
    bad = _call(routes, "GET", "/shortskit/still", query={"episode": "ep01", "sequence": "zz"})
    assert bad.status == 404 and "error" in bad.json_data
    meta = _call(routes, "GET", "/shortskit/strip", query={**seq, "step": "1", "width": "64"})
    assert meta.json_data["count"] == 4
    img = _call(routes, "GET", "/shortskit/strip", query={**seq, "step": "1", "width": "64", "image": "1"})
    assert Path(img.path).is_file()
    info = _call(routes, "GET", "/shortskit/sequence_info", query=seq)
    assert info.json_data["fps"] == pytest.approx(25.0)
    spec = _call(routes, "GET", "/shortskit/anim_spec")
    assert spec.json_data["params"]["idle"]["bob"]["half_period"] == 0.55
    prev = _call(routes, "POST", "/shortskit/icons_preview",
                 body={"timeline": '[{"icon": "a", "word": "42"}]', "words": {"words": WORDS}, "clip_end": 3})
    assert prev.json_data["items"][0]["end"] == 3.0
    junk = _call(routes, "POST", "/shortskit/icons_preview", body=["x"])
    assert junk.status == 400


# ---- JS preview parity with the Python render (needs node) -------------------------------

@pytest.mark.skipif(not NODE, reason="node not available")
def test_js_preview_matches_python(tmp_path):
    for name in ("shortskit_anim.js", "shortskit_timeline.js"):
        shutil.copy(ROOT / "web" / "js" / name, tmp_path / name.replace(".js", ".mjs"))
    specs = []
    for anim_in in ("pop", "slide", "drop", "fade", "none"):
        for idle in ("none", "float", "bob", "wiggle", "pulse", "orbit"):
            for out in ("fade", "shrink", "slide", "none"):
                specs.append({"icon": "a", "start": 1.0, "end": 3.0, "x": 40, "y": 35, "size": 150, "in": anim_in,
                              "idle": idle, "out": out, "from": "top", "rotation": 5})
    items = parse_timeline(specs)
    times = [0.9, 1.0, 1.05, 1.2, 1.36, 2.0, 2.5, 2.8, 2.95, 3.0, 3.1]
    expected = []
    for it in items:
        row = []
        for t in times:
            st = item_state(it, t, 1080, 1920)
            row.append(None if st is None else [st["cx"], st["cy"], st["scale"], st["rotation"], st["alpha"]])
        expected.append(row)
    from shortskit.motion.icons import item_to_dict

    payload = {"items": [item_to_dict(it) for it in items], "times": times, "params": ANIM_PARAMS,
               "specs": [{"icon": "a", "word": "nodes", "end_word": "42", "count": 3, "spacing": 20},
                         {"icon": "b", "start": 2.0, "duration": 1.5, "out": "slide"}],
               "words": WORDS}
    (tmp_path / "in.json").write_text(json.dumps(payload))
    script = tmp_path / "run.mjs"
    script.write_text("""
import { readFileSync } from "node:fs";
import { itemState, DEFAULT_PARAMS } from "./shortskit_anim.mjs";
import { localResolve, wordIndexAt, findWordIndex } from "./shortskit_timeline.mjs";
const p = JSON.parse(readFileSync(new URL("./in.json", import.meta.url)));
const states = p.items.map((it) => p.times.map((t) => {
  const s = itemState(it, t, 1080, 1920, p.params);
  return s ? [s.cx, s.cy, s.scale, s.rotation, s.alpha] : null;
}));
const defaults = p.items.map((it) => p.times.map((t) => {
  const s = itemState(it, t, 1080, 1920);
  return s ? [s.cx, s.cy, s.scale, s.rotation, s.alpha] : null;
}));
console.log(JSON.stringify({
  states, defaults, defaultParams: DEFAULT_PARAMS,
  resolved: localResolve(p.specs, p.words, 9.0),
  at: [wordIndexAt(p.words, 0), wordIndexAt(p.words, 0.85), wordIndexAt(p.words, -1), wordIndexAt(p.words, 99)],
  find: [findWordIndex(p.words, "control planes"), findWordIndex(p.words, "NODES"), findWordIndex(p.words, "nodes#2")],
}));
""")
    out = json.loads(subprocess.run([NODE, str(script)], capture_output=True, text=True, check=True).stdout)
    assert out["defaultParams"] == json.loads(json.dumps(ANIM_PARAMS))
    for got_rows in (out["states"], out["defaults"]):
        for exp_row, got_row in zip(expected, got_rows):
            for exp, got in zip(exp_row, got_row):
                assert (exp is None) == (got is None)
                if exp is not None:
                    assert got == pytest.approx(exp, abs=1e-6)
    py = parse_timeline(payload["specs"], words_source={"words": WORDS}, clip_end=9.0)
    js = out["resolved"]
    assert len(js) == len(py)
    for a, b in zip(sorted(js, key=lambda d: (d["start"], d["x"])), sorted(py, key=lambda d: (d.start, d.x))):
        assert a["start"] == pytest.approx(b.start) and a["end"] == pytest.approx(b.end)
        assert a["x"] == pytest.approx(b.x) and a["to"] == b.to_dir and a["phase"] == pytest.approx(b.phase)
    assert out["at"] == [0, 2, -1, -1]
    assert out["find"] == [8, 1, -1]


def test_icons_example_has_load_sequence_wired():
    data = json.loads((ROOT / "examples" / "animated_icons_workflow.json").read_text())
    nodes = {n["id"]: n for n in data["nodes"]}
    by_type = {n["type"]: n for n in data["nodes"]}
    assert "VHS_LoadVideoPath" not in by_type
    load, icons = by_type["ShortsLoadSequence"], by_type["ShortsAnimatedIcons"]
    assert load["widgets_values"][:3] == ["ep04", "s03", "latest"]
    wired = {(nodes[s]["type"], nodes[d]["inputs"][ds]["name"]) for _, s, _, d, ds, _ in data["links"]
             if d == icons["id"]}
    assert wired == {("ShortsLoadSequence", "images"), ("ShortsLoadSequence", "fps"), ("ShortsLoadSequence", "words")}
    for link_id, src, sslot, dst, dslot, kind in data["links"]:
        assert nodes[src]["outputs"][sslot]["type"] == kind and nodes[dst]["inputs"][dslot]["link"] == link_id
    linked = {x for link in data["links"] for x in (link[1], link[3])}
    assert {n["id"] for n in data["nodes"] if n["type"] != "Note"} <= linked


def test_editor_js_uses_new_routes():
    editor = (ROOT / "web" / "js" / "shortskit_icons_editor.js").read_text()
    for needle in ("/shortskit/icons_preview", "/shortskit/anim_spec", "/shortskit/sequence_info",
                   "Connect Load Sequence", "itemState", 'type = "range"'):
        assert needle in editor
