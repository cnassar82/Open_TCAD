// 3D structure pane: doping and fields on and inside the structure (clip box), see-through
// materials, iso-surfaces (junction, concentration levels) and cut planes opened as 2D panes.

import { h, fmt, download, toast, basename, debounce } from "../util.js";
import * as api from "../api.js";
import { Pane } from "../workspace.js";
import { View3D } from "../view3d.js";
import { makeScale, colourCoords } from "../colormaps.js";
import { section, row, toggle, number, button, buttons, select, slider, rangePair, note, kv, swatch } from "../ui.js";
import { defaultField, fieldInfo, defaultOpts, fieldSection, regionSection, regionLegend } from "./common.js";

const ISO_COLOURS = ["#f5f5f4", "#facc15", "#22d3ee", "#f472b6", "#a3e635"];

export class Structure3DPane extends Pane {
  constructor(ws, spec) {
    const doc = spec.doc;
    super(ws, { title: doc.title, badge: "3D", icon: "◫" });
    this.doc = doc;
    this.st = {
      field: undefined, opts: null, yStretch: 1, mirror: false, edges: false, semisOnly: true,
      plane: { axis: "z", value: null, show: false }, follow: true, ...(spec.state || {}),
    };
    this.isos = spec.isos || null;
    this.savedClip = spec.clip || null;            // a popped-out pane keeps its clip box and styles
    this.savedStyles = spec.regionStyles || null;
    this.cache = new Map();
    this.cuts = [];
    this.view = new View3D(this.body, { onPick: (p) => this._pick(p) });
    this.load(spec.cam);
  }

  spec() {
    return { kind: "structure3d", doc: this.doc, state: { ...this.st, scale: undefined }, cam: this.view.cam,
      isos: (this.isos || []).map(({ data, key, ...i }) => i), clip: this.clip, regionStyles: this.regionStyles };
  }

  async load(cam) {
    try {
      this.loading(true, "Loading 3D structure…");
      const { header: meta, arrays } = await api.bin("scene", { id: this.doc.id });
      if (this._destroyed) return;                    // closed while it loaded
      this.meta = meta;
      if (this.st.field === undefined) this.st.field = defaultField(meta);
      if (!this.st.opts) this.st.opts = defaultOpts(this.st.field ? fieldInfo(meta, this.st.field) : null);
      const regions = meta.regions.map((r) => ({ ...r, outer: arrays[`outer_${r.id}`], inner: arrays[`inner_${r.id}`] }));
      // see the doping: insulators see-through, metals faint
      this.regionStyles = this.savedStyles && this.savedStyles.length === meta.regions.length ? this.savedStyles
        : meta.regions.map((r) => this._defaultStyle(r));
      this.view.yStretch = this.st.yStretch;
      this.view.mirror = this.st.mirror;
      this.view.setMesh(arrays.points, regions, meta.bounds);
      this.view.setEdges(this.st.edges);
      if (cam) Object.assign(this.view.cam, cam);
      this.clip = this.savedClip && this.savedClip.length === 3 ? this.savedClip.map((c) => [c[0], c[1]]) : meta.bounds.map((b) => [b[0], b[1]]);
      const za = meta.bounds[2];
      if (this.st.plane.value === null) this.st.plane.value = (za[0] + za[1]) / 2;
      if (this.isos === null) {
        const semis = meta.regions.filter((r) => r.semiconductor).map((r) => r.id);
        this.isos = meta.fields.some((f) => f.name === "NetDoping") && semis.length
          ? [{ field: "NetDoping", level: 0, mode: "linear", colour: ISO_COLOURS[0], opacity: 0.55, regions: semis, on: true, label: "junction" }] : [];
      }
      this._applyRegions();
      await this.apply();
      if (this._destroyed) return;
      await this.updateIsos();
      if (this._destroyed) return;
      this._applyClip();
      this.loading(false);
      this.refreshInspector();
      const c = meta.cells;
      this.status(`${meta.n_points.toLocaleString()} points · ${c.prisms ? c.prisms.toLocaleString() + " prisms " : ""}${c.tets ? c.tets.toLocaleString() + " tets " : ""}${c.hexes ? c.hexes.toLocaleString() + " hexes" : ""}`);
    } catch (e) { if (!this._destroyed) this.error(e); }
  }

  async fieldData(name) {
    if (!this.cache.has(name)) {
      const { header, arrays } = await api.bin("field", { id: this.doc.id, name });
      this.cache.set(name, { values: arrays.values, range: header.range });
    }
    return this.cache.get(name);
  }

  _fieldOn(i) {
    const r = this.meta.regions[i];
    const info = this.st.field ? fieldInfo(this.meta, this.st.field) : null;
    let f = this.regionStyles[i].field;
    if (info && info.doping && this.st.semisOnly && !r.semiconductor) f = false;
    return f;
  }

  _applyRegions() {
    this.meta.regions.forEach((r, i) => {
      const s = this.regionStyles[i];
      this.view.setRegion(r.id, { visible: s.visible, opacity: s.opacity, field: this._fieldOn(i) });
    });
  }

  _defaultStyle(r) {
    return { visible: true, field: !r.metal, opacity: r.semiconductor ? 1 : r.metal ? 0.35 : 0.22 };
  }

  // redraw from the state; errors are shown in the window, never lost
  apply() { return this._apply().catch((e) => this.error(e)); }

  // only the latest of several applies in flight may touch the view
  async _apply() {
    const seq = (this._applySeq = (this._applySeq || 0) + 1);
    if (!this.meta) return;
    if (this.st.field) {
      const info = fieldInfo(this.meta, this.st.field);
      const d = await this.fieldData(this.st.field);
      if (seq !== this._applySeq || this._destroyed) return;
      // range over the points of regions coloured by the field
      const keep = new Uint8Array(d.values.length);
      this.meta.regions.forEach((r, i) => {
        if (!this.regionStyles[i].visible || !this._fieldOn(i)) return;
        const reg = this.view.regions.find((q) => q.id === r.id);
        for (const arr of [reg.outer, reg.inner]) if (arr) for (let k = 0; k < arr.length; k++) keep[arr[k]] = 1;
      });
      const scale = makeScale(info, this.st.opts, d.values, keep);
      this.st.scale = scale;
      this.values = d.values;
      this.view.setColours(colourCoords(scale, d.values), scale);
    } else {
      this.st.scale = null;
      this.view.setColours(null, null);
      this.view.setLegend(regionLegend(this.meta.regions, this.regionStyles));
    }
  }

  async updateIsos() {
    const seq = (this._isoSeq = (this._isoSeq || 0) + 1);
    const out = [];
    for (const iso of this.isos) {
      if (!iso.on) continue;
      const key = `${iso.field}|${iso.level}|${iso.mode}|${iso.regions.join(",")}`;
      if (!iso.data || iso.key !== key) {
        try {
          const { arrays } = await api.bin("iso", { id: this.doc.id, name: iso.field, level: iso.level, mode: iso.mode, regions: iso.regions.join(",") });
          if (seq !== this._isoSeq || this._destroyed) return;     // a newer request draws
          iso.data = arrays;
          iso.key = key;
        } catch (e) { this.error(e); continue; }
      }
      out.push({ positions: iso.data.positions, triangles: iso.data.triangles, colour: iso.colour, opacity: iso.opacity });
    }
    if (seq === this._isoSeq && !this._destroyed) this.view.setIsos(out);
  }

  _applyClip() {
    this.view.setClip(this.clip);
    this.view.setPlane(this.st.plane.show ? { axis: this.st.plane.axis, value: this.st.plane.value } : null);
    this._updateCaps();
  }

  // exact sections where the clip box cuts the structure (debounced while a slider moves)
  _updateCaps = debounce(async () => {
    const want = [];
    this.meta.bounds.forEach((b, i) => {
      const tol = 1e-6 * Math.max(b[1] - b[0], 1e-9);
      const axis = "xyz"[i];
      if (this.clip[i][0] > b[0] + tol) want.push({ axis, value: this.clip[i][0] });
      if (this.clip[i][1] < b[1] - tol) want.push({ axis, value: this.clip[i][1] });
    });
    const token = (this._capToken = (this._capToken || 0) + 1);
    try {
      const caps = await Promise.all(want.map(async (w) => {
        const { header, arrays } = await api.bin("section", { id: this.doc.id, axis: w.axis, value: w.value });
        return { ...w, ...arrays, ranges: header.ranges };
      }));
      if (token === this._capToken && !this._destroyed) this.view.setCaps(caps);
    } catch (e) { if (token === this._capToken) this.error(e); }
  }, 60);

  _pick(p) {
    if (!p) return this.status("");
    const r = this.meta.regions.find((q) => q.id === p.region);
    const parts = [`x = ${fmt(p.point[0], 5)}`, `y = ${fmt(p.point[1], 5)}`, `z = ${fmt(p.point[2], 5)}`, r ? r.material : ""];
    if (this.st.field && this.values && this.st.scale) {
      let v = 0;
      for (let k = 0; k < p.nodes.length; k++) v += p.w[k] * this.values[p.nodes[k]];   // a face or a cap
      parts.push(`${this.st.field} = ${this.st.scale.readout(v)}`);
    }
    this.status(parts.join("   ·   "));
  }

  async openCut(axis = this.st.plane.axis, value = this.st.plane.value) {
    try {
      const info = await api.post("cut", { id: this.doc.id, axis, value });
      const pane = this.ws.create("structure2d", { doc: info, state: { field: this.st.field, opts: this.st.opts ? { ...this.st.opts } : null } });
      pane.linked3d = this;
      this.cuts.push(pane);
    } catch (e) { this.error(e); }
  }

  _followCuts = debounce(() => {
    this.cuts = this.cuts.filter((p) => this.ws.panes.includes(p));
    for (const p of this.cuts) {
      if (p.doc.cut && p.doc.cut.axis === this.st.plane.axis && this.st.follow) p.moveCut(this.st.plane.value);
    }
  }, 220);

  set(patch, reinspect = false) {
    Object.assign(this.st, patch);
    this._applyRegions();
    this.apply().then(() => { if (!this._destroyed && (reinspect || patch.field !== undefined || patch.opts)) this.refreshInspector(); })
      .catch((e) => this.error(e));
  }

  inspector() {
    if (!this.meta) return h("div", { class: "empty" }, "Loading…");
    const meta = this.meta, st = this.st, v = this.view;
    const out = [];
    out.push(h("div", { class: "doc-info" }, h("div", { class: "doc-title" }, this.doc.title),
      h("div", { class: "muted small" }, basename(this.doc.path)),
      kv([["points", meta.n_points.toLocaleString()], ["cells", meta.n_cells.toLocaleString()]])));
    out.push(section("View", [
      buttons(...[["Iso", "iso"], ["Front x-y", "front"], ["Side z-y", "side"], ["Top x-z", "top"], ["Back", "isoBack"]]
        .map(([l, k]) => button(l, () => v.preset(k), { small: true }))),
      row("", toggle("orthographic", v.cam.ortho, (x) => { v.cam.ortho = x; v.render(); }),
        toggle("mirror z = 0", st.mirror, (x) => { st.mirror = x; v.mirror = x; v.fit(); })),
      row("", toggle("mesh edges", st.edges, (x) => { st.edges = x; v.setEdges(x); })),
      row("Y stretch", number(st.yStretch, (x) => { if (x > 0) { st.yStretch = x; v.yStretch = x; v.fit(); } }, { width: "70px" })),
      buttons(button("Fit", () => v.fit(), { small: true }), button("Save PNG", () => this.savePng(), { small: true })),
      note("Drag: rotate · right drag / shift: pan · wheel: zoom · click: read the value"),
    ]));
    out.push(fieldSection(meta, st, (patch, re) => this.set(patch, re), [
      row("", toggle("doping in semiconductors only", st.semisOnly, (x) => this.set({ semisOnly: x }))),
    ]));
    const regs = regionSection(meta.regions, this.regionStyles, (i, patch, live) => {
      this.regionStyles[i] = { ...this.regionStyles[i], ...patch };
      this._applyRegions();
      if (!live) this.set({}, true);
    }, { opacity: true });
    const restyle = (fn) => { this.regionStyles = meta.regions.map((r, i) => fn(r, this.regionStyles[i])); this.set({}, true); };
    regs.querySelector(".sec-body").append(buttons(
      button("Fade insulators", () => restyle((r, s) => ({ ...s, visible: true, opacity: r.semiconductor || r.metal ? s.opacity : 0.12 })),
        { small: true, title: "Oxide, nitride and other insulators almost see-through" }),
      button("Hide insulators", () => restyle((r, s) => ({ ...s, visible: r.semiconductor || r.metal })), { small: true }),
      button("Reset", () => restyle((r) => this._defaultStyle(r)), { small: true, title: "Default visibility and opacity" })));
    out.push(regs);
    // clip box
    const names = ["x", "y", "z"];
    const clipRows = names.map((n, i) => {
      const b = meta.bounds[i];
      const rp = rangePair(b[0], b[1], this.clip[i][0], this.clip[i][1], (lo, hi) => { this.clip[i] = [lo, hi]; this._applyClip(); });
      return h("div", { class: "cliprow" }, h("span", { class: "axis" }, n), rp);
    });
    out.push(section("Clip box (look inside)", [...clipRows,
      buttons(button("Reset", () => { this.clip = meta.bounds.map((b) => [b[0], b[1]]); this._applyClip(); this.refreshInspector(); }, { small: true }),
        button("Half in z", () => { const b = meta.bounds[2]; this.clip[2] = [b[0], (b[0] + b[1]) / 2]; this._applyClip(); this.refreshInspector(); }, { small: true }),
        button("Quarter", () => { const bx = meta.bounds[0], bz = meta.bounds[2]; this.clip[0] = [bx[0], (bx[0] + bx[1]) / 2]; this.clip[2] = [bz[0], (bz[0] + bz[1]) / 2]; this._applyClip(); this.refreshInspector(); }, { small: true })),
    ]));
    // cut plane
    const pa = st.plane;
    const ai = { x: 0, y: 1, z: 2 }[pa.axis];
    const b = meta.bounds[ai];
    if (pa.value < b[0] || pa.value > b[1]) pa.value = (b[0] + b[1]) / 2;
    const showP = toggle("show plane", pa.show, (x) => { pa.show = x; this._applyClip(); });
    out.push(section("2D cut", [
      row("Plane", select([{ value: "x", label: "x = const (z-y)" }, { value: "y", label: "y = const (x-z, top view)" }, { value: "z", label: "z = const (x-y)" }], pa.axis,
        (x) => { pa.axis = x; const bb = meta.bounds[{ x: 0, y: 1, z: 2 }[x]]; pa.value = (bb[0] + bb[1]) / 2; this._applyClip(); this.refreshInspector(); })),
      row("Position", slider(b[0], b[1], pa.value, { onInput: (x) => { pa.value = x; pa.show = true; showP.set(true); this._applyClip(); this._followCuts(); } })),
      row("", showP, toggle("open cuts follow", st.follow, (x) => { st.follow = x; })),
      buttons(button("Open 2D cut", () => this.openCut(), { primary: true })),
      note("A cut opens as a 2D pane with every 2D tool (profiles, junction, contours, layers)."),
    ]));
    out.push(this._isoSection());
    return h("div", {}, out);
  }

  _isoSection() {
    const meta = this.meta;
    const fields = meta.fields.map((f) => f.name);
    const semis = meta.regions.filter((r) => r.semiconductor).map((r) => r.id);
    const rows = this.isos.map((iso, k) => {
      const upd = (patch, refetch = true) => {
        Object.assign(iso, patch);
        if (refetch) iso.data = null;
        this.updateIsos();
      };
      return h("div", { class: "iso" },
        h("div", { class: "iso-top" },
          toggle("", iso.on, (x) => upd({ on: x }, false)),
          swatch(iso.colour, (c) => upd({ colour: c }, false)),
          select(fields, iso.field, (x) => upd({ field: x })),
          h("button", { class: "icon", title: "Remove", onclick: () => { this.isos.splice(k, 1); this.updateIsos(); this.refreshInspector(); } }, "✕")),
        row("", select([{ value: "linear", label: "value =" }, { value: "abs", label: "|value| =" },
          { value: "signed", label: "± log₁₀|value| =" }], iso.mode, (x) => upd({ mode: x })),
          number(iso.level, (x) => x !== null && upd({ level: x }), { width: "90px", title: "e.g. 0 (junction), 1e17, or in ± log₁₀: -17 (1e17 p-type)" })),
        row("Opacity", h("input", { type: "range", min: 0.1, max: 1, step: 0.05, value: iso.opacity, oninput: (e) => upd({ opacity: +e.target.value }, false) })));
    });
    const hasNet = fields.includes("NetDoping");
    const add = (iso) => { this.isos.push({ on: true, ...iso }); this.updateIsos(); this.refreshInspector(); };
    const all = semis.length ? semis : meta.regions.map((r) => r.id);
    return section("Iso-surfaces", [...rows,
      buttons(
        hasNet ? button("+ Junction", () => add({ field: "NetDoping", level: 0, mode: "linear", colour: ISO_COLOURS[this.isos.length % 5], opacity: 0.55, regions: all }), { small: true }) : null,
        hasNet ? button("+ |N| = 1e17", () => add({ field: "NetDoping", level: 1e17, mode: "abs", colour: ISO_COLOURS[(this.isos.length + 1) % 5], opacity: 0.45, regions: all }), { small: true }) : null,
        fields.length ? button("+ Other", () => add({ field: this.st.field || fields[0], level: 0, mode: "linear", colour: ISO_COLOURS[(this.isos.length + 2) % 5], opacity: 0.6, regions: all }), { small: true }) : null),
      fields.length ? null : note("This structure has no fields."),
    ]);
  }

  savePng() {
    this.view.toCanvas().toBlob((b) => download(`${basename(this.doc.title).replace(/[^\w.-]+/g, "_")}_3d.png`, b));
  }

  destroy() {
    this._destroyed = true;
    this._updateCaps.cancel();
    this._followCuts.cancel();
    this.view.destroy();
    for (const p of this.cuts) p.linked3d = null;
  }
}
