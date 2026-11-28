"""Where ShortsKit looks for sequences, words files and icons.

Defaults suit a ComfyUI install that renders sequences to
``output/vera/sequences/<episode>/<sequence>_<take>_.mp4`` and keeps word-timed
JSON in ``user/default/scripts/episodes/<episode>/words/<sequence>.words.json``.
Every root can be changed without editing code:

1. ``shortskit.config.json`` next to the pack's ``__init__.py`` (or the file named
   by the ``SHORTSKIT_CONFIG`` environment variable), with any of the keys below.
2. Environment variables ``SHORTSKIT_SEQUENCES_ROOT``, ``SHORTSKIT_WORDS_ROOT`` and
   ``SHORTSKIT_ICON_DIRS`` (several folders separated by ``os.pathsep``).

Values may use the placeholders ``{output}``, ``{input}``, ``{user}``, ``{temp}`` and
``{pack}``, which expand to ComfyUI's folders (or sensible fallbacks outside ComfyUI).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Optional

PACK_ROOT = Path(__file__).resolve().parent.parent
CONFIG_NAME = "shortskit.config.json"

DEFAULTS: dict[str, Any] = {
    "sequences_root": "{output}/vera/sequences",
    "words_root": "{user}/default/scripts/episodes",
    "words_subdir": "words",
    "words_suffix": ".words.json",
    "icon_dirs": ["{input}/icons", "{input}/vera/icons"],
    "uploads_dir": "{input}/shortskit_words",
    "video_extensions": [".mp4", ".mov", ".webm", ".mkv"],
}

_ENV_KEYS = {
    "SHORTSKIT_SEQUENCES_ROOT": "sequences_root",
    "SHORTSKIT_WORDS_ROOT": "words_root",
    "SHORTSKIT_ICON_DIRS": "icon_dirs",
}


def comfy_dirs() -> dict[str, str]:
    """ComfyUI's input/output/user/temp folders, or fallbacks next to the pack."""
    dirs = {
        "pack": str(PACK_ROOT),
        "input": str(PACK_ROOT / "input"),
        "output": str(PACK_ROOT / "output"),
        "user": str(PACK_ROOT / "user"),
        "temp": str(PACK_ROOT / "temp"),
    }
    try:
        import folder_paths  # type: ignore

        dirs["input"] = folder_paths.get_input_directory()
        dirs["output"] = folder_paths.get_output_directory()
        dirs["temp"] = folder_paths.get_temp_directory()
        get_user = getattr(folder_paths, "get_user_directory", None)
        if callable(get_user):
            dirs["user"] = get_user()
        else:
            dirs["user"] = str(Path(folder_paths.base_path) / "user")
    except Exception:
        pass
    return dirs


def expand(value: str, dirs: Mapping[str, str]) -> Path:
    text = str(value)
    for key, folder in dirs.items():
        text = text.replace("{" + key + "}", str(folder))
    return Path(os.path.expandvars(os.path.expanduser(text)))


@dataclass
class ShortsKitConfig:
    sequences_root: Path
    words_root: Path
    words_subdir: str
    words_suffix: str
    icon_dirs: list[Path]
    uploads_dir: Path
    video_extensions: tuple[str, ...]
    temp_dir: Path
    source: str = "defaults"
    raw: dict = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "sequences_root": str(self.sequences_root),
            "words_root": str(self.words_root),
            "words_subdir": self.words_subdir,
            "words_suffix": self.words_suffix,
            "icon_dirs": [str(p) for p in self.icon_dirs],
            "uploads_dir": str(self.uploads_dir),
            "source": self.source,
        }


def _config_file(env: Mapping[str, str]) -> Optional[Path]:
    explicit = (env.get("SHORTSKIT_CONFIG") or "").strip()
    if explicit:
        return Path(explicit).expanduser()
    local = PACK_ROOT / CONFIG_NAME
    return local if local.is_file() else None


def load_config(
    overrides: Optional[Mapping[str, Any]] = None,
    *,
    env: Optional[Mapping[str, str]] = None,
    dirs: Optional[Mapping[str, str]] = None,
) -> ShortsKitConfig:
    """Merge defaults, the optional config file, environment variables and overrides."""
    env = os.environ if env is None else env
    dirs = comfy_dirs() if dirs is None else dict(dirs)
    raw: dict[str, Any] = dict(DEFAULTS)
    source = "defaults"

    path = _config_file(env)
    if path is not None and path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"ShortsKit config {path} is not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"ShortsKit config {path} must be a JSON object")
        raw.update({k: v for k, v in data.items() if k in DEFAULTS})
        source = str(path)

    for env_key, key in _ENV_KEYS.items():
        value = (env.get(env_key) or "").strip()
        if value:
            raw[key] = value.split(os.pathsep) if key == "icon_dirs" else value
            source = f"{source}+env"

    if overrides:
        raw.update({k: v for k, v in overrides.items() if k in DEFAULTS})

    icon_dirs = raw["icon_dirs"]
    if isinstance(icon_dirs, str):
        icon_dirs = [icon_dirs]
    exts = tuple(str(e).lower() if str(e).startswith(".") else "." + str(e).lower()
                 for e in raw["video_extensions"])
    return ShortsKitConfig(
        sequences_root=expand(raw["sequences_root"], dirs),
        words_root=expand(raw["words_root"], dirs),
        words_subdir=str(raw["words_subdir"] or ""),
        words_suffix=str(raw["words_suffix"] or ".words.json"),
        icon_dirs=[expand(d, dirs) for d in icon_dirs if str(d).strip()],
        uploads_dir=expand(raw["uploads_dir"], dirs),
        video_extensions=exts,
        temp_dir=Path(dirs.get("temp") or PACK_ROOT / "temp"),
        source=source,
        raw=raw,
    )
