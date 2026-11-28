"""Optional PromptServer routes for the visual editor (presets, fonts).

Registered when the pack is loaded as a ComfyUI custom node. Tests can call
the handlers without a running server.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent
_FONTS_DIR = _ROOT / "web" / "fonts"
_ALLOWED_FONTS = {
    "ArchivoBlack-Regular.ttf",
    "Montserrat-Bold.ttf",
}


def presets_payload() -> dict[str, Any]:
    from shorts_captions.presets import presets_for_frontend

    return presets_for_frontend()


def font_path(name: str) -> Path | None:
    """Return a font file under web/fonts/ if the name is allowed."""
    raw = (name or "").strip()
    # Prevent path traversal: only a bare filename from the allow-list.
    if not raw or "/" in raw or "\\" in raw or raw != Path(raw).name:
        return None
    if raw not in _ALLOWED_FONTS:
        return None
    path = _FONTS_DIR / raw
    return path if path.is_file() else None


def register_routes() -> bool:
    """Attach GET /shorts_captions/presets and /shorts_captions/fonts/{name}."""
    try:
        from aiohttp import web  # type: ignore
        from server import PromptServer  # type: ignore
    except ImportError:
        return False
    inst = getattr(PromptServer, "instance", None)
    if inst is None:
        return False
    routes = inst.routes
    if getattr(inst, "_shorts_captions_routes", False):
        return True

    async def get_presets(_request):
        return web.json_response(presets_payload())

    async def get_font(request):
        name = request.match_info.get("name") or ""
        path = font_path(name)
        if path is None:
            return web.Response(status=404, text="font not found")
        return web.FileResponse(path)

    routes.get("/shorts_captions/presets")(get_presets)
    routes.get("/shorts_captions/fonts/{name}")(get_font)
    inst._shorts_captions_routes = True
    return True


# Written so tests can import without aiohttp.
__all__ = ["font_path", "presets_payload", "register_routes"]
