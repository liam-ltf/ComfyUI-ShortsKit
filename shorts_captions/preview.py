"""Contact-sheet helpers used by `python -m shorts_captions preview`."""

from __future__ import annotations

import tempfile
from pathlib import Path

from .burn import extract_frame
from .core import words_to_ass
from .presets import list_presets, load_preset
from .style import CaptionStyle

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError as exc:  # pragma: no cover - optional for tests that don't render
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]
    ImageFont = None  # type: ignore[assignment]
    _PIL_ERROR = exc
else:
    _PIL_ERROR = None


def _require_pil() -> None:
    if Image is None:
        raise RuntimeError(
            "Pillow is required for contact sheets. Install it with: pip install pillow"
        ) from _PIL_ERROR


def _label_font(size: int):
    candidates = [
        "/usr/share/fonts/truetype/sand-box/google/Montserrat/Montserrat-VariableFont_wght.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _fit_cell(im: Image.Image, cell_w: int, cell_h: int) -> Image.Image:
    src = im.convert("RGB")
    # Cover the cell, crop centre (source is 9:16, cell is also 9:16).
    scale = max(cell_w / src.width, cell_h / src.height)
    new_w = max(1, int(round(src.width * scale)))
    new_h = max(1, int(round(src.height * scale)))
    resized = src.resize((new_w, new_h), Image.Resampling.LANCZOS)
    left = max(0, (new_w - cell_w) // 2)
    top = max(0, (new_h - cell_h) // 2)
    return resized.crop((left, top, left + cell_w, top + cell_h))


def _draw_label(cell: Image.Image, text: str, bar_h: int = 52) -> Image.Image:
    draw = ImageDraw.Draw(cell, "RGBA")
    draw.rectangle((0, 0, cell.width, bar_h), fill=(0, 0, 0, 175))
    font = _label_font(22)
    # Shrink the label if it is wider than the cell.
    label = text
    while font.getlength(label) > cell.width - 16 and len(label) > 4:
        label = label[:-2] + "…"
        if label.endswith("……"):
            label = label[:-1]
    draw.text((8, (bar_h - 22) // 2), label, font=font, fill=(255, 255, 255, 255))
    return cell


def render_preset_sheet(
    video: str | Path,
    words: str,
    out: str | Path,
    *,
    time_s: float = 2.35,
    presets_file: str | Path | None = None,
    ffmpeg: str | None = None,
    cols: int = 4,
) -> Path:
    """Render every preset onto the same video frame and tile them."""
    _require_pil()
    names = list_presets(presets_file)
    if not names:
        raise ValueError("No presets to render")

    cols = max(1, min(int(cols), len(names)))
    rows = (len(names) + cols - 1) // cols
    cell_w, cell_h = 270, 480
    pad = 8
    title_h = 56
    width = cols * cell_w + (cols + 1) * pad
    height = title_h + rows * cell_h + (rows + 1) * pad
    canvas = Image.new("RGB", (width, height), (18, 18, 20))
    draw = ImageDraw.Draw(canvas)
    title_font = _label_font(28)
    draw.text((pad, 14), "Caption style presets", font=title_font, fill=(255, 255, 255))

    with tempfile.TemporaryDirectory(prefix="ass-presets-") as tmp:
        tmp_path = Path(tmp)
        for index, name in enumerate(names):
            style = load_preset(name, presets_file)
            ass_path = tmp_path / f"{index:02d}.ass"
            frame_path = tmp_path / f"{index:02d}.png"
            words_to_ass(words, ass_path, style)
            extract_frame(video, time_s, frame_path, ass=ass_path, ffmpeg=ffmpeg)
            with Image.open(frame_path) as frame:
                cell = _fit_cell(frame, cell_w, cell_h)
            _draw_label(cell, name)
            r, c = divmod(index, cols)
            x = pad + c * (cell_w + pad)
            y = title_h + pad + r * (cell_h + pad)
            canvas.paste(cell, (x, y))

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, "PNG")
    return out


def render_word_sheet(
    video: str | Path,
    words: str,
    out: str | Path,
    *,
    times: list[float],
    style: CaptionStyle | None = None,
    ffmpeg: str | None = None,
) -> Path:
    """Render a few timestamps of one style as a horizontal (or wrapped) sheet."""
    _require_pil()
    times = [float(t) for t in times]
    if not times:
        raise ValueError("No timestamps given")
    cols = min(len(times), 4)
    rows = (len(times) + cols - 1) // cols
    cell_w, cell_h = 360, 640
    pad = 8
    width = cols * cell_w + (cols + 1) * pad
    height = rows * cell_h + (rows + 1) * pad
    canvas = Image.new("RGB", (width, height), (18, 18, 20))

    style = style or CaptionStyle()
    with tempfile.TemporaryDirectory(prefix="ass-words-") as tmp:
        tmp_path = Path(tmp)
        ass_path = tmp_path / "style.ass"
        words_to_ass(words, ass_path, style)
        for index, time_s in enumerate(times):
            frame_path = tmp_path / f"{index:02d}.png"
            extract_frame(video, time_s, frame_path, ass=ass_path, ffmpeg=ffmpeg)
            with Image.open(frame_path) as frame:
                cell = _fit_cell(frame, cell_w, cell_h)
            _draw_label(cell, f"{time_s:.2f}s")
            r, c = divmod(index, cols)
            x = pad + c * (cell_w + pad)
            y = pad + r * (cell_h + pad)
            canvas.paste(cell, (x, y))

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, "PNG")
    return out
