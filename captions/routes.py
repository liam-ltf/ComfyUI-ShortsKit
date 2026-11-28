"""Optional PromptServer routes for the visual editor (presets, fonts).

Registered when the pack is loaded as a ComfyUI custom node. Tests can call
the handlers without a running server.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..common.fonts import browser_font_path

PRESET_ROUTES = ("/shorts_captions/presets", "/shortskit/presets")
FONT_ROUTES = ("/shorts_captions/fonts/{name}", "/shortskit/fonts/{name}")


def presets_payload() -> dict[str, Any]:
    from .presets import presets_for_frontend

    return presets_for_frontend()


def font_path(name: str) -> Path | None:
    """Return a bundled font file if the name is allowed (no path traversal)."""
    return browser_font_path(name)


def register_routes() -> bool:
    """Attach the preset and font GET routes (original paths plus /shortskit/ aliases)."""
    try:
        from aiohttp import web  # type: ignore
        from server import PromptServer  # type: ignore
    except ImportError:
        return False
    inst = getattr(PromptServer, "instance", None)
    if inst is None:
        return False
    if getattr(inst, "_shortskit_routes", False):
        return True
    routes = inst.routes

    async def get_presets(_request):
        return web.json_response(presets_payload())

    async def get_font(request):
        path = font_path(request.match_info.get("name") or "")
        if path is None:
            return web.Response(status=404, text="font not found")
        return web.FileResponse(path)

    for route in PRESET_ROUTES:
        routes.get(route)(get_presets)
    for route in FONT_ROUTES:
        routes.get(route)(get_font)
    inst._shortskit_routes = True
    return True


__all__ = ["FONT_ROUTES", "PRESET_ROUTES", "font_path", "presets_payload", "register_routes"]
