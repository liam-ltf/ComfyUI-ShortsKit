from pathlib import Path

import pytest

from shortskit.captions.burn import escape_filter_path, find_ffmpeg


def test_escape_filter_path_quotes_and_escapes_drive_colon(tmp_path, monkeypatch):
    target = tmp_path / "subs.ass"
    target.write_text("x", encoding="utf-8")

    # Pretend we are on Windows with a drive letter so the colon-escaping path is tested
    # even on Linux: resolve() will return the real POSIX path, which still must be quoted.
    escaped = escape_filter_path(target)
    assert escaped.startswith("'") and escaped.endswith("'")
    assert ":" not in escaped[1:-1] or r"\:" in escaped
    # No unquoted drive-style prefix (the bug that breaks Windows ffmpeg).
    assert not escaped.startswith("C:")
    assert escaped[0] == "'"


def test_escape_filter_path_windows_drive_shape():
    # Unit-test the exact string we will hand to ffmpeg, using a fake resolved path.
    import shortskit.captions.burn as burn

    class FakePath:
        def __init__(self, value):
            self._value = value

        def resolve(self):
            return self

        def __str__(self):
            return self._value

    def fake_path(value):
        return FakePath(r"C:\Users\willi\captions\test.ass")

    original = burn.Path
    burn.Path = fake_path  # type: ignore[misc]
    try:
        escaped = burn.escape_filter_path("ignored")
    finally:
        burn.Path = original
    assert escaped == r"'C\:/Users/willi/captions/test.ass'"


def test_find_ffmpeg_uses_explicit_file(tmp_path):
    binary = tmp_path / "ffmpeg-custom"
    binary.write_text("", encoding="utf-8")
    binary.chmod(0o755)
    assert find_ffmpeg(str(binary)) == str(binary)


def test_find_ffmpeg_explicit_missing(tmp_path):
    with pytest.raises(FileNotFoundError, match="ffmpeg not found"):
        find_ffmpeg(str(tmp_path / "no-such-ffmpeg"))


def test_find_ffmpeg_skips_auto_names_and_uses_path(monkeypatch, tmp_path):
    binary = tmp_path / "ffmpeg"
    binary.write_text("", encoding="utf-8")
    binary.chmod(0o755)

    monkeypatch.delenv("SHORTS_CAPTIONS_FFMPEG", raising=False)
    monkeypatch.delenv("ASS_SUBTITLES_FFMPEG", raising=False)
    monkeypatch.delenv("FFMPEG_PATH", raising=False)
    monkeypatch.setattr("shortskit.captions.burn.shutil.which", lambda name: str(binary) if name == "ffmpeg" else None)

    for token in ("", "ffmpeg", "auto", "default", "AUTO"):
        assert find_ffmpeg(token) == str(binary)


def test_find_ffmpeg_env_then_path_then_imageio(monkeypatch, tmp_path):
    env_bin = tmp_path / "from-env"
    env_bin.write_text("", encoding="utf-8")
    env_bin.chmod(0o755)
    path_bin = tmp_path / "from-path"
    path_bin.write_text("", encoding="utf-8")
    path_bin.chmod(0o755)
    imageio_bin = tmp_path / "from-imageio"
    imageio_bin.write_text("", encoding="utf-8")
    imageio_bin.chmod(0o755)

    monkeypatch.setenv("SHORTS_CAPTIONS_FFMPEG", str(env_bin))
    monkeypatch.setattr("shortskit.captions.burn.shutil.which", lambda name: str(path_bin) if name == "ffmpeg" else None)

    assert find_ffmpeg(None) == str(env_bin)

    monkeypatch.delenv("SHORTS_CAPTIONS_FFMPEG")
    monkeypatch.delenv("ASS_SUBTITLES_FFMPEG", raising=False)
    monkeypatch.delenv("FFMPEG_PATH", raising=False)
    assert find_ffmpeg(None) == str(path_bin)

    monkeypatch.setattr("shortskit.captions.burn.shutil.which", lambda name: None)

    import sys
    import types

    fake = types.ModuleType("imageio_ffmpeg")
    fake.get_ffmpeg_exe = lambda: str(imageio_bin)
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", fake)
    assert find_ffmpeg(None) == str(imageio_bin)


def test_find_ffmpeg_raises_when_nothing_found(monkeypatch):
    monkeypatch.delenv("SHORTS_CAPTIONS_FFMPEG", raising=False)
    monkeypatch.delenv("ASS_SUBTITLES_FFMPEG", raising=False)
    monkeypatch.delenv("FFMPEG_PATH", raising=False)
    monkeypatch.setattr("shortskit.captions.burn.shutil.which", lambda name: None)
    import sys
    monkeypatch.setitem(sys.modules, "imageio_ffmpeg", None)
    with pytest.raises(FileNotFoundError, match="imageio_ffmpeg"):
        find_ffmpeg(None)
