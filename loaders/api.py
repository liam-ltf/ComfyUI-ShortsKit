"""Plain functions behind the editor routes (testable without a server)."""

from __future__ import annotations

from collections import OrderedDict
from pathlib import Path
from typing import Any, Optional

from ..common import sequences as seqs
from ..common.config import ShortsKitConfig, load_config
from ..common.fix_words import fix_words
from ..common.video import BytesLRU, clamp_width, frame_time, probe_cached, still_jpeg, strip_jpeg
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

STILL_CACHE = BytesLRU()


def _video(cfg: ShortsKitConfig, episode: str, sequence: str, take: str):
    _, chosen, video = seqs.resolve(cfg, episode, sequence, take or seqs.LATEST)
    return chosen, video


def sequence_info(cfg: ShortsKitConfig, episode: str, sequence: str, take: str = seqs.LATEST) -> dict:
    chosen, video = _video(cfg, episode, sequence, take)
    info = probe_cached(video)
    return {"take": chosen, "duration": info.duration, "fps": info.fps, "width": info.width,
            "height": info.height, "video": video.name}


def still_for(cfg: ShortsKitConfig, episode: str, sequence: str, take: str = seqs.LATEST,
              seconds: float = 0.0, width: Any = 360) -> Path:
    """Disk-cached JPEG of the frame at `seconds` (snapped to its frame)."""
    _, video = _video(cfg, episode, sequence, take)
    t = frame_time(probe_cached(video), seconds)
    return still_jpeg(video, t, cfg.temp_dir / "shortskit_stills", width=clamp_width(width))


def still_bytes(cfg: ShortsKitConfig, episode: str, sequence: str, take: str = seqs.LATEST,
                seconds: float = 0.0, width: Any = 360) -> tuple[bytes, float]:
    """Frame JPEG bytes from the memory LRU, falling back to the disk cache / ffmpeg."""
    _, video = _video(cfg, episode, sequence, take)
    t = frame_time(probe_cached(video), seconds)
    w = clamp_width(width)
    key = f"{video.resolve()}|{video.stat().st_mtime_ns}|{t:.4f}|{w}"
    data = STILL_CACHE.get(key)
    if data is None:
        data = still_jpeg(video, t, cfg.temp_dir / "shortskit_stills", width=w).read_bytes()
        STILL_CACHE.put(key, data)
    return data, t


def strip_for(cfg: ShortsKitConfig, episode: str, sequence: str, take: str = seqs.LATEST,
              step: Any = 0.5, width: Any = 180) -> tuple[Path, dict]:
    """Low-res sprite sheet of the sequence (one frame every `step` s) and its layout."""
    chosen, video = _video(cfg, episode, sequence, take)
    try:
        step_value = float(step or 0.5)
    except (TypeError, ValueError):
        step_value = 0.5
    path, layout = strip_jpeg(video, probe_cached(video), cfg.temp_dir / "shortskit_stills",
                              step=step_value, width=clamp_width(width, 180))
    layout["take"] = chosen
    return path, layout


# ---- icons preview -------------------------------------------------------------

def anim_spec() -> dict:
    """Animation table shared by the Python render and the JS preview."""
    from ..motion.icons import ANIM_PARAMS, IDLE_ANIMS, IN_ANIMS, OUT_ANIMS

    return {"params": ANIM_PARAMS, "in": IN_ANIMS, "idle": IDLE_ANIMS, "out": OUT_ANIMS}


def icons_preview(timeline: Any, words: Any = None, clip_end: Any = None) -> dict:
    """Resolve a timeline exactly like Animated Icons does (word times, count rows, phases)."""
    import json

    from ..motion.icons import item_to_dict, parse_timeline

    warnings: list[str] = []
    try:
        data = json.loads(timeline) if isinstance(timeline, str) and timeline.strip() else timeline
        if not data:
            data = []
        end = float(clip_end) if clip_end not in (None, "") else None
        items = parse_timeline(data, words_source=words or None, clip_end=end, warnings=warnings)
    except Exception as exc:  # shown in the editor, never raised to the server
        return {"items": [], "warnings": warnings, "error": str(exc)}
    return {"items": [item_to_dict(it) for it in items], "warnings": list(dict.fromkeys(warnings)), "error": ""}


# ---- card thumbnails ---------------------------------------------------------------

_CARD_PNG_CACHE: "OrderedDict[str, bytes]" = OrderedDict()
_CARD_PNG_MAX = 48


def card_png(node_class: str, params: Any) -> bytes:
    """PNG of a card node's final state from its widget values (editor picker / preview)."""
    import io
    import json

    from ..cards.build import FINAL, final_card

    if node_class not in FINAL:
        raise KeyError(f"'{node_class}' is not a card node")
    if isinstance(params, str):
        params = json.loads(params) if params.strip() else {}
    if not isinstance(params, dict):
        raise ValueError("params must be a JSON object")
    key = node_class + "|" + json.dumps(params, sort_keys=True, ensure_ascii=False, default=str)
    hit = _CARD_PNG_CACHE.get(key)
    if hit is not None:
        _CARD_PNG_CACHE.move_to_end(key)
        return hit
    buf = io.BytesIO()
    final_card(node_class, params).save(buf, "PNG")
    data = buf.getvalue()
    _CARD_PNG_CACHE[key] = data
    while len(_CARD_PNG_CACHE) > _CARD_PNG_MAX:
        _CARD_PNG_CACHE.popitem(last=False)
    return data
