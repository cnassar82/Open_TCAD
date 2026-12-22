// App shell: sidebar (files, open panes, recent), workspace, inspector, status bar.

import { h, toast, basename } from "./util.js";
import * as api from "./api.js";
import { Workspace, WINDOW_ID, readList } from "./workspace.js";
import { FileBrowser } from "./files.js";
import { Structure2DPane } from "./panes/structure2d.js";
import { Structure3DPane } from "./panes/structure3d.js";
import { ProfilePane } from "./panes/profile.js";
import { ThicknessPane } from "./panes/thickness.js";
import { CurvesPane } from "./panes/curves.js";

// script errors: shown to the user and kept in the server log, never silent
const report = (kind, message) => {
  toast(`${kind === "webgl" ? "" : "Viewer error: "}${String(message).split("\n")[0]}`, "error", 9000);
  api.post("log", { kind, message: String(message) }).catch(() => {});
};
window.addEventListener("error", (e) => report("error", e.error && e.error.stack ? e.error.stack : e.message));
window.addEventListener("unhandledrejection", (e) => report("error", e.reason && e.reason.stack ? e.reason.stack : e.reason));
window.addEventListener("otv-webgl-lost", (e) => report("webgl", e.detail));

const $ = (id) => document.getElementById(id);

const ws = new Workspace({ panesEl: $("panes"), inspectorEl: $("inspector-body"), statusEl: $("status-text"), docsEl: $("docs") });
ws.register("structure2d", (w, s) => new Structure2DPane(w, s));
ws.register("structure3d", (w, s) => new Structure3DPane(w, s));
ws.register("profile", (w, s) => new ProfilePane(w, s));
ws.register("thickness", (w, s) => new ThicknessPane(w, s));
ws.register("curves", (w, s) => new CurvesPane(w, s));
window.otv = ws;     // for the console and the tests

// theme
const setTheme = (t) => {
  document.documentElement.dataset.theme = t;
  localStorage.setItem("otv.theme", t);
  for (const p of ws.panes) (p.view || p.chart)?.render?.();
};
setTheme(localStorage.getItem("otv.theme") || "dark");
$("theme").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));

// sidebar
const params = new URLSearchParams(location.search);
const fb = new FileBrowser($("files"), { dir: params.get("dir"), onOpen: (p) => ws.openPath(p) });
$("open-btn").addEventListener("click", () => fb.search.focus());
const renderRecent = () => {
  const list = readList("otv.recent");
  $("recent").replaceChildren(...list.map((p) => h("div", { class: "doc", title: p, onclick: () => ws.openPath(p) }, h("span", { class: "pane-icon" }, "↺"), h("span", { class: "name" }, basename(p)))));
  if (!list.length) $("recent").append(h("div", { class: "muted pad" }, "Nothing yet"));
};
renderRecent();
window.addEventListener("otv-recent", renderRecent);
$("toggle-side").addEventListener("click", () => document.body.classList.toggle("no-side"));
$("toggle-insp").addEventListener("click", () => document.body.classList.toggle("no-insp"));
for (const head of document.querySelectorAll(".side-head")) head.addEventListener("click", () => head.parentElement.classList.toggle("closed"));
ws.showInspector(null);
ws.layout();
ws.updateDocs();

// keyboard
window.addEventListener("keydown", (e) => {
  if (e.target.closest?.("input, select, textarea")) return;
  const p = ws.active;
  if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "o") {
    e.preventDefault();
    document.body.classList.remove("no-side");       // the file list must be visible to type in it
    fb.search.focus();
    return;
  }
  if (e.ctrlKey || e.metaKey || e.altKey) return;     // browser shortcuts (Ctrl+P, Ctrl+Z, ...) stay
  if (e.key === "f" && p) { if (p.view) p.view.fit(); else p.chart?.resetView(); }
  else if (e.key === "Escape" && ws.maxed) ws.maximize(ws.maxed);
  else if (p instanceof Structure2DPane && "pzlt".includes(e.key)) {
    const tool = { p: "pan", z: "zoom", l: "line", t: "xrange" }[e.key];
    p.st.tool = tool;
    p.view.setTool(tool);
    p.refreshInspector();
  } else if (p instanceof Structure2DPane && e.key === "m") p.set({ mesh: !p.st.mesh }, true);
});

// Open one item {path, label?, color?}, focusing it if already open instead of duplicating.
// If it is a curve (.dat / test report) and overlayCurves is true with a CurvesPane open, overlay onto it.
async function openItem(it, view = null, { overlayCurves = false } = {}) {
  const path = typeof it === "string" ? it : it?.path;
  if (!path || typeof path !== "string") return null;
  const label = typeof it === "object" ? (it.label || null) : null;
  const color = typeof it === "object" ? (it.color || null) : null;
  if (overlayCurves) {
    const curvePane = ws.panes.find((p) => p instanceof CurvesPane);
    if (curvePane && /\.(dat|csv|tsv|tab|txt|inp)$/i.test(path)) {
      ws.activate(curvePane);
      await curvePane.addCurve(path, label);
      return curvePane;
    }
  }
  let pane = ws.panes.find((p) => (p.doc?.path || p.path) === path);
  if (pane) {
    ws.activate(pane);
  } else {
    pane = await ws.openPath(path, view);
  }
  if (!pane) return null;
  if (pane instanceof CurvesPane && label) {
    pane.mainLabel = label;
    if (pane.groups[0]) { pane.groups[0].label = label; pane.draw(true); pane.refreshInspector(); }
  }
  if (label) { pane.customTitle = label; pane.setTitle(label); }
  if (color && !(pane instanceof CurvesPane)) pane.setAccent(color);
  if (pane.ready) {
    await pane.ready;
    if (pane instanceof CurvesPane && label && !pane._destroyed && pane.groups[0]) {
      pane.mainLabel = label;
      pane.groups[0].label = label;
      pane.draw(true);
      pane.refreshInspector();
    }
    if (label && !pane._destroyed) { pane.customTitle = label; pane.setTitle(label); }
    if (color && !pane._destroyed && !(pane instanceof CurvesPane)) pane.setAccent(color);
  }
  return pane;
}

// Compare structures (wafers of a DOE): the first opens as a structure with a vertical cut through
// its middle, and the profile of that cut draws the same line through the others.
// spec: {items: [{path, label}], fields?: [...]}
async function showCompare(spec) {
  const items = (spec.items || []).filter((it) => it && typeof it.path === "string");
  if (!items.length) return;
  const [first, ...rest] = items;
  const pane = await ws.openPath(first.path);
  if (!pane || !(pane instanceof Structure2DPane) || !(await pane.ready)) return;
  if (first.label) pane.customTitle = `${first.label} · ${pane.doc.title}`;
  pane.setTitle(pane.customTitle || pane.doc.title, "2D");
  if (first.color) pane.setAccent(first.color);
  const prof = pane.openProfile(pane._cut1Line(), true);
  if (!prof) return;
  prof.label = first.label || null;
  if (Array.isArray(spec.fields) && spec.fields.length) prof.fields = spec.fields;
  await prof.addCompare(rest);
  prof.refreshInspector();
}

// Embedded in another page of this server (the Wafer Fab's docked viewer): no file list, not the
// main window, and commands by postMessage from the same origin:
//   {type: "open", items|paths: [...], replace}   {type: "compare", items: [...], fields, replace}
const embedded = params.get("embed") === "1";
if (embedded) document.body.classList.add("no-side", "embedded");
window.addEventListener("message", async (e) => {
  if (e.origin !== location.origin || !e.data || typeof e.data !== "object") return;
  const m = e.data;
  if (m.replace && ["open", "compare"].includes(m.type)) for (const p of [...ws.panes]) ws.close(p);
  if (m.type === "open" && (Array.isArray(m.items) || Array.isArray(m.paths))) {
    for (const it of (m.items || m.paths)) await openItem(it, null, { overlayCurves: !!m.overlayCurves });
  } else if (m.type === "compare") {
    await showCompare(m);
  } else if (m.type === "theme" && ["dark", "light"].includes(m.theme)) {
    setTheme(m.theme);
  } else if (m.type === "inspector") {
    document.body.classList.toggle("no-insp", !m.show);
    ws.layout();
  }
});

// start-up: ?open=path, ?items=JSON, ?compare={items}, or ?pane=spec (a popped-out pane)
(async () => {
  if (params.get("pane")) {
    try {
      const spec = JSON.parse(params.get("pane"));
      document.body.classList.add("no-side");
      ws.create(spec.kind, spec);
    } catch (e) { toast("Could not restore the pane: " + e.message, "error"); }
  }
  let view = null;
  try { view = params.get("view") ? JSON.parse(params.get("view")) : null; } catch (e) { view = null; }
  for (const path of params.getAll("open")) await ws.openPath(path, view);
  if (params.get("items")) {
    try {
      const items = JSON.parse(params.get("items"));
      const overlayCurves = params.get("overlay") === "1";
      for (const it of items) await openItem(it, view, { overlayCurves });
    } catch (e) { toast("Could not open items: " + e.message, "error"); }
  }
  if (params.get("compare")) {
    try { await showCompare(JSON.parse(params.get("compare"))); } catch (e) { toast("Could not compare: " + e.message, "error"); }
  }
})();

// The main window checks in every 2 s: it keeps the server alive, receives files other programs
// ask to show (so a launch opens them here, not in a new browser window) and notices a restarted
// server (its documents are gone: reload and reopen the files that were open).
const isMain = !params.get("pane") && !embedded;
let instance = null;
let pinging = false;                    // a slow answer never stacks a second request
const ping = () => {
  if (pinging) return;
  pinging = true;
  return api.get("ping", { main: isMain ? "1" : "0", win: WINDOW_ID, docs: ws.docIds().join(",") }).then(async (r) => {
  document.body.classList.remove("offline");
  if (instance && r.instance !== instance && isMain) {
    const files = [...new Set(ws.panes.filter((p) => p.doc && !p.doc.parent && p.doc.path).map((p) => p.doc.path))];
    const q = new URLSearchParams();
    for (const f of [...files, ...r.open.map((o) => o.path)]) q.append("open", f);
    location.replace(`${location.pathname}?${q}`);
    return;
  }
  instance = r.instance;
  for (const o of r.open || []) {
    await ws.openPath(o.path, o.view);
    window.focus();
  }
}).catch(() => document.body.classList.add("offline")).finally(() => { pinging = false; });
};
ping();
setInterval(ping, isMain ? 2000 : 10000);
