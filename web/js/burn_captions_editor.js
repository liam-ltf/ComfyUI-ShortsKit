// Visual caption editor for the Burn Captions node (ComfyUI frontend 1.59+).
// Canvas overlay follows the selected preset (and Caption Style / local
// overrides) live — no Queue needed. Saved values are the widget values.

import { app } from "../../../scripts/app.js";
import { api } from "../../../scripts/api.js";

function chainCallback(object, property, callback) {
  if (object == null) {
    return;
  }
  if (property in object && object[property]) {
    const original = object[property];
    object[property] = function () {
      const result = original.apply(this, arguments);
      return callback.apply(this, arguments) ?? result;
    };
  } else {
    object[property] = callback;
  }
}

const HIDDEN_STYLE_WIDGETS = [
  "font_name",
  "text_colour",
  "highlight_colour",
  "outline_colour",
  "outline_width",
  "shadow",
  "box",
  "box_colour",
  "box_opacity",
  "letter_case",
  "max_words",
  "animation",
  "highlight_palette",
  "palette_cycle",
  "keywords",
  "keyword_colour",
  "keyword_scale",
  "auto_keywords_numbers",
  "words_file",
];

const SAMPLE_CAPTION = "SAMPLE CAPTION";
const PLAY_X = 1080;
const PLAY_Y = 1920;
const CSS_W = 216;
const CSS_H = 384;
const UNSET_STRINGS = new Set(["", "from preset", "from_preset", "default", "auto", "none-override"]);
const FONT_FILES = [
  { family: "Archivo Black", file: "ArchivoBlack-Regular.ttf", weight: "400" },
  { family: "Montserrat", file: "Montserrat-Bold.ttf", weight: "700" },
];
const FONT_FALLBACKS = {
  "Archivo Black": '"Archivo Black", "Arial Black", Impact, sans-serif',
  Montserrat: 'Montserrat, "Montserrat Bold", Arial, sans-serif',
};

let presetCatalog = [];
let fontsReady = false;

function extensionBase() {
  try {
    return new URL("..", import.meta.url).href.replace(/\/$/, "");
  } catch (_err) {
    return "/extensions/ComfyUI-ShortsCaptions";
  }
}

function apiUrl(path) {
  if (api && typeof api.apiURL === "function") {
    return api.apiURL(path);
  }
  return path;
}

async function fetchJson(url) {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  return response.json();
}

async function loadPresets() {
  const urls = [apiUrl("/shorts_captions/presets"), `${extensionBase()}/presets.json`];
  for (const url of urls) {
    try {
      const data = await fetchJson(url);
      if (data && Array.isArray(data.presets) && data.presets.length) {
        return data.presets;
      }
    } catch (_err) {
      // Try the next source (API needs a server restart; static JSON does not).
    }
  }
  return [];
}

async function loadPackFonts() {
  if (typeof FontFace === "undefined" || !document.fonts) {
    return;
  }
  const bases = [apiUrl("/shorts_captions/fonts"), `${extensionBase()}/fonts`];
  await Promise.all(
    FONT_FILES.map(async (spec) => {
      for (const base of bases) {
        try {
          const face = new FontFace(spec.family, `url(${base}/${spec.file})`, {
            weight: spec.weight,
            style: "normal",
          });
          await face.load();
          document.fonts.add(face);
          return;
        } catch (_err) {
          // Try the next URL or leave the web-safe fallback.
        }
      }
    }),
  );
}

function widget(node, name) {
  return (node.widgets || []).find((item) => item.name === name);
}

function widgetValue(node, name, fallback) {
  const item = widget(node, name);
  if (!item || item.value === undefined || item.value === null) {
    return fallback;
  }
  return item.value;
}

function setWidgetValue(node, name, value) {
  const item = widget(node, name);
  if (!item) {
    return;
  }
  if (item.value === value) {
    return;
  }
  item.value = value;
  if (typeof item.callback === "function") {
    try {
      item.callback(value, node, app.canvas);
    } catch (_err) {
      // Widget callbacks should not break the editor.
    }
  }
  if (typeof node.setDirtyCanvas === "function") {
    node.setDirtyCanvas(true, true);
  }
  if (app.graph && typeof app.graph.setDirtyCanvas === "function") {
    app.graph.setDirtyCanvas(true, true);
  }
}

function hideWidget(item) {
  if (!item) {
    return;
  }
  item.hidden = true;
  item.computeSize = () => [0, -4];
}

function showWidget(item) {
  if (!item) {
    return;
  }
  item.hidden = false;
  if (item.computeSize) {
    delete item.computeSize;
  }
}

function firstUi(message, key) {
  const value = message ? message[key] : undefined;
  if (Array.isArray(value)) {
    return value[0];
  }
  return value;
}

function viewUrl(ref) {
  if (!ref) {
    return "";
  }
  if (typeof ref === "string") {
    return ref;
  }
  const params = new URLSearchParams();
  params.set("filename", ref.filename || "");
  params.set("type", ref.type || "temp");
  params.set("subfolder", ref.subfolder || "");
  params.set("t", String(Date.now()));
  return api.apiURL(`/view?${params.toString()}`);
}

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function round1(value) {
  return Math.round(value * 10) / 10;
}

function boolish(value) {
  if (typeof value === "boolean") {
    return value;
  }
  if (typeof value === "number") {
    return value !== 0;
  }
  const text = String(value).trim().toLowerCase();
  return text === "true" || text === "1" || text === "on" || text === "yes";
}

function isUnset(value) {
  if (value === undefined || value === null) {
    return true;
  }
  if (typeof value === "string" && UNSET_STRINGS.has(value.trim().toLowerCase())) {
    return true;
  }
  return false;
}

function parsePalette(value) {
  if (!value) {
    return [];
  }
  return String(value)
    .split(/[,;\s]+/)
    .map((part) => part.trim())
    .filter(Boolean);
}

function isNumberLike(text) {
  const raw = String(text || "").trim().replace(/^[("'[]+|[.,!?;:"')\]]+$/g, "");
  if (!raw) {
    return false;
  }
  return /^(?:[$€£¥]?\d[\d.,]*\s*%?|\d[\d.,]*\s*[$€£¥%])$/.test(raw);
}

function applyCase(text, mode) {
  const letterCase = String(mode || "as_is").toLowerCase();
  if (letterCase === "upper" || letterCase === "uppercase") {
    return text.toUpperCase();
  }
  if (letterCase === "lower" || letterCase === "lowercase") {
    return text.toLowerCase();
  }
  return text;
}

function hexWithOpacity(hex, opacity) {
  let colour = String(hex || "#000000").trim();
  if (colour[0] === "#") {
    colour = colour.slice(1);
  }
  if (colour.length === 3) {
    colour = colour[0] + colour[0] + colour[1] + colour[1] + colour[2] + colour[2];
  }
  const r = parseInt(colour.slice(0, 2), 16) || 0;
  const g = parseInt(colour.slice(2, 4), 16) || 0;
  const b = parseInt(colour.slice(4, 6), 16) || 0;
  const alpha = Math.max(0, Math.min(1, Number(opacity) || 0));
  return `rgba(${r},${g},${b},${alpha})`;
}

function roundRect(ctx, x, y, width, height, radius) {
  const r = Math.min(radius, width / 2, height / 2);
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + width, y, x + width, y + height, r);
  ctx.arcTo(x + width, y + height, x, y + height, r);
  ctx.arcTo(x, y + height, x, y, r);
  ctx.arcTo(x, y, x + width, y, r);
  ctx.closePath();
}

function findPreset(name) {
  if (!name) {
    return null;
  }
  return (
    presetCatalog.find((item) => item.name === name || item.id === name) || null
  );
}

function defaultStyle() {
  const spotlight = findPreset("Spotlight");
  if (spotlight && spotlight.style) {
    return { ...spotlight.style };
  }
  return {
    font_name: "Archivo Black",
    font_size: 104,
    bold: true,
    text_colour: "#FFFFFF",
    highlight_colour: "#FFD400",
    highlight_palette: "",
    inactive_colour: "#909090",
    outline_colour: "#000000",
    shadow_colour: "#000000",
    outline: 9,
    shadow: 0,
    letter_case: "upper",
    box: false,
    box_colour: "#000000",
    box_opacity: 0.7,
    box_padding: 16,
    animation: "pop",
    pop_scale: 112,
    highlight_mode: "current",
    auto_keywords_numbers: false,
    keyword_colour: "#FF3B30",
    keyword_scale: 110,
    anchor_pct: 80,
    pos_x_pct: 50,
    play_res_x: PLAY_X,
    play_res_y: PLAY_Y,
  };
}

function applyStyleOverrides(base, sourceNode, map) {
  const next = { ...base };
  if (!sourceNode) {
    return next;
  }
  for (const [styleKey, widgetName] of Object.entries(map)) {
    const raw = widgetValue(sourceNode, widgetName, undefined);
    if (isUnset(raw)) {
      continue;
    }
    if (styleKey === "font_size" || styleKey === "anchor_pct" || styleKey === "max_words") {
      if (Number(raw) === 0) {
        continue;
      }
    }
    if (
      styleKey === "outline" ||
      styleKey === "shadow" ||
      styleKey === "box_opacity" ||
      styleKey === "box_padding" ||
      styleKey === "pos_x_pct" ||
      styleKey === "keyword_scale"
    ) {
      if (Number(raw) < 0) {
        continue;
      }
    }
    if (styleKey === "box") {
      const text = String(raw).trim().toLowerCase();
      if (text === "on" || text === "true" || text === "yes" || text === "1") {
        next.box = true;
      } else if (text === "off" || text === "false" || text === "no" || text === "0") {
        next.box = false;
      }
      continue;
    }
    if (styleKey === "auto_keywords_numbers") {
      next.auto_keywords_numbers = boolish(raw);
      continue;
    }
    next[styleKey] = raw;
  }
  return next;
}

const STYLE_WIDGET_MAP = {
  font_name: "font_name",
  font_size: "font_size",
  text_colour: "text_colour",
  highlight_colour: "highlight_colour",
  outline_colour: "outline_colour",
  outline: "outline_width",
  shadow: "shadow",
  box: "box",
  box_colour: "box_colour",
  box_opacity: "box_opacity",
  box_padding: "box_padding",
  letter_case: "letter_case",
  max_words: "max_words",
  anchor_pct: "anchor_pct",
  pos_x_pct: "pos_x_pct",
  animation: "animation",
  highlight_palette: "highlight_palette",
  palette_cycle: "palette_cycle",
  keywords: "keywords",
  keyword_colour: "keyword_colour",
  keyword_scale: "keyword_scale",
  auto_keywords_numbers: "auto_keywords_numbers",
};

function connectedNode(node, inputName) {
  const input = (node.inputs || []).find((item) => item.name === inputName);
  if (!input || input.link == null) {
    return null;
  }
  const link = app.graph?.links?.[input.link];
  if (!link) {
    return null;
  }
  const originId = link.origin_id ?? link[1];
  return app.graph?.getNodeById?.(originId) || null;
}

function effectiveStyle(node) {
  const presetName = widgetValue(node, "preset", "Spotlight");
  const found = findPreset(presetName);
  let style = found && found.style ? { ...defaultStyle(), ...found.style } : defaultStyle();
  const styleNode = connectedNode(node, "style");
  if (styleNode) {
    const stylePreset = widgetValue(styleNode, "preset", "");
    if (stylePreset && findPreset(stylePreset)) {
      const fromStyle = findPreset(stylePreset);
      style = { ...style, ...fromStyle.style };
    }
    style = applyStyleOverrides(style, styleNode, STYLE_WIDGET_MAP);
  }
  style = applyStyleOverrides(style, node, STYLE_WIDGET_MAP);
  return style;
}

function suppressDefaultMediaPreview(node) {
  // Stop ComfyUI's Vue VideoPreview from appearing under the node.
  node.hideOutputImages = true;
  node.imgs = undefined;
  node.videoContainer = undefined;
}

function fontStack(fontName) {
  const name = fontName || "Archivo Black";
  return FONT_FALLBACKS[name] || `"${name}", "Arial Black", sans-serif`;
}

app.registerExtension({
  name: "ShortsCaptions.BurnCaptionsEditor",

  async setup() {
    try {
      presetCatalog = await loadPresets();
    } catch (_err) {
      presetCatalog = [];
    }
    try {
      await loadPackFonts();
      fontsReady = true;
    } catch (_err) {
      fontsReady = false;
    }
    api.addEventListener("shorts_captions_preview", (event) => {
      const detail = event?.detail ?? event;
      const nodeId = detail?.node_id ?? detail?.nodeId;
      const graph = app.graph;
      const found =
        graph?.getNodeById?.(nodeId) ||
        graph?.getNodeById?.(Number(nodeId)) ||
        graph?.getNodeById?.(String(nodeId));
      if (found && typeof found._shortsCaptionsApply === "function") {
        found._shortsCaptionsApply(detail);
      }
    });
  },

  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name !== "BurnCaptions") {
      return;
    }

    chainCallback(nodeType.prototype, "onNodeCreated", function () {
      const node = this;
      suppressDefaultMediaPreview(node);
      for (const name of HIDDEN_STYLE_WIDGETS) {
        hideWidget(widget(node, name));
      }

      const state = {
        image: null,
        caption: SAMPLE_CAPTION,
        playX: PLAY_X,
        playY: PLAY_Y,
        frameW: PLAY_X,
        frameH: PLAY_Y,
        dragging: null,
        start: null,
      };

      const wrap = document.createElement("div");
      wrap.className = "shorts-captions-editor";
      wrap.style.cssText =
        "display:flex;flex-direction:column;gap:4px;width:100%;padding:0;user-select:none;";

      const dpr = window.devicePixelRatio || 1;
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(CSS_W * dpr);
      canvas.height = Math.round(CSS_H * dpr);
      canvas.style.cssText =
        `width:${CSS_W}px;height:${CSS_H}px;display:block;margin:0 auto;` +
        "border-radius:8px;background:#1a1a1a;cursor:grab;touch-action:none;";
      canvas.title =
        "Drag the caption to set position. Yellow handle: font size. Green handle (when the box is on): padding.";

      const hint = document.createElement("div");
      hint.style.cssText =
        "font-size:11px;opacity:0.75;line-height:1.3;text-align:center;padding:0 6px 4px;";
      hint.textContent =
        "The overlay follows the preset live. Turn preview on and Queue once to load a real still. Drag to place; yellow handle for type size.";

      wrap.appendChild(canvas);
      wrap.appendChild(hint);

      const editorHeight = CSS_H + 40;
      node.addDOMWidget("caption_editor", "caption_editor", wrap, {
        serialize: false,
        hideOnZoom: false,
        getMinHeight: () => editorHeight,
        getMaxHeight: () => editorHeight,
        getHeight: () => editorHeight,
      });

      function fit(style) {
        const width = canvas.width;
        const height = canvas.height;
        const frameW = state.frameW || PLAY_X;
        const frameH = state.frameH || PLAY_Y;
        const scale = Math.min(width / frameW, height / frameH);
        return {
          width,
          height,
          frameW,
          frameH,
          scale,
          ox: (width - frameW * scale) / 2,
          oy: (height - frameH * scale) / 2,
          playX: Number(style.play_res_x) || state.playX || PLAY_X,
          playY: Number(style.play_res_y) || state.playY || PLAY_Y,
        };
      }

      function playToCanvas(px, py, layoutFit) {
        const fx = (px / layoutFit.playX) * layoutFit.frameW;
        const fy = (py / layoutFit.playY) * layoutFit.frameH;
        return {
          x: layoutFit.ox + fx * layoutFit.scale,
          y: layoutFit.oy + fy * layoutFit.scale,
        };
      }

      function canvasToPlay(cx, cy, layoutFit) {
        const fx = (cx - layoutFit.ox) / layoutFit.scale;
        const fy = (cy - layoutFit.oy) / layoutFit.scale;
        return {
          x: (fx / layoutFit.frameW) * layoutFit.playX,
          y: (fy / layoutFit.frameH) * layoutFit.playY,
        };
      }

      function displayWords(style) {
        const raw = state.caption || SAMPLE_CAPTION;
        const words = raw
          .split(/\s+/)
          .filter(Boolean)
          .map((word) => applyCase(word, style.letter_case));
        return words.length ? words : [applyCase(SAMPLE_CAPTION, style.letter_case)];
      }

      function wordColour(words, index, style) {
        const palette = parsePalette(style.highlight_palette);
        const highlight = palette[0] || style.highlight_colour || "#FFD400";
        const activeIndex = words.length - 1;
        const token = words[index];
        const keyword =
          (style.auto_keywords_numbers && isNumberLike(token)) ||
          String(style.keywords || "")
            .split(/[,\n]+/)
            .map((item) => item.trim().toLowerCase())
            .filter(Boolean)
            .includes(String(token).toLowerCase());
        if (index === activeIndex && style.highlight_mode !== "none") {
          if (palette.length) {
            return palette[index % palette.length];
          }
          return highlight;
        }
        if (keyword) {
          return style.keyword_colour || "#FF3B30";
        }
        if (style.inactive_colour) {
          return style.inactive_colour;
        }
        return style.text_colour || "#FFFFFF";
      }

      function wordScale(words, index, style) {
        const activeIndex = words.length - 1;
        const token = words[index];
        const keyword = style.auto_keywords_numbers && isNumberLike(token);
        if (index === activeIndex && style.animation === "pop") {
          const pop = Number(style.pop_scale) || 112;
          return pop / 100;
        }
        if (keyword && Number(style.keyword_scale) > 0) {
          return Number(style.keyword_scale) / 100;
        }
        return 1;
      }

      function captionMetrics(ctx, layoutFit, style) {
        const words = displayWords(style);
        const fontPx = (Number(style.font_size) / layoutFit.playY) * layoutFit.frameH * layoutFit.scale;
        const baseFont = `bold ${Math.max(8, fontPx)}px ${fontStack(style.font_name)}`;
        const space = Math.max(2, fontPx * 0.28);
        let textW = 0;
        const parts = words.map((word, index) => {
          const scale = wordScale(words, index, style);
          ctx.font = `bold ${Math.max(8, fontPx * scale)}px ${fontStack(style.font_name)}`;
          const width = ctx.measureText(word).width;
          const part = { word, index, width, scale, colour: wordColour(words, index, style) };
          textW += width + (index > 0 ? space : 0);
          return part;
        });
        ctx.font = baseFont;
        const textH = fontPx * 1.2 * Math.max(1, ...parts.map((part) => part.scale));
        const pad = style.box
          ? (Number(style.box_padding) / layoutFit.playY) * layoutFit.frameH * layoutFit.scale
          : 0;
        const topPlay = (Number(style.anchor_pct) / 100) * layoutFit.playY;
        const cxPlay = (Number(style.pos_x_pct ?? 50) / 100) * layoutFit.playX;
        const topLeft = playToCanvas(cxPlay, topPlay, layoutFit);
        return {
          x: topLeft.x - (textW + pad * 2) / 2,
          y: topLeft.y,
          w: textW + pad * 2,
          h: textH + pad * 2,
          pad,
          fontPx,
          textW,
          textH,
          space,
          parts,
          cx: topLeft.x,
          top: topLeft.y,
          style,
        };
      }

      function handleRects(box) {
        const size = 12 * (window.devicePixelRatio || 1);
        return {
          font: { x: box.x + box.w - size / 2, y: box.y + box.h - size / 2, s: size },
          pad: { x: box.x - size / 2, y: box.y + box.h / 2 - size / 2, s: size },
        };
      }

      function hitHandle(px, py, rect) {
        return px >= rect.x && py >= rect.y && px <= rect.x + rect.s && py <= rect.y + rect.s;
      }

      function syncBoxPaddingWidget(style) {
        const item = widget(node, "box_padding");
        if (!item) {
          return;
        }
        if (style.box) {
          showWidget(item);
        } else {
          hideWidget(item);
        }
      }

      function draw() {
        const style = effectiveStyle(node);
        syncBoxPaddingWidget(style);
        const ctx = canvas.getContext("2d");
        const layoutFit = fit(style);
        ctx.clearRect(0, 0, layoutFit.width, layoutFit.height);
        ctx.fillStyle = "#141418";
        ctx.fillRect(0, 0, layoutFit.width, layoutFit.height);
        ctx.fillStyle = "#22222a";
        ctx.fillRect(
          layoutFit.ox,
          layoutFit.oy,
          layoutFit.frameW * layoutFit.scale,
          layoutFit.frameH * layoutFit.scale,
        );
        if (state.image && state.image.complete && state.image.naturalWidth) {
          ctx.drawImage(
            state.image,
            layoutFit.ox,
            layoutFit.oy,
            layoutFit.frameW * layoutFit.scale,
            layoutFit.frameH * layoutFit.scale,
          );
        } else {
          ctx.strokeStyle = "#3a3a48";
          ctx.lineWidth = 2;
          ctx.strokeRect(
            layoutFit.ox + 1,
            layoutFit.oy + 1,
            layoutFit.frameW * layoutFit.scale - 2,
            layoutFit.frameH * layoutFit.scale - 2,
          );
          ctx.fillStyle = "#6a6a78";
          ctx.font = `${12 * (window.devicePixelRatio || 1)}px sans-serif`;
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText(
            "1080 × 1920",
            layoutFit.ox + (layoutFit.frameW * layoutFit.scale) / 2,
            layoutFit.oy + (layoutFit.frameH * layoutFit.scale) / 2,
          );
        }

        const box = captionMetrics(ctx, layoutFit, style);
        if (style.box) {
          ctx.fillStyle = hexWithOpacity(style.box_colour, style.box_opacity);
          roundRect(ctx, box.x, box.y, box.w, box.h, 6 * (window.devicePixelRatio || 1));
          ctx.fill();
        }

        const outlineWidth = Math.max(
          1,
          ((Number(style.outline) || 0) / layoutFit.playY) * layoutFit.frameH * layoutFit.scale,
        );
        const shadowWidth = Math.max(
          0,
          ((Number(style.shadow) || 0) / layoutFit.playY) * layoutFit.frameH * layoutFit.scale,
        );
        ctx.textAlign = "left";
        ctx.textBaseline = "top";
        ctx.lineJoin = "round";
        ctx.miterLimit = 2;
        let cursor = box.cx - box.textW / 2;
        const textY = box.top + box.pad;
        for (const part of box.parts) {
          const size = Math.max(8, box.fontPx * part.scale);
          ctx.font = `bold ${size}px ${fontStack(style.font_name)}`;
          if (shadowWidth) {
            ctx.lineWidth = outlineWidth + shadowWidth;
            ctx.strokeStyle = hexWithOpacity(style.shadow_colour || "#000000", 0.8);
            ctx.strokeText(part.word, cursor + shadowWidth * 0.4, textY + shadowWidth * 0.4);
          }
          if (outlineWidth) {
            ctx.lineWidth = outlineWidth;
            ctx.strokeStyle = style.outline_colour || "#000000";
            ctx.strokeText(part.word, cursor, textY);
          }
          ctx.fillStyle = part.colour;
          ctx.fillText(part.word, cursor, textY);
          cursor += part.width + box.space;
        }

        ctx.strokeStyle = "rgba(255,212,0,0.9)";
        ctx.lineWidth = 2;
        ctx.setLineDash([6, 4]);
        ctx.strokeRect(box.x, box.y, box.w, box.h);
        ctx.setLineDash([]);

        const handles = handleRects(box);
        ctx.fillStyle = "#FFD400";
        ctx.beginPath();
        ctx.arc(
          handles.font.x + handles.font.s / 2,
          handles.font.y + handles.font.s / 2,
          handles.font.s / 2,
          0,
          Math.PI * 2,
        );
        ctx.fill();
        ctx.strokeStyle = "#111";
        ctx.lineWidth = 1;
        ctx.stroke();
        if (style.box) {
          ctx.fillStyle = "#7CFF6B";
          ctx.fillRect(handles.pad.x, handles.pad.y, handles.pad.s, handles.pad.s);
          ctx.strokeRect(handles.pad.x, handles.pad.y, handles.pad.s, handles.pad.s);
        }
      }

      function eventPos(event) {
        const rect = canvas.getBoundingClientRect();
        return {
          x: (event.clientX - rect.left) * (canvas.width / rect.width),
          y: (event.clientY - rect.top) * (canvas.height / rect.height),
        };
      }

      canvas.addEventListener("pointerdown", (event) => {
        event.stopPropagation();
        event.preventDefault();
        canvas.setPointerCapture(event.pointerId);
        const style = effectiveStyle(node);
        const point = eventPos(event);
        const layoutFit = fit(style);
        const box = captionMetrics(canvas.getContext("2d"), layoutFit, style);
        const handles = handleRects(box);
        if (hitHandle(point.x, point.y, handles.font)) {
          state.dragging = "font";
          state.start = { x: point.x, y: point.y, fontSize: Number(style.font_size) };
        } else if (style.box && hitHandle(point.x, point.y, handles.pad)) {
          state.dragging = "pad";
          state.start = { x: point.x, y: point.y, padding: Number(style.box_padding) };
        } else if (
          point.x >= box.x - 8 &&
          point.y >= box.y - 8 &&
          point.x <= box.x + box.w + 8 &&
          point.y <= box.y + box.h + 8
        ) {
          state.dragging = "move";
          state.start = {
            x: point.x,
            y: point.y,
            posX: Number(style.pos_x_pct ?? 50),
            anchor: Number(style.anchor_pct),
          };
          canvas.style.cursor = "grabbing";
        } else {
          state.dragging = null;
        }
      });

      canvas.addEventListener("pointermove", (event) => {
        event.stopPropagation();
        const style = effectiveStyle(node);
        const point = eventPos(event);
        const layoutFit = fit(style);
        if (!state.dragging) {
          const box = captionMetrics(canvas.getContext("2d"), layoutFit, style);
          const handles = handleRects(box);
          if (hitHandle(point.x, point.y, handles.font) || (style.box && hitHandle(point.x, point.y, handles.pad))) {
            canvas.style.cursor = "nwse-resize";
          } else if (point.x >= box.x && point.y >= box.y && point.x <= box.x + box.w && point.y <= box.y + box.h) {
            canvas.style.cursor = "grab";
          } else {
            canvas.style.cursor = "default";
          }
          return;
        }
        event.preventDefault();
        const start = state.start;
        if (state.dragging === "move") {
          const current = canvasToPlay(point.x, point.y, layoutFit);
          const origin = canvasToPlay(start.x, start.y, layoutFit);
          const posX = clamp(start.posX + ((current.x - origin.x) / layoutFit.playX) * 100, 0, 100);
          const anchor = clamp(start.anchor + ((current.y - origin.y) / layoutFit.playY) * 100, 0.5, 100);
          setWidgetValue(node, "pos_x_pct", round1(posX));
          setWidgetValue(node, "anchor_pct", round1(anchor));
        } else if (state.dragging === "font") {
          const playDelta =
            canvasToPlay(0, point.y, layoutFit).y - canvasToPlay(0, start.y, layoutFit).y;
          const next = clamp(Math.round(start.fontSize + playDelta), 12, 300);
          setWidgetValue(node, "font_size", next);
        } else if (state.dragging === "pad") {
          const playDelta =
            canvasToPlay(start.x, 0, layoutFit).x - canvasToPlay(point.x, 0, layoutFit).x;
          const next = clamp(Math.round(start.padding + playDelta), 0, 48);
          setWidgetValue(node, "box_padding", next);
        }
        draw();
      });

      canvas.addEventListener("pointerup", (event) => {
        event.stopPropagation();
        state.dragging = null;
        canvas.style.cursor = "grab";
        draw();
      });
      canvas.addEventListener("pointercancel", () => {
        state.dragging = null;
      });
      canvas.addEventListener("wheel", (event) => event.stopPropagation(), { passive: true });

      function hookStyleNode() {
        const styleNode = connectedNode(node, "style");
        if (!styleNode || styleNode._shortsCaptionsHooked === node.id) {
          if (styleNode) {
            draw();
          }
          return;
        }
        styleNode._shortsCaptionsHooked = node.id;
        for (const item of styleNode.widgets || []) {
          chainCallback(item, "callback", function () {
            draw();
          });
        }
      }

      function applyMessage(message) {
        suppressDefaultMediaPreview(node);
        if (message && message.images) {
          // Never let a leftover images payload build a video player.
          delete message.images;
        }
        if (!message) {
          draw();
          return;
        }
        const caption = firstUi(message, "caption");
        if (caption) {
          state.caption = String(caption);
        }
        const playX = firstUi(message, "play_res_x");
        if (playX) {
          state.playX = Number(playX);
        }
        const playY = firstUi(message, "play_res_y");
        if (playY) {
          state.playY = Number(playY);
        }
        const frameW = firstUi(message, "frame_width");
        if (frameW) {
          state.frameW = Number(frameW);
        }
        const frameH = firstUi(message, "frame_height");
        if (frameH) {
          state.frameH = Number(frameH);
        }
        const ref = firstUi(message, "editor_images");
        if (ref) {
          const url = viewUrl(ref);
          if (url) {
            const img = new Image();
            img.onload = () => {
              state.image = img;
              if (img.naturalWidth) {
                state.frameW = img.naturalWidth;
              }
              if (img.naturalHeight) {
                state.frameH = img.naturalHeight;
              }
              hint.textContent =
                "The overlay follows the preset live. Drag to place; yellow handle: font size; green handle (box on): padding. Queue preview again to refresh the still.";
              draw();
            };
            img.src = url;
          }
        }
        draw();
      }

      node._shortsCaptionsApply = applyMessage;
      node._shortsCaptionsDraw = draw;

      const liveWidgets = [
        "preset",
        "font_size",
        "anchor_pct",
        "pos_x_pct",
        "box_padding",
        "preview",
        "preview_frame",
        ...HIDDEN_STYLE_WIDGETS,
      ];
      for (const name of liveWidgets) {
        const item = widget(node, name);
        if (!item) {
          continue;
        }
        chainCallback(item, "callback", function () {
          draw();
        });
      }

      chainCallback(node, "onConnectionsChange", function () {
        hookStyleNode();
        draw();
      });

      hookStyleNode();

      if (!node.size || node.size[0] < 280) {
        const width = Math.max(node.size?.[0] || 280, 300);
        const height = Math.max(node.size?.[1] || 0, 680);
        if (typeof node.setSize === "function") {
          node.setSize([width, height]);
        } else {
          node.size = [width, height];
        }
      }
      draw();
    });

    chainCallback(nodeType.prototype, "onExecuted", function (message) {
      suppressDefaultMediaPreview(this);
      if (message && message.images) {
        delete message.images;
      }
      if (typeof this._shortsCaptionsApply === "function") {
        this._shortsCaptionsApply(message);
      }
    });
  },
});
