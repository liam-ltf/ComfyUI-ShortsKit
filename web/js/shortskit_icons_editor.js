// Visual timeline editor for the Animated Icons node.
// Word chips come from the upstream Load Sequence / Load Words (+ Fix Words) through
// /shortskit/words, the preview still from /shortskit/still, icons from /shortskit/icons.
// Nothing is queued: the editor only rewrites the timeline_json widget.

import {
  app,
  chainCallback,
  el,
  fetchWords,
  getJson,
  hideWidget,
  iconUrl,
  normalizeToken,
  setWidgetValue,
  showWidget,
  stillUrl,
  traceSequence,
  traceWords,
  upstreamNode,
  widget,
  widgetValue,
} from "./shortskit_shared.js";

const IN_ANIMS = ["pop", "slide", "drop", "fade", "none"];
const IDLE_ANIMS = ["none", "float", "bob", "wiggle", "pulse", "orbit"];
const OUT_ANIMS = ["fade", "shrink", "slide", "none"];
const CANVAS_W = 180;
const CANVAS_H = 320;
const EDITOR_H = 560;

export function serializeTimeline(items) {
  if (!items.length) {
    return "[]";
  }
  return "[\n" + items.map((item) => "  " + JSON.stringify(item)).join(",\n") + "\n]";
}

export function parseTimeline(text) {
  const raw = String(text ?? "").trim();
  if (!raw) {
    return [];
  }
  const data = JSON.parse(raw);
  const list = Array.isArray(data) ? data : Array.isArray(data?.items) ? data.items : null;
  if (!list) {
    throw new Error("timeline_json must be a JSON list");
  }
  return list.map((item) => ({ ...item }));
}

// Index of the nth occurrence (1-based) of a one- or multi-word reference ("billed#2" allowed).
export function findWordIndex(words, ref, nth) {
  let text = String(ref ?? "").trim();
  let occurrence = Number(nth) || 1;
  const m = text.match(/^(.*?)#(\d+)$/);
  if (m) {
    text = m[1];
    occurrence = Number(m[2]) || 1;
  }
  const parts = text.split(/\s+/).map(normalizeToken).filter(Boolean);
  if (!parts.length) {
    return -1;
  }
  const tokens = words.map((w) => normalizeToken(w.word));
  let hits = 0;
  for (let i = 0; i + parts.length <= tokens.length; i += 1) {
    if (parts.every((p, k) => tokens[i + k] === p)) {
      hits += 1;
      if (hits === occurrence) {
        return i;
      }
    }
  }
  return -1;
}

export function occurrenceOf(words, index) {
  const token = normalizeToken(words[index]?.word);
  let count = 0;
  for (let i = 0; i <= index; i += 1) {
    if (normalizeToken(words[i].word) === token) {
      count += 1;
    }
  }
  return count;
}

function itemStart(item, words) {
  if (item.start != null) {
    return Number(item.start);
  }
  const i = findWordIndex(words, item.word, item.nth);
  return i >= 0 ? Number(words[i].start) + Number(item.offset ?? -0.08) : null;
}

function itemEnd(item, words) {
  if (item.end != null) {
    return Number(item.end);
  }
  if (item.end_word) {
    const i = findWordIndex(words, item.end_word, item.end_nth);
    return i >= 0 ? Number(words[i].start) + Number(item.end_offset ?? 0) : null;
  }
  if (item.duration != null) {
    const s = itemStart(item, words);
    return s == null ? null : s + Number(item.duration);
  }
  return null;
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

function setupIconsEditor(node) {
  const state = {
    items: [],
    words: [],
    selected: -1,
    pick: "start",
    icons: [],
    iconMap: new Map(),
    images: new Map(),
    still: null,
    stillKey: "",
    sequence: null,
    sourceKey: "",
    parseError: "",
    drag: null,
    pickerFor: -1,
  };

  const timeline = widget(node, "timeline_json");
  hideWidget(timeline);

  const wrap = el("div", "display:flex;flex-direction:column;gap:6px;width:100%;font-size:12px;user-select:none;position:relative;");
  const top = el("div", "display:flex;gap:6px;align-items:center;");
  const status = el("div", "flex:1;font-size:11px;opacity:0.8;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;");
  const refreshBtn = el("button", "font-size:11px;padding:1px 6px;", "↻");
  refreshBtn.title = "Reload words, still and icons";
  top.append(status, refreshBtn);

  const chips = el("div", "display:flex;flex-wrap:wrap;gap:3px;max-height:78px;overflow:auto;padding:2px;border-radius:6px;background:rgba(0,0,0,0.2);");
  const mid = el("div", "display:flex;gap:8px;align-items:flex-start;");
  const dpr = window.devicePixelRatio || 1;
  const canvas = el("canvas", `width:${CANVAS_W}px;height:${CANVAS_H}px;border-radius:6px;background:#111;flex:none;touch-action:none;cursor:grab;`);
  canvas.width = Math.round(CANVAS_W * dpr);
  canvas.height = Math.round(CANVAS_H * dpr);
  canvas.title = "Drag an icon to move it. Drag the square handle to resize the selected icon.";
  const list = el("div", `flex:1;display:flex;flex-direction:column;gap:4px;max-height:${CANVAS_H}px;overflow:auto;`);
  mid.append(canvas, list);

  const footer = el("div", "display:flex;gap:8px;align-items:center;flex-wrap:wrap;");
  const addBtn = el("button", "font-size:11px;padding:2px 8px;", "+ add icon");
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
  for (const item of [wrap, canvas, list, chips, picker]) {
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
    renderAll();
  }

  // ---- data loading --------------------------------------------------------

  function referenceWidth() {
    return upstreamNode(node, "images") ? 1080 : Number(widgetValue(node, "width", 1080)) || 1080;
  }

  async function loadWords(force = false) {
    const source = traceWords(node);
    const key = JSON.stringify(source?.params || null);
    state.sequence = traceSequence(node) || (source?.kind === "sequence"
      ? { episode: source.params.episode, sequence: source.params.sequence, take: source.params.take }
      : null);
    if (!force && key === state.sourceKey) {
      return;
    }
    state.sourceKey = key;
    if (!source) {
      state.words = inlineWords();
      status.textContent = state.words.length
        ? `${state.words.length} words from words_json`
        : "Connect words (Load Sequence / Load Words) to pick words.";
      renderAll();
      return;
    }
    const data = await fetchWords(source);
    state.words = Array.isArray(data.words) ? data.words : [];
    const where = source.kind === "sequence" ? `${source.params.episode}/${source.params.sequence}` : source.params.file;
    status.textContent = data.error ? data.error : `${where} · ${state.words.length} words`;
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

  async function loadIcons() {
    const data = await getJson("/shortskit/icons", { dir: widgetValue(node, "icon_dir", "auto") || "auto" });
    state.icons = Array.isArray(data.icons) ? data.icons : [];
    state.iconMap = new Map(state.icons.map((icon) => [icon.name, icon]));
    status.title = data.note || "";
    renderAll();
  }

  function iconImage(name) {
    const icon = state.iconMap.get(String(name || "").replace(/\.png$/i, ""));
    if (!icon) {
      return null;
    }
    const url = iconUrl(icon.dir, icon.file);
    let img = state.images.get(url);
    if (!img) {
      img = new Image();
      img.onload = () => draw();
      img.src = url;
      state.images.set(url, img);
    }
    return img;
  }

  function previewTime() {
    const item = state.items[state.selected];
    const t = item ? itemStart(item, state.words) : null;
    return t == null ? 0 : Math.max(0, t + 0.4);
  }

  function loadStill() {
    if (!state.sequence) {
      state.still = null;
      return;
    }
    const url = stillUrl(state.sequence, previewTime());
    if (url === state.stillKey) {
      return;
    }
    state.stillKey = url;
    const img = new Image();
    img.onload = () => {
      if (state.stillKey === url) {
        state.still = img;
        draw();
      }
    };
    img.onerror = () => {
      if (state.stillKey === url) {
        state.still = null;
        draw();
      }
    };
    img.src = url;
  }

  // ---- drawing -------------------------------------------------------------

  function layout() {
    const w = canvas.width;
    const h = canvas.height;
    const frameW = state.still?.naturalWidth || 1080;
    const frameH = state.still?.naturalHeight || 1920;
    const scale = Math.min(w / frameW, h / frameH);
    const fw = frameW * scale;
    const fh = frameH * scale;
    return { ox: (w - fw) / 2, oy: (h - fh) / 2, fw, fh, px: fw / referenceWidth() };
  }

  function copies(item, lay) {
    const count = Math.max(1, Number(item.count) || 1);
    const spacing = Number(item.spacing ?? 22);
    const size = (Number(item.size) || 180) * lay.px;
    const out = [];
    for (let k = 0; k < count; k += 1) {
      const dx = (k - (count - 1) / 2) * spacing;
      out.push({
        cx: lay.ox + ((Number(item.x ?? 50) + dx) / 100) * lay.fw,
        cy: lay.oy + (Number(item.y ?? 30) / 100) * lay.fh,
        size,
      });
    }
    return out;
  }

  function draw() {
    const ctx = canvas.getContext("2d");
    const lay = layout();
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (state.still) {
      ctx.drawImage(state.still, lay.ox, lay.oy, lay.fw, lay.fh);
    } else {
      ctx.fillStyle = "#262626";
      ctx.fillRect(lay.ox, lay.oy, lay.fw, lay.fh);
      ctx.fillStyle = "#777";
      ctx.font = `${11 * dpr}px sans-serif`;
      ctx.textAlign = "center";
      ctx.fillText(state.sequence ? "loading still..." : "no Load Sequence upstream", canvas.width / 2, canvas.height / 2);
    }
    const t = previewTime();
    state.items.forEach((item, index) => {
      const s = itemStart(item, state.words);
      const e = itemEnd(item, state.words);
      const active = s == null || (t >= s && (e == null || t <= e));
      const img = iconImage(item.icon);
      for (const c of copies(item, lay)) {
        ctx.globalAlpha = index === state.selected ? 1 : active ? 0.9 : 0.35;
        if (img && img.complete && img.naturalWidth) {
          const h = c.size * (img.naturalHeight / img.naturalWidth);
          ctx.drawImage(img, c.cx - c.size / 2, c.cy - h / 2, c.size, h);
        } else {
          ctx.fillStyle = "#c33";
          ctx.fillRect(c.cx - c.size / 2, c.cy - c.size / 2, c.size, c.size);
        }
      }
      ctx.globalAlpha = 1;
      if (index === state.selected) {
        const c = copies(item, lay)[0];
        const all = copies(item, lay);
        const left = Math.min(...all.map((p) => p.cx)) - c.size / 2;
        const right = Math.max(...all.map((p) => p.cx)) + c.size / 2;
        ctx.strokeStyle = "#ffd400";
        ctx.setLineDash([4 * dpr, 3 * dpr]);
        ctx.lineWidth = 1.5 * dpr;
        ctx.strokeRect(left, c.cy - c.size / 2, right - left, c.size);
        ctx.setLineDash([]);
        const hx = right;
        const hy = c.cy + c.size / 2;
        ctx.fillStyle = "#ffd400";
        ctx.fillRect(hx - 5 * dpr, hy - 5 * dpr, 10 * dpr, 10 * dpr);
        state.handle = { x: hx, y: hy };
      }
    });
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
    const lay = layout();
    for (let index = state.items.length - 1; index >= 0; index -= 1) {
      for (const c of copies(state.items[index], lay)) {
        if (Math.abs(p.x - c.cx) <= c.size / 2 && Math.abs(p.y - c.cy) <= c.size / 2) {
          return index;
        }
      }
    }
    return -1;
  }

  canvas.addEventListener("pointerdown", (event) => {
    const p = pointer(event);
    const h = state.handle;
    if (state.selected >= 0 && h && Math.abs(p.x - h.x) < 9 * dpr && Math.abs(p.y - h.y) < 9 * dpr) {
      state.drag = { mode: "size", index: state.selected };
    } else {
      const index = hitItem(p);
      if (index < 0) {
        return;
      }
      if (index !== state.selected) {
        select(index);
      }
      const item = state.items[index];
      state.drag = { mode: "move", index, x0: p.x, y0: p.y, ix: Number(item.x ?? 50), iy: Number(item.y ?? 30) };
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
      const c = copies(item, lay);
      const right = Math.max(...c.map((q) => q.cx));
      const center = c[0].cy;
      const half = Math.max(Math.abs(p.x - right) + c[0].size / 2, Math.abs(p.y - center)) / 2 + c[0].size / 4;
      item.size = Math.max(16, Math.round((half * 2) / lay.px / 2) * 2);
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

  function select(index) {
    state.selected = index;
    state.pick = "start";
    renderAll();
  }

  function renderChips() {
    chips.textContent = "";
    if (!state.words.length) {
      chips.appendChild(el("div", "opacity:0.6;font-size:11px;padding:2px 4px;", "No words yet."));
      return;
    }
    const item = state.items[state.selected];
    const si = item ? findWordIndex(state.words, item.word, item.nth) : -1;
    const ei = item?.end_word ? findWordIndex(state.words, item.end_word, item.end_nth) : -1;
    state.words.forEach((w, index) => {
      const chip = el("button", "font-size:11px;padding:1px 5px;border-radius:10px;border:1px solid #555;background:#2a2a2a;color:#ddd;cursor:pointer;");
      chip.textContent = w.word;
      chip.title = `${Number(w.start).toFixed(2)} s`;
      if (index === si) {
        chip.style.borderColor = "#4caf50";
        chip.style.background = "#24452a";
      } else if (index === ei) {
        chip.style.borderColor = "#e5484d";
        chip.style.background = "#4a2224";
      } else if (si >= 0 && index > si && (ei < 0 || index < ei)) {
        chip.style.background = "#333a2a";
      }
      chip.onclick = () => chipClicked(index);
      chips.appendChild(chip);
    });
  }

  function chipClicked(index) {
    let item = state.items[state.selected];
    if (!item) {
      item = newItem();
      state.items.push(item);
      state.selected = state.items.length - 1;
      state.pick = "start";
    }
    if (state.pick === "start") {
      setStartWord(item, state.words, index);
      state.pick = "end";
    } else {
      setEndWord(item, state.words, index);
      state.pick = "start";
    }
    state.stillKey = "";
    commit();
  }

  function newItem() {
    const first = state.icons[0]?.name || "fa-server-plate";
    return { icon: first, start: 0, x: 50, y: 35, size: 180, in: "pop", idle: "float", out: "fade" };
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
      list.appendChild(el("div", "opacity:0.7;font-size:11px;", "No icons yet. Click a word, or + add icon."));
    }
    state.items.forEach((item, index) => {
      const row = el(
        "div",
        "display:flex;flex-direction:column;gap:3px;padding:4px;border-radius:6px;cursor:pointer;" +
          (index === state.selected ? "background:#3a3520;outline:1px solid #ffd400;" : "background:#242424;"),
      );
      row.onclick = () => {
        if (index !== state.selected) {
          select(index);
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
      if (!state.iconMap.has(String(item.icon).replace(/\.png$/i, "")) && state.icons.length) {
        name.style.color = "#ff8a80";
        name.title = "Icon not found in the icon folder";
      }
      const del = el("button", "font-size:11px;padding:0 5px;", "✕");
      del.title = "Remove this icon";
      del.onclick = (event) => {
        event.stopPropagation();
        state.items.splice(index, 1);
        state.selected = Math.min(state.selected, state.items.length - 1);
        commit();
      };
      line1.append(thumb, name, del);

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
          b.style.outline = "1px solid #ffd400";
        }
        b.onclick = (event) => {
          event.stopPropagation();
          state.selected = index;
          state.pick = which;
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
    const shown = state.icons.filter((icon) => !filter || icon.name.toLowerCase().includes(filter));
    if (!shown.length) {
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
    {
      hint.textContent = item
        ? state.pick === "start"
          ? "Click the word where this icon appears."
          : "Click the word where it leaves (or keep 'clip end')."
        : "Click a word to add an icon there.";
    }
    loadStill();
    draw();
  }

  // ---- wiring --------------------------------------------------------------

  addBtn.onclick = () => {
    state.items.push(newItem());
    state.selected = state.items.length - 1;
    state.pick = "start";
    commit();
  };
  refreshBtn.onclick = () => {
    state.stillKey = "";
    loadWords(true);
    loadIcons();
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
        renderAll();
      }
    });
  }
  const iconDir = widget(node, "icon_dir");
  if (iconDir) {
    chainCallback(iconDir, "callback", () => loadIcons());
  }
  chainCallback(node, "onConnectionsChange", () => setTimeout(() => loadWords(false), 50));
  chainCallback(node, "onConfigure", () => setTimeout(() => {
    readTimeline();
    loadWords(true);
    renderAll();
  }, 50));
  node._shortskitPoll = setInterval(() => {
    if (!node.graph) {
      clearInterval(node._shortskitPoll);
      return;
    }
    loadWords(false);
    loadStill();
  }, 1500);
  chainCallback(node, "onRemoved", () => clearInterval(node._shortskitPoll));

  if (!node.size || node.size[0] < 460) {
    node.setSize?.([Math.max(node.size?.[0] || 0, 480), Math.max(node.size?.[1] || 0, EDITOR_H + 260)]);
  }
  readTimeline();
  setTimeout(() => {
    loadIcons();
    loadWords(true);
  }, 80);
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
