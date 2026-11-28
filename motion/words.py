"""Word timing lookup for keyword-driven animation (words.json from Whisper word_timestamps)."""

from __future__ import annotations

from typing import Any, Optional

from ..common.word_lookup import WordHit, WordNotFoundError, lookup_word  # noqa: F401  (re-exported)
from ..common.words_type import normalize_token as normalize
from ..common.words_type import words_list


def load_words(source: Any) -> list[dict]:
    """Accept WORDS, a path, a JSON string, a dict with 'words', or a list of {word,start,end}."""
    if source is None or source == "":
        return []
    return words_list(source)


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
