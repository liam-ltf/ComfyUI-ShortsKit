"""Word timing lookup for keyword-driven animation (words.json from Whisper word_timestamps)."""

from __future__ import annotations

import re
from typing import Any, Optional

from ..common.words_io import read_json_source, word_items


def normalize(token: str) -> str:
    return re.sub(r"[^\w%$€]", "", str(token).lower().replace(",", ""))


def load_words(source: Any) -> list[dict]:
    """Accept a path, a JSON string, a dict with 'words', or a list of {word,start,end}."""
    if source is None or source == "":
        return []
    words = word_items(read_json_source(source if isinstance(source, (list, dict)) else str(source)))
    return [w for w in words if "word" in w and "start" in w]


def find_word(words: list[dict], query: str, nth: int = 1) -> Optional[dict]:
    """nth (1-based) word matching query; a multi-word query matches consecutive words and
    returns {'start': first.start, 'end': last.end}."""
    parts = [normalize(p) for p in str(query).split() if normalize(p)]
    if not parts:
        return None
    toks = [normalize(w["word"]) for w in words]
    hits = 0
    for i in range(len(toks) - len(parts) + 1):
        if toks[i:i + len(parts)] == parts:
            hits += 1
            if hits == nth:
                return {"start": float(words[i]["start"]),
                        "end": float(words[i + len(parts) - 1].get("end", words[i]["start"]))}
    return None
