"""Load words.json, merge split Whisper tokens, and group words into caption lines."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Iterable, Sequence

# Next-token prefixes that should be glued to the previous token
# ("1" + ",400" → "1,400", "scale" + "-up" → "scale-up", "don" + "'t" → "don't").
_ATTACH_PREFIX = set("-,.:;!?%'\")]}%")

# Sentence-ending punctuation that should close a caption group.
_SENTENCE_END = re.compile(r"[.!?…][\"')\]]*$")


@dataclass
class Word:
    text: str
    start: float
    end: float
    probability: float = 1.0

    def shifted(self, offset: float) -> "Word":
        if not offset:
            return self
        return replace(self, start=self.start + offset, end=self.end + offset)

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


def load_words(source: str | Path | dict | Sequence[Any]) -> list[Word]:
    """Load a words.json file or an already-parsed object into a list of Word.

    Expected file shape (from align_words.py / faster-whisper):

        {"words": [{"word": "Hello", "start": 0.0, "end": 0.32, "probability": 0.9}, ...]}

    A bare list of those objects is also accepted.
    """
    data: Any
    if isinstance(source, (str, Path)):
        path = Path(source)
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        data = source

    if isinstance(data, dict):
        items = data.get("words") or data.get("tokens") or []
    else:
        items = data

    words: list[Word] = []
    for item in items:
        if isinstance(item, Word):
            words.append(item)
            continue
        token = str(item.get("word") or item.get("text") or "").strip()
        if not token:
            continue
        start = float(item.get("start", 0.0) or 0.0)
        end = float(item.get("end", start) or start)
        if end < start:
            end = start
        prob = float(item.get("probability", 1.0) or 1.0)
        words.append(Word(text=token, start=start, end=end, probability=prob))
    return words


def should_merge(previous: str, nxt: str) -> bool:
    """True when nxt is a Whisper fragment that belongs on previous."""
    if not previous or not nxt:
        return False
    # Pure punctuation (including a lone comma / period).
    if all(ch in ".,:;!?%'\")]}-" or ch.isspace() for ch in nxt):
        return True
    first = nxt[0]
    if first in _ATTACH_PREFIX:
        # A spaced hyphen used as a dash between two words should not merge
        # if the next token is a full word starting with '-' and the previous
        # already ends with whitespace (should not happen with Whisper tokens).
        return True
    if previous.endswith("$") and nxt[:1].isdigit():
        return True
    return False


def merge_tokens(words: Sequence[Word]) -> list[Word]:
    """Glue split Whisper tokens such as '1' + ',400' or 'scale' + '-up'."""
    merged: list[Word] = []
    for word in words:
        if merged and should_merge(merged[-1].text, word.text):
            prev = merged[-1]
            merged[-1] = Word(
                text=prev.text + word.text,
                start=prev.start,
                end=max(prev.end, word.end),
                probability=min(prev.probability, word.probability),
            )
        else:
            merged.append(word)
    return merged


def _visible_length(text: str) -> int:
    return len(text.replace("  ", " ").strip())


def _ends_sentence(text: str) -> bool:
    return bool(_SENTENCE_END.search(text.strip()))


def group_words(
    words: Sequence[Word],
    *,
    min_words: int = 2,
    max_words: int = 4,
    max_chars: int = 22,
    pause_gap: float = 0.35,
) -> list[list[Word]]:
    """Split words into caption lines of roughly 2–4 words.

    A new group starts when:
    - the current group has reached max_words, or
    - adding the next word would exceed max_chars (unless that would leave a
      single orphan word in the same clause), or
    - the current word ends a sentence (. ! ?), or
    - the gap before the next word is greater than pause_gap seconds.
    """
    if not words:
        return []

    min_words = max(1, int(min_words))
    max_words = max(min_words, int(max_words))
    max_chars = max(8, int(max_chars))
    pause_gap = max(0.0, float(pause_gap))

    groups: list[list[Word]] = []
    current: list[Word] = []

    def flush() -> None:
        nonlocal current
        if current:
            groups.append(current)
            current = []

    def line_text(parts: Sequence[Word]) -> str:
        return " ".join(w.text for w in parts)

    n = len(words)
    for i, word in enumerate(words):
        gap_after = 0.0
        if i + 1 < n:
            gap_after = max(0.0, words[i + 1].start - word.end)

        tentative = current + [word]
        chars = _visible_length(line_text(tentative))
        over_words = len(tentative) > max_words
        over_chars = chars > max_chars and len(current) >= min_words

        # Don't start a new group just to leave a single leftover word
        # in the same clause (no pause, no sentence end on the leftover).
        leftover_orphan = False
        if (over_words or (chars > max_chars and len(current) > 0)) and i + 1 == n:
            leftover_orphan = True
        if over_chars or over_words:
            # If this is the last word of a clause, prefer to keep it.
            if i + 1 >= n or gap_after > pause_gap or _ends_sentence(word.text):
                if len(current) >= min_words and not over_words:
                    # last word of clause and we're only over chars: keep it
                    leftover_orphan = True
                elif over_words and len(current) >= max_words:
                    leftover_orphan = False
                elif len(current) >= 1 and i + 1 >= n:
                    leftover_orphan = True

        if current and (over_words or (over_chars and not leftover_orphan)):
            flush()
            current = [word]
        else:
            current.append(word)

        sentence = _ends_sentence(word.text)
        hard_pause = gap_after > pause_gap
        if sentence or hard_pause:
            flush()

    flush()
    return _coalesce_orphans(groups, pause_gap, max_words)


def _coalesce_orphans(
    groups: list[list[Word]],
    pause_gap: float,
    max_words: int = 4,
) -> list[list[Word]]:
    """Merge a trailing 1-word group back into the previous clause when possible.

    Two-word styles (e.g. Punch) stay at max_words. Longer styles may absorb a
    single orphan so a number like "million." is not left on its own line.
    """
    if len(groups) < 2:
        return groups
    limit = max_words if max_words <= 2 else max_words + 1
    out: list[list[Word]] = []
    for group in groups:
        if out and len(group) == 1:
            prev = out[-1]
            gap = group[0].start - prev[-1].end
            if (
                gap <= pause_gap
                and not _ends_sentence(prev[-1].text)
                and len(prev) + len(group) <= limit
            ):
                out[-1] = prev + group
                continue
        out.append(group)
    return out


_OFFSET_AT = re.compile(r"^(?P<path>.+)@(?P<offset>[-+]?\d+(?:\.\d+)?)$")


def split_path_offset(token: str) -> tuple[str, float]:
    """Split 'file.json:3.48' or 'file.json@3.48' into (path, offset).

    Windows drive letters (C:\\foo.json) are preserved: the suffix after the
    last colon is used as an offset only when it parses as a float.
    """
    token = token.strip().strip('"').strip("'")
    if not token:
        raise ValueError("Empty words path")

    at = _OFFSET_AT.match(token)
    if at:
        return at.group("path"), float(at.group("offset"))

    if ":" in token:
        path, maybe = token.rsplit(":", 1)
        try:
            offset = float(maybe)
        except ValueError:
            return token, 0.0
        # Reject a bare drive letter such as "C" being treated as the path
        # when the token was just "C:\\something" and something didn't parse
        # (already handled by the ValueError path). A real offset is numeric.
        if path:
            return path, offset
    return token, 0.0


def parse_words_spec(spec: str) -> list[tuple[str, float]]:
    """Parse a space / newline separated list of path[:offset] tokens."""
    if not spec or not str(spec).strip():
        return []
    items: list[tuple[str, float]] = []
    for raw in re.split(r"[\s,]+", str(spec).strip()):
        if not raw:
            continue
        items.append(split_path_offset(raw))
    return items


def compute_offsets(durations: Sequence[float], crossfade: float = 0.0) -> list[float]:
    """Start time of each sequence in a concatenated timeline.

    With a 0.2 s xfade, clip N+1 starts at start_N + duration_N - 0.2.
    The last clip has no trailing crossfade subtracted from the total, only
    from the start of the following clip (of which there is none).
    """
    offsets: list[float] = []
    t = 0.0
    fade = max(0.0, float(crossfade))
    n = len(durations)
    for i, duration in enumerate(durations):
        offsets.append(round(t, 6))
        step = float(duration)
        if i < n - 1:
            step = max(0.0, step - fade)
        t += step
    return offsets


def apply_offsets(words: Iterable[Word], offset: float) -> list[Word]:
    return [w.shifted(offset) for w in words]


def parse_words_json(text: str) -> list[Word]:
    """Parse a words.json document from a string (not a file path)."""
    if not text or not str(text).strip():
        return []
    data = json.loads(str(text))
    return load_words(data)


def resolve_caption_words(
    words_spec: str = "",
    words_json: str = "",
    *,
    offset: float = 0.0,
) -> list[Word]:
    """Collect words from path:offset spec lines and/or a JSON document string.

    Per-path offsets from the spec are applied first; `offset` is then added
    to every word (the interactive node's time_offset widget).
    """
    collected: list[Word] = []
    spec = (words_spec or "").strip()
    if spec:
        for path, item_offset in parse_words_spec(spec):
            collected.extend(apply_offsets(merge_tokens(load_words(path)), float(item_offset)))
    payload = (words_json or "").strip()
    if payload:
        collected.extend(merge_tokens(parse_words_json(payload)))
    collected.sort(key=lambda w: (w.start, w.end))
    if offset:
        collected = apply_offsets(collected, float(offset))
    return collected
