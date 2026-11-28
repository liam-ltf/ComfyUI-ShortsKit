# ComfyUI-ShortsKit

A [ComfyUI](https://github.com/comfyanonymous/ComfyUI) custom node pack for vertical shorts (TikTok, Reels, YouTube Shorts). It bundles four groups of nodes that work on the same video graph:

- **IO**: load a rendered sequence by name (frames, audio, fps and its timed transcript) and fix mis-heard words, without typing file paths.
- **Captions**: TikTok / CapCut-style word-highlight captions burned in with ffmpeg/libass, with a visual editor on the node to place them.
- **Motion**: an animated zoom, keyword-timed icons, a counter, kinetic text and a cost bar.
- **Cards**: story, alert, run timer, invoice, before/after, checklist, series progress and team chat cards, timed on spoken words.

![The three default caption presets on the same portrait frame](docs/presets.png)

![Animated icons popping in on spoken words](docs/motion_icons.png)

![Counter, kinetic text and cost bar over a talking-head clip](docs/motion_text.png)

![The eight card nodes rendered over a talking-head frame](docs/cards.png)

## What is in the pack

| Node | Key | Category | What it does |
| --- | --- | --- | --- |
| Load Sequence | `ShortsLoadSequence` | ShortsKit/IO | Pick an episode and sequence from dropdowns; outputs frames, audio, fps, frame count and WORDS |
| Load Words | `ShortsLoadWords` | ShortsKit/IO | Pick (or upload) a words.json; outputs WORDS |
| Fix Words | `ShortsFixWords` | ShortsKit/IO | Correct transcript words (`built=billed`) while keeping their timings |
| Burn Captions | `BurnCaptions` | ShortsKit/Captions | Word-highlight captions on frames + audio, with a drag-and-resize editor and single-frame preview |
| Caption Style | `ASSStylePreset` | ShortsKit/Captions | Reusable style (preset + colours, outline, box, keywords) for Burn Captions |
| Words JSON to ASS (Legacy) | `WordsJsonToASS` | ShortsKit/Captions/legacy | Writes a styled `.ass` file from a words.json |
| Burn ASS Subtitles (Legacy) | `BurnASSSubtitles` | ShortsKit/Captions/legacy | Burns an `.ass` file onto a video file path |
| Animated Zoom | `ShortsAnimatedZoom` | ShortsKit/Motion | Eased push-in and an optional punch-in on a chosen frame |
| Animated Icons | `ShortsAnimatedIcons` | ShortsKit/Motion | Icons pop / slide / drop in on spoken words, idle motion, exit |
| Animated Counter | `ShortsAnimatedCounter` | ShortsKit/Motion | Counts a number A to B with a pop and colour shift |
| Kinetic Text | `ShortsKineticText` | ShortsKit/Motion | Slam, slide or letter-stagger text with shake and exit |
| Cost Bar | `ShortsCostBar` | ShortsKit/Motion | 1-3 bars on a rounded card that fill one after another |
| Story Card | `ShortsStoryCard` | ShortsKit/Cards | Static card: number, hook, pill, fix, punch or call-to-action layout |
| Alert Card | `ShortsAlertCard` | ShortsKit/Cards | Static alert / notification (toast or phone banner), info / warn / critical |
| Card from Image | `ShortsCardFromImage` | ShortsKit/Cards | Any IMAGE (+ MASK) as a card for Animated Icons |
| Run Timer | `ShortsRunTimer` | ShortsKit/Cards | Clock badge that runs between two words ('FRI 23:00', 'billed: 37h'), or a static card |
| Invoice Card | `ShortsInvoiceCard` | ShortsKit/Cards | Invoice lines appear on their words, then the total and a PAST DUE stamp |
| Before / After Card | `ShortsBeforeAfterCard` | ShortsKit/Cards | Two values side by side; AFTER fades in or the divider sweeps on a word |
| Checklist Card | `ShortsChecklistCard` | ShortsKit/Cards | 3-5 items, each box ticks on its word |
| Series + Progress | `ShortsSeriesProgress` | ShortsKit/Cards | Series / episode pill and a chapter progress bar over the whole clip |
| Team Chat Card | `ShortsTeamChat` | ShortsKit/Cards | 2-4 chat bubbles that pop in on their words |

Inputs and outputs are listed per node in the [Sequences and words](#sequences-and-words), [Captions](#captions), [Motion](#motion) and [Cards](#cards) sections below.

## Requirements

- ComfyUI with Python 3.10+. The caption code only uses the standard library; the motion nodes use `torch`, `numpy` and `Pillow`, which ComfyUI already ships. There is nothing to `pip install`.
- An [ffmpeg](https://ffmpeg.org/) build with **libass**, only for burning captions. It is found automatically, in this order: the **ffmpeg_path** widget (if you fill it in), the environment variables `SHORTSKIT_FFMPEG`, `SHORTS_CAPTIONS_FFMPEG`, `ASS_SUBTITLES_FFMPEG` or `FFMPEG_PATH`, `ffmpeg` on `PATH`, then `imageio_ffmpeg` (present in many ComfyUI environments).

## Install

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/liam-ltf/ComfyUI-ShortsKit.git
```

Restart ComfyUI and refresh the browser tab (the editors are frontend extensions in `web/`). The nodes appear under **ShortsKit/IO**, **ShortsKit/Captions** and **ShortsKit/Motion**. To update later, run `git pull` in the pack folder and restart.

If you previously installed the separate **ComfyUI-ShortsCaptions** or **ComfyUI-ShortsMotion** packs, remove those folders: this pack contains the same nodes, and keeping both would register them twice. Node keys are unchanged, so saved workflows keep working (the editor route `/shorts_captions/presets` still exists as well).

## Quick start

Open one of the workflows in [`examples/`](examples) (drag the `.json` into ComfyUI, or use *Workflow > Open*), set the video path to your own clip, and queue it.

| Workflow | Shows |
| --- | --- |
| [`sequence_pipeline_workflow.json`](examples/sequence_pipeline_workflow.json) | Load Sequence → Fix Words → Burn Captions → Animated Icons → save, with WORDS wired everywhere (start here) |
| [`burn_captions_workflow.json`](examples/burn_captions_workflow.json) | Load video, Burn Captions with the visual editor, save |
| [`words_to_ass_workflow.json`](examples/words_to_ass_workflow.json) | Legacy file-based path: words.json to `.ass`, then burn |
| [`animated_zoom_workflow.json`](examples/animated_zoom_workflow.json) | Push-in plus a punch-in |
| [`animated_icons_workflow.json`](examples/animated_icons_workflow.json) | Load Sequence → keyword-timed icons with the visual editor (bring your own PNGs) |
| [`animated_counter_workflow.json`](examples/animated_counter_workflow.json) | Counter 0 to 42 with pop and colour shift |
| [`kinetic_text_workflow.json`](examples/kinetic_text_workflow.json) | Slam and stagger text |
| [`cost_bar_workflow.json`](examples/cost_bar_workflow.json) | Two cost bars on a card |

Captions need a word-timed JSON for the clip: see [words.json format](#wordsjson-format). [`examples/sample.words.json`](examples/sample.words.json) is a tiny one. The icons, counter, kinetic text and cost bar nodes can use the same file to time animations to spoken words.

## Sequences and words

The IO nodes find your renders and transcripts by name, so the rest of the graph never needs a file path.

### WORDS

`WORDS` is the timed transcript passed between nodes: a list of `{word, start, end}` (seconds) plus where it came from. Burn Captions and every motion node have an optional `words` input. When it is connected it wins over the older `words_spec` / `words_json` widgets (those still work, for older graphs).

### Load Sequence (`ShortsLoadSequence`)

| Input | What it does |
|---|---|
| `episode` | Folders under the sequences root (default `output/vera/sequences/`). |
| `sequence` | Videos in that folder. `s03_00002_.mp4` is sequence `s03`, take `00002`. |
| `take` | `latest` (the highest take number) or a specific take. |
| `words` | `auto` loads `<words root>/<episode>/words/<sequence>.words.json`; `none` turns words off; or pick any listed words file. |
| `max_frames` | 0 = whole clip; otherwise only the first N frames (quick tests). |

Outputs: `images`, `audio`, `fps`, `frame_count`, `words` (WORDS), `video_path`. Video is decoded with ffmpeg.

The dropdowns are filled when ComfyUI starts and refreshed in the browser: press **refresh lists** on the node after rendering new sequences. Choosing an episode narrows the sequence and take lists to that episode. A status line shows the chosen take and words file.

### Load Words (`ShortsLoadWords`)

Pick a words.json from the dropdown (every file under the words root, plus uploads), or press **upload words.json** to add one (it is copied to `input/shortskit_words/`). `time_offset` shifts every word. The transcript is shown on the node.

### Fix Words (`ShortsFixWords`)

Speech recognition sometimes mishears a word. Fix Words corrects it and keeps the timing, so captions and word-keyed animations use the right word:

```text
built=billed          every "built" becomes "billed"
built#2=billed        only the 2nd "built"
cube cuttle=kubectl   several words into one
uh=                   empty right side deletes the word
# comment
```

Matching ignores case and punctuation; the original punctuation and capitalisation are kept. The fixed transcript and the list of changes (and rules that matched nothing) show live on the node as you type.

### Word-keyed fields and close matches

Motion nodes accept spoken words instead of seconds: `punch_word` on Animated Zoom, `count_start_word` on Animated Counter, `start_word` on Kinetic Text and Cost Bar, plus `end_word` on all three overlay nodes. `billed#2` means the second "billed". When a word is not in the transcript, the closest spoken word is used and a warning appears on the node and in the console (fix it with Fix Words to silence it). If nothing is close, the error lists the words that are available.

### Configuration

Defaults suit a layout of `output/vera/sequences/<episode>/` and `user/default/scripts/episodes/<episode>/words/`. To use other folders, create `shortskit.config.json` in the pack folder (or point the `SHORTSKIT_CONFIG` environment variable at a JSON file):

```json
{
  "sequences_root": "{output}/my_project/sequences",
  "words_root": "{output}/my_project/words",
  "words_subdir": "",
  "words_suffix": ".words.json",
  "icon_dirs": ["{input}/icons"],
  "uploads_dir": "{input}/shortskit_words"
}
```

`{output}`, `{input}`, `{user}` and `{temp}` are ComfyUI's folders. Environment variables `SHORTSKIT_SEQUENCES_ROOT`, `SHORTSKIT_WORDS_ROOT` and `SHORTSKIT_ICON_DIRS` (separated like `PATH`) override the file. Restart ComfyUI after changing it.

## Captions

Word-highlight captions for ComfyUI, plus a standalone CLI.

The main node, **Burn Captions**, sits in a normal video graph: frames + audio in, captioned frames + audio out. A visual editor on the node lets you drag and resize a sample caption; the widget values (`anchor_pct`, `pos_x_pct`, `font_size`, `box_padding`) are what get saved in the workflow. Plug the output into **VHS Video Combine** or native **Create Video** + **Save Video**. You do not have to pick output file paths.

Give the node a word-timed JSON file (or paste / connect the JSON), pick a caption preset, and it burns styled Advanced SubStation Alpha captions onto the frames with ffmpeg/libass.

**Fonts:** the default presets use [Montserrat](https://fonts.google.com/specimen/Montserrat) and [Archivo Black](https://fonts.google.com/specimen/Archivo+Black). Both are bundled in `web/fonts/` for the editor preview; for the burn itself libass uses fonts installed on the machine and falls back to a default if one is missing. You can set **font_name** to `Arial` or any installed font, or pass **fontsdir** to a folder of `.ttf` files (point it at `web/fonts` to use the bundled ones).

### Interactive graph (recommended)

1. **Load the video**
   - Native **Load Video** (files in the ComfyUI `input` folder) → **Get Video Components** (images, audio, fps), or
   - **Load Video (Path)** from Video Helper Suite (full path to an MP4).
2. **Burn Captions** — connect `images`, `audio`, and `fps` (default 25). Connect `words` from Load Sequence / Fix Words (recommended), or set **words_spec** to the word-timed JSON (a file path; optional `:offset` suffix, or use **time_offset**). Default preset is **Spotlight**. Optional: connect a **Caption Style** node for colours, outline, box, keywords, or a `words_json` STRING socket. Do not fill **words_spec** *and* connect **words_json** — the node raises `words_json is connected; clear words_spec`.
3. **Place the caption (visual editor)** — see [Visual caption editor](#visual-caption-editor) below.
4. **Save / preview** — **Video Combine** (VHS: 25 fps, `video/h264-mp4`, audio, filename prefix, preview on) or native **Create Video** + **Save Video**.

Audio is passed through unchanged. Temp `.ass` files are written under ComfyUI’s temp directory and deleted after the burn. Rendering is a streaming ffmpeg pipe (`rawvideo` → `ass` filter → `rawvideo`), so a third copy of the video is not written to disk.

### Visual caption editor

The **Burn Captions** node shows a 9:16 canvas (neutral 1080×1920 placeholder until a real frame is loaded) with a sample caption line drawn in the **current preset style** (font, case, colours, Hormozi palette / active word, outline, shadow, and box if the style has one). Changing the **preset** dropdown — or widgets on a connected **Caption Style** node — updates the overlay immediately; you do not need to Queue for that.

1. Leave **preview** off if you only want to sketch placement on the placeholder.
2. To load a real still: turn **preview** on, set **preview_frame** (slider, 0 = first frame), and queue the graph once. The node burns only that frame, using the caption at that timestamp (or the first caption line if none falls on that frame), and sends the still to the editor. The editor does **not** attach a video player under the node (a PNG still must not be published as `ui.images` on a node that also returns VIDEO).
3. Drag the caption to set **pos_x_pct** (horizontal centre) and **anchor_pct** (vertical, percent from the top). Drag the yellow handle to set **font_size**. If the effective style has a background box, **box_padding** and a green handle appear; they stay hidden when the box is off.
4. Editing those widgets in the node panel updates the overlay immediately. Dragging updates the widgets immediately. Saved values are the widget values (they serialize with the workflow).
5. Turn **preview** off and queue again for the full clip. Queue preview once more after a drag if you want the still itself to match the new placement (the overlay moves live; the pixels under it are from the last preview run).

Colours, outline, box on/off, and keywords are set on **Caption Style** (or the preset). The editor also reads those values live when a Caption Style node is connected.

Do not connect both an **IMAGE** batch and a **VIDEO** input at the same time; the node raises `images and video are both connected; use one`.

### Preview mode

| Widget | Role |
| --- | --- |
| preview | `false` (default): burn every frame. `true`: burn only `preview_frame` and refresh the editor still. |
| preview_frame | Frame index (slider). Clamped to the batch length. |


### Caption style presets

The default preset is **Spotlight**. Type is sized for a 1080×1920 phone. Override `font_size` if you want to go bigger or smaller. When the frame size is different, libass scales from that PlayRes.

| Preset | Look |
| --- | --- |
| Classic white outline | Bold white text, thick black outline, active word scales up |
| Hormozi bold uppercase | Huge uppercase captions; the spoken word cycles lime, yellow and red |
| Spotlight | Uppercase line; only the spoken word is lit in yellow, the others stay visible but dim to grey |

Presets live in [`captions/presets/captions.json`](captions/presets/captions.json) and can be extended: add a new object to the `presets` array (give it a unique `name` and `id`) and restart ComfyUI / rerun the CLI. Fields you omit fall back to the built-in defaults in `CaptionStyle`.

More styles (Yellow highlight, Boxed, Punch, Karaoke Sweep, and others) live in [`examples/extra_presets.json`](examples/extra_presets.json). They are **not** loaded by default. To use them, pass `--presets-file examples/extra_presets.json` or copy the entries you want into `captions/presets/captions.json` and restart ComfyUI.

On every node, empty strings and `from preset` / `0` / `-1` mean “keep the preset value”.

#### Palette and keywords

Hormozi cycles the active-word colour through a **highlight palette** (lime, yellow, red by default) and keeps numbers, currency and percentages emphasised even when they are not the spoken word. Classic and Spotlight stay on a single highlight colour.

- `highlight_palette` — colours for the spoken word, e.g. `#C6FF00,#FFD400,#FF3B30`
- `palette_cycle` — `word` or `group`
- `keywords` — words always emphasised (case and punctuation insensitive)
- `keyword_colour`, `keyword_scale` — colour and size (e.g. `110`) for those words
- `auto_keywords_numbers` — also emphasise tokens such as `42`, `1,400`, `$5`, `3%`

### ComfyUI nodes

#### Burn Captions (main node)

| Socket / widget | Type | Role |
| --- | --- | --- |
| images | IMAGE | Frame batch to caption |
| fps | FLOAT | Frame rate (default 25) |
| words | WORDS | Optional. From Load Sequence / Load Words / Fix Words. Wins over words_spec and words_json. |
| words_spec | STRING | Legacy: path to a words.json file (optional `:offset` / `@offset` suffix). Alias: `words_file`. |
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

#### Caption Style

Standalone preset + override node that outputs an `ASS_STYLE` you can reuse on several **Burn Captions** nodes. Colour, outline, box, letter case, animation, palette and keywords live here . Position and type size can also be set here, or on Burn Captions via the visual editor (Burn Captions widgets win when they are not “use preset”).

#### Legacy file-based nodes

Kept so existing workflows keep working, under **ShortsKit/Captions/legacy**:

- **Words JSON to ASS (Legacy)** — writes a `.ass` file to a path you choose.
- **Burn ASS Subtitles (Legacy)** — burns that `.ass` onto a video file path (or VHS Filenames). Audio is copied. `ffmpeg_path` is optional; empty means auto-detect.

### CLI

```bash
# List presets
python shortskit_cli.py presets

# Build a styled ASS file from one or more word-timed JSON files
python shortskit_cli.py build \
  --words a.json:0.0 b.json:3.48 \
  --out ep.ass \
  --preset "Spotlight"

# Burn it onto a video file
python shortskit_cli.py burn --video in.mp4 --ass ep.ass --out out.mp4

# Compute start offsets for a concatenated timeline with 0.2 s crossfades
python shortskit_cli.py offsets --durations 3.68,7.56,6.10 --crossfade 0.2

# Contact sheet of every preset on one frame
python shortskit_cli.py preview \
  --video in.mp4 --words s02.words.json --time 2.35 \
  --all-presets --out presets_sheet.png
```

Windows paths with a drive letter are fine (`C:\subs\s02.words.json:3.48`). The offset is the numeric suffix after the last colon (or after `@`).

### words.json format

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

### Position

PlayRes is **1080×1920** (portrait). The default vertical position is around **78–80%** of the frame height, so the line sits in the lower-middle — typically on the chest of a talking-head character, not over the face, and above the usual TikTok / Reels / Shorts bottom UI. Change it with **anchor_pct** (or by dragging in the visual editor). **pos_x_pct** is the horizontal centre of the line (50 = centred). When it is not 50, the events use an ASS `\pos` tag. Alignment is otherwise bottom-centre with side margins. libass scales this layout when the frame size is different.

### Compatibility with older workflows

Graphs saved with ShortsCaptions v0.2 and later should still load: the required widget is still named **words_spec**, and the old style-override widgets remain on Burn Captions but are hidden in the UI (saved values are still applied). Colour and box toggles now belong on **Caption Style** for new graphs. New widgets (`pos_x_pct`, `preview`, `preview_frame`, optional `words_file` alias) were appended so existing `widgets_values` arrays stay aligned. If a very old graph looks mis-wired, re-set the words path and the Caption Style node.

## Motion

Camera-style motion and overlay graphics for vertical shorts.

- **Animated Zoom** gives a talking-head clip a slow eased push-in and an optional punch-in on a chosen frame, the classic "zoom on the key word" edit.
- **Animated Icons** makes icons pop, slide or drop in on spoken words, keep moving (float, bob, wiggle, pulse, orbit) and leave.
- **Animated Counter** counts a number from A to B (`0 → 42 machines`, `$1,400`, `3%`) with a pop and an optional colour shift.
- **Kinetic Text** slams, slides or letter-staggers a word or short phrase in, shakes on impact, holds and exits.
- **Cost Bar** draws 1-3 bars on a rounded card (`CPU used 3%` vs `Billed 100%`) that fill one after another.


#### Animated Zoom (`ShortsAnimatedZoom`)

Input: an `IMAGE` batch (video frames, for example from Video Helper Suite *Load Video*).
Output: the zoomed `IMAGE` batch at the same size, plus `zoom_curve` (a `frame:zoom` string, handy for debugging).

| Input | Default | What it does |
|---|---|---|
| `zoom_start` | 1.0 | Zoom on the first frame (1.0 = full frame). |
| `zoom_end` | 1.08 | Zoom on the last frame (1.08 = 8 % closer). |
| `easing` | linear | `linear`, `ease_in`, `ease_out`, `ease_in_out` for the start→end move. |
| `center_x`, `center_y` | 0.5, 0.5 | Focus point, normalised (0.5 = middle). The window is clamped so it never leaves the frame. |
| `punch_frame` | -1 | Frame index where a punch-in starts. -1 = off. Frame = seconds × fps. |
| `punch_zoom` | 1.25 | Extra zoom at the punch peak, multiplied on top of the push-in. |
| `punch_attack_frames` | 3 | Frames from `punch_frame` to the peak (fast ease-out). |
| `punch_release_frames` | 8 | Frames to ease back to the push-in after the peak (smooth ease-in-out). |
| `words`, `punch_word`, `fps` | –, empty, 25 | Optional: a spoken word for the punch-in instead of `punch_frame` (needs `words`; `fps` turns its time into a frame). |
| `interpolation` | bicubic | `bicubic` or `bilinear` resampling. |
| `chunk_size` | 16 | Frames processed at once on the GPU. Lower it if you run out of VRAM. |

Zoom values are 1.0 or more (zooming out would need padding). Frames whose zoom is exactly 1.0 are passed through untouched.

Example: [`examples/animated_zoom_workflow.json`](examples/animated_zoom_workflow.json) (see [Example workflows](#example-workflows)).

### Overlay nodes (Icons, Counter, Kinetic Text, Cost Bar)

All four share the same outputs and canvas inputs:

| Output | What it is |
|---|---|
| `composite` | The overlay drawn on the `images` input (or the overlay alone on black when nothing is connected). |
| `overlay` | The overlay colours as an `IMAGE` batch. |
| `mask` | Its alpha as a `MASK` batch. Feed `overlay` + `mask` into *ImageCompositeMasked* or a layer timeline to stack several overlays. |

| Common input | Default | What it does |
|---|---|---|
| `images` (optional) | – | Footage to draw on. Width, height and frame count follow it. |
| `width`, `height` | 1080, 1920 | Canvas size when `images` is not connected. |
| `fps` | 25 | Frame rate used to turn frames into seconds. |
| `frames` | 0 | 0 = frame count of `images` (or until the animation ends). |
| `time_offset` | 0 | Seconds of the timeline at frame 0, to reuse a full-episode timeline on one sequence. |
| `easing` | per node | `linear`, `ease_out_cubic`, `ease_out_back` (overshoot), `ease_in_out`. |
| `font` / `font_path` | per node | Bundled *Archivo Black*, *Montserrat Bold* or *Poppins ExtraBold* (SIL OFL 1.1, see `web/fonts/`), or any .ttf/.otf path. |
| `words` (optional) | – | WORDS from Load Sequence / Fix Words, for the word-keyed fields. Wins over `words_json`. |
| `overlay_outputs` | True | False returns a 1-frame blank `overlay`/`mask` to save RAM when only `composite` is used (a 225-frame 1080x1920 overlay is several GB as float). |

Positions `x`, `y` are the element centre in % of the canvas. All times are in seconds.

#### Animated Icons (`ShortsAnimatedIcons`)

**Visual editor.** Connect **Load Sequence** to the node (its `images`, or its `words` through Fix Words) and the editor shows the real video under a time slider, the transcript as word chips, and the list of icons:

1. **Scrub** the slider (or press ▶) to move through the sequence. The frame at that time is shown with only the icons that are on screen at that moment, in their entrance / idle / exit state, computed with the same formulas and timings as the render. The word being spoken is outlined in blue.
2. **Click a word** to jump there. **Double-click a word** (or press **+ add icon** at the current time) to add an icon that appears on that word.
3. Click the icon thumbnail to pick another icon from the icon folder.
4. Press the green **in:** button and click the word where the icon appears, or the red **out:** button and click the word where it leaves (**to end** keeps it until the clip ends). Selecting an icon in the list moves the slider to its entrance.
5. **Drag** the icon on the frame to move it; drag the yellow square to resize it. An icon that is not on screen at the current time is drawn faded when selected, so it can still be placed.
6. Choose the entrance, idle and exit moves in the three menus.

Frames come from the sequence file: a low-res strip loads first so scrubbing is instant, then the exact frame replaces it when you stop (frames are cached on disk in ComfyUI's temp folder and in memory). Without Load Sequence upstream, the editor says so and still works on the words from `words_json`. The editor only writes `timeline_json` (tick **show JSON** to see or edit it by hand); nothing is queued. `icon_dir` is a dropdown of the configured icon folders (`auto` searches all of them).

`timeline_json` is a list of items. Words come from the `words` input, or `words_json` (legacy: a Whisper `words.json` as inline JSON, an absolute path, or a path relative to ComfyUI's `input/` folder).

| Key | Default | What it does |
|---|---|---|
| `icon` | required | File name with or without `.png`. Searched in `icon_dir`, the configured icon folders (`input/icons`, `input/vera/icons`), `input/`, then the pack's `icons/`. |
| `start` / `word` | required (one) | Appear time in seconds, or a spoken word (`"42"`, `"control planes"`, `"billed#2"`). A missing word uses the closest spoken word with a warning. `nth` picks a later occurrence, `offset` shifts it (default −0.08 s so the icon lands with the word). |
| `end` / `end_word` / `duration` | clip end | When the exit starts. `end_offset`, `end_nth` work like `offset`, `nth`. |
| `x`, `y` | 50, 30 | Centre in %. |
| `size` | 180 | Icon width in px. |
| `in` | pop | `pop`, `slide`, `drop` (falls with a bounce), `fade`, `none`. `from`: `left`/`right`/`top`/`bottom` for `slide`. |
| `idle` | float | `none`, `float`, `bob`, `wiggle`, `pulse`, `orbit`. `idle_amp` scales it. |
| `out` | fade | `fade`, `shrink`, `slide`, `none`. `to` sets the slide direction. |
| `in_dur`, `out_dur` | 0.35, 0.3 | Entrance / exit length. |
| `count`, `spacing`, `stagger` | 1, 22, 0.12 | Repeat the icon in a row `spacing` % apart, each `stagger` s later (three servers popping one by one). |
| `rotation`, `phase` | 0, auto | Base tilt in degrees; idle phase so neighbours do not move in sync. |

```json
[
  {"icon": "fa-server-plate", "word": "nodes", "end_word": "42", "count": 3, "spacing": 22,
   "x": 50, "y": 39, "size": 170, "in": "pop", "idle": "bob", "out": "shrink"},
  {"icon": "fa-credit-card-plate", "word": "billed", "x": 50, "y": 39, "size": 230,
   "in": "pop", "idle": "wiggle", "out": "shrink"}
]
```

The pack ships no icons; put your own PNGs in `input/icons` (or add folders to `icon_dirs` in `shortskit.config.json`, see [Configuration](#configuration)). Check the licence of any icon set you use; the demo image above uses [Font Awesome Free](https://fontawesome.com) icons (see [Credits](#credits-and-licences)).

#### Animated Counter (`ShortsAnimatedCounter`)

`start_value` → `end_value` with `decimals`, `prefix`, `suffix`, `thousands_separator`. It appears at `count_start`, counts for `count_duration` with `easing`, does a scale bounce on landing when `pop` is on, and fades from `color` to `end_color` over the last 40 % of the count when `color_shift` is on. `end_time` = fade-out time (−1 = stays).

#### Kinetic Text (`ShortsKineticText`)

`text` (a new line makes a second row) enters at `start` over `enter_duration`:

- `slam`: scales from `slam_scale` (2.0) to 1.0 with overshoot.
- `slide`: slides in from `from_dir`.
- `stagger`: pops in letter by letter, `stagger` seconds apart.

`shake` adds a short decaying shake on impact (`shake_strength` px). At `end_time` it leaves with `exit` (`fade`, `slide`, `shrink`, `none`) over `exit_duration`.

#### Cost Bar (`ShortsCostBar`)

`bars_json`: 1–3 bars, each `{"label", "value", "suffix", "prefix", "decimals", "color"}`, or a fixed `"amount"` string instead of the counting number. Bars fill to `value / max_value` over `fill_duration`, `stagger` seconds apart, on a white rounded card (`panel`). Layout: `panel_width` (% of width), `bar_height`, `gap`, `corner_radius`. Default colours: ink `#14141C`, track `#E6E6EA`, green `#2EAA5A`, red `#E5484D`.

## Cards

All cards share the Vera look: Poppins, white face, ink outline with a white rim, a hard offset shadow, and an accent colour (`accent`: `auto` = the card's default, or `yellow`, `green`, `red`, `ink`, `white`, `#RRGGBB`). Sizes are designed for a 1080-wide canvas and follow the canvas width. Optional `icon` fields take an icon from the icon folders (`fa-server-plate`) or an emoji (`emoji:🔥`); emoji need a colour emoji font on the machine (Segoe UI Emoji on Windows), otherwise the icon is skipped with a warning.

### Static cards and Animated Icons

Story Card and Alert Card output `image` + `mask` (the trimmed card, `mask` = opacity, 1 = card) and `card` (type `SHORTS_CARD`). Connect `card` to one of the four new `card_1`..`card_4` inputs of **Animated Icons**: the card then shows first in the editor's icon picker as `card:1`..`card:4` with a thumbnail, and is placed, timed and animated like an icon (`"icon": "card:1"` in `timeline_json`). Without a `size`, the card keeps its own width. Run Timer also has a `card` output, and **Card from Image** turns any picture into a card (keep `invert_mask` on for Load Image masks, where 1 = transparent).

### Motion cards

Run Timer, Invoice, Before / After, Checklist, Series + Progress and Team Chat output `composite` / `overlay` / `mask` and take the same optional inputs as Cost Bar and Counter: `images`, `overlay_outputs`, `words`, `start_word`, `end_word`. Placement: `x`, `y` (centre, % of the canvas), `scale`, `anim_in` (pop, slide, drop, fade, none) and `anim_out` (fade, shrink, slide, none) with the Animated Icons easing. Default positions sit inside the TikTok safe zone: below the top 240 px, above Vera's head (~880 px), away from the right rail. Every word field uses the fuzzy lookup (closest word + a warning on the node); without a connected transcript, word fields are ignored with a warning and the seconds widgets are used.

| Card | Content | Timing |
| --- | --- | --- |
| Run Timer | `start_clock` (`FRI 23:00`), `hours`, `label` (`billed: {h}h`) | clock runs from `start_word` to `end_word` (or `count_duration`); `hold_word` = when it leaves; `mode = static` gives one card image |
| Invoice Card | `header`, `meta_left/right`, `lines` (`Control planes x14 = $1,022 @ control`), `total`, `stamp_text` | each line on its `@ word` (else `line_stagger`), total on `total_word`, stamp on `stamp_word` |
| Before / After | `title`, before / after label, value, unit; `mode` split or reveal | AFTER appears on `reveal_word` (else `reveal_delay`) |
| Checklist | `title`, `items` (`Share clusters @ share`, 3-5 lines) | each box ticks on its word (else `tick_stagger`) |
| Series + Progress | `series`, `episode`, `chapters` (`BILL\|FIX`) | `chapter_words` = words where chapters 2, 3... start; empty = linear over the clip |
| Team Chat | `messages` (`A: did you see the invoice? @ invoice`, 2-4 lines) | each bubble on its word (else `bubble_stagger`) |

[`examples/cards_workflow.json`](examples/cards_workflow.json) chains Load Sequence (ep04/s03), Fix Words (`built=billed`), Story + Alert cards, Animated Icons (cards), Invoice, Checklist, Series + Progress and Save mp4. It is generated by [`examples/build_cards_workflow.py`](examples/build_cards_workflow.py); [`docs/build_cards_sheet.py`](docs/build_cards_sheet.py) renders `docs/cards.png` with the node code.

### Example workflows

The `animated_*`, `kinetic_text` and `cost_bar` workflows in [`examples/`](examples) are Load Video, node, Video Combine graphs. They are generated by [`examples/build_motion_examples.py`](examples/build_motion_examples.py) (`python examples/build_motion_examples.py [words.json]`). [`sequence_pipeline_workflow.json`](examples/sequence_pipeline_workflow.json) is generated by [`examples/build_sequence_pipeline.py`](examples/build_sequence_pipeline.py).

## Development

```bash
cd ComfyUI-ShortsKit
python -m pytest tests
```

The motion tests need `torch`, `numpy` and `Pillow`; without them only the caption tests run. The core code in `captions/`, `motion/`, `cards/` and `common/` does not import ComfyUI; the `nodes.py` files are the thin ComfyUI wrappers and the root `__init__.py` registers all four groups. Modules use relative imports, so the folder must be imported as a package (which ComfyUI does). `python shortskit_cli.py --help` runs the caption CLI without ComfyUI.

## Credits and licences

- This pack: MIT, see [LICENSE](LICENSE). Copyright (c) 2026 William Lotfi.
- Bundled fonts in `web/fonts/` (Archivo Black, Montserrat, Poppins): SIL Open Font License 1.1, with the licence texts next to the font files.
- The icons in the demo image (`docs/motion_icons.png`) are from [Font Awesome Free](https://fontawesome.com) by Fonticons, Inc., licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The pack itself ships no icons; icons you load are subject to their own licences.
