// Inspector controls (the right-hand panel of the active pane).

import { h, fmt } from "./util.js";

export function section(title, children, { open = true, actions = null } = {}) {
  const body = h("div", { class: "sec-body" }, children);
  const head = h("div", { class: "sec-head" }, h("span", { class: "chev" }, "▾"), h("span", {}, title), actions ? h("span", { class: "sec-actions" }, actions) : null);
  const el = h("section", { class: "sec" + (open ? "" : " closed") }, head, body);
  head.addEventListener("click", (e) => { if (!e.target.closest(".sec-actions")) el.classList.toggle("closed"); });
  return el;
}

export function row(label, ...controls) {
  return h("div", { class: "row" }, label ? h("label", {}, label) : null, h("div", { class: "ctl" }, controls));
}

export function select(options, value, onChange, attrs = {}) {
  const el = h("select", attrs);
  for (const o of options) {
    if (o && o.group) {
      const g = h("optgroup", { label: o.group });
      for (const q of o.options) g.append(opt(q));
      el.append(g);
    } else el.append(opt(o));
  }
  el.value = value ?? "";
  el.addEventListener("change", () => onChange(el.value));
  return el;
  function opt(o) {
    const v = typeof o === "object" ? o.value : o, l = typeof o === "object" ? o.label : o;
    return h("option", { value: v }, l);
  }
}

export function toggle(label, checked, onChange, title = null) {
  const input = h("input", { type: "checkbox" });
  input.checked = !!checked;
  input.addEventListener("change", () => onChange(input.checked));
  const el = h("label", { class: "toggle", title }, input, h("span", { class: "track" }), h("span", {}, label));
  el.set = (v) => { input.checked = !!v; };          // show a state changed elsewhere
  return el;
}

export function number(value, onChange, { step = "any", placeholder = "", width = null, title = null } = {}) {
  const el = h("input", { type: "number", step, placeholder, title, class: "num" });
  if (width) el.style.width = width;
  el.value = value === null || value === undefined || Number.isNaN(value) ? "" : value;
  const fire = () => onChange(el.value === "" ? null : Number(el.value));
  el.addEventListener("change", fire);                 // Enter commits through blur: one call
  el.addEventListener("keydown", (e) => { if (e.key === "Enter") el.blur(); });
  return el;
}

export function text(value, onChange, { placeholder = "", title = null } = {}) {
  const el = h("input", { type: "text", placeholder, title, class: "txt" });
  el.value = value ?? "";
  el.addEventListener("change", () => onChange(el.value));
  return el;
}

// slider with a number box; onInput fires while dragging, onChange on release / enter
export function slider(min, max, value, { step = null, onInput = null, onChange = null, digits = 4 } = {}) {
  const st = step || (max - min) / 1000 || 1e-3;
  const r = h("input", { type: "range", min, max, step: st });
  r.value = value;
  const n = h("input", { type: "number", step: "any", class: "num small" });
  n.value = +Number(value).toPrecision(digits);
  r.addEventListener("input", () => { n.value = +Number(r.value).toPrecision(digits); onInput && onInput(+r.value); });
  r.addEventListener("change", () => onChange && onChange(+r.value));
  // a typed value: empty or not a number keeps the slider's; outside the range is clamped
  const commit = () => {
    const v = n.value === "" ? NaN : Number(n.value);
    if (!Number.isFinite(v)) { n.value = +Number(r.value).toPrecision(digits); return; }
    const c = Math.min(Math.max(v, Math.min(min, max)), Math.max(min, max));
    r.value = c;
    n.value = +Number(c).toPrecision(digits);
    onInput && onInput(c);
    onChange && onChange(c);
  };
  n.addEventListener("change", commit);
  n.addEventListener("keydown", (e) => { if (e.key === "Enter") n.blur(); });
  const el = h("div", { class: "slider" }, r, n);
  el.set = (v) => { r.value = v; n.value = +Number(v).toPrecision(digits); };
  return el;
}

// two sliders for a [lo, hi] range
export function rangePair(min, max, lo, hi, onInput, { digits = 4 } = {}) {
  let a = lo, b = hi;
  // a thumb pushed past the other one stops there, and shows where it stopped
  const sa = slider(min, max, lo, { digits, onInput: (v) => { a = Math.min(v, b); if (a !== v) sa.set(a); onInput(a, b); } });
  const sb = slider(min, max, hi, { digits, onInput: (v) => { b = Math.max(v, a); if (b !== v) sb.set(b); onInput(a, b); } });
  const el = h("div", { class: "rangepair" }, h("span", { class: "mini" }, "from"), sa, h("span", { class: "mini" }, "to"), sb);
  el.set = (x, y) => { a = x; b = y; sa.set(x); sb.set(y); };
  return el;
}

export function button(label, onClick, { primary = false, title = null, icon = null, small = false } = {}) {
  return h("button", { class: (primary ? "primary " : "") + (small ? "small" : ""), title, onclick: onClick }, icon ? h("span", { class: "ico" }, icon) : null, label);
}

export function buttons(...list) {
  return h("div", { class: "btns" }, list);
}

export function segmented(options, value, onChange) {
  const el = h("div", { class: "seg" });
  const set = (v) => { for (const b of el.children) b.classList.toggle("on", b.dataset.v === v); };
  for (const o of options) {
    el.append(h("button", { "data-v": o.value, title: o.title || o.label, onclick: () => { set(o.value); onChange(o.value); } },
      o.icon ? h("span", { class: "ico" }, o.icon) : null, o.label));
  }
  set(value);
  el.set = set;
  return el;
}

export function swatch(colour, onChange = null) {
  if (!onChange) return h("span", { class: "swatch", style: { background: colour } });
  const el = h("input", { type: "color", class: "swatch-in" });
  el.value = colour;
  el.addEventListener("input", () => onChange(el.value));
  return el;
}

export function note(textContent) {
  return h("div", { class: "note" }, textContent);
}

export function kv(pairs) {
  return h("div", { class: "kv" }, pairs.map(([k, v]) => [h("span", { class: "k" }, k), h("span", { class: "v" }, typeof v === "number" ? fmt(v, 5) : v)]));
}

// table with header row; rows: arrays
export function table(head, rows) {
  return h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, head.map((c) => h("th", {}, c)))),
    h("tbody", {}, rows.map((r) => h("tr", {}, r.map((c) => h("td", {}, c === null || c === undefined ? "–" : c))))));
}
