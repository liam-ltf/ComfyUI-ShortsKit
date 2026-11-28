"""ComfyUI entry point for the ComfyUI-ShortsCaptions custom node pack."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure `import shorts_captions` works when ComfyUI loads this folder as a custom node.
_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

try:
    from .nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS
except ImportError:  # loaded outside a package (tests, some ComfyUI loaders)
    from nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS

WEB_DIRECTORY = "./web"

try:
    from .shorts_captions_routes import register_routes
except ImportError:
    from shorts_captions_routes import register_routes

try:
    register_routes()
except Exception:
    pass

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
