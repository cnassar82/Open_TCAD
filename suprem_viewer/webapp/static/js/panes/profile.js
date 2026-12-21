// Line profile of one or more fields along a line in a 2D structure (or a 3D cut).

import { h, fmt, download, csv, basename, toast } from "../util.js";
import * as api from "../api.js";
import { Pane } from "../workspace.js";
import { Chart, SERIES_COLOURS, OVERLAY_COLOURS } from "../chart.js";
import { section, row, toggle, number, button, buttons, select, note, slider } from "../ui.js";
import { pickFile } from "../files.js";

// net doping fields: signed, shown as n- and p-type parts on a log axis
const NET = new Set(["NetDoping", "NetActive"]);

export class ProfilePane extends Pane {
  constructor(ws, spec) {
    super(ws, { title: "Profile", badge: "profile", icon: "╱" });
    this.doc = spec.doc;
    this.source = spec.source || null;
    this.line = spec.line;
    this.fields = spec.fields;
    this.opts = { log: true, abs: false, samples: 500, xaxis: "distance", depth: false, bands: true, ...(spec.opts || {}) };
    this.overlays = spec.overlays || [];   // {label, x, y} reference data
    this.shift = spec.shift || 0;
    // other structures drawn along the same line (wafers of a DOE): {path, label, doc, data, regions, error}
    this.label = spec.label || null;
    this.compare = (spec.compare || []).filter((c) => c && typeof c.path === "string" && c.path).map((c) => ({ path: c.path, label: c.label || basename(c.path), doc: null, data: null }));
    // position strip above the plot (also in the side panel): the cut moves with it
    this.strip = h("div", { class: "pane-strip" });
    this.chartEl = h("div", { class: "chart-host" });
    this.body.append(h("div", { class: "curves" }, this.strip, this.chartEl));
    this.chart = new Chart(this.chartEl);
    this.fetch();
  }

  spec() {
    return { kind: "profile", doc: this.doc, line: this.line, fields: this.fields, opts: this.opts, overlays: this.overlays, shift: this.shift,
      label: this.label, compare: this.compare.map((c) => ({ path: c.path, label: c.label })) };
  }

  extraDocs() { return this.compare.map((c) => c.doc).filter(Boolean); }

  // add structures to compare (the same line through each); paths already shown are skipped
  async addCompare(items) {
    const have = new Set([this.doc.path, ...this.compare.map((c) => c.path)]);
    for (const it of items) {
      if (!it || typeof it.path !== "string" || !it.path || have.has(it.path)) continue;
      have.add(it.path);
      this.compare.push({ path: it.path, label: it.label || basename(it.path), doc: null, data: null });
    }
    await this.fetch();
  }

  removeCompare(i) {
    const [c] = this.compare.splice(i, 1);
    if (c && c.doc) this.ws.releaseDoc(c.doc);
    this.ws.updateDocs();
    this.fetch();
  }

  // the profile of one compared structure (opened on first use; a 3D file cannot be compared)
  async _compareProfile(c, L) {
    try {
      if (!c.doc) {
        const info = await api.post("open", { path: c.path });
        if (info.kind !== "2d") throw new Error("only 2D structures can be compared along a line");
        c.doc = info;
        this.ws.updateDocs();
      }
      c.data = await api.post("profile", { id: c.doc.id, fields: this.fields, ...L, samples: this.opts.samples });
      c.error = null;
    } catch (e) {
      c.data = null;
      c.error = e.message;
    }
  }

  setLine(line) {
    this.line = line;
    this.fetch();
  }

  async fetch({ keepInspector = false } = {}) {
    const token = (this._fetchToken = (this._fetchToken || 0) + 1);
    try {
      const L = { ...this.line };
      const [data] = await Promise.all([
        api.post("profile", { id: this.doc.id, fields: this.fields, ...L, samples: this.opts.samples }),
        ...this.compare.map((c) => this._compareProfile(c, L)),
      ]);
      if (token !== this._fetchToken || this._destroyed) return;   // a newer position is on its way (slider)
      if (!this.regions) {
        const { header } = await api.bin("scene", { id: this.doc.id });
        if (token !== this._fetchToken || this._destroyed) return;
        this.regions = header.regions;
        this.allFields = header.fields;
      }
      this.data = data;
      const tag = this.short ? `${this.short} · ` : "";
      const vs = this.compare.length ? ` vs ${this.compare.length} more` : "";
      this.setTitle(`${tag}${this.label || this.doc.title}${vs}  (${fmt(L.x0, 4)}, ${fmt(L.y0, 4)}) → (${fmt(L.x1, 4)}, ${fmt(L.y1, 4)})`,
        this.compare.length ? "compare" : "profile");
      this.draw();
      if (!keepInspector) { this.refreshInspector(); this._buildStrip(); }
      else this._syncStrip();
    } catch (e) { this.error(e); }
  }

  // vertical ("v"), horizontal ("h") or a slanted line (null)
  _axis() {
    const L = this.line, tol = 1e-9;
    if (Math.abs(L.x1 - L.x0) < tol && Math.abs(L.y1 - L.y0) > tol) return "v";
    if (Math.abs(L.y1 - L.y0) < tol && Math.abs(L.x1 - L.x0) > tol) return "h";
    return null;
  }

  // slide a vertical line along x or a horizontal one along y (or shift a slanted one along x)
  _slideTo(v) {
    const L = this.line, ax = this._axis();
    if (ax === "h") { L.y0 = L.y1 = v; }
    else if (ax === "v") { L.x0 = L.x1 = v; }
    else { const d = v - (L.x0 + L.x1) / 2; L.x0 += d; L.x1 += d; }
    this.fetch({ keepInspector: true });
    this._redrawSource();
  }

  _positionSlider() {
    const src = this.source && this.ws.panes.includes(this.source) && this.source.meta ? this.source.meta.bounds : null;
    const ax = this._axis(), nm = this._names();
    const name = ax === "h" ? nm.v : nm.h;
    const value = this._position();
    const b = src ? (ax === "h" ? src[1] : src[0]) : null;
    const control = b ? slider(b[0], b[1], value, { onInput: (v) => this._slideTo(v), onChange: () => this.refreshInspector() })
      : number(value, (v) => { if (v !== null) { this._slideTo(v); this.refreshInspector(); } });
    return { name, control, what: ax === "v" ? "Vertical cut" : ax === "h" ? "Horizontal cut" : "Line centre" };
  }

  _position() {
    const L = this.line, ax = this._axis();
    return ax === "h" ? L.y0 : ax === "v" ? L.x0 : (L.x0 + L.x1) / 2;
  }

  // the side-panel slider moved the cut: show it on the strip too (not while dragging the strip)
  _syncStrip() {
    const s = this.strip.querySelector(".slider");
    if (s && !this._stripDragging) s.set(this._position());
  }

  _buildStrip() {
    if (this._stripDragging) return;
    const { name, control, what } = this._positionSlider();
    control.addEventListener("pointerdown", () => { this._stripDragging = true; });
    if (!this._stripDone) {                       // one window listener per pane (removed in destroy)
      this._stripDone = () => { if (this._stripDragging) { this._stripDragging = false; this.refreshInspector(); } };
      window.addEventListener("pointerup", this._stripDone);
    }
    control.addEventListener("change", this._stripDone);
    this.strip.replaceChildren(h("span", { class: "muted small" }, `${what}, ${name} (µm)`), control);
  }

  _source() { return this.source && this.ws.panes.includes(this.source) && this.source.meta ? this.source : null; }

  // axis names of the structure the line is in (a cut of 3D has its own, e.g. z and y)
  _names() {
    const s = this._source();
    return s ? s._axisNames() : { h: "x", v: "y" };
  }

  // turn the cut: vertical <-> horizontal through the middle of the current line
  _turn(axis) {
    const s = this._source();
    if (!s) return;
    const L = this.line, b = s.meta.bounds;
    const value = axis === "v" ? (L.x0 + L.x1) / 2 : (L.y0 + L.y1) / 2;
    const r = axis === "v" ? b[0] : b[1];
    this.line = s._cut1Line({ axis, value: Math.min(Math.max(value, r[0]), r[1]) });
    if (!["distance", axis === "v" ? "y" : "x"].includes(this.opts.xaxis)) this.opts.xaxis = "distance";
    this.fetch();
    this._redrawSource();
  }

  _positionSection() {
    const s = this._source(), src = s ? s.meta.bounds : null;
    const ax = this._axis(), n = this._names();
    const name = ax === "h" ? n.v : n.h;
    const b = src ? (ax === "h" ? src[1] : src[0]) : null;
    const what = ax === "v" ? "Vertical cut" : ax === "h" ? "Horizontal cut" : "Line centre";
    return section("Cut position", [
      s ? row("Line", select([{ value: "v", label: `${n.h} = const (vertical)` }, { value: "h", label: `${n.v} = const (horizontal)` },
        ...(ax ? [] : [{ value: "", label: "slanted (as drawn)" }])], ax || "", (a) => a && this._turn(a))) : null,
      b ? row(`${name} (µm)`, slider(b[0], b[1], this._position(), { onInput: (v) => this._slideTo(v), onChange: () => this.refreshInspector() }))
        : row(`${name} (µm)`, number(this._position(), (v) => { if (v !== null) { this._slideTo(v); this.refreshInspector(); } })),
      note(`${what}: drag to move it through the structure; the plot and the line in the structure follow.`),
    ]);
  }

  _x(d = this.data) {
    const ax = this._axis();
    if (this.opts.xaxis === "x" && ax !== "v") return d.x;      // never a constant coordinate
    if (this.opts.xaxis === "y" && ax !== "h") return d.y;
    const off = this.opts.depth && d.silicon_start !== null ? d.silicon_start : 0;
    return d.distance.map((v) => v - off);
  }

  _y(v) {
    if (v === null) return NaN;
    if (this.opts.log) return Math.abs(v) > 0 ? Math.abs(v) : NaN;
    return this.opts.abs ? Math.abs(v) : v;
  }

  // several structures: one colour per structure, one dash per field (NetDoping: p-type dotted)
  _compareSeries() {
    const DASH = [null, [7, 4], [2, 3], [10, 3, 2, 3]];
    const sets = [{ label: this.label || this.doc.title, data: this.data }, ...this.compare.filter((c) => c.data)];
    const series = [];
    sets.forEach((set, si) => {
      const xs = this._x(set.data), colour = SERIES_COLOURS[si % SERIES_COLOURS.length];
      this.fields.filter((f) => set.data.series[f]).forEach((f, fi) => {
        const name = this.fields.length > 1 ? `${set.label} · ${f}` : set.label;
        const raw = set.data.series[f];
        if (this.opts.log && NET.has(f)) {
          series.push({ label: name + " (n)", colour, dash: DASH[fi % DASH.length], x: xs, y: raw.map((v) => (v !== null && v > 0 ? v : NaN)), format: (v) => fmt(v, 5) });
          series.push({ label: name + " (p)", colour, dash: [1, 3], x: xs, y: raw.map((v) => (v !== null && v < 0 ? -v : NaN)), format: (v) => fmt(v, 5) });
        } else {
          series.push({ label: name, colour, dash: DASH[fi % DASH.length], x: xs, y: raw.map((v) => this._y(v)), format: (v) => fmt(v, 5) });
        }
      });
    });
    return series.filter((q) => q.y.some((v) => Number.isFinite(v)));     // no empty legend entries
  }

  draw(keepView = false) {
    const d = this.data;
    if (!d || !this.regions) return;
    const xs = this._x();
    if (this.compare.length) return this._drawCompare(keepView);
    const shown = this.fields.filter((f) => d.series[f]);     // a field just added arrives with the next fetch
    const series = shown.map((f, i) => ({
      label: f, colour: SERIES_COLOURS[i % SERIES_COLOURS.length], x: xs, y: d.series[f].map((v) => this._y(v)),
      format: (v) => fmt(v, 5),
    }));
    // sign of net doping on a log axis: dashed where p-type
    if (this.opts.log) {
      for (const f of shown.filter((x) => NET.has(x))) {
        const s = series.find((q) => q.label === f);
        const raw = d.series[f];
        s.y = raw.map((v) => (v !== null && v > 0 ? v : NaN));
        s.label = `${f} (n)`;
        series.push({ label: `${f} (p)`, colour: s.colour, dash: [5, 4], x: xs, y: raw.map((v) => (v !== null && v < 0 ? -v : NaN)), format: (v) => fmt(v, 5) });
      }
    }
    this.overlays.forEach((o, i) => {
      const colour = o.colour || (o.colour = OVERLAY_COLOURS[i % OVERLAY_COLOURS.length]);
      series.push({ label: o.label, colour, marker: true,
        x: o.x.map((v) => (v === null ? NaN : v + this.shift)), y: o.y.map((v) => this._y(v)) });
    });
    const bands = [];
    if (this.opts.bands && this.opts.xaxis === "distance") {
      let start = 0;
      for (let i = 1; i <= d.region.length; i++) {
        if (i === d.region.length || d.region[i] !== d.region[start]) {
          const r = this.regions.find((q) => q.id === d.region[start]);
          if (r) bands.push({ x0: xs[start], x1: xs[Math.min(i, d.region.length - 1)], colour: r.colour, label: r.material });
          start = i;
        }
      }
    }
    const xl = this.opts.xaxis === "distance" ? (this.opts.depth ? "depth below the silicon surface (µm)" : "distance (µm)") : `${this.opts.xaxis} (µm)`;
    const yl = this.fields.length === 1 ? this.fields[0] : "value";
    let lo = Infinity, hi = -Infinity;
    for (const v of xs) { if (v < lo) lo = v; if (v > hi) hi = v; }
    this.chart.set({ series, bands, xFixed: [lo, hi], xlog: false, ylog: this.opts.log, keepView, xlabel: xl, ylabel: (this.opts.abs && !this.opts.log ? `|${yl}|` : yl) + (this.fields.every((f) => /cm-3|Doping|Donor|Acceptor|Boron|Phosph|Arsenic|Antimony/i.test(f)) ? " (cm⁻³)" : "") });
  }

  _drawCompare(keepView = false) {
    const series = this._compareSeries();
    this.overlays.forEach((o, i) => {
      const colour = o.colour || (o.colour = OVERLAY_COLOURS[i % OVERLAY_COLOURS.length]);
      series.push({ label: o.label, colour, marker: true,
        x: o.x.map((v) => (v === null ? NaN : v + this.shift)), y: o.y.map((v) => this._y(v)) });
    });
    let lo = Infinity, hi = -Infinity;
    for (const s of series) for (const v of s.x) { if (v < lo) lo = v; if (v > hi) hi = v; }
    const xl = this.opts.xaxis === "distance" ? (this.opts.depth ? "depth below the silicon surface (µm)" : "distance (µm)") : `${this.opts.xaxis} (µm)`;
    const yl = this.fields.length === 1 ? this.fields[0] : "value";
    // no material bands: the structures' layers differ along the line
    this.chart.set({ series, bands: [], xFixed: [lo, hi], xlog: false, ylog: this.opts.log, keepView, xlabel: xl,
      ylabel: (this.opts.abs && !this.opts.log ? `|${yl}|` : yl) + (this.fields.every((f) => /cm-3|Doping|Donor|Acceptor|Boron|Phosph|Arsenic|Antimony/i.test(f)) ? " (cm⁻³)" : "") });
  }

  async pickCompare() {
    const path = await pickFile({ title: "Structure to compare along this line", start: this.doc.path, filter: (e) => e.type === "structure" });
    if (path) this.addCompare([{ path }]);
  }

  _compareSection() {
    const items = [{ label: this.label || this.doc.title, path: this.doc.path, main: true }, ...this.compare];
    return section("Compare structures", [
      h("div", { class: "compare-list" }, items.map((c, i) => h("div", { class: "compare-item", title: c.path },
        h("span", { class: "swatch-dot", style: { background: SERIES_COLOURS[i % SERIES_COLOURS.length] } }),
        h("span", { class: "compare-label" }, c.label),
        c.error ? h("span", { class: "muted small", title: c.error }, " (not shown)") : null,
        c.main ? h("span", { class: "muted small" }, " (this structure)")
          : h("button", { class: "icon", title: "Stop comparing", onclick: () => this.removeCompare(i - 1) }, "✕")))),
      buttons(button("Add structure…", () => this.pickCompare(), { small: true })),
      note(this.compare.length
        ? "Each structure is cut along the same line. Use depth from the silicon surface to line up wafers whose films differ."
        : "Draw the same cut through other structures (wafers of a DOE) in this plot."),
    ]);
  }

  inspector() {
    const fields = (this.allFields || []).map((f) => f.name);
    const out = [];
    out.push(section("Fields", [
      h("div", { class: "checklist" }, fields.map((f) => toggle(f, this.fields.includes(f), (on) => {
        this.fields = on ? [...this.fields, f] : this.fields.filter((q) => q !== f);
        if (!this.fields.length) this.fields = [f];
        this.fetch();
      }))),
    ]));
    out.push(section("Axes", [
      row("", toggle("log₁₀", this.opts.log, (v) => { this.opts.log = v; this.draw(); }), toggle("|abs|", this.opts.abs, (v) => { this.opts.abs = v; this.draw(); })),
      row("X axis", select([{ value: "distance", label: "distance along the line" },
        ...(this._axis() !== "v" ? [{ value: "x", label: `${this._names().h} (horizontal position)` }] : []),
        ...(this._axis() !== "h" ? [{ value: "y", label: `${this._names().v} (vertical position)` }] : [])], this.opts.xaxis, (v) => { this.opts.xaxis = v; this.draw(); })),
      row("", toggle("depth from the silicon surface", this.opts.depth, (v) => { this.opts.depth = v; this.draw(); }, "A vertical line: distance 0 at the first silicon")),
      row("", toggle("material bands", this.opts.bands, (v) => { this.opts.bands = v; this.draw(); })),
      row("Samples", number(this.opts.samples, (v) => { this.opts.samples = Math.max(2, Math.min(20000, v | 0)); this.fetch(); }, { step: 1, width: "80px" })),
      buttons(button("Reset zoom", () => this.chart.resetView(), { small: true })),
    ]));
    out.splice(0, 0, this._positionSection());
    out.splice(1, 0, this._compareSection());
    const L = this.line;
    out.push(section("Line", [
      row("from", number(L.x0, (v) => { L.x0 = v; this.fetch(); this._redrawSource(); }), number(L.y0, (v) => { L.y0 = v; this.fetch(); this._redrawSource(); })),
      row("to", number(L.x1, (v) => { L.x1 = v; this.fetch(); this._redrawSource(); }), number(L.y1, (v) => { L.y1 = v; this.fetch(); this._redrawSource(); })),
      note(this.source ? "To move it, click with │ or ─ (or drag with ╱) in the structure pane, or type the ends above." : "The structure pane of this profile is closed or in another window."),
    ]));
    out.push(section("Reference data", [
      buttons(button("Add CSV…", () => this.addOverlay(), { small: true }), button("Clear", () => { this.overlays = []; this.draw(); this.refreshInspector(); }, { small: true })),
      row("x shift (µm)", number(this.shift, (v) => { this.shift = v || 0; this.draw(); })),
      ...this.overlays.map((o, i) => {
        const colour = o.colour || (o.colour = OVERLAY_COLOURS[i % OVERLAY_COLOURS.length]);
        return h("div", { class: "compare-item", title: o.label },
          h("input", { type: "color", class: "swatch-in", value: colour, title: "Overlay colour",
            oninput: (e) => { o.colour = e.target.value; this.draw(true); } }),
          h("span", { class: "compare-label muted small" }, o.label),
          h("button", { class: "icon", title: "Remove overlay", onclick: () => { this.overlays.splice(i, 1); this.draw(); this.refreshInspector(); } }, "✕"));
      }),
    ]));
    out.push(section("Export", [buttons(button("Save PNG", () => this.savePng(), { small: true }), button("Save CSV", () => this.saveCsv(), { small: true }))]));
    return h("div", {}, out);
  }

  _redrawSource() { if (this.source && this.ws.panes.includes(this.source)) this.source.apply(); }

  async addOverlay() {
    let start = this.doc.path;
    try { start = (await api.get("refdir", { path: this.doc.path })).dir || start; } catch (e) { /* the file's folder */ }
    const path = await pickFile({
      title: "Reference profile (CSV / TSV / TXT)",
      start,
      filter: (e) => e.type === "curve" || /\.(txt|tab)$/i.test(e.name),
    });
    if (!path) return;
    try {
      const { series } = await api.get("overlay", { path });
      for (const s of series) {
        const colour = OVERLAY_COLOURS[this.overlays.length % OVERLAY_COLOURS.length];
        this.overlays.push({ label: s.label, x: s.x, y: s.y, colour });
      }
      this.draw();
      this.refreshInspector();
    } catch (e) { toast(e.message, "error"); }
  }

  savePng() { this.chart.toCanvas().toBlob((b) => download("profile.png", b)); }

  saveCsv() {
    const d = this.data;
    if (!d || !this.regions) return toast("Nothing to save yet", "error");
    if (this.compare.length) {        // long format: one block of rows per structure
      const fields = this.fields;
      const rows = [["structure", "path", "distance_um", "x_um", "y_um", ...fields]];
      for (const set of [{ label: this.label || this.doc.title, path: this.doc.path, data: d }, ...this.compare.filter((c) => c.data)]) {
        set.data.distance.forEach((v, i) => rows.push([set.label, set.path, v, set.data.x[i], set.data.y[i],
          ...fields.map((f) => (set.data.series[f] ? set.data.series[f][i] : ""))]));
      }
      return download("profiles.csv", new Blob([csv(rows)], { type: "text/csv" }));
    }
    const fields = this.fields.filter((f) => d.series[f]);
    const head = ["distance_um", "x_um", "y_um", "material", ...fields];
    const rows = d.distance.map((v, i) => [v, d.x[i], d.y[i], (this.regions.find((r) => r.id === d.region[i]) || {}).material || "",
      ...fields.map((f) => d.series[f][i])]);
    download("profile.csv", new Blob([csv([head, ...rows])], { type: "text/csv" }));
  }

  destroy() {
    this._destroyed = true;
    if (this._stripDone) window.removeEventListener("pointerup", this._stripDone);
    this.chart.destroy();
    if (this.source && this.ws.panes.includes(this.source)) this.source.unlinkProfile(this);
  }
}
