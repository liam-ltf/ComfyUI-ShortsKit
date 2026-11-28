"""Bundled open-licence fonts (SIL OFL 1.1), shared by the editor and the motion nodes."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

# <pack>/web/fonts: served to the browser by ComfyUI (WEB_DIRECTORY) and read by Pillow.
FONT_DIR = Path(__file__).resolve().parent.parent / "web" / "fonts"

# Display name -> bundled file.
BUNDLED_FONTS = {
    "Archivo Black": "ArchivoBlack-Regular.ttf",
    "Montserrat Bold": "Montserrat-Bold.ttf",
    "Poppins ExtraBold": "Poppins-ExtraBold.ttf",
    "Poppins Bold": "Poppins-Bold.ttf",
}

# Files the visual editor may fetch through /shorts_captions/fonts/{name}.
BROWSER_FONT_FILES = frozenset({"ArchivoBlack-Regular.ttf", "Montserrat-Bold.ttf"})


def bundled_font_path(name_or_file: str) -> Path:
    """Path of a bundled font by display name or file name (may not exist for unknown names)."""
    return FONT_DIR / BUNDLED_FONTS.get(name_or_file, name_or_file)


def browser_font_path(file_name: str) -> Optional[Path]:
    """Allow-listed bundled font file for the browser, or None (blocks path traversal)."""
    raw = (file_name or "").strip()
    if not raw or "/" in raw or "\\" in raw or raw != Path(raw).name:
        return None
    if raw not in BROWSER_FONT_FILES:
        return None
    path = FONT_DIR / raw
    return path if path.is_file() else None
