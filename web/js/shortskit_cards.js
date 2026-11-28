// Cards in the Animated Icons editor: "card:N" items come from the card_N inputs.
// Pure helpers (no ComfyUI imports) so they can be tested with node.

export const CARD_SLOTS = 4;
export const CARD_NODES = [
  "ShortsStoryCard",
  "ShortsAlertCard",
  "ShortsRunTimer",
  "ShortsInvoiceCard",
  "ShortsBeforeAfterCard",
  "ShortsChecklistCard",
  "ShortsSeriesProgress",
  "ShortsTeamChat",
];

export function isCardName(name) {
  return /^card:\d+$/.test(String(name || ""));
}

export function cardUrl(nodeClass, params) {
  const query = new URLSearchParams({ node: nodeClass, params: JSON.stringify(params || {}) });
  return `/shortskit/card_render?${query.toString()}`;
}

// Widget values of a card node (only plain values: strings, numbers, booleans).
export function cardParams(cardNode) {
  const params = {};
  for (const w of cardNode?.widgets || []) {
    if (w && w.name && ["string", "number", "boolean"].includes(typeof w.value)) {
      params[w.name] = w.value;
    }
  }
  return params;
}

// [{name: "card:1", slot: 1, label, nodeClass, url|null}] for connected card inputs.
// upstream(node, inputName) returns the node feeding that input (or null).
export function cardEntries(node, upstream) {
  const out = [];
  for (let i = 1; i <= CARD_SLOTS; i += 1) {
    const up = upstream(node, `card_${i}`);
    if (!up) {
      continue;
    }
    const nodeClass = up.comfyClass || up.type || "";
    const url = CARD_NODES.includes(nodeClass) ? cardUrl(nodeClass, cardParams(up)) : null;
    out.push({ name: `card:${i}`, slot: i, label: up.title || nodeClass, nodeClass, url });
  }
  return out;
}
