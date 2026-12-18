// Open TCAD Wafer Fab: the process deck as cells (left) and the DOE wafer flow (right), row by row.
// The flow says what can vary ({{factor=default}} values, cell variants); the DOE panel chooses the
// levels, variants, devices and pruned wafers, saved beside the deck as <deck>.fab.json.

import { h, toast, debounce, basename } from "../util.js";
import * as api from "../api.js";
import { section, row, toggle, button, buttons, note, kv, table } from "../ui.js";
import { renderRecipe, addMenu } from "./recipe.js";
import { TreeView } from "./tree.js";
import { openWizard } from "./wizard.js";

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
  tab: "doe",
  text: "",            // the deck as the page has it (saved: savedText, whose sha256 is base)
  savedText: "",
  base: null,
  editing: null,       // id of the cell whose cards are in the editor
  view: "cells",       // or "deck": the whole file in one editor
};
const deckDirty = () => state.path && state.text !== state.savedText;
let cellEditor = null, editorHost = null, deckEditor = null, vocabulary = null;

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
}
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
  onSelect: (node) => {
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
  status(`${rows} cells · ${wafers} wafers · ${t.nodes.length} nodes, ${runs} to simulate`
    + (wafers ? ` (${wafers * rows} wafer-steps without sharing)` : "")
    + ` · ${done} done` + (failed ? `, ${failed} failed` : "")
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
async function loadDecks() {
  const sel = $("deck-select");
  try {
    const r = await api.get("fab/decks");
    sel.replaceChildren(h("option", { value: "" }, r.decks.length ? "Choose a process deck…" : "No decks in your projects folder"),
      ...r.decks.map((d) => h("option", { value: d.path }, d.name)));
  } catch (e) {
    sel.replaceChildren(h("option", { value: "" }, "Decks unavailable"));
  }
  if (state.path) ensureOption(state.path);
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

function unsavedWork() {
  const parts = [];
  if (deckDirty()) parts.push("the deck");
  if (state.editing && cellEditor && cellEditor.text() !== cellBody(state.editing)) parts.push("the cell being edited");
  if (dirty()) parts.push("the DOE design");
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
    renderAll();
    if (r.tree.run?.active) watchRun();
  } catch (e) {
    toast(e.message, "error", 7000);
    status(e.message);
  }
}

// ---- design editing: a live preview of the tree, saved on request
const dirty = () => state.design && JSON.stringify(state.design) !== state.saved;
const preview = debounce(async () => {
  try {
    const t = await api.post("fab/tree", { path: state.path, design: state.design, ...(deckDirty() ? { text: state.text } : {}) });
    state.tree = t;
    if (state.selectedNode && !t.nodes.some((n) => n.id === state.selectedNode)) state.selectedNode = null;
    treeView.selected = state.selectedNode;
    renderAll();
  } catch (e) {
    toast(e.message, "error", 6000);
  }
}, 250);
function changed() { preview(); status("Updating the wafer flow…"); }

async function saveDesign() {
  try {
    const t = await api.post("fab/design-save", { path: state.path, design: state.design });
    state.tree = t;
    state.saved = JSON.stringify(state.design);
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
    out.push(section("Devices (mask sets)", [
      t.devices.length ? h("div", { class: "chips" }, t.devices.map((name) => toggle(name, chosen.has(name), (v) => {
        const cur = new Set(d.devices.length ? d.devices : (t.design.devices || []));
        v ? cur.add(name) : cur.delete(name);
        d.devices = t.devices.filter((x) => cur.has(x));
        changed();
      }))) : note("No devices: add them to layout/devices.json with the Tk workbench's Devices dialog."),
      note("Each device is a GDS cell and cut. Devices share nodes for as long as their decks render the same."),
    ]));
  }
  const factors = Object.entries(t.flow.factors);
  out.push(section("Factors", factors.length
    ? factors.map(([name, def]) => row(name, levelsInput(name, def)))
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
    ...variantCells.map((c) => h("div", {}, h("div", { class: "note" }, `${c.index + 1}. ${c.title}`), choiceChips(c))),
    variantCells.length ? null : note("No cell has variants. Variants are written in the flow (#%% variant name=...)."),
    skipSel,
  ]));
  out.push(section(`Pruned wafers (${d.prune.length})`, d.prune.length
    ? d.prune.map((p, i) => h("div", { class: "prune-item" }, h("code", { title: JSON.stringify(p) }, Object.entries(p).map(([k, v]) => `${k}=${v}`).join("  ")),
      h("button", { class: "icon", title: "Put these wafers back", onclick: () => { d.prune.splice(i, 1); changed(); } }, "✕")))
    : [note("Select a node in the wafer flow and click Prune to leave its wafers out.")]));
  const workers = h("input", { type: "number", min: 1, max: 64, step: 1, class: "num", style: { width: "70px" },
    title: "How many SUPREM-IV runs go at once (at most your CPU cores)" });
  workers.value = d.workers;
  workers.addEventListener("change", () => {
    const n = Math.round(Number(workers.value));
    d.workers = Number.isFinite(n) ? Math.min(64, Math.max(1, n)) : 2;
    workers.value = d.workers;
    changed();
  });
  out.push(section("Design", [
    row("Workers", workers),
    note(`Saved beside the deck as ${basename(t.design_file || "")}. The deck file is not changed.`),
    buttons(button("Save design", saveDesign, { primary: true }),
      button("Revert", () => { state.design = JSON.parse(state.saved); changed(); }, { title: "Back to the saved design" })),
  ]));
  return out;
}

// ---- editing the deck: cell operations on the page's text (fab/edit), saved on request (fab/save)
const STRUCTURAL = new Set(["insert", "move", "off", "on", "rename"]);
const cellOf = (id) => state.tree?.flow.cells.find((c) => c.id === id);
const cellBody = (id) => cellOf(id)?.body ?? "";

async function applyEdit(op, args) {
  const flow = state.tree.flow;
  if (STRUCTURAL.has(op) && !flow.explicit && !confirm("This deck has no cell markers yet. Moving, adding, renaming or "
      + "turning off cells writes a `#%% cell id=… title=…` comment line before every cell, so the cells stay as they are. "
      + "The deck runs the same. Continue?")) return null;
  try {
    const r = await api.post("fab/edit", { path: state.path, text: state.text, op, args, design: state.design });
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
    openWizard({ op, deckText: state.text, askTitle: true, insertLabel: "Add cell",
      onInsert: (text, title) => applyEdit("insert", { at, title, body: text + "\n" }) });
  },
};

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
  try {
    const r = await api.post("fab/save", { path: state.path, text: state.text, base: state.base, design: state.design });
    state.base = r.base;
    state.savedText = state.text;
    state.tree = r.tree;
    toast("Saved " + basename(state.path));
    renderAll();
    return true;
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
  if (view === "deck" && state.editing && !closeCellEditor(true)) return;
  state.view = view;
  document.body.classList.toggle("deck-mode", view === "deck");
  for (const b of document.querySelectorAll("#view-switch button")) b.classList.toggle("on", b.dataset.view === view);
  if (view === "deck") {
    const { createEditor } = await editorLib();
    if (!deckEditor) {
      $("deck-bar").replaceChildren(wizardButton(() => deckEditor),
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
$("stop-run").addEventListener("click", async () => {
  try { await api.post("fab/stop", { path: state.path }); toast("Stopping…"); } catch (e) { toast(e.message, "error"); }
});

let watching = null;
function setRunning(on) {
  document.body.classList.toggle("running", on);
  $("stop-run").hidden = !on;
}
function watchRun() {
  setRunning(true);
  if (watching) return;
  const path = state.path;
  const tick = async () => {
    if (state.path !== path) { watching = null; setRunning(false); return; }
    let r;
    try { r = await api.post("fab/status", { path }); } catch (e) { watching = setTimeout(tick, 2000); return; }
    for (const n of state.tree.nodes) if (r.statuses[n.key]) n.status = r.statuses[n.key];
    state.tree.run = r.run;
    treeView.draw();
    if (state.selectedNode) loadNodeInfo();
    if (r.run && r.run.active) {
      status(`Running… ${Object.entries(r.run.segments).map(([k, v]) => `${v} ${k}`).join(", ")} segments`);
      watching = setTimeout(tick, 1000);
      return;
    }
    watching = null;
    setRunning(false);
    toast(r.run?.message || "Finished.", r.run?.errors?.length ? "error" : "info", 6000);
    preview();                       // the cache's statuses, and anything the run changed
  };
  watching = setTimeout(tick, 500);
}

async function loadNodeInfo() {
  const node = state.tree?.nodes.find((n) => n.id === state.selectedNode);
  if (!node) return;
  try {
    const info = await api.post("fab/node", { path: state.path, key: node.key });
    if (state.selectedNode !== node.id) return;
    state.nodeInfo = info;
    if (state.tab === "node") renderInspector();
  } catch (e) { /* the panel keeps what it has */ }
}

const viewerLink = (paths) => "/?" + paths.map((p) => "open=" + encodeURIComponent(p)).join("&");
const VIEWABLE = /\.(str|vtu|tif3d|dat|csv|tsv)$/i;

function nodePanel() {
  const t = state.tree;
  const n = t.nodes.find((x) => x.id === state.selectedNode);
  if (!n) return [h("div", { class: "empty" }, h("p", {}, "Click a node of the wafer flow to see its wafers."))];
  const cell = t.flow.cells[n.row];
  const dims = t.dimensions.map((d) => d.key);
  const wafers = n.wafers.map((w) => t.wafers[w - 1]);
  return [
    section(`Wafers ${n.label}`, [
      kv([["Cell", `${cell.index + 1}. ${cell.title}`], ["Status", n.status], ["Node key", h("code", {}, n.id)],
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
    dims.length ? section("Wafer choices", [table(["#", ...dims], wafers.map((w) => [w.number, ...dims.map((k) => w.choice[k])]))]) : null,
  ];
}

function resultSection(n) {
  const info = state.nodeInfo && state.nodeInfo.key === n.key ? state.nodeInfo : null;
  const st = info?.status || n.status;
  const parts = [h("div", {}, "Status: ", h("span", { class: "status-" + st }, st))];
  if (info?.error) parts.push(h("div", { class: "problems" }, info.error));
  if (info?.checkpoint) {
    parts.push(h("a", { class: "open-link", href: viewerLink([info.checkpoint]), target: "_blank", title: info.checkpoint },
      "Open the structure after this cell in the Viewer ↗"));
  } else if (st === "pending") {
    parts.push(note("Not run yet. Run wafers, or Run to this node."));
  }
  if (info?.files?.length) {
    parts.push(h("div", { class: "note" }, "Files of the run that produced it:"),
      h("div", { class: "files" }, info.files.map((f) => VIEWABLE.test(f.name)
        ? h("a", { href: viewerLink([f.path]), target: "_blank", title: f.path }, f.name)
        : h("span", { class: "muted", title: f.path }, f.name))));
  }
  if (info?.log_tail) parts.push(h("div", { class: "note" }, "Log (end):"), h("pre", { class: "log" }, info.log_tail));
  return section("Result", parts);
}

function renderInspector() {
  const body = $("inspector-body");
  if (!state.tree) { body.replaceChildren(h("div", { class: "empty" }, h("p", {}, "Open a process deck."))); return; }
  const tabs = h("div", { class: "insp-tabs" },
    h("button", { class: state.tab === "doe" ? "on" : "", onclick: () => { state.tab = "doe"; renderInspector(); } }, "DOE"),
    h("button", { class: state.tab === "node" ? "on" : "", onclick: () => { state.tab = "node"; renderInspector(); } }, "Node"));
  body.replaceChildren(tabs, ...(state.tab === "doe" ? doePanel() : nodePanel()));
}

window.addEventListener("beforeunload", (e) => { if (unsavedWork().length) { e.preventDefault(); e.returnValue = ""; } });

// ---- start
renderInspector();
const initial = new URL(location.href).searchParams.get("deck") || localStorage.getItem("fab.deck");
loadDecks().then(() => { if (initial) openDeck(initial); else status("Choose a process deck."); });
