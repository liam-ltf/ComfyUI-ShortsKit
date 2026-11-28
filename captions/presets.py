"""Load named caption presets from a JSON file that users can extend."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from .style import CaptionStyle

# Default presets live next to the package, at captions/presets/captions.json
_PKG_DIR = Path(__file__).resolve().parent
_PACK_ROOT = _PKG_DIR.parent
DEFAULT_PRESETS_PATH = _PKG_DIR / "presets" / "captions.json"


def _read_file(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Presets file must be a JSON object: {path}")
    return data


@lru_cache(maxsize=8)
def load_presets_file(path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """Return a name -> raw preset dict mapping (includes id, name, description)."""
    presets_path = Path(path) if path else DEFAULT_PRESETS_PATH
    if not presets_path.is_file():
        raise FileNotFoundError(f"Presets file not found: {presets_path}")
    data = _read_file(presets_path)
    items = data.get("presets") or []
    by_name: dict[str, dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        by_name[str(item["name"])] = item
        if item.get("id"):
            # Allow lookup by either display name or stable id.
            by_name.setdefault(str(item["id"]), item)
    if not by_name:
        raise ValueError(f"No presets found in {presets_path}")
    return by_name


def list_presets(path: str | Path | None = None) -> list[str]:
    """Display names in the order they appear in the JSON file."""
    presets_path = Path(path) if path else DEFAULT_PRESETS_PATH
    data = _read_file(presets_path)
    names: list[str] = []
    seen: set[str] = set()
    for item in data.get("presets") or []:
        name = str(item.get("name") or "").strip()
        if name and name not in seen:
            names.append(name)
            seen.add(name)
    return names


def load_preset(name: str, path: str | Path | None = None) -> CaptionStyle:
    catalog = load_presets_file(path)
    if name not in catalog:
        known = ", ".join(list_presets(path))
        raise KeyError(f"Unknown preset {name!r}. Available: {known}")
    return CaptionStyle.from_dict(catalog[name])


def clear_preset_cache() -> None:
    load_presets_file.cache_clear()


def preset_summary(name: str, path: str | Path | None = None) -> str:
    item = load_presets_file(path)[name]
    desc = item.get("description") or ""
    return f"{item.get('name', name)}" + (f" — {desc}" if desc else "")


def presets_for_frontend(path: str | Path | None = None) -> dict[str, Any]:
    """JSON-serialisable preset catalog for the visual editor (name + resolved style)."""
    names = list_presets(path)
    catalog = load_presets_file(path)
    items: list[dict[str, Any]] = []
    for name in names:
        raw = catalog[name]
        style = CaptionStyle.from_dict(raw)
        items.append(
            {
                "name": name,
                "id": raw.get("id") or "",
                "description": raw.get("description") or "",
                "style": style.to_dict(),
            }
        )
    return {"presets": items}


def write_frontend_presets(dest: str | Path | None = None) -> Path:
    """Write web/presets.json next to the pack (or to dest)."""
    out = Path(dest) if dest else _PACK_ROOT / "web" / "presets.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(presets_for_frontend(), indent=2) + "\n", encoding="utf-8")
    return out
