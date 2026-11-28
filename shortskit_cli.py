"""Command-line entry point for the captions tools (no ComfyUI needed).

    python shortskit_cli.py presets
    python shortskit_cli.py build --words clip.words.json:0.0 --out clip.ass --preset Spotlight
    python shortskit_cli.py burn --video in.mp4 --ass clip.ass --out out.mp4
"""

from __future__ import annotations

import sys
import types
from pathlib import Path

_ROOT = Path(__file__).resolve().parent


def _load_package() -> None:
    """Expose this folder as the package 'shortskit' without running ComfyUI-only imports."""
    if "shortskit" not in sys.modules:
        pkg = types.ModuleType("shortskit")
        pkg.__path__ = [str(_ROOT)]
        sys.modules["shortskit"] = pkg


def main(argv: list[str] | None = None) -> int:
    _load_package()
    from shortskit.captions.cli import main as cli_main

    return cli_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
