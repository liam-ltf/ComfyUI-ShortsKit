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
