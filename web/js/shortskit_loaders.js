// Load Sequence / Load Words / Fix Words helpers, and warning display for the motion nodes.
// Dropdowns refresh from /shortskit/catalog without restarting ComfyUI.

import {
  api,
  app,
  chainCallback,
  el,
  fetchWords,
  loadCatalog,
  setComboValues,
  traceWords,
  widget,
  widgetValue,
} from "./shortskit_shared.js";

const WARNING_NODES = new Set([
  "ShortsAnimatedZoom",
  "ShortsAnimatedIcons",
  "ShortsAnimatedCounter",
  "ShortsKineticText",
  "ShortsCostBar",
]);

function addButton(node, label, callback) {
  const button = node.addWidget("button", label, null, callback);
  if (button) {
    button.serialize = false;
    button.options = { ...(button.options || {}), serialize: false };
  }
  return button;
}

function addTextPanel(node, name, height = 70) {
  const box = el(
    "div",
    "font-size:11px;line-height:1.35;white-space:pre-wrap;overflow:auto;padding:4px 6px;" +
      "border-radius:6px;background:rgba(0,0,0,0.25);max-height:" + height + "px;min-height:20px;",
  );
  node.addDOMWidget(name, name, box, {
    serialize: false,
    getMinHeight: () => height + 8,
    getMaxHeight: () => height + 8,
    getHeight: () => height + 8,
  });
  return box;
}

function firstMessage(message, key) {
  const value = message?.[key];
  return Array.isArray(value) ? value : value == null ? [] : [value];
}

// ---- Load Sequence ---------------------------------------------------------

function applyCatalog(node, catalog, status) {
  const episodes = Object.keys(catalog?.episodes || {});
  if (!episodes.length) {
    status.textContent = catalog?.error
      ? `Could not list sequences: ${catalog.error}`
      : `No sequences found under ${catalog?.config?.sequences_root || "the sequences root"}.`;
    return;
  }
  setComboValues(node, "episode", episodes, widgetValue(node, "episode"));
  const episode = widgetValue(node, "episode");
  const sequences = catalog.episodes[episode] || {};
  const names = Object.keys(sequences);
  setComboValues(node, "sequence", names.length ? names : ["(none found)"], widgetValue(node, "sequence"));
  const info = sequences[widgetValue(node, "sequence")];
  const takes = ["latest", ...(info?.takes || []).slice().reverse()];
  setComboValues(node, "take", takes, widgetValue(node, "take", "latest"));
  setComboValues(node, "words", ["auto", "none", ...(catalog.words_files || [])], widgetValue(node, "words", "auto"));
  if (!info) {
    status.textContent = "Pick a sequence.";
    return;
  }
  const take = widgetValue(node, "take", "latest");
  const shownTake = take === "latest" ? `latest = ${info.latest || "single take"}` : `take ${take}`;
  const choice = widgetValue(node, "words", "auto");
  const words =
    choice === "none" ? "words off" : choice === "auto" ? (info.words ? `words: ${info.words}` : "no words file") : `words: ${choice}`;
  status.textContent = `${episode}/${widgetValue(node, "sequence")} · ${shownTake} · ${words}`;
}

function setupLoadSequence(node) {
  const status = addTextPanel(node, "sequence_status", 34);
  status.textContent = "Loading the sequence list...";
  const refresh = async (force) => applyCatalog(node, await loadCatalog(force), status);
  addButton(node, "↻ refresh lists", () => refresh(true));
  for (const name of ["episode", "sequence", "take", "words"]) {
    const item = widget(node, name);
    if (item) {
      chainCallback(item, "callback", () => refresh(false));
    }
  }
  setTimeout(() => refresh(false), 50);
}

// ---- Load Words ------------------------------------------------------------

async function uploadWords(node, refresh) {
  const input = el("input");
  input.type = "file";
  input.accept = ".json,application/json";
  input.onchange = async () => {
    const file = input.files?.[0];
    if (!file) {
      return;
    }
    const body = new FormData();
    body.append("file", file, file.name);
    const response = await api.fetchApi("/shortskit/upload_words", { method: "POST", body });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.error) {
      alert(`Upload failed: ${data.error || response.status}`);
      return;
    }
    const catalog = await loadCatalog(true);
    setComboValues(node, "words_file", catalog.words_files || [data.id], data.id);
    refresh();
  };
  input.click();
}

function setupLoadWords(node) {
  const panel = addTextPanel(node, "words_preview", 70);
  const refresh = async (force = false) => {
    const catalog = await loadCatalog(force);
    if (catalog.words_files?.length) {
      setComboValues(node, "words_file", catalog.words_files, widgetValue(node, "words_file"));
    }
    const data = await fetchWords({
      params: { file: widgetValue(node, "words_file"), offset: widgetValue(node, "time_offset", 0) },
    });
    panel.textContent = data.error ? data.error : data.transcript || "(empty)";
  };
  addButton(node, "↑ upload words.json", () => uploadWords(node, refresh));
  addButton(node, "↻ refresh list", () => refresh(true));
  for (const name of ["words_file", "time_offset"]) {
    const item = widget(node, name);
    if (item) {
      chainCallback(item, "callback", () => refresh(false));
    }
  }
  node._shortskitShowRun = (message) => {
    const text = firstMessage(message, "shortskit_transcript")[0];
    if (text) {
      panel.textContent = text;
    }
  };
  setTimeout(() => refresh(false), 50);
}

// ---- Fix Words -------------------------------------------------------------

function setupFixWords(node) {
  const panel = addTextPanel(node, "fixed_transcript", 110);
  panel.textContent = "Connect words from Load Sequence or Load Words to see the fixed transcript.";
  let timer = null;
  let lastKey = "";
  const refresh = async (force = false) => {
    const source = traceWords(node, String(widgetValue(node, "replacements", "")));
    const key = JSON.stringify(source?.params || null);
    if (!force && key === lastKey) {
      return;
    }
    lastKey = key;
    if (!source) {
      panel.textContent = "Connect words from Load Sequence or Load Words (the transcript shows after a run otherwise).";
      return;
    }
    const data = await fetchWords(source);
    if (data.error) {
      panel.textContent = data.error;
      return;
    }
    const notes = [...(data.changes || []).map((c) => `✓ ${c}`), ...(data.unmatched || []).map((u) => `✗ no match: ${u}`)];
    panel.textContent = data.transcript + (notes.length ? `\n\n${notes.join("\n")}` : "");
  };
  const replacements = widget(node, "replacements");
  if (replacements) {
    chainCallback(replacements, "callback", () => {
      clearTimeout(timer);
      timer = setTimeout(() => refresh(false), 300);
    });
  }
  chainCallback(node, "onConnectionsChange", () => setTimeout(() => refresh(false), 50));
  // Upstream dropdowns can change at any time; poll the traced source (no request unless it changed).
  node._shortskitPoll = setInterval(() => {
    if (!node.graph) {
      clearInterval(node._shortskitPoll);
      return;
    }
    refresh(false);
  }, 1500);
  chainCallback(node, "onRemoved", () => clearInterval(node._shortskitPoll));
  node._shortskitShowRun = (message) => {
    const text = firstMessage(message, "shortskit_transcript")[0];
    const notes = firstMessage(message, "shortskit_changes");
    if (text && !traceWords(node)) {
      panel.textContent = text + (notes.length ? `\n\n${notes.join("\n")}` : "");
    }
  };
  setTimeout(() => refresh(true), 100);
}

// ---- warnings on motion nodes ----------------------------------------------

function showWarnings(node, message) {
  const lines = firstMessage(message, "shortskit_warnings");
  if (!node._shortskitWarn) {
    if (!lines.length) {
      return;
    }
    node._shortskitWarn = addTextPanel(node, "shortskit_warnings", 60);
    node._shortskitWarn.style.color = "#ffcc66";
  }
  node._shortskitWarn.textContent = lines.length ? lines.map((l) => `⚠ ${l}`).join("\n") : "No warnings on the last run.";
  node.setDirtyCanvas?.(true, true);
}

app.registerExtension({
  name: "ShortsKit.Loaders",

  async beforeRegisterNodeDef(nodeType, nodeData) {
    const name = nodeData?.name;
    const setups = {
      ShortsLoadSequence: setupLoadSequence,
      ShortsLoadWords: setupLoadWords,
      ShortsFixWords: setupFixWords,
    };
    if (setups[name]) {
      chainCallback(nodeType.prototype, "onNodeCreated", function () {
        setups[name](this);
      });
      chainCallback(nodeType.prototype, "onExecuted", function (message) {
        this._shortskitShowRun?.(message);
      });
    }
    if (WARNING_NODES.has(name)) {
      chainCallback(nodeType.prototype, "onExecuted", function (message) {
        showWarnings(this, message);
      });
    }
  },
});
