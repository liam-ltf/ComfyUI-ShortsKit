// Visual timeline editor for the Animated Icons node.
// - Word chips from the upstream Load Sequence / Load Words (+ Fix Words) via /shortskit/words.
// - A time slider over the sequence: the real frame at t (/shortskit/still, snapped to a frame and
//   cached) behind the icons, a low-res strip (/shortskit/strip) while scrubbing or playing.
// - Only icons on screen at t are drawn, with their in/idle/out state computed by the same formulas
//   and numbers as the render (shortskit_anim.js + /shortskit/anim_spec), on timings resolved by
//   the server exactly like the node does (/shortskit/icons_preview).
// Nothing is queued: the editor only rewrites the timeline_json widget.

import {
  app,
  chainCallback,
  el,
  fetchWords,
  getJson,
  hideWidget,
  iconUrl,
  postJson,
  setWidgetValue,
  showWidget,
  stillUrl,
  stripUrl,
  traceSequence,
  traceWords,
  upstreamNode,
  widget,
  widgetValue,
} from "./shortskit_shared.js";
import { DEFAULT_PARAMS, itemState } from "./shortskit_anim.js";
import { cardEntries, isCardName } from "./shortskit_cards.js";
import {
  findWordIndex,
  liveItem,
  localResolve,
  normalizeToken,
  occurrenceOf,
  parseTimeline,
  serializeTimeline,
  wordIndexAt,
} from "./shortskit_timeline.js";

const IN_ANIMS = ["pop", "slide", "drop", "fade", "none"];
const IDLE_ANIMS = ["none", "float", "bob", "wiggle", "pulse", "orbit"];
const OUT_ANIMS = ["fade", "shrink", "slide", "none"];
const CANVAS_W = 190;
const CANVAS_H = 338;
const EDITOR_H = 610;
const STILL_WIDTH = 360;
const STRIP_STEP = 0.5;
const STRIP_WIDTH = 180;
const EXACT_DELAY_MS = 110;
const MAX_CLIENT_STILLS = 120;

let animSpecPromise = null;
function loadAnimSpec() {
  if (!animSpecPromise) {
    animSpecPromise = getJson("/shortskit/anim_spec").then((data) => (data && data.params ? data.params : DEFAULT_PARAMS));
  }
  return animSpecPromise;
}

function selectBox(values, value, onChange, title) {
  const select = el("select", "font-size:11px;max-width:74px;background:#222;color:#ddd;border:1px solid #444;border-radius:4px;");
  select.title = title;
  for (const v of values) {
    const option = el("option", "", v);
    option.value = v;
    select.appendChild(option);
  }
  select.value = value;
  select.onchange = () => onChange(select.value);
  select.onpointerdown = (event) => event.stopPropagation();
  return select;
}

function setStartWord(item, words, index) {
  delete item.start;
  item.word = normalizeToken(words[index].word) || words[index].word;
  const nth = occurrenceOf(words, index);
  if (nth > 1) {
    item.nth = nth;
  } else {
    delete item.nth;
  }
}

function setEndWord(item, words, index) {
  delete item.end;
  delete item.duration;
  item.end_word = normalizeToken(words[index].word) || words[index].word;
  const nth = occurrenceOf(words, index);
  if (nth > 1) {
    item.end_nth = nth;
  } else {
    delete item.end_nth;
  }
}

function fmt(t) {
  return `${Math.max(0, t).toFixed(2)} s`;
}

function setupIconsEditor(node) {
  const state = {
    items: [],
    words: [],
    resolved: [],
    params: DEFAULT_PARAMS,
    previewNote: "",
    selected: -1,
    pick: null,
    icons: [],
    iconMap: new Map(),
    cards: [],
    cardMap: new Map(),
    cardKey: "",
    images: new Map(),
    sequence: null,
    seqKey: "",
    info: null,
    strip: null,
    stills: new Map(),
    exact: null,
    t: 0,
    playing: false,
    sourceKey: "",
    parseError: "",
    drag: null,
    pickerFor: -1,
    writing: false,
  };
  loadAnimSpec().then((params) => {
    state.params = params;
    draw();
  });

  const timeline = widget(node, "timeline_json");
  hideWidget(timeline);

  const wrap = el("div", "display:flex;flex-direction:column;gap:6px;width:100%;font-size:12px;user-select:none;position:relative;");
  const top = el("div", "display:flex;gap:6px;align-items:center;");
  const status = el("div", "flex:1;font-size:11px;opacity:0.8;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;");
  const refreshBtn = el("button", "font-size:11px;padding:1px 6px;", "↻");
  refreshBtn.title = "Reload words, frames and icons";
  top.append(status, refreshBtn);

  const chips = el("div", "display:flex;flex-wrap:wrap;gap:3px;max-height:78px;overflow:auto;padding:2px;border-radius:6px;background:rgba(0,0,0,0.2);");
  const mid = el("div", "display:flex;gap:8px;align-items:flex-start;");
  const left = el("div", `display:flex;flex-direction:column;gap:4px;width:${CANVAS_W}px;flex:none;`);
  const dpr = window.devicePixelRatio || 1;
  const canvas = el("canvas", `width:${CANVAS_W}px;height:${CANVAS_H}px;border-radius:6px;background:#111;touch-action:none;cursor:grab;`);
  canvas.width = Math.round(CANVAS_W * dpr);
  canvas.height = Math.round(CANVAS_H * dpr);
  canvas.title = "Drag an icon to move it. Drag the yellow square to resize the selected icon.";
  const timeRow = el("div", "display:flex;gap:4px;align-items:center;");
  const playBtn = el("button", "font-size:11px;padding:0 6px;width:26px;", "▶");
  playBtn.title = "Play / pause the preview (low-res frames while playing)";
  const slider = el("input", "flex:1;min-width:0;");
  slider.type = "range";
  slider.min = "0";
  slider.max = "1";
  slider.step = "0.04";
  slider.value = "0";
  slider.title = "Scrub through the sequence";
  timeRow.append(playBtn, slider);
  const timeLabel = el("div", "font-size:11px;opacity:0.85;text-align:center;font-variant-numeric:tabular-nums;", "0.00 s");
  left.append(canvas, timeRow, timeLabel);
  const list = el("div", `flex:1;display:flex;flex-direction:column;gap:4px;max-height:${CANVAS_H + 40}px;overflow:auto;`);
  mid.append(left, list);

  const footer = el("div", "display:flex;gap:8px;align-items:center;flex-wrap:wrap;");
  const addBtn = el("button", "font-size:11px;padding:2px 8px;", "+ add icon");
  addBtn.title = "Add an icon on the word spoken at the slider time";
  const jsonToggle = el("label", "font-size:11px;opacity:0.8;display:flex;gap:4px;align-items:center;");
  const jsonBox = el("input");
  jsonBox.type = "checkbox";
  jsonToggle.append(jsonBox, document.createTextNode("show JSON"));
  const hint = el("div", "font-size:11px;opacity:0.7;flex:1;min-width:140px;");
  footer.append(addBtn, jsonToggle, hint);

  const picker = el(
    "div",
    "display:none;position:absolute;left:0;right:0;top:24px;max-height:300px;overflow:auto;z-index:5;" +
      "background:#1d1d1d;border:1px solid #555;border-radius:8px;padding:6px;",
  );
  const pickerFilter = el("input", "width:100%;margin-bottom:6px;font-size:11px;");
  pickerFilter.placeholder = "filter icons...";
  const pickerGrid = el("div", "display:grid;grid-template-columns:repeat(auto-fill,minmax(62px,1fr));gap:4px;");
  picker.append(pickerFilter, pickerGrid);

  wrap.append(top, chips, mid, footer, picker);
  node.addDOMWidget("timeline_editor", "timeline_editor", wrap, {
    serialize: false,
    getMinHeight: () => EDITOR_H,
    getMaxHeight: () => EDITOR_H,
    getHeight: () => EDITOR_H,
  });
  for (const item of [wrap, canvas, list, chips, picker, slider]) {
    item.addEventListener("pointerdown", (event) => event.stopPropagation());
    item.addEventListener("wheel", (event) => event.stopPropagation(), { passive: true });
  }

  // ---- timeline <-> widget -------------------------------------------------

  function readTimeline() {
    try {
      state.items = parseTimeline(widgetValue(node, "timeline_json", "[]"));
      state.parseError = "";
    } catch (err) {
      state.parseError = `timeline_json is not valid JSON (${err.message}). Fix it with "show JSON" or remove it.`;
      state.items = [];
    }
    if (state.selected >= state.items.length) {
      state.selected = state.items.length - 1;
    }
  }

  function commit() {
    state.writing = true;
    setWidgetValue(node, "timeline_json", serializeTimeline(state.items));
    state.writing = false;
    requestPreview();
    renderAll();
  }

  // ---- resolved timings (same as the render) ----------------------------------

  let previewTimer = null;
  let previewSeq = 0;
  function requestPreview(immediate = false) {
    // Local resolution right away so the canvas never lags, then the server's exact one.
    state.resolved = localResolve(state.items, state.words, clipEnd());
    draw();
    clearTimeout(previewTimer);
    previewTimer = setTimeout(async () => {
      const ticket = ++previewSeq;
      const data = await postJson("/shortskit/icons_preview", {
        timeline: serializeTimeline(state.items),
        words: state.words.length ? { words: state.words } : null,
        clip_end: clipEnd(),
      });
      if (ticket !== previewSeq) {
        return;
      }
      if (Array.isArray(data.items) && !data.error) {
        state.resolved = data.items;
        state.previewNote = (data.warnings || []).join(" ");
      } else {
        state.previewNote = data.error ? `Preview: ${data.error}` : "";
      }
      renderRows();
      draw();
    }, immediate ? 0 : 160);
  }

  function clipEnd() {
    return state.info?.duration || null;
  }

  function resolvedFor(src) {
    return state.resolved.filter((r) => r.src === src);
  }

  // ---- words ----------------------------------------------------------------

  async function loadWords(force = false) {
    const source = traceWords(node);
    const key = JSON.stringify(source?.params || null);
    if (!force && key === state.sourceKey) {
      return;
    }
    state.sourceKey = key;
    if (!source) {
      state.words = inlineWords();
      status.textContent = state.words.length
        ? `${state.words.length} words from words_json (connect Load Sequence for frames)`
        : "Connect words (Load Sequence / Load Words) to pick words.";
      requestPreview();
      renderAll();
      return;
    }
    const data = await fetchWords(source);
    state.words = Array.isArray(data.words) ? data.words : [];
    const where = source.kind === "sequence" ? `${source.params.episode}/${source.params.sequence}` : source.params.file;
    status.textContent = data.error ? data.error : `${where} · ${state.words.length} words`;
    requestPreview();
    renderAll();
  }

  function inlineWords() {
    const text = String(widgetValue(node, "words_json", "")).trim();
    if (!text.startsWith("{") && !text.startsWith("[")) {
      return [];
    }
    try {
      const data = JSON.parse(text);
      return (Array.isArray(data) ? data : data.words || []).filter((w) => w && w.word != null && w.start != null);
    } catch (_err) {
      return [];
    }
  }

  // ---- icons ----------------------------------------------------------------

  async function loadIcons() {
    const data = await getJson("/shortskit/icons", { dir: widgetValue(node, "icon_dir", "auto") || "auto" });
    state.icons = Array.isArray(data.icons) ? data.icons : [];
    state.iconMap = new Map(state.icons.map((icon) => [icon.name, icon]));
    status.title = data.note || "";
    renderAll();
  }

  // Cards connected to card_1..card_4 (thumbnails rendered by /shortskit/card_render from the
  // upstream card node's widgets; re-rendered when those widgets change).
  function refreshCards() {
    const entries = cardEntries(node, upstreamNode);
    const key = JSON.stringify(entries);
    if (key === state.cardKey) {
      return;
    }
    state.cardKey = key;
    state.cards = entries;
    state.cardMap = new Map(entries.map((entry) => [entry.name, entry]));
    renderAll();
  }

  function iconImage(name) {
    let url = null;
    if (isCardName(name)) {
      url = state.cardMap.get(String(name))?.url || null;
    } else {
      const icon = state.iconMap.get(String(name || "").replace(/\.png$/i, ""));
      url = icon ? iconUrl(icon.dir, icon.file) : null;
    }
    if (!url) {
      return null;
    }
    let img = state.images.get(url);
    if (!img) {
      img = new Image();
      img.onload = () => draw();
      img.src = url;
      state.images.set(url, img);
    }
    return img;
  }

  // ---- sequence frames -------------------------------------------------------

  function fps() {
    return state.info?.fps || 25;
  }

  function frameKey(t) {
    return Math.round(t * fps());
  }

  async function checkSequence(force = false) {
    const seq = traceSequence(node);
    const key = JSON.stringify(seq);
    if (!force && key === state.seqKey) {
      return;
    }
    state.seqKey = key;
    state.sequence = seq;
    state.info = null;
    state.strip = null;
    state.exact = null;
    state.stills = new Map();
    if (!seq) {
      updateSlider();
      draw();
      return;
    }
    const info = await getJson("/shortskit/sequence_info", seq);
    if (key !== state.seqKey) {
      return;
    }
    if (info.error) {
      state.info = { error: info.error };
      draw();
      return;
    }
    state.info = info;
    updateSlider();
    requestPreview();
    requestExact();
    draw();
    const layout = await getJson("/shortskit/strip", { ...seq, step: STRIP_STEP, width: STRIP_WIDTH });
    if (key !== state.seqKey || layout.error) {
      return;
    }
    const img = new Image();
    img.onload = () => {
      if (key === state.seqKey) {
        state.strip = { layout, img };
        draw();
      }
    };
    img.src = stripUrl(seq, STRIP_STEP, STRIP_WIDTH, true);
  }

  let exactTimer = null;
  function requestExact() {
    clearTimeout(exactTimer);
    if (!state.sequence || !state.info || state.info.error || state.playing) {
      return;
    }
    exactTimer = setTimeout(() => loadExact(state.t), EXACT_DELAY_MS);
  }

  function loadExact(t) {
    const key = frameKey(t);
    const cached = state.stills.get(key);
    if (cached) {
      if (cached.complete && cached.naturalWidth) {
        state.exact = { key, img: cached };
        draw();
      }
      return;
    }
    const img = new Image();
    img.onload = () => {
      if (frameKey(state.t) === key) {
        state.exact = { key, img };
        draw();
      }
    };
    img.src = stillUrl(state.sequence, key / fps(), STILL_WIDTH);
    state.stills.set(key, img);
    if (state.stills.size > MAX_CLIENT_STILLS) {
      state.stills.delete(state.stills.keys().next().value);
    }
  }

  // ---- time ------------------------------------------------------------------

  function duration() {
    if (state.info?.duration) {
      return state.info.duration;
    }
    const last = state.words[state.words.length - 1];
    return last ? Number(last.end || last.start) + 0.5 : 10;
  }

  function updateSlider() {
    slider.max = String(duration());
    slider.step = String(1 / fps());
    slider.value = String(state.t);
    timeLabel.textContent = `${fmt(state.t)} / ${fmt(duration())}`;
  }

  function setTime(t, { exact = true } = {}) {
    const maxT = Math.max(0, duration() - 1 / fps());
    state.t = Math.min(Math.max(0, Number(t) || 0), maxT);
    updateSlider();
    renderChips();
    draw();
    if (exact) {
      requestExact();
    }
  }

  function jumpToItem(index) {
    const rs = resolvedFor(index);
    const item = state.items[index];
    let t = rs.length ? Math.min(...rs.map((r) => r.start)) : null;
    if (t == null && item) {
      const wi = findWordIndex(state.words, item.word, item.nth);
      t = item.start != null ? Number(item.start) : wi >= 0 ? Number(state.words[wi].start) : null;
    }
    if (t != null) {
      const inDur = Number(item?.in_dur ?? 0.35);
      const end = rs.length ? Math.max(...rs.map((r) => r.end)) : t + 1;
      setTime(Math.min(t + inDur + 0.04, Math.max(t, end - 0.05)));
    }
  }

  let lastFrame = 0;
  function tick(now) {
    if (!state.playing) {
      return;
    }
    const dt = lastFrame ? (now - lastFrame) / 1000 : 0;
    lastFrame = now;
    let t = state.t + dt;
    if (t >= duration() - 1 / fps()) {
      t = 0;
    }
    setTime(t, { exact: false });
    requestAnimationFrame(tick);
  }

  function setPlaying(on) {
    state.playing = on;
    playBtn.textContent = on ? "❚❚" : "▶";
    lastFrame = 0;
    if (on) {
      requestAnimationFrame(tick);
    } else {
      requestExact();
    }
  }

  // ---- drawing -------------------------------------------------------------

  function refSize() {
    if (state.info?.width) {
      return { w: state.info.width, h: state.info.height };
    }
    if (upstreamNode(node, "images")) {
      return { w: 1080, h: 1920 };
    }
    return { w: Number(widgetValue(node, "width", 1080)) || 1080, h: Number(widgetValue(node, "height", 1920)) || 1920 };
  }

  function layout() {
    const ref = refSize();
    const scale = Math.min(canvas.width / ref.w, canvas.height / ref.h);
    const fw = ref.w * scale;
    const fh = ref.h * scale;
    return { ox: (canvas.width - fw) / 2, oy: (canvas.height - fh) / 2, fw, fh, k: scale, ref };
  }

  function drawBackground(ctx, lay) {
    ctx.fillStyle = "#1e1e1e";
    ctx.fillRect(lay.ox, lay.oy, lay.fw, lay.fh);
    const key = frameKey(state.t);
    if (state.exact && state.exact.key === key) {
      ctx.drawImage(state.exact.img, lay.ox, lay.oy, lay.fw, lay.fh);
      return true;
    }
    if (state.strip) {
      const L = state.strip.layout;
      const i = Math.max(0, Math.min(L.count - 1, Math.round(state.t / L.step)));
      const sx = (i % L.cols) * L.tile_w;
      const sy = Math.floor(i / L.cols) * L.tile_h;
      ctx.drawImage(state.strip.img, sx, sy, L.tile_w, L.tile_h, lay.ox, lay.oy, lay.fw, lay.fh);
      return true;
    }
    return false;
  }

  function centeredText(ctx, lines, y0, color = "#bbb") {
    ctx.fillStyle = color;
    ctx.textAlign = "center";
    lines.forEach((line, i) => {
      ctx.font = `${(i === 0 ? 12 : 10) * dpr}px sans-serif`;
      ctx.fillText(line, canvas.width / 2, y0 + i * 16 * dpr);
    });
  }

  function drawIcon(ctx, lay, item, st, ghost) {
    const img = iconImage(item.icon);
    const w = item.size * lay.k * st.scale;
    ctx.save();
    ctx.globalAlpha = ghost ? 0.28 : st.alpha;
    ctx.translate(lay.ox + st.cx * lay.k, lay.oy + st.cy * lay.k);
    ctx.rotate((-st.rotation * Math.PI) / 180);
    if (img && img.complete && img.naturalWidth) {
      const h = w * (img.naturalHeight / img.naturalWidth);
      ctx.drawImage(img, -w / 2, -h / 2, w, h);
    } else {
      ctx.fillStyle = "#c33";
      ctx.fillRect(-w / 2, -w / 2, w, w);
    }
    ctx.restore();
  }

  // Drawn boxes (canvas px) of the copies of entry `src` at the current time, for hit tests.
  function boxesAt(src) {
    const lay = layout();
    const out = [];
    for (const r of resolvedFor(src)) {
      const item = liveItem(r, state.items[src]);
      const st = itemState(item, state.t, lay.ref.w, lay.ref.h, state.params);
      const visible = !!st;
      const s = st || { cx: (item.x / 100) * lay.ref.w, cy: (item.y / 100) * lay.ref.h, scale: 1 };
      const half = (item.size * lay.k * Math.max(0.3, s.scale)) / 2;
      out.push({ cx: lay.ox + s.cx * lay.k, cy: lay.oy + s.cy * lay.k, half, visible });
    }
    return out;
  }

  function draw() {
    const ctx = canvas.getContext("2d");
    const lay = layout();
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const hasFrame = drawBackground(ctx, lay);
    if (!state.sequence) {
      ctx.fillStyle = "rgba(0,0,0,0.55)";
      ctx.fillRect(lay.ox, lay.oy, lay.fw, lay.fh);
      centeredText(ctx, ["Connect Load Sequence", "to see frames", "(its images or words → this node)"],
        canvas.height / 2 - 20 * dpr, "#ffd27a");
    } else if (state.info?.error) {
      centeredText(ctx, ["Cannot read the sequence", String(state.info.error).slice(0, 40)], canvas.height / 2, "#ff8a80");
    } else if (!hasFrame) {
      centeredText(ctx, ["loading frame..."], canvas.height / 2);
    }
    // Icons on screen at t, in render order (sorted by start, like the node).
    for (const r of state.resolved) {
      const item = liveItem(r, state.items[r.src]);
      const st = itemState(item, state.t, lay.ref.w, lay.ref.h, state.params);
      if (st) {
        drawIcon(ctx, lay, item, st, false);
      } else if (r.src === state.selected) {
        const base = { cx: (item.x / 100) * lay.ref.w, cy: (item.y / 100) * lay.ref.h, scale: 1, rotation: 0, alpha: 1 };
        drawIcon(ctx, lay, item, base, true);
      }
    }
    state.handle = null;
    if (state.selected >= 0) {
      const boxes = boxesAt(state.selected);
      if (boxes.length) {
        const l = Math.min(...boxes.map((b) => b.cx - b.half));
        const rgt = Math.max(...boxes.map((b) => b.cx + b.half));
        const t = Math.min(...boxes.map((b) => b.cy - b.half));
        const btm = Math.max(...boxes.map((b) => b.cy + b.half));
        ctx.strokeStyle = boxes.some((b) => b.visible) ? "#ffd400" : "rgba(255,212,0,0.5)";
        ctx.setLineDash([4 * dpr, 3 * dpr]);
        ctx.lineWidth = 1.5 * dpr;
        ctx.strokeRect(l, t, rgt - l, btm - t);
        ctx.setLineDash([]);
        ctx.fillStyle = "#ffd400";
        ctx.fillRect(rgt - 5 * dpr, btm - 5 * dpr, 10 * dpr, 10 * dpr);
        state.handle = { x: rgt, y: btm };
        if (!boxes.some((b) => b.visible)) {
          ctx.font = `${10 * dpr}px sans-serif`;
          ctx.textAlign = "center";
          ctx.fillText("not on screen at this time", (l + rgt) / 2, Math.min(canvas.height - 6 * dpr, btm + 14 * dpr));
        }
      }
    }
  }

  // ---- pointer on the canvas -----------------------------------------------

  function pointer(event) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: ((event.clientX - rect.left) / rect.width) * canvas.width,
      y: ((event.clientY - rect.top) / rect.height) * canvas.height,
    };
  }

  function hitItem(p) {
    // Selected entry first (also when it is off screen and drawn as a ghost), then visible icons on top.
    if (state.selected >= 0 && boxesAt(state.selected).some((b) => Math.abs(p.x - b.cx) <= b.half && Math.abs(p.y - b.cy) <= b.half)) {
      return state.selected;
    }
    for (let i = state.resolved.length - 1; i >= 0; i -= 1) {
      const src = state.resolved[i].src;
      if (boxesAt(src).some((b) => b.visible && Math.abs(p.x - b.cx) <= b.half && Math.abs(p.y - b.cy) <= b.half)) {
        return src;
      }
    }
    return -1;
  }

  canvas.addEventListener("pointerdown", (event) => {
    const p = pointer(event);
    const h = state.handle;
    if (state.selected >= 0 && h && Math.abs(p.x - h.x) < 9 * dpr && Math.abs(p.y - h.y) < 9 * dpr) {
      const item = state.items[state.selected];
      state.drag = { mode: "size", index: state.selected, y0: p.y, x0: p.x, size0: Number(item.size ?? 180) };
    } else {
      const index = hitItem(p);
      if (index < 0) {
        return;
      }
      if (index !== state.selected) {
        state.selected = index;
        state.pick = null;
        renderAll();
      }
      const item = state.items[index];
      state.drag = { mode: "move", index, x0: p.x, y0: p.y, ix: Number(item.x ?? 50), iy: Number(item.y ?? 30) };
    }
    if (state.playing) {
      setPlaying(false);
    }
    canvas.setPointerCapture(event.pointerId);
    canvas.style.cursor = "grabbing";
    event.preventDefault();
  });

  canvas.addEventListener("pointermove", (event) => {
    if (!state.drag) {
      return;
    }
    const p = pointer(event);
    const lay = layout();
    const item = state.items[state.drag.index];
    if (!item) {
      return;
    }
    if (state.drag.mode === "move") {
      item.x = Math.round((state.drag.ix + ((p.x - state.drag.x0) / lay.fw) * 100) * 2) / 2;
      item.y = Math.round((state.drag.iy + ((p.y - state.drag.y0) / lay.fh) * 100) * 2) / 2;
    } else {
      // Diagonal drag: grow by the larger of the x / y movement, in reference px.
      const delta = Math.max(p.x - state.drag.x0, p.y - state.drag.y0) / lay.k;
      item.size = Math.max(16, Math.round((state.drag.size0 + delta * 2) / 2) * 2);
    }
    draw();
  });

  const endDrag = (event) => {
    if (!state.drag) {
      return;
    }
    state.drag = null;
    canvas.style.cursor = "grab";
    try {
      canvas.releasePointerCapture(event.pointerId);
    } catch (_err) {
      // already released
    }
    commit();
  };
  canvas.addEventListener("pointerup", endDrag);
  canvas.addEventListener("pointercancel", endDrag);

  // ---- chips, rows, picker -------------------------------------------------

  function renderChips() {
    chips.textContent = "";
    if (!state.words.length) {
      chips.appendChild(el("div", "opacity:0.6;font-size:11px;padding:2px 4px;", "No words yet."));
      return;
    }
    const item = state.items[state.selected];
    const si = item ? findWordIndex(state.words, item.word, item.nth) : -1;
    const ei = item?.end_word ? findWordIndex(state.words, item.end_word, item.end_nth) : -1;
    const now = wordIndexAt(state.words, state.t);
    state.words.forEach((w, index) => {
      const chip = el("button", "font-size:11px;padding:1px 5px;border-radius:10px;border:1px solid #555;background:#2a2a2a;color:#ddd;cursor:pointer;");
      chip.textContent = w.word;
      chip.title = `${Number(w.start).toFixed(2)} s · click: jump here · double-click: add an icon on this word`;
      if (index === si) {
        chip.style.borderColor = "#4caf50";
        chip.style.background = "#24452a";
      } else if (index === ei) {
        chip.style.borderColor = "#e5484d";
        chip.style.background = "#4a2224";
      } else if (si >= 0 && index > si && (ei < 0 || index < ei)) {
        chip.style.background = "#333a2a";
      }
      if (index === now) {
        chip.style.boxShadow = "0 0 0 2px #4aa3ff";
        chip.style.color = "#fff";
      }
      chip.onclick = () => chipClicked(index);
      chip.ondblclick = () => addItemAt(index);
      chips.appendChild(chip);
    });
  }

  function chipClicked(index) {
    const item = state.items[state.selected];
    if (item && state.pick) {
      if (state.pick === "start") {
        setStartWord(item, state.words, index);
      } else {
        setEndWord(item, state.words, index);
      }
      state.pick = null;
      commit();
      if (item.word && state.pick === null) {
        setTime(Number(state.words[index].start) + (findWordIndex(state.words, item.word, item.nth) === index ? 0.4 : 0));
      }
      return;
    }
    setTime(Number(state.words[index].start) + 0.01);
  }

  function newItem() {
    const first = state.icons[0]?.name || "fa-server-plate";
    return { icon: first, start: Number(state.t.toFixed(2)), x: 50, y: 35, size: 180, in: "pop", idle: "float", out: "fade" };
  }

  function addItemAt(wordIndex) {
    const item = newItem();
    if (wordIndex >= 0 && state.words[wordIndex]) {
      setStartWord(item, state.words, wordIndex);
    }
    state.items.push(item);
    state.selected = state.items.length - 1;
    state.pick = "end";
    commit();
    if (wordIndex >= 0) {
      setTime(Number(state.words[wordIndex].start) + 0.4);
    }
  }

  function wordLabel(item, which) {
    if (which === "start") {
      if (item.word) {
        const ok = findWordIndex(state.words, item.word, item.nth) >= 0 || !state.words.length;
        return { text: item.word + (item.nth > 1 ? `#${item.nth}` : ""), ok };
      }
      return { text: item.start != null ? `${Number(item.start).toFixed(2)}s` : "?", ok: true };
    }
    if (item.end_word) {
      const ok = findWordIndex(state.words, item.end_word, item.end_nth) >= 0 || !state.words.length;
      return { text: item.end_word + (item.end_nth > 1 ? `#${item.end_nth}` : ""), ok };
    }
    if (item.end != null) {
      return { text: `${Number(item.end).toFixed(2)}s`, ok: true };
    }
    return { text: item.duration != null ? `+${item.duration}s` : "clip end", ok: true };
  }

  function renderRows() {
    list.textContent = "";
    if (state.parseError) {
      list.appendChild(el("div", "color:#ff8a80;font-size:11px;", state.parseError));
      return;
    }
    if (!state.items.length) {
      list.appendChild(el("div", "opacity:0.7;font-size:11px;", "No icons yet. Double-click a word, or + add icon."));
    }
    state.items.forEach((item, index) => {
      const rs = resolvedFor(index);
      const visible = rs.some((r) => state.t >= r.start && state.t <= r.end);
      const row = el(
        "div",
        "display:flex;flex-direction:column;gap:3px;padding:4px;border-radius:6px;cursor:pointer;" +
          (index === state.selected ? "background:#3a3520;outline:1px solid #ffd400;" : "background:#242424;") +
          (visible || index === state.selected ? "" : "opacity:0.6;"),
      );
      row.onclick = () => {
        if (index !== state.selected) {
          state.selected = index;
          state.pick = null;
          renderAll();
          jumpToItem(index);
        }
      };
      const line1 = el("div", "display:flex;gap:4px;align-items:center;");
      const thumb = el("button", "width:28px;height:28px;padding:0;border:1px solid #555;border-radius:5px;background:#111;flex:none;");
      const img = iconImage(item.icon);
      if (img) {
        const t = el("img", "max-width:24px;max-height:24px;display:block;margin:auto;");
        t.src = img.src;
        thumb.appendChild(t);
      } else {
        thumb.textContent = "?";
        thumb.style.color = "#ff8a80";
      }
      thumb.title = "Choose icon";
      thumb.onclick = (event) => {
        event.stopPropagation();
        openPicker(index);
      };
      const name = el("div", "flex:1;font-size:11px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;", item.icon);
      if (isCardName(item.icon)) {
        const entry = state.cardMap.get(String(item.icon));
        name.textContent = entry ? `${item.icon} · ${entry.label}` : item.icon;
        if (!entry) {
          name.style.color = "#ff8a80";
          name.title = `Connect a card to ${String(item.icon).replace(":", "_")}`;
        }
      } else if (!state.iconMap.has(String(item.icon).replace(/\.png$/i, "")) && state.icons.length) {
        name.style.color = "#ff8a80";
        name.title = "Icon not found in the icon folder";
      }
      if (rs.length) {
        const span = el("div", "font-size:10px;opacity:0.7;white-space:nowrap;",
          `${Math.min(...rs.map((r) => r.start)).toFixed(2)}–${Math.max(...rs.map((r) => r.end)).toFixed(2)}s`);
        line1.append(thumb, name, span);
      } else {
        line1.append(thumb, name);
      }
      const del = el("button", "font-size:11px;padding:0 5px;", "✕");
      del.title = "Remove this icon";
      del.onclick = (event) => {
        event.stopPropagation();
        state.items.splice(index, 1);
        state.selected = Math.min(state.selected, state.items.length - 1);
        commit();
      };
      line1.append(del);

      const line2 = el("div", "display:flex;gap:4px;align-items:center;font-size:11px;");
      for (const which of ["start", "end"]) {
        const label = wordLabel(item, which);
        const b = el(
          "button",
          "font-size:11px;padding:0 5px;border-radius:8px;border:1px solid " +
            (which === "start" ? "#4caf50" : "#e5484d") +
            ";background:#1b1b1b;color:" + (label.ok ? "#ddd" : "#ff8a80") + ";",
          `${which === "start" ? "in" : "out"}: ${label.text}`,
        );
        b.title = which === "start" ? "Click, then click the word where it appears" : "Click, then click the word where it leaves";
        if (index === state.selected && state.pick === which) {
          b.style.outline = "2px solid #ffd400";
        }
        b.onclick = (event) => {
          event.stopPropagation();
          state.selected = index;
          state.pick = state.pick === which ? null : which;
          renderAll();
        };
        line2.appendChild(b);
      }
      if (item.end_word || item.end != null || item.duration != null) {
        const clear = el("button", "font-size:10px;padding:0 4px;", "to end");
        clear.title = "Stay until the end of the clip";
        clear.onclick = (event) => {
          event.stopPropagation();
          delete item.end_word;
          delete item.end_nth;
          delete item.end;
          delete item.duration;
          commit();
        };
        line2.appendChild(clear);
      }

      const line3 = el("div", "display:flex;gap:3px;align-items:center;flex-wrap:wrap;");
      line3.append(
        selectBox(IN_ANIMS, item.in || "pop", (v) => { item.in = v; commit(); }, "Entrance"),
        selectBox(IDLE_ANIMS, item.idle || "float", (v) => { item.idle = v; commit(); }, "Movement while on screen"),
        selectBox(OUT_ANIMS, item.out || "fade", (v) => { item.out = v; commit(); }, "Exit"),
      );
      row.append(line1, line2, line3);
      list.appendChild(row);
    });
    if (state.previewNote) {
      list.appendChild(el("div", "font-size:10px;color:#ffcc66;", `⚠ ${state.previewNote}`));
    }
  }

  function openPicker(index) {
    state.pickerFor = index;
    picker.style.display = "block";
    pickerFilter.value = "";
    renderPicker();
    pickerFilter.focus();
  }

  function renderPicker() {
    pickerGrid.textContent = "";
    const filter = pickerFilter.value.trim().toLowerCase();
    const cards = state.cards.filter((card) => !filter || `${card.name} ${card.label}`.toLowerCase().includes(filter));
    for (const card of cards) {
      const cell = el("button", "display:flex;flex-direction:column;align-items:center;gap:2px;padding:3px;background:#2d2a1c;border:1px solid #7a6a2a;border-radius:6px;");
      let thumbImg = null;
      if (card.url) {
        thumbImg = el("img", "width:56px;height:36px;object-fit:contain;");
        thumbImg.src = card.url;
        cell.appendChild(thumbImg);
      } else {
        cell.appendChild(el("div", "width:56px;height:36px;display:flex;align-items:center;justify-content:center;font-size:10px;opacity:0.8;", "image"));
      }
      cell.appendChild(el("div", "font-size:9px;max-width:60px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;", card.name));
      cell.title = `${card.name}: ${card.label}`;
      cell.onclick = () => {
        const item = state.items[state.pickerFor];
        if (item) {
          item.icon = card.name;
          // Cards keep their own width by default (set it explicitly so preview and render agree).
          const img = thumbImg && thumbImg.naturalWidth ? thumbImg : iconImage(card.name);
          item.size = img && img.naturalWidth ? img.naturalWidth : Math.max(Number(item.size) || 0, 600);
        }
        picker.style.display = "none";
        commit();
      };
      pickerGrid.appendChild(cell);
    }
    const shown = state.icons.filter((icon) => !filter || icon.name.toLowerCase().includes(filter));
    if (!shown.length && !cards.length) {
      pickerGrid.appendChild(el("div", "opacity:0.7;font-size:11px;", state.icons.length ? "No match." : "No icons in the icon folder."));
    }
    for (const icon of shown) {
      const cell = el("button", "display:flex;flex-direction:column;align-items:center;gap:2px;padding:3px;background:#262626;border:1px solid #444;border-radius:6px;");
      const img = el("img", "width:36px;height:36px;object-fit:contain;");
      img.src = iconUrl(icon.dir, icon.file);
      img.loading = "lazy";
      const label = el("div", "font-size:9px;max-width:60px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;", icon.name);
      cell.title = icon.name;
      cell.append(img, label);
      cell.onclick = () => {
        const item = state.items[state.pickerFor];
        if (item) {
          item.icon = icon.name;
        }
        picker.style.display = "none";
        commit();
      };
      pickerGrid.appendChild(cell);
    }
    const close = el("button", "grid-column:1/-1;font-size:11px;", "close");
    close.onclick = () => {
      picker.style.display = "none";
    };
    pickerGrid.appendChild(close);
  }
  pickerFilter.oninput = renderPicker;

  function renderAll() {
    renderChips();
    renderRows();
    const item = state.items[state.selected];
    if (!state.sequence) {
      hint.textContent = "Connect Load Sequence to this node to see the video frames.";
    } else if (item && state.pick === "start") {
      hint.textContent = "Click the word where this icon appears.";
    } else if (item && state.pick === "end") {
      hint.textContent = "Click the word where it leaves (or keep 'clip end').";
    } else {
      hint.textContent = "Scrub the slider; click a word to jump there; double-click a word to add an icon.";
    }
    draw();
  }

  // ---- wiring --------------------------------------------------------------

  slider.addEventListener("input", () => {
    if (state.playing) {
      setPlaying(false);
    }
    setTime(Number(slider.value));
  });
  playBtn.onclick = () => setPlaying(!state.playing);
  addBtn.onclick = () => addItemAt(wordIndexAt(state.words, state.t));
  refreshBtn.onclick = () => {
    loadWords(true);
    loadIcons();
    checkSequence(true);
  };
  jsonBox.onchange = () => {
    if (jsonBox.checked) {
      showWidget(timeline);
    } else {
      hideWidget(timeline);
    }
    node.setSize?.([node.size[0], node.computeSize?.()[1] ?? node.size[1]]);
    app.graph?.setDirtyCanvas?.(true, true);
  };
  if (timeline) {
    chainCallback(timeline, "callback", () => {
      if (!state.writing) {
        readTimeline();
        requestPreview();
        renderAll();
      }
    });
  }
  const iconDir = widget(node, "icon_dir");
  if (iconDir) {
    chainCallback(iconDir, "callback", () => loadIcons());
  }
  chainCallback(node, "onConnectionsChange", () => setTimeout(() => {
    refreshCards();
    loadWords(false);
    checkSequence(false);
    renderAll();
  }, 50));
  chainCallback(node, "onConfigure", () => setTimeout(() => {
    readTimeline();
    loadWords(true);
    checkSequence(true);
    renderAll();
  }, 50));
  node._shortskitPoll = setInterval(() => {
    if (!node.graph) {
      clearInterval(node._shortskitPoll);
      return;
    }
    loadWords(false);
    checkSequence(false);
    refreshCards();
  }, 1500);
  chainCallback(node, "onRemoved", () => {
    clearInterval(node._shortskitPoll);
    state.playing = false;
  });

  if (!node.size || node.size[0] < 480) {
    node.setSize?.([Math.max(node.size?.[0] || 0, 500), Math.max(node.size?.[1] || 0, EDITOR_H + 260)]);
  }
  readTimeline();
  setTimeout(() => {
    refreshCards();
    loadIcons();
    loadWords(true);
    checkSequence(true);
  }, 80);
  updateSlider();
  renderAll();
}

app.registerExtension({
  name: "ShortsKit.IconsTimelineEditor",

  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name !== "ShortsAnimatedIcons") {
      return;
    }
    chainCallback(nodeType.prototype, "onNodeCreated", function () {
      setupIconsEditor(this);
    });
  },
});
