# ComfyUI-ShortsCaptions

TikTok / CapCut-style **word-highlight captions** as an `.ass` subtitle file, with a [ComfyUI](https://github.com/comfyanonymous/ComfyUI) custom node pack and a standalone CLI.

Give the tool one or more [word-timed JSON](#wordsjson-format) files (for example from faster-whisper / Whisper `word_timestamps`), pick a caption preset, and get a styled Advanced SubStation Alpha file. Burn it onto a finished video at the end with ffmpeg — no need to re-generate the video when you tweak the font, colour, or grouping.

![The three default caption presets on the same portrait frame](docs/presets.png)

![Hormozi preset: the spoken word cycles lime, yellow and red](docs/hormozi.png)

**Requirements:** Python 3.9+ (stdlib only). [ffmpeg](https://ffmpeg.org/) on `PATH` (or a configured path) is required to burn subtitles into a video. Pillow is optional and only used for contact-sheet previews.

**Fonts:** the default presets use [Montserrat](https://fonts.google.com/specimen/Montserrat) and [Archivo Black](https://fonts.google.com/specimen/Archivo+Black). If a font is missing, libass falls back to a default. You can always set **font_name** (or `--font`) to `Arial` or any font installed on the machine.

## Install in ComfyUI

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/liam-ltf/ComfyUI-ShortsCaptions.git
```

Restart ComfyUI. The nodes appear under **ShortsCaptions**.

Install [ffmpeg](https://ffmpeg.org/) and make sure the `ffmpeg` binary is on the same `PATH` as the ComfyUI process. If it is not, set **ffmpeg_path** on the *Burn ASS Subtitles* node to the full path of the executable (for example `C:\ffmpeg\bin\ffmpeg.exe`).

There are no Python package dependencies to `pip install` into the ComfyUI venv.

Once the pack is published, you will also be able to install it from [ComfyUI Manager](https://github.com/Comfy-Org/ComfyUI-Manager) / the [Comfy Registry](https://registry.comfy.org). That step still needs a registry publisher ID (see [Publishing](#publishing-to-the-comfy-registry)).

To use the CLI from this folder:

```bash
python -m shorts_captions --help
```

If you run that from somewhere else, add this folder to `PYTHONPATH`.

## Caption style presets

The default preset is **Spotlight**. Type is sized for a 1080×1920 phone. Override `font_size` if you want to go bigger or smaller.

| Preset | Look |
| --- | --- |
| Classic white outline | Bold white text, thick black outline, active word scales up |
| Hormozi bold uppercase | Huge uppercase captions; the spoken word cycles lime, yellow and red |
| Spotlight | Uppercase line; only the spoken word is lit in yellow, the others stay visible but dim to grey |

Presets live in [`presets/captions.json`](presets/captions.json) and can be extended: add a new object to the `presets` array (give it a unique `name` and `id`) and restart ComfyUI / rerun the CLI. Fields you omit fall back to the built-in defaults in `CaptionStyle`.

More styles (Yellow highlight, Boxed, Punch, Karaoke Sweep, and others) live in [`examples/extra_presets.json`](examples/extra_presets.json). They are **not** loaded by default. To use them, pass `--presets-file examples/extra_presets.json` or copy the entries you want into `presets/captions.json` and restart ComfyUI.

On every node, empty strings and `from preset` / `0` / `-1` mean “keep the preset value”, so changing the dropdown actually changes the render without clearing widgets.

### Palette and keywords

Hormozi cycles the active-word colour through a **highlight palette** (lime, yellow, red by default) and keeps numbers, currency and percentages emphasised even when they are not the spoken word. Classic and Spotlight stay on a single highlight colour.

CLI (and matching node widgets):

- `--highlight-palette #C6FF00,#FFD400,#FF3B30` — colours for the spoken word
- `--palette-cycle word|group` — cycle per word or per caption line
- `--keywords "Kubernetes, Salesforce"` — words always emphasised (case and punctuation insensitive)
- `--keyword-colour`, `--keyword-scale` — colour and size (e.g. `110`) for those words
- `--auto-keywords-numbers` — also emphasise tokens such as `42`, `1,400`, `$5`, `3%`

## ComfyUI nodes

### Words JSON to ASS (main node)

- **words_spec** — one `path:offset` (or `path@offset`) per line or space. The offset is that clip’s start time on the *final* timeline, already including any crossfade overlap. Example:

  ```
  C:\videos\ep\words\s01.words.json:0.0
  C:\videos\ep\words\s02.words.json:3.48
  ```

- **output_path** — where to write the `.ass` file.
- **preset** — dropdown of the styles above.
- Optional **style** input — connect a *Caption Style* node. Widget overrides still win over both the connected style and the preset.
- Override widgets: font, font size, text / highlight / outline colour, outline width, shadow, background box on/off + colour + opacity + padding, letter case, words per line, vertical position (%), animation (`none` / `pop` / `fade`), highlight palette, keywords.

Outputs the `.ass` path as a string.

### Burn ASS Subtitles

- **ass_path** — the file from the previous node.
- **video_path** — the assembled MP4 (apply captions at the end, on the finished edit).
- Or connect a Video Helper Suite **Filenames** (`VHS_FILENAMES`) output to **vhs_filenames**.
- **output_path**, optional **ffmpeg_path**, **crf** (default 18).

Re-encodes video with libx264, **copies audio**.

### Caption Style

Standalone preset + override node that outputs an `ASS_STYLE` you can reuse on several *Words JSON to ASS* nodes.

## CLI

```bash
# List presets
python -m shorts_captions presets

# Build a styled ASS file from one or more word-timed JSON files
python -m shorts_captions build \
  --words a.json:0.0 b.json:3.48 \
  --out ep.ass \
  --preset "Spotlight"

# Burn it onto a video
python -m shorts_captions burn --video in.mp4 --ass ep.ass --out out.mp4

# Compute start offsets for a concatenated timeline with 0.2 s crossfades
python -m shorts_captions offsets --durations 3.68,7.56,6.10 --crossfade 0.2

# Contact sheet of every preset on one frame
python -m shorts_captions preview \
  --video in.mp4 --words s02.words.json --time 2.35 \
  --all-presets --out presets_sheet.png
```

Useful build flags: `--font`, `--font-size`, `--text-colour`, `--highlight-colour`, `--highlight-palette`, `--palette-cycle`, `--keywords`, `--keyword-colour`, `--keyword-scale`, `--auto-keywords-numbers`, `--outline-colour`, `--outline-width`, `--shadow`, `--box on|off`, `--box-colour`, `--box-opacity`, `--box-padding`, `--uppercase as_is|upper|lower`, `--max-words`, `--anchor` (vertical %, from the top), `--animation none|pop|fade`, `--presets-file path/to/captions.json`.

Windows paths with a drive letter are fine (`C:\subs\s02.words.json:3.48`). The offset is the numeric suffix after the last colon (or after `@`).

## words.json format

Produced by a word-level aligner such as faster-whisper with `word_timestamps=True`:

```json
{
  "duration": 7.566,
  "text": "Picture a scale-up where every team gets its own Kubernetes cluster.",
  "words": [
    {"word": "Picture", "start": 0.0, "end": 0.32, "probability": 0.92},
    {"word": "a", "start": 0.32, "end": 0.48, "probability": 0.99}
  ]
}
```

A bare list of `{word, start, end}` objects is also accepted. Times are in seconds, relative to the start of *that* clip. When you assemble several clips, add each clip’s start on the final timeline as the `:offset`.

Split Whisper tokens are glued back together before grouping: `"1"` + `",400"` becomes `1,400`, `"scale"` + `"-up"` becomes `scale-up`.

Lines are groups of 2–4 words (configurable), breaking on sentence punctuation and on pauses longer than 0.35 s, with a soft character limit so a line still fits on a 1080×1920 frame.

## Position

PlayRes is **1080×1920** (portrait). The default vertical position is around **78–80%** of the frame height, so the line sits in the lower-middle — typically on the chest of a talking-head character, not over the face, and above the usual TikTok / Reels / Shorts bottom UI. Change it with **anchor_pct** / `--anchor`. Alignment is bottom-centre with side margins.

## Publishing to the Comfy Registry

1. This repository is already public: [liam-ltf/ComfyUI-ShortsCaptions](https://github.com/liam-ltf/ComfyUI-ShortsCaptions).
2. Create a publisher at [registry.comfy.org](https://registry.comfy.org) and replace the `TODO` `PublisherId` in `pyproject.toml`.
3. `comfy node publish` (or the official GitHub Action).

## License

MIT. Copyright (c) 2026 William Lotfi.
