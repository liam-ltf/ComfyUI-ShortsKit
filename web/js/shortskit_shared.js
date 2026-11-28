// Shared helpers for the ShortsKit frontend extensions (no extension is registered here).

import { app } from "../../../scripts/app.js";
import { api } from "../../../scripts/api.js";

export { app, api };

export const WORDS_SOURCES = new Set(["ShortsLoadSequence", "ShortsLoadWords"]);

export function chainCallback(object, property, callback) {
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

export function widget(node, name) {
  return node?.widgets?.find((item) => item.name === name);
}

export function widgetValue(node, name, fallback = "") {
  const item = widget(node, name);
  return item == null || item.value == null ? fallback : item.value;
}

export function setWidgetValue(node, name, value) {
  const item = widget(node, name);
  if (!item || item.value === value) {
    return;
  }
  item.value = value;
  if (typeof item.callback === "function") {
    try {
      item.callback(value, node, app.canvas);
    } catch (_err) {
      // A widget callback must not break the editor.
    }
  }
  node.setDirtyCanvas?.(true, true);
  app.graph?.setDirtyCanvas?.(true, true);
}

export function setComboValues(node, name, values, preferred) {
  const item = widget(node, name);
  if (!item || !Array.isArray(values) || !values.length) {
    return;
  }
  item.options = item.options || {};
  item.options.values = values.slice();
  if (preferred != null && values.includes(preferred)) {
    item.value = preferred;
  } else if (!values.includes(item.value)) {
    setWidgetValue(node, name, values[0]);
  }
  node.setDirtyCanvas?.(true, true);
}

export function hideWidget(item) {
  if (!item) {
    return;
  }
  item.hidden = true;
  item._shortskitSize = item.computeSize;
  item.computeSize = () => [0, -4];
}

export function showWidget(item) {
  if (!item) {
    return;
  }
  item.hidden = false;
  if (item._shortskitSize) {
    item.computeSize = item._shortskitSize;
  } else {
    delete item.computeSize;
  }
}

export function apiUrl(path) {
  return typeof api?.apiURL === "function" ? api.apiURL(path) : path;
}

export function withQuery(path, params) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params || {})) {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  }
  const text = query.toString();
  return apiUrl(text ? `${path}?${text}` : path);
}

export async function getJson(path, params) {
  try {
    const response = await fetch(withQuery(path, params));
    const data = await response.json().catch(() => ({}));
    if (!response.ok && !data.error) {
      data.error = `HTTP ${response.status}`;
    }
    return data;
  } catch (err) {
    return { error: String(err) };
  }
}

let catalogPromise = null;

export function loadCatalog(force = false) {
  if (force || !catalogPromise) {
    catalogPromise = getJson("/shortskit/catalog").catch((err) => ({ error: String(err), episodes: {} }));
  }
  return catalogPromise;
}

export function nodeClass(node) {
  return node?.comfyClass || node?.type || "";
}

function graphLink(id) {
  const links = app.graph?.links;
  if (!links || id == null) {
    return null;
  }
  return typeof links.get === "function" ? links.get(id) : links[id];
}

export function upstreamNode(node, inputName) {
  const input = node?.inputs?.find((item) => item.name === inputName);
  if (!input || input.link == null) {
    return null;
  }
  const link = graphLink(input.link);
  if (!link) {
    return null;
  }
  return app.graph?.getNodeById?.(link.origin_id) ?? null;
}

// Follow a node's "words" input up to Load Sequence / Load Words, collecting Fix Words rules
// (closest to the source first, which is the order the nodes apply them).
export function traceWords(node, extraFixes = "") {
  const fixes = [];
  let current = upstreamNode(node, "words");
  for (let depth = 0; current && depth < 16; depth += 1) {
    const kind = nodeClass(current);
    if (kind === "ShortsFixWords") {
      fixes.unshift(String(widgetValue(current, "replacements", "")));
      current = upstreamNode(current, "words");
      continue;
    }
    if (extraFixes) {
      fixes.push(extraFixes);
    }
    if (kind === "ShortsLoadSequence") {
      return {
        kind: "sequence",
        node: current,
        params: {
          episode: widgetValue(current, "episode"),
          sequence: widgetValue(current, "sequence"),
          take: widgetValue(current, "take", "latest"),
          words: widgetValue(current, "words", "auto"),
          fixes: fixes.filter(Boolean).join("\n"),
        },
      };
    }
    if (kind === "ShortsLoadWords") {
      return {
        kind: "file",
        node: current,
        params: {
          file: widgetValue(current, "words_file"),
          offset: widgetValue(current, "time_offset", 0),
          fixes: fixes.filter(Boolean).join("\n"),
        },
      };
    }
    return null;
  }
  return null;
}

// Find a Load Sequence upstream of any input (images go through Burn Captions etc.).
export function traceSequence(node, maxDepth = 10) {
  const seen = new Set();
  const stack = [[node, 0]];
  while (stack.length) {
    const [current, depth] = stack.pop();
    if (!current || seen.has(current.id) || depth > maxDepth) {
      continue;
    }
    seen.add(current.id);
    if (current !== node && nodeClass(current) === "ShortsLoadSequence") {
      return {
        episode: widgetValue(current, "episode"),
        sequence: widgetValue(current, "sequence"),
        take: widgetValue(current, "take", "latest"),
      };
    }
    for (const input of current.inputs || []) {
      const up = upstreamNode(current, input.name);
      if (up) {
        stack.push([up, depth + 1]);
      }
    }
  }
  return null;
}

export function fetchWords(source) {
  return getJson("/shortskit/words", source.params);
}

export function stillUrl(sequence, seconds, width = 360) {
  return withQuery("/shortskit/still", { ...sequence, t: Math.max(0, Number(seconds) || 0).toFixed(3), width });
}

export function stripUrl(sequence, step = 0.5, width = 180, image = false) {
  return withQuery("/shortskit/strip", { ...sequence, step, width, image: image ? 1 : "" });
}

export async function postJson(path, body) {
  try {
    const response = await fetch(apiUrl(path), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok && !data.error) {
      data.error = `HTTP ${response.status}`;
    }
    return data;
  } catch (err) {
    return { error: String(err) };
  }
}

export function iconUrl(dir, file) {
  return withQuery("/shortskit/icon", { dir, file });
}

export { normalizeToken } from "./shortskit_timeline.js";

export function el(tag, style = "", text = "") {
  const node = document.createElement(tag);
  if (style) {
    node.style.cssText = style;
  }
  if (text) {
    node.textContent = text;
  }
  return node;
}
