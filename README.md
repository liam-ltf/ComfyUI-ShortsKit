# ComfyUI-ShortsCaptions

TikTok / CapCut-style **word-highlight captions** for [ComfyUI](https://github.com/comfyanonymous/ComfyUI), plus a standalone CLI.

The main node, **Burn Captions**, sits in a normal video graph: frames + audio in, captioned frames + audio out. A visual editor on the node lets you drag and resize a sample caption; the widget values (`anchor_pct`, `pos_x_pct`, `font_size`, `box_padding`) are what get saved in the workflow. Plug the output into **VHS Video Combine** or native **Create Video** + **Save Video** (prefix, preview, the same as your other templates). You do not have to pick output file paths.

Give the node a [word-timed JSON](#wordsjson-format) file (or paste / connect the JSON), pick a caption preset, and it burns styled Advanced SubStation Alpha captions onto the frames with ffmpeg/libass.

![The three default caption presets on the same portrait frame](docs/presets.png)

![Hormozi preset: the spoken word cycles lime, yellow and red](docs/hormozi.png)

**Requirements:** Python 3.9+ (stdlib). An [ffmpeg](https://ffmpeg.org/) build with **libass** is needed to render captions. The node auto-detects `ffmpeg` on `PATH`, then `imageio_ffmpeg` (already present in many ComfyUI venvs). Pillow is optional and only used for CLI contact-sheet previews.

**Fonts:** the default presets use [Montserrat](https://fonts.google.com/specimen/Montserrat) and [Archivo Black](https://fonts.google.com/specimen/Archivo+Black). If a font is missing, libass falls back to a default. You can set **font_name** to `Arial` or any font installed on the machine, or pass **fontsdir** to a folder of `.ttf` files.

## Install in ComfyUI

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/liam-ltf/ComfyUI-ShortsCaptions.git
```

Restart ComfyUI (or refresh the frontend after a drop-in update). The interactive nodes appear under **ShortsCaptions**. File-based helpers stay under **ShortsCaptions/legacy**. The Burn Captions canvas editor is a frontend extension (`web/`) and needs a page refresh after install.

There are no Python package dependencies to `pip install` into the ComfyUI venv. If ffmpeg is not on `PATH` and `imageio_ffmpeg` is missing, install ffmpeg or set **ffmpeg_path** on the node.

Once the pack is published, you will also be able to install it from [ComfyUI Manager](https://github.com/Comfy-Org/ComfyUI-Manager) / the [Comfy Registry](https://registry.comfy.org). That step still needs a registry publisher ID (see [Publishing](#publishing-to-the-comfy-registry)).

To use the CLI from this folder:

```bash
python -m shorts_captions --help
```

If you run that from somewhere else, add this folder to `PYTHONPATH`.

## Interactive graph (recommended)

1. **Load the video**
   - Native **Load Video** (files in the ComfyUI `input` folder) → **Get Video Components** (images, audio, fps), or
   - **Load Video (Path)** from Video Helper Suite (full path to an MP4).
2. **Burn Captions** — connect `images`, `audio`, and `fps` (default 25). Set **words_spec** to the word-timed JSON (a file path; optional `:offset` suffix, or use **time_offset**). Default preset is **Spotlight**. Optional: connect a **Caption Style** node for colours, outline, box, keywords, or a `words_json` STRING socket. Do not fill **words_spec** *and* connect **words_json** — the node raises `words_json is connected; clear words_spec`.
3. **Place the caption (visual editor)** — see [Visual caption editor](#visual-caption-editor) below.
4. **Save / preview** — **Video Combine** (VHS: 25 fps, `video/h264-mp4`, audio, filename prefix, preview on) or native **Create Video** + **Save Video**.

Audio is passed through unchanged. Temp `.ass` files are written under ComfyUI’s temp directory and deleted after the burn. Rendering is a streaming ffmpeg pipe (`rawvideo` → `ass` filter → `rawvideo`), so a third copy of the video is not written to disk.

## Visual caption editor

The **Burn Captions** node shows a 9:16 canvas (neutral 1080×1920 placeholder until a real frame is loaded) with a sample caption line drawn in the **current preset style** (font, case, colours, Hormozi palette / active word, outline, shadow, and box if the style has one). Changing the **preset** dropdown — or widgets on a connected **Caption Style** node — updates the overlay immediately; you do not need to Queue for that.

1. Leave **preview** off if you only want to sketch placement on the placeholder.
2. To load a real still: turn **preview** on, set **preview_frame** (slider, 0 = first frame), and queue the graph once. The node burns only that frame, using the caption at that timestamp (or the first caption line if none falls on that frame), and sends the still to the editor. The editor does **not** attach a video player under the node (a PNG still must not be published as `ui.images` on a node that also returns VIDEO).
3. Drag the caption to set **pos_x_pct** (horizontal centre) and **anchor_pct** (vertical, percent from the top). Drag the yellow handle to set **font_size**. If the effective style has a background box, **box_padding** and a green handle appear; they stay hidden when the box is off.
4. Editing those widgets in the node panel updates the overlay immediately. Dragging updates the widgets immediately. Saved values are the widget values (they serialize with the workflow).
5. Turn **preview** off and queue again for the full clip. Queue preview once more after a drag if you want the still itself to match the new placement (the overlay moves live; the pixels under it are from the last preview run).

Colours, outline, box on/off, and keywords are set on **Caption Style** (or the preset). The editor also reads those values live when a Caption Style node is connected.

Do not connect both an **IMAGE** batch and a **VIDEO** input at the same time; the node raises `images and video are both connected; use one`.

## Preview mode

| Widget | Role |
| --- | --- |
| preview | `false` (default): burn every frame. `true`: burn only `preview_frame` and refresh the editor still. |
| preview_frame | Frame index (slider). Clamped to the batch length. |


## Caption style presets

The default preset is **Spotlight**. Type is sized for a 1080×1920 phone. Override `font_size` if you want to go bigger or smaller. When the frame size is different, libass scales from that PlayRes.

| Preset | Look |
| --- | --- |
| Classic white outline | Bold white text, thick black outline, active word scales up |
| Hormozi bold uppercase | Huge uppercase captions; the spoken word cycles lime, yellow and red |
| Spotlight | Uppercase line; only the spoken word is lit in yellow, the others stay visible but dim to grey |

Presets live in [`presets/captions.json`](presets/captions.json) and can be extended: add a new object to the `presets` array (give it a unique `name` and `id`) and restart ComfyUI / rerun the CLI. Fields you omit fall back to the built-in defaults in `CaptionStyle`.

More styles (Yellow highlight, Boxed, Punch, Karaoke Sweep, and others) live in [`examples/extra_presets.json`](examples/extra_presets.json). They are **not** loaded by default. To use them, pass `--presets-file examples/extra_presets.json` or copy the entries you want into `presets/captions.json` and restart ComfyUI.

On every node, empty strings and `from preset` / `0` / `-1` mean “keep the preset value”.

### Palette and keywords

Hormozi cycles the active-word colour through a **highlight palette** (lime, yellow, red by default) and keeps numbers, currency and percentages emphasised even when they are not the spoken word. Classic and Spotlight stay on a single highlight colour.

- `highlight_palette` — colours for the spoken word, e.g. `#C6FF00,#FFD400,#FF3B30`
- `palette_cycle` — `word` or `group`
- `keywords` — words always emphasised (case and punctuation insensitive)
- `keyword_colour`, `keyword_scale` — colour and size (e.g. `110`) for those words
- `auto_keywords_numbers` — also emphasise tokens such as `42`, `1,400`, `$5`, `3%`

## ComfyUI nodes

### Burn Captions (main node)

| Socket / widget | Type | Role |
| --- | --- | --- |
| images | IMAGE | Frame batch to caption |
| fps | FLOAT | Frame rate (default 25) |
| words_spec | STRING | Path to a words.json file (optional `:offset` / `@offset` suffix). Alias: `words_file`. |
| preset | COMBO | Classic / Hormozi / Spotlight (default Spotlight) |
| audio | AUDIO | Optional, passed through unchanged |
| video | VIDEO | Optional native VIDEO when `images` is not connected. Error if both IMAGE and VIDEO are connected |
| style | ASS_STYLE | Optional output of **Caption Style** (colours, outline, box, keywords, …) |
| words_json | STRING | Optional raw words.json text (socket). Error if this is connected *and* words_spec is filled |
| time_offset | FLOAT | Added to every word time, on top of any `path:offset` |
| font_size, anchor_pct, pos_x_pct, box_padding | number | Position and size; driven by the visual editor. `0` / `-1` = use preset |
| preview, preview_frame | BOOLEAN / INT | Single-frame preview for the editor (default off) |
| ffmpeg_path | STRING | Empty = auto-detect. Advanced. |
| fontsdir | STRING | Optional font folder for libass. Advanced. |

Returns **images** (captioned frames), **audio**, **fps**, and a **video** value when ComfyUI’s video helpers can be imported (otherwise `None` — use Create Video / VHS Combine on the IMAGE + AUDIO).

### Caption Style

Standalone preset + override node that outputs an `ASS_STYLE` you can reuse on several **Burn Captions** nodes. Colour, outline, box, letter case, animation, palette and keywords live here (from v0.3.0). Position and type size can also be set here, or on Burn Captions via the visual editor (Burn Captions widgets win when they are not “use preset”).

### Legacy file-based nodes

Kept so existing workflows keep working, under **ShortsCaptions/legacy**:

- **Words JSON to ASS (Legacy)** — writes a `.ass` file to a path you choose.
- **Burn ASS Subtitles (Legacy)** — burns that `.ass` onto a video file path (or VHS Filenames). Audio is copied. `ffmpeg_path` is optional; empty means auto-detect.

## CLI

```bash
# List presets
python -m shorts_captions presets

# Build a styled ASS file from one or more word-timed JSON files
python -m shorts_captions build \
  --words a.json:0.0 b.json:3.48 \
  --out ep.ass \
  --preset "Spotlight"

# Burn it onto a video file
python -m shorts_captions burn --video in.mp4 --ass ep.ass --out out.mp4

# Compute start offsets for a concatenated timeline with 0.2 s crossfades
python -m shorts_captions offsets --durations 3.68,7.56,6.10 --crossfade 0.2

# Contact sheet of every preset on one frame
python -m shorts_captions preview \
  --video in.mp4 --words s02.words.json --time 2.35 \
  --all-presets --out presets_sheet.png
```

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

PlayRes is **1080×1920** (portrait). The default vertical position is around **78–80%** of the frame height, so the line sits in the lower-middle — typically on the chest of a talking-head character, not over the face, and above the usual TikTok / Reels / Shorts bottom UI. Change it with **anchor_pct** (or by dragging in the visual editor). **pos_x_pct** is the horizontal centre of the line (50 = centred). When it is not 50, the events use an ASS `\pos` tag. Alignment is otherwise bottom-centre with side margins. libass scales this layout when the frame size is different.

## Compatibility with v0.2 workflows

v0.2 graphs should still load: the required widget is still named **words_spec**, and the old style-override widgets remain on Burn Captions but are hidden in the UI (saved values are still applied). Colour and box toggles now belong on **Caption Style** for new graphs. New widgets (`pos_x_pct`, `preview`, `preview_frame`, optional `words_file` alias) were appended so existing `widgets_values` arrays stay aligned. If a very old graph looks mis-wired, re-set the words path and the Caption Style node.

## Publishing to the Comfy Registry

1. This repository is already public: [liam-ltf/ComfyUI-ShortsCaptions](https://github.com/liam-ltf/ComfyUI-ShortsCaptions).
2. Create a publisher at [registry.comfy.org](https://registry.comfy.org) and replace the `TODO` `PublisherId` in `pyproject.toml`.
3. `comfy node publish` (or the official GitHub Action).

## License

MIT. Copyright (c) 2026 William Lotfi.
