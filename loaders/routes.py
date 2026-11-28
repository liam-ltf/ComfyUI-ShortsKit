"""PromptServer routes used by the Load Sequence, Fix Words and Animated Icons editors.

All are read-only GETs except the words upload, which writes one validated JSON
file into the configured uploads folder.
"""

from __future__ import annotations

from . import api
from ..common import sequences as seqs


def register_routes() -> bool:
    try:
        from aiohttp import web  # type: ignore
        from server import PromptServer  # type: ignore
    except ImportError:
        return False
    inst = getattr(PromptServer, "instance", None)
    if inst is None:
        return False
    if getattr(inst, "_shortskit_loader_routes", False):
        return True
    routes = inst.routes

    def _err(exc: Exception, status: int = 400):
        return web.json_response({"error": str(exc)}, status=status)

    @routes.get("/shortskit/catalog")
    async def get_catalog(_request):
        try:
            cfg = api.config()
            data = seqs.catalog(cfg)
            data["icon_dirs"] = api.icon_dir_choices(cfg)
            return web.json_response(data)
        except Exception as exc:  # report config problems to the editor
            return _err(exc, 500)

    @routes.get("/shortskit/words")
    async def get_words(request):
        q = request.rel_url.query
        try:
            cfg = api.config()
            offset = float(q.get("offset") or 0.0)
        except Exception as exc:
            return _err(exc)
        return web.json_response(api.words_payload(
            cfg, episode=q.get("episode", ""), sequence=q.get("sequence", ""), file_id=q.get("file", ""),
            words_choice=q.get("words", seqs.AUTO), fixes=q.get("fixes", ""), offset=offset))

    @routes.get("/shortskit/icons")
    async def get_icons(request):
        try:
            return web.json_response(api.icon_listing(api.config(), request.rel_url.query.get("dir", "auto")))
        except Exception as exc:
            return _err(exc, 500)

    @routes.get("/shortskit/icon")
    async def get_icon(request):
        q = request.rel_url.query
        path = api.icon_file(api.config(), q.get("dir", "auto"), q.get("file", ""))
        if path is None:
            return web.Response(status=404, text="icon not found")
        return web.FileResponse(path, headers={"Cache-Control": "max-age=300"})

    @routes.get("/shortskit/still")
    async def get_still(request):
        q = request.rel_url.query
        try:
            path = api.still_for(api.config(), q.get("episode", ""), q.get("sequence", ""),
                                 q.get("take", seqs.LATEST), float(q.get("t") or 0.0))
        except Exception as exc:
            return _err(exc, 404)
        return web.FileResponse(path, headers={"Cache-Control": "max-age=60"})

    @routes.post("/shortskit/upload_words")
    async def upload_words(request):
        try:
            reader = await request.multipart()
            field = await reader.next()
            while field is not None and field.name != "file":
                field = await reader.next()
            if field is None:
                raise ValueError("No 'file' field in the upload")
            data = await field.read(decode=False)
            if len(data) > 5 * 1024 * 1024:
                raise ValueError("Words file is larger than 5 MB")
            file_id = seqs.save_upload(api.config(), field.filename or "words.json", data)
            return web.json_response({"id": file_id})
        except Exception as exc:
            return _err(exc)

    inst._shortskit_loader_routes = True
    return True
