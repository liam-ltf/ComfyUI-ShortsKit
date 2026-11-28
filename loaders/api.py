"""Plain functions behind the editor routes (testable without a server)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from ..common import sequences as seqs
from ..common.config import ShortsKitConfig, load_config
from ..common.fix_words import fix_words
from ..common.video import still_jpeg
from ..common.words_type import load_words_file, shift_words, transcript

ICON_EXTENSIONS = (".png", ".webp", ".jpg", ".jpeg")
AUTO_ICON_DIR = "auto"


def config() -> ShortsKitConfig:
    return load_config()


# ---- icons -----------------------------------------------------------------

def icon_dirs(cfg: ShortsKitConfig) -> list[Path]:
    out: list[Path] = []
    for d in cfg.icon_dirs:
        if d.is_dir() and d not in out:
            out.append(d)
    return out


def icon_dir_choices(cfg: ShortsKitConfig) -> list[str]:
    return [AUTO_ICON_DIR] + [str(d) for d in icon_dirs(cfg)]


def _dirs_for(cfg: ShortsKitConfig, value: str) -> list[Path]:
    value = (value or "").strip()
    allowed = icon_dirs(cfg)
    if value in ("", AUTO_ICON_DIR):
        return allowed
    for d in allowed:
        if str(d) == value:
            return [d]
    return []


def icons_in(folder: Path) -> list[str]:
    try:
        return sorted((p.name for p in folder.iterdir()
                       if p.is_file() and p.suffix.lower() in ICON_EXTENSIONS),
                      key=str.lower)
    except OSError:
        return []


def icon_listing(cfg: ShortsKitConfig, dir_value: str = AUTO_ICON_DIR) -> dict[str, Any]:
    folders = _dirs_for(cfg, dir_value)
    icons: list[dict] = []
    seen: set[str] = set()
    for folder in folders:
        for name in icons_in(folder):
            stem = Path(name).stem
            if stem in seen:
                continue
            seen.add(stem)
            icons.append({"name": stem, "file": name, "dir": str(folder)})
    note = ""
    if dir_value not in ("", AUTO_ICON_DIR) and not folders:
        note = ("This folder is not in icon_dirs, so the editor cannot list it. "
                "Add it to icon_dirs in shortskit.config.json (rendering still works).")
    return {"dirs": icon_dir_choices(cfg), "icons": icons, "note": note}


def icon_file(cfg: ShortsKitConfig, dir_value: str, file_name: str) -> Optional[Path]:
    """An icon file, only when it is listed in an allowed folder (no path traversal)."""
    name = Path(str(file_name or "")).name
    if not name or name != str(file_name or ""):
        return None
    for folder in _dirs_for(cfg, dir_value or AUTO_ICON_DIR):
        if name in icons_in(folder):
            return folder / name
    return None


# ---- words -----------------------------------------------------------------

def _words_for(cfg: ShortsKitConfig, episode: str = "", sequence: str = "", file_id: str = "",
               words_choice: str = seqs.AUTO) -> Optional[dict]:
    if file_id:
        path = seqs.resolve_words_file(cfg, file_id)
        return load_words_file(path)
    if episode and sequence:
        if words_choice == seqs.NONE:
            return None
        if words_choice and words_choice not in (seqs.AUTO, ""):
            return load_words_file(seqs.resolve_words_file(cfg, words_choice))
        path = seqs.words_path(cfg, episode, sequence)
        if path.is_file():
            return load_words_file(path)
    return None


def words_payload(cfg: ShortsKitConfig, *, episode: str = "", sequence: str = "", file_id: str = "",
                  words_choice: str = seqs.AUTO, fixes: str = "", offset: float = 0.0) -> dict[str, Any]:
    """Words for the editors, with any Fix Words rules applied, like the nodes do."""
    try:
        value = _words_for(cfg, episode, sequence, file_id, words_choice)
    except ValueError as exc:
        return {"words": [], "transcript": "", "changes": [], "unmatched": [], "source": "", "error": str(exc)}
    if value is None:
        where = f"{episode}/{sequence}" if episode else file_id or "?"
        return {"words": [], "transcript": "", "changes": [], "unmatched": [], "source": "",
                "error": f"No words file for {where}."}
    changes: list[str] = []
    unmatched: list[str] = []
    words = value["words"]
    if (fixes or "").strip():
        try:
            words, changes, unmatched = fix_words(words, fixes)
        except ValueError as exc:
            return {"words": value["words"], "transcript": transcript(value), "changes": [],
                    "unmatched": [], "source": value["source"], "error": str(exc)}
    shifted = shift_words({"words": words}, float(offset or 0.0))
    return {"words": shifted["words"], "transcript": transcript(shifted), "changes": changes,
            "unmatched": unmatched, "source": value["source"], "error": ""}


# ---- stills ----------------------------------------------------------------

def still_for(cfg: ShortsKitConfig, episode: str, sequence: str, take: str = seqs.LATEST,
              seconds: float = 0.0) -> Path:
    _, _, video = seqs.resolve(cfg, episode, sequence, take or seqs.LATEST)
    return still_jpeg(video, float(seconds or 0.0), cfg.temp_dir / "shortskit_stills")
