"""Fix mis-heard words in a transcript while keeping the timings.

One rule per line::

    built=billed          every "built" becomes "billed"
    built#2=billed        only the 2nd "built"
    cube control=kube     two words merged into one (first start, last end)
    k8s -> kubernetes     "->" works as well as "="

Matching ignores case and punctuation; the replacement keeps the original
punctuation (``built,`` -> ``billed,``) and capitalisation style. Lines starting
with ``#`` or ``//`` are comments.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

from .words_type import normalize_token, words_list

_RULE = re.compile(r"^(?P<src>.+?)(?:#(?P<nth>\d+))?\s*(?:=|->)\s*(?P<dst>.*)$")


@dataclass
class FixRule:
    source: list[str]
    replacement: str
    occurrence: Optional[int]
    line: str


def parse_rules(text: str) -> list[FixRule]:
    rules: list[FixRule] = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        match = _RULE.match(line)
        if not match:
            raise ValueError(f"Fix Words: cannot read '{line}'. Use wrong=right, e.g. built=billed")
        src = [normalize_token(p) for p in match.group("src").split() if normalize_token(p)]
        if not src:
            raise ValueError(f"Fix Words: nothing to match on the left of '{line}'")
        nth = int(match.group("nth")) if match.group("nth") else None
        if nth is not None and nth < 1:
            raise ValueError(f"Fix Words: occurrence must be 1 or more in '{line}'")
        rules.append(FixRule(source=src, replacement=match.group("dst").strip(), occurrence=nth, line=line))
    return rules


def _split_punct(token: str) -> tuple[str, str, str]:
    m = re.match(r"^(\W*)(.*?)(\W*)$", token, flags=re.UNICODE)
    if not m:
        return "", token, ""
    return m.group(1), m.group(2), m.group(3)


def _match_case(original: str, replacement: str) -> str:
    core = _split_punct(original)[1]
    if core.isupper() and len(core) > 1:
        return replacement.upper()
    if core[:1].isupper() and not replacement[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def _replace_span(words: list[dict], i: int, n: int, replacement: str) -> list[dict]:
    first, last = words[i], words[i + n - 1]
    lead = _split_punct(first["word"])[0]
    trail = _split_punct(last["word"])[2]
    start, end = float(first["start"]), float(last["end"])
    parts = replacement.split()
    if not parts:  # empty replacement deletes the words
        return []
    parts[0] = _match_case(first["word"], parts[0])
    span = max(0.0, end - start) / len(parts)
    out = []
    for k, part in enumerate(parts):
        text = (lead if k == 0 else "") + part + (trail if k == len(parts) - 1 else "")
        w = {"word": text, "start": round(start + k * span, 4), "end": round(start + (k + 1) * span, 4)}
        if k == len(parts) - 1:
            w["end"] = end
        out.append(w)
    return out


def apply_rules(words: Any, rules: list[FixRule]) -> tuple[list[dict], list[str], list[str]]:
    """Return (fixed words, change notes, rules that matched nothing)."""
    current = words_list(words)
    changes: list[str] = []
    unmatched: list[str] = []
    for rule in rules:
        n = len(rule.source)
        hits = 0
        changed = False
        i = 0
        while i <= len(current) - n:
            tokens = [normalize_token(w["word"]) for w in current[i:i + n]]
            if tokens == rule.source:
                hits += 1
                if rule.occurrence is None or hits == rule.occurrence:
                    before = " ".join(w["word"] for w in current[i:i + n])
                    at = current[i]["start"]
                    new = _replace_span(current, i, n, rule.replacement)
                    current = current[:i] + new + current[i + n:]
                    changes.append(f"{before} -> {' '.join(w['word'] for w in new) or '(removed)'} @ {at:.2f}s")
                    changed = True
                    i += max(1, len(new))
                    if rule.occurrence is not None:
                        break
                    continue
            i += 1
        if not changed:
            unmatched.append(rule.line)
    return current, changes, unmatched


def fix_words(words: Any, text: str) -> tuple[list[dict], list[str], list[str]]:
    return apply_rules(words, parse_rules(text))
