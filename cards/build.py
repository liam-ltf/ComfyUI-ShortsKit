"""Widget values -> card sprites. Torch-free, shared by the nodes and the editor thumbnail route."""

from __future__ import annotations

import re
from typing import Optional

from PIL import Image

from . import render as R
from .style import GREEN, RED, YELLOW, parse_color, scaled, trim

MAX_ITEMS = 6


def _p(params: dict, key: str, default):
    value = params.get(key, default)
    return default if value is None else value


def split_word(line: str) -> tuple[str, str]:
    """'Share clusters @ share' -> ('Share clusters', 'share')."""
    if "@" in line:
        text, word = line.rsplit("@", 1)
        return text.strip(), word.strip()
    return line.strip(), ""


def parse_items(text: str, warnings: Optional[list] = None, what: str = "items") -> list[tuple[str, str]]:
    rows = [split_word(r) for r in str(text or "").splitlines() if r.strip() and not r.strip().startswith("#")]
    if len(rows) > MAX_ITEMS:
        if warnings is not None:
            warnings.append(f"Only the first {MAX_ITEMS} {what} are shown ({len(rows)} given).")
        rows = rows[:MAX_ITEMS]
    return rows


def parse_chapters(text: str) -> list[str]:
    return [c.strip() for c in re.split(r"[|,]", str(text or "")) if c.strip()]


def finish(sprite: Image.Image, params: dict) -> Image.Image:
    return scaled(trim(sprite, 0), float(_p(params, "scale", 1.0)))


# ---- per card (state arguments default to the final, fully shown state) ----------------------

def story(params: dict, warnings: Optional[list] = None) -> Image.Image:
    layout = _p(params, "layout", "number")
    accent = parse_color(_p(params, "accent", "auto"), GREEN if layout == "fix" else YELLOW)
    return R.story_card(layout, str(_p(params, "title", "")), str(_p(params, "value", "")),
                        str(_p(params, "subtitle", "")), str(_p(params, "icon", "")), accent,
                        int(_p(params, "card_width", 840)), warnings)


def alert(params: dict, warnings: Optional[list] = None) -> Image.Image:
    accent = parse_color(_p(params, "accent", "auto"), None)
    return R.alert_card(str(_p(params, "title", "")), str(_p(params, "body", "")), str(_p(params, "time", "")),
                        _p(params, "severity", "warn"), _p(params, "style", "toast"), accent,
                        str(_p(params, "icon", "")), int(_p(params, "card_width", 840)), warnings)


def timer_text(params: dict, frac: float) -> tuple[str, str, float]:
    day, minutes = R.parse_clock(_p(params, "start_clock", "FRI 23:00"))
    hours = float(_p(params, "hours", 37.0))
    cur = hours * max(0.0, min(1.0, frac))
    now = minutes + cur * 60.0
    shown = int(cur + 1e-6) if frac < 1.0 else (int(hours) if float(hours).is_integer() else round(hours, 1))
    label = str(_p(params, "label", "billed: {h}h")).replace("{h}", str(shown))
    return R.format_clock(day, now), label, now


def timer(params: dict, frac: float = 1.0) -> Image.Image:
    clock, label, now = timer_text(params, frac)
    accent = parse_color(_p(params, "accent", "auto"), YELLOW)
    return R.timer_card(clock, label, now % 1440, accent, RED, int(_p(params, "card_width", 620)))


def invoice_lines(params: dict, warnings: Optional[list] = None) -> list:
    lines = R.parse_invoice_lines(_p(params, "lines", ""))
    if len(lines) > MAX_ITEMS:
        if warnings is not None:
            warnings.append(f"Only the first {MAX_ITEMS} invoice lines are shown ({len(lines)} given).")
        lines = lines[:MAX_ITEMS]
    return lines


def invoice(params: dict, line_alpha=None, total_alpha: float = 1.0, stamp_progress: float = 1.0,
            warnings: Optional[list] = None) -> Image.Image:
    lines = invoice_lines(params, warnings)
    accent = parse_color(_p(params, "accent", "auto"), YELLOW)
    return R.invoice_card(str(_p(params, "header", "CLOUD INVOICE")), str(_p(params, "meta_left", "")),
                          str(_p(params, "meta_right", "")), lines, line_alpha, str(_p(params, "total", "")),
                          total_alpha, str(_p(params, "stamp_text", "")), stamp_progress, accent,
                          int(_p(params, "card_width", 780)))


def before_after(params: dict, divider: Optional[float] = None, before_alpha: float = 1.0,
                 after_alpha: float = 1.0) -> Image.Image:
    accent = parse_color(_p(params, "accent", "auto"), RED)
    return R.before_after_card(str(_p(params, "title", "")),
                               (str(_p(params, "before_label", "BEFORE")), str(_p(params, "before_value", "")),
                                str(_p(params, "before_unit", ""))),
                               (str(_p(params, "after_label", "AFTER")), str(_p(params, "after_value", "")),
                                str(_p(params, "after_unit", ""))),
                               0.5 if divider is None else divider, before_alpha, after_alpha, accent,
                               int(_p(params, "card_width", 840)))


def checklist(params: dict, ticks=None, warnings: Optional[list] = None) -> Image.Image:
    items = parse_items(_p(params, "items", ""), warnings)
    accent = parse_color(_p(params, "accent", "auto"), GREEN)
    ticks = [1.0] * len(items) if ticks is None else ticks
    return R.checklist_card(str(_p(params, "title", "FIXES")), [i[0] for i in items], ticks, accent,
                            int(_p(params, "card_width", 840)))


def series(params: dict, progress: float = 1.0, active: int = -1) -> Image.Image:
    chapters = parse_chapters(_p(params, "chapters", "BILL|FIX"))
    accent = parse_color(_p(params, "accent", "auto"), YELLOW)
    if active < 0:
        active = max(0, len(chapters) - 1)
    return R.series_sprite(str(_p(params, "series", "")), str(_p(params, "episode", "")), chapters, progress,
                           active, accent, int(_p(params, "bar_width", 520)))


def chat(params: dict, shown=None, warnings: Optional[list] = None) -> Image.Image:
    msgs = R.parse_chat(_p(params, "messages", ""))
    if len(msgs) > MAX_ITEMS:
        if warnings is not None:
            warnings.append(f"Only the first {MAX_ITEMS} chat bubbles are shown ({len(msgs)} given).")
        msgs = msgs[:MAX_ITEMS]
    accent = parse_color(_p(params, "accent", "auto"), YELLOW)
    return R.chat_card(str(_p(params, "title", "Team chat")), msgs, shown, accent, int(_p(params, "card_width", 780)))


FINAL = {
    "ShortsStoryCard": story,
    "ShortsAlertCard": alert,
    "ShortsRunTimer": lambda p, w=None: timer(p),
    "ShortsInvoiceCard": lambda p, w=None: invoice(p, warnings=w),
    "ShortsBeforeAfterCard": lambda p, w=None: before_after(p),
    "ShortsChecklistCard": lambda p, w=None: checklist(p, warnings=w),
    "ShortsSeriesProgress": lambda p, w=None: series(p),
    "ShortsTeamChat": lambda p, w=None: chat(p, warnings=w),
}


def final_card(class_name: str, params: dict, warnings: Optional[list] = None) -> Image.Image:
    """The card as it looks once fully shown (trimmed, scaled by params['scale'])."""
    if class_name not in FINAL:
        raise KeyError(f"Unknown card node '{class_name}'")
    return finish(FINAL[class_name](dict(params or {}), warnings), params or {})
