"""The WORDS value passed between ShortsKit nodes.

A WORDS value is a plain dict so it can cross node boundaries untouched::

    {"words": [{"word": "nodes", "start": 1.08, "end": 1.38}, ...],
     "source": "<file or node that produced it>",
     "meta": {...}}
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable, Optional

from .words_io import read_json_source, word_items

WORDS_TYPE = "WORDS"

_NORMALIZE = re.compile(r"[^\w%$€]")


def normalize_token(token: Any) -> str:
    """Lower-case token without punctuation (keeps %, $ and €). '1,400' -> '1400'."""
    return _NORMALIZE.sub("", str(token).lower().replace(",", ""))


def clean_words(items: Iterable[Any]) -> list[dict]:
    """Keep {word, start, end} (+ probability) for every item that has a word and a start."""
    out: list[dict] = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        token = str(item.get("word") or item.get("text") or "").strip()
        if not token or item.get("start") is None:
            continue
        start = float(item["start"])
        end = float(item.get("end", start) if item.get("end") is not None else start)
        word = {"word": token, "start": start, "end": max(start, end)}
        if item.get("probability") is not None:
            word["probability"] = float(item["probability"])
        out.append(word)
    return out


def make_words(items: Iterable[Any], source: str = "", meta: Optional[dict] = None) -> dict:
    return {"words": clean_words(items), "source": str(source or ""), "meta": dict(meta or {})}


def is_words(value: Any) -> bool:
    return isinstance(value, dict) and isinstance(value.get("words"), list)


def words_list(value: Any) -> list[dict]:
    """Word dicts from a WORDS value, a list, a words.json path, or inline JSON."""
    if value is None or value == "":
        return []
    if is_words(value):
        return clean_words(value["words"])
    if isinstance(value, list):
        return clean_words(value)
    return clean_words(word_items(read_json_source(value)))


def load_words_file(path: str | Path, meta: Optional[dict] = None) -> dict:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    info = dict(meta or {})
    if isinstance(data, dict):
        for key in ("language", "duration", "model"):
            if key in data and key not in info:
                info[key] = data[key]
    return make_words(word_items(data), source=str(path), meta=info)


def shift_words(value: Any, offset: float) -> dict:
    words = words_list(value)
    if offset:
        for w in words:
            w["start"] += offset
            w["end"] += offset
    src = value.get("source", "") if is_words(value) else ""
    meta = dict(value.get("meta", {})) if is_words(value) else {}
    return {"words": words, "source": src, "meta": meta}


def transcript(value: Any, with_times: bool = False) -> str:
    words = words_list(value)
    if with_times:
        return " ".join(f"{w['word']}@{w['start']:.2f}" for w in words)
    return " ".join(w["word"] for w in words)
