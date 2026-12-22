// The process recipe: one card per cell of the deck (fab_flow), with split badges from the DOE tree.

import { h } from "../util.js";

const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

// one deck line as highlighted HTML
export function highlight(line) {
  const t = line.replace(/\r?\n$/, "");
  const lead = t.trimStart();
  if (lead.startsWith("#%>")) return `<span class="off">${esc(t)}</span>`;
  if (lead.startsWith("#%%") || lead.startsWith("#%")) return `<span class="dir">${esc(t)}</span>`;
  if (lead.startsWith("#|")) return `<span class="nt">${esc(t)}</span>`;
  if (lead.startsWith("#") || lead.startsWith("!")) return `<span class="cm">${esc(t)}</span>`;
  let code = t, comment = "";
  const m = /\s[#!]/.exec(t);
  if (m) { code = t.slice(0, m.index); comment = t.slice(m.index); }
  let html = esc(code).replace(/\{\{([A-Za-z_][A-Za-z_0-9]*)=([^}]*)\}\}/g, '<span class="fx">{{$1=$2}}</span>');
  html = html.replace(/^(\s*)([A-Za-z][\w.]*)/, '$1<span class="kw">$2</span>');
  return html + (comment ? `<span class="cm">${esc(comment)}</span>` : "");
}

// the cell's lines without its #%% cell marker (title and off are in the card's head), file line numbers
function codeBlock(cell) {
  const lines = (cell.body ?? cell.text).split(/(?<=\n)/);
  const first = cell.body_first ?? cell.first;
  const html = lines.map((l, i) => `<span class="ln">${first + i}</span>${highlight(l)}`).join("\n");
  return h("pre", { class: "cell-code", html });
}

const DIM_LABEL = { device: () => "devices", factor: (d) => d.key, cell: () => "variants" };

// badges of the DOE dimensions that split at this cell, and whether the tree really splits here
// (split_row, from fab_doe: the first row where wafers differing only in that choice part; -1 never,
// null when pruning left no such pair: then the badge stays where the choice is set)
function splitInfo(cell, tree) {
  const at = (d) => (d.split_row === null || d.split_row === undefined || d.split_row < 0 ? d.row : d.split_row);
  const dims = (tree.dimensions || []).filter((d) => d.levels.length > 1 && at(d) === cell.index);
  const count = (row) => (tree.nodes || []).filter((n) => n.row === row).length;
  const splits = cell.index === 0 ? count(0) > 1 : count(cell.index) > count(cell.index - 1);
  return { dims, splits, idle: (d) => d.split_row === -1 };
}

// the steps "+" offers: a wizard, or an empty cell to type in
export const ADD_CHOICES = [
  ["Deposit", "Deposit a film"], ["Implant", "Ion implant"], ["Diffuse", "Anneal (inert ambient)"],
  ["Oxidize", "Oxidation"], ["Etch", "Etch"],
  ["Regrid", "Adaptive regrid (mesh refinement)"],
  ["Checkpoint", "Save checkpoint (structure outfile=)"],
  ["MaskGrid", "Mask / Grid (edge.spac, maskgrid, line y)"],
  ["Film3D", "Epitaxy / Stress / Sideways etch (3D devices)"],
  ["Extract", "Extract measurement (thickness, Xj, Rs, profile)"],
  ["Report", "Report item (figure, profile, note)"],
  ["Model", "Model or coefficient cards"],
  ["Structure", "Starting structure (mesh, substrate)"], ["Empty", "Empty cell (type the cards)"],
];

export function addMenu(anchor, onPick) {
  document.querySelector(".add-menu")?.remove();
  const r = anchor.getBoundingClientRect();
  const close = () => {
    menu.remove();
    document.removeEventListener("mousedown", away, true);
    document.removeEventListener("keydown", onKey, true);
    window.removeEventListener("resize", close);
  };
  const away = (e) => { if (!menu.contains(e.target)) close(); };
  const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  const menu = h("div", { class: "add-menu" },
    ADD_CHOICES.map(([op, label]) => h("button", { onclick: () => { close(); onPick(op); } }, label)));
  document.body.append(menu);
  const mr = menu.getBoundingClientRect();
  const pad = 8;
  const left = Math.max(pad, Math.min(r.left, innerWidth - mr.width - pad));
  const below = innerHeight - r.bottom - pad;
  const above = r.top - pad;
  let top;
  if (mr.height + 4 <= below) top = r.bottom + 4;
  else if (mr.height + 4 <= above) top = r.top - mr.height - 4;
  else top = Math.max(pad, innerHeight - mr.height - pad);
  menu.style.left = `${left}px`;
  menu.style.top = `${top}px`;
  setTimeout(() => {
    document.addEventListener("mousedown", away, true);
    document.addEventListener("keydown", onKey, true);
    window.addEventListener("resize", close);
  }, 0);
}

export function renderRecipe(root, tree, { selectedCell, open, onToggle, onSelect, onRun, editing, editorHost, edit, onElectrical, onElectricalOn }) {
  root.replaceChildren();
  const cells = tree.flow?.cells || [];
  const busy = document.body.classList.contains("running");
  for (const cell of cells) {
    const { dims, splits, idle } = splitInfo(cell, tree);
    const badges = [];
    for (const d of dims) {
      const where = d.row === cell.index ? "" : `\nSet in cell ${d.row + 1}; the decks first differ here.`;
      badges.push(idle(d)
        ? h("span", { class: "badge", title: `${d.levels.join(", ")}: these levels give the same deck, so they do not split the wafers.` }, `${DIM_LABEL[d.kind](d)} ×${d.levels.length} · no split`)
        : h("span", { class: "badge split" + (edit ? " link" : ""), title: `${d.levels.length} levels: ${d.levels.join(", ")}${where}` + (edit ? "\nClick to set them in the DOE panel" : ""),
          onclick: edit ? (e) => { e.stopPropagation(); edit.dimension(d.key); } : null }, `${DIM_LABEL[d.kind](d)} ×${d.levels.length}`));
    }
    if (cell.checkpoint) badges.push(h("span", { class: "badge ckpt", title: "Checkpoint this cell saves" }, cell.checkpoint));
    if (cell.problems.length) badges.push(h("span", { class: "badge warn", title: cell.problems.join("\n") }, "!"));
    const factors = cell.factors.length ? h("span", {}, "factors: ", cell.factors.join(", ")) : null;
    const commands = summarize(cell.commands);
    const el = h("div", {
      class: "cell" + (splits ? " split" : "") + (cell.off ? " off" : "") + (open.has(cell.id) ? " open" : "") + (selectedCell === cell.id ? " sel" : ""),
      "data-cell": cell.id,
    },
      h("div", { class: "cell-head", title: "Click to show or hide the cards", onclick: () => { onToggle(cell.id); onSelect(cell.id); } },
        h("span", { class: "cell-num" }, String(cell.index + 1)),
        h("span", { class: "cell-title" }, cell.title),
        h("span", { class: "cell-badges" }, badges),
        onRun ? h("span", { class: "cell-run", onclick: (e) => e.stopPropagation() },
          h("button", { class: "small", title: "Run this cell for every wafer (and the cells above it that have not run)", onclick: () => onRun("cell", cell.index) }, "▶"),
          h("button", { class: "small", title: "Run up to here: this cell and every cell above it", onclick: () => onRun("to", cell.index) }, "⇥"),
          h("button", { class: "small", title: "Run from here: this cell and every cell below it again, reusing the cells above", onclick: () => onRun("from", cell.index) }, "⤓")) : null,
        edit ? h("span", { class: "cell-tools", onclick: (e) => e.stopPropagation() },
          h("button", { class: "icon", title: "Edit the cards of this cell", disabled: editing === cell.id || busy, onclick: () => edit.open(cell.id) }, "✎"),
          h("button", { class: "icon", title: "Add a step below this cell", onclick: (e) => addMenu(e.currentTarget, (op) => edit.add(cell.index + 1, op)) }, "+"),
          h("button", { class: "icon", title: "Add a variant: another way to do this step, for the DOE to choose", disabled: cell.off || busy, onclick: () => edit.variant(cell, null) }, "⑂"),
          h("button", { class: "icon", title: "Move up", disabled: cell.index === 0, onclick: () => edit.op("move", { cell: cell.id, to: cell.index - 1 }) }, "↑"),
          h("button", { class: "icon", title: "Move down", disabled: cell.index === cells.length - 1, onclick: () => edit.op("move", { cell: cell.id, to: cell.index + 1 }) }, "↓"),
          h("button", { class: "icon" + (cell.off ? " on" : ""), title: cell.off ? "Turn this cell on again" : "Turn this cell off (its lines are commented out with #%>)", onclick: () => edit.op(cell.off ? "on" : "off", { cell: cell.id }) }, "⊘"),
          h("button", { class: "icon", title: "Delete this cell", onclick: () => edit.remove(cell) }, "✕")) : null),
      h("div", { class: "cell-meta" },
        h("span", {}, `${cell.id} · lines ${cell.first}–${cell.last}`),
        commands ? h("span", {}, commands) : h("span", {}, "no process step"),
        factors, cell.off ? h("span", {}, "off") : null,
        cell.variants.length ? h("span", { class: "variant-chips", onclick: (e) => e.stopPropagation() }, "variants:",
          cell.variants.map((v) => h(edit ? "button" : "span", {
            class: "chip-v" + (v === cell.active_variant ? " active" : ""),
            title: (v === cell.active_variant ? "Used by a plain run of the deck. " : "") + (edit ? "Click to edit" : ""),
            onclick: edit && !cell.off ? () => edit.variant(cell, v) : null,
          }, v))) : null),
      cell.problems.length ? h("div", { class: "cell-problems" }, cell.problems.map((p) => h("div", {}, p))) : null,
      editing === cell.id && editorHost ? editorHost : codeBlock(cell));
    if (editing === cell.id) el.classList.add("open", "editing");
    root.append(el);
  }
  if (edit) {
    root.append(h("div", { class: "add-step" },
      h("button", { title: "Add a step at the end of the recipe", onclick: (e) => addMenu(e.currentTarget, (op) => edit.add(cells.length, op)) }, "+ Add step")));
  }
  if (tree.assembly) root.append(assemblyCard(tree, { selectedCell, onSelect, onRun }));
  if (tree.electrical) root.append(electricalCard(tree, { selectedCell, onSelect, onRun, onElectrical }));
  else if (tree.electrical_off) {
    root.append(h("div", { class: "elec-none" },
      h("span", {}, "⚡ Electrical tests are off in this design: the wafers end after the process."),
      h("span", {}, onElectrical ? h("button", { class: "small", onclick: onElectrical }, "Edit tests") : null, " ",
        onElectricalOn ? h("button", { class: "small primary", title: "DOE panel → Design → Electrical tests", onclick: onElectricalOn }, "Turn on") : null)));
  } else if (tree.masked && tree.layout && onElectrical) {     // no device has tests yet: where to add them
    root.append(h("div", { class: "elec-none" },
      h("span", {}, "⚡ Electrical tests: no device has a Genius test file yet, so the wafers stop after the process."),
      h("button", { class: "small primary", onclick: onElectrical }, "Set up tests…")));
  }
}

// the 2.5D assembly row (fab_25d): each 2.5D wafer's cuts joined into one 3D device mesh
function assemblyCard(tree, { selectedCell, onSelect, onRun }) {
  const a = tree.assembly;
  return h("div", { class: "cell asm" + (selectedCell === a.id ? " sel" : ""), "data-cell": a.id },
    h("div", { class: "cell-head", title: "The 2D cuts of each 2.5D device joined into one 3D device mesh", onclick: () => onSelect(a.id) },
      h("span", { class: "cell-num" }, "⊕"),
      h("span", { class: "cell-title" }, a.title),
      h("span", { class: "cell-badges" }, a.devices.map((d) => h("span", { class: "badge", title: "2.5D device" }, d))),
      onRun ? h("span", { class: "cell-run", onclick: (ev) => ev.stopPropagation() },
        h("button", { class: "small", title: "Join the cuts of every 2.5D wafer (and run their process, where it has not run)", onclick: () => onRun("cell", a.index) }, "▶")) : null),
    h("div", { class: "cell-meta" },
      h("span", {}, "regrid device per cut · the base cut extruded across the width · the width cuts' oxide and doping joined in"),
      h("span", {}, "where each cut applies: Devices → the 2.5D device")));
}

// the electrical row (fab_electrical): each wafer's Genius tests on its final structure, after the cells
function electricalCard(tree, { selectedCell, onSelect, onRun, onElectrical }) {
  const e = tree.electrical;
  const files = Object.entries(e.files || {});
  return h("div", { class: "cell elec" + (selectedCell === e.id ? " sel" : ""), "data-cell": e.id },
    h("div", { class: "cell-head", title: "Genius tests on each wafer's final process structure", onclick: () => onSelect(e.id) },
      h("span", { class: "cell-num" }, "⚡"),
      h("span", { class: "cell-title" }, e.title),
      h("span", { class: "cell-badges" }, files.map(([device, file]) => h("span", { class: "badge", title: `${device} runs ${file}` }, `${device}: ${file.split("/").pop()}`))),
      onRun ? h("span", { class: "cell-run", onclick: (ev) => ev.stopPropagation() },
        h("button", { class: "small", title: "Run the electrical tests of every wafer (and its process, where it has not run)", onclick: () => onRun("cell", e.index) }, "▶"),
        h("button", { class: "small", title: "Run the electrical tests again for every wafer, even where they have run", onclick: () => onRun("from", e.index) }, "⤓")) : null,
      onElectrical ? h("span", { class: "cell-tools always", onclick: (ev) => ev.stopPropagation() },
        h("button", { class: "small", title: "Edit the tests, contacts and physics of each device", onclick: onElectrical }, "✎ Edit tests")) : null),
    h("div", { class: "cell-meta" },
      h("span", {}, (() => {
        const devs = Object.keys(e.files || {});
        const kinds = new Set(devs.map((d) => ((tree.devices_3d || []).includes(d) ? "process3d device mesh (3D)"
          : (tree.devices_25d || []).includes(d) ? "the extruded mesh (2.5D)"
          : (tree.devices_1d || []).includes(d) ? "regrid device (1D)" : "regrid device (2D)")));
        const step = [...kinds].join(", ").replace(/ \((1D|2D|3D|2\.5D)\)$/, kinds.size === 1 ? "" : " ($1)");
        return `${step} · contacts from the mask labels · one Genius run per test card`;
      })()),
      h("span", {}, "edit the tests in " + files.map(([, f]) => f).filter((f, i, all) => all.indexOf(f) === i).join(", "))));
}

function summarize(commands) {
  const counts = new Map();
  for (const c of commands) counts.set(c, (counts.get(c) || 0) + 1);
  const steps = [...counts].filter(([c]) => !["method", "option"].includes(c));
  return steps.map(([c, n]) => (n > 1 ? `${c} ×${n}` : c)).join(" · ");
}
