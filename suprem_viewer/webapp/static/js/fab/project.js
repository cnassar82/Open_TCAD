// New project and Devices dialogs of the Wafer Fab page. The server does the work
// (new_project, device_specs): fab/project-new, fab/devices*, fab/device-*.

import { h, debounce, toast, basename } from "../util.js";
import * as api from "../api.js";
import { pickFile } from "../files.js";

export function modal(title, boxClass) {
  const body = h("div", { class: "pj-body" });
  const foot = h("div", { class: "modal-foot" });
  const overlay = h("div", { class: "modal wz" });
  let onClose = () => true;
  const close = () => { if (!onClose()) return; overlay.remove(); document.removeEventListener("keydown", onKey, true); };
  const topmost = () => [...document.querySelectorAll(".modal")].pop() === overlay;   // not under a file picker
  const onKey = (e) => { if (e.key === "Escape" && !e.defaultPrevented && topmost()) { e.stopPropagation(); close(); } };
  overlay.append(h("div", { class: "modal-box " + boxClass },
    h("div", { class: "modal-head" }, h("b", {}, title), h("button", { class: "icon", title: "Close (Esc)", onclick: close }, "✕")),
    body, foot));
  document.body.append(overlay);
  document.addEventListener("keydown", onKey, true);
  return { body, foot, close, setOnClose: (f) => { onClose = f; }, forceClose: () => { onClose = () => true; close(); } };
}

const GDS = (e) => e.type === "dir" || /\.(gds|gds2|gdsii)$/i.test(e.name);

/** New project: a folder in the projects folder (or another one), optionally from a GDS layout. */
export function openNewProject({ projectsDir, onCreated }) {
  const m = modal("New project", "pj-small");
  const name = h("input", { type: "text", placeholder: "e.g. my_cmos", spellcheck: "false" });
  const where = h("input", { type: "text", value: projectsDir || "", spellcheck: "false" });
  const gds = h("input", { type: "text", placeholder: "none: a plain process deck", spellcheck: "false" });
  const err = h("div", { class: "wz-notice err" });
  const browse = h("button", {}, "Browse…");
  browse.addEventListener("click", async () => {
    const path = await pickFile({ title: "GDS layout", start: gds.value || where.value, filter: GDS });
    if (!path) return;
    gds.value = path;
    if (!name.value.trim()) name.value = basename(path).replace(/\.[^.]+$/, "").replace(/[^A-Za-z0-9_.-]/g, "_");
  });
  const create = h("button", { class: "primary" }, "Create");
  const go = async () => {
    if (!name.value.trim()) { err.textContent = "Enter a project name."; name.focus(); return; }
    create.disabled = true;
    try {
      const r = await api.post("fab/project-new", { name: name.value.trim(), location: where.value.trim(), gds: gds.value.trim() });
      m.forceClose();
      onCreated(r);
    } catch (e) {
      err.textContent = e.message;
    } finally {
      create.disabled = false;
    }
  };
  create.addEventListener("click", go);
  name.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
  m.body.append(
    h("p", { class: "muted pj-intro" }, "Creates <name>/process.in and <name>/genius/. With a GDS layout it also copies the GDS "
      + "(and its .lyp) to <name>/layout/, writes layout/devices.json, and starts the deck with a mask card for every layer drawn in the GDS."),
    h("div", { class: "pj-form" },
      h("label", {}, "Project name"), name, h("span"),
      h("label", {}, "Create in"), where, h("span"),
      h("label", {}, "GDS layout (optional)"), gds, browse),
    err);
  m.foot.append(h("button", { onclick: () => m.close() }, "Cancel"), create);
  name.focus();
}

/** Examples: copy a shipped example into the projects folder (once) and
 * open it; or open the copy already there, or make a new copy beside it. */
export async function openExamples({ onOpen }) {
  let r;
  try { r = await api.get("fab/examples"); } catch (e) { toast(e.message, "error", 7000); return; }
  const m = modal("Example projects", "pj-small");
  const go = async (name, fresh) => {
    try {
      const out = await api.post("fab/example-open", { name, fresh });
      m.forceClose();
      onOpen(out);
    } catch (e) { toast(e.message, "error", 7000); }
  };
  const renderRow = (ex) => {
    const meta = [ex.name];
    if (!ex.supported && ex.reason) meta.push(ex.reason);
    if (ex.copy) meta.push(`your copy: ${ex.copy}`);
    return h("div", { class: ex.supported === false ? "ex-row unsupported" : "ex-row" },
      h("div", { class: "ex-text" },
        h("div", { class: "ex-title-line" },
          h("b", {}, ex.title),
          ex.supported === false ? h("span", { class: "ex-badge unsupported" }, "Unsupported") : null),
        h("span", { class: "muted small" }, meta.join(" · "))),
      ex.copy
        ? h("div", { class: "ex-btns" },
          h("button", { class: "primary", onclick: () => go(ex.name, false) }, "Open my copy"),
          h("button", { title: `Copy the shipped example again, as ${ex.name}_2 (or the next free name)`, onclick: () => go(ex.name, true) }, "New copy"))
        : h("div", { class: "ex-btns" }, h("button", { class: ex.supported === false ? "" : "primary", onclick: () => go(ex.name, false) }, "Copy and open")));
  };
  const supported = r.examples.filter((ex) => ex.supported !== false);
  const unsupported = r.examples.filter((ex) => ex.supported === false);
  const list = h("div", { class: "ex-list" });
  if (!r.examples.length) {
    list.append(h("p", { class: "muted pad" }, "No example projects are installed."));
  } else {
    if (supported.length) {
      list.append(
        h("div", { class: "ex-sec" },
          h("span", { class: "ex-sec-title" }, "Supported"),
          h("span", { class: "muted small" }, "Verified before release against reference data")),
        ...supported.map(renderRow));
    }
    if (unsupported.length) {
      list.append(
        h("div", { class: "ex-sec ex-sec-unsup" },
          h("span", { class: "ex-sec-title" }, "Unsupported"),
          h("span", { class: "muted small" }, "2.5D/3D experimental flows or decks without measured electrical data — not checked before release")),
        ...unsupported.map(renderRow));
    }
  }
  m.body.append(
    h("p", { class: "muted pj-intro" }, `An example is copied into your projects folder (${r.projects}) the first time you open it, `
      + "and you work on that copy. Each runs its device layouts: turn them on and off under Devices in the DOE panel."),
    list);
  m.foot.append(h("button", { onclick: () => m.close() }, "Close"));
}

// ---- Clean up: delete stale results, all results, or a whole project

const size = (bytes) => (bytes < 1048576 ? `${Math.ceil(bytes / 1024)} KB` : bytes < 1073741824 ? `${(bytes / 1048576).toFixed(bytes < 10485760 ? 1 : 0)} MB`
  : `${(bytes / 1073741824).toFixed(1)} GB`);
const count = (n, what) => `${n} ${what}${n === 1 ? "" : "s"}`;

/** The projects of the projects folder with what they take on disk. onCleaned(folder) and onDeleted(folder)
 *  tell the page that a project's results, or the project, are gone. `path`: the deck the page shows. */
export async function openCleanup({ path, onCleaned, onDeleted }) {
  const m = modal("Clean up", "pj-clean");
  const list = h("div", { class: "ex-list" }, h("p", { class: "muted pad" }, "Reading your projects…"));
  m.body.append(h("p", { class: "muted pj-intro" }, "Stale runs are results that no longer match the deck, its settings or the programs. What you delete here is gone for good."), list);
  m.foot.append(h("button", { onclick: () => m.close() }, "Close"));
  let decks;
  try { decks = (await api.get("fab/decks")).decks; } catch (e) { list.replaceChildren(h("p", { class: "pad" }, `Your projects cannot be listed: ${e.message}`)); return; }
  const folder = (p) => p.replace(/[\\/][^\\/]*$/, "");
  const projects = new Map(decks.map((d) => [folder(d.path), { name: basename(folder(d.path)), deck: d.path }]));
  const shown = path ? folder(path) : null;
  if (shown && !projects.has(shown)) projects.set(shown, { name: basename(shown), deck: path, elsewhere: true });
  const order = [...projects.keys()].sort((a, b) => (b === shown) - (a === shown));      // the open one first

  const act = async (row, work, done) => {
    row.querySelectorAll("button, input").forEach((b) => { b.disabled = true; });
    try { done(await work()); } catch (e) { toast(e.message, "error", 9000); }
    if (row.isConnected) await fill(row);
  };

  async function fill(row) {
    const dir = row.dataset.folder, p = projects.get(dir);
    const head = (...text) => h("div", { class: "ex-text" }, h("b", {}, p.name, dir === shown ? h("span", { class: "muted" }, " (open)") : null),
      ...text.map((t) => h("span", { class: "muted small" }, t)));
    const all = (nodes, bytes) => h("button", { disabled: !nodes, title: "Delete every result: all wafers run from the start next time. Decks, designs and layouts are kept.",
      onclick: () => confirm(`Delete all ${count(nodes, "result")} of ${p.name} (${size(bytes)})?\n\nEvery wafer will run from the start next time. Decks, designs and layouts are kept.`)
        && act(row, () => api.post("fab/runs-clear", { path: p.deck }), () => { toast(`Deleted all results of ${p.name}`); onCleaned(dir); }) }, "Delete all runs");
    let u;
    try {
      u = p.elsewhere ? await api.post("fab/runs-size", { path: p.deck }) : await api.post("fab/project-usage", { project: p.name });
    } catch (e) { row.replaceChildren(head(e.message)); return; }
    if (p.elsewhere) {
      row.replaceChildren(head(`${size(u.bytes)}, ${count(u.nodes, "result")} · outside your projects folder: delete the project with your file manager`),
        h("div", { class: "ex-btns" }, all(u.nodes, u.bytes)));
      return;
    }
    const left = u.stale_paths || 0;       // stale nodes, and run folders no node needs any more
    const what = u.stale ? count(u.stale, "stale result") : "leftovers of stopped or repeated runs";
    const remove = h("button", { class: "danger", title: "Delete the project with its decks, layouts and results", onclick: () => ask() }, "Delete project…");
    const ask = () => {
      const input = h("input", { type: "text", placeholder: p.name, spellcheck: "false", "aria-label": "Name of the project" });
      const go = h("button", { class: "danger", disabled: true, onclick: () => act(row,
        () => api.post("fab/project-delete", { project: p.name, confirm: input.value.trim() }),
        (r) => { toast(`Deleted ${r.project} (${size(r.bytes)})`); row.remove(); onDeleted(dir); }) }, "Delete for good");
      input.addEventListener("input", () => { go.disabled = input.value.trim() !== p.name; });
      input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !go.disabled) go.click(); });
      row.replaceChildren(h("div", { class: "pj-warn", role: "alert" },
        h("b", {}, `⚠ Delete the project ${p.name} for good?`),
        h("span", {}, `This deletes the folder ${dir} with everything in it: ${count(u.files, "file")} (decks, layouts, notes, anything else you put there) `
          + `and ${u.nodes ? `all ${count(u.nodes, "result")}` : "its results"}, ${size(u.bytes)} in total.`),
        h("span", {}, h("b", {}, "This cannot be undone."), dir === shown ? " It is the project you have open; unsaved changes are lost too." : ""),
        h("div", { class: "ex-btns" }, h("label", {}, `Type ${p.name} to confirm:`), input, go, h("button", { onclick: () => fill(row) }, "Cancel"))));
      input.focus();
    };
    row.replaceChildren(
      head(`${size(u.bytes)}, of which run results ${size(u.runs_bytes)} · ${count(u.nodes, "result")}`
        + (u.stale === null ? "" : left ? ` · ${what}: ${size(u.stale_bytes)}` : u.nodes ? ", none stale" : ""), u.stale === null ? u.why : null),
      h("div", { class: "ex-btns" },
        h("button", { disabled: !left, title: "Delete results that no longer match the deck, its settings or the programs. Results of wafers that are only switched off stay.",
          onclick: () => confirm(`Delete ${what} of ${p.name} (${size(u.stale_bytes)})?\n\n`
            + (u.stale === u.nodes && u.nodes ? "These are all its results: the deck, its settings or the programs changed since they ran." : "They no longer match the deck, its settings or the programs. The other results stay."))
            && act(row, () => api.post("fab/runs-clean", { project: p.name }), (r) => { toast(`Deleted ${size(r.bytes)} of stale runs of ${p.name}`); onCleaned(dir); }) }, "Delete stale runs"),
        all(u.nodes, u.runs_bytes), remove));
  }

  const rows = order.map((dir) => h("div", { class: "ex-row", "data-folder": dir }, h("div", { class: "ex-text" }, h("b", {}, projects.get(dir).name), h("span", { class: "muted small" }, "Reading…"))));
  list.replaceChildren(...(rows.length ? rows : [h("p", { class: "muted pad" }, "There are no projects yet.")]));
  for (const row of rows) if (row.isConnected) await fill(row);     // one after another: a big project takes a moment
}

// ---- Devices: a GDS cell and a straight cut per device (layout/devices.json)

const MASK_COLOURS = ["#38bdf8", "#f59e0b", "#a78bfa", "#4ade80", "#f87171", "#2dd4bf", "#f472b6", "#a3e635", "#fb923c", "#94a3b8"];
// a device is a 1D point (vertical column: SUPREM-IV), a 2D cut (a line across the cell: SUPREM-IV),
// 2.5D (a 2D base cut extruded into 3D, optionally shaped by width cuts across it: fab_25d), or
// a 3D window (a rectangle: process3d)
const JOIN_FIELDS = [["name", "Device name"], ["type", "Device type"], ["kind", "Simulated as"], ["base", "Base cut (along the channel)"],
  ["cuts", "Width cuts (optional, across it)"], ["cell", "GDS cell"], ["gate_length_um", "Gate length (µm)"], ["width_um", "Width (µm)"], ["description", "Description"]];
const FIELDS = [["name", "Device name"], ["type", "Device type"], ["kind", "Simulated as"], ["cell", "GDS cell"],
  ["x0", { point: "Point X (µm)", cut: "Cut start X (µm)", window: "Window corner X (µm)" }],
  ["y0", { point: "Point Y (µm)", cut: "Cut start Y (µm)", window: "Window corner Y (µm)" }],
  ["x1", { cut: "Cut end X (µm)", window: "Opposite corner X (µm)" }],
  ["y1", { cut: "Cut end Y (µm)", window: "Opposite corner Y (µm)" }],
  ["origin", { cut: "Deck X at cut start (µm)" }],
  ["gate_length_um", "Gate length (µm)"], ["width_um", "Width (µm)"], ["description", "Description"]];

function formValues(name, spec) {
  spec = spec || {};
  const meta = {
    type: spec.type || "",
    gate_length_um: spec.gate_length_um ?? "",
    width_um: spec.width_um ?? "",
  };
  if (joined(spec)) {
    return { name: name || "", ...meta, kind: "join", cell: spec.cell || "", base: spec.join.base || "", cuts: [...(spec.join.cuts || [])],
      description: spec.description || "", x0: 0, y0: 0, x1: 1, y1: 0, origin: 0 };
  }
  if (point1d(spec)) {
    const pt = spec.point || [0, 0];
    return { name: name || "", ...meta, kind: "point", cell: spec.cell || "", x0: pt[0], y0: pt[1], x1: pt[0], y1: pt[1],
      origin: spec.origin ?? 0, description: spec.description || "" };
  }
  const kind = window3d(spec) ? "window" : "cut";
  const cut = (kind === "window" ? spec.window : spec.cut) || [[0, 0], [1, 0]];
  return { name: name || "", ...meta, kind, cell: spec.cell || "", x0: cut[0][0], y0: cut[0][1], x1: cut[1][0], y1: cut[1][1],
    origin: spec.origin ?? 0, description: spec.description || "" };
}

const point1d = (spec) => spec && !spec.cut && !spec.window && !spec.join && !!spec.point;
const window3d = (spec) => spec && !spec.cut && !!spec.window;
const joined = (spec) => spec && !spec.cut && !spec.window && !!spec.join;
const cut2d = (spec) => spec && !!spec.cut;

/** Devices of a mask deck. onSaved(answer) gets the server's answer (with the deck's new tree). */
export async function openDevices({ path, design, deckDirty, onSaved }) {
  let info;
  try { info = await api.post("fab/devices", { path }); } catch (e) { toast(e.message, "error", 7000); return; }
  const m = modal("Device layouts", "pj-large");
  const st = { data: null, saved: null, sel: null, values: null, picture: null, pictureCell: null };
  const dirty = () => st.data && JSON.stringify(st.data) !== st.saved;
  m.setOnClose(() => !dirty() || confirm("Close without saving the devices file?"));

  const list = h("div", { class: "dv-list" });
  const form = h("div", { class: "dv-form" });
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.classList.add("dv-pic");
  const openings = h("pre", { class: "wz-preview dv-open" });
  const notice = h("div", { class: "wz-notice" });
  const head = h("div", { class: "dv-head" });
  const saveBtn = h("button", { class: "primary" }, "Save devices file");

  const setInfo = (r) => {
    info = r;
    st.data = r.data ? JSON.parse(JSON.stringify(r.data)) : null;
    st.saved = r.data ? JSON.stringify(r.data) : null;
  };
  setInfo(info);

  function openLayersEditor() {
    if (deckDirty?.()) { toast("The deck has unsaved changes. Save the deck first: the mask layers are written to its file.", "error", 7000); return; }
    if (dirty()) { toast("The devices have unsaved changes. Save the devices file first: saving the layers reads it again.", "error", 7000); return; }
    const lm = modal("Mask layers (process.in)", "pj-small");
    const rows = (info.mask_rows || []).map((r) => ({ was: r.name, name: r.name || "", gds: r.gds || "", edge_spac: r.edge_spac || "" }));
    const tbody = h("tbody");
    const err = h("div", { class: "wz-notice err" });
    const chips = h("div", { class: "muted small", style: { marginTop: "6px" } });

    const renderRows = () => {
      tbody.replaceChildren(...rows.map((r, idx) => {
        const mk = (key, placeholder, width) => {
          const inp = h("input", { type: "text", value: r[key], placeholder, spellcheck: "false", style: { width } });
          inp.addEventListener("input", () => { r[key] = inp.value; renderChips(); });
          return inp;
        };
        return h("tr", {},
          h("td", {}, mk("name", "e.g. POLY", "110px")),
          h("td", {}, mk("gds", "e.g. 4/0", "75px")),
          h("td", {}, mk("edge_spac", "optional µm", "85px")),
          h("td", {}, h("button", { class: "icon", title: "Remove layer", onclick: () => { rows.splice(idx, 1); renderRows(); } }, "✕")));
      }));
      renderChips();
    };

    const renderChips = () => {
      const used = new Set(rows.map((r) => r.gds.trim()));
      const unmapped = (info.gds_layers || []).filter((g) => !used.has(g));
      if (!unmapped.length) { chips.replaceChildren(); return; }
      chips.replaceChildren("Unmapped GDS layers: ", ...unmapped.map((g) =>
        h("button", {
          class: "small", style: { marginRight: "4px", marginTop: "4px" },
          title: `Add GDS layer ${g}`,
          onclick: () => {
            const [l, dt] = g.split("/");
            rows.push({ name: dt === "0" ? `L${l}` : `L${l}_${dt}`, gds: g, edge_spac: "" });
            renderRows();
          },
        }, `+ ${g}`)));
    };

    const saveLayers = h("button", { class: "primary", onclick: async () => {
      saveLayers.disabled = true;
      err.textContent = "";
      try {
        const r = await api.post("fab/layers-save", { path, layers: rows, deck_base: info.deck_base, design });
        setInfo(r);
        st.pictureCell = null;     // redraw GDS cell with updated layers
        renderAll();
        check();
        onSaved?.(r);
        lm.forceClose();
        toast("Saved mask layers in process.in");
      } catch (e) {
        err.textContent = e.message;
      } finally {
        saveLayers.disabled = false;
      }
    } }, "Save layers");

    lm.body.append(
      h("p", { class: "muted pj-intro" }, "Maps GDS layer/datatype pairs to SUPREM-IV mask names (`mask name=… gds=… edge.spac=…`). "
        + "Add `edge.spac` (e.g. 0.02 µm on POLY, 0.05 µm on ACTIVE) for finer X-mesh spacing at mask edges."),
      h("table", { class: "el-devices", style: { width: "100%" } },
        h("thead", {}, h("tr", {}, ["Mask name", "GDS (L/DT)", "edge.spac (µm)", ""].map((t) => h("th", {}, t)))),
        tbody),
      h("div", { style: { marginTop: "8px" } },
        h("button", { onclick: () => { rows.push({ name: "", gds: "", edge_spac: "" }); renderRows(); } }, "+ Add layer")),
      chips,
      err);
    lm.foot.append(h("button", { onclick: () => lm.close() }, "Cancel"), saveLayers);
    renderRows();
  }

  function renderHead() {
    const masks = Object.entries(info.masks);
    head.replaceChildren(...[
      info.file ? h("div", {}, h("span", { class: "muted" }, "Devices file "), h("code", {}, info.file),
        info.gds ? h("span", { class: "muted" }, " · GDS ") : null, info.gds ? h("code", {}, basename(info.gds)) : null,
        h("button", { class: "small", style: { marginLeft: "10px" }, title: "Define or edit mask layers (name, GDS layer/datatype, edge.spac)", onclick: openLayersEditor }, "Edit mask layers…")) : null,
      h("div", { class: "muted small" }, masks.length ? "Mask layers of the deck: " + masks.map(([n, g]) => `${n} ${g}`).join(", ")
        : "The deck has no `mask name=… gds=…` cards yet: click Edit mask layers… to define them."),
      ...info.problems.map((p) => h("div", { class: "wz-notice err" }, p))].filter(Boolean));
  }

  // the device's electrical tests (edited in the Electrical view)
  function geniusNote(n) {
    const g = info.genius?.[n];
    if (!g) return h("span", { class: "muted small" }, "new: no tests yet");
    if (g.exists) return h("span", { class: "small status-ok", title: "Its Genius tests: edit them in the Electrical view" }, "⚡ genius/" + g.file);
    return g.named ? h("span", { class: "small status-error", title: "devices.json names this file but it does not exist" }, "⚡ missing genius/" + g.file)
      : h("span", { class: "muted small", title: "No Genius file: the device runs the process only. Electrical view → Create test file" }, "no tests");
  }

  function renderList() {
    const devs = Object.entries(st.data?.devices || {});
    list.replaceChildren(...[
      ...devs.map(([n, spec]) => h("div", { class: "dv-row" + (st.sel === n ? " on" : ""), onclick: () => select(n) },
          h("b", {}, n, point1d(spec) ? h("span", { class: "dim1", title: "1D vertical column at this point (SUPREM-IV)" }, " 1D")
            : window3d(spec) ? h("span", { class: "dim3", title: "Simulated in 3D (process3d) on this window" }, " 3D")
            : joined(spec) ? h("span", { class: "dim3", title: "2.5D: extruded 2D into 3D before the tests" }, " 2.5D") : null),
          h("span", { class: "muted" }, spec.cell || "(top cell)"),
          h("span", { class: "muted small" }, point1d(spec) ? `point (${spec.point[0]}, ${spec.point[1]})`
            : window3d(spec) ? `window (${spec.window[0]}) – (${spec.window[1]})`
            : joined(spec) ? ((spec.join.cuts || []).length ? `joins ${spec.join.base} + ${spec.join.cuts.join(", ")}` : `extrudes ${spec.join.base}`)
            : spec.cut ? `(${spec.cut[0]}) → (${spec.cut[1]})` : ""),
          geniusNote(n))),
      devs.length ? null : h("div", { class: "muted pad" }, "No devices yet."),
      h("div", { class: "dv-actions" },
        h("button", { onclick: () => select(null) }, "Add device"),
        st.sel ? h("button", { onclick: () => {
          if (!confirm(`Remove the device ${st.sel}?`)) return;
          delete st.data.devices[st.sel];
          st.sel = null; st.values = null;
          renderAll();
        } }, "Remove") : null)].filter(Boolean));
    saveBtn.disabled = !dirty();
  }

  function select(n) {
    st.sel = n;
    st.values = formValues(n, n ? st.data.devices[n] : { cell: info.cells.length === 1 ? info.cells[0] : "" });
    renderAll();
    check();
  }

  function renderForm() {
    if (!st.values) {
      form.replaceChildren(h("div", { class: "muted pad" }, "Select a device, or Add device."));
      svg.replaceChildren();
      openings.textContent = "";
      return;
    }
    const kind = ["point", "window", "join"].includes(st.values.kind) ? st.values.kind : "cut";
    const devType = (st.values.type || "").toLowerCase();
    const hasGateLength = ["", "nmos", "pmos", "nfet", "pfet"].includes(devType);
    const fields = (kind === "join" ? JOIN_FIELDS : FIELDS).filter(([k]) => k !== "gate_length_um" || hasGateLength);
    const inputs = fields.filter(([, label]) => typeof label === "string" || label[kind]).map(([k, label]) => {
      label = typeof label === "string" ? label : label[kind];
      let el;
      if (k === "type") {
        el = h("select", { title: "Device type (sets electrical test polarity and starter Genius tests)" },
          [["", "(default: nmos)"], ["nmos", "NMOS"], ["pmos", "PMOS"], ["npn", "NPN"], ["pnp", "PNP"],
            ["diode", "Diode"], ["cap", "Capacitor"], ["generic", "Generic (IGBT, custom…)"]]
            .map(([v, l]) => h("option", { value: v }, l)));
        el.value = st.values.type || "";
        el.addEventListener("change", () => {
          st.values.type = el.value;
          if (!["", "nmos", "pmos", "nfet", "pfet"].includes(el.value.toLowerCase())) st.values.gate_length_um = "";
          renderForm(); check();
        });
      } else if (k === "kind") {
        el = h("select", { title: "1D: vertical column at a point (SUPREM-IV). 2D: SUPREM-IV on the cross-section under a line. "
            + "2.5D: a 2D cut extruded into 3D (optionally shaped by width cuts). 3D: process3d on the volume under a rectangle." },
          h("option", { value: "point" }, "1D point (a column)"),
          h("option", { value: "cut" }, "2D cut (a line)"),
          h("option", { value: "join" }, "2.5D (extruded 2D)"),
          h("option", { value: "window" }, "3D window (a rectangle)"));
        el.value = kind;
        el.addEventListener("change", () => {
          st.values.kind = el.value;
          if (el.value === "join") { st.values.base = st.values.base || ""; st.values.cuts = st.values.cuts || []; }
          renderForm(); check();
        });
      } else if (k === "base") {
        const bases = otherCuts();
        el = h("select", { title: "The 2D cut along the channel (source, gate, drain): extruded across the width; it gives the contacts" },
          h("option", { value: "" }, "(pick the cut along the channel)"), bases.map((n) => h("option", { value: n }, n)));
        el.value = st.values.base || "";
        el.addEventListener("change", () => {
          st.values.base = el.value;
          st.values.cuts = (st.values.cuts || []).filter((c) => c !== el.value);
          st.values.cell = st.data.devices[el.value]?.cell || st.values.cell;
          renderForm(); check();
        });
      } else if (k === "cuts") {
        const base = st.data.devices[st.values.base];
        const choices = otherCuts().filter((n) => n !== st.values.base && (!base || st.data.devices[n].cell === base.cell));
        el = h("div", { class: "dv-cuts" }, choices.length ? choices.map((n) => {
          const box = h("input", { type: "checkbox" });
          box.checked = (st.values.cuts || []).includes(n);
          box.addEventListener("change", () => {
            st.values.cuts = box.checked ? [...new Set([...(st.values.cuts || []), n])] : st.values.cuts.filter((c) => c !== n);
            drawCut(); check();
          });
          return h("label", { class: "dv-cut", title: st.data.devices[n].description || "" }, box, " " + n);
        }) : h("span", { class: "muted small" }, "Optional: leave empty for uniform extrusion, or drag across the base cut on the picture to add a width cut."));
      } else if (k === "cell" && info.cells.length) {
        el = h("select", {}, h("option", { value: "" }, "(top cell)"), info.cells.map((c) => h("option", { value: c }, c)));
        el.value = st.values.cell || "";
        el.addEventListener("change", () => { st.values.cell = el.value; drawPicture(); check(); });
      } else {
        el = h("input", { type: "text", spellcheck: "false" });
        el.value = st.values[k];
        el.addEventListener("input", () => { st.values[k] = el.value; if (k.match(/^[xy][01]$/)) drawCut(); check(); });
      }
      if (k === "cell" && kind === "join") { el.disabled = true; el.title = "The base cut's cell"; }
      el.dataset.k = k;
      return [h("label", {}, label), el];
    });
    const apply = h("button", { class: "primary", title: "Put this device into the list (Save devices file writes it)" }, st.sel ? "Apply" : "Add");
    apply.addEventListener("click", async () => {
      const r = await check(true);
      if (!r || r.error) return;
      st.data = r.data;
      st.sel = r.name;
      st.values = formValues(r.name, r.entry);
      renderAll();
    });
    form.replaceChildren(h("div", { class: "pj-form dv-fields" }, inputs.flat()), h("div", { class: "dv-apply" }, notice, apply));
    drawPicture();
  }

  // the 2D cuts a 2.5D device can join (not itself)
  const otherCuts = () => Object.entries(st.data?.devices || {}).filter(([n, spec]) => cut2d(spec) && n !== st.sel).map(([n]) => n);

  const check = async (now = false) => {
    if (!st.values || !st.data) return null;
    const run = async () => {
      const r = await api.post("fab/device-check", { path, data: st.data, old: st.sel, values: st.values }).catch((e) => ({ error: e.message }));
      notice.textContent = r.error || "";
      notice.classList.toggle("err", !!r.error);
      openings.textContent = r.error ? "" : (r.openings || []).join("\n");
      return r;
    };
    if (now) return run();
    checkLater(run);
    return null;
  };
  const checkLater = debounce((run) => run(), 250);

  // the cell's polygons on the deck's mask layers, the cut over them; drag on it to draw the cut
  async function drawPicture() {
    const cell = st.values?.cell || info.cells[0];
    if (!cell || !st.data) { svg.replaceChildren(); return; }
    if (st.pictureCell !== cell) {
      st.pictureCell = cell;
      try {
        const picture = await api.post("fab/device-picture", { path, data: st.data, cell });
        if (st.pictureCell !== cell) return;     // another cell was chosen meanwhile
        st.picture = picture;
      } catch (e) {
        if (st.pictureCell !== cell) return;
        st.picture = null; st.pictureCell = null; svg.replaceChildren(); notice.textContent = e.message; return;
      }
    }
    const p = st.picture;
    if (!p) return;
    const [x0, y0, x1, y1] = p.bbox, pad = 0.06 * Math.max(x1 - x0, y1 - y0, 1e-3);
    svg.setAttribute("viewBox", `${x0 - pad} ${-(y1 + pad)} ${x1 - x0 + 2 * pad} ${y1 - y0 + 2 * pad}`);
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
    const ns = "http://www.w3.org/2000/svg";
    const g = document.createElementNS(ns, "g");
    p.layers.forEach((layer, i) => {
      for (const poly of layer.polygons) {
        const el = document.createElementNS(ns, "polygon");
        el.setAttribute("points", poly.map(([x, y]) => `${x},${-y}`).join(" "));
        el.setAttribute("fill", MASK_COLOURS[i % MASK_COLOURS.length]);
        el.setAttribute("fill-opacity", "0.28");
        el.setAttribute("stroke", MASK_COLOURS[i % MASK_COLOURS.length]);
        el.setAttribute("vector-effect", "non-scaling-stroke");
        el.append(Object.assign(document.createElementNS(ns, "title"), { textContent: layer.mask }));
        g.append(el);
      }
    });
    svg.replaceChildren(g);
    // text nodes: the mask names come from the deck
    legendEl.replaceChildren(
      ...p.layers.flatMap((l, i) => [h("span", { style: { color: MASK_COLOURS[i % MASK_COLOURS.length] } }, "■"), ` ${l.mask}  `]),
      p.truncated ? "(some polygons not drawn)  " : "",
      ...(st.values?.kind === "point" ? ["· click to place the 1D point"]
        : st.values?.kind === "window" ? ["· drag a rectangle: the 3D window"]
        : st.values?.kind === "join" ? ["· ", h("b", { style: { color: "#f43f5e" } }, "base cut"), ", ",
          h("b", { style: { color: "#facc15" } }, "width cuts"), "; drag across the base cut to add a width cut"]
        : ["· drag to draw the cut (Shift: any angle)"]));
    drawCut();
  }
  const legendEl = h("div", { class: "muted small dv-legend" });

  function drawCut() {
    svg.querySelectorAll(".cut").forEach((el) => el.remove());
    if (!st.values) return;
    if (st.values.kind === "join") {      // the base cut and the width cuts it joins
      const lines = [[st.values.base, "base"], ...(st.values.cuts || []).map((c) => [c, "wcut"])];
      for (const [n, cls] of lines) {
        const c = st.data.devices[n]?.cut;
        if (!c) continue;
        const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
        line.classList.add("cut", cls);
        line.setAttribute("x1", c[0][0]); line.setAttribute("y1", -c[0][1]); line.setAttribute("x2", c[1][0]); line.setAttribute("y2", -c[1][1]);
        line.setAttribute("vector-effect", "non-scaling-stroke");
        line.append(Object.assign(document.createElementNS("http://www.w3.org/2000/svg", "title"), { textContent: n }));
        svg.append(line);
      }
      if (drag && drag.to) {
        const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
        line.classList.add("cut", "wcut", "new");
        line.setAttribute("x1", drag[0]); line.setAttribute("y1", -drag[1]); line.setAttribute("x2", drag.to[0]); line.setAttribute("y2", -drag.to[1]);
        line.setAttribute("vector-effect", "non-scaling-stroke");
        svg.append(line);
      }
      return;
    }
    if (st.values.kind === "point") {
      const [px, py] = [Number(st.values.x0), Number(st.values.y0)];
      if (!Number.isFinite(px) || !Number.isFinite(py)) return;
      const box = st.picture?.bbox || [0, 0, 10, 10];
      const r = Math.max(box[2] - box[0], box[3] - box[1], 1) * 0.025;
      const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
      g.classList.add("cut", "point");
      for (const [x1, y1, x2, y2] of [[px - r, -py, px + r, -py], [px, -py - r, px, -py + r]]) {
        const l = document.createElementNS("http://www.w3.org/2000/svg", "line");
        l.setAttribute("x1", x1); l.setAttribute("y1", y1); l.setAttribute("x2", x2); l.setAttribute("y2", y2);
        l.setAttribute("vector-effect", "non-scaling-stroke");
        g.append(l);
      }
      const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      c.setAttribute("cx", px); c.setAttribute("cy", -py); c.setAttribute("r", r * 0.45);
      c.setAttribute("vector-effect", "non-scaling-stroke");
      g.append(c);
      svg.append(g);
      return;
    }
    const v = ["x0", "y0", "x1", "y1"].map((k) => Number(st.values[k]));
    if (v.some((n) => !Number.isFinite(n))) return;
    if (st.values.kind === "window") {
      const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
      rect.classList.add("cut", "window");
      rect.setAttribute("x", Math.min(v[0], v[2])); rect.setAttribute("y", -Math.max(v[1], v[3]));
      rect.setAttribute("width", Math.abs(v[2] - v[0])); rect.setAttribute("height", Math.abs(v[3] - v[1]));
      rect.setAttribute("vector-effect", "non-scaling-stroke");
      svg.append(rect);
      return;
    }
    const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
    line.classList.add("cut");
    line.setAttribute("x1", v[0]); line.setAttribute("y1", -v[1]); line.setAttribute("x2", v[2]); line.setAttribute("y2", -v[3]);
    line.setAttribute("vector-effect", "non-scaling-stroke");
    svg.append(line);
  }

  const toLayout = (e) => {
    const pt = svg.createSVGPoint();
    pt.x = e.clientX; pt.y = e.clientY;
    const q = pt.matrixTransform(svg.getScreenCTM().inverse());
    return [q.x, -q.y];
  };
  const round = (v) => Number(v.toFixed(3));
  let drag = null;
  svg.addEventListener("pointerdown", (e) => {
    if (!st.values || !st.picture) return;
    drag = toLayout(e);
    if (st.values.kind === "point") {
      Object.assign(st.values, { x0: round(drag[0]), y0: round(drag[1]), x1: round(drag[0]), y1: round(drag[1]) });
      for (const k of ["x0", "y0"]) { const el = form.querySelector(`[data-k=${k}]`); if (el) el.value = st.values[k]; }
      drawCut();
    }
    svg.setPointerCapture(e.pointerId);
  });
  svg.addEventListener("pointermove", (e) => {
    if (!drag) return;
    let [x, y] = toLayout(e);
    if (st.values.kind === "point") {
      Object.assign(st.values, { x0: round(x), y0: round(y), x1: round(x), y1: round(y) });
      for (const k of ["x0", "y0"]) { const el = form.querySelector(`[data-k=${k}]`); if (el) el.value = st.values[k]; }
      drawCut();
      return;
    }
    if (st.values.kind === "join") {        // a new width cut: at right angles to the base cut
      const b = st.data.devices[st.values.base]?.cut;
      if (b) {
        const len = Math.hypot(b[1][0] - b[0][0], b[1][1] - b[0][1]) || 1;
        const n = [-(b[1][1] - b[0][1]) / len, (b[1][0] - b[0][0]) / len];
        const t = (x - drag[0]) * n[0] + (y - drag[1]) * n[1];
        x = drag[0] + t * n[0]; y = drag[1] + t * n[1];
      }
      drag.to = [round(x), round(y)];
      drawCut();
      return;
    }
    if (!e.shiftKey && st.values.kind !== "window") {   // straight cuts by default; a window is any rectangle
      if (Math.abs(x - drag[0]) >= Math.abs(y - drag[1])) y = drag[1]; else x = drag[0];
    }
    Object.assign(st.values, { x0: round(drag[0]), y0: round(drag[1]), x1: round(x), y1: round(y) });
    for (const k of ["x0", "y0", "x1", "y1"]) { const el = form.querySelector(`[data-k=${k}]`); if (el) el.value = st.values[k]; }
    drawCut();
  });
  svg.addEventListener("pointerup", () => {
    if (!drag) return;
    const d = drag;
    drag = null;
    if (st.values.kind === "join") {
      if (!d.to || Math.hypot(d.to[0] - d[0], d.to[1] - d[1]) < 1e-3) { drawCut(); return; }
      const stem = (st.values.name || st.values.base || "device") + "_w";
      let i = 1;
      while (st.data.devices[stem + i]) i += 1;
      const base = st.data.devices[st.values.base] || {};
      st.data.devices[stem + i] = { cell: base.cell || st.values.cell, cut: [[round(d[0]), round(d[1])], d.to],
        ...(base.type ? { type: base.type } : {}), description: `Width cut of ${st.values.name || "a 2.5D device"}` };
      st.values.cuts = [...(st.values.cuts || []), stem + i];
      renderAll();
      check();
      return;
    }
    check();
  });

  function renderAll() { renderHead(); renderList(); renderForm(); }

  saveBtn.addEventListener("click", async () => {
    try {
      const r = await api.post("fab/devices-save", { path, data: st.data, base: info.base, design });
      setInfo(r);
      renderAll();
      toast("Saved " + basename(r.file));
      onSaved(r);
    } catch (e) { toast(e.message, "error", 8000); }
  });

  if (!info.file) {
    const pick = h("button", { class: "primary" }, "Choose a GDS layout…");
    pick.addEventListener("click", async () => {
      const gds = await pickFile({ title: "GDS layout of this deck", start: path, filter: GDS });
      if (!gds) return;
      try {
        setInfo(await api.post("fab/devices-new", { path, gds }));
        m.body.replaceChildren(main);
        m.foot.replaceChildren(closeBtn, saveBtn);
        renderAll();
        select(null);
      } catch (e) { toast(e.message, "error", 7000); }
    });
    m.body.append(h("div", { class: "pad" }, h("p", {}, "This deck has no devices file. Choose the GDS layout its mask cards refer to: "
      + "the page writes layout/devices.json beside the deck, naming the GDS file where it is."), pick));
  }
  const main = h("div", { class: "dv-main" }, head, h("div", { class: "dv-cols" }, list,
    h("div", { class: "dv-right" }, form,
      h("div", { class: "dv-view" }, h("div", { class: "dv-picwrap" }, svg), legendEl, h("div", { class: "note" }, "What the device sees: mask openings along the cut, or the shapes in the window"), openings))));
  const closeBtn = h("button", { onclick: () => m.close() }, "Close");
  if (info.file) {
    m.body.append(main);
    m.foot.append(closeBtn, saveBtn);
    renderAll();
    const first = Object.keys(st.data?.devices || {})[0];
    if (first) select(first); else select(null);
  } else {
    m.foot.append(closeBtn);
  }
}
