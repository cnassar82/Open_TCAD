// Colour maps and the value -> colour transform (log, abs, signed doping decades).
//
// Every renderer gets per-vertex colour coordinates t in [0, 1] (NaN -> -1: drawn in the "no value"
// colour); the transform also gives the colour bar its ticks and the status bar its readout.

import { niceTicks, tickLabel, fmt, fmtSci, decades } from "./util.js";

const STOPS = {
  viridis: ["#440154", "#482878", "#3e4a89", "#31688e", "#26828e", "#1f9e89", "#35b779", "#6ece58", "#b5de2b", "#fde725"],
  plasma: ["#0d0887", "#47039f", "#7301a8", "#9c179e", "#bd3786", "#d8576b", "#ed7953", "#fb9f3a", "#fdca26", "#f0f921"],
  turbo: ["#30123b", "#4145ab", "#4675ed", "#39a2fc", "#1bcfd4", "#24eca6", "#61fc6c", "#a4fc3b", "#d1e835", "#f3c63a", "#fe9b2d", "#f36315", "#d93806", "#b11901", "#7a0403"],
  coolwarm: ["#3b4cc0", "#6788ee", "#9abbff", "#c9d7f0", "#edd1c2", "#f7a889", "#e26952", "#b40426"],
  inferno: ["#000004", "#1b0c41", "#4a0c6b", "#781c6d", "#a52c60", "#cf4446", "#ed6925", "#fb9b06", "#f7d13d", "#fcffa4"],
  gray: ["#111111", "#f5f5f5"],
  // Sentaurus-style signed doping: p blue, junction green, n red (positions as in suprem_viewer.py)
  doping: [[0.0, "#00008c"], [0.18, "#0032ff"], [0.36, "#00b4ff"], [0.5, "#00d250"], [0.62, "#e6e600"], [0.8, "#ff8200"], [1.0, "#b40000"]],
};
export const CMAPS = ["viridis", "turbo", "plasma", "inferno", "coolwarm", "gray", "doping"];

function rgb(hex) {
  return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
}

// 256 x RGBA8 lookup table
export function lut(name) {
  const stops = STOPS[name] || STOPS.viridis;
  const pts = stops.map((s, i) => (Array.isArray(s) ? [s[0], rgb(s[1])] : [i / (stops.length - 1), rgb(s)]));
  const out = new Uint8Array(256 * 4);
  for (let i = 0; i < 256; i++) {
    const t = i / 255;
    let k = 0;
    while (k < pts.length - 2 && t > pts[k + 1][0]) k++;
    const [t0, c0] = pts[k], [t1, c1] = pts[k + 1];
    const f = t1 > t0 ? Math.min(Math.max((t - t0) / (t1 - t0), 0), 1) : 0;
    for (let j = 0; j < 3; j++) out[i * 4 + j] = Math.round(c0[j] + f * (c1[j] - c0[j]));
    out[i * 4 + 3] = 255;
  }
  return out;
}

export function lutCss(name, vertical = true) {
  const t = lut(name);
  const parts = [];
  for (let i = 0; i <= 16; i++) {
    const k = Math.round((i / 16) * 255) * 4;
    parts.push(`rgb(${t[k]},${t[k + 1]},${t[k + 2]}) ${(i / 16) * 100}%`);
  }
  return `linear-gradient(${vertical ? "to top" : "to right"}, ${parts.join(",")})`;
}

export const NAN_T = -1e6;   // "no value" sentinel (the shaders test t < -1e3)
const T_MIN = -100, T_MAX = 101;   // valid t are clamped here: far beyond [0, 1], far above -1e3
export const isNanT = (t) => !(t >= -1e3);
const clampT = (t) => (t < T_MIN ? T_MIN : t > T_MAX ? T_MAX : t);
const FLOOR = 12.0;        // decades below 1e12 carry no information: squeezed to a thin band
const FLOOR_SLOPE = 0.05;
function squeeze(d) {
  const sq = FLOOR * (1 - FLOOR_SLOPE);
  const a = Math.abs(d);
  const s = Math.sign(d);
  if (a <= FLOOR) return d * FLOOR_SLOPE;
  return s * (a - sq);
}

// The scale of one field under the chosen options.
// field: {name, log, signed, doping}; opts: {log, abs, cmap, min, max}; raw: Float32Array
export function makeScale(field, opts, raw, keep = null) {
  const name = field ? field.name : "";
  const signed = !!(field && field.signed && opts.log && !opts.abs);
  const density = !!(field && (field.doping || field.log));
  let display;
  if (signed) display = (v) => Math.sign(v) * Math.log10(Math.max(Math.abs(v), 1));
  else if (opts.log) {
    if (opts.abs || (field && field.signed)) display = (v) => Math.log10(Math.max(Math.abs(v), density ? 1 : 1e-300));
    else display = density ? (v) => Math.log10(Math.max(v, 1)) : (v) => (v > 0 ? Math.log10(v) : NaN);
  } else if (opts.abs) display = Math.abs;
  else display = (v) => v;

  // automatic range over the finite displayed values (only `keep` entries when given)
  let lo = Infinity, hi = -Infinity;
  const logDensity = opts.log && density && !signed && !opts.abs && !(field && field.signed);
  if (raw) {
    for (let i = 0; i < raw.length; i++) {
      if (keep && !keep[i]) continue;
      const v = raw[i];
      if (v !== v || (logDensity && v <= 0)) continue;
      const d = display(v);
      if (d === d && Number.isFinite(d)) {
        if (d < lo) lo = d;
        if (d > hi) hi = d;
      }
    }
  }
  if (!(hi >= lo)) { lo = 0; hi = 1; }
  if (opts.log && !signed) lo = Math.max(lo, hi - 12);     // at most 12 decades by default
  if (signed) {
    const top = Math.max(Math.abs(lo), Math.abs(hi), FLOOR + 1);
    lo = -top; hi = top;
  }
  const autoLo = lo, autoHi = hi;
  if (opts.min !== null && opts.min !== undefined && opts.min !== "" && Number.isFinite(+opts.min)) lo = +opts.min;
  if (opts.max !== null && opts.max !== undefined && opts.max !== "" && Number.isFinite(+opts.max)) hi = +opts.max;
  if (hi < lo) [lo, hi] = [hi, lo];                       // a range typed the wrong way round
  if (hi === lo) hi = lo + (Math.abs(lo) * 1e-6 || 1e-12);

  // signed doping: 0 (the junction) always sits at t = 0.5 (green), whatever the range: each side
  // maps its own half of the colours
  const c0 = signed ? squeeze(lo) : lo, c1 = signed ? squeeze(hi) : hi;
  const span = c1 - c0;
  const sT = (d) => {
    const q = squeeze(d);
    if (c0 < 0 && c1 > 0) return q >= 0 ? 0.5 + 0.5 * q / c1 : 0.5 - 0.5 * q / c0;
    return (q - c0) / span;
  };
  const toT = signed
    ? (v) => { if (v !== v) return NAN_T; const t = sT(display(v)); return t === t ? clampT(t) : NAN_T; }
    : (v) => { if (v !== v) return NAN_T; const d = display(v); return Number.isFinite(d) ? clampT((d - c0) / span) : (d === Infinity ? T_MAX : d === -Infinity ? T_MIN : NAN_T); };

  // ticks: positions in [0, 1] with labels
  let ticks = [];
  if (signed) {
    const first = Math.ceil(FLOOR), last = Math.floor(Math.max(Math.abs(lo), Math.abs(hi)));
    const step = last - first > 6 ? 2 : 1;
    for (const d of decades(first + step, last, step)) {
      for (const s of [-1, 1]) {
        const v = s * d;
        if (v >= lo && v <= hi) ticks.push({ t: sT(v), text: `${s < 0 ? "-" : ""}1e${d}` });
      }
    }
    if (lo <= 0 && hi >= 0) ticks.push({ t: sT(0), text: "0" });
    ticks.sort((a, b) => a.t - b.t);
  } else if (opts.log) {
    const span10 = hi - lo;
    const step = span10 > 12 ? 2 : span10 > 2.5 ? 1 : 0;
    if (step) {
      for (const d of decades(Math.ceil(lo), Math.floor(hi), step)) ticks.push({ t: (d - lo) / (hi - lo), text: `1e${d}` });
    } else {
      const tk = niceTicks(lo, hi, 5);
      ticks = tk.map((d) => ({ t: (d - lo) / (hi - lo), text: fmtSci(Math.pow(10, d), 2) }));
    }
  } else {
    const tk = niceTicks(lo, hi, 6);
    const st = tk.length > 1 ? tk[1] - tk[0] : 1;
    ticks = tk.map((v) => ({ t: (v - lo) / (hi - lo), text: tickLabel(v, st) }));
  }
  ticks = ticks.filter((k) => k.t >= -1e-6 && k.t <= 1 + 1e-6);

  let label = name;
  if (signed) label = `${name} (signed log: + n, − p)`;
  else if (opts.log) label = `log₁₀ ${opts.abs ? "|" + name + "|" : name}`;
  else if (opts.abs) label = `|${name}|`;
  const readout = (v) => (v === null || v === undefined || v !== v ? "–" : (density || opts.log ? fmtSci(v, 4) : fmt(v, 5)));
  return {
    signed, lo, hi, autoLo, autoHi, toT, ticks, label, display, readout,
    cmap: signed ? "doping" : (opts.cmap || "viridis"),
  };
}

// fill out[i] = toT(raw[i]) (Float32Array)
export function colourCoords(scale, raw, out = null, blank = null) {
  out = out || new Float32Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = blank && blank[i] ? NAN_T : scale.toT(raw[i]);
  return out;
}
