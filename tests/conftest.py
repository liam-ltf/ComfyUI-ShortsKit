"""Expose the repository folder as the package 'shortskit' for the tests.

ComfyUI imports the pack folder as a package, which is what makes the relative
imports between captions/, motion/ and common/ work. A bare namespace module is
enough here and avoids importing torch for the caption-only tests.
"""

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if "shortskit" not in sys.modules:
    _pkg = types.ModuleType("shortskit")
    _pkg.__path__ = [str(ROOT)]
    sys.modules["shortskit"] = _pkg


def _has(module: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(module) is not None


# The motion nodes need torch and Pillow; skip those files when they are missing.
collect_ignore = []
if not (_has("torch") and _has("PIL")):
    collect_ignore += ["test_motion.py", "test_zoom.py", "test_pack.py", "test_v05_nodes.py", "test_v051_preview.py", "test_cards.py"]
