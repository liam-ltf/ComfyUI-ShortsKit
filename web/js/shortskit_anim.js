// Animated Icons preview math: the same formulas as motion/icons.py item_state and
// motion/easing.py ease. The numbers come from /shortskit/anim_spec (ANIM_PARAMS in Python);
// DEFAULT_PARAMS is only a fallback and is checked against Python by the tests.
// No imports, so it can be tested with plain node.

export const DEFAULT_PARAMS = {
  ramp_easing: "ease_in_out",
  in: {
    pop: { scale_easing: "ease_out_back", alpha_rate: 3.0 },
    slide: { easing: "ease_out_cubic", distance: 2.5 },
    drop: { easing: "ease_out_bounce" },
    fade: {},
    none: {},
  },
  idle: {
    none: {},
    float: { y_amp: 0.01, y_period: 2.6, x_amp: 0.006, x_period: 3.7, rot_amp: 2.0, rot_period: 3.1 },
    bob: { amp: 0.014, half_period: 0.55 },
    wiggle: { rot_amp: 7.0, period: 0.42 },
    pulse: { amp: 0.07, period: 0.8 },
    orbit: { x_amp: 0.025, y_amp: 0.012, period: 3.0 },
  },
  out: {
    fade: {},
    shrink: { easing: "ease_in_back" },
    slide: { distance: 3.0, power: 3.0 },
    none: {},
  },
  directions: { left: [-1, 0], right: [1, 0], top: [0, -1], bottom: [0, 1] },
};

export function ease(t, kind = "linear") {
  t = Math.min(1, Math.max(0, Number(t)));
  switch (kind) {
    case "linear":
      return t;
    case "ease_in":
      return t * t * t;
    case "ease_out":
    case "ease_out_cubic":
      return 1 - (1 - t) ** 3;
    case "ease_in_out":
      return t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;
    case "ease_out_back": {
      const c1 = 1.70158;
      const c3 = c1 + 1;
      return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2;
    }
    case "ease_in_back": {
      const c1 = 1.70158;
      return (c1 + 1) * t ** 3 - c1 * t ** 2;
    }
    case "ease_out_bounce": {
      const n1 = 7.5625;
      const d1 = 2.75;
      if (t < 1 / d1) return n1 * t * t;
      if (t < 2 / d1) {
        t -= 1.5 / d1;
        return n1 * t * t + 0.75;
      }
      if (t < 2.5 / d1) {
        t -= 2.25 / d1;
        return n1 * t * t + 0.9375;
      }
      t -= 2.625 / d1;
      return n1 * t * t + 0.984375;
    }
    default:
      return t;
  }
}

// item: a resolved item from /shortskit/icons_preview ({start, end, x, y, size, in, idle, out, ...}).
// Returns {cx, cy, scale, rotation, alpha} in canvas px (w x h), or null when off screen.
export function itemState(item, t, w, h, params = DEFAULT_PARAMS) {
  const P = params || DEFAULT_PARAMS;
  const start = Number(item.start);
  const end = Number(item.end);
  if (t < start || t > end) {
    return null;
  }
  const dirs = P.directions || DEFAULT_PARAMS.directions;
  const size = Number(item.size ?? 180);
  const inDur = Number(item.in_dur ?? 0.35);
  const outDur = Number(item.out_dur ?? 0.3);
  const animIn = item.in ?? "pop";
  const animIdle = item.idle ?? "float";
  const animOut = item.out ?? "fade";
  const u = t - start;
  const r = end - t;
  let cx = (Number(item.x ?? 50) / 100) * w;
  let cy = (Number(item.y ?? 30) / 100) * h;
  let scale = 1;
  let rot = Number(item.rotation ?? 0);
  let alpha = 1;
  const pi = inDur > 0 ? Math.min(1, u / inDur) : 1;
  let q = P.in?.[animIn] || {};
  if (animIn === "pop") {
    scale *= Math.max(0, ease(pi, q.scale_easing));
    alpha *= Math.min(1, pi * q.alpha_rate);
  } else if (animIn === "slide") {
    const [dx, dy] = dirs[item.from ?? "left"] || [-1, 0];
    const dist = size * q.distance;
    const k = 1 - ease(pi, q.easing);
    cx += dx * dist * k;
    cy += dy * dist * k;
    alpha *= pi;
  } else if (animIn === "drop") {
    cy -= (cy + size) * (1 - ease(pi, q.easing));
  } else if (animIn === "fade") {
    alpha *= pi;
  }
  const a = Number(item.idle_amp ?? 1);
  const ph = Number(item.phase ?? 0);
  const ramp = ease(pi, P.ramp_easing);
  const TAU = 2 * Math.PI;
  q = P.idle?.[animIdle] || {};
  if (animIdle === "float") {
    cy += ramp * a * q.y_amp * h * Math.sin((TAU * u) / q.y_period + ph);
    cx += ramp * a * q.x_amp * w * Math.sin((TAU * u) / q.x_period + ph);
    rot += ramp * a * q.rot_amp * Math.sin((TAU * u) / q.rot_period + ph);
  } else if (animIdle === "bob") {
    cy -= ramp * a * q.amp * h * Math.abs(Math.sin((Math.PI * u) / q.half_period + ph));
  } else if (animIdle === "wiggle") {
    rot += ramp * a * q.rot_amp * Math.sin((TAU * u) / q.period + ph);
  } else if (animIdle === "pulse") {
    scale *= 1 + ramp * a * q.amp * Math.sin((TAU * u) / q.period + ph);
  } else if (animIdle === "orbit") {
    cx += ramp * a * q.x_amp * w * Math.cos((TAU * u) / q.period + ph);
    cy += ramp * a * q.y_amp * h * Math.sin((TAU * u) / q.period + ph);
  }
  if (outDur > 0 && r < outDur && animOut !== "none") {
    const po = 1 - r / outDur;
    q = P.out?.[animOut] || {};
    if (animOut === "fade") {
      alpha *= 1 - po;
    } else if (animOut === "shrink") {
      scale *= Math.max(0, 1 - ease(po, q.easing));
    } else if (animOut === "slide") {
      const [dx, dy] = dirs[item.to ?? "right"] || [1, 0];
      const k = po ** q.power;
      cx += dx * size * q.distance * k;
      cy += dy * size * q.distance * k;
      alpha *= 1 - po;
    }
  }
  return { cx, cy, scale, rotation: rot, alpha: Math.max(0, Math.min(1, alpha)) };
}
