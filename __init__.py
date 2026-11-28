"""ComfyUI-ShortsKit: captions and motion nodes for vertical shorts.

Three groups of nodes:

* ShortsKit/IO: Load Sequence, Load Words, Fix Words (path-free inputs, WORDS type)
* ShortsKit/Captions: word-highlight captions (Burn Captions, Caption Style, legacy nodes)
* ShortsKit/Motion: animated zoom, icons, counter, kinetic text, cost bar
* ShortsKit/Cards: story, alert, run timer, invoice, before/after, checklist, series progress, team chat
"""

from __future__ import annotations

from .captions.nodes import NODE_CLASS_MAPPINGS as _CAPTION_NODES
from .captions.nodes import NODE_DISPLAY_NAME_MAPPINGS as _CAPTION_NAMES
from .cards.nodes import NODE_CLASS_MAPPINGS as _CARD_NODES
from .cards.nodes import NODE_DISPLAY_NAME_MAPPINGS as _CARD_NAMES
from .captions.routes import register_routes
from .loaders.nodes import NODE_CLASS_MAPPINGS as _IO_NODES
from .loaders.nodes import NODE_DISPLAY_NAME_MAPPINGS as _IO_NAMES
from .loaders.routes import register_routes as register_loader_routes
from .motion.nodes import NODE_CLASS_MAPPINGS as _MOTION_NODES
from .motion.nodes import NODE_DISPLAY_NAME_MAPPINGS as _MOTION_NAMES

NODE_CLASS_MAPPINGS = {**_IO_NODES, **_CAPTION_NODES, **_MOTION_NODES, **_CARD_NODES}
NODE_DISPLAY_NAME_MAPPINGS = {**_IO_NAMES, **_CAPTION_NAMES, **_MOTION_NAMES, **_CARD_NAMES}

# The editor JavaScript, presets.json and fonts live in ./web.
WEB_DIRECTORY = "./web"

for _register in (register_routes, register_loader_routes):
    try:
        _register()
    except Exception:  # editors fall back to static data / after-run data
        pass

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
