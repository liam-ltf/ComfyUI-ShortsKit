"""Build docs/cards.png: every card node rendered by the real node code over a video frame.

Run from the pack root (needs torch + Pillow):
  python docs/build_cards_sheet.py [--frame path/to/frame.png] [--words path/to/words.json]
Without --frame a neutral gradient is used.
"""
import argparse
import json
import sys
import types
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if "shortskit" not in sys.modules:
    _pkg = types.ModuleType("shortskit")
    _pkg.__path__ = [str(ROOT)]
    sys.modules["shortskit"] = _pkg
from shortskit.cards.nodes import NODE_CLASS_MAPPINGS as CARDS  # noqa: E402
from shortskit.cards.nodes import NODE_DISPLAY_NAME_MAPPINGS as NAMES  # noqa: E402
from shortskit.cards.style import font  # noqa: E402

W, H, FPS = 1080, 1920, 5.0
CELL_W, CELL_H, LABEL_H = 360, 640, 44

# (node, overrides, time to show in seconds) - S03 words: three(0.0) ... 42(3.52) machines(3.8) control(5.66)
# billed(6.38) hour(6.92) before(7.2) single(7.96) app(8.22) runs(8.48)
SHOTS = [
    ("ShortsStoryCard", {}, None),
    ("ShortsAlertCard", {}, None),
    ("ShortsRunTimer", {"start_word": "42", "end_word": "hour"}, 5.4),
    ("ShortsInvoiceCard", {"lines": "Control planes x14 = $1,022 @ control\nMachines x42 = $3,780 @ billed\n"
                                    "Load balancers x6 = $414 @ hour", "total_word": "hour", "stamp_word": "before",
                           "start_word": "control"}, 7.8),
    ("ShortsBeforeAfterCard", {"start_word": "nodes", "reveal_word": "billed"}, 7.5),
    ("ShortsChecklistCard", {"items": "Share clusters @ single\nCap idle nodes @ app\nAutoscale to zero @ runs",
                             "start_word": "before"}, 8.35),
    ("ShortsSeriesProgress", {"chapter_words": "single"}, 6.0),
    ("ShortsTeamChat", {"messages": "A: did you see the invoice? @ three\nS: the weekend one? @ case\n"
                                    "A: up 85% vs last month @ machines"}, 4.5),
]
STATIC_Y = {"ShortsStoryCard": 0.26, "ShortsAlertCard": 0.215}


def defaults(cls):
    out = {}
    for key, (kind, *opts) in cls.INPUT_TYPES()["required"].items():
        opts = opts[0] if opts else {}
        out[key] = opts.get("default", kind[0] if isinstance(kind, list) else None)
    return out


def result(r):
    return r["result"] if isinstance(r, dict) else r


def overlay_at(name, overrides, t, words):
    cls = CARDS[name]
    args = defaults(cls)
    req = {k: v for k, v in overrides.items() if k in args}
    opt = {k: v for k, v in overrides.items() if k not in args}
    args.update(req)
    if t is None:  # static card: place it like the mockups (centred, default height)
        args["scale"] = 1.0
        _, _, card = result(cls().render(**args))
        sprite = Image.fromarray(card["rgba"], "RGBA")
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        layer.alpha_composite(sprite, ((W - sprite.width) // 2, int(STATIC_Y[name] * H - sprite.height / 2)))
        return layer
    n = int(round(t * FPS)) + 1
    args.update(width=W, height=H, fps=FPS, frames=n, time_offset=0.0)
    out = result(cls().render(**args, words=words, **opt))
    rgb = (out[1][-1].numpy() * 255 + 0.5).astype(np.uint8)
    a = (out[2][-1].numpy() * 255 + 0.5).astype(np.uint8)
    return Image.fromarray(np.dstack([rgb, a]), "RGBA")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frame", default="")
    ap.add_argument("--words", default="")
    ap.add_argument("--out", default=str(ROOT / "docs" / "cards.png"))
    a = ap.parse_args()
    if a.frame:
        base = Image.open(a.frame).convert("RGBA").resize((W, H))
    else:
        base = Image.linear_gradient("L").resize((W, H)).convert("RGBA")
    words = None
    if a.words:
        data = json.loads(Path(a.words).read_text(encoding="utf-8"))
        words = data if isinstance(data, dict) else {"words": data}
    cols = 4
    rows = (len(SHOTS) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * CELL_W + (cols + 1) * 16, rows * (CELL_H + LABEL_H) + (rows + 1) * 16),
                      (20, 20, 28))
    d = ImageDraw.Draw(sheet)
    for i, (name, overrides, t) in enumerate(SHOTS):
        frame = base.copy()
        frame.alpha_composite(overlay_at(name, overrides, t, words))
        x = 16 + (i % cols) * (CELL_W + 16)
        y = 16 + (i // cols) * (CELL_H + LABEL_H + 16)
        sheet.paste(frame.convert("RGB").resize((CELL_W, CELL_H), Image.LANCZOS), (x, y))
        label = NAMES[name] + ("" if t is None else f"  ·  t={t:.1f}s")
        d.text((x + CELL_W / 2, y + CELL_H + LABEL_H / 2), label, font=font("ExtraBold", 20), fill=(255, 205, 60),
               anchor="mm")
        print("rendered", name)
    sheet.save(a.out, optimize=True)
    print("wrote", a.out, sheet.size)


if __name__ == "__main__":
    main()
