"""ComfyUI-ShortsKit: captions and motion nodes for vertical shorts.

One custom node pack with two groups of nodes:

* ShortsKit/Captions: word-highlight captions (Burn Captions, Caption Style, legacy nodes)
* ShortsKit/Motion: animated zoom, icons, counter, kinetic text, cost bar
"""

from __future__ import annotations

from .captions.nodes import NODE_CLASS_MAPPINGS as _CAPTION_NODES
from .captions.nodes import NODE_DISPLAY_NAME_MAPPINGS as _CAPTION_NAMES
from .captions.routes import register_routes
from .motion.nodes import NODE_CLASS_MAPPINGS as _MOTION_NODES
from .motion.nodes import NODE_DISPLAY_NAME_MAPPINGS as _MOTION_NAMES

NODE_CLASS_MAPPINGS = {**_CAPTION_NODES, **_MOTION_NODES}
NODE_DISPLAY_NAME_MAPPINGS = {**_CAPTION_NAMES, **_MOTION_NAMES}

# The editor JavaScript, presets.json and fonts live in ./web.
WEB_DIRECTORY = "./web"

try:
    register_routes()
except Exception:  # the editor falls back to the static web/presets.json
    pass

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
