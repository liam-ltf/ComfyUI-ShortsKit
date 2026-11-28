// Pure helpers for the Animated Icons timeline (no ComfyUI imports, testable with node).

const NORMALIZE = /[^\p{L}\p{N}_%$€]/gu;

export function normalizeToken(token) {
  return String(token ?? "").toLowerCase().replace(/,/g, "").replace(NORMALIZE, "");
}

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

// Word being spoken at time t: the last word that started at or before t (-1 before the first).
export function wordIndexAt(words, t) {
  let found = -1;
  for (let i = 0; i < words.length; i += 1) {
    if (Number(words[i].start) <= t + 1e-6) {
      found = i;
    } else {
      break;
    }
  }
  // After the last word has ended (plus a short grace), nothing is being spoken.
  if (found === words.length - 1 && found >= 0 && t > Number(words[found].end ?? words[found].start) + 0.5) {
    return -1;
  }
  return found;
}

function timeOf(item, words, keyTime, keyWord, keyNth, keyOffset, defaultOffset) {
  if (item[keyTime] != null) {
    return Number(item[keyTime]);
  }
  if (item[keyWord]) {
    const i = findWordIndex(words, item[keyWord], item[keyNth]);
    return i >= 0 ? Number(words[i].start) + Number(item[keyOffset] ?? defaultOffset) : null;
  }
  return null;
}

// Fallback when /shortskit/icons_preview is unreachable: the same rules as parse_timeline
// (exact word matches only; the server also does close matches).
export function localResolve(items, words, clipEnd = null) {
  const out = [];
  items.forEach((spec, src) => {
    const start = timeOf(spec, words, "start", "word", "nth", "offset", -0.08);
    if (start == null || !spec.icon) {
      return;
    }
    let end = timeOf(spec, words, "end", "end_word", "end_nth", "end_offset", 0);
    if (end == null && spec.duration != null) {
      end = start + Number(spec.duration);
    }
    if (end == null) {
      end = clipEnd != null ? clipEnd : start + 2;
    }
    const count = Math.max(1, Number(spec.count) || 1);
    const spacing = Number(spec.spacing ?? 22);
    const stagger = Number(spec.stagger ?? 0.12);
    const animOut = spec.out ?? "fade";
    for (let k = 0; k < count; k += 1) {
      const dx = (k - (count - 1) / 2) * spacing;
      out.push({
        icon: spec.icon, start: start + k * stagger, end, x: Number(spec.x ?? 50) + dx, y: Number(spec.y ?? 30),
        size: Number(spec.size ?? 180), in: spec.in ?? "pop", idle: spec.idle ?? "float", out: animOut,
        in_dur: Number(spec.in_dur ?? 0.35), out_dur: Number(spec.out_dur ?? 0.3), from: spec.from ?? "left",
        to: spec.to ?? (animOut === "slide" ? spec.from ?? "left" : "right"), idle_amp: Number(spec.idle_amp ?? 1),
        rotation: Number(spec.rotation ?? 0), phase: Number(spec.phase ?? out.length * 1.3), src, dx,
      });
    }
  });
  out.sort((a, b) => a.start - b.start);
  return out;
}

// Resolved item with the live (possibly being dragged) values of its timeline entry.
export function liveItem(resolved, spec) {
  if (!spec) {
    return resolved;
  }
  return {
    ...resolved,
    icon: spec.icon ?? resolved.icon,
    x: Number(spec.x ?? 50) + Number(resolved.dx || 0),
    y: Number(spec.y ?? 30),
    size: Number(spec.size ?? resolved.size),
    in: spec.in ?? resolved.in,
    idle: spec.idle ?? resolved.idle,
    out: spec.out ?? resolved.out,
  };
}
