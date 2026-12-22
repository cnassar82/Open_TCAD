// Material layers crossed by vertical lines: top, bottom and thickness per material.

import { h, fmt, download, csv } from "../util.js";
import * as api from "../api.js";
import { Pane } from "../workspace.js";
import { section, row, number, slider, button, buttons, segmented, note } from "../ui.js";
import { toast } from "../util.js";

export class ThicknessPane extends Pane {
  constructor(ws, spec) {
    super(ws, { title: "Material thicknesses", badge: "layers", icon: "⇹" });
    this.doc = spec.doc;
    this.source = spec.source || null;
    this.x0 = spec.x0;
    this.x1 = spec.x1;
    this.samples = spec.samples || 11;
    this.unit = "nm";
    this.strip = h("div", { class: "pane-strip" });
    this.content = h("div", { class: "table-wrap" });
    this.body.append(h("div", { class: "curves" }, this.strip, this.content));
    this._buildStrip();
    this.fetch();
  }

  spec() { return { kind: "thickness", doc: this.doc, x0: this.x0, x1: this.x1, samples: this.samples }; }

  _source() { return this.source && this.ws.panes.includes(this.source) && this.source.meta ? this.source : null; }
  _position() { return (this.x0 + this.x1) / 2; }
  _isSingle() { return Math.abs(this.x1 - this.x0) < 1e-12; }

  _slideTo(v) {
    const s = this._source();
    const half = Math.abs(this.x1 - this.x0) / 2;
    if (s) {
      const [lo, hi] = s.meta.bounds[0];
      const clamped = Math.min(Math.max(v, lo + half), hi - half);
      this.x0 = clamped - half;
      this.x1 = clamped + half;
      s.thicknessRange = { x0: this.x0, x1: this.x1 };
      if (s.st.cut1 && s.st.cut1.axis === "v") { s.st.cut1.value = clamped; s.st.cut1.show = true; }
      s.apply();
    } else {
      this.x0 = v - half;
      this.x1 = v + half;
    }
    this._syncStrip();
    clearTimeout(this._slideTimer);
    this._slideTimer = setTimeout(() => this.fetch(), 40);
  }

  _syncStrip() {
    const s = this.strip.querySelector(".slider");
    if (s && !this._stripDragging) s.set(this._position());
  }

  _buildStrip() {
    if (this._stripDragging) return;
    const s = this._source();
    const b = s ? s.meta.bounds[0] : null;
    const xName = s ? s._axisNames().h : "x";
    const what = this._isSingle() ? "Vertical line" : "Range centre";
    const control = b
      ? slider(b[0], b[1], this._position(), { onInput: (v) => this._slideTo(v), onChange: () => this.refreshInspector() })
      : number(this._position(), (v) => { if (v !== null) { this._slideTo(v); this.refreshInspector(); } });
    control.addEventListener("pointerdown", () => { this._stripDragging = true; });
    if (!this._stripDone) {
      this._stripDone = () => { if (this._stripDragging) { this._stripDragging = false; this.refreshInspector(); } };
      window.addEventListener("pointerup", this._stripDone);
    }
    control.addEventListener("change", this._stripDone);
    this.strip.replaceChildren(h("span", { class: "muted small" }, `${what}, ${xName} (µm)`), control);
  }

  async fetch() {
    const seq = (this._seq = (this._seq || 0) + 1);
    try {
      const n = this._isSingle() ? 1 : this.samples;
      const { rows } = await api.post("thickness", { id: this.doc.id, x0: this.x0, x1: this.x1, samples: n });
      if (seq !== this._seq || this._destroyed) return;     // a newer range is on its way
      this.rows = rows;
      this.setTitle(`Layers · ${this.doc.title}  x = ${fmt(this.x0, 4)}${n > 1 ? " … " + fmt(this.x1, 4) : ""}`, "layers");
      this._buildStrip();
      this.draw();
      if (this.source && this.ws.panes.includes(this.source)) { this.source.thicknessRange = { x0: this.x0, x1: this.x1 }; this.source.apply(); }
    } catch (e) { this.error(e); }
  }

  draw() {
    if (!this.rows) return;
    const k = this.unit === "nm" ? 1000 : 1;
    const u = this.unit;
    const sorted = [...this.rows].sort((a, b) => (a.x_um - b.x_um) || (a.top_y_um - b.top_y_um));
    const xs = [...new Set(sorted.map((r) => r.x_um))];
    const body = sorted.map((r) => h("tr", {}, h("td", {}, fmt(r.x_um, 5)), h("td", {}, h("span", { class: "swatch", style: { background: matColour(r.material) } }), " ", r.material),
      h("td", { class: "num" }, fmt(r.top_y_um * k, 5)), h("td", { class: "num" }, fmt(r.bottom_y_um * k, 5)), h("td", { class: "num strong" }, fmt(r.thickness_um * k, 5))));
    let chips;
    if (xs.length === 1) {
      // Single vertical line: show each physical layer separately in top-to-bottom order
      chips = sorted.map((r) => h("span", { class: "chip" },
        h("span", { class: "swatch", style: { background: matColour(r.material) } }),
        `${r.material}: ${fmt(r.thickness_um * k, 4)} ${u}`));
    } else {
      const per = new Map();
      for (const r of sorted) per.set(r.material, (per.get(r.material) || 0) + r.thickness_um / xs.length);
      chips = [...per].map(([m, t]) => h("span", { class: "chip" },
        h("span", { class: "swatch", style: { background: matColour(m) } }),
        `${m}: ${fmt(t * k, 4)} ${u}`));
    }
    this.content.replaceChildren(
      h("div", { class: "summary" }, chips,
        h("span", { class: "muted small" }, xs.length > 1 ? ` (mean over ${xs.length} lines)` : "")),
      h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, ["x (µm)", "material", `top (${u})`, `bottom (${u})`, `thickness (${u})`].map((c) => h("th", {}, c)))), h("tbody", {}, body)));
  }

  inspector() {
    const s = this._source();
    const b = s ? s.meta.bounds[0] : null;
    const xName = s ? s._axisNames().h : "x";
    const what = this._isSingle() ? "Vertical line" : "Range centre";
    return h("div", {},
      section("Position", [
        b ? row(`${xName} (µm)`, slider(b[0], b[1], this._position(), { onInput: (v) => this._slideTo(v), onChange: () => this.refreshInspector() }))
          : row(`${xName} (µm)`, number(this._position(), (v) => { if (v !== null) { this._slideTo(v); this.refreshInspector(); } })),
        note(`${what}: drag to move it across the structure; the thicknesses and line in the structure follow.`),
      ]),
      section("Lines", [
        row("x from", number(this.x0, (v) => { if (v !== null) { this.x0 = v; this.fetch(); } })),
        row("x to", number(this.x1, (v) => { if (v !== null) { this.x1 = v; this.fetch(); } })),
        row("lines", number(this._isSingle() ? 1 : this.samples, (v) => {
          if (v !== null) {
            const n = Math.max(1, Math.min(10000, v | 0));
            this.samples = n;
            if (n === 1) { const m = this._position(); this.x0 = m; this.x1 = m; }
            this.fetch();
          }
        }, { step: 1 })),
        row("unit", segmented([{ value: "nm", label: "nm" }, { value: "µm", label: "µm" }], this.unit, (u) => { this.unit = u; this.draw(); })),
        buttons(
          !this._isSingle() ? button("Single line", () => { const m = this._position(); this.x0 = m; this.x1 = m; this.samples = 1; this.fetch(); this.refreshInspector(); }, { small: true }) : null,
          button("Save CSV", () => this.saveCsv(), { small: true })),
      ]));
  }

  saveCsv() {
    if (!this.rows) return toast("Nothing to save yet", "error");
    const head = ["x_um", "region", "material_id", "material", "top_y_um", "bottom_y_um", "thickness_um"];
    download("material_thicknesses.csv", new Blob([csv([head, ...this.rows.map((r) => head.map((k) => r[k]))])], { type: "text/csv" }));
  }

  destroy() {
    this._destroyed = true;
    clearTimeout(this._slideTimer);
    if (this._stripDone) window.removeEventListener("pointerup", this._stripDone);
    if (this.source && this.ws.panes.includes(this.source)) { this.source.thicknessRange = null; this.source.apply(); }
  }
}

// the same colours as the server's material table (model.MATERIAL_COLOURS)
const MAT = { silicon: "#c9b79c", si: "#c9b79c", oxide: "#7fb8e6", sio2: "#7fb8e6", ox: "#7fb8e6",
  poly: "#d64541", polysi: "#d64541", polysilicon: "#d64541", nitride: "#5cb85c", si3n4: "#5cb85c",
  oxynitride: "#6eb8a1", oxni: "#6eb8a1", sion: "#6eb8a1", aluminum: "#b0b7c3", photoresist: "#e0b84f" };
function matColour(m) { return MAT[String(m).toLowerCase()] || "#999"; }
