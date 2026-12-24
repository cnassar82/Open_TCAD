// Open TCAD Wafer Fab: the process deck as cells (left) and the DOE wafer flow (right), row by row.
// The flow says what can vary ({{factor=default}} values, cell variants); the DOE panel chooses the
// levels, variants, devices and pruned wafers, saved beside the deck as <deck>.fab.json.

import { h, toast, debounce, basename, fmt, download, csv } from "../util.js";
import * as api from "../api.js";
import { section, row, toggle, button, buttons, note, kv, table } from "../ui.js";
import { renderRecipe, addMenu } from "./recipe.js";
import { TreeView } from "./tree.js";
import { SERIES_COLOURS as SERIES } from "../chart.js";
import { openWizard } from "./wizard.js";
import { openVariant } from "./variant.js";
import { openNewProject, openDevices, openExamples } from "./project.js";
import { watchAllRuns } from "./runs.js";
import { openSettings } from "./settings.js";
import { showElectrical, electricalDirty } from "./electrical.js";

const $ = (id) => document.getElementById(id);
const WINDOW_ID = Math.random().toString(36).slice(2, 12);

const state = {
  path: null,
  tree: null,
  design: null,        // the design being edited (saved: state.saved)
  saved: null,
  open: new Set(),
  selectedCell: null,
  selectedNode: null,
  nodeInfo: null,      // fab/node answer for the selected node
  nodeSeen: null,      // that answer as text, to tell when a poll brings nothing new
  tab: "doe",
  text: "",            // the deck as the page has it (saved: savedText, whose sha256 is base)
  savedText: "",
  base: null,
  editing: null,       // id of the cell whose cards are in the editor
  view: "cells",       // or "deck": the whole file in one editor
  marked: new Set(),   // ids of the nodes picked for comparison
  geniusCores: null,   // { cores, max, env } from fab/runs
  slots: null,         // { limit, used }: CPU cores the runs of all decks may use, from fab/runs
  slots3d: null,       // { limit, used }: 3D jobs at once
};
const deckDirty = () => state.path && state.text !== state.savedText;
let cellEditor = null, editorHost = null, deckEditor = null, vocabulary = null;
let results = null;                 // the last results table (fab/results)

// the editor bundle (static/vendor/codemirror.js, built from editor-src) loads on first use
let editorModule = null;
async function editorLib() {
  if (!editorModule) editorModule = await import("../../vendor/codemirror.js");
  if (!vocabulary) api.post("fab/vocabulary").then((r) => { vocabulary = r.commands; cellEditor?.setVocabulary(vocabulary); deckEditor?.setVocabulary(vocabulary); }).catch(() => {});
  return editorModule;
}

// ---- theme, panels, server ping (the server stops when no window pings it)
function setTheme(t) {
  document.documentElement.dataset.theme = t;
  localStorage.setItem("otv.theme", t);
  themeToDock?.(t);
}
let themeToDock = null;     // set once the docked Viewer exists (below)
setTheme(localStorage.getItem("otv.theme") || "dark");
$("theme").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
$("toggle-insp").addEventListener("click", () => { document.body.classList.toggle("no-insp"); layout(); });
let pinging = false;
const ping = () => {
  if (pinging) return;
  pinging = true;
  api.get("ping", { main: "0", win: WINDOW_ID })
    .then(() => document.body.classList.remove("offline"))
    .catch(() => document.body.classList.add("offline"))
    .finally(() => { pinging = false; });
};
ping();
setInterval(ping, 10000);

const status = (text) => { $("status-text").textContent = text; };

// ---- views
const treeView = new TreeView($("tree"), $("flow"), {
  onSelect: (node, e) => {
    if (node && e && (e.ctrlKey || e.metaKey || e.shiftKey)) {      // pick wafers to compare
      toggleMark(node.id);
      state.selectedNode = node.id;
      state.selectedCell = node.cell;
      state.tab = "node";
      loadNodeInfo();
      treeView.select(state.selectedNode);
      renderRecipeNow();
      renderInspector();
      return;
    }
    state.selectedNode = node ? node.id : null;
    state.nodeInfo = null;
    if (node) { state.selectedCell = node.cell; state.tab = "node"; loadNodeInfo(); }
    treeView.select(state.selectedNode);
    renderRecipeNow();
    renderInspector();
  },
});
$("zoom-in").addEventListener("click", () => treeView.zoom(1.25));
$("zoom-out").addEventListener("click", () => treeView.zoom(0.8));
$("zoom-fit").addEventListener("click", () => treeView.fit());

function renderRecipeNow() {
  if (!state.tree) return;
  renderRecipe($("recipe"), state.tree, {
    selectedCell: state.selectedCell,
    open: state.open,
    onToggle: (id) => { state.open.has(id) ? state.open.delete(id) : state.open.add(id); },
    onSelect: (id) => { state.selectedCell = id; renderRecipeNow(); },
    onRun: (mode, row) => startRun(mode, { row }),
    editing: state.editing,
    editorHost,
    edit: editActions,
    onElectrical: () => setView("electrical"),
    onElectricalOn: () => { state.design.electrical = true; changed(); toast("Electrical tests on: Save design to keep it"); },
  });
  layout();
}

// row y of each cell: the middle of its card header, in #fab-rows content coordinates
function layout() {
  if (!state.tree) return;
  const cards = [...$("recipe").querySelectorAll(".cell")];
  const ys = cards.map((c) => c.offsetTop + 20);
  const height = $("recipe").scrollHeight;
  $("flow").style.height = height + "px";
  treeView.render(state.tree, ys, height);
}
new ResizeObserver(() => layout()).observe($("recipe"));
window.addEventListener("resize", () => layout());

function renderAll() {
  const t = state.tree;
  $("deck-name").textContent = state.path ? "· " + basename(state.path) : "";
  $("deck-name").title = state.path || "";
  const rows = t.flow.cells.length, wafers = t.wafers.length;
  const runs = t.nodes.filter((n) => !n.passthrough).length;
  $("wafer-count").textContent = wafers ? `${wafers} wafer${wafers === 1 ? "" : "s"}` : "no wafers";
  const done = t.nodes.filter((n) => n.status === "ok").length, failed = t.nodes.filter((n) => n.status === "error").length;
  const stale = t.nodes.filter((n) => n.changed).length;
  status(`${rows} cells · ${wafers} wafers · ${t.nodes.length} nodes, ${runs} to simulate`
    + (wafers ? ` (${wafers * rows} wafer-steps without sharing)` : "")
    + ` · ${done} done` + (failed ? `, ${failed} failed` : "") + (stale ? `, ${stale} changed since they ran` : "")
    + (t.run?.message && !t.run.active ? ` · last run: ${t.run.message}` : "")
    + (t.run?.active ? " · running…" : "")
    + (dirty() ? " · design not saved" : "")
    + (deckDirty() ? " · deck not saved" : ""));
  $("save-deck").disabled = !deckDirty();
  $("save-deck").classList.toggle("primary", !!deckDirty());
  renderRecipeNow();
  if (treeView._fitted !== wafers) { treeView.fit(); treeView._fitted = wafers; }   // refit when the wafer count changes
  renderInspector();
}

// ---- deck loading
let projectsDir = null;
async function loadDecks() {
  const sel = $("deck-select");
  try {
    const r = await api.get("fab/decks");
    projectsDir = r.projects;
    sel.replaceChildren(h("option", { value: "" }, r.decks.length ? "Choose a process deck…" : "No decks in your projects folder"),
      ...r.decks.map((d) => h("option", { value: d.path }, d.name)));
  } catch (e) {
    sel.replaceChildren(h("option", { value: "" }, "Decks unavailable"));
  }
  if (state.path) ensureOption(state.path);
  allRuns?.refresh();
}
function ensureOption(path) {
  const sel = $("deck-select");
  if (![...sel.options].some((o) => o.value === path)) sel.append(h("option", { value: path }, basename(path)));
  sel.value = path;
}
$("deck-select").addEventListener("change", (e) => { if (e.target.value) openDeck(e.target.value); });
$("open-path").addEventListener("click", () => {
  const p = prompt("Path of a SUPREM4 process deck (.in)", state.path || "");
  if (p) openDeck(p.trim());
});
$("reload").addEventListener("click", () => state.path && openDeck(state.path));
$("examples").addEventListener("click", () => openExamples({ onOpen: async (r) => {
  await loadDecks();
  await openDeck(r.deck);
  if (state.path === r.deck) toast((r.copied ? "Copied the example to " : "Opened your copy in ") + r.deck.replace(/\/[^/]+$/, ""));
} }));
$("new-project").addEventListener("click", () => openNewProject({ projectsDir, onCreated: async (r) => {
  await loadDecks();
  await openDeck(r.deck);
  if (state.path === r.deck && r.masks) {
    toast("Project created. Add a device (a GDS cell and a cut through it) for each structure to simulate.", "info", 8000);
    editDevices();
  } else if (state.path === r.deck) {
    toast("Project created: " + r.deck);
  }
} }));

function editDevices() {
  if (!state.path) return;
  openDevices({ path: state.path, design: state.design, deckDirty: () => deckDirty() || !!state.editing, onSaved: (r) => {
    if (typeof r.text === "string") {
      state.text = r.text;
      state.savedText = r.text;
      if (r.deck_base) state.base = r.deck_base;
      if (deckEditor) deckEditor.set(r.text);
    }
    state.tree = r.tree;
    renderAll();
  } });
}

function unsavedWork() {
  const parts = [];
  if (deckDirty()) parts.push("the deck");
  if (state.editing && cellEditor && cellEditor.text() !== cellBody(state.editing)) parts.push("the cell being edited");
  if (dirty()) parts.push("the DOE design");
  if (electricalDirty()) parts.push("the electrical tests");
  return parts;
}

async function openDeck(path) {
  const unsaved = unsavedWork();
  if (unsaved.length && !confirm(`Unsaved changes to ${unsaved.join(" and ")} will be lost. Continue?`)) { ensureOption(state.path); return; }
  status("Reading " + path + " …");
  try {
    const r = await api.post("fab/open", { path });
    closeCellEditor();
    state.path = r.tree.path;
    state.tree = r.tree;
    state.text = state.savedText = r.text;
    state.base = r.base;
    if (deckEditor) deckEditor.set(r.text);
    state.saved = JSON.stringify(r.tree.design);
    state.design = JSON.parse(state.saved);
    const stale = staleFactors(r.tree.flow, state.design);
    if (stale.length) toast(`The deck no longer has the factor${stale.length === 1 ? "" : "s"} ${stale.join(", ")} of the saved design. `
      + "The DOE panel lists what is unused; ✕ removes it.", "info", 8000);
    state.selectedNode = null;
    state.nodeInfo = null;
    state.open.clear();
    treeView._fitted = null;
    treeView.selected = null;
    localStorage.setItem("fab.deck", state.path);
    const u = new URL(location.href);
    u.searchParams.set("deck", state.path);
    history.replaceState(null, "", u.pathname + u.search + u.hash);
    ensureOption(state.path);
    results = null;
    renderAll();
    if (state.view === "results" || state.view === "electrical") { const v = state.view; state.view = null; setView(v); }
    if (r.tree.run?.active) watchRun();
  } catch (e) {
    toast(e.message, "error", 7000);
    status(e.message);
  }
}

// ---- design editing: a live preview of the tree, saved on request
// Factors of the design the flow no longer has. None when the deck cannot be read whole (a factor with two
// defaults, a card being typed): its factor list is empty or short then, and the design is still right.
// They stay until the user removes them (DOE panel): their values are typed by hand, and the factor may come back.
function staleFactors(flow, design) {
  if (!flow || flow.problems?.length || !design?.factors) return [];
  const valid = new Set(Object.keys(flow.factors || {}));
  return Object.keys(design.factors).filter((k) => !valid.has(k));
}
const dirty = () => state.design && JSON.stringify(state.design) !== state.saved;
let treeRequest = 0;            // answers can arrive out of order: only the last request's tree is shown
const preview = debounce(async () => {
  const request = ++treeRequest, path = state.path;
  try {
    const t = await api.post("fab/tree", { path, design: state.design, ...(deckDirty() ? { text: state.text } : {}) });
    if (request !== treeRequest || path !== state.path) return;
    state.tree = t;
    if (state.selectedNode && !t.nodes.some((n) => n.id === state.selectedNode)) state.selectedNode = null;
    for (const id of [...state.marked]) if (!t.nodes.some((n) => n.id === id)) state.marked.delete(id);
    treeView.selected = state.selectedNode;
    renderAll();
  } catch (e) {
    toast(e.message, "error", 6000);
  }
}, 250);
function changed() { preview(); status("Updating the wafer flow…"); }

async function saveDesign() {
  const path = state.path, sent = JSON.stringify(state.design);
  try {
    const t = await api.post("fab/design-save", { path, design: JSON.parse(sent) });
    if (path !== state.path) return;
    state.saved = sent;                       // what was sent: edits made since stay unsaved
    if (JSON.stringify(state.design) === sent) { treeRequest++; state.tree = t; } else preview();
    toast("Saved " + basename(t.design_file));
    renderAll();
  } catch (e) {
    toast(e.message, "error", 7000);
  }
}

function levelsInput(name, def) {
  const input = h("input", { type: "text", class: "levels", placeholder: `${def} (default)`,
    title: "Levels, separated by commas or spaces; empty keeps the default" });
  input.value = (state.design.factors[name] || []).join(", ");
  input.addEventListener("change", () => {
    const vals = input.value.split(/[\s,]+/).map((s) => s.trim()).filter(Boolean);
    if (vals.length) state.design.factors[name] = vals; else delete state.design.factors[name];
    changed();
  });
  return input;
}

// levels from a range: count values from..to, evenly spaced or (log) evenly spaced in log10
function sweepLevels(from, to, count, log) {
  const n = Math.round(count);
  if (!Number.isFinite(from) || !Number.isFinite(to) || !(n >= 2 && n <= 50)) throw new Error("Enter from, to and 2 to 50 levels.");
  if (log && (from <= 0 || to <= 0)) throw new Error("A log sweep needs positive from and to.");
  const out = [];
  for (let i = 0; i < n; i++) {
    const t = i / (n - 1);
    out.push(log ? from * Math.pow(to / from, t) : from + (to - from) * t);
  }
  return out.map(levelText);
}
function levelText(v) {
  if (v === 0) return "0";
  const a = Math.abs(v);
  if (a >= 1e4 || a < 1e-3) {
    const [m, e] = v.toExponential(3).split("e");
    return `${String(Number(m))}e${Number(e)}`;
  }
  return String(Number(v.toPrecision(4)));
}

function sweepBox(name, def) {
  const box = h("div", { class: "sweep" });
  const num = (v, ph) => { const i = h("input", { type: "text", class: "num", placeholder: ph }); i.value = v; return i; };
  const from = num(def, "from"), to = num("", "to"), count = num("3", "levels");
  const log = h("input", { type: "checkbox" });
  log.checked = /e/i.test(def);
  box.append(from, h("span", { class: "muted" }, "to"), to, count, h("label", { class: "muted small" }, log, " log"),
    button("Set", () => {
      try {
        state.design.factors[name] = sweepLevels(Number(from.value), Number(to.value), Number(count.value), log.checked);
        changed();
      } catch (e) { toast(e.message, "error"); }
    }, { small: true }));
  return box;
}

function focusDimension(key) {
  state.tab = "doe";
  document.body.classList.remove("no-insp");
  renderInspector();
  layout();
  const el = [...document.querySelectorAll("#inspector [data-dim]")].find((x) => x.dataset.dim === key);
  if (!el) return;
  el.scrollIntoView({ block: "center" });
  el.classList.remove("flash");
  void el.offsetWidth;
  el.classList.add("flash");
  el.querySelector("input")?.focus();
}

function choiceChips(cell) {
  const names = [...(cell.variants.length ? cell.variants : ["on"]), "skip"];
  const chosen = new Set(state.design.cells[cell.id] || []);
  return h("div", { class: "chips" }, names.map((n) => toggle(n === "on" ? "as written" : n, chosen.has(n), (v) => {
    const cur = new Set(state.design.cells[cell.id] || []);
    v ? cur.add(n) : cur.delete(n);
    const list = names.filter((x) => cur.has(x));
    if (list.length) state.design.cells[cell.id] = list; else delete state.design.cells[cell.id];
    changed();
  }, n === "skip" ? "Bypass this cell" : null)));
}

function doePanel() {
  const t = state.tree, d = state.design, out = [];
  if (t.problems.length) out.push(section("Problems", [h("div", { class: "problems" }, t.problems.map((p) => h("div", {}, p)))]));
  if (t.masked) {
    const chosen = new Set(d.devices.length ? d.devices : (t.design.devices || []));
    out.push(section("Devices (mask sets)", [h("span", { "data-dim": "device" }),
      t.devices.length ? h("div", { class: "chips" }, t.devices.map((name) => toggle(
        (t.devices_1d || []).includes(name) ? `${name} (1D)`
          : (t.devices_3d || []).includes(name) ? `${name} (3D)`
          : (t.devices_25d || []).includes(name) ? `${name} (2.5D)` : name,
        chosen.has(name), (v) => {
        const cur = new Set(d.devices.length ? d.devices : (t.design.devices || []));
        v ? cur.add(name) : cur.delete(name);
        d.devices = t.devices.filter((x) => cur.has(x));
        changed();
      }))) : note("No devices yet: add them with Devices…"),
      note("Each device is a GDS cell and a 1D point (vertical column, SUPREM-IV), a 2D cut (line, SUPREM-IV), 2.5D (a 2D cut extruded into 3D, optionally shaped by width cuts in the ⊕ row), or a 3D window (process3d). 1D and 2D devices share nodes for as long as their decks render the same; 3D runs take minutes to hours and run one at a time unless you raise 3D jobs under Runs in parallel."),
      buttons(button("Devices…", editDevices, { title: "Edit the devices file: a GDS cell and a 1D point, 2D cut line, 2.5D extrusion or 3D window per device" })),
    ]));
  }
  const factors = Object.entries(t.flow.factors);
  const orphanFactors = Object.keys(d.factors || {}).filter((k) => !(k in (t.flow.factors || {})));
  out.push(section("Factors", factors.length || orphanFactors.length
    ? [
      ...factors.map(([name, def]) => {
        const sweep = h("div", { hidden: true }, sweepBox(name, def));
        return h("div", { "data-dim": name },
          row(name, h("div", { class: "levels-row" }, levelsInput(name, def), h("button", { class: "icon", title: "Levels from a range (linear or log)",
            onclick: () => { sweep.hidden = !sweep.hidden; } }, "⋯"))),
          sweep);
      }),
      ...orphanFactors.map((name) => h("div", { class: "prune-item" },
        h("code", { title: "Not in the flow anymore" }, `${name} = ${(d.factors[name] || []).join(", ")} (unused)`),
        h("button", { class: "icon", title: "Remove unused factor from design", onclick: () => {
          delete d.factors[name];
          d.prune = (d.prune || []).filter((p) => !(name in p));
          changed();
        } }, "✕"))),
    ]
    : [note("The flow has no factors. To sweep a value, write it as {{name=default}} in a cell (✎), for example dose={{dose=1e13}}.")]));
  const variantCells = t.flow.cells.filter((c) => c.variants.length || (d.cells[c.id] || []).length);
  const skipSel = h("select", {}, h("option", { value: "" }, "Bypass a cell in some wafers…"),
    t.flow.cells.filter((c) => !variantCells.includes(c)).map((c) => h("option", { value: c.id }, `${c.index + 1}. ${c.title}`)));
  skipSel.addEventListener("change", () => {
    if (!skipSel.value) return;
    d.cells[skipSel.value] = ["on", "skip"];
    changed();
  });
  out.push(section("Cell variants", [
    ...variantCells.map((c) => h("div", { "data-dim": "cell:" + c.id }, h("div", { class: "note" }, `${c.index + 1}. ${c.title}`), choiceChips(c))),
    variantCells.length ? null : note("No cell has variants. Add one with ⑂ on a cell: another way to do its step."),
    skipSel,
  ]));
  out.push(section(`Pruned wafers (${d.prune.length})`, d.prune.length
    ? d.prune.map((p, i) => h("div", { class: "prune-item" }, h("code", { title: JSON.stringify(p) }, Object.entries(p).map(([k, v]) => `${k}=${v}`).join("  ")),
      h("button", { class: "icon", title: "Put these wafers back", onclick: () => { d.prune.splice(i, 1); changed(); } }, "✕")))
    : [note("Select a node in the wafer flow and click Prune to leave its wafers out.")]));
  const workers = h("input", { type: "number", min: 1, max: 64, step: 1, class: "num", style: { width: "70px" },
    title: "How many programs of this deck go at once: SUPREM-IV runs and Genius tests (1: one after another)" });
  workers.value = d.workers;
  workers.addEventListener("change", () => {
    const n = Math.round(Number(workers.value));
    d.workers = Number.isFinite(n) ? Math.min(64, Math.max(1, n)) : 2;
    workers.value = d.workers;
    showLoad();
    changed();
  });
  const geniusCoresInput = h("input", {
    type: "number", min: 1, max: state.geniusCores?.max || 64, step: 1,
    class: "num", style: { width: "70px" },
    disabled: Boolean(state.geniusCores?.env),
    title: state.geniusCores?.env
      ? "Overridden by TCAD_GENIUS_CORES environment variable"
      : "MPI processes per Genius run (global setting saved in ~/.config/open-tcad/settings.json)",
  });
  geniusCoresInput.value = state.geniusCores ? String(state.geniusCores.cores) : "";
  geniusCoresInput.addEventListener("change", async () => {
    const max = state.geniusCores?.max || 64;
    const n = Math.round(Number(geniusCoresInput.value));
    const val = Number.isFinite(n) ? Math.min(max, Math.max(1, n)) : 1;
    geniusCoresInput.value = String(val);
    try {
      const r = await api.post("fab/genius-cores", { cores: val });
      state.geniusCores = r;
      showLoad();
      toast(`Genius will use ${r.cores} CPU core${r.cores === 1 ? "" : "s"} (MPI) per run`);
      allRuns?.refresh();
    } catch (e) { toast(e.message, "error"); }
  });
  // a limit of this computer, for all decks: saved in Open TCAD's settings, used from the next run on
  const limitInput = (name, max, title) => {
    const input = h("input", { type: "number", min: 1, max, step: 1, class: "num", style: { width: "70px" }, title,
      value: state[name] ? String(state[name].limit) : "" });
    input.addEventListener("change", async () => {
      try {
        const r = await api.post(name === "slots" ? "fab/run-limit" : "fab/run-limit-3d",
          { limit: Math.min(max, Math.max(1, Math.round(Number(input.value)) || 1)) });
        state[name] = { ...state[name], ...r };
        allRuns?.refresh();
      } catch (e) { toast(e.message, "error"); }
      input.value = state[name] ? String(state[name].limit) : "";
      showLoad();
    });
    return input;
  };
  const load = note("");
  const showLoad = () => {
    const each = state.geniusCores?.cores || 1, has = state.geniusCores?.max, limit = state.slots?.limit || 1;
    const tests = Math.max(1, Math.min(d.workers, Math.floor(limit / each)));
    const runs = Math.min(d.workers, limit), used = Math.max(runs, tests * each);
    load.textContent = `This deck: up to ${runs} SUPREM-IV run${runs === 1 ? "" : "s"} or ${tests} Genius test${tests === 1 ? "" : "s"} at once`
      + `${each > 1 ? ` (${each} cores each)` : ""}, ${used}${has ? ` of ${has}` : ""} CPU cores.`
      + (runs < d.workers || tests < Math.min(d.workers, limit) ? " The limit for all decks holds back the rest." : "")
      + (has && used > has ? " That is more than this computer has: every run gets slower." : "");
  };
  showLoad();
  const electrical = toggle(d.electrical === false ? "off: wafers end after the process" : "on: run after the process",
    d.electrical !== false, (on) => { d.electrical = on; changed(); },
    "Run each device's Genius tests on every wafer after the process (the ⚡ row)");
  out.push(section("Runs in parallel", [
    row("Workers", workers),
    row("Genius cores", geniusCoresInput),
    row("CPU cores, all decks", limitInput("slots", 256, "CPU cores that the runs of all decks together may use. A SUPREM-IV run takes one, a Genius test its Genius cores")),
    t.masked ? row("3D jobs, all decks", limitInput("slots3d", 64, "process3d runs and Genius tests of 2.5D and 3D wafers at once. Each can take a few GB of memory")) : null,
    load,
  ]));
  out.push(section("Design", [
    t.masked ? row("Electrical tests", electrical) : null,
    note(`Saved beside the deck as ${basename(t.design_file || "")}. The deck file is not changed.`),
    buttons(button("Save design", saveDesign, { primary: true }),
      button("Revert", () => { state.design = JSON.parse(state.saved); changed(); }, { title: "Back to the saved design" }),
      button("Settings…", () => openSettings({ onSaved: () => { if (state.path) preview(); } }), { title: "SUPREM-IV options and run limits of every run" })),
  ]));
  return out;
}

// ---- editing the deck: cell operations on the page's text (fab/edit), saved on request (fab/save)
const STRUCTURAL = new Set(["insert", "move", "off", "on", "rename", "variant-add", "variant-edit", "variant-choose", "variant-delete"]);
const cellOf = (id) => state.tree?.flow.cells.find((c) => c.id === id);
const cellBody = (id) => cellOf(id)?.body ?? "";

async function applyEdit(op, args) {
  const flow = state.tree.flow, path = state.path;
  if (STRUCTURAL.has(op) && !flow.explicit && !confirm("This deck has no cell markers yet. Moving, adding, renaming or "
      + "turning off cells writes a `#%% cell id=… title=…` comment line before every cell, so the cells stay as they are. "
      + "The deck runs the same. Continue?")) return null;
  try {
    const sent = state.text;
    const r = await api.post("fab/edit", { path, text: sent, op, args, design: state.design });
    if (path !== state.path) return null;
    if (state.text !== sent) { toast("The deck changed while this edit was applied. Try it again.", "error"); return null; }
    treeRequest++;
    state.text = r.text;
    state.tree = r.tree;
    if (deckEditor) deckEditor.set(r.text);
    renderAll();
    return r;
  } catch (e) {
    toast(e.message, "error", 7000);
    return null;
  }
}

const editActions = {
  op: (op, args) => {
    if (state.editing) { toast("Apply or cancel the cell you are editing first."); return; }
    applyEdit(op, args);
  },
  open: (id) => openCellEditor(id),
  variant: async (cell, name) => {
    if (state.editing) { toast("Apply or cancel the cell you are editing first."); return; }
    const { createEditor } = await editorLib();
    openVariant({ cell, name, createEditor, vocabulary, act: async (op, args) => {
      const r = await applyEdit(op, args);
      // a new variant joins the DOE beside what the cell ran so far (unless the design chose already)
      if (r && op === "variant-add" && !state.design.cells[cell.id]) {
        const now = r.tree.flow.cells.find((c) => c.id === cell.id);
        if (now && now.active_variant) {
          state.design.cells[cell.id] = [now.active_variant, args.name];
          changed();
          toast(`The DOE now compares ${now.active_variant} and ${args.name} at cell ${now.index + 1} (Save design to keep it).`, "info", 6000);
        }
      }
      return r;
    } });
  },
  dimension: (key) => focusDimension(key),
  remove: (cell) => {
    if (state.editing) { toast("Apply or cancel the cell you are editing first."); return; }
    if (confirm(`Delete cell ${cell.index + 1}, “${cell.title}”? (Nothing is written until you save the deck.)`)) applyEdit("delete", { cell: cell.id });
  },
  add: (at, op) => {
    if (state.editing) { toast("Apply or cancel the cell you are editing first."); return; }
    if (op === "Empty") {
      const title = prompt("Title of the new cell", "New step");
      if (title === null) return;
      applyEdit("insert", { at, title, body: "" }).then((r) => r && openCellEditor(r.cell));
      return;
    }
    const cells = state.tree?.flow?.cells || [];
    const prev = at > 0 ? cells[at - 1] : null;
    openWizard({
      op, deckText: state.text, askTitle: true, insertLabel: "Add cell",
      onInsert: (text, title) => applyEdit("insert", { at, title, body: text + "\n" }),
      onAppend: prev ? (text) => applyEdit("replace", { cell: prev.id, body: (prev.body || "").replace(/\n*$/, "\n") + text + "\n" }) : null,
      appendLabel: prev ? `Append to cell ${prev.index + 1}` : "Append to cell",
    });
  },
};

// turn the selected value (or the number at the cursor) into a DOE factor {{name=value}}
const NUMBER = /^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$/;
function factorButton(target) {
  const b = h("button", { title: "Make the selected value a DOE factor, {{name=value}}, so the DOE can sweep it" }, "{{ }} Factor");
  b.addEventListener("click", () => {
    const ed = target();
    if (!ed) return;
    const sel = ed.selection();
    const value = sel.text.trim();
    if (!NUMBER.test(value)) { toast("Select a number in the cards (or put the cursor on it), then click Factor.", "error", 6000); return; }
    const line = ed.view.state.doc.lineAt(sel.from);
    const before = line.text.slice(0, sel.from - line.from);
    const guess = (/([A-Za-z][\w.]*)\s*=\s*$/.exec(before)?.[1] || "value").replace(/\W/g, "_");
    const name = prompt(`Factor name for ${value}`, guess);
    if (name === null) return;
    if (!/^[A-Za-z_][A-Za-z_0-9]*$/.test(name.trim())) { toast("A factor name is letters, digits and underscores.", "error"); return; }
    ed.replaceRange(sel.from, sel.to, `{{${name.trim()}=${value}}}`);
  });
  return b;
}

function wizardButton(target) {
  const b = h("button", { title: "Write cards with a process wizard, at the cursor" }, "Wizard ▾");
  b.addEventListener("click", () => addMenu(b, (op) => {
    if (op === "Empty") return;
    openWizard({ op, deckText: state.text, insertLabel: "Insert at cursor", onInsert: (text) => target().insert(text) });
  }));
  return b;
}

async function openCellEditor(id) {
  if (state.editing === id) return;
  if (state.editing && !closeCellEditor(true)) return;
  const cell = cellOf(id);
  if (!cell) return;
  const { createEditor } = await editorLib();
  const title = h("input", { type: "text", class: "cell-title-input", value: cell.title, title: "Cell title" });
  const host = h("div", { class: "cell-editor" });
  const apply = async () => {
    const body = cellEditor.text();
    const changedBody = body !== cell.body, newTitle = title.value.trim();
    let r = { cell: id };
    if (changedBody) r = await applyEdit("replace", { cell: id, body });
    if (r && newTitle && newTitle !== cell.title) r = await applyEdit("rename", { cell: r.cell || id, title: newTitle });
    if (r) closeCellEditor();
  };
  editorHost = h("div", { class: "cell-edit" },
    host,
    h("div", { class: "cell-edit-bar" },
      h("label", {}, "Title ", title),
      h("span", { class: "spacer" }),
      factorButton(() => cellEditor),
      wizardButton(() => cellEditor),
      h("button", { title: "Close without changing the cell (Esc)", onclick: () => closeCellEditor(true) }, "Cancel"),
      h("button", { class: "primary", title: "Put the cards into the deck (Ctrl+Enter); Save deck writes the file", onclick: apply }, "Apply")));
  state.editing = id;
  state.open.add(id);
  cellEditor = createEditor(host, { doc: cell.body, firstLine: cell.body_first, vocabulary, minHeight: "60px", maxHeight: "60vh",
    onDone: apply, onCancel: () => closeCellEditor(true), onSave: async () => { await apply(); saveDeck(); },
    placeholder: "Type SUPREM4 cards, or use Wizard ▾" });
  renderRecipeNow();
  cellEditor.focus();
}

// close the cell editor; ask = ask first when its text was changed (false: the edit was not taken)
function closeCellEditor(ask = false) {
  if (!state.editing) return true;
  if (ask && cellEditor && cellEditor.text() !== cellBody(state.editing) && !confirm("Drop your changes to this cell?")) return false;
  cellEditor?.destroy();
  cellEditor = null;
  editorHost = null;
  state.editing = null;
  renderRecipeNow();
  return true;
}

async function saveDeck() {
  if (!state.path || !deckDirty()) return true;
  const path = state.path, sent = state.text;
  try {
    const r = await api.post("fab/save", { path, text: sent, base: state.base, design: state.design });
    if (path !== state.path) return false;
    state.base = r.base;
    state.savedText = sent;                   // what was sent: text typed since stays unsaved
    if (state.text === sent) { treeRequest++; state.tree = r.tree; } else preview();
    toast("Saved " + basename(path));
    renderAll();
    return state.text === sent;
  } catch (e) {
    toast(e.message, "error", 9000);
    return false;
  }
}
$("save-deck").addEventListener("click", saveDeck);
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "s" && !e.defaultPrevented) { e.preventDefault(); saveDeck(); }
});

// the whole deck in one editor
const updateFromDeck = debounce(() => { preview(); }, 400);
async function setView(view) {
  if (view === state.view) return;
  if (view !== "cells" && state.editing && !closeCellEditor(true)) return;
  state.view = view;
  document.body.classList.toggle("deck-mode", view === "deck");
  document.body.classList.toggle("results-mode", view === "results");
  document.body.classList.toggle("elec-mode", view === "electrical");
  if (view === "results" || view === "electrical") {
    for (const b of document.querySelectorAll("#view-switch button")) b.classList.toggle("on", b.dataset.view === view);
    if (view === "results") return loadResults();
    return showElectrical($("elec-pane"), { path: state.path, design: state.design, createEditor: editorLib,
      onSaved: () => preview() });
  }
  for (const b of document.querySelectorAll("#view-switch button")) b.classList.toggle("on", b.dataset.view === view);
  if (view === "deck") {
    const { createEditor } = await editorLib();
    if (!deckEditor) {
      $("deck-bar").replaceChildren(wizardButton(() => deckEditor), factorButton(() => deckEditor),
        h("span", { class: "muted" }, "Ctrl+S saves · Ctrl+F finds · Ctrl+Space completes"));
      deckEditor = createEditor($("deck-editor"), { doc: state.text, vocabulary, height: "100%", onSave: () => saveDeck(),
        onChange: (text) => { state.text = text; renderStatusOnly(); updateFromDeck(); } });
    } else if (deckEditor.text() !== state.text) {
      deckEditor.set(state.text);
    }
    deckEditor.focus();
  } else {
    renderAll();
  }
}
function renderStatusOnly() {
  $("save-deck").disabled = !deckDirty();
  $("save-deck").classList.toggle("primary", !!deckDirty());
}
for (const b of document.querySelectorAll("#view-switch button")) b.addEventListener("click", () => setView(b.dataset.view));

// ---- the results table (fab_results): one row per wafer, its choices and extracted values
async function loadResults() {
  if (!state.path) return;
  const pane = $("results-pane");
  if (!results) pane.replaceChildren(h("div", { class: "muted" }, "Measuring the wafers…"));
  try {
    results = await api.post("fab/results", { path: state.path, design: state.design });
    renderResults();
  } catch (e) {
    pane.replaceChildren(h("div", { class: "problems" }, e.message));
  }
}
const cellText = (v) => (typeof v === "number" ? fmt(v, 4) : v ?? "");
function renderResults() {
  const pane = $("results-pane"), r = results;
  const groups = [];
  for (const c of r.columns) {
    if (groups.length && groups[groups.length - 1].name === c.group) groups[groups.length - 1].span++;
    else groups.push({ name: c.group, span: 1 });
  }
  const head = [h("tr", { class: "groups" }, groups.map((g) => h("th", { colspan: g.span, class: "g-" + g.name.replace(/\s/g, "") }, g.name))),
    h("tr", {}, r.columns.map((c) => h("th", { title: c.label + (c.unit ? ` (${c.unit})` : "") }, c.label, c.unit ? h("span", { class: "unit" }, c.unit) : null)))];
  const body = r.rows.map((row) => h("tr", {}, r.columns.map((c) => {
    const v = row.values[c.id], note = row.notes[c.id];
    return v !== undefined && v !== ""
      ? h("td", { class: typeof v === "number" ? "num" : "" }, cellText(v))
      : h("td", { class: "na", title: note || "does not apply to this wafer" }, note ? "…" : "—");
  })));
  const name = basename(state.path).replace(/\.[^.]+$/, "");
  pane.replaceChildren(
    h("div", { class: "results-bar" },
      h("span", {}, `${r.rows.length} wafers · deck extractions (#| @measure, #| @check) and Genius tests`),
      h("span", { class: "spacer" }),
      button("+ Extract", () => openWizard({
        op: "Extract", deckText: state.text, askTitle: true, insertLabel: "Add to deck",
        onInsert: (text, title) => applyEdit("insert", {
          at: (state.tree?.flow?.cells || []).length, title, body: text + "\n",
        }).then(() => loadResults()),
      }), { title: "Add a thickness, junction depth, sheet resistance, or doping extraction to the deck and DOE table" }),
      button("⟳ Refresh", () => loadResults(), { title: "Measure again (after a run)" }),
      button("📄 HTML Report", () => openReport(), { title: "Build and open the HTML report from completed cells/wafers" }),
      button("Download CSV", () => {
        const lines = [r.columns.map((c) => c.label + (c.unit ? ` (${c.unit})` : "")),
          ...r.rows.map((row) => r.columns.map((c) => row.values[c.id] ?? ""))];
        download(`${name}-results.csv`, new Blob([csv(lines)], { type: "text/csv" }));
      }, { title: "The table as a CSV file" })),
    h("div", { class: "results-scroll" }, h("table", { class: "results" }, h("thead", {}, head), h("tbody", {}, body))),
    note("— does not apply to the wafer (another device's check); … not measured yet: point at it for the reason. "
      + "Currents and conductances are per µm of width (2D)."));
}

// ---- the docked Viewer: an embedded Viewer page (?embed=1) that takes commands by postMessage
const dock = {
  frame: null, ready: false, queue: [], last: null, items: [],
  show(on = true) {
    $("dock").hidden = !on;
    $("dock-toggle").classList.toggle("on", on);
    if (on && !this.frame) {
      this.frame = $("dock-frame");
      this.frame.addEventListener("load", () => { this.ready = true; for (const m of this.queue.splice(0)) this.frame.contentWindow.postMessage(m, location.origin); });
      this.frame.src = "/?embed=1";
      this.post({ type: "theme", theme: document.documentElement.dataset.theme });
      this.post({ type: "inspector", show: localStorage.getItem("fab.dockInsp") !== "0" });
    }
    layout();
  },
  post(m) {
    if (this.ready) this.frame.contentWindow.postMessage(m, location.origin);
    else this.queue.push(m);
  },
  _refreshTitle(fallback) {
    if (this.items.length > 1) {
      $("dock-title").textContent = `${this.items.length} open: ` + this.items.map((it) => it.label || basename(it.path)).join("  |  ");
    } else if (this.items.length === 1) {
      $("dock-title").textContent = this.items[0].label || fallback || basename(this.items[0].path);
    } else {
      $("dock-title").textContent = fallback || "Viewer";
    }
  },
  // show labeled items [{path, label?, color?}] in the dock (append by default so multiple structures stay side-by-side)
  openItems(items, title, { replace = false, overlayCurves = false } = {}) {
    const norm = items.map((it) => (typeof it === "string" ? { path: it } : { ...it })).filter((it) => it.path);
    if (!norm.length) return;
    if (replace || this.last?.type === "compare") this.items = [];
    for (const it of norm) {
      const existing = this.items.find((x) => x.path === it.path);
      if (existing) {
        if (it.label) existing.label = it.label;
        if (it.color) existing.color = it.color;
      } else {
        if (!it.color) it.color = SERIES[this.items.length % SERIES.length];
        this.items.push(it);
      }
    }
    const overlay = overlayCurves || (this.last?.type === "open" && !!this.last.overlayCurves);
    this.last = { type: "open", items: this.items.map((x) => ({ ...x })), paths: this.items.map((x) => x.path), overlayCurves: overlay };
    this.show(true);
    this.post({ type: "open", items: norm, replace: replace || false, overlayCurves });
    this._refreshTitle(title);
  },
  // show files (e.g. curves or .vtu) in the dock (replacing what it showed)
  open(paths, title) {
    this.openItems(paths.map((p) => ({ path: p, label: title && paths.length === 1 ? title : undefined })), title, { replace: true });
  },
  compare(items, title) {
    this.items = [];
    this.last = { type: "compare", items };
    this.show(true);
    this.post({ type: "compare", items, replace: true });
    $("dock-title").textContent = title;
  },
  tabUrl() {
    if (!this.last) return "/";
    if (this.last.type === "compare") return "/?compare=" + encodeURIComponent(JSON.stringify({ items: this.last.items }));
    if (this.last.items?.length) return viewerItemsLink(this.last.items, this.last.overlayCurves);
    return viewerLink(this.last.paths || []);
  },
};
window.addEventListener("message", (e) => {
  if (e.origin !== location.origin || !e.data || e.data.type !== "pane-closed") return;
  dock.items = dock.items.filter((it) => it.path !== e.data.path);
  if (dock.last?.type === "open") {
    dock.last.items = dock.items.map((x) => ({ ...x }));
    dock.last.paths = dock.items.map((x) => x.path);
  }
  dock._refreshTitle();
});
themeToDock = (t) => { if (dock.frame) dock.post({ type: "theme", theme: t }); };
$("dock-toggle").addEventListener("click", () => dock.show($("dock").hidden));
$("dock-close").addEventListener("click", () => dock.show(false));
$("dock-tab").addEventListener("click", () => window.open(dock.tabUrl(), "_blank"));
$("dock-insp").addEventListener("click", () => {
  const show = localStorage.getItem("fab.dockInsp") === "0";
  localStorage.setItem("fab.dockInsp", show ? "1" : "0");
  dock.post({ type: "inspector", show });
});
(() => {                       // drag the top edge to resize; the height is kept
  const saved = Number(localStorage.getItem("fab.dockHeight"));
  if (saved > 100) $("dock").style.height = saved + "px";
  let start = null;
  $("dock-resize").addEventListener("pointerdown", (e) => {
    start = { y: e.clientY, h: $("dock").offsetHeight };
    $("dock-resize").setPointerCapture(e.pointerId);
    document.body.classList.add("dock-drag");
  });
  $("dock-resize").addEventListener("pointermove", (e) => {
    if (!start) return;
    const hgt = Math.max(140, Math.min(window.innerHeight - 160, start.h + start.y - e.clientY));
    $("dock").style.height = hgt + "px";
  });
  $("dock-resize").addEventListener("pointerup", () => {
    if (!start) return;
    start = null;
    document.body.classList.remove("dock-drag");
    localStorage.setItem("fab.dockHeight", String($("dock").offsetHeight));
    layout();
  });
})();

// ---- comparing wafers: nodes picked with Ctrl+click (or every wafer of a cell)
function toggleMark(id) {
  state.marked.has(id) ? state.marked.delete(id) : state.marked.add(id);
  treeView.marked = state.marked;
  treeView.draw();
}

// a short name for each node: its wafers, and the DOE choices that tell it from the others
function compareLabels(nodes) {
  const keys = [...new Set(nodes.flatMap((n) => Object.keys(n.common)))];
  const differ = keys.filter((k) => new Set(nodes.map((n) => n.common[k])).size > 1);
  return nodes.map((n) => {
    const parts = differ.filter((k) => n.common[k] !== undefined)
      .map((k) => (k.startsWith("cell:") ? `${k.slice(5)}=${n.common[k]}` : `${k}=${n.common[k]}`));
    return `W${n.label}` + (parts.length ? ` (${parts.join(", ")})` : "");
  });
}

// a self-contained label for one node: wafer number, DOE choices, and cell step
function nodeStructureLabel(n, cell, suffix = "") {
  const parts = Object.entries(n.common || {})
    .filter(([k, v]) => k !== "device" && v !== undefined && v !== null)
    .map(([k, v]) => (k.startsWith("cell:") ? `${k.slice(5)}=${v}` : `${k}=${v}`));
  const tag = `W${n.label}` + (parts.length ? ` (${parts.join(", ")})` : "");
  return `${tag} · ${cell.index + 1}. ${cell.title}` + (suffix ? ` ${suffix}` : "");
}

function nodeColor(n) {
  const idx = Number.parseInt(String(n.label).split(/[–,-]/)[0], 10);
  return SERIES[(Number.isFinite(idx) && idx > 0 ? idx - 1 : 0) % SERIES.length];
}

async function showNodes(nodes) {
  const infos = await Promise.all(nodes.map((n) => api.post("fab/node", { path: state.path, key: n.key }).catch(() => null)));
  const ok = nodes.map((n, i) => ({ n, path: infos[i]?.checkpoint })).filter((x) => x.path);
  const missing = nodes.length - ok.length;
  if (!ok.length) {
    toast("None of the picked wafers have run yet.", "error", 6000);
    return;
  }
  const labels = ok.length > 1 ? compareLabels(ok.map((x) => x.n)) : [null];
  const items = ok.map((x, i) => {
    const cell = rowCell(state.tree, x.n.row);
    const lbl = ok.length > 1 ? `${labels[i]} · ${cell.index + 1}. ${cell.title}` : nodeStructureLabel(x.n, cell);
    return { path: x.path, label: lbl, color: SERIES[i % SERIES.length] };
  });
  dock.openItems(items, null, { replace: true });
  if (missing) toast(`${missing} picked wafer${missing === 1 ? " has" : "s have"} not run yet and were left out.`, "info", 5000);
}

async function compareNodes(nodes) {
  const infos = await Promise.all(nodes.map((n) => api.post("fab/node", { path: state.path, key: n.key }).catch(() => null)));
  const ok = nodes.map((n, i) => ({ n, path: infos[i]?.checkpoint })).filter((x) => x.path);
  const missing = nodes.length - ok.length;
  if (ok.length < 2) {
    toast(`Comparing needs at least two wafers that have run${missing ? ` (${missing} of these have not)` : ""}.`, "error", 6000);
    return;
  }
  const labels = compareLabels(ok.map((x) => x.n));
  const cell = rowCell(state.tree, ok[0].n.row);
  dock.compare(ok.map((x, i) => ({ path: x.path, label: labels[i], color: SERIES[i % SERIES.length] })),
    `${ok.length} wafers after ${cell.index + 1}. ${cell.title}` + (missing ? ` (${missing} not run yet, left out)` : ""));
}

function compareSection(n) {
  const t = state.tree;
  const marked = t.nodes.filter((x) => state.marked.has(x.id));
  const sameRow = t.nodes.filter((x) => x.row === n.row);
  const labels = compareLabels(marked);
  return section("Compare wafers", [
    marked.length ? h("div", { class: "compare-pick" }, marked.map((x, i) => h("div", {},
      h("span", { class: "swatch-dot", style: { background: SERIES[i % SERIES.length] } }),
      h("span", {}, `${labels[i]} · cell ${x.row + 1}`),
      h("button", { class: "icon", title: "Leave out", onclick: () => { toggleMark(x.id); renderInspector(); } }, "✕")))) : null,
    buttons(
      button(state.marked.has(n.id) ? "Unpick this node" : "Pick this node", () => { toggleMark(n.id); renderInspector(); },
        { title: "Or Ctrl+click nodes in the wafer flow" }),
      marked.length >= 2 ? button(`Show ${marked.length} structures`, () => showNodes(marked), { primary: true,
        title: "Open all picked structures side-by-side in the docked Viewer" }) : null,
      marked.length >= 2 ? button(`Compare ${marked.length} (1D cut)`, () => compareNodes(marked), {
        title: "Cut every picked structure along the same line in the docked Viewer" }) : null,
      marked.length ? button("Clear", () => { state.marked.clear(); treeView.marked = state.marked; treeView.draw(); renderInspector(); }) : null),
    sameRow.length > 1 ? buttons(
      button(`Show all ${sameRow.length} structures`, () => showNodes(sameRow),
        { title: "Open every wafer at this cell side-by-side in the docked Viewer" }),
      button(`Compare all ${sameRow.length} (1D cut)`, () => compareNodes(sameRow),
        { title: "Cut every wafer at this cell along the same line" })) : null,
    note("Ctrl+click nodes to pick them. Show structures opens them side-by-side with colour-coded headers; Compare cuts them along the same line."),
  ]);
}

// ---- running wafers
async function startRun(mode, extra = {}) {
  if (!state.path) return;
  if (state.editing) { toast("Apply or cancel the cell you are editing first."); return; }
  if (deckDirty()) {
    if (!confirm("Wafers run the saved deck. Save the deck and run?")) return;
    if (!(await saveDeck())) return;
  }
  try {
    const r = await api.post("fab/run", { path: state.path, design: state.design, mode, ...extra });
    state.tree = r.tree;
    renderAll();
    const n = r.segments.length;
    toast(n ? `Running ${n} segment${n === 1 ? "" : "s"} (${r.tree.nodes.filter((x) => ["queued", "running"].includes(x.status)).length} nodes)` : r.tree.run.message);
    if (r.tree.run.active) watchRun();
  } catch (e) {
    toast(e.message, "error", 8000);
  }
}
$("run-all").addEventListener("click", () => startRun("all"));
async function openReport() {
  if (!state.path) return;
  const btn = $("build-report");
  if (btn) btn.disabled = true;
  // Open the tab synchronously inside the click gesture so popup blockers allow it
  const win = window.open("", "_blank");
  if (win) {
    win.document.open();
    win.document.write("<!doctype html><title>Building report…</title><body style='font-family:system-ui,sans-serif;padding:2rem;color:#444'>Building HTML report…</body>");
    win.document.close();
  }
  try {
    const r = await api.post("fab/report", { path: state.path, design: state.design, text: state.text });
    if (win && !win.closed) {
      win.document.open();
      win.document.write(r.html);
      win.document.close();
    } else {
      const name = basename(state.path).replace(/\.[^.]+$/, "");
      download(`${name}-report.html`, new Blob([r.html], { type: "text/html" }));
    }
    const warn = r.warnings?.length ? ` · ${r.warnings.length} note${r.warnings.length === 1 ? "" : "s"}` : "";
    toast(`Report built (${r.completed_nodes}/${r.total_nodes} nodes finished${warn}) · saved to runs/fab/report.html`, "info", 7000);
  } catch (e) {
    if (win && !win.closed) win.close();
    toast(e.message, "error", 8000);
  } finally {
    if (btn) btn.disabled = false;
  }
}
$("build-report").addEventListener("click", openReport);
$("clear-runs").addEventListener("click", async () => {
  if (!state.path) return;
  try {
    const s = await api.post("fab/runs-size", { path: state.path });
    if (!s.exists) { toast("This project has no wafer-fab results to clear."); return; }
    const mb = (s.bytes / 1048576).toFixed(s.bytes < 10485760 ? 1 : 0);
    if (!confirm(`Delete every wafer-fab result of this project: ${s.nodes} node${s.nodes === 1 ? "" : "s"} and their run folders, ${mb} MB?\n\n${s.folder}\n\n`
      + "Every wafer will run from the start next time. Decks, designs and layouts are kept.")) return;
    await api.post("fab/runs-clear", { path: state.path });
    state.nodeInfo = null;
    toast(`Cleared ${mb} MB of wafer-fab results`);
    preview();
  } catch (e) { toast(e.message, "error", 8000); }
});
$("stop-run").addEventListener("click", async () => {
  try { await api.post("fab/stop", { path: state.path }); toast("Stopping…"); } catch (e) { toast(e.message, "error"); }
});

let watching = null, watchedPath = null, watcher = 0;
function setRunning(on) {
  document.body.classList.toggle("running", on);
  $("stop-run").hidden = !on;
}
function watchRun() {
  setRunning(true);
  if (watching && watchedPath === state.path) return;
  clearTimeout(watching);                     // another deck's watcher
  const path = watchedPath = state.path;
  const mine = ++watcher;
  const tick = async () => {
    if (mine !== watcher) return;             // replaced by the watcher of the deck now shown
    if (state.path !== path) { watching = null; setRunning(false); return; }
    let r;
    try { r = await api.post("fab/status", { path }); } catch (e) { if (mine === watcher) watching = setTimeout(tick, 2000); return; }
    if (mine !== watcher || state.path !== path) { if (mine === watcher) { watching = null; setRunning(false); } return; }
    for (const n of state.tree.nodes) if (r.statuses[n.key]) { n.status = r.statuses[n.key]; if (n.status !== "pending") delete n.changed; }
    state.tree.run = r.run;
    treeView.draw();
    if (state.selectedNode) loadNodeInfo();
    if (r.run && r.run.active) {
      const segs = r.run.segments;
      status(`Running… ${Object.entries(segs).map(([k, v]) => `${v} ${k}`).join(", ")} segments`
        + (!segs.running && segs.waiting ? " · waiting for a free SUPREM-IV run: other decks are using them (⟳ running)" : ""));
      watching = setTimeout(tick, 1000);
      return;
    }
    watching = null;
    setRunning(false);
    toast(r.run?.message || "Finished.", r.run?.errors?.length ? "error" : "info", 6000);
    preview();                       // the cache's statuses, and anything the run changed
    if (state.view === "results") loadResults();
  };
  watching = setTimeout(tick, 500);
}

async function loadNodeInfo() {
  const node = state.tree?.nodes.find((n) => n.id === state.selectedNode);
  if (!node) return;
  try {
    const info = await api.post("fab/node", { path: state.path, key: node.key });
    if (state.selectedNode !== node.id) return;
    // polled every second during a run: an answer that says nothing new leaves the panel alone
    const seen = JSON.stringify([info, node.status, node.changed]);
    const same = seen === state.nodeSeen && state.nodeInfo?.key === info.key;
    state.nodeInfo = info;
    state.nodeSeen = seen;
    if (state.tab === "node" && !(same && $("inspector-body").querySelector(".log, .files"))) renderInspector();
  } catch (e) { /* the panel keeps what it has */ }
}

// a node's row: a cell of the deck, or the 2.5D assembly or electrical row after them
const rowCell = (t, row) => (row < t.flow.cells.length ? t.flow.cells[row] : row === t.assembly?.index ? t.assembly : t.electrical);

const viewerLink = (paths) => "/?" + paths.map((p) => "open=" + encodeURIComponent(p)).join("&");
const viewerItemsLink = (items, overlay = false) => "/?items=" + encodeURIComponent(JSON.stringify(items)) + (overlay ? "&overlay=1" : "");
const VIEWABLE = /\.(str|vtu|tif3d|dat|csv|tsv)$/i;

function nodePanel() {
  const t = state.tree;
  const n = t.nodes.find((x) => x.id === state.selectedNode);
  if (!n) return [h("div", { class: "empty" }, h("p", {}, "Click a node of the wafer flow to see its wafers."))];
  const cell = rowCell(t, n.row);
  const dims = t.dimensions.map((d) => d.key);
  const wafers = n.wafers.map((w) => t.wafers[w - 1]);
  const feeds = [...new Set(wafers.flatMap((w) => w.input_of || []))];
  return [
    section(`Wafers ${n.label}`, [
      n.kind === "assembly" ? note(`Joins the width cuts ${Object.keys(n.inputs || {}).join(", ")} to the base cut of ${n.device}: `
        + "the base cut's device mesh is extruded across the width, and each width cut carves its oxide and adds its doping where it applies "
        + "(Devices → " + n.device + " shows where).") : null,
      feeds.length && wafers.every((w) => w.input) ? note(`Width cut${wafers.length > 1 ? "s" : ""} of 2.5D wafer ${feeds.join(", ")}: `
        + "run so its assembly can join them; no tests of their own.") : null,
      kv([["Cell", `${cell.index + 1}. ${cell.title}`], ["Status", n.changed ? "changed since it ran" : n.status], ["Node key", h("code", {}, n.id)],
        ["Step", n.passthrough ? "nothing to simulate (pass-through)" : "simulated once for these wafers"]]),
      Object.keys(n.common).length ? kv(Object.entries(n.common).map(([k, v]) => [k, v])) : null,
      buttons(
        button("Run to this node", () => startRun("node", { key: n.key }), { title: "Run these wafers up to this cell" }),
        button("Prune these wafers", () => {
          for (const w of wafers) state.design.prune.push({ ...w.choice });
          state.selectedNode = null;
          state.tab = "doe";
          changed();
        }, { title: "Leave these wafers out of the DOE (Save design to keep it)" })),
    ]),
    resultSection(n),
    compareSection(n),
    dims.length ? section("Wafer choices", [table(["#", ...dims], wafers.map((w) => [w.number, ...dims.map((k) => w.choice[k])]))]) : null,
  ];
}

function nodeShortTag(n) {
  const parts = Object.entries(n.common || {})
    .filter(([k, v]) => k !== "device" && v !== undefined && v !== null)
    .map(([k, v]) => (k.startsWith("cell:") ? `${k.slice(5)}=${v}` : `${k}=${v}`));
  return `W${n.label}` + (parts.length ? ` (${parts.join(", ")})` : "");
}

// one Genius test of an electrical node: its status and scalar results
function testResult(test, n) {
  const pairs = (test.values || []).map((v) => [v.label, `${fmt(v.value, 4)} ${v.unit}`]);   // as in the results table
  const actions = [];
  const tag = n ? nodeShortTag(n) : "";
  if (test.report_path) {
    const lbl = tag ? `${tag} · ${test.prefix}` : `${test.prefix} curves`;
    actions.push(button("Curves", () => dock.openItems([{ path: test.report_path, label: lbl }], lbl, { replace: false, overlayCurves: true }),
      { small: true, title: "Open or overlay on the active I-V plot: " + test.report_path }));
  }
  if (test.vtu) {
    const lbl = tag ? `${tag} · ${test.prefix} (${basename(test.vtu)})` : `${test.prefix} (${basename(test.vtu)})`;
    const item = { path: test.vtu, label: lbl, color: n ? nodeColor(n) : undefined };
    actions.push(
      button("View .vtu", () => dock.openItems([item], lbl, { replace: false }), { small: true, title: "Open alongside any open structures: " + test.vtu }),
      h("a", { class: "icon-link", href: viewerItemsLink([item]), target: "_blank", title: "Open .vtu in a Viewer tab" }, "↗"));
  }
  return h("div", { class: "test-result" },
    h("div", {}, h("b", {}, test.prefix), ` · ${test.kind || ""} · `, h("span", { class: "status-" + (test.status === "Completed" ? "ok" : "error") }, test.status || "")),
    pairs.length ? kv(pairs) : null,
    test.note ? note(test.note) : null,
    actions.length ? buttons(...actions) : null);
}

function resultSection(n) {
  const info = state.nodeInfo && state.nodeInfo.key === n.key ? state.nodeInfo : null;
  const st = info?.status || n.status;
  const stale = n.changed && st === "pending";
  const parts = [h("div", {}, "Status: ", h("span", { class: "status-" + (stale ? "changed" : st) }, stale ? "changed since it ran" : st))];
  if (stale) {
    parts.push(note("These wafers ran this cell before, but the deck (this cell or one above it), its input files or the "
      + "SUPREM-IV settings have changed since. Run wafers, or Run to this node, to run it with the deck as it is now."),
    buttons(button("Show the result from before the change", async () => {
      try {
        const old = await api.post("fab/node", { path: state.path, key: n.previous });
        if (!old.checkpoint) throw new Error("The earlier result is no longer in the cache.");
        const cell = rowCell(state.tree, n.row);
        const label = nodeStructureLabel(n, cell, "(before change)");
        dock.openItems([{ path: old.checkpoint, label, color: nodeColor(n) }], label, { replace: false });
      } catch (e) { toast(e.message, "error"); }
    }, { title: "The structure this node had when it last ran (opens alongside any open structures)" })));
  }
  if (info?.error) parts.push(h("div", { class: "problems" }, info.error));
  if (info?.tests?.length) parts.push(...info.tests.map((t) => testResult(t, n)));
  if (info?.checkpoint) {
    const cell = rowCell(state.tree, n.row);
    const label = nodeStructureLabel(n, cell);
    const item = { path: info.checkpoint, label, color: nodeColor(n) };
    const marked = state.tree.nodes.filter((x) => state.marked.has(x.id));
    const showMarked = marked.length >= 2 && state.marked.has(n.id);
    parts.push(buttons(
      button(showMarked ? `Show ${marked.length} structures` : "Show the structure",
        () => (showMarked ? showNodes(marked) : dock.openItems([item], label, { replace: false })),
        { primary: true, title: showMarked
          ? "Open all picked structures side-by-side in the docked Viewer"
          : "Open in the docked Viewer alongside any already-open structures: " + info.checkpoint }),
      h("a", { class: "icon-link", href: viewerItemsLink([item]), target: "_blank", title: "In a Viewer tab" }, "↗")));
  } else if (st === "pending" && !stale) {
    parts.push(note("Not run yet. Run wafers, or Run to this node."));
  }
  if (info?.files?.length) {
    const tag = nodeShortTag(n);
    parts.push(h("div", { class: "note" }, "Files of the run that produced it:"),
      h("div", { class: "files" }, info.files.map((f) => {
        const isCurve = /\.(dat|csv|tsv|tab|txt)$/i.test(f.name);
        const name = f.label || f.name;          // a curve by its bias, not by the number in its file name
        const lbl = `${tag} · ${name}`;
        const item = { path: f.path, label: lbl, color: nodeColor(n) };
        return VIEWABLE.test(f.name)
          ? h("a", { href: viewerItemsLink([item], isCurve), target: "_blank", title: f.path + (isCurve ? "\n(Overlays on active I-V plot; Ctrl+click for Viewer tab)" : "\n(Ctrl+click: in a Viewer tab)"),
            onclick: (e) => { if (e.ctrlKey || e.metaKey || e.shiftKey || e.button) return; e.preventDefault(); dock.openItems([item], lbl, { replace: false, overlayCurves: isCurve }); } }, name)
          : h("span", { class: "muted", title: f.path }, f.name);
      })));
  }
  if (info?.log_tail) parts.push(h("div", { class: "note" }, "Log (end):"), h("pre", { class: "log" }, info.log_tail));
  return section("Result", parts);
}

let inspectorShown = null;     // the panel on screen: deck, tab and node
function renderInspector() {
  const body = $("inspector-body");
  if (!state.tree) {
    body.replaceChildren(h("div", { class: "empty" }, h("p", {}, "Open a process deck, or start from one:"),
      buttons(button("Examples…", () => $("examples").click(), { title: "Copy a shipped example project into your projects folder" }),
        button("New project…", () => $("new-project").click()))));
    return;
  }
  const tabs = h("div", { class: "insp-tabs" },
    h("button", { class: state.tab === "doe" ? "on" : "", onclick: () => { state.tab = "doe"; renderInspector(); } }, "DOE"),
    h("button", { class: state.tab === "node" ? "on" : "", onclick: () => { state.tab = "node"; renderInspector(); } }, "Node"));
  // the same panel drawn again (a run refreshes it) stays where it was scrolled to; a log opens at
  // its end and follows it until it is scrolled up
  const shown = `${state.path}|${state.tab}|${state.tab === "node" ? state.selectedNode : ""}`;
  const again = shown === inspectorShown;
  inspectorShown = shown;
  const pane = $("inspector"), top = pane.scrollTop, old = again ? body.querySelector(".log") : null;
  const logTop = old && old.scrollTop + old.clientHeight < old.scrollHeight - 8 ? old.scrollTop : null;
  body.replaceChildren(tabs, ...(state.tab === "doe" ? doePanel() : nodePanel()).filter(Boolean));
  pane.scrollTop = again ? top : 0;
  const log = body.querySelector(".log");
  if (log) log.scrollTop = logTop ?? log.scrollHeight;
}

window.addEventListener("beforeunload", (e) => { if (unsavedWork().length) { e.preventDefault(); e.returnValue = ""; } });

// ---- start
renderInspector();
const initial = new URL(location.href).searchParams.get("deck") || localStorage.getItem("fab.deck");
let allRuns = null;   // set below; loadDecks reads it only after its fetch
loadDecks().then(() => { if (initial) openDeck(initial); else status("Choose a process deck."); });
allRuns = watchAllRuns({
  badge: $("runs-badge"),
  select: $("deck-select"),
  currentPath: () => state.path,
  openDeck,
  onSettings: ({ geniusCores, slots, slots3d }) => {
    Object.assign(state, { geniusCores, slots, slots3d });
    if (state.tab === "doe") renderInspector();
  },
});
