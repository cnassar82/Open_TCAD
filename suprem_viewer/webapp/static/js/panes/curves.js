// Electrical results: I-V curves of a Genius table, a CSV or a workbench test, with other results
// and measured CSV overlaid, device-width scaling, and VT / BVDSS / gm / SS extraction.

import { h, fmt, fmtSci, download, csv, basename, toast } from "../util.js";
import * as api from "../api.js";
import { Pane } from "../workspace.js";
import { Chart, SERIES_COLOURS, OVERLAY_COLOURS } from "../chart.js";
import { section, row, toggle, number, button, buttons, select, note, table } from "../ui.js";
import { pickFile } from "../files.js";

const TEST_Y = "__test__";
const DASHES = [[], [6, 4], [2, 3], [8, 3, 2, 3]];

export class CurvesPane extends Pane {
  constructor(ws, spec) {
    super(ws, { title: basename(spec.path), badge: "I-V", icon: "∿" });
    this.path = spec.path;
    this.st = { x: null, y: null, logY: null, absX: false, width: null, criterion: null, method: "VT", ...(spec.state || {}) };
    this.groups = [];
    this.overlays = spec.overlays || [];
    this.extra = spec.extra || [];
    this.extraLabels = spec.extraLabels || {};
    this.mainLabel = spec.label || null;
    this.wrap = h("div", { class: "curves" });
    this.body.append(this.wrap);
    this.chartEl = h("div", { class: "chart-host" });
    this.resultEl = h("div", { class: "extract" });
    this.wrap.append(this.chartEl, this.resultEl);
    this.chart = new Chart(this.chartEl);
    this.ready = this.load();
  }

  spec() { return { kind: "curves", path: this.path, label: this.mainLabel, state: this.st, overlays: this.overlays, extra: this.extra, extraLabels: this.extraLabels }; }

  async load() {
    try {
      this.loading(true);
      const main = await api.get("curves", { path: this.path });
      if (this.mainLabel) main.label = this.mainLabel;
      const groups = [main];
      for (const p of this.extra) {
        const g = await api.get("curves", { path: p });
        if (this.extraLabels[p]) g.label = this.extraLabels[p];
        groups.push(g);
      }
      if (this._destroyed) return false;
      this.groups = groups;
      const st = this.st;
      if (!st.x) st.x = main.x;
      if (!st.y) st.y = main.per_curve ? TEST_Y : main.y;
      if (st.width === null) st.width = main.width_um || 1;
      if (st.criterion === null) st.criterion = main.measurement && main.measurement.criterion_A ? main.measurement.criterion_A : 1e-7;
      if (main.measurement && main.measurement.kind === "BVDSS") st.method = "BVDSS";
      if (st.logY === null) st.logY = !!(main.y && /^I\(/.test(main.y) && main.measurement);   // unset: log for a measured current
      this.setTitle(`${main.label}${main.summary || ""}`, "I-V");
      this.loading(false);
      this.draw();
      this.refreshInspector();
      return true;
    } catch (e) { this.error(e); return false; }
  }

  async addCurve(path, label = null) {
    if (!path) return;
    if (this.ready) await this.ready;
    if (this._destroyed) return;
    if (path === this.path) {
      if (label && this.groups[0]) { this.mainLabel = label; this.groups[0].label = label; this.draw(true); this.refreshInspector(); }
      return;
    }
    const idx = this.extra.indexOf(path);
    if (idx >= 0) {
      if (label && this.groups[idx + 1]) { this.extraLabels[path] = label; this.groups[idx + 1].label = label; this.draw(true); this.refreshInspector(); }
      return;
    }
    try {
      const g = await api.get("curves", { path });
      if (label) { g.label = label; this.extraLabels[path] = label; }
      this.groups.push(g);
      this.extra.push(path);
      this.setTitle(this.groups.length > 1 ? `${this.groups.length} curves overlaid` : `${this.groups[0].label}`, "I-V");
      this.draw();
      this.refreshInspector();
    } catch (e) { toast(e.message, "error"); }
  }

  names() {
    const out = [];
    for (const g of this.groups) for (const n of g.names) if (!out.includes(n)) out.push(n);
    return out;
  }

  draw(keepView = false) {
    const st = this.st;
    const several = this.groups.length > 1;
    const series = [];
    let k = 0;
    this.groups.forEach((g, gi) => {
      g.sources.forEach((s, si) => {
        const yName = st.y === TEST_Y ? (s.y || g.y) : st.y;
        const xs = s.columns[st.x], ys = s.columns[yName];
        if (!xs || !ys) return;
        const isI = /^(I|IE|IH)\(/i.test(yName);
        let y = ys.map((v) => (v === null ? NaN : isI ? v * st.width : v));
        let x = xs.map((v) => (v === null ? NaN : st.absX ? Math.abs(v) : v));
        if (st.logY) y = y.map((v) => Math.abs(v));
        const label = several ? (g.sources.length > 1 ? `${g.label} · ${s.label}` : g.label)
          : (st.y === TEST_Y || g.sources.length > 1 ? s.label : yName);
        series.push({ label, x, y, colour: SERIES_COLOURS[(several ? gi : k) % SERIES_COLOURS.length], dash: several ? DASHES[si % 4] : DASHES[Math.floor(k / 10) % 4], format: (v) => fmtSci(v, 4) });
        k++;
      });
    });
    this.overlays.forEach((o, i) => {
      const colour = o.colour || (o.colour = OVERLAY_COLOURS[i % OVERLAY_COLOURS.length]);
      series.push({ label: o.label, marker: true, colour,
        x: o.x.map((v) => (v === null ? NaN : st.absX ? Math.abs(v) : v)), y: o.y.map((v) => (v === null ? NaN : st.logY ? Math.abs(v) : v)) });
    });
    const yl = st.y === TEST_Y ? "each curve's test column" : st.y;
    this.chart.set({ series, ylog: st.logY, xlog: false, xlabel: st.absX ? `|${st.x}|` : st.x, ylabel: (st.logY ? `|${yl}|` : yl) + (st.width !== 1 ? `  (× ${st.width} µm)` : ""), keepView });
    this.status(`${k} simulated curve(s), ${this.overlays.length} reference series${st.width !== 1 ? `; currents × ${st.width} µm` : ""}`);
  }

  async extract() {
    const st = this.st, main = this.groups[0];
    if (st.y === TEST_Y && !main.sources[0]?.y && !main.y) return toast("Choose one current for Y", "error");
    try {
      const res = await api.post("extract", { path: this.path, x: st.x, y: st.y === TEST_Y ? (main.y || "") : st.y, method: st.method, criterion: st.criterion, width: st.width });
      const vt = st.method === "VT";
      const head = ["Curve", vt ? "VT (V)" : "BVDSS (V)", "Last sampled (V)", "Peak |I| (A)", ...(vt ? ["VT lin (V)", "gm max (S)", "SS (mV/dec)"] : []), "Status"];
      const rows = res.rows.map((r) => [r.curve, fmt(r.voltage_V, 5), fmt(r.last_voltage_V, 4), fmtSci(r.max_abs_Id_A, 3),
        ...(vt ? [fmt(r.VT_lin_V, 4), fmtSci(r.gm_max_S, 3), fmt(r.SS_mV_dec, 4)] : []), String(r.status || "").replace(/_/g, " ")]);
      this.lastExtract = res;
      this.resultEl.replaceChildren(h("div", { class: "extract-head" }, h("b", {}, `${st.method} at |I| = ${fmtSci(st.criterion, 3)} A`),
        h("span", { class: "muted small" }, (vt ? " · VT lin: maximum-gm extrapolation minus VDS/2" : "") + ` · currents × ${st.width} µm, as plotted`),
        button("Save CSV", () => this.saveExtract(), { small: true })), table(head, rows));
      this.resultEl.classList.add("on");
    } catch (e) { toast(e.message, "error", 6000); }
  }

  saveExtract() {
    const r = this.lastExtract;
    const head = ["method", "criterion_A", "voltage_column", "current_column", "curve", "voltage_V", "last_voltage_V", "max_abs_Id_A", "VT_lin_V", "gm_max_S", "SS_mV_dec", "status"];
    download("curve_extractions.csv", new Blob([csv([head, ...r.rows.map((q) => [r.method, r.criterion_A, r.x, r.y, q.curve, q.voltage_V, q.last_voltage_V, q.max_abs_Id_A, q.VT_lin_V, q.gm_max_S, q.SS_mV_dec, q.status])])], { type: "text/csv" }));
  }

  inspector() {
    if (!this.groups.length) return h("div", { class: "empty" }, "Loading…");
    const st = this.st, names = this.names();
    const perCurve = this.groups.some((g) => g.per_curve);
    const out = [];
    const main = this.groups[0];
    if (main.summary) out.push(h("div", { class: "doc-info" }, h("div", { class: "doc-title" }, main.label), h("div", { class: "muted small" }, main.summary.replace(/^ • /, ""))));
    out.push(section("Axes", [
      row("X", select(names, st.x, (v) => { st.x = v; this.draw(); })),
      row("Y", select([...(perCurve ? [{ value: TEST_Y, label: "each curve's own (from the test)" }] : []), ...names], st.y, (v) => { st.y = v; this.draw(); })),
      row("", toggle("log |Y|", st.logY, (v) => { st.logY = v; this.draw(); }), toggle("|X|", st.absX, (v) => { st.absX = v; this.draw(); })),
      row("Width (µm)", number(st.width, (v) => { if (v > 0) { st.width = v; this.draw(); } }, { width: "90px", title: "Scales simulated currents (Genius currents are per µm)" })),
      note(main.width_um ? `The device's drawn width is ${main.width_um} µm (devices.json).` : "Simulated currents are per µm of width."),
      buttons(button("Reset zoom", () => this.chart.resetView(), { small: true })),
    ]));
    out.push(section("Compare", [
      buttons(button("Add result…", () => this.addResult(), { small: true }), button("Add measured CSV…", () => this.addOverlay(), { small: true }),
        button("Clear", () => { this.overlays = []; this.extra = []; this.extraLabels = {}; this.groups = this.groups.slice(0, 1); this.draw(); this.refreshInspector(); }, { small: true })),
      ...this.groups.map((g, gi) => this.groups.length > 1 ? h("div", { class: "compare-item", title: g.label },
        h("span", { class: "swatch", style: { background: SERIES_COLOURS[gi % SERIES_COLOURS.length] } }),
        h("span", { class: "compare-label muted small" }, g.label),
        gi > 0 ? h("button", { class: "icon", title: "Remove result", onclick: () => {
          const p = this.extra[gi - 1];
          this.extra.splice(gi - 1, 1);
          delete this.extraLabels[p];
          this.groups.splice(gi, 1);
          this.draw();
          this.refreshInspector();
        } }, "✕") : null) : null),
      ...this.overlays.map((o, i) => {
        const colour = o.colour || (o.colour = OVERLAY_COLOURS[i % OVERLAY_COLOURS.length]);
        return h("div", { class: "compare-item", title: o.label },
          h("input", { type: "color", class: "swatch-in", value: colour, title: "Overlay colour",
            oninput: (e) => { o.colour = e.target.value; this.draw(true); } }),
          h("span", { class: "compare-label muted small" }, o.label),
          h("button", { class: "icon", title: "Remove overlay", onclick: () => { this.overlays.splice(i, 1); this.draw(); this.refreshInspector(); } }, "✕"));
      }),
    ]));
    out.push(section("Extract", [
      row("Method", select([{ value: "VT", label: "VT (transfer curve)" }, { value: "BVDSS", label: "BVDSS (off-state sweep)" }], st.method, (v) => { st.method = v; this.refreshInspector(); })),
      row("|I| criterion (A)", number(st.criterion, (v) => { if (v > 0) st.criterion = v; }, { width: "110px" })),
      buttons(button("Extract", () => this.extract(), { primary: true })),
      note((st.method === "VT" ? "X: gate voltage, Y: drain current, at fixed nonzero VDS." : "X: drain voltage, Y: drain current, VGS = 0.")
        + ` The criterion applies to the plotted current (× ${st.width} µm).`),
    ]));
    out.push(section("Export", [buttons(button("Save PNG", () => this.chart.toCanvas().toBlob((b) => download(basename(this.path) + ".png", b)), { small: true }),
      button("Save CSV", () => this.saveCsv(), { small: true }))]));
    return h("div", {}, out);
  }

  async addResult() {
    const path = await pickFile({ title: "Add an electrical result", start: this.path, filter: (e) => e.type === "curve" });
    if (!path) return;
    try {
      this.groups.push(await api.get("curves", { path }));
      this.extra.push(path);
      this.draw();
      this.refreshInspector();
    } catch (e) { toast(e.message, "error"); }
  }

  async addOverlay() {
    const path = await pickFile({
      title: "Measured data (CSV / TSV / TXT: x, y …)",
      start: this.groups[0].reference_dir,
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

  destroy() {
    this._destroyed = true;
    this.chart.destroy();
  }

  saveCsv() {
    const rows = [["curve", "x", "y"]];
    for (const s of this.chart.series) for (let i = 0; i < s.x.length; i++) rows.push([s.label, s.x[i], s.y[i]]);
    download(basename(this.path) + ".csv", new Blob([csv(rows)], { type: "text/csv" }));
  }
}
