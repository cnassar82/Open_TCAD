// Small DOM and formatting helpers shared by every pane.

export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === "html") el.innerHTML = v;
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const c of children.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export function debounce(fn, ms) {
  let t = null;
  const f = (...a) => { clearTimeout(t); t = setTimeout(() => { t = null; fn(...a); }, ms); };
  f.flush = (...a) => { clearTimeout(t); t = null; fn(...a); };
  f.cancel = () => { clearTimeout(t); t = null; };
  return f;
}

// one call per animation frame, with the latest arguments
export function rafThrottle(fn) {
  let pending = null, args = null;
  return (...a) => {
    args = a;
    if (pending === null) pending = requestAnimationFrame(() => { pending = null; fn(...args); });
  };
}

export function fmt(v, digits = 4) {
  if (v === null || v === undefined || Number.isNaN(v)) return "–";
  if (!Number.isFinite(v)) return v > 0 ? "∞" : "-∞";
  const a = Math.abs(v);
  if (a !== 0 && (a < 1e-3 || a >= 1e5)) return v.toExponential(Math.max(digits - 2, 1)).replace("e+", "e");
  return Number(v.toPrecision(digits)).toString();
}

export function fmtSci(v, digits = 3) {
  if (v === null || v === undefined || Number.isNaN(v)) return "–";
  return v.toExponential(digits - 1).replace("e+", "e");
}

// "nice" tick positions covering [lo, hi]
// Always finite: ticks are counted as integers k * step, at most 200 of them, and a range too
// narrow to resolve in double precision (or not finite) gets its two ends only.
export function niceTicks(lo, hi, target = 6) {
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) return Number.isFinite(lo) ? [lo] : Number.isFinite(hi) ? [hi] : [];
  if (!(hi > lo)) return [lo];
  const span = hi - lo;
  const raw = span / Math.min(Math.max(target, 1), 100);
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const norm = raw / mag;
  const step = (norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10) * mag;
  if (!(step > 0) || step < 1e-12 * Math.max(Math.abs(lo), Math.abs(hi))) return [lo, hi];
  const k0 = Math.ceil(lo / step - 1e-9), k1 = Math.floor(hi / step + 1e-9);
  if (!(k1 - k0 <= 200)) return [lo, hi];
  const out = [];
  for (let k = k0; k <= k1; k++) out.push(k === 0 ? 0 : k * step);
  return out;
}

// integer decades first..last stepping by `step` (>= 1), at most `max` of them; [] if not finite
export function decades(first, last, step = 1, max = 400) {
  if (!Number.isFinite(first) || !Number.isFinite(last) || !(step >= 1)) return [];
  const out = [];
  for (let d = first, n = 0; d <= last && n < max; d += step, n++) out.push(d);
  return out;
}

export function tickLabel(v, step) {
  const d = Math.max(0, -Math.floor(Math.log10(Math.abs(step) || 1) + 1e-9));
  if (Math.abs(v) >= 1e5 || (Math.abs(v) < 1e-3 && v !== 0)) return v.toExponential(1).replace("e+", "e");
  return v.toFixed(Math.min(d, 6));
}

export function download(name, blobOrUrl) {
  if (!blobOrUrl) { toast("Could not make the file (the image may be too large)", "error"); return; }
  const a = document.createElement("a");
  const url = typeof blobOrUrl === "string" ? blobOrUrl : URL.createObjectURL(blobOrUrl);
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  if (typeof blobOrUrl !== "string") setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export function csv(rows) {
  return rows.map((r) => r.map((v) => {
    if (v === null || v === undefined || (typeof v === "number" && Number.isNaN(v))) return "";
    const s = String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  }).join(",")).join("\n") + "\n";
}

export function basename(p) {
  return String(p).split(/[\\/]/).pop();
}

export function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

export function hexToRgb(hex) {
  let s = String(hex || "").trim().replace(/^#/, "");
  if (/^[0-9a-f]{3}$/i.test(s)) s = s.split("").map((c) => c + c).join("");     // #abc -> #aabbcc
  const m = /^([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})/i.exec(s);
  return m ? [parseInt(m[1], 16) / 255, parseInt(m[2], 16) / 255, parseInt(m[3], 16) / 255] : [0.5, 0.5, 0.5];
}

let toastTimer = null;
export function toast(msg, kind = "info", ms = 4000) {
  let el = document.getElementById("toast");
  if (!el) {
    el = h("div", { id: "toast" });
    document.body.append(el);
  }
  el.textContent = msg;
  el.className = "show " + kind;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.className = ""; }, ms);
}
