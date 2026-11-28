"""v0.6 cards: render sizes, mask alpha, word timing, warnings, Animated Icons cards, thumbnail route, JS helpers."""

import asyncio
import json
import shutil
import subprocess
import sys
import types
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from shortskit.cards import build as B
from shortskit.cards import render as R
from shortskit.cards import style as S
from shortskit.cards.nodes import NODE_CLASS_MAPPINGS as CARDS
from shortskit.cards.nodes import card_image
from shortskit.loaders import api
from shortskit.motion.nodes import ShortsAnimatedIcons

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
# S03 timings (subset): "three nodes ... 42 machines plus 14 control planes billed by the hour before a single app runs"
WORDS = {"words": [{"word": w, "start": s, "end": s + 0.25} for w, s in [
    ("three", 0.0), ("nodes", 1.08), ("42", 3.52), ("machines", 3.8), ("control", 5.66), ("planes", 6.0),
    ("billed", 6.38), ("hour", 6.92), ("before", 7.2), ("single", 7.96), ("app", 8.22), ("runs", 8.48)]]}
FPS = 10.0
W, H = 540, 960


def defaults(cls) -> dict:
    out = {}
    for key, (kind, *opts) in cls.INPUT_TYPES()["required"].items():
        opts = opts[0] if opts else {}
        out[key] = opts.get("default", kind[0] if isinstance(kind, list) else None)
    return out


def result(r):
    return r["result"] if isinstance(r, dict) else r


def warnings_of(r):
    return r["ui"]["shortskit_warnings"] if isinstance(r, dict) else []


def run_motion(name, frames=95, **kw):
    cls = CARDS[name]
    args = defaults(cls)
    args.update(width=W, height=H, fps=FPS, frames=frames)
    opt = {k: kw.pop(k) for k in list(kw) if k not in args}
    args.update(kw)
    r = cls().render(**args, **opt)
    return result(r), warnings_of(r)


def alpha_at(mask, t):
    return float(mask[int(round(t * FPS))].sum())


# ---- static renders ----------------------------------------------------------------------------

@pytest.mark.parametrize("layout", R.STORY_LAYOUTS)
def test_story_layouts_render_trimmed_rgba(layout):
    im = B.final_card("ShortsStoryCard", {"layout": layout, "title": "machines", "value": "42",
                                          "subtitle": "billed by the hour", "card_width": 840})
    assert im.mode == "RGBA"
    assert im.getchannel("A").getbbox() == (0, 0, im.width, im.height)  # trimmed
    if layout != "pill":
        assert 840 <= im.width <= 840 + 2 * S.PAD + S.SHADOW + S.RIM
    assert im.getpixel((im.width // 2, im.height // 2))[3] == 255


def test_story_number_matches_mockup_size_and_band_colour():
    im = R.story_card("number", "machines", "42", "billed by the hour")
    assert im.size == (840 + 2 * S.PAD + S.SHADOW, 430 + 2 * S.PAD + S.SHADOW)
    assert im.getpixel((S.PAD + 420, S.PAD + 430 - 20))[:3] == S.YELLOW[:3]
    fix = B.story({"layout": "fix", "title": "Share one cluster", "value": "FIX", "subtitle": ""})
    assert fix.getpixel((S.PAD + 420, S.PAD + 20))[:3] == S.GREEN[:3]  # auto accent = green for fix


def test_static_nodes_output_image_mask_card():
    for name, cls_kw in (("ShortsStoryCard", {}), ("ShortsAlertCard", {"severity": "critical"})):
        cls = CARDS[name]
        args = defaults(cls)
        args.update(cls_kw)
        img, mask, card = result(cls().render(**args))
        assert img.shape[0] == 1 and img.shape[-1] == 3 and mask.shape == img.shape[:3]
        assert mask[0, 0, 0] == 0.0 and mask[0, mask.shape[1] // 2, mask.shape[2] // 2] == 1.0  # alpha = card
        assert card["rgba"].shape[:2] == tuple(img.shape[1:3]) and card["rgba"].shape[2] == 4
        assert np.allclose(card["rgba"][..., 3] / 255.0, mask[0].numpy(), atol=1 / 255)


def test_scale_and_accent():
    big = B.final_card("ShortsAlertCard", {"scale": 1.5})
    small = B.final_card("ShortsAlertCard", {"scale": 1.0})
    assert abs(big.width - small.width * 1.5) <= 2
    assert S.parse_color("auto", S.RED) == S.RED and S.parse_color("#00ff00")[:3] == (0, 255, 0)
    with pytest.raises(ValueError):
        S.parse_color("not-a-colour")


def test_alert_banner_and_icon_warning():
    warnings = []
    im = B.final_card("ShortsAlertCard", {"style": "banner", "icon": "fa-does-not-exist"}, warnings)
    assert im.width >= 900 and warnings and "not found" in warnings[0]


def test_card_from_image_inverts_load_image_mask():
    img = torch.ones((1, 4, 6, 3)) * 0.5
    hole = torch.zeros((1, 4, 6))
    hole[0, :, :3] = 1.0  # Load Image: 1 = transparent
    (card,) = CARDS["ShortsCardFromImage"]().build(img, "x", True, hole)
    a = card["rgba"][..., 3]
    assert a[0, 0] == 0 and a[0, 5] == 255
    (card2,) = CARDS["ShortsCardFromImage"]().build(img, "x", False, hole)
    assert card2["rgba"][0, 0, 3] == 255


# ---- parsers --------------------------------------------------------------------------------

def test_parsers():
    lines = R.parse_invoice_lines("Control planes x14 = $1,022 @ control\n# comment\nSupport = $99")
    assert (lines[0].label, lines[0].qty, lines[0].amount, lines[0].word) == ("Control planes", "×14", "$1,022", "control")
    assert (lines[1].label, lines[1].qty, lines[1].word) == ("Support", "", "")
    chat = R.parse_chat("A: did you see the invoice? @ invoice\nS: no")
    assert (chat[0].speaker, chat[0].text, chat[0].word) == ("A", "did you see the invoice?", "invoice")
    assert B.parse_items("Share clusters @ share\nCap idle") == [("Share clusters", "share"), ("Cap idle", "")]
    assert B.parse_chapters("BILL|FIX") == ["BILL", "FIX"]
    assert R.parse_clock("FRI 23:00") == (4, 1380)
    assert R.format_clock(4, 1380 + 37 * 60) == "SUN  12:00"
    clock, label, _ = B.timer_text({"start_clock": "FRI 23:00", "hours": 37, "label": "billed: {h}h"}, 1.0)
    assert (clock, label) == ("SUN  12:00", "billed: 37h")
    warnings = []
    assert len(B.parse_items("\n".join(f"i{k}" for k in range(9)), warnings)) == B.MAX_ITEMS and warnings


# ---- motion timing on words -------------------------------------------------------------------

def test_invoice_lines_total_and_stamp_follow_words():
    out, warns = run_motion("ShortsInvoiceCard", lines="A x1 = $1 @ control\nB x2 = $2 @ billed",
                            total_word="hour", stamp_word="before", start_word="machines", words=WORDS,
                            anim_in="fade")
    comp, overlay, mask = out
    assert comp.shape == (95, H, W, 3) and mask.shape == (95, H, W)
    assert alpha_at(mask, 3.5) == 0 and alpha_at(mask, 4.3) > 0  # appears on 'machines' (3.8 - 0.1)
    # Line B is drawn at 'billed' (6.38): pixels change between 6.2 and 6.7, not between 5.9 and 6.2.
    assert torch.equal(overlay[62], overlay[59]) or float((overlay[62] - overlay[59]).abs().sum()) < 1.0
    assert float((overlay[67] - overlay[62]).abs().sum()) > 10
    assert not warns


def test_checklist_ticks_on_words_and_warns_on_closest_word():
    out, warns = run_motion("ShortsChecklistCard", items="One @ single\nTwo @ app\nThree @ runz",
                            start_word="before", words=WORDS)
    overlay = out[1]
    assert float((overlay[int(8.1 * FPS)] - overlay[int(7.8 * FPS)]).abs().sum()) > 10  # 'single' tick
    assert any("runz" in w for w in warns)


def test_words_without_transcript_warn_instead_of_failing():
    out, warns = run_motion("ShortsChecklistCard", frames=20)
    assert out[2].shape[0] == 20 and any("ignored" in w for w in warns)


def test_series_progress_follows_chapter_word():
    out, _ = run_motion("ShortsSeriesProgress", chapter_words="before", words=WORDS, anim_in="none")
    mask = out[2]
    assert mask.shape[0] == 95 and alpha_at(mask, 0.0) > 0
    # Default placement sits below the TikTok top band (y >= 240 at 1920).
    rows = torch.nonzero(mask[50].sum(dim=1)).flatten()
    assert rows.min().item() >= 240 * H / 1920 - 2


def test_run_timer_static_and_motion():
    cls = CARDS["ShortsRunTimer"]
    args = defaults(cls)
    args.update(mode="static")
    comp, overlay, mask, card = result(cls().render(**args))
    assert comp.shape[0] == 1 and card["kind"] == "timer" and mask.max() == 1.0
    out, warns = run_motion("ShortsRunTimer", start_word="42", end_word="hour", words=WORDS, anim_in="none")
    overlay = out[1]
    assert len(out) == 4 and not warns
    assert float((overlay[int(5.0 * FPS)] - overlay[int(4.5 * FPS)]).abs().sum()) > 10  # clock runs
    assert torch.equal(overlay[int(8.0 * FPS)], overlay[int(9.0 * FPS)])  # stopped after 'hour'


@pytest.mark.parametrize("name", ["ShortsBeforeAfterCard", "ShortsTeamChat"])
def test_other_motion_cards_render(name):
    out, warns = run_motion(name, frames=40)
    assert out[0].shape == (40, H, W, 3) and float(out[2][-1].max()) == 1.0


def test_motion_default_placement_in_safe_zone():
    for name in ("ShortsInvoiceCard", "ShortsBeforeAfterCard", "ShortsChecklistCard", "ShortsTeamChat",
                 "ShortsRunTimer"):
        out, _ = run_motion(name, frames=60, anim_in="none")
        rows = torch.nonzero(out[2][-1].sum(dim=1)).flatten()
        assert rows.min().item() >= 240 * H / 1920 - 2, name
        assert rows.max().item() <= 880 * H / 1920, name  # above Vera's head


# ---- Animated Icons with cards ----------------------------------------------------------------

def _icons_args(timeline):
    return dict(timeline_json=json.dumps(timeline), width=1080, height=1920, fps=FPS, frames=10, time_offset=0.0,
                icon_dir="auto", shadow=True)


def test_animated_icons_uses_card_at_native_width():
    cls = CARDS["ShortsStoryCard"]
    _, _, card = result(cls().render(**defaults(cls)))
    r = ShortsAnimatedIcons().render(**_icons_args([{"icon": "card:1", "start": 0, "x": 50, "y": 30,
                                                     "in": "none", "idle": "none"}]), card_1=card)
    mask = result(r)[2]
    cols = torch.nonzero(mask[5].sum(dim=0)).flatten()
    assert abs((cols.max() - cols.min() + 1).item() - card["rgba"].shape[1]) <= 2
    r = ShortsAnimatedIcons().render(**_icons_args([{"icon": "card:1", "start": 0, "size": 400, "in": "none",
                                                     "idle": "none"}]), card_1=card)
    cols = torch.nonzero(result(r)[2][5].sum(dim=0)).flatten()
    assert abs((cols.max() - cols.min() + 1).item() - 400) <= 2
    with pytest.raises(ValueError, match="card_2"):
        ShortsAnimatedIcons().render(**_icons_args([{"icon": "card:2", "start": 0}]), card_1=card)


def test_animated_icons_inputs_backward_compatible():
    opt = list(ShortsAnimatedIcons.INPUT_TYPES()["optional"])
    assert opt[:4] == ["images", "words_json", "overlay_outputs", "words"]
    assert opt[4:] == ["card_1", "card_2", "card_3", "card_4"]


def test_card_image_roundtrip():
    cls = CARDS["ShortsAlertCard"]
    _, _, card = result(cls().render(**defaults(cls)))
    assert card_image(card).size == (card["rgba"].shape[1], card["rgba"].shape[0])


# ---- thumbnail route --------------------------------------------------------------------------

class _Resp:
    def __init__(self, body=None, status=200, content_type="", headers=None, json_data=None):
        self.body, self.status, self.content_type, self.headers, self.json_data = body, status, content_type, headers, json_data


class _Routes:
    def __init__(self):
        self.handlers = {}

    def get(self, path):
        return lambda fn: self.handlers.setdefault(("GET", path), fn)

    def post(self, path):
        return lambda fn: self.handlers.setdefault(("POST", path), fn)


def test_card_render_route(monkeypatch):
    web = types.ModuleType("aiohttp.web")
    web.json_response = lambda data, status=200: _Resp(json_data=data, status=status)
    web.Response = lambda body=None, status=200, content_type="", headers=None, text=None: _Resp(
        body if body is not None else text, status, content_type, headers)
    web.FileResponse = lambda path, headers=None: _Resp(body=path, headers=headers)
    aiohttp = types.ModuleType("aiohttp")
    aiohttp.web = web
    table = _Routes()
    server = types.ModuleType("server")
    server.PromptServer = types.SimpleNamespace(instance=types.SimpleNamespace(routes=table))
    monkeypatch.setitem(sys.modules, "aiohttp", aiohttp)
    monkeypatch.setitem(sys.modules, "aiohttp.web", web)
    monkeypatch.setitem(sys.modules, "server", server)
    from shortskit.loaders import routes as routes_mod

    assert routes_mod.register_routes() is True
    handler = table.handlers[("GET", "/shortskit/card_render")]

    def call(query):
        req = types.SimpleNamespace(rel_url=types.SimpleNamespace(query=query))
        return asyncio.run(handler(req))

    ok = call({"node": "ShortsStoryCard", "params": json.dumps({"layout": "punch", "value": "$5,216"})})
    assert ok.status == 200 and ok.content_type == "image/png" and ok.body[:4] == b"\x89PNG"
    again = call({"node": "ShortsStoryCard", "params": json.dumps({"value": "$5,216", "layout": "punch"})})
    assert again.body == ok.body  # cached
    for name in B.FINAL:
        assert call({"node": name, "params": "{}"}).status == 200, name
    assert call({"node": "ShortsCostBar", "params": "{}"}).status == 400
    assert call({"node": "ShortsStoryCard", "params": "[1]"}).status == 400


def test_card_png_lru_is_bounded():
    for k in range(api._CARD_PNG_MAX + 5):
        api.card_png("ShortsAlertCard", {"body": f"+{k}%"})
    assert len(api._CARD_PNG_CACHE) == api._CARD_PNG_MAX


# ---- JS helpers (needs node) ---------------------------------------------------------------------

@pytest.mark.skipif(not NODE, reason="node not available")
def test_js_card_entries(tmp_path):
    shutil.copy(ROOT / "web" / "js" / "shortskit_cards.js", tmp_path / "cards.mjs")
    script = tmp_path / "run.mjs"
    script.write_text("""
import { cardEntries, isCardName } from "./cards.mjs";
const story = { comfyClass: "ShortsStoryCard", title: "Story Card",
  widgets: [{ name: "layout", value: "number" }, { name: "value", value: "42" }, { name: "cb", value: () => 0 }] };
const pic = { type: "ShortsCardFromImage", title: "Logo" };
const node = { up: { card_1: story, card_3: pic } };
const entries = cardEntries(node, (n, input) => n.up[input] || null);
console.log(JSON.stringify({ entries, yes: isCardName("card:2"), no: isCardName("fa-x") }));
""", encoding="utf-8")
    out = json.loads(subprocess.run([NODE, str(script)], capture_output=True, text=True, check=True).stdout)
    assert [e["name"] for e in out["entries"]] == ["card:1", "card:3"]
    assert out["entries"][0]["url"].startswith("/shortskit/card_render?node=ShortsStoryCard&params=")
    assert "cb" not in out["entries"][0]["url"] and out["entries"][1]["url"] is None
    assert out["yes"] is True and out["no"] is False


def test_all_js_files_pass_node_check():
    if not NODE:
        pytest.skip("node not available")
    for path in sorted((ROOT / "web" / "js").glob("*.js")):
        subprocess.run([NODE, "--check", str(path)], check=True)


# ---- example workflow ---------------------------------------------------------------------------

def test_cards_example_wiring():
    data = json.loads((ROOT / "examples" / "cards_workflow.json").read_text(encoding="utf-8"))
    nodes = {n["id"]: n for n in data["nodes"]}
    linked = {x for link in data["links"] for x in (link[1], link[3])}
    assert not [n["id"] for n in data["nodes"] if n["type"] != "Note" and n["id"] not in linked]  # no orphans
    types_ = [n["type"] for n in data["nodes"] if n["type"] != "Note"]
    assert types_ == ["ShortsLoadSequence", "ShortsFixWords", "ShortsStoryCard", "ShortsAlertCard",
                      "ShortsAnimatedIcons", "ShortsInvoiceCard", "ShortsChecklistCard", "ShortsSeriesProgress",
                      "VHS_VideoCombine"]
    notes = [n for n in data["nodes"] if n["type"] == "Note"]
    assert len(notes) == len(data["groups"]) == 8

    def into(dst_type, input_name):
        for link in data["links"]:
            dst = nodes[link[3]]
            if dst["type"] == dst_type and dst["inputs"][link[4]]["name"] == input_name:
                return nodes[link[1]]["type"]
        return None

    assert into("ShortsAnimatedIcons", "card_1") == "ShortsStoryCard"
    assert into("ShortsAnimatedIcons", "card_2") == "ShortsAlertCard"
    for kind in ("ShortsAnimatedIcons", "ShortsInvoiceCard", "ShortsChecklistCard", "ShortsSeriesProgress"):
        assert into(kind, "words") == "ShortsFixWords", kind
    assert into("VHS_VideoCombine", "images") == "ShortsSeriesProgress"


def _widget_count(cls):
    n = 0
    for section in ("required", "optional"):
        for _, spec in cls.INPUT_TYPES().get(section, {}).items():
            opts = spec[1] if len(spec) > 1 else {}
            if not opts.get("forceInput") and (isinstance(spec[0], list) or spec[0] in ("INT", "FLOAT", "STRING", "BOOLEAN")):
                n += 1
    return n


def test_cards_example_widget_counts():
    data = json.loads((ROOT / "examples" / "cards_workflow.json").read_text(encoding="utf-8"))
    for n in data["nodes"]:
        if n["type"] in CARDS:
            assert len(n["widgets_values"]) == _widget_count(CARDS[n["type"]]), n["type"]
    icons = next(n for n in data["nodes"] if n["type"] == "ShortsAnimatedIcons")
    assert len(icons["widgets_values"]) == _widget_count(ShortsAnimatedIcons)
    timeline = json.loads(icons["widgets_values"][0])
    assert {item["icon"] for item in timeline} == {"card:1", "card:2"}
