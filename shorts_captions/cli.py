"""Command-line interface: build, burn, presets, offsets, preview."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .burn import burn_ass, extract_frame, find_ffmpeg
from .core import words_to_ass
from .presets import DEFAULT_PRESETS_PATH, list_presets, load_preset, preset_summary
from .style import CaptionStyle, apply_overrides
from .words import compute_offsets, parse_words_spec


def _add_style_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--preset", default="Spotlight", help="Caption style preset name.")
    parser.add_argument("--presets-file", type=Path, default=None, help="Override presets JSON.")
    parser.add_argument("--font", dest="font_name", default="", help="Font family override.")
    parser.add_argument("--font-size", type=int, default=0, help="0 = use preset.")
    parser.add_argument("--text-colour", dest="text_colour", default="")
    parser.add_argument("--highlight-colour", dest="highlight_colour", default="")
    parser.add_argument("--outline-colour", dest="outline_colour", default="")
    parser.add_argument("--outline-width", dest="outline", type=float, default=-1)
    parser.add_argument("--shadow", type=float, default=-1)
    parser.add_argument("--box", choices=["from preset", "on", "off"], default="from preset")
    parser.add_argument("--box-colour", dest="box_colour", default="")
    parser.add_argument("--box-opacity", dest="box_opacity", type=float, default=-1)
    parser.add_argument("--box-padding", dest="box_padding", type=float, default=-1)
    parser.add_argument(
        "--uppercase",
        dest="letter_case",
        choices=["from preset", "as_is", "upper", "lower"],
        default="from preset",
    )
    parser.add_argument("--max-words", type=int, default=0, help="Words per line (0 = preset).")
    parser.add_argument(
        "--anchor",
        dest="anchor_pct",
        type=float,
        default=0,
        help="Vertical position as %% of frame height from the top (0 = preset).",
    )
    parser.add_argument(
        "--animation",
        choices=["from preset", "none", "pop", "fade"],
        default="from preset",
    )
    parser.add_argument(
        "--highlight-palette",
        dest="highlight_palette",
        default="",
        help="Comma-separated colours for the active word, e.g. #C6FF00,#FFD400,#FF3B30.",
    )
    parser.add_argument(
        "--palette-cycle",
        dest="palette_cycle",
        choices=["from preset", "word", "group"],
        default="from preset",
        help="Cycle the palette per spoken word or per caption group.",
    )
    parser.add_argument(
        "--keywords",
        default="",
        help="Comma or newline list of words always emphasised (case/punctuation insensitive).",
    )
    parser.add_argument("--keyword-colour", dest="keyword_colour", default="")
    parser.add_argument(
        "--keyword-scale",
        dest="keyword_scale",
        type=int,
        default=-1,
        help="Keyword size in percent (110 = 10%% bigger). -1 = preset.",
    )
    parser.add_argument(
        "--auto-keywords-numbers",
        dest="auto_keywords_numbers",
        choices=["from preset", "on", "off"],
        default="from preset",
        help="Also emphasise numbers, currency and percentages.",
    )


def _style_from_args(args: argparse.Namespace) -> CaptionStyle:
    presets_file = getattr(args, "presets_file", None)
    base = load_preset(args.preset, presets_file)
    return apply_overrides(
        base,
        font_name=args.font_name,
        font_size=args.font_size,
        text_colour=args.text_colour,
        highlight_colour=args.highlight_colour,
        outline_colour=args.outline_colour,
        outline=args.outline,
        shadow=args.shadow,
        box=args.box,
        box_colour=args.box_colour,
        box_opacity=args.box_opacity,
        box_padding=args.box_padding,
        letter_case=args.letter_case,
        max_words=args.max_words,
        anchor_pct=args.anchor_pct,
        animation=args.animation,
        highlight_palette=args.highlight_palette,
        palette_cycle=args.palette_cycle,
        keywords=args.keywords,
        keyword_colour=args.keyword_colour,
        keyword_scale=args.keyword_scale,
        auto_keywords_numbers=args.auto_keywords_numbers,
    )


def _cmd_build(args: argparse.Namespace) -> int:
    spec = " ".join(args.words)
    if not parse_words_spec(spec):
        raise SystemExit("No words files given. Use --words path.json:offset ...")
    style = _style_from_args(args)
    path = words_to_ass(spec, args.out, style)
    print(f"wrote {path}")
    return 0


def _cmd_burn(args: argparse.Namespace) -> int:
    find_ffmpeg(args.ffmpeg)
    path = burn_ass(
        args.video,
        args.ass,
        args.out,
        ffmpeg=args.ffmpeg,
        crf=args.crf,
        fontsdir=args.fontsdir,
    )
    print(f"wrote {path}")
    return 0


def _cmd_presets(args: argparse.Namespace) -> int:
    names = list_presets(args.presets_file)
    for name in names:
        print(preset_summary(name, args.presets_file))
    return 0


def _cmd_offsets(args: argparse.Namespace) -> int:
    durations = [float(part) for part in args.durations.replace(",", " ").split() if part]
    offsets = compute_offsets(durations, crossfade=args.crossfade)
    for i, (dur, off) in enumerate(zip(durations, offsets), start=1):
        print(f"{i}: duration={dur:.3f}s  offset={off:.3f}s")
    total = offsets[-1] + durations[-1] if durations else 0.0
    print(f"timeline={total:.3f}s  crossfade={args.crossfade:.3f}s")
    return 0


def _cmd_preview(args: argparse.Namespace) -> int:
    from .preview import render_preset_sheet, render_word_sheet

    if args.all_presets:
        path = render_preset_sheet(
            video=args.video,
            words=args.words,
            out=args.out,
            time_s=args.time,
            presets_file=args.presets_file,
            ffmpeg=args.ffmpeg,
        )
    else:
        style = _style_from_args(args)
        path = render_word_sheet(
            video=args.video,
            words=args.words,
            out=args.out,
            times=args.times or [args.time],
            style=style,
            ffmpeg=args.ffmpeg,
        )
    print(f"wrote {path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m shorts_captions",
        description="Build TikTok-style word-highlight captions (ASS) from word-timed JSON and burn them with ffmpeg.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="Convert words.json files to a styled .ass file.")
    build.add_argument(
        "--words",
        nargs="+",
        required=True,
        help="One or more path:offset tokens, e.g. a.json:0.0 b.json:3.48",
    )
    build.add_argument("--out", required=True, type=Path, help="Output .ass path.")
    _add_style_args(build)
    build.set_defaults(func=_cmd_build)

    burn = sub.add_parser("burn", help="Burn an .ass file onto a video (ffmpeg).")
    burn.add_argument("--video", required=True, type=Path)
    burn.add_argument("--ass", required=True, type=Path)
    burn.add_argument("--out", required=True, type=Path)
    burn.add_argument("--ffmpeg", default=None, help="ffmpeg binary or full path.")
    burn.add_argument("--crf", type=int, default=18)
    burn.add_argument("--fontsdir", type=Path, default=None)
    burn.set_defaults(func=_cmd_burn)

    presets = sub.add_parser("presets", help="List available caption style presets.")
    presets.add_argument("--presets-file", type=Path, default=None)
    presets.set_defaults(func=_cmd_presets)

    offsets = sub.add_parser(
        "offsets",
        help="Compute per-sequence start times for a concatenated timeline.",
    )
    offsets.add_argument("--durations", required=True, help="Comma or space separated seconds.")
    offsets.add_argument("--crossfade", type=float, default=0.0, help="Overlap in seconds (e.g. 0.2).")
    offsets.set_defaults(func=_cmd_offsets)

    preview = sub.add_parser("preview", help="Render a contact sheet of caption frames.")
    preview.add_argument("--video", required=True, type=Path, help="Source video (or a still image).")
    preview.add_argument("--words", required=True, help="A words.json path[:offset].")
    preview.add_argument("--out", required=True, type=Path)
    preview.add_argument("--time", type=float, default=2.35, help="Timestamp (seconds) for preset sheets.")
    preview.add_argument(
        "--times",
        type=float,
        nargs="*",
        default=None,
        help="One or more timestamps for a single-style word sheet.",
    )
    preview.add_argument("--all-presets", action="store_true", help="One cell per caption preset.")
    preview.add_argument("--ffmpeg", default=None)
    _add_style_args(preview)
    preview.set_defaults(func=_cmd_preview)

    # Default presets path is documented, not required as an arg on every command.
    parser.epilog = f"Default presets file: {DEFAULT_PRESETS_PATH}"
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (FileNotFoundError, ValueError, KeyError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
