"""Build the example UI workflows (Load -> ShortsKit motion node -> Export) for the overlay nodes.

Run from the pack root: python examples/build_motion_examples.py
"""
import copy
import json
import sys
import types
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Load the repository as the package "shortskit" without running ComfyUI-only imports.
_pkg = types.ModuleType("shortskit")
_pkg.__path__ = [str(ROOT)]
sys.modules["shortskit"] = _pkg
from shortskit.motion import nodes  # noqa: E402

BASE = json.loads((ROOT / "examples" / "animated_zoom_workflow.json").read_text(encoding="utf-8"))
WORDS_FILE = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "examples" / "sample.words.json"


def widget_values(cls, overrides):
    it = cls.INPUT_TYPES()
    vals = []
    for section in ("required", "optional"):
        for name, spec in it.get(section, {}).items():
            kind = spec[0]
            # Sockets (IMAGE, AUDIO, WORDS, ...) carry no widget value.
            if isinstance(kind, str) and kind not in ("INT", "FLOAT", "STRING", "BOOLEAN"):
                continue
            default = spec[1].get("default") if len(spec) > 1 else None
            if default is None and isinstance(kind, list):
                default = kind[0]
            vals.append(overrides.get(name, default))
    return vals


def _pipeline_helpers():
    """socket_inputs / outputs / widget_values from build_sequence_pipeline (one source of truth)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("_ssk_pipeline", ROOT / "examples" / "build_sequence_pipeline.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LOAD_SEQUENCE_NOTE = (
    "LOAD SEQUENCE\nPick the episode and sequence (output/vera/sequences/<ep>/); take = latest. "
    "Outputs frames, audio, fps and the timed words, so the Animated Icons editor can show the real "
    "video frames and word chips. Press 'refresh lists' after rendering new sequences."
)


def use_load_sequence(d, node_cls):
    """Swap the VHS loader (node 2) for Load Sequence and wire images, fps, words and audio."""
    helpers = _pipeline_helpers()
    from shortskit.loaders import nodes as loaders

    load_cls = loaders.NODE_CLASS_MAPPINGS["ShortsLoadSequence"]
    nodes = {n["id"]: n for n in d["nodes"]}
    load = nodes[2]
    load.update({"type": "ShortsLoadSequence", "title": "Load Sequence",
                 "properties": {"Node name for S&R": "ShortsLoadSequence"}, "size": [380, 360],
                 "inputs": helpers.socket_inputs(load_cls), "outputs": helpers.outputs(load_cls),
                 "widgets_values": helpers.widget_values(load_cls, {"episode": "ep04", "sequence": "s03",
                                                                    "take": "latest", "words": "auto"})})
    nodes[1]["widgets_values"] = [LOAD_SEQUENCE_NOTE]
    nodes[1]["title"] = "Note - Load Sequence"
    target = nodes[4]
    target["inputs"] = helpers.socket_inputs(node_cls, widget_links=("fps",))
    combine = nodes[6]
    if not any(i["name"] == "frame_rate" for i in combine["inputs"]):
        combine["inputs"].append({"name": "frame_rate", "localized_name": "frame_rate", "type": "FLOAT",
                                  "widget": {"name": "frame_rate"}, "link": None})
    for i in combine["inputs"]:
        i["link"] = None
    for o in target["outputs"]:
        o["links"] = []
    links = []

    def link(src, out_name, dst, in_name):
        a, b = nodes[src], nodes[dst]
        slot = next(k for k, o in enumerate(a["outputs"]) if o["name"] == out_name)
        tslot = next(k for k, x in enumerate(b["inputs"]) if x["name"] == in_name)
        link_id = len(links) + 1
        a["outputs"][slot]["links"].append(link_id)
        b["inputs"][tslot]["link"] = link_id
        links.append([link_id, src, slot, dst, tslot, a["outputs"][slot]["type"]])

    link(2, "images", 4, "images")
    link(2, "fps", 4, "fps")
    link(2, "words", 4, "words")
    link(4, "composite", 6, "images")
    link(2, "audio", 6, "audio")
    link(2, "fps", 6, "frame_rate")
    d["links"] = links
    d["last_link_id"] = len(links)
    d["groups"][0]["title"] = "Load Sequence"


def build(node_type, title, group_title, notes, overrides, prefix, out_name, loader="vhs"):
    d = copy.deepcopy(BASE)
    d["id"] = str(uuid.uuid4())
    cls = nodes.NODE_CLASS_MAPPINGS[node_type]
    for n in d["nodes"]:
        if n["id"] == 3:
            n["widgets_values"] = [notes]
            n["title"] = f"Note - {group_title}"
            n["size"] = [400, 260]
        if n["id"] == 4:
            n["type"] = node_type
            n["title"] = title
            n["properties"] = {"Node name for S&R": node_type}
            n["size"] = [400, 560]
            n["pos"] = [480, 320]
            n["outputs"] = [
                {"name": "composite", "localized_name": "composite", "type": "IMAGE", "links": [2], "slot_index": 0},
                {"name": "overlay", "localized_name": "overlay", "type": "IMAGE", "links": [], "slot_index": 1},
                {"name": "mask", "localized_name": "mask", "type": "MASK", "links": [], "slot_index": 2},
            ]
            n["widgets_values"] = widget_values(cls, overrides)
        if n["id"] == 6:
            n["widgets_values"]["filename_prefix"] = prefix
        if n["id"] == 5:
            name = prefix.split("/")[-1]
            text = n["widgets_values"][0].replace("s03_animated_zoom", name)
            n["widgets_values"] = [text.replace("animated_zoom_XXXXX", f"{name}_XXXXX")]
    d["groups"][1]["title"] = group_title
    if loader == "sequence":
        use_load_sequence(d, cls)
    (ROOT / "examples" / out_name).write_text(json.dumps(d, indent=2), encoding="utf-8")
    print("wrote", out_name)


ICONS_TL = [
    {"icon": "fa-server-plate", "word": "nodes", "end_word": "42", "count": 3, "spacing": 22, "stagger": 0.15,
     "x": 50, "y": 39, "size": 170, "in": "pop", "idle": "bob", "out": "shrink"},
    {"icon": "fa-users-plate", "word": "42", "end_word": "14", "x": 30, "y": 39, "size": 180,
     "in": "slide", "from": "left", "idle": "float", "out": "fade"},
    {"icon": "fa-chart-line-plate", "word": "machines", "end_word": "14", "x": 70, "y": 39, "size": 180,
     "in": "slide", "from": "right", "idle": "bob", "out": "fade"},
    {"icon": "fa-fire-plate", "word": "control", "end_word": "billed", "x": 30, "y": 39, "size": 180,
     "in": "drop", "idle": "pulse", "out": "fade"},
    {"icon": "fa-magnifying-glass-plate", "word": "planes", "end_word": "billed", "x": 70, "y": 39, "size": 170,
     "in": "pop", "idle": "orbit", "out": "shrink"},
    {"icon": "fa-credit-card-plate", "word": "billed", "end_word": "runs", "x": 50, "y": 39, "size": 230,
     "in": "pop", "idle": "wiggle", "out": "shrink"},
    {"icon": "fa-clock-plate", "word": "hour", "end_word": "runs", "x": 72, "y": 37, "size": 140,
     "in": "pop", "idle": "float", "out": "fade"},
]
words = json.loads(WORDS_FILE.read_text())["words"]
words_inline = json.dumps({"words": [{"word": w["word"], "start": w["start"], "end": w["end"]} for w in words]})

build("ShortsAnimatedIcons", "Animated Icons", "Animated Icons",
      "ANIMATED ICONS (ShortsKit Motion)\nIcons pop/slide/drop in on spoken words, keep moving (bob, float, pulse, "
      "orbit, wiggle) and leave. Servers pop on 'nodes', people + a growth chart on '42 machines', a fire on "
      "'control planes', card on 'billed', clock on 'hour'. y=39% sits between the cards and the speaker's face.\n"
      "Icons are read from input/icons and input/vera/icons (pick one with icon_dir). Visual editor on the node: "
      "scrub the time slider to see the real frame and the icons on screen at that moment, click a word to "
      "jump there, double-click a word to add an icon, drag icons on the frame. Words come from Load Sequence.\nTweak: per item in/idle/out, x/y %, size px, "
      "word/end_word, count+spacing+stagger.",
      {"timeline_json": json.dumps(ICONS_TL, indent=1), "words_json": "", "overlay_outputs": False},
      "ShortsKit/animated_icons", "animated_icons_workflow.json", loader="sequence")

build("ShortsAnimatedCounter", "Animated Counter", "Animated Counter",
      "ANIMATED COUNTER (ShortsKit Motion)\nCounts 0 -> 42 ' machines' from 3.42 s (just before the speaker says '42') over "
      "0.9 s with ease_out_cubic, pops when it lands, shifts white -> red, fades out at 5.15 s ('14').\n"
      "Tweak: start/end value, prefix ('$'), suffix, decimals, count_start/duration, end_time (-1 = stays), "
      "color_shift + end_color, font, x/y %.",
      {"count_start": 3.42, "count_duration": 0.9, "end_time": 5.15, "y": 39.0, "font_size": 120,
       "color_shift": True, "overlay_outputs": False},
      "ShortsKit/animated_counter", "animated_counter_workflow.json")

build("ShortsKineticText", "Kinetic Text", "Kinetic Text",
      "KINETIC TEXT (ShortsKit Motion)\n'3% USED' slams from 2.0x to 1.0x with overshoot at 1.0 s, shakes on impact, "
      "holds, shrinks out at 3.4 s.\nTweak: mode slam/slide/stagger (per-letter pop), slam_scale, stagger, "
      "shake + strength, exit fade/slide/shrink/none, colours, font, x/y %.",
      {"text": "3% USED", "start": 1.0, "end_time": 3.4, "exit": "shrink", "font_size": 170, "y": 39.0,
       "overlay_outputs": False},
      "ShortsKit/kinetic_text", "kinetic_text_workflow.json")

build("ShortsCostBar", "Cost Bar", "Cost Bar",
      "COST BAR (ShortsKit Motion)\nWhite card with 'CPU used 3%' (green) vs 'Billed 100%' (red); bars fill "
      "with a 0.35 s stagger from 5.1 s ('14 control planes') and the amounts count up.\nTweak: bars_json "
      "(1-3 bars: label, value, suffix/prefix/decimals or fixed 'amount', color), max_value, timings, "
      "panel on/off, bar_height, corner_radius, font, x/y %.",
      {"start": 5.1, "y": 38.5, "overlay_outputs": False},
      "ShortsKit/cost_bar", "cost_bar_workflow.json")
