// The workspace: tiled panes in the main area, one inspector for the active pane, pop-out windows.

import { h, toast } from "./util.js";
import * as api from "./api.js";

let paneSeq = 0;
export const WINDOW_ID = Math.random().toString(36).slice(2, 12);

// a list kept in localStorage ([] when missing or unreadable)
export function readList(key) {
  try {
    const v = JSON.parse(localStorage.getItem(key) || "[]");
    return Array.isArray(v) ? v : [];
  } catch (e) { return []; }
}

// command line view options -> pane state
function viewState(v) {
  if (!v || typeof v !== "object") return undefined;
  const st = {};
  if (v.field) st.field = v.field;
  if (v.mesh) st.mesh = true;
  if (v.junction) st.junction = true;
  if (v.depletion) st.depletion = true;
  if (v.current) st.vecCurrent = true;
  if (v.efield) st.vecEfield = true;
  if (v.vector_scale > 0) st.vecScale = v.vector_scale;
  if (v.contours) st.contours = Math.max(0, Math.min(40, v.contours | 0));
  if (v.y_stretch > 0) st.yStretch = v.y_stretch;
  if (v.field) st.opts = { log: !!v.log, abs: !!v.abs, cmap: "viridis", min: v.vmin ?? null, max: v.vmax ?? null };
  return st;
}

export class Pane {
  constructor(ws, { title = "", badge = "", icon = "" } = {}) {
    this.ws = ws;
    this.id = "p" + ++paneSeq;
    this.titleEl = h("span", { class: "title" }, title);
    this.badgeEl = h("span", { class: "badge" }, badge);
    this.swatchEl = h("span", { class: "pane-swatch", hidden: true });
    this.tools = h("div", { class: "pane-tools" });
    const btn = (glyph, tip, fn) => h("button", { class: "icon", title: tip, onclick: (e) => { e.stopPropagation(); fn(); } }, glyph);
    this.head = h("div", { class: "pane-head" }, this.swatchEl, h("span", { class: "pane-icon" }, icon), this.badgeEl, this.titleEl, this.tools,
      h("div", { class: "pane-btns" },
        btn("⧉", "Open in a new window", () => ws.popout(this)),
        btn("⤢", "Maximize / restore (double-click the title bar)", () => ws.maximize(this)),
        btn("✕", "Close", () => ws.close(this))));
    this.body = h("div", { class: "pane-body" });
    this.el = h("div", { class: "pane", "data-id": this.id }, this.head, this.body);
    this.el.addEventListener("pointerdown", () => ws.activate(this), true);
    this.head.addEventListener("dblclick", () => ws.maximize(this));
  }

  setAccent(color) {
    this.accentColor = color || null;
    this.el.style.borderTop = color ? `3px solid ${color}` : "";
    this.swatchEl.hidden = !color;
    this.swatchEl.style.background = color || "";
    this.ws.updateDocs();
  }

  setTitle(t, badge = null) {
    const shown = this.customTitle || t;
    this.titleEl.textContent = shown;
    this.titleEl.title = this.doc?.path ? `${shown}\n${this.doc.path}` : shown;
    if (badge !== null) this.badgeEl.textContent = badge;
    if (this.ws.active === this) document.title = `${shown} — Open TCAD Viewer`;
    this.ws.updateDocs();
  }

  inspector() { return h("div", { class: "empty" }, "No settings"); }
  refreshInspector() { if (this.ws.active === this) this.ws.showInspector(this); }
  spec() { return null; }
  extraDocs() { return []; }      // server documents this pane shows besides its own (compared structures)
  destroy() {}
  status(msg) { this.ws.status(msg); }
  loading(on, msg = "Loading…") {
    if (on) {
      if (!this.spinner) this.spinner = h("div", { class: "loading" }, h("div", { class: "spin" }), h("span", {}, msg));
      this.spinner.lastChild.textContent = msg;
      this.body.append(this.spinner);
    } else if (this.spinner) this.spinner.remove();
  }
  error(e) {
    if (this._destroyed) return;          // an answer that came back after the pane closed
    this.loading(false);
    toast(String(e.message || e), "error", 7000);
    console.error(e);
  }
}

export class Workspace {
  constructor({ panesEl, inspectorEl, statusEl, docsEl }) {
    this.panesEl = panesEl;
    this.inspectorEl = inspectorEl;
    this.statusEl = statusEl;
    this.docsEl = docsEl;
    this.panes = [];
    this.active = null;
    this.maxed = null;
    this.factories = {};      // kind -> (ws, spec) => Pane
  }

  register(kind, factory) { this.factories[kind] = factory; }

  add(pane) {
    this.panes.push(pane);
    this.panesEl.append(pane.el);
    this.maxed = null;
    this.layout();
    this.activate(pane);
    this.updateDocs();
    return pane;
  }

  create(kind, spec) {
    const f = this.factories[kind];
    if (!f) throw new Error(`no pane type ${kind}`);
    return this.add(f(this, spec));
  }

  // state: first look of a structure (from the command line: field, log, mesh, ...)
  async openPath(path, state = null) {
    try {
      this.status(`Opening ${path} …`);
      const info = await api.post("open", { path });
      this.remember(path);
      if (info.kind === "curves") return this.create("curves", { path: info.path });
      return this.create(info.kind === "3d" ? "structure3d" : "structure2d", { doc: info, state: viewState(state) });
    } catch (e) {
      toast(e.message, "error", 7000);
      this.status("");
    }
  }

  remember(path) {
    const list = readList("otv.recent").filter((p) => p !== path);
    list.unshift(path);
    localStorage.setItem("otv.recent", JSON.stringify(list.slice(0, 15)));
    window.dispatchEvent(new Event("otv-recent"));
  }

  close(pane, { keepDoc = false } = {}) {
    const closedPath = pane.doc?.path || pane.path || null;
    pane._destroyed = true;
    pane.destroy();
    pane.el.remove();
    this.panes = this.panes.filter((p) => p !== pane);
    if (!keepDoc) this.releaseDoc(pane.doc);
    for (const d of pane.extraDocs()) this.releaseDoc(d);
    if (this.maxed === pane) this.maxed = null;
    if (this.active === pane) this.activate(this.panes[this.panes.length - 1] || null);
    if (!this.panes.length) this.status("");
    this.layout();
    this.updateDocs();
    if (closedPath && window.parent && window.parent !== window) {
      window.parent.postMessage({ type: "pane-closed", path: closedPath }, location.origin);
    }
  }

  // documents the panes of this window show (the server keeps them while any window does)
  docIds() {
    const ids = new Set();
    for (const p of this.panes) {
      for (const d of [p.doc, ...p.extraDocs()]) if (d && d.id) { ids.add(d.id); if (d.parent) ids.add(d.parent); }
    }
    return [...ids];
  }

  // close a server document once no pane here uses it (nor a cut of it); then its parent likewise
  releaseDoc(doc) {
    if (!doc || !doc.id) return;
    const used = (id) => this.panes.some((p) => [p.doc, ...p.extraDocs()].some((d) => d && (d.id === id || d.parent === id)));
    if (used(doc.id)) return;
    api.post("close", { id: doc.id, win: WINDOW_ID }).catch(() => {});
    if (doc.parent && !used(doc.parent)) api.post("close", { id: doc.parent, win: WINDOW_ID }).catch(() => {});
  }

  activate(pane) {
    if (this.active === pane) return;
    this.active = pane;
    for (const p of this.panes) p.el.classList.toggle("active", p === pane);
    this.showInspector(pane);
    document.title = pane ? `${pane.titleEl.textContent} — Open TCAD Viewer` : "Open TCAD Viewer";
    this.updateDocs();
  }

  showInspector(pane) {
    // each pane keeps its own panel scroll; a refresh of the same pane keeps the current one
    // (the scrolling element is the inspector panel around the body)
    const sc = this.inspectorEl.parentElement || this.inspectorEl;
    if (this.shownPane && this.shownPane !== pane) this.shownPane._inspScroll = sc.scrollTop;
    const scroll = this.shownPane === pane ? sc.scrollTop : (pane && pane._inspScroll) || 0;
    this.shownPane = pane;
    this.inspectorEl.replaceChildren(pane ? pane.inspector() : h("div", { class: "empty" },
      h("p", {}, "Open a structure or an I-V result from the file list on the left."),
      h("p", { class: "muted" }, "2D: SUPREM .str, Genius / MEDICI 2D. 3D: Genius .vtu, TIF3D, process3d .vtu. Curves: Genius .dat, CSV, workbench tests.")));
    sc.scrollTop = scroll;
  }

  maximize(pane) {
    this.maxed = this.maxed === pane ? null : pane;
    this.layout();
  }

  layout() {
    const vis = this.maxed ? [this.maxed] : this.panes;
    for (const p of this.panes) p.el.style.display = vis.includes(p) ? "" : "none";
    const n = vis.length;
    const cols = n <= 1 ? 1 : n <= 4 ? 2 : 3;
    const rows = Math.max(1, Math.ceil(n / cols));
    this.panesEl.style.gridTemplateColumns = `repeat(${cols}, minmax(0, 1fr))`;
    this.panesEl.style.gridTemplateRows = `repeat(${rows}, minmax(0, 1fr))`;
    // a lone last pane in an odd grid spans the row
    vis.forEach((p, i) => { p.el.style.gridColumn = n > 1 && n % cols && i === n - 1 ? `span ${cols - (n % cols) + 1}` : ""; });
    this.panesEl.classList.toggle("empty", n === 0);
  }

  popout(pane) {
    const spec = pane.spec();
    if (!spec) return toast("This pane cannot move to its own window", "error");
    const url = `${location.pathname}?pane=${encodeURIComponent(JSON.stringify(spec))}`;
    const w = window.open(url, "_blank", "popup,width=1280,height=840");
    if (!w) return toast("The browser blocked the new window (allow pop-ups for this page)", "error", 7000);
    this.close(pane, { keepDoc: true });     // the new window shows the same server document
  }

  status(msg) { this.statusEl.textContent = msg || ""; }

  updateDocs() {
    if (!this.docsEl) return;
    this.docsEl.replaceChildren(...this.panes.map((p) => h("div", {
      class: "doc" + (p === this.active ? " on" : ""), title: p.titleEl.title || p.titleEl.textContent,
      onclick: () => { if (this.maxed) this.maxed = p; this.layout(); this.activate(p); },
    }, h("span", { class: "pane-icon" }, p.head.querySelector(".pane-icon").textContent), h("span", { class: "name" }, p.titleEl.textContent))));
    if (!this.panes.length) this.docsEl.append(h("div", { class: "muted pad" }, "No open panes"));
  }

  panesOf(cls) { return this.panes.filter((p) => p instanceof cls); }
}
