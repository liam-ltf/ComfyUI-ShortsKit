"""Build examples/sequence_pipeline_workflow.json:
Load Sequence -> Fix Words -> Burn Captions -> Animated Icons -> Save mp4, with WORDS wired everywhere.

Widget values are generated from each node's INPUT_TYPES so they always match the node order.
Run from the pack root: python examples/build_sequence_pipeline.py
"""
import json
import sys
import types
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_pkg = types.ModuleType("shortskit")
_pkg.__path__ = [str(ROOT)]
sys.modules["shortskit"] = _pkg
from shortskit.captions import nodes as captions  # noqa: E402
from shortskit.loaders import nodes as loaders  # noqa: E402
from shortskit.motion import nodes as motion  # noqa: E402

WIDGET_KINDS = ("INT", "FLOAT", "STRING", "BOOLEAN")
OUT = ROOT / "examples" / "sequence_pipeline_workflow.json"

TIMELINE = [
    {"icon": "fa-server-plate", "word": "nodes", "end_word": "42", "count": 3, "spacing": 22, "stagger": 0.15,
     "x": 50, "y": 39, "size": 170, "in": "pop", "idle": "bob", "out": "shrink"},
    {"icon": "fa-users-plate", "word": "machines", "end_word": "14", "x": 30, "y": 39, "size": 180,
     "in": "slide", "idle": "float", "out": "fade"},
    {"icon": "fa-fire-plate", "word": "control", "end_word": "billed", "x": 70, "y": 39, "size": 180,
     "in": "drop", "idle": "pulse", "out": "fade"},
    {"icon": "fa-credit-card-plate", "word": "billed", "end_word": "runs", "x": 50, "y": 39, "size": 230,
     "in": "pop", "idle": "wiggle", "out": "shrink"},
    {"icon": "fa-clock-plate", "word": "hour", "end_word": "runs", "x": 72, "y": 37, "size": 140,
     "in": "pop", "idle": "float", "out": "fade"},
]


def is_widget(spec):
    kind = spec[0]
    opts = spec[1] if len(spec) > 1 else {}
    if opts.get("forceInput"):
        return False
    return isinstance(kind, list) or kind in WIDGET_KINDS


def widget_values(cls, overrides):
    values = []
    for section in ("required", "optional"):
        for name, spec in cls.INPUT_TYPES().get(section, {}).items():
            if not is_widget(spec):
                continue
            default = spec[1].get("default") if len(spec) > 1 else None
            if default is None and isinstance(spec[0], list):
                default = spec[0][0]
            values.append(overrides.get(name, default))
    return values


def socket_inputs(cls, widget_links=()):
    """Socket inputs (plus widgets we drive from a link) in INPUT_TYPES order."""
    inputs = []
    for section in ("required", "optional"):
        for name, spec in cls.INPUT_TYPES().get(section, {}).items():
            kind = spec[0] if isinstance(spec[0], str) else "COMBO"
            if not is_widget(spec):
                entry = {"name": name, "localized_name": name, "type": kind, "link": None}
                if section == "optional":
                    entry["shape"] = 7
                inputs.append(entry)
            elif name in widget_links:
                inputs.append({"name": name, "localized_name": name, "type": kind,
                               "widget": {"name": name}, "link": None})
    return inputs


def outputs(cls):
    names = getattr(cls, "RETURN_NAMES", None) or cls.RETURN_TYPES
    return [{"name": n, "localized_name": n, "type": t, "links": [], "slot_index": i}
            for i, (n, t) in enumerate(zip(names, cls.RETURN_TYPES))]


def note(node_id, pos, title, text, size=(400, 230)):
    return {"id": node_id, "type": "Note", "pos": list(pos), "size": list(size), "flags": {}, "mode": 0,
            "inputs": [], "outputs": [], "properties": {}, "widgets_values": [text],
            "title": f"Note - {title}", "color": "#432", "bgcolor": "#653"}


def shorts_node(node_id, node_type, cls, pos, size, title, overrides, widget_links=()):
    return {"id": node_id, "type": node_type, "pos": list(pos), "size": list(size), "flags": {}, "mode": 0,
            "inputs": socket_inputs(cls, widget_links), "outputs": outputs(cls),
            "properties": {"Node name for S&R": node_type},
            "widgets_values": widget_values(cls, overrides), "title": title}


def build():
    load_cls = loaders.NODE_CLASS_MAPPINGS["ShortsLoadSequence"]
    fix_cls = loaders.NODE_CLASS_MAPPINGS["ShortsFixWords"]
    burn_cls = captions.NODE_CLASS_MAPPINGS["BurnCaptions"]
    icons_cls = motion.NODE_CLASS_MAPPINGS["ShortsAnimatedIcons"]
    col = [20, 460, 900, 1340, 1800]
    nodes = [
        note(1, (col[0], 40), "Load Sequence",
             "LOAD SEQUENCE\nPick the episode and sequence from the dropdowns (found in output/vera/sequences/<ep>/). "
             "take = latest uses the newest take. words = auto loads scripts/episodes/<ep>/words/<seq>.words.json.\n"
             "Outputs frames, audio, fps and WORDS (the timed transcript). Press 'refresh lists' after rendering "
             "new sequences."),
        shorts_node(2, "ShortsLoadSequence", load_cls, (col[0], 300), (400, 360), "Load Sequence",
                    {"episode": "ep04", "sequence": "s03", "take": "latest", "words": "auto"}),
        note(3, (col[1], 40), "Fix Words",
             "FIX WORDS\nCorrects transcription mistakes while keeping the timings. One rule per line: "
             "wrong=right (built=billed). built#2=billed fixes only the 2nd 'built'. Matching ignores case. "
             "The fixed transcript shows on the node. Every node after this uses the fixed words."),
        shorts_node(4, "ShortsFixWords", fix_cls, (col[1], 300), (400, 360), "Fix Words",
                    {"replacements": "built=billed"}),
        note(5, (col[2], 40), "Burn Captions",
             "BURN CAPTIONS\nBurns word-by-word captions using the connected WORDS (words_spec stays empty). "
             "Keep preset Spotlight or pick another; use the canvas editor on the node to place them.\n"
             "Passes images, audio and fps on."),
        shorts_node(6, "BurnCaptions", burn_cls, (col[2], 300), (400, 800), "Burn Captions",
                    {"words_spec": "", "preset": "Spotlight"}, widget_links=("fps",)),
        note(7, (col[3], 40), "Animated Icons",
             "ANIMATED ICONS\nIcons appear and leave on spoken words. Use the editor on the node: click a word chip "
             "to add an icon there, click the start/end buttons then a word, drag icons on the preview, drag the "
             "yellow handle to resize, pick the in/idle/out moves. icon_dir chooses the icon folder."),
        shorts_node(8, "ShortsAnimatedIcons", icons_cls, (col[3], 300), (480, 900), "Animated Icons",
                    {"timeline_json": "[\n" + ",\n".join("  " + json.dumps(t) for t in TIMELINE) + "\n]",
                     "icon_dir": "auto", "overlay_outputs": False}, widget_links=("fps",)),
        note(9, (col[4], 40), "Export",
             "EXPORT\nSaves an H.264 mp4 with the sequence audio at the sequence fps.\n"
             "Output: output/ShortsKit/sequence_pipeline_XXXXX.mp4. Tweak: crf (lower = better quality).",
             size=(400, 170)),
        {"id": 10, "type": "VHS_VideoCombine", "pos": [col[4], 300], "size": [400, 600], "flags": {}, "mode": 0,
         "inputs": [
             {"name": "images", "localized_name": "images", "type": "IMAGE", "link": None},
             {"name": "audio", "localized_name": "audio", "type": "AUDIO", "link": None, "shape": 7},
             {"name": "meta_batch", "localized_name": "meta_batch", "type": "VHS_BatchManager", "link": None,
              "shape": 7},
             {"name": "vae", "localized_name": "vae", "type": "VAE", "link": None, "shape": 7},
             {"name": "frame_rate", "localized_name": "frame_rate", "type": "FLOAT",
              "widget": {"name": "frame_rate"}, "link": None},
         ],
         "outputs": [{"name": "Filenames", "localized_name": "Filenames", "type": "VHS_FILENAMES", "links": [],
                      "slot_index": 0}],
         "properties": {"Node name for S&R": "VHS_VideoCombine"},
         "widgets_values": {"frame_rate": 25, "loop_count": 0, "filename_prefix": "ShortsKit/sequence_pipeline",
                            "format": "video/h264-mp4", "pix_fmt": "yuv420p", "crf": 19, "save_metadata": True,
                            "trim_to_audio": False, "pingpong": False, "save_output": True,
                            "videopreview": {"hidden": False, "paused": False, "params": {}}},
         "title": "Save mp4"},
    ]
    by_id = {n["id"]: n for n in nodes}
    links = []

    def link(src, out_name, dst, in_name):
        a, b = by_id[src], by_id[dst]
        slot = next(i for i, o in enumerate(a["outputs"]) if o["name"] == out_name)
        tslot = next(i for i, x in enumerate(b["inputs"]) if x["name"] == in_name)
        link_id = len(links) + 1
        kind = a["outputs"][slot]["type"]
        a["outputs"][slot]["links"].append(link_id)
        b["inputs"][tslot]["link"] = link_id
        links.append([link_id, src, slot, dst, tslot, kind])

    link(2, "words", 4, "words")
    link(2, "images", 6, "images")
    link(2, "audio", 6, "audio")
    link(2, "fps", 6, "fps")
    link(4, "words", 6, "words")
    link(6, "images", 8, "images")
    link(6, "fps", 8, "fps")
    link(4, "words", 8, "words")
    link(8, "composite", 10, "images")
    link(6, "audio", 10, "audio")
    link(6, "fps", 10, "frame_rate")
    for order, n in enumerate(nodes):
        n["order"] = order
    groups = []
    for i, (title, color) in enumerate([("Load Sequence", "#3f789e"), ("Fix Words", "#8a5a9e"),
                                        ("Burn Captions", "#3f8f5a"), ("Animated Icons", "#3f8f8f"),
                                        ("Export", "#b58b2a")]):
        width = 520 if title == "Animated Icons" else 440
        groups.append({"id": i + 1, "title": title, "bounding": [col[i] - 20, 0, width, 1240], "color": color,
                       "font_size": 24, "flags": {}})
    workflow = {
        "id": str(uuid.uuid4()), "revision": 0, "last_node_id": len(nodes), "last_link_id": len(links),
        "nodes": nodes, "links": links, "groups": groups, "config": {},
        "extra": {"ds": {"scale": 0.55, "offset": [40, 40]},
                  "info": "Load Sequence -> Fix Words -> Burn Captions -> Animated Icons -> Save mp4 (WORDS wired "
                          "everywhere)."},
        "version": 0.4,
    }
    OUT.write_text(json.dumps(workflow, indent=2), encoding="utf-8")
    print("wrote", OUT.name)


if __name__ == "__main__":
    build()
