"""Discover rendered sequences and their words files.

Layout (roots come from common.config)::

    <sequences_root>/<episode>/<sequence>_<take>_.mp4     e.g. ep04/s03_00001_.mp4
    <words_root>/<episode>/<words_subdir>/<sequence><words_suffix>
                                                         e.g. ep04/words/s03.words.json

The take is the trailing number ComfyUI adds when saving; the highest take is the
latest. Files without a take number are a single take called "".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .config import ShortsKitConfig

LATEST = "latest"
AUTO = "auto"
NONE = "none"

_TAKE = re.compile(r"^(?P<seq>.+?)_(?P<take>\d+)_?$")


@dataclass
class Sequence:
    episode: str
    name: str
    takes: dict[str, Path] = field(default_factory=dict)
    words: Optional[Path] = None

    def ordered_takes(self) -> list[str]:
        return sorted(self.takes, key=lambda t: (int(t) if t.isdigit() else -1, t))

    def latest(self) -> str:
        return self.ordered_takes()[-1]


def split_take(stem: str) -> tuple[str, str]:
    m = _TAKE.match(stem)
    if m:
        return m.group("seq"), m.group("take")
    return stem, ""


def _sorted_dirs(root: Path) -> list[Path]:
    try:
        return sorted((p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")),
                      key=lambda p: p.name.lower())
    except OSError:
        return []


def words_path(cfg: ShortsKitConfig, episode: str, sequence: str) -> Path:
    base = cfg.words_root / episode
    if cfg.words_subdir:
        base = base / cfg.words_subdir
    return base / f"{sequence}{cfg.words_suffix}"


def discover(cfg: ShortsKitConfig) -> dict[str, dict[str, Sequence]]:
    """{episode: {sequence: Sequence}} for every video under the sequences root."""
    found: dict[str, dict[str, Sequence]] = {}
    for ep_dir in _sorted_dirs(cfg.sequences_root):
        seqs: dict[str, Sequence] = {}
        try:
            files = sorted(ep_dir.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for f in files:
            if not f.is_file() or f.suffix.lower() not in cfg.video_extensions:
                continue
            name, take = split_take(f.stem)
            seq = seqs.setdefault(name, Sequence(episode=ep_dir.name, name=name))
            seq.takes[take] = f
        for name, seq in seqs.items():
            wp = words_path(cfg, ep_dir.name, name)
            seq.words = wp if wp.is_file() else None
        if seqs:
            found[ep_dir.name] = dict(sorted(seqs.items(), key=lambda kv: _seq_key(kv[0])))
    return found


def _seq_key(name: str):
    m = re.match(r"^([a-zA-Z]*)(\d+)$", name)
    return (0, m.group(1), int(m.group(2)), name) if m else (1, name, 0, name)


def episodes(cfg: ShortsKitConfig) -> list[str]:
    return list(discover(cfg))


def all_sequence_names(found: dict[str, dict[str, Sequence]]) -> list[str]:
    names: list[str] = []
    for seqs in found.values():
        for name in seqs:
            if name not in names:
                names.append(name)
    return sorted(names, key=_seq_key)


def all_takes(found: dict[str, dict[str, Sequence]]) -> list[str]:
    takes: set[str] = set()
    for seqs in found.values():
        for seq in seqs.values():
            takes.update(t for t in seq.takes if t)
    return sorted(takes, key=lambda t: (int(t) if t.isdigit() else -1, t))


def resolve(cfg: ShortsKitConfig, episode: str, sequence: str, take: str = LATEST,
            found: Optional[dict] = None) -> tuple[Sequence, str, Path]:
    """(sequence, take, video path) or a ValueError that lists what exists."""
    found = discover(cfg) if found is None else found
    if not found:
        raise ValueError(f"No sequences found under {cfg.sequences_root}. "
                         "Render one there, or set sequences_root in shortskit.config.json.")
    if episode not in found:
        raise ValueError(f"Episode '{episode}' not found under {cfg.sequences_root}. "
                         f"Available: {', '.join(found)}")
    seqs = found[episode]
    if sequence not in seqs:
        raise ValueError(f"Sequence '{sequence}' not found in {episode}. Available: {', '.join(seqs)}")
    seq = seqs[sequence]
    chosen = seq.latest() if take in ("", LATEST, None) else str(take)
    if chosen not in seq.takes:
        raise ValueError(f"Take '{take}' not found for {episode}/{sequence}. "
                         f"Available: {', '.join(seq.ordered_takes())}")
    return seq, chosen, seq.takes[chosen]


def catalog(cfg: ShortsKitConfig) -> dict:
    """JSON-friendly listing for the editor and the dropdown refresh."""
    found = discover(cfg)
    out = {"config": cfg.as_dict(), "episodes": {}}
    for ep, seqs in found.items():
        out["episodes"][ep] = {
            name: {
                "takes": seq.ordered_takes(),
                "latest": seq.latest(),
                "words": words_file_id(cfg, seq.words) if seq.words else None,
            }
            for name, seq in seqs.items()
        }
    out["words_files"] = [wid for wid, _ in words_files(cfg)]
    return out


# ---- words files -----------------------------------------------------------

UPLOAD_PREFIX = "uploads/"


def words_file_id(cfg: ShortsKitConfig, path: Path) -> str:
    path = Path(path)
    try:
        rel = path.resolve().relative_to(cfg.uploads_dir.resolve())
        return UPLOAD_PREFIX + rel.as_posix()
    except (ValueError, OSError):
        pass
    try:
        rel = path.resolve().relative_to(cfg.words_root.resolve())
        parts = list(rel.parts)
        if cfg.words_subdir and len(parts) >= 3 and parts[1] == cfg.words_subdir:
            parts.pop(1)
        return "/".join(parts)
    except (ValueError, OSError):
        return path.name


def words_files(cfg: ShortsKitConfig) -> list[tuple[str, Path]]:
    """(id, path) for every words file under the words root and the uploads folder."""
    files: list[tuple[str, Path]] = []
    for ep_dir in _sorted_dirs(cfg.words_root):
        base = ep_dir / cfg.words_subdir if cfg.words_subdir else ep_dir
        try:
            entries = sorted(base.iterdir(), key=lambda p: _seq_key(p.name.split(".")[0]))
        except OSError:
            continue
        for f in entries:
            if f.is_file() and f.name.endswith(cfg.words_suffix):
                files.append((words_file_id(cfg, f), f))
    try:
        uploads = sorted(cfg.uploads_dir.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        uploads = []
    for f in uploads:
        if f.is_file() and f.suffix.lower() == ".json":
            files.append((UPLOAD_PREFIX + f.name, f))
    return files


def resolve_words_file(cfg: ShortsKitConfig, file_id: str) -> Path:
    """Path for a listed words file id (only listed files are allowed)."""
    wanted = str(file_id or "").strip().replace("\\", "/")
    for wid, path in words_files(cfg):
        if wid == wanted:
            return path
    raise ValueError(f"Words file '{file_id}' not found. Available: "
                     + (", ".join(w for w, _ in words_files(cfg)) or "none"))


_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")


def save_upload(cfg: ShortsKitConfig, filename: str, data: bytes) -> str:
    """Validate an uploaded words.json and store it in the uploads folder; returns its id."""
    import json

    from .words_type import words_list

    try:
        parsed = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"Uploaded file is not valid JSON: {exc}") from exc
    if not words_list(parsed):
        raise ValueError("Uploaded JSON has no words (expected {\"words\": [{\"word\", \"start\", \"end\"}]}).")
    stem = _SAFE_NAME.sub("_", Path(filename or "words").name).strip("._") or "words"
    if not stem.lower().endswith(".json"):
        stem += ".json"
    cfg.uploads_dir.mkdir(parents=True, exist_ok=True)
    target = cfg.uploads_dir / stem
    target.write_bytes(data)
    return UPLOAD_PREFIX + target.name
