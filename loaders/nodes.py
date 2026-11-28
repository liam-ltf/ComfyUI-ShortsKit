"""Load Sequence, Load Words and Fix Words nodes (category ShortsKit/IO).

Dropdowns are filled from the folders in common.config when ComfyUI asks for
the node definitions; the frontend extension refreshes them from
/shortskit/catalog without a restart. VALIDATE_INPUTS accepts any value so a
file rendered after the page loaded can still be picked.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ..common import sequences as seqs
from ..common.config import load_config
from ..common.fix_words import fix_words
from ..common.video import decode_audio, decode_frames, probe
from ..common.words_type import WORDS_TYPE, load_words_file, make_words, shift_words, transcript

CATEGORY = "ShortsKit/IO"
NOTHING = "(none found)"


def _or_placeholder(values: list[str]) -> list[str]:
    return values or [NOTHING]


def _mtime(path: Any) -> str:
    try:
        return f"{path}:{os.stat(path).st_mtime_ns}"
    except (OSError, TypeError):
        return f"{path}:missing"


def _sequence_choices() -> tuple[list[str], list[str], list[str], list[str]]:
    try:
        cfg = load_config()
        found = seqs.discover(cfg)
        words = [wid for wid, _ in seqs.words_files(cfg)]
    except Exception:
        found, words = {}, []
    return (_or_placeholder(list(found)), _or_placeholder(seqs.all_sequence_names(found)),
            [seqs.LATEST] + seqs.all_takes(found), [seqs.AUTO, seqs.NONE] + words)


def frames_to_tensor(frames):
    import torch

    tensor = torch.from_numpy(frames.copy() if not frames.flags.writeable else frames)
    return tensor.to(torch.float32).div_(255.0)


def audio_to_comfy(samples, rate: int):
    if samples is None:
        return None
    import torch

    return {"waveform": torch.from_numpy(samples).unsqueeze(0), "sample_rate": int(rate)}


def load_sequence_words(cfg, episode: str, sequence: str, words_choice: str, take: str) -> dict:
    meta = {"episode": episode, "sequence": sequence, "take": take}
    if words_choice == seqs.NONE:
        return make_words([], source="", meta={**meta, "note": "words disabled"})
    if words_choice and words_choice != seqs.AUTO:
        return load_words_file(seqs.resolve_words_file(cfg, words_choice), meta=meta)
    path = seqs.words_path(cfg, episode, sequence)
    if path.is_file():
        return load_words_file(path, meta=meta)
    return make_words([], source="", meta={**meta, "note": f"no words file at {path}"})


class ShortsLoadSequence:
    """Pick a rendered sequence from dropdowns: frames, audio, fps and its words in one node."""

    @classmethod
    def INPUT_TYPES(cls):
        episodes, names, takes, words = _sequence_choices()
        return {
            "required": {
                "episode": (episodes, {"tooltip": "Folder under the sequences root (e.g. ep04)."}),
                "sequence": (names, {"tooltip": "Sequence name (file name without the take number)."}),
                "take": (takes, {"default": seqs.LATEST,
                                 "tooltip": "latest = highest take number. Pick an older take to compare."}),
                "words": (words, {"default": seqs.AUTO,
                                  "tooltip": "auto = the words file named like the sequence; none = no words; "
                                             "or pick any words file."}),
            },
            "optional": {
                "max_frames": ("INT", {"default": 0, "min": 0, "max": 100000, "step": 1,
                                       "tooltip": "0 = all frames. Use a small number for quick tests."}),
            },
        }

    RETURN_TYPES = ("IMAGE", "AUDIO", "FLOAT", "INT", WORDS_TYPE, "STRING")
    RETURN_NAMES = ("images", "audio", "fps", "frame_count", "words", "video_path")
    FUNCTION = "load"
    CATEGORY = CATEGORY
    DESCRIPTION = "Load a sequence by episode and name (no paths): frames, audio, fps, frame count and words."

    @classmethod
    def VALIDATE_INPUTS(cls, episode, sequence, take, words):
        return True

    @classmethod
    def IS_CHANGED(cls, episode, sequence, take, words, max_frames=0):
        try:
            cfg = load_config()
            _, chosen, video = seqs.resolve(cfg, episode, sequence, take)
            wp = seqs.words_path(cfg, episode, sequence) if words in (seqs.AUTO, "") else words
            return f"{_mtime(video)}|{chosen}|{_mtime(wp)}|{words}|{max_frames}"
        except Exception:
            return f"{episode}|{sequence}|{take}|{words}|{max_frames}"

    def load(self, episode, sequence, take, words, max_frames=0):
        cfg = load_config()
        if NOTHING in (episode, sequence):
            raise ValueError(f"No sequences found under {cfg.sequences_root}. Render a sequence there, "
                             "or set sequences_root in shortskit.config.json, then refresh the node.")
        _, chosen, video = seqs.resolve(cfg, episode, sequence, take)
        info = probe(video)
        frames = decode_frames(video, info, max_frames=int(max_frames or 0))
        seconds = frames.shape[0] / info.fps if max_frames else 0.0
        audio = audio_to_comfy(decode_audio(video, info, max_seconds=seconds), info.audio_rate)
        words_value = load_sequence_words(cfg, episode, sequence, words, chosen)
        words_value["meta"]["video"] = str(video)
        return (frames_to_tensor(frames), audio, float(info.fps), int(frames.shape[0]), words_value, str(video))


class ShortsLoadWords:
    """Pick a words.json from a dropdown (or upload one) and output WORDS."""

    @classmethod
    def INPUT_TYPES(cls):
        try:
            cfg = load_config()
            files = [wid for wid, _ in seqs.words_files(cfg)]
        except Exception:
            files = []
        return {
            "required": {
                "words_file": (_or_placeholder(files),
                               {"tooltip": "Words files found under the words root, plus uploads. "
                                           "Use the Upload button to add one."}),
            },
            "optional": {
                "time_offset": ("FLOAT", {"default": 0.0, "min": -3600.0, "max": 3600.0, "step": 0.01,
                                          "tooltip": "Seconds added to every word time."}),
            },
        }

    RETURN_TYPES = (WORDS_TYPE, "STRING")
    RETURN_NAMES = ("words", "transcript")
    FUNCTION = "load"
    CATEGORY = CATEGORY
    DESCRIPTION = "Load a words.json by name (no path) as WORDS."

    @classmethod
    def VALIDATE_INPUTS(cls, words_file):
        return True

    @classmethod
    def IS_CHANGED(cls, words_file, time_offset=0.0):
        try:
            return f"{_mtime(seqs.resolve_words_file(load_config(), words_file))}|{time_offset}"
        except Exception:
            return f"{words_file}|{time_offset}"

    def load(self, words_file, time_offset=0.0):
        cfg = load_config()
        if words_file == NOTHING:
            raise ValueError(f"No words files found under {cfg.words_root}. Upload one or set words_root.")
        value = shift_words(load_words_file(seqs.resolve_words_file(cfg, words_file)), float(time_offset or 0.0))
        text = transcript(value)
        return {"ui": {"shortskit_transcript": [text]}, "result": (value, text)}


class ShortsFixWords:
    """Correct mis-heard words (built=billed) and keep the timings."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "words": (WORDS_TYPE, {"tooltip": "From Load Sequence or Load Words."}),
                "replacements": ("STRING", {
                    "multiline": True, "default": "",
                    "tooltip": "One fix per line: wrong=right (built=billed). built#2=billed fixes only the "
                               "2nd one. Case and punctuation are ignored. Lines starting with # are comments."}),
            },
        }

    RETURN_TYPES = (WORDS_TYPE, "STRING")
    RETURN_NAMES = ("words", "transcript")
    FUNCTION = "fix"
    CATEGORY = CATEGORY
    DESCRIPTION = "Fix transcript words (e.g. built=billed) while keeping their timings."

    def fix(self, words, replacements):
        fixed, changes, unmatched = fix_words(words, replacements)
        source = words.get("source", "") if isinstance(words, dict) else ""
        meta = dict(words.get("meta", {})) if isinstance(words, dict) else {}
        meta["fixes"] = changes
        value = make_words(fixed, source=source, meta=meta)
        text = transcript(value)
        notes = list(changes) + [f"no match: {line}" for line in unmatched]
        for line in unmatched:
            print(f"[ShortsKit] Fix Words: rule '{line}' matched nothing")
        return {"ui": {"shortskit_transcript": [text], "shortskit_changes": notes},
                "result": (value, text)}


NODE_CLASS_MAPPINGS = {
    "ShortsLoadSequence": ShortsLoadSequence,
    "ShortsLoadWords": ShortsLoadWords,
    "ShortsFixWords": ShortsFixWords,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "ShortsLoadSequence": "Load Sequence",
    "ShortsLoadWords": "Load Words",
    "ShortsFixWords": "Fix Words",
}
