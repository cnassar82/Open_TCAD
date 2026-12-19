// Pieces shared by the 2D and 3D structure panes.

import { h } from "../util.js";
import { CMAPS } from "../colormaps.js";
import { section, row, select, toggle, number, swatch } from "../ui.js";

export function defaultField(meta) {
  const names = meta.fields.map((f) => f.name);
  return names.includes("NetDoping") ? "NetDoping" : null;
}

export function fieldInfo(meta, name) {
  return meta.fields.find((f) => f.name === name) || { name, log: false, signed: false, doping: false };
}

export function defaultOpts(info) {
  return { log: !!(info && info.log), abs: false, cmap: "viridis", min: null, max: null };
}

// "Field" section: field picker, log / abs, colour map, range
export function fieldSection(meta, state, onChange, extra = []) {
  const info = state.field ? fieldInfo(meta, state.field) : null;
  const doping = meta.fields.filter((f) => f.doping).map((f) => ({ value: f.name, label: f.label || f.name }));
  const other = meta.fields.filter((f) => !f.doping).map((f) => ({ value: f.name, label: f.label || f.name }));
  const fieldSel = select([{ value: "", label: "Material" },
    ...(doping.length ? [{ group: "Doping", options: doping }] : []),
    ...(other.length ? [{ group: "Fields", options: other }] : [])], state.field || "", (v) => {
    const f = v || null;
    const fi = f ? fieldInfo(meta, f) : null;
    onChange({ field: f, opts: { ...state.opts, log: !!(fi && fi.log), abs: false, min: null, max: null } }, true);
  });
  const o = state.opts;
  const scale = state.scale;
  const children = [row("Field", fieldSel)];
  if (state.field) {
    children.push(row("", toggle("log₁₀", o.log, (v) => onChange({ opts: { ...o, log: v, min: null, max: null } })),
      toggle("|abs|", o.abs, (v) => onChange({ opts: { ...o, abs: v, min: null, max: null } }))));
    if (!(info && info.signed && o.log && !o.abs)) {
      children.push(row("Colours", select(CMAPS.filter((c) => c !== "doping"), o.cmap, (v) => onChange({ opts: { ...o, cmap: v } }))));
    } else {
      const which = info.name === "NetActive"
        ? "Active dopant only: an implant shows once an anneal activates it."
        : info.name === "NetDoping" && meta.fields.some((f) => f.name === "NetActive")
          ? "All dopant (chemical): an implant shows at once; Net active doping shows what an anneal has activated."
          : "";
      children.push(h("div", { class: "note" }, `Signed doping map: n-type red, p-type blue, junction green. Scale in decades (−18 = 1e18 acceptors). ${which}`));
    }
    const ph = (v) => (scale && Number.isFinite(v) ? String(+v.toPrecision(4)) : "auto");
    children.push(row("Range", number(o.min, (v) => onChange({ opts: { ...o, min: v } }), { placeholder: ph(scale && scale.autoLo), width: "46%" }),
      number(o.max, (v) => onChange({ opts: { ...o, max: v } }), { placeholder: ph(scale && scale.autoHi), width: "46%" })));
  }
  children.push(...extra);
  return section("Field", children);
}

// "Regions" section: visibility, field colouring, (3D) opacity
export function regionSection(regions, styles, onChange, { opacity = false } = {}) {
  const rows = regions.map((r, i) => {
    const s = styles[i];
    const eye = h("button", { class: "icon eye" + (s.visible ? " on" : ""), title: "Show / hide", onclick: () => onChange(i, { visible: !s.visible }) }, s.visible ? "◉" : "○");
    const fld = h("button", { class: "icon" + (s.field ? " on" : ""), title: "Colour by the field (off: material colour)", onclick: () => onChange(i, { field: !s.field }) }, "▦");
    const op = opacity ? h("input", { type: "range", min: 0.05, max: 1, step: 0.05, value: s.opacity, class: "op", title: "Opacity",
      oninput: (e) => onChange(i, { opacity: +e.target.value }, true) }) : null;
    return h("div", { class: "region" + (s.visible ? "" : " off") }, eye, swatch(r.colour), h("span", { class: "rname", title: `region ${r.id}` }, r.material), op, fld);
  });
  return section("Regions", rows);
}

// fill NaN corners with the mean of the triangle's finite corners (smooth shading next to a hole)
export function patchCorners(corner, flat) {
  const out = new Float32Array(corner.length);
  for (let t = 0; t < flat.length; t++) {
    for (let k = 0; k < 3; k++) {
      const v = corner[3 * t + k];
      out[3 * t + k] = v === v ? v : flat[t];
    }
  }
  return out;
}

export function regionLegend(regions, styles) {
  return regions.filter((r, i) => styles[i].visible).map((r) => ({ colour: r.colour, text: r.material }));
}
