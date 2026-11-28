"""Build a styled ASS document from one or more word-timed JSON files."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

from .style import CaptionStyle, hex_to_ass, is_keyword, palette_colour
from .words import Word, apply_offsets, group_words, load_words, merge_tokens, parse_words_spec

STYLE_NAME = "Caption"


def ass_time(seconds: float) -> str:
    """Format seconds as H:MM:SS.cc (centiseconds), ASS's Dialogue clock."""
    if seconds < 0:
        seconds = 0.0
    total_cs = int(round(float(seconds) * 100.0))
    hours, rem = divmod(total_cs, 3600 * 100)
    minutes, rem = divmod(rem, 60 * 100)
    secs, cs = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"


def escape_ass_text(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace("{", "\\{")
        .replace("}", "\\}")
        .replace("\n", r"\N")
    )


def _override(tags: str) -> str:
    return "{" + tags + "}" if tags else ""


def _style_section(style: CaptionStyle) -> list[str]:
    primary = hex_to_ass(style.text_colour)
    # Secondary is the "not yet sung" colour for \\k karaoke.
    if style.highlight_mode == "karaoke":
        primary = hex_to_ass(style.highlight_colour)
        secondary = hex_to_ass(style.text_colour)
    else:
        secondary = hex_to_ass(style.text_colour)

    if style.box:
        border_style = 3
        outline = max(1.0, float(style.box_padding))
        outline_colour = hex_to_ass(style.box_colour, opacity=style.box_opacity)
        shadow = 0.0
        back_colour = hex_to_ass(style.box_colour, opacity=style.box_opacity)
    else:
        border_style = 1
        outline = float(style.outline)
        outline_colour = hex_to_ass(style.outline_colour)
        shadow = float(style.shadow)
        back_colour = hex_to_ass(style.shadow_colour)

    bold = -1 if style.bold else 0
    italic = -1 if style.italic else 0
    margin_v = style.resolved_margin_v()
    row = (
        f"Style: {STYLE_NAME},{style.font_name},{int(style.font_size)},"
        f"{primary},{secondary},{outline_colour},{back_colour},"
        f"{bold},{italic},0,0,100,100,{style.spacing:.1f},0,"
        f"{border_style},{outline:.1f},{shadow:.1f},{int(style.alignment)},"
        f"{int(style.margin_l)},{int(style.margin_r)},{margin_v},1"
    )
    return [
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        row,
    ]


def _header(style: CaptionStyle) -> list[str]:
    return [
        "[Script Info]",
        "Title: ShortsCaptions",
        "ScriptType: v4.00+",
        f"PlayResX: {int(style.play_res_x)}",
        f"PlayResY: {int(style.play_res_y)}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "YCbCr Matrix: TV.709",
        "",
    ]


def _display_text(word: Word, style: CaptionStyle) -> str:
    return escape_ass_text(style.apply_case(word.text))


def _highlight_open(
    style: CaptionStyle,
    *,
    colour: str,
    is_first_event: bool,
    keyword: bool = False,
) -> str:
    tags = f"\\c{hex_to_ass(colour)}"
    if style.animation == "pop":
        scale = int(style.pop_scale)
        tags += f"\\t(0,100,\\fscx{scale}\\fscy{scale})"
    elif keyword:
        extra = int(style.keyword_scale or 0)
        if extra and extra != 100:
            tags += f"\\fscx{extra}\\fscy{extra}"
    elif style.animation == "fade" and not is_first_event:
        # Fade is applied on the line (first event); current word just colours.
        pass
    return tags


def _keyword_open(style: CaptionStyle) -> str:
    colour = style.keyword_colour or "#FF3B30"
    tags = f"\\c{hex_to_ass(colour)}"
    extra = int(style.keyword_scale or 0)
    if extra and extra != 100:
        tags += f"\\fscx{extra}\\fscy{extra}"
    return tags


def _highlight_close() -> str:
    # \\r resets to the named style (drops colour, scale, and karaoke tags).
    return r"\r"


def _pos_tags(style: CaptionStyle) -> str:
    """Emit \\pos when the line is not horizontally centred (pos_x_pct != 50)."""
    if abs(float(style.pos_x_pct) - 50.0) < 1e-6:
        return ""
    x, y = style.alignment_point()
    return f"\\pos({x},{y})"


def caption_line_at(
    words: Sequence[Word],
    style: CaptionStyle | None = None,
    at_time: float | None = None,
) -> tuple[str, float, float]:
    """Return (display_text, start, end) of the group at at_time, or the first group.

    If no group covers at_time, the first caption line is used.
    """
    style = style or CaptionStyle()
    groups = group_words(
        list(words),
        min_words=style.min_words,
        max_words=style.max_words,
        max_chars=style.max_chars,
        pause_gap=style.pause_gap,
    )
    if not groups:
        return ("SAMPLE CAPTION", 0.0, 0.0)
    chosen = groups[0]
    if at_time is not None:
        t = float(at_time)
        found = False
        for i, group in enumerate(groups):
            start = float(group[0].start)
            end_last = float(group[-1].end) + max(0.0, float(style.hold_last))
            if i + 1 < len(groups):
                end_last = min(end_last, float(groups[i + 1][0].start))
            if start <= t < end_last or (abs(t - start) < 1e-9):
                chosen = group
                found = True
                break
        if not found:
            chosen = groups[0]
    text = " ".join(style.apply_case(w.text) for w in chosen)
    start = float(chosen[0].start)
    end = float(chosen[-1].end) + max(0.0, float(style.hold_last))
    return (text, start, end)


def _line_prefix(style: CaptionStyle, *, new_group: bool) -> str:
    tags = _pos_tags(style)
    if (
        new_group
        and style.animation == "pop"
        and style.reveal_mode == "group"
        and not style.inactive_colour
    ):
        tags += r"\fscx85\fscy85\t(0,120,\fscx100\fscy100)"
    if new_group and style.animation == "fade":
        fade = max(0, int(style.fade_ms))
        tags += f"\\fad({fade},0)"
    if style.blur and not style.glow:
        tags += f"\\blur{style.blur:.1f}"
    return tags


def _assemble_group_text(
    group: Sequence[Word],
    style: CaptionStyle,
    *,
    current_index: int | None,
    spoken_through: int | None,
    new_group: bool,
    group_index: int = 0,
    word_offset: int = 0,
) -> str:
    """Build override-tagged text for one visible caption line.

    current_index: which word in the group is highlighted (or None).
    spoken_through: last index to include when reveal_mode is 'word'.
    word_offset / group_index: used to cycle highlight_palette.
    """
    parts: list[str] = []
    prefix = _line_prefix(style, new_group=new_group)
    if prefix:
        parts.append(_override(prefix))

    last_visible = len(group) - 1
    if style.reveal_mode == "word" and spoken_through is not None:
        last_visible = spoken_through

    for i, word in enumerate(group):
        if i > last_visible:
            break
        body = _display_text(word, style)
        if i > 0:
            parts.append(" ")
        active = (
            current_index is not None
            and i == current_index
            and style.highlight_mode == "current"
        )
        keyword = is_keyword(word.text, style)
        if active:
            colour = palette_colour(
                style, word_index=word_offset + i, group_index=group_index
            )
            parts.append(
                _override(
                    _highlight_open(
                        style,
                        colour=colour,
                        is_first_event=new_group and i == 0,
                        keyword=keyword,
                    )
                )
            )
            parts.append(body)
            parts.append(_override(_highlight_close()))
        elif keyword:
            parts.append(_override(_keyword_open(style)))
            parts.append(body)
            parts.append(_override(_highlight_close()))
        elif style.inactive_colour:
            parts.append(_override(f"\\c{hex_to_ass(style.inactive_colour)}"))
            parts.append(body)
            parts.append(_override(_highlight_close()))
        else:
            parts.append(body)
    return "".join(parts)


def _karaoke_text(group: Sequence[Word], style: CaptionStyle, *, new_group: bool) -> str:
    parts: list[str] = []
    prefix = _line_prefix(style, new_group=new_group)
    if prefix:
        parts.append(_override(prefix))
    for i, word in enumerate(group):
        # \\k duration is in centiseconds and is the length of this syllable.
        cs = max(0, int(round(word.duration * 100.0)))
        if i > 0:
            # Include the inter-word gap in the previous syllable so the
            # highlight does not jump early.
            pass
        if i + 1 < len(group):
            gap = max(0.0, group[i + 1].start - word.end)
            cs += int(round(gap * 100.0))
        parts.append(_override(f"\\k{cs}"))
        parts.append(_display_text(word, style))
        if i + 1 < len(group):
            parts.append(" ")
    return "".join(parts)


def _dialogue(start: float, end: float, text: str, *, layer: int = 0) -> str:
    if end <= start:
        end = start + 0.04
    return (
        f"Dialogue: {layer},{ass_time(start)},{ass_time(end)},{STYLE_NAME},,0,0,0,,{text}"
    )


def _glow_wrap(text: str, style: CaptionStyle) -> str:
    colour = hex_to_ass(style.glow_colour)
    radius = max(1.0, float(style.glow_radius))
    # A wide, blurred outline in the glow colour sitting behind the sharp text.
    tags = f"\\blur{radius:.1f}\\bord{radius + 2:.1f}\\c{colour}\\3c{colour}\\shad0"
    return _override(tags) + text


def _event_windows(
    group: Sequence[Word],
    end_last: float,
    *,
    min_display: float = 0.10,
) -> list[tuple[float, float]]:
    """Start/end times for each word event, without overlapping the next group.

    Very short Whisper tokens (e.g. "Search" lasting 0.04 s) borrow time from
    the following word when that word is long enough.
    """
    starts = [float(w.start) for w in group]
    ends: list[float] = []
    for i, word in enumerate(group):
        if i + 1 < len(group):
            ends.append(float(group[i + 1].start))
        else:
            ends.append(float(end_last))
    min_display = max(0.0, float(min_display))
    for i in range(len(group) - 1):
        if ends[i] - starts[i] >= min_display:
            continue
        target = starts[i] + min_display
        # Leave a little time for the next word when possible.
        latest = ends[i + 1] - 0.06
        new_end = min(target, max(ends[i], latest))
        if new_end > ends[i]:
            ends[i] = new_end
            starts[i + 1] = max(starts[i + 1], new_end)
    if ends[-1] < starts[-1]:
        ends[-1] = starts[-1] + max(min_display, 0.04)
    elif ends[-1] - starts[-1] < min_display:
        ends[-1] = starts[-1] + min_display
    return list(zip(starts, ends))


def _events_for_group(
    group: Sequence[Word],
    style: CaptionStyle,
    *,
    next_group_start: float | None = None,
    group_index: int = 0,
    word_offset: int = 0,
) -> list[str]:
    if not group:
        return []
    start0 = group[0].start
    end_last = group[-1].end + max(0.0, float(style.hold_last))
    if next_group_start is not None:
        end_last = min(end_last, float(next_group_start))
    lines: list[str] = []

    def emit(start: float, end: float, text: str) -> None:
        if style.glow and not style.box:
            lines.append(_dialogue(start, end, _glow_wrap(text, style), layer=0))
            lines.append(_dialogue(start, end, text, layer=1))
        else:
            lines.append(_dialogue(start, end, text, layer=0))

    if style.highlight_mode == "karaoke":
        emit(start0, end_last, _karaoke_text(group, style, new_group=True))
        return lines

    if style.highlight_mode == "none" and style.reveal_mode != "word":
        emit(
            start0,
            end_last,
            _assemble_group_text(
                group,
                style,
                current_index=None,
                spoken_through=None,
                new_group=True,
                group_index=group_index,
                word_offset=word_offset,
            ),
        )
        return lines

    for i, (start, end) in enumerate(_event_windows(group, end_last)):
        new_group = i == 0
        text = _assemble_group_text(
            group,
            style,
            current_index=i if style.highlight_mode == "current" else None,
            spoken_through=i,
            new_group=new_group,
            group_index=group_index,
            word_offset=word_offset,
        )
        emit(start, end, text)
    return lines


def collect_words(
    sources: Sequence[tuple[str | Path, float]] | Sequence[Word],
    *,
    offset: float = 0.0,
) -> list[Word]:
    """Load, merge, and shift words from path/offset pairs, or accept a ready list."""
    if not sources:
        return []
    first = sources[0]
    if isinstance(first, Word):
        words = merge_tokens(list(sources))  # type: ignore[arg-type]
        return apply_offsets(words, offset) if offset else words

    collected: list[Word] = []
    for item in sources:
        path, item_offset = item  # type: ignore[misc]
        loaded = merge_tokens(load_words(path))
        collected.extend(apply_offsets(loaded, float(item_offset) + offset))
    collected.sort(key=lambda w: (w.start, w.end))
    return collected


def words_to_events(words: Sequence[Word], style: CaptionStyle | None = None) -> list[str]:
    style = style or CaptionStyle()
    groups = group_words(
        list(words),
        min_words=style.min_words,
        max_words=style.max_words,
        max_chars=style.max_chars,
        pause_gap=style.pause_gap,
    )
    events = [
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    word_offset = 0
    for i, group in enumerate(groups):
        nxt = groups[i + 1][0].start if i + 1 < len(groups) else None
        events.extend(
            _events_for_group(
                group,
                style,
                next_group_start=nxt,
                group_index=i,
                word_offset=word_offset,
            )
        )
        word_offset += len(group)
    return events


def build_ass(
    sources: Sequence[tuple[str | Path, float]] | Sequence[Word],
    style: CaptionStyle | None = None,
    *,
    offset: float = 0.0,
) -> str:
    """Return a complete .ass document as a string."""
    style = style or CaptionStyle()
    words = collect_words(sources, offset=offset)
    lines = _header(style) + _style_section(style) + [""] + words_to_events(words, style) + [""]
    return "\n".join(lines)


def words_to_ass(
    sources: str | Sequence[tuple[str | Path, float]] | Sequence[Word],
    out: str | Path,
    style: CaptionStyle | None = None,
    *,
    offset: float = 0.0,
) -> Path:
    """Build an ASS file from a words_spec string or a list of (path, offset)."""
    style = style or CaptionStyle()
    if isinstance(sources, str):
        pairs = parse_words_spec(sources)
        payload: Sequence[tuple[str | Path, float]] | Sequence[Word] = pairs
    else:
        payload = sources
    text = build_ass(payload, style, offset=offset)
    path = Path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
