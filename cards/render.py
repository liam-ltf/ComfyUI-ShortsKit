"""Card renderers (PIL, design size = 1080 px canvas width). Each returns an RGBA sprite with
transparent margins; motion renderers take the animation state (what is shown, how far)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional

from PIL import Image, ImageDraw

from .style import (BUBBLE, GREEN, GREEN_SOFT, GREY_AVATAR, GREY_SOFT, INK, MUTED, PAD, RED, RED_SOFT,
                    SURFACE, TRACK, WHITE, YELLOW, card_sprite, checkbox, clock_face, dashed_line,
                    dotted_leader, draw_text, fit_size, info_dot, load_icon, on_color, paste_center, pill,
                    soft, stamp, text_w, warning_sign, wrap)

STORY_LAYOUTS = ["number", "hook", "pill", "fix", "punch", "cta"]
SEVERITIES = ["info", "warn", "critical"]
ALERT_STYLES = ["toast", "banner"]


def faded(base: Image.Image, alpha: float, draw: Callable[[Image.Image], None]) -> None:
    """Draw onto `base` through a transparent layer at `alpha` (0..1)."""
    if alpha <= 0.0:
        return
    if alpha >= 0.999:
        draw(base)
        return
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw(layer)
    layer.putalpha(layer.getchannel("A").point(lambda v: int(v * alpha)))
    base.alpha_composite(layer)


# ---- 1. Story card -------------------------------------------------------------------

def story_card(layout: str = "number", title: str = "machines", value: str = "42",
               subtitle: str = "billed by the hour", icon: str = "", accent=YELLOW, width: int = 840,
               warnings: Optional[list] = None) -> Image.Image:
    if layout not in STORY_LAYOUTS:
        raise ValueError(f"layout must be one of {STORY_LAYOUTS}")
    fw = int(width)
    inner_w = fw - 80
    ic = load_icon(icon, 120 if layout != "pill" else 72, warnings=warnings) if icon else None

    if layout == "number":
        band_h = 86 if subtitle else 0
        fh = 430 if subtitle else 344
        im = card_sprite(fw, fh, SURFACE, bands=[(0, fh - band_h, fw, fh, accent)] if band_h else [])
        vx = PAD + fw / 2
        if ic is not None:
            vsize = fit_size(value, "ExtraBold", 140, inner_w - 150)
            total = ic.width + 24 + text_w(value, vsize)
            paste_center(im, ic, PAD + fw / 2 - total / 2 + ic.width / 2, PAD + 132)
            vx = PAD + fw / 2 - total / 2 + ic.width + 24 + text_w(value, vsize) / 2
        else:
            vsize = fit_size(value, "ExtraBold", 140, inner_w)
        draw_text(im, (vx, PAD + 132), value, vsize)
        draw_text(im, (PAD + fw / 2, PAD + 268), title, fit_size(title, "Bold", 48, inner_w), MUTED, "Bold")
        if band_h:
            draw_text(im, (PAD + fw / 2, PAD + fh - band_h / 2 - 1), subtitle,
                      fit_size(subtitle, "ExtraBold", 34, inner_w), on_color(accent))
        return im

    if layout == "hook":
        lines, size = wrap(title, "ExtraBold", 66, inner_w, 3)
        sub_lines, sub_size = wrap(subtitle, "Bold", 34, inner_w, 2)
        top = 60 + (ic.height + 24 if ic is not None else 0)
        fh = int(top + len(lines) * size * 1.18 + (24 + len(sub_lines) * sub_size * 1.25 if sub_lines else 0) + 74)
        im = card_sprite(fw, fh, SURFACE)
        y = PAD + 60
        if ic is not None:
            paste_center(im, ic, PAD + fw / 2, y + ic.height / 2)
            y += ic.height + 24
        for line in lines:
            draw_text(im, (PAD + fw / 2, y + size * 0.6), line, size)
            y += size * 1.18
        bar_w = min(inner_w, 220)
        ImageDraw.Draw(im).rounded_rectangle([PAD + fw / 2 - bar_w / 2, y + 6, PAD + fw / 2 + bar_w / 2, y + 18],
                                             radius=6, fill=accent)
        y += 24
        for line in sub_lines:
            draw_text(im, (PAD + fw / 2, y + sub_size * 0.75), line, sub_size, MUTED, "Bold")
            y += sub_size * 1.25
        return im

    if layout == "pill":
        size = 40
        label = title or value
        tw = text_w(label, size)
        h = 104
        icon_w = (ic.width + 20) if ic is not None else 0
        fw = int(min(width, tw + icon_w + 96))
        size = fit_size(label, "ExtraBold", size, fw - icon_w - 96)
        tw = text_w(label, size)
        im = card_sprite(fw, h, accent, radius=h / 2)
        x = PAD + fw / 2 - (tw + icon_w) / 2
        if ic is not None:
            paste_center(im, ic, x + ic.width / 2, PAD + h / 2)
            x += icon_w
        draw_text(im, (x, PAD + h / 2), label, size, on_color(accent), anchor="lm")
        return im

    if layout == "fix":
        head_h = 84
        lines, size = wrap(title, "ExtraBold", 50, inner_w - (150 if ic is not None else 0), 2)
        sub_lines, sub_size = wrap(subtitle, "Bold", 32, inner_w - (150 if ic is not None else 0), 2)
        body_h = len(lines) * size * 1.2 + (16 + len(sub_lines) * sub_size * 1.25 if sub_lines else 0)
        fh = int(head_h + max(body_h, ic.height if ic is not None else 0) + 96)
        im = card_sprite(fw, fh, soft(accent, 0.9), bands=[(0, 0, fw, head_h, accent)])
        draw_text(im, (PAD + fw / 2, PAD + head_h / 2 + 1), (value or "FIX").upper(),
                  fit_size((value or "FIX").upper(), "ExtraBold", 36, inner_w), on_color(accent))
        x = PAD + 44
        y = PAD + head_h + 48
        if ic is not None:
            paste_center(im, ic, x + ic.width / 2, y + max(body_h, ic.height) / 2)
            x += ic.width + 30
        for line in lines:
            draw_text(im, (x, y + size * 0.6), line, size, anchor="lm")
            y += size * 1.2
        y += 16
        for line in sub_lines:
            draw_text(im, (x, y + sub_size * 0.6), line, sub_size, MUTED, "Bold", anchor="lm")
            y += sub_size * 1.25
        return im

    if layout == "punch":
        fh = 360 if subtitle else 300
        im = card_sprite(fw, fh, INK, rim=4)
        draw_text(im, (PAD + fw / 2, PAD + 66), title.upper(), fit_size(title.upper(), "ExtraBold", 32, inner_w),
                  WHITE)
        vsize = fit_size(value, "ExtraBold", 132, inner_w)
        draw_text(im, (PAD + fw / 2, PAD + 172), value, vsize, accent)
        if subtitle:
            draw_text(im, (PAD + fw / 2, PAD + 290), subtitle, fit_size(subtitle, "Bold", 34, inner_w),
                      (210, 210, 216, 255), "Bold")
        return im

    # cta
    lines, size = wrap(title, "ExtraBold", 54, inner_w - 120, 2)
    fh = int(80 + len(lines) * size * 1.2 + (56 if subtitle else 0) + 60)
    im = card_sprite(fw, fh, accent)
    y = PAD + 52
    for line in lines:
        draw_text(im, (PAD + 44, y + size * 0.6), line, size, on_color(accent), anchor="lm")
        y += size * 1.2
    if subtitle:
        draw_text(im, (PAD + 44, y + 30), subtitle, fit_size(subtitle, "Bold", 32, inner_w - 120),
                  on_color(accent), "Bold", anchor="lm")
    arrow = 92
    pill(im, PAD + fw - 44 - arrow, PAD + fh / 2 - arrow / 2, arrow, arrow, fill=WHITE)
    ax, ay = PAD + fw - 44 - arrow / 2, PAD + fh / 2
    if value and value not in ("→", "->", ">"):
        draw_text(im, (ax, ay - 2), value, fit_size(value, "ExtraBold", 40, arrow - 20), INK)
    else:  # Poppins has no arrow glyph: draw one
        d = ImageDraw.Draw(im)
        d.line([(ax - 20, ay), (ax + 14, ay)], fill=INK, width=9)
        d.polygon([(ax + 24, ay), (ax + 4, ay - 18), (ax + 4, ay + 18)], fill=INK)
    return im


# ---- 2. Alert / notification ---------------------------------------------------------------

def alert_card(title: str = "Cost anomaly", body: str = "+85%", time: str = "vs last month",
               severity: str = "warn", style: str = "toast", accent=None, icon: str = "", width: int = 840,
               warnings: Optional[list] = None) -> Image.Image:
    if severity not in SEVERITIES:
        raise ValueError(f"severity must be one of {SEVERITIES}")
    if style not in ALERT_STYLES:
        raise ValueError(f"style must be one of {ALERT_STYLES}")
    color = accent or {"info": YELLOW, "warn": YELLOW, "critical": RED}[severity]
    body_color = RED if severity != "info" else INK
    fw = int(width)
    ic = load_icon(icon, 64, warnings=warnings) if icon else None

    def badge(im, cx, cy):
        if ic is not None:
            paste_center(im, ic, cx, cy)
        elif severity == "info":
            info_dot(im, cx, cy, 56, fill=color)
        else:
            warning_sign(im, cx, cy, 56, fill=YELLOW if severity == "warn" else RED,
                         mark="!")

    if style == "toast":
        fh = 200
        im = card_sprite(fw, fh, SURFACE, bands=[(0, 0, 22, fh, color if severity != "warn" else RED)])
        badge(im, PAD + 64, PAD + fh / 2)
        x = PAD + 118
        draw_text(im, (x, PAD + 68), title, fit_size(title, "Bold", 28, fw - 160), MUTED, "Bold", "lm")
        tw = text_w(time, 24, "Bold") if time else 0
        bsize = fit_size(body, "ExtraBold", 64, fw - 118 - 40 - tw - 30)
        draw_text(im, (x, PAD + 128), body, bsize, body_color, "ExtraBold", "lm")
        if time:
            draw_text(im, (PAD + fw - 40, PAD + 128), time, 24, MUTED, "Bold", "rm")
        return im

    # banner: phone-notification look, header row with app name + time
    fw = max(fw, 900)
    fh = 176
    im = card_sprite(fw, fh, GREY_SOFT, radius=34)
    badge(im, PAD + 70, PAD + fh / 2)
    x = PAD + 128
    draw_text(im, (x, PAD + 52), title.upper(), fit_size(title.upper(), "ExtraBold", 24, fw - 300), MUTED,
              "ExtraBold", "lm")
    if time:
        draw_text(im, (PAD + fw - 36, PAD + 52), time, 22, MUTED, "Bold", "rm")
    lines, size = wrap(body, "ExtraBold", 40, fw - 128 - 40, 2, 22)
    y = PAD + 104 if len(lines) == 1 else PAD + 92
    for line in lines:
        draw_text(im, (x, y), line, size, body_color, "ExtraBold", "lm")
        y += size * 1.15
    return im


# ---- 3. Run timer --------------------------------------------------------------------------

DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def parse_clock(text: str) -> tuple[int, int]:
    """'FRI 23:00' -> (day index or -1, minutes). '23:00' -> (-1, 1380)."""
    m = re.fullmatch(r"\s*(?:([A-Za-z]{3})\w*\s+)?(\d{1,2}):(\d{2})\s*", str(text or ""))
    if not m:
        raise ValueError(f"Clock '{text}' must look like 'FRI 23:00' or '23:00'")
    day = DAYS.index(m.group(1).upper()) if m.group(1) and m.group(1).upper() in DAYS else -1
    return day, int(m.group(2)) * 60 + int(m.group(3))


def format_clock(day: int, minutes: float) -> str:
    total = int(round(minutes))
    d = (day + total // 1440) % 7 if day >= 0 else -1
    hh, mm = (total % 1440) // 60, total % 60
    return (f"{DAYS[d]}  " if d >= 0 else "") + f"{hh:02d}:{mm:02d}"


def timer_card(clock_text: str = "FRI  23:00", label: str = "billed:  37h", minutes: float = 1380,
               accent=YELLOW, label_color=RED, width: int = 620) -> Image.Image:
    fw, fh = int(width), 188
    im = card_sprite(fw, fh, SURFACE)
    badge = 96
    bx, by = PAD + 24, PAD + (fh - badge) / 2
    pill(im, bx, by, badge, badge, fill=accent, radius=24, stroke=4, rim=2)
    clock_face(im, bx + badge / 2, by + badge / 2, 32, minutes)
    tx = PAD + 140
    draw_text(im, (tx, PAD + 68), clock_text, fit_size(clock_text, "ExtraBold", 44, fw - 170), INK, "ExtraBold", "lm")
    draw_text(im, (tx, PAD + 128), label, fit_size(label, "ExtraBold", 30, fw - 170), label_color, "ExtraBold", "lm")
    return im


# ---- 4. Invoice ------------------------------------------------------------------------------

@dataclass
class InvoiceLine:
    label: str
    qty: str
    amount: str
    word: str = ""


def parse_invoice_lines(text: str) -> list[InvoiceLine]:
    """'Control planes x14 = $1,022 @ control' (one per line; '@ word' optional)."""
    out = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        word = ""
        if "@" in line:
            line, word = (part.strip() for part in line.rsplit("@", 1))
        if "=" in line:
            left, amount = (part.strip() for part in line.split("=", 1))
        else:
            left, amount = line, ""
        qty = ""
        m = re.match(r"^(.*?)\s+([x×]\s?\d[\d,.]*)$", left)
        if m:
            left, qty = m.group(1).strip(), "×" + re.sub(r"^[x×]\s?", "", m.group(2))
        out.append(InvoiceLine(left, qty, amount, word))
    return out


def invoice_card(header: str = "CLOUD INVOICE", meta_left: str = "MON 9:00", meta_right: str = "INV-04",
                 lines: Optional[list[InvoiceLine]] = None, line_alpha: Optional[list[float]] = None,
                 total: str = "$5,216", total_alpha: float = 1.0, stamp_text: str = "PAST DUE",
                 stamp_progress: float = 1.0, accent=YELLOW, width: int = 780) -> Image.Image:
    lines = lines if lines is not None else parse_invoice_lines(
        "Control planes x14 = $1,022\nWorker nodes x42 = $3,780\nIdle load balancers x6 = $414")
    line_alpha = line_alpha if line_alpha is not None else [1.0] * len(lines)
    fw, header_h = int(width), 92
    row_h = 58
    stamp_h = stamp(stamp_text).height if stamp_text else 0
    fh = header_h + 86 + max(1, len(lines)) * row_h + 6 + (76 if total else 0) + (stamp_h + 6 if stamp_text else 24)
    im = card_sprite(fw, fh, SURFACE, bands=[(0, 0, fw, header_h, accent)])
    draw_text(im, (PAD + fw / 2, PAD + header_h / 2 + 1), header, fit_size(header, "ExtraBold", 36, fw - 80),
              on_color(accent))
    x0, x1 = PAD + 40, PAD + fw - 40
    y = PAD + header_h + 28
    draw_text(im, (x0, y), meta_left, 24, MUTED, "Bold", "lm")
    draw_text(im, (x1, y), meta_right, 24, MUTED, "Bold", "rm")
    dashed_line(im, x0, x1, y + 28)
    y = PAD + header_h + 86
    for line, a in zip(lines, line_alpha):
        def row(layer, line=line, y=y):
            size = 28
            amt_w = text_w(line.amount, size)
            label_size = fit_size(line.label, "Bold", size, (x1 - x0) - amt_w - 140)
            draw_text(layer, (x0, y), line.label, label_size, INK, "Bold", "lm")
            lw = text_w(line.label, label_size, "Bold")
            qx = x0 + lw + 14
            if line.qty:
                draw_text(layer, (qx, y), line.qty, 26, MUTED, "Bold", "lm")
                qx += text_w(line.qty, 26, "Bold")
            dotted_leader(layer, qx + 12, x1 - amt_w - 14, y + 2)
            draw_text(layer, (x1, y), line.amount, size, INK, "ExtraBold", "rm")
        faded(im, a, row)
        y += row_h
    y += 6
    if total:
        def total_row(layer, y=y):
            ImageDraw.Draw(layer).line([(x0, y), (x1, y)], fill=INK, width=4)
            draw_text(layer, (x0, y + 38), "TOTAL", 34, INK, "ExtraBold", "lm")
            draw_text(layer, (x1, y + 38), total, 40, RED, "ExtraBold", "rm")
        faded(im, total_alpha, total_row)
        y += 76
    if stamp_text and stamp_progress > 0:
        st = stamp(stamp_text)
        p = min(1.0, stamp_progress)
        k = 1.8 - 0.8 * (1 - (1 - p) ** 3)  # slams down from 1.8x
        if abs(k - 1.0) > 1e-3:
            st = st.resize((max(1, int(st.width * k)), max(1, int(st.height * k))), Image.Resampling.BICUBIC)
        a = min(1.0, p * 2.0)
        cx, cy = PAD + 36 + stamp(stamp_text).width / 2, y - 10 + stamp_h / 2
        canvas = Image.new("RGBA", im.size, (0, 0, 0, 0))
        paste_center(canvas, st, cx, cy, alpha=a)
        # The stamp may hang off the card a little; grow the sprite instead of clipping it.
        extra = max(0, int(cy + st.height / 2 - im.height + 4))
        if extra:
            grown = Image.new("RGBA", (im.width, im.height + extra), (0, 0, 0, 0))
            grown.alpha_composite(im)
            im = grown
            canvas2 = Image.new("RGBA", im.size, (0, 0, 0, 0))
            canvas2.alpha_composite(canvas)
            canvas = canvas2
        im.alpha_composite(canvas)
    return im


# ---- 5. Before / after ----------------------------------------------------------------------

def before_after_card(title: str = "", before: tuple = ("BEFORE", "3", "nodes"),
                      after: tuple = ("AFTER", "80", "nodes"), divider: float = 0.5, before_alpha: float = 1.0,
                      after_alpha: float = 1.0, accent=RED, width: int = 840) -> Image.Image:
    fw = int(width)
    head_h = 70 if title else 0
    fh = 340 + head_h
    mid_x = fw * max(0.5, min(1.0, divider))
    bands = [(0, head_h, mid_x, fh, GREY_SOFT), (mid_x, head_h, fw, fh, soft(accent, 0.9))]
    if head_h:
        bands.append((0, 0, fw, head_h, INK))
    im = card_sprite(fw, fh, SURFACE, bands=bands)
    if head_h:
        draw_text(im, (PAD + fw / 2, PAD + head_h / 2 + 1), title.upper(),
                  fit_size(title.upper(), "ExtraBold", 30, fw - 80), WHITE)
    d = ImageDraw.Draw(im)
    if mid_x < fw - 8:
        d.line([(PAD + mid_x, PAD + head_h + 18), (PAD + mid_x, PAD + fh - 18)], fill=INK, width=4)
    left_c = PAD + mid_x / 2
    right_w = fw - mid_x
    right_c = PAD + mid_x + right_w / 2

    def side(layer, cx, avail, label, value, unit, col, label_col):
        draw_text(layer, (cx, PAD + head_h + 48), label, 22, label_col)
        draw_text(layer, (cx, PAD + head_h + 168), value, fit_size(value, "ExtraBold", 110, avail - 40), col)
        draw_text(layer, (cx, PAD + head_h + 268), unit, fit_size(unit, "Bold", 32, avail - 40), col if col != INK else MUTED, "Bold")

    faded(im, before_alpha, lambda l: side(l, left_c, mid_x, before[0], before[1], before[2], INK, MUTED))
    if right_w > fw * 0.3:
        faded(im, after_alpha * min(1.0, (right_w - fw * 0.3) / (fw * 0.2)),
              lambda l: side(l, right_c, right_w, after[0], after[1], after[2], accent, accent))
    return im


# ---- 6. Checklist -----------------------------------------------------------------------------

def checklist_card(title: str = "FIXES", items: Optional[list[str]] = None, ticks: Optional[list[float]] = None,
                   accent=GREEN, width: int = 840) -> Image.Image:
    items = items if items is not None else ["Share clusters", "Cap idle nodes", "Autoscale to zero"]
    ticks = ticks if ticks is not None else [0.0] * len(items)
    fw, header_h, gap = int(width), 84, 86
    fh = header_h + 52 + (len(items) - 1) * gap + 70
    im = card_sprite(fw, fh, soft(accent, 0.9), bands=[(0, 0, fw, header_h, accent)])
    draw_text(im, (PAD + fw / 2, PAD + header_h / 2 + 1), title, fit_size(title, "ExtraBold", 36, fw - 80),
              on_color(accent))
    y0 = PAD + header_h + 52
    for i, label in enumerate(items):
        y = y0 + i * gap
        p = ticks[i] if i < len(ticks) else 0.0
        checkbox(im, PAD + 48, y, 52, p > 0, color=accent, pop=p)
        draw_text(im, (PAD + 118, y), label, fit_size(label, "ExtraBold", 36, fw - 160), INK, "ExtraBold", "lm")
    return im


# ---- 7. Series + progress ------------------------------------------------------------------------

def series_sprite(series: str = "Vera the CTO", episode: str = "ep04", chapters: Optional[list[str]] = None,
                  progress: float = 0.45, active: int = 0, accent=YELLOW, bar_width: int = 520) -> Image.Image:
    chapters = chapters if chapters is not None else ["BILL", "FIX"]
    label = "  ·  ".join(p for p in (series, episode) if p)
    size = 28
    pill_h = 58
    pill_w = int(text_w(label, size) + 64)
    pill_im = card_sprite(pill_w, pill_h, accent, radius=pill_h / 2)
    draw_text(pill_im, (PAD + pill_w / 2 - 1, PAD + pill_h / 2), label, size, on_color(accent))

    bar_h, pad = 18, 4
    n = max(1, len(chapters))
    track = Image.new("RGBA", (bar_width + pad * 2, bar_h + pad * 2 + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(track)
    tx0, ty0 = pad, pad + 4
    d.rounded_rectangle([tx0, ty0, tx0 + bar_width, ty0 + bar_h], radius=bar_h / 2, fill=TRACK, outline=INK, width=3)
    inner = 3
    fill_w = max(0, int((bar_width - inner * 2) * max(0.0, min(1.0, progress))))
    if fill_w > 8:
        d.rounded_rectangle([tx0 + inner, ty0 + inner, tx0 + inner + fill_w, ty0 + bar_h - inner],
                            radius=(bar_h - inner * 2) / 2, fill=accent)
    for k in range(1, n):
        x = tx0 + int(bar_width * k / n)
        d.rectangle((x - 2, ty0 - 5, x + 1, ty0 + bar_h + 5), fill=INK)

    lab_s = 20
    if n == 2:
        lw = [text_w(c, lab_s) for c in chapters]
        gap = 14
        row_w = int(lw[0] + gap + track.width + gap + lw[1])
        w = max(pill_im.width, row_w)
        h = pill_im.height + 4 + track.height
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        out.alpha_composite(pill_im, ((w - pill_im.width) // 2, 0))
        row_y = pill_im.height
        row_x = (w - row_w) // 2
        by = row_y + track.height / 2
        draw_text(out, (row_x + lw[0] / 2, by), chapters[0], lab_s, INK if active == 0 else MUTED)
        bx = row_x + int(lw[0]) + gap
        out.alpha_composite(track, (int(bx), row_y))
        draw_text(out, (bx + track.width + gap + lw[1] / 2, by), chapters[1], lab_s, INK if active == 1 else MUTED)
        return out
    w = max(pill_im.width, track.width)
    h = pill_im.height + 4 + track.height + (30 if chapters else 0)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out.alpha_composite(pill_im, ((w - pill_im.width) // 2, 0))
    bx = (w - track.width) // 2
    out.alpha_composite(track, (bx, pill_im.height))
    for k, c in enumerate(chapters):
        cx = bx + tx0 + bar_width * (k + 0.5) / n
        draw_text(out, (cx, pill_im.height + track.height + 14), c, fit_size(c, "ExtraBold", lab_s, bar_width / n - 6),
                  INK if k == active else MUTED)
    return out


# ---- 8. Team chat ----------------------------------------------------------------------------------

@dataclass
class ChatMessage:
    speaker: str
    text: str
    word: str = ""


def parse_chat(text: str) -> list[ChatMessage]:
    """'A: did you see the invoice? @ invoice' (one bubble per line)."""
    out = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        word = ""
        if "@" in line:
            line, word = (part.strip() for part in line.rsplit("@", 1))
        speaker, sep, msg = line.partition(":")
        if not sep:
            speaker, msg = "", line
        out.append(ChatMessage(speaker.strip(), msg.strip(), word))
    return out


def _bubble_layout(text, max_w):
    size = 26
    pad_x, pad_y = 22, 16
    size = fit_size(text, "Bold", size, max_w - pad_x * 2, 18)
    bw = int(text_w(text, size, "Bold") + pad_x * 2)
    bh = int(size + pad_y * 2)
    return size, bw, bh, pad_x


def chat_card(title: str = "Team chat", messages: Optional[list[ChatMessage]] = None,
              shown: Optional[list[float]] = None, accent=YELLOW, width: int = 780) -> Image.Image:
    messages = messages if messages is not None else parse_chat(
        "A: did you see the invoice?\nS: the weekend one?\nA: up 85% vs last month")
    shown = shown if shown is not None else [1.0] * len(messages)
    fw, header_h = int(width), 72
    av = 48
    row_h = av + 22
    fh = header_h + 28 + len(messages) * row_h + 14
    im = card_sprite(fw, fh, SURFACE, bands=[(0, 0, fw, header_h, GREY_SOFT)])
    draw_text(im, (PAD + fw / 2, PAD + header_h / 2 + 1), title, fit_size(title, "ExtraBold", 28, fw - 80))
    speakers: list[str] = []
    y = PAD + header_h + 28
    x = PAD + 28
    for msg, a in zip(messages, shown):
        key = msg.speaker or "?"
        if key not in speakers:
            speakers.append(key)
        color = accent if speakers.index(key) == 0 else GREY_AVATAR

        def bubble(layer, msg=msg, y=y, color=color):
            pill(layer, x, y, av, av, fill=color, radius=av / 2, stroke=3, rim=2)
            draw_text(layer, (x + av / 2, y + av / 2 + 1), (msg.speaker[:1] or "?").upper(), 22, on_color(color))
            size, bw, bh, pad_x = _bubble_layout(msg.text, fw - 56 - av - 16)
            bx, by = int(x + av + 12), int(y + 2)
            pill(layer, bx, by, bw, bh, fill=BUBBLE, radius=22, stroke=3, rim=1)
            draw_text(layer, (bx + pad_x, by + bh / 2), msg.text, size, INK, "Bold", "lm")

        faded(im, a, bubble)
        y += row_h
    return im
