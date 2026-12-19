// Material layers crossed by vertical lines: top, bottom and thickness per material.

import { h, fmt, download, csv } from "../util.js";
import * as api from "../api.js";
import { Pane } from "../workspace.js";
import { section, row, number, button, buttons, segmented } from "../ui.js";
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
    this.fetch();
  }

  spec() { return { kind: "thickness", doc: this.doc, x0: this.x0, x1: this.x1, samples: this.samples }; }

  async fetch() {
    const seq = (this._seq = (this._seq || 0) + 1);
    try {
      const n = Math.abs(this.x1 - this.x0) < 1e-12 ? 1 : this.samples;
      const { rows } = await api.post("thickness", { id: this.doc.id, x0: this.x0, x1: this.x1, samples: n });
      if (seq !== this._seq || this._destroyed) return;     // a newer range is on its way
      this.rows = rows;
      this.setTitle(`Layers · ${this.doc.title}  x = ${fmt(this.x0, 4)}${n > 1 ? " … " + fmt(this.x1, 4) : ""}`, "layers");
      this.draw();
      if (this.source && this.ws.panes.includes(this.source)) { this.source.thicknessRange = { x0: this.x0, x1: this.x1 }; this.source.apply(); }
    } catch (e) { this.error(e); }
  }

  draw() {
    if (!this.rows) return;
    const k = this.unit === "nm" ? 1000 : 1;
    const xs = [...new Set(this.rows.map((r) => r.x_um))];
    const body = this.rows.map((r) => h("tr", {}, h("td", {}, fmt(r.x_um, 5)), h("td", {}, h("span", { class: "swatch", style: { background: matColour(r.material) } }), " ", r.material),
      h("td", { class: "num" }, fmt(r.top_y_um * k, 5)), h("td", { class: "num" }, fmt(r.bottom_y_um * k, 5)), h("td", { class: "num strong" }, fmt(r.thickness_um * k, 5))));
    // summary: mean thickness per material over the lines
    const per = new Map();
    for (const r of this.rows) per.set(r.material, (per.get(r.material) || 0) + r.thickness_um / xs.length);
    const u = this.unit;
    this.body.replaceChildren(h("div", { class: "table-wrap" },
      h("div", { class: "summary" }, [...per].map(([m, t]) => h("span", { class: "chip" }, h("span", { class: "swatch", style: { background: matColour(m) } }), `${m}: ${fmt(t * k, 4)} ${u}`)),
        h("span", { class: "muted small" }, xs.length > 1 ? ` (mean over ${xs.length} lines)` : "")),
      h("table", { class: "tbl" }, h("thead", {}, h("tr", {}, ["x (µm)", "material", `top (${u})`, `bottom (${u})`, `thickness (${u})`].map((c) => h("th", {}, c)))), h("tbody", {}, body))));
  }

  inspector() {
    return h("div", {}, section("Lines", [
      row("x from", number(this.x0, (v) => { if (v !== null) { this.x0 = v; this.fetch(); } })),
      row("x to", number(this.x1, (v) => { if (v !== null) { this.x1 = v; this.fetch(); } })),
      row("lines", number(this.samples, (v) => { if (v !== null) { this.samples = Math.max(1, Math.min(10000, v | 0)); this.fetch(); } }, { step: 1 })),
      row("unit", segmented([{ value: "nm", label: "nm" }, { value: "µm", label: "µm" }], this.unit, (u) => { this.unit = u; this.draw(); })),
      buttons(button("Save CSV", () => this.saveCsv(), { small: true })),
    ]));
  }

  saveCsv() {
    if (!this.rows) return toast("Nothing to save yet", "error");
    const head = ["x_um", "region", "material_id", "material", "top_y_um", "bottom_y_um", "thickness_um"];
    download("material_thicknesses.csv", new Blob([csv([head, ...this.rows.map((r) => head.map((k) => r[k]))])], { type: "text/csv" }));
  }

  destroy() {
    this._destroyed = true;
    if (this.source && this.ws.panes.includes(this.source)) { this.source.thicknessRange = null; this.source.apply(); }
  }
}

// the same colours as the server's material table (model.MATERIAL_COLOURS)
const MAT = { silicon: "#c9b79c", si: "#c9b79c", oxide: "#7fb8e6", sio2: "#7fb8e6", ox: "#7fb8e6",
  poly: "#d64541", polysi: "#d64541", polysilicon: "#d64541", nitride: "#5cb85c", si3n4: "#5cb85c",
  oxynitride: "#6eb8a1", oxni: "#6eb8a1", sion: "#6eb8a1", aluminum: "#b0b7c3", photoresist: "#e0b84f" };
function matColour(m) { return MAT[String(m).toLowerCase()] || "#999"; }
