"""Read a words.json source (file, inline JSON text, dict or list) for both node groups."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def read_json_source(source: Any, *, inline_json: bool = True) -> Any:
    """Return parsed JSON from a path, inline JSON text, or an already-parsed object.

    When inline_json is False a string is always treated as a file path.
    """
    if isinstance(source, Path):
        return json.loads(source.read_text(encoding="utf-8"))
    if isinstance(source, str):
        text = source.strip()
        if inline_json and text[:1] in ("{", "["):
            return json.loads(text)
        return json.loads(Path(text).read_text(encoding="utf-8"))
    return source


def word_items(data: Any) -> list:
    """The list of word objects in a words.json document ('words', or Whisper-style 'tokens')."""
    if isinstance(data, dict):
        return list(data.get("words") or data.get("tokens") or [])
    return list(data or [])
