"""Build examples/cards_workflow.json:
Load Sequence (ep04/s03) -> Fix Words (built=billed) -> Story Card + Alert Card -> Animated Icons (cards)
-> Invoice Card -> Checklist Card -> Series + Progress -> Save mp4.

Widget values come from each node's INPUT_TYPES (helpers in build_sequence_pipeline.py).
Run from the pack root: python examples/build_cards_workflow.py
"""
import importlib.util
import json
import sys
import types
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if "shortskit" not in sys.modules:
    _pkg = types.ModuleType("shortskit")
    _pkg.__path__ = [str(ROOT)]
    sys.modules["shortskit"] = _pkg
from shortskit.cards import nodes as cards  # noqa: E402
from shortskit.loaders import nodes as loaders  # noqa: E402
from shortskit.motion import nodes as motion  # noqa: E402

OUT = ROOT / "examples" / "cards_workflow.json"
PREFIX = "ShortsKit/cards"


def _helpers():
    spec = importlib.util.spec_from_file_location("_ssk_pipeline", ROOT / "examples" / "build_sequence_pipeline.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Cards placed and timed like icons (card:2 = Alert, card:1 = Story). No size = the card's own width.
TIMELINE = [
    {"icon": "card:2", "word": "three", "end_word": "42", "x": 50, "y": 30, "in": "slide", "from": "top",
     "idle": "none", "out": "fade"},
    {"icon": "card:1", "word": "42", "end_word": "control", "x": 50, "y": 32, "in": "pop", "idle": "float",
     "out": "shrink"},
]


def build(prefix: str = PREFIX):
    h = _helpers()
    load_cls = loaders.NODE_CLASS_MAPPINGS["ShortsLoadSequence"]
    fix_cls = loaders.NODE_CLASS_MAPPINGS["ShortsFixWords"]
    icons_cls = motion.NODE_CLASS_MAPPINGS["ShortsAnimatedIcons"]
    C = cards.NODE_CLASS_MAPPINGS
    col = [20, 460, 900, 1340, 1860, 2300, 2740, 3180]
    nodes = [
        h.note(1, (col[0], 40), "Load Sequence",
               "LOAD SEQUENCE\nPick the episode and sequence (output/vera/sequences/<ep>/); take = latest. "
               "Outputs frames, audio, fps and the timed words used by every card below. Press 'refresh lists' "
               "after rendering new sequences."),
        h.shorts_node(2, "ShortsLoadSequence", load_cls, (col[0], 300), (400, 360), "Load Sequence",
                      {"episode": "ep04", "sequence": "s03", "take": "latest", "words": "auto"}),
        h.note(3, (col[1], 40), "Fix Words",
               "FIX WORDS\nCorrects transcription mistakes and keeps the timings: built=billed. Every card after "
               "this times itself on the fixed words."),
        h.shorts_node(4, "ShortsFixWords", fix_cls, (col[1], 300), (400, 300), "Fix Words",
                      {"replacements": "built=billed"}),
        h.note(5, (col[2], 40), "Static cards",
               "STORY CARD + ALERT CARD\nStatic cards (image + mask + card). Edit the texts, layout, severity and "
               "accent (auto, yellow, green, red or #RRGGBB). Their 'card' output goes to Animated Icons as "
               "card_1 / card_2, where they are placed and timed like icons."),
        h.shorts_node(6, "ShortsStoryCard", C["ShortsStoryCard"], (col[2], 300), (400, 330), "Story Card",
                      {"layout": "number", "title": "machines", "value": "42", "subtitle": "billed by the hour"}),
        h.shorts_node(7, "ShortsAlertCard", C["ShortsAlertCard"], (col[2], 680), (400, 330), "Alert Card",
                      {"title": "Capacity plan", "body": "3 nodes each", "time": "just in case",
                       "severity": "warn", "style": "toast"}),
        h.note(8, (col[3], 40), "Animated Icons (cards)",
               "ANIMATED ICONS WITH CARDS\nIn the editor's icon picker, connected cards appear first as card:1, "
               "card:2 with a thumbnail. Click a word chip to add one, drag it on the frame, set in/idle/out. "
               "Alert on 'three' -> '42', Story card on '42' -> 'control'."),
        h.shorts_node(9, "ShortsAnimatedIcons", icons_cls, (col[3], 300), (480, 900), "Animated Icons (cards)",
                      {"timeline_json": "[\n" + ",\n".join("  " + json.dumps(t) for t in TIMELINE) + "\n]",
                       "icon_dir": "auto", "shadow": True, "overlay_outputs": False}, widget_links=("fps",)),
        h.note(10, (col[4], 40), "Invoice Card",
               "INVOICE CARD\nOne line per row: 'label xQTY = amount @ word'. Each line appears on its word, the "
               "total on total_word, the PAST DUE stamp on stamp_word. Appears on 'control', leaves on 'single'."),
        h.shorts_node(11, "ShortsInvoiceCard", C["ShortsInvoiceCard"], (col[4], 300), (400, 760), "Invoice Card",
                      {"lines": "Control planes x14 = $1,022 @ control\nMachines x42 = $3,780 @ billed\n"
                                "Load balancers x6 = $414 @ hour",
                       "total": "$5,216", "total_word": "hour", "stamp_text": "PAST DUE", "stamp_word": "before",
                       "y": 32.8, "scale": 0.8, "start_word": "control", "end_word": "single",
                       "overlay_outputs": False}, widget_links=("fps",)),
        h.note(12, (col[5], 40), "Checklist Card",
               "CHECKLIST CARD\n3-5 items, 'label @ word': each box ticks on its word (single, app, runs). "
               "Appears on 'single'."),
        h.shorts_node(13, "ShortsChecklistCard", C["ShortsChecklistCard"], (col[5], 300), (400, 640),
                      "Checklist Card",
                      {"items": "Share clusters @ single\nCap idle nodes @ app\nAutoscale to zero @ runs",
                       "y": 32.0, "start_word": "single", "overlay_outputs": False}, widget_links=("fps",)),
        h.note(14, (col[6], 40), "Series + Progress",
               "SERIES + PROGRESS\nSeries pill and chapter bar for the whole clip, just below the TikTok top band. "
               "chapter_words = where FIX starts ('single'); empty = linear progress."),
        h.shorts_node(15, "ShortsSeriesProgress", C["ShortsSeriesProgress"], (col[6], 300), (400, 600),
                      "Series + Progress",
                      {"series": "Vera the CTO", "episode": "ep04", "chapters": "BILL|FIX",
                       "chapter_words": "single", "overlay_outputs": False}, widget_links=("fps",)),
        h.note(16, (col[7], 40), "Export",
               f"EXPORT\nSaves an H.264 mp4 with the sequence audio at the sequence fps.\n"
               f"Output: output/{prefix}_XXXXX.mp4. Tweak: crf (lower = better quality).", size=(400, 170)),
        {"id": 17, "type": "VHS_VideoCombine", "pos": [col[7], 300], "size": [400, 600], "flags": {}, "mode": 0,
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
         "widgets_values": {"frame_rate": 25, "loop_count": 0, "filename_prefix": prefix,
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
        a["outputs"][slot]["links"].append(link_id)
        b["inputs"][tslot]["link"] = link_id
        links.append([link_id, src, slot, dst, tslot, a["outputs"][slot]["type"]])

    link(2, "words", 4, "words")
    link(6, "card", 9, "card_1")
    link(7, "card", 9, "card_2")
    link(2, "images", 9, "images")
    prev = 9
    for nid in (11, 13, 15):
        link(prev, "composite", nid, "images")
        prev = nid
    for nid in (9, 11, 13, 15):
        link(4, "words", nid, "words")
        link(2, "fps", nid, "fps")
    link(15, "composite", 17, "images")
    link(2, "audio", 17, "audio")
    link(2, "fps", 17, "frame_rate")
    for order, n in enumerate(nodes):
        n["order"] = order
    groups = []
    spec = [("Load Sequence", "#3f789e", 440), ("Fix Words", "#8a5a9e", 440), ("Static cards", "#b58b2a", 440),
            ("Animated Icons (cards)", "#3f8f8f", 520), ("Invoice Card", "#a1309b", 440),
            ("Checklist Card", "#3f8f5a", 440), ("Series + Progress", "#88a", 440), ("Export", "#b06634", 440)]
    for i, (title, color, width) in enumerate(spec):
        groups.append({"id": i + 1, "title": title, "bounding": [col[i] - 20, 0, width, 1240], "color": color,
                       "font_size": 24, "flags": {}})
    return {
        "id": str(uuid.uuid4()), "revision": 0, "last_node_id": len(nodes), "last_link_id": len(links),
        "nodes": nodes, "links": links, "groups": groups, "config": {},
        "extra": {"ds": {"scale": 0.45, "offset": [40, 40]},
                  "info": "Load Sequence -> Fix Words -> Story + Alert cards -> Animated Icons (cards) -> Invoice -> "
                          "Checklist -> Series + Progress -> Save mp4."},
        "version": 0.4,
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", OUT.name)
