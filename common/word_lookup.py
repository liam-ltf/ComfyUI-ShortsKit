"""Find a spoken word's time in a transcript, with a close-match fallback.

A word reference may carry an occurrence: ``billed#2`` is the second "billed".
When the exact word is missing (Whisper wrote "built" for "billed"), the closest
word is used and a warning is returned; when nothing is close the error lists
the words that are available.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Any, Optional

from .words_type import normalize_token, words_list

_REF = re.compile(r"^(?P<word>.*?)(?:#(?P<nth>\d+))?$")


class WordNotFoundError(ValueError):
    pass


@dataclass
class WordHit:
    start: float
    end: float
    matched: str
    exact: bool
    warning: str = ""


def parse_word_ref(ref: str, nth: Optional[int] = None) -> tuple[str, int]:
    m = _REF.match(str(ref or "").strip())
    word = (m.group("word") if m else str(ref)).strip()
    if m and m.group("nth"):
        return word, max(1, int(m.group("nth")))
    return word, max(1, int(nth or 1))


def _spans(words: list[dict], n: int) -> list[tuple[int, str]]:
    toks = [normalize_token(w["word"]) for w in words]
    return [(i, " ".join(toks[i:i + n])) for i in range(len(toks) - n + 1)]


def available_words(words: Any, limit: int = 60) -> str:
    seen: list[str] = []
    for w in words_list(words):
        t = normalize_token(w["word"])
        if t and t not in seen:
            seen.append(t)
    text = ", ".join(seen[:limit])
    return text + (", ..." if len(seen) > limit else "")


def lookup_word(words: Any, ref: str, nth: Optional[int] = None, *, cutoff: float = 0.5) -> WordHit:
    """Time of the nth occurrence of ref (one or more words)."""
    items = words_list(words)
    query, nth = parse_word_ref(ref, nth)
    parts = [normalize_token(p) for p in query.split() if normalize_token(p)]
    if not parts:
        raise WordNotFoundError(f"Empty word reference '{ref}'")
    if not items:
        raise WordNotFoundError(
            f"Word '{query}' needs a transcript: connect WORDS (Load Sequence / Load Words) or set words_json."
        )
    n = len(parts)
    target = " ".join(parts)
    spans = _spans(items, n)

    def hit_at(i: int, exact: bool, warning: str = "") -> WordHit:
        matched = " ".join(w["word"] for w in items[i:i + n])
        return WordHit(start=float(items[i]["start"]),
                       end=float(items[i + n - 1].get("end", items[i]["start"])),
                       matched=matched, exact=exact, warning=warning)

    exact = [i for i, text in spans if text == target]
    if len(exact) >= nth:
        return hit_at(exact[nth - 1], True)
    if exact:
        raise WordNotFoundError(
            f"Word '{query}' occurs {len(exact)} time(s), occurrence {nth} does not exist."
        )

    choices = list(dict.fromkeys(text for _, text in spans))
    close = difflib.get_close_matches(target, choices, n=1, cutoff=cutoff)
    if not close:
        raise WordNotFoundError(
            f"Word '{query}' not found and nothing close. Available words: {available_words(items)}"
        )
    found = [i for i, text in spans if text == close[0]]
    i = found[min(nth, len(found)) - 1]
    hit = hit_at(i, False)
    hit.warning = (f"Word '{query}' not found; using closest '{hit.matched}' at {hit.start:.2f}s. "
                   f"Fix the transcript with Fix Words ({close[0]}={query}) to silence this.")
    return hit
