// 2D structure pane: a SUPREM / Genius 2D structure, or a cut of a 3D structure (same tools).

import { h, fmt, download, toast, basename, debounce } from "../util.js";
import * as api from "../api.js";
import { Pane, WINDOW_ID } from "../workspace.js";
import { View2D } from "../view2d.js";
import { makeScale, colourCoords } from "../colormaps.js";
import { contourSegments } from "../contour.js";
import { theme } from "../overlay.js";
import { section, row, toggle, number, button, buttons, segmented, slider, select, note, kv, swatch } from "../ui.js";
import { defaultField, fieldInfo, defaultOpts, fieldSection, regionSection, patchCorners, regionLegend } from "./common.js";

export class Structure2DPane extends Pane {
  constructor(ws, spec) {
    const doc = spec.doc;
    super(ws, { title: doc.title, badge: doc.cut ? "cut" : "2D", icon: doc.cut ? "◩" : "▱" });
    this.doc = doc;
    this.st = {
      field: undefined, opts: null, smooth: true, mesh: false, junction: false, depletion: false,
      vecCurrent: false, vecCurrentKind: "Current", vecEfield: false, vecScale: 1, vecMode: "log",
      contours: 0, yStretch: 1, semisOnly: true, tool: "pan", ...(spec.state || {}),
    };
    this.cache = new Map();
    this.vecCache = new Map();
    this.profiles = [];        // linked profile panes (their lines are drawn here)
    this.thicknesses = [];     // linked material-thickness panes (follow vertical 1D cut)
    this.thicknessRange = null;
    this.view = new View2D(this.body, {
      onHover: (p) => this._hover(p),
      onTool: (kind, d) => this._tool(kind, d),
    });
    this.view.setTool(this.st.tool);
    this.ready = this.load(spec.view);      // resolves true once the structure is shown
  }

  spec() {
    return { kind: "structure2d", doc: this.doc, state: { ...this.st, scale: undefined }, view: this.view.view };
  }

  async load(view = null, { keepInspector = false } = {}) {
    const seq = (this._loadSeq = (this._loadSeq || 0) + 1);
    try {
      if (!keepInspector) this.loading(true);
      const { header: meta, arrays } = await api.bin("scene", { id: this.doc.id });
      if (seq !== this._loadSeq || this._destroyed) return false;    // superseded (a newer cut)
      this.meta = meta;
      this.arrays = arrays;
      if (this.st.field === undefined) this.st.field = defaultField(meta);
      if (!this.st.opts) this.st.opts = defaultOpts(this.st.field ? fieldInfo(meta, this.st.field) : null);
      this.regionStyles = this.regionStyles && this.regionStyles.length === meta.regions.length ? this.regionStyles
        : meta.regions.map((r) => ({ visible: true, field: !r.metal }));
      this.view.yStretch = this.st.yStretch;
      this.view.showMesh = this.st.mesh;
      this.view.setMesh(arrays.points, arrays.triangles, arrays.tri_region, meta.regions, { yDown: meta.y_down, labels: meta.axis_labels });
      if (view) this.view.setView(view);
      this.setTitle(this.doc.title, this.doc.cut ? `cut ${this.doc.cut.axis}` : "2D");
      await this.apply();
      if (seq !== this._loadSeq || this._destroyed) return false;
      this.loading(false);
      if (!keepInspector) this.refreshInspector();     // a cut slider being dragged stays alive
      if (this.ws.active === this) this.status(`${meta.n_triangles.toLocaleString()} triangles, ${meta.n_points.toLocaleString()} points`);
      return true;
    } catch (e) {
      // a superseded load may find its document already closed by the newer cut: not an error
      if (seq === this._loadSeq && !this._destroyed) this.error(e);
      return false;
    }
  }

  async fieldData(name) {
    if (!this.cache.has(name)) {
      const { header, arrays } = await api.bin("field", { id: this.doc.id, name });
      this.cache.set(name, { corner: arrays.corner, flat: arrays.flat, range: header.range });
    }
    return this.cache.get(name);
  }

  async vectorData(name) {
    if (!this.vecCache.has(name)) {
      const { header, arrays } = await api.bin("vector", { id: this.doc.id, name });
      this.vecCache.set(name, { data: arrays.vectors, maxMag: header.max_mag || 0, unit: header.unit || "" });
    }
    return this.vecCache.get(name);
  }

  // per-region style -> what the GPU and the range see
  _effectiveStyles() {
    const info = this.st.field ? fieldInfo(this.meta, this.st.field) : null;
    return this.meta.regions.map((r, i) => {
      const s = this.regionStyles[i];
      let field = s.field;
      if (info && info.doping && this.st.semisOnly && !r.semiconductor) field = false;
      return { visible: s.visible, field };
    });
  }

  // redraw from the state; errors are shown in the window, never lost
  apply() { return this._apply().catch((e) => this.error(e)); }

  // Several applies can run at once (a field change while a cut moves): only the latest one may
  // touch the view once its data has arrived.
  async _apply() {
    const seq = (this._applySeq = (this._applySeq || 0) + 1);
    const stale = () => seq !== this._applySeq || this._destroyed;
    const meta = this.meta;
    if (!meta) return;
    const styles = this._effectiveStyles();
    this.view.setRegionStyle(styles);
    this.view.showMesh = this.st.mesh;
    this.view.yStretch = this.st.yStretch;
    const overlays = [];
    const th = theme();
    if (this.st.field) {
      const info = fieldInfo(meta, this.st.field);
      const d = await this.fieldData(this.st.field);
      if (stale()) return;
      const values = this.st.smooth ? patchCorners(d.corner, d.flat) : expand(d.flat);
      // colour range over the triangles that show the field
      const m = d.flat.length;
      const keep = new Uint8Array(m * 3);
      const tr = this.arrays.tri_region;
      const slot = new Map(meta.regions.map((r, i) => [r.id, i]));
      for (let t = 0; t < m; t++) {
        const s = styles[slot.get(tr[t])];
        if (s && s.visible && s.field) keep[3 * t] = keep[3 * t + 1] = keep[3 * t + 2] = 1;
      }
      const scale = makeScale(info, this.st.opts, values, keep);
      this.st.scale = scale;
      this.view.setColours(colourCoords(scale, values), scale);
      this.values = values;
      if (this.st.contours > 0) {
        const disp = new Float32Array(values.length);
        for (let i = 0; i < values.length; i++) disp[i] = keep[i] ? scale.display(values[i]) : NaN;
        const lo = scale.lo, hi = scale.hi;
        const segs = [];
        for (let k = 1; k <= this.st.contours; k++) {
          const level = lo + ((hi - lo) * k) / (this.st.contours + 1);
          segs.push(contourSegments(this.view.cornerPos, disp, level));
        }
        overlays.push({ kind: "segments", data: concat(segs), colour: "rgba(20,20,20,0.75)", width: 0.9 });
      }
    } else {
      this.st.scale = null;
      this.view.setColours(null, null);
      this.view.setLegend(regionLegend(meta.regions, this.regionStyles));
    }
    if (this.st.junction) {
      // the junction of the net doping on screen (active or all dopant), else of all dopant
      const name = ["NetActive", "NetDoping"].includes(this.st.field) ? this.st.field
        : meta.fields.find((f) => f.name === "NetDoping") ? "NetDoping" : null;
      if (name) {
        const d = await this.fieldData(name);
        if (stale()) return;
        const keep = new Uint8Array(d.flat.length);
        const sil = new Set(meta.regions.filter((r) => r.silicon || r.semiconductor).map((r) => r.id));
        for (let t = 0; t < keep.length; t++) keep[t] = sil.has(this.arrays.tri_region[t]) ? 1 : 0;
        overlays.push({ kind: "segments", data: contourSegments(this.view.cornerPos, d.corner, 0, keep), colour: "#111", width: 2 });
      }
    }
    if (this.st.depletion && meta.has_carriers) {
      if (!this.depl) {
        const { header, arrays } = await api.bin("depletion", { id: this.doc.id });
        if (stale()) return;
        this.depl = { corner: arrays.corner, level: header.level };
      }
      overlays.push({ kind: "segments", data: contourSegments(this.view.cornerPos, this.depl.corner, this.depl.level), colour: "#ffffff", width: 1.6, dash: [5, 4] });
    }
    const vecs = meta.vectors || [];
    if (this.st.vecCurrent && vecs.some((v) => v.kind === "current")) {
      const curName = vecs.some((v) => v.name === this.st.vecCurrentKind)
        ? this.st.vecCurrentKind : vecs.find((v) => v.kind === "current").name;
      const vd = await this.vectorData(curName);
      if (stale()) return;
      overlays.push({
        kind: "vectors", data: vd.data, maxMag: vd.maxMag,
        colour: "#fbbf24", halo: "rgba(0,0,0,0.68)",
        scale: this.st.vecScale, mode: this.st.vecMode,
      });
    }
    if (this.st.vecEfield && vecs.some((v) => v.name === "E-field")) {
      const vd = await this.vectorData("E-field");
      if (stale()) return;
      overlays.push({
        kind: "vectors", data: vd.data, maxMag: vd.maxMag,
        colour: "#38bdf8", halo: "rgba(0,0,0,0.68)",
        scale: this.st.vecScale, mode: this.st.vecMode,
      });
    }
    for (const p of this.profiles) {
      if (p.line) overlays.push({ kind: "line", ...p.line, colour: th.accent, width: 2, label: p.short || "" });
    }
    if (this.st.cut1 && this.st.cut1.show) overlays.push({ kind: "line", ...this._cut1Line(), colour: "#f59e0b", width: 1.5, dash: [6, 4] });
    if (this.thicknessRange) overlays.push({ kind: "xrange", ...this.thicknessRange, colour: th.accent });
    this.view.setOverlays(overlays);
  }

  _hover(p) {
    if (!p) return this.status("");
    const parts = [`${this.meta.axis_labels[0].split(" ")[0]} = ${fmt(p.x, 5)}`, `${this.meta.axis_labels[1].split(" ")[0]} = ${fmt(p.y, 5)}`];
    if (p.hit) {
      const r = this.meta.regions.find((q) => q.id === this.arrays.tri_region[p.hit.tri]);
      if (r) parts.push(r.material);
      if (this.st.field && this.values) {
        const t = p.hit.tri, w = p.hit.w;
        const v = w[0] * this.values[3 * t] + w[1] * this.values[3 * t + 1] + w[2] * this.values[3 * t + 2];
        parts.push(`${this.st.field} = ${this.st.scale ? this.st.scale.readout(v) : fmt(v)}`);
      }
      if (this.st.vecCurrent) {
        const curName = (this.meta.vectors || []).some((v) => v.name === this.st.vecCurrentKind)
          ? this.st.vecCurrentKind : "Current";
        const vd = this.vecCache.get(curName);
        if (vd) {
          const t = p.hit.tri, m = Math.hypot(vd.data[2 * t], vd.data[2 * t + 1]);
          if (Number.isFinite(m)) parts.push(`|J| = ${fmt(m, 3)}${vd.unit ? " " + vd.unit : ""}`);
        }
      }
      if (this.st.vecEfield) {
        const vd = this.vecCache.get("E-field");
        if (vd) {
          const t = p.hit.tri, m = Math.hypot(vd.data[2 * t], vd.data[2 * t + 1]);
          if (Number.isFinite(m)) parts.push(`|E| = ${fmt(m, 3)}${vd.unit ? " " + vd.unit : ""}`);
        }
      }
    }
    this.status(parts.join("   ·   "));
  }

  async _tool(kind, d) {
    if (kind === "line") {
      if (Math.hypot(d.x1 - d.x0, d.y1 - d.y0) < 1e-9) return;
      this.openProfile(d);
    } else if (kind === "xrange") {
      const x0 = Math.min(d.x0, d.x1), x1 = Math.max(d.x0, d.x1);
      const span = this.view.view ? (this.view.view.x1 - this.view.view.x0) : 1;
      if (x1 - x0 < 0.01 * Math.abs(span)) {
        const xm = (x0 + x1) / 2;
        this.openThickness(xm, xm, 1);
      } else {
        this.openThickness(x0, x1, 11);
      }
    }
  }

  openProfile(line, forceNew = false) {
    let pane = forceNew ? null : this.profiles.filter((p) => this.ws.panes.includes(p)).pop();
    const fields = this.st.field ? [this.st.field] : (this.meta.fields.some((f) => f.name === "NetDoping") ? ["NetDoping"] : [this.meta.fields[0]?.name]).filter(Boolean);
    if (!fields.length) return toast("This structure has no fields to profile", "error");
    if (pane) {
      pane.setLine(line);
      this.ws.activate(pane);
    } else {
      pane = this.ws.create("profile", { doc: this.doc, line, fields, opts: { log: this.st.opts ? this.st.opts.log : true, abs: this.st.opts ? this.st.opts.abs : false }, source: this });
      this.profiles.push(pane);
      pane.short = `P${this.profiles.length}`;
    }
    this.apply();
    return pane;
  }

  unlinkProfile(pane) {
    this.profiles = this.profiles.filter((p) => p !== pane);
    this.apply();
  }

  openThickness(x0, x1, samples) {
    this.thicknessRange = { x0, x1 };
    const pane = this.ws.create("thickness", { doc: this.doc, x0, x1, samples, source: this });
    this.thicknesses.push(pane);
    this.apply();
    return pane;
  }

  // Re-cut the 3D structure. Cuts asked for while one is on its way: only the latest is shown; the
  // others' server documents are closed at once, and the old one once nothing shows it.
  async moveCut(value, { fromSlider = false } = {}) {
    if (!this.doc.cut) return;
    const seq = (this._cutSeq = (this._cutSeq || 0) + 1);
    try {
      const info = await api.post("cut", { id: this.doc.parent, axis: this.doc.cut.axis, value });
      if (seq !== this._cutSeq || this._destroyed) {
        api.post("close", { id: info.id, win: WINDOW_ID }).catch(() => {});
        return;
      }
      const old = this.doc;
      this.doc = info;
      this.cache.clear();
      this.vecCache.clear();
      this.depl = null;
      if (!(await this.load(this.view.view, { keepInspector: fromSlider }))) {
        // superseded or failed: the newer cut moves the child panes; the old doc goes once unused
        this.ws.releaseDoc(old);
        return;
      }
      // profiles and layer panes taken from this cut follow it, whichever earlier cut they were on
      // (an overlapping moveCut may have replaced this.doc before they were moved)
      const left = [old];
      for (const p of this.ws.panes) {
        if (p.source === this && p.fetch && p.doc && p.doc.id !== this.doc.id) {
          left.push(p.doc);
          p.doc = this.doc;
          p.regions = null;
          p.fetch({ keepInspector: true });
        }
      }
      for (const d of left) this.ws.releaseDoc(d);
      // the 3D pane shows where this cut is
      const l3 = this.linked3d;
      if (fromSlider && l3 && this.ws.panes.includes(l3) && l3.st.plane.axis === info.cut.axis) {
        l3.st.plane.value = info.cut.value;
        l3._applyClip();
      }
      if (!fromSlider) this.refreshInspector();
    } catch (e) { this.error(e); }
  }

  set(patch, reinspect = false) {
    if (patch.field !== undefined && patch.field !== this.st.field && patch.opts === undefined && this.meta) {
      patch = { ...patch, opts: defaultOpts(patch.field ? fieldInfo(this.meta, patch.field) : null) };
    }
    Object.assign(this.st, patch);
    this.apply().then(() => { if (!this._destroyed && (reinspect || patch.field !== undefined || patch.opts)) this.refreshInspector(); })
      .catch((e) => this.error(e));
  }

  inspector() {
    if (!this.meta) return h("div", { class: "empty" }, "Loading…");
    const meta = this.meta, st = this.st;
    const out = [];
    const info = h("div", { class: "doc-info" }, h("div", { class: "doc-title" }, this.doc.title),
      h("div", { class: "muted small" }, basename(this.doc.path)),
      kv([["triangles", meta.n_triangles.toLocaleString()], ["points", meta.n_points.toLocaleString()]]));
    out.push(info);
    if (this.doc.cut) {
      const parent = this.ws.panes.find((p) => p.doc && p.doc.id === this.doc.parent);
      const b = parent && parent.meta ? parent.meta.bounds[{ x: 0, y: 1, z: 2 }[this.doc.cut.axis]] : null;
      this._go?.cancel();
      const go = (this._go = debounce((v) => this.moveCut(v, { fromSlider: true }), 250));
      out.push(section("Cut position", [
        b ? row(`${this.doc.cut.axis} (µm)`, slider(b[0], b[1], this.doc.cut.value, { onInput: go })) :
          row(`${this.doc.cut.axis} (µm)`, number(this.doc.cut.value, (v) => v !== null && this.moveCut(v))),
        note("A cut has every 2D tool. Moving it re-cuts the 3D structure."),
      ]));
    }
    out.push(section("Tools", [
      segmented([{ value: "pan", label: "Pan", icon: "✋" }, { value: "zoom", label: "Zoom", icon: "⬚" },
        { value: "vcut", label: "", icon: "│", title: "1D cut: click for a vertical cut through the whole structure (drag to move it)" },
        { value: "hcut", label: "", icon: "─", title: "1D cut: click for a horizontal cut through the whole structure (drag to move it)" },
        { value: "line", label: "", icon: "╱", title: "1D cut along any line: drag it (Shift: vertical / horizontal)" },
        { value: "xrange", label: "Layers", icon: "⇹", title: "Drag across x for material thicknesses (click: one x)" }], st.tool,
      (v) => { st.tool = v; this.view.setTool(v); }),
      buttons(button("Fit", () => this.view.fit(), { small: true, title: "Double click the plot" }),
        button("Save PNG", () => this.savePng(), { small: true })),
      note("│ ─ ╱ make 1D cuts (doping profiles) · wheel: zoom · right drag: pan · double click: fit"),
    ]));
    out.push(this._cut1dSection());
    out.push(fieldSection(meta, st, (patch, re) => this.set(patch, re), [
      row("", toggle("smooth", st.smooth, (v) => this.set({ smooth: v }), "Interpolate between nodes (off: one value per triangle)"),
        toggle("doping in semiconductors only", st.semisOnly, (v) => this.set({ semisOnly: v }))),
    ]));
    out.push(section("Overlays", [
      row("", toggle("mesh", st.mesh, (v) => this.set({ mesh: v })), toggle("junction", st.junction, (v) => this.set({ junction: v }), "Net doping = 0 in silicon")),
      meta.has_carriers ? row("", toggle("depletion edges", st.depletion, (v) => this.set({ depletion: v }), "Majority carriers below half the doping")) : null,
      st.field ? row("Contours", number(st.contours, (v) => this.set({ contours: Math.max(0, Math.min(40, v || 0)) }), { step: 1, width: "70px" })) : null,
      row("Y stretch", number(st.yStretch, (v) => { if (v > 0) { this.set({ yStretch: v }); this.view.fit(); } }, { width: "70px" })),
    ]));
    const vecs = meta.vectors || [];
    if (vecs.length) {
      const curOpts = vecs.filter((v) => v.kind === "current");
      const hasE = vecs.some((v) => v.name === "E-field");
      const toggles = [];
      if (curOpts.length) toggles.push(swatch("#fbbf24"), toggle("current", st.vecCurrent, (v) => this.set({ vecCurrent: v }, true), "Conventional current density vectors (J)"));
      if (hasE) toggles.push(swatch("#38bdf8"), toggle("E-field", st.vecEfield, (v) => this.set({ vecEfield: v }, true), "Electric field vectors (E)"));
      const active = (st.vecCurrent && curOpts.length) || (st.vecEfield && hasE);
      out.push(section("Vectors", [
        row("", ...toggles),
        st.vecCurrent && curOpts.length > 1
          ? row("Current", select(curOpts.map((v) => ({ value: v.name, label: v.label })), st.vecCurrentKind, (v) => this.set({ vecCurrentKind: v })))
          : null,
        active ? row("Arrow size", slider(0.25, 4.0, st.vecScale, { step: 0.05, digits: 3, onInput: (v) => { st.vecScale = v; this.apply(); } })) : null,
        active ? row("Length", select([
          { value: "log", label: "Log (5 decades)" },
          { value: "linear", label: "Linear" },
          { value: "uniform", label: "Uniform (direction)" },
        ], st.vecMode, (v) => this.set({ vecMode: v }))) : null,
        active ? note("Vectors resample automatically as you zoom and pan.") : null,
      ]));
    }
    out.push(regionSection(meta.regions, this.regionStyles, (i, patch) => {
      this.regionStyles[i] = { ...this.regionStyles[i], ...patch };
      this.set({}, true);
    }));
    out.push(this._profileSection());
    return h("div", {}, out);
  }

  // 1D cuts, the same way the 3D pane makes 2D cuts: pick the line, slide it, open; open cuts follow
  _cut1() {
    const b = this.meta.bounds;
    if (!this.st.cut1) this.st.cut1 = { axis: "v", value: (b[0][0] + b[0][1]) / 2, show: true, follow: true };
    return this.st.cut1;
  }

  // the full line of the 1D cut through the whole structure (top to bottom or left to right)
  _cut1Line(c = this._cut1()) {
    const [[x0, x1], [y0, y1]] = this.meta.bounds;
    const top = this.meta.y_down ? y0 : y1, bottom = this.meta.y_down ? y1 : y0;
    return c.axis === "v" ? { x0: c.value, y0: top, x1: c.value, y1: bottom } : { x0, y0: c.value, x1, y1: c.value };
  }

  _axisNames() {
    const [h0, v0] = this.meta.axis_labels.map((s) => s.split(" ")[0]);
    return { h: h0, v: v0 };
  }

  _cut1dSection() {
    const c = this._cut1(), n = this._axisNames(), b = this.meta.bounds;
    const rng = c.axis === "v" ? b[0] : b[1];
    if (c.value < rng[0] || c.value > rng[1]) c.value = (rng[0] + rng[1]) / 2;
    const showT = toggle("show line", c.show, (v) => { c.show = v; this.apply(); });
    return section("1D cut", [
      row("Line", select([{ value: "v", label: `${n.h} = const (vertical, into the depth)` }, { value: "h", label: `${n.v} = const (horizontal, lateral)` }], c.axis,
        (a) => { c.axis = a; const r = a === "v" ? b[0] : b[1]; c.value = (r[0] + r[1]) / 2; c.show = true; this.apply(); this.refreshInspector(); })),
      row("Position", slider(rng[0], rng[1], c.value, { onInput: (v) => { c.value = v; c.show = true; showT.set(true); this.apply(); this._follow1(); } })),
      row("", showT, toggle("open cuts follow", c.follow, (v) => { c.follow = v; })),
      buttons(
        button("Open 1D cut", () => this.openProfile(this._cut1Line(), true), { primary: true }),
        c.axis === "v" ? button("Layer thicknesses", () => this.openThickness(c.value, c.value, 1), {
          title: "Extract material thicknesses along this vertical cut line" }) : null),
      note(`A cut opens as a profile pane (doping, carriers, any field; log or linear; material bands; CSV) or layer thicknesses along the same vertical line. Tools │ ─ ╱ also cut with a click or a drag.`),
    ]);
  }

  // open 1D cuts and thickness panes of the same orientation move with the slider (as 2D cuts follow the 3D plane)
  _follow1 = debounce(() => {
    const c = this._cut1();
    if (!c.follow) return;
    for (const p of this.profiles.filter((q) => this.ws.panes.includes(q))) {
      if (p._axis && p._axis() === c.axis) { p.line = this._cut1Line(); p.fetch({ keepInspector: true }); p._syncStrip && p._syncStrip(); }
    }
    if (c.axis === "v") {
      this.thicknesses = this.thicknesses.filter((q) => this.ws.panes.includes(q));
      for (const t of this.thicknesses) {
        const half = Math.abs(t.x1 - t.x0) / 2;
        t.x0 = c.value - half;
        t.x1 = c.value + half;
        this.thicknessRange = { x0: t.x0, x1: t.x1 };
        t.fetch();
        t._syncStrip && t._syncStrip();
      }
      if (this.thicknesses.length) this.apply();
    }
  }, 60);

  _profileSection() {
    const b = this.meta.bounds;
    // typed values stay when the panel is rebuilt; a line runs top to bottom of the picture
    const top = this.meta.y_down ? b[1][0] : b[1][1], bottom = this.meta.y_down ? b[1][1] : b[1][0];
    const L = (this.st.profLine ||= { x0: (b[0][0] + b[0][1]) / 2, y0: top, x1: (b[0][0] + b[0][1]) / 2, y1: bottom });
    const xr = (this.st.layerRange ||= { x0: b[0][0], x1: b[0][1], n: 11 });
    return section("Profiles and layers", [
      row("from", number(L.x0, (v) => (L.x0 = v)), number(L.y0, (v) => (L.y0 = v))),
      row("to", number(L.x1, (v) => (L.x1 = v)), number(L.y1, (v) => (L.y1 = v))),
      buttons(button("Profile", () => this.openProfile({ ...L }), { small: true }),
        button("New profile pane", () => this.openProfile({ ...L }, true), { small: true })),
      row("layers x", number(xr.x0, (v) => (xr.x0 = v)), number(xr.x1, (v) => (xr.x1 = v))),
      row("samples", number(xr.n, (v) => (xr.n = Math.max(1, v | 0)), { step: 1 })),
      buttons(button("Material thicknesses", () => this.openThickness(xr.x0, xr.x1, xr.n), { small: true })),
    ], { open: false });
  }

  savePng() {
    const c = this.view.toCanvas();
    c.toBlob((b) => download(`${basename(this.doc.title).replace(/[^\w.-]+/g, "_")}_${this.st.field || "material"}.png`, b));
  }

  destroy() {
    this._destroyed = true;
    this._go?.cancel();
    this._follow1.cancel();
    this.view.destroy();
    for (const p of this.profiles) p.source = null;
    // the server document closes in Workspace.close once no pane shows it
  }
}

function expand(flat) {
  const out = new Float32Array(flat.length * 3);
  for (let t = 0; t < flat.length; t++) out[3 * t] = out[3 * t + 1] = out[3 * t + 2] = flat[t];
  return out;
}

function concat(arrs) {
  const n = arrs.reduce((a, b) => a + b.length, 0);
  const out = new Float32Array(n);
  let k = 0;
  for (const a of arrs) { out.set(a, k); k += a.length; }
  return out;
}
