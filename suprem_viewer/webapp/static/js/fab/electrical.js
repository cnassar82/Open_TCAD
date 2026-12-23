// The Electrical view of the Wafer Fab page: the Genius tests of the deck's devices.
//
// Each device runs genius/<device>.inp, or the file its devices.json entry names (several devices can
// share one). The view lists the devices with their files, creates a starter file for a device that has
// none (or lets it share one), and edits the files: one tab per file in the deck's editor, with forms
// for the `test`, CONTACT and physics cards (fab/genius-form, fab/genius-card: workbench/genius_specs.py,
// checked by the same code that writes the decks). The server checks a file as it is typed.

import { h, toast, debounce } from "../util.js";
import * as api from "../api.js";
import { form } from "./wizard.js";
import { modal } from "./project.js";

const state = { info: null, tab: null, texts: {}, bases: {}, problems: {}, editor: null, ctx: null };

export const electricalDirty = () => Object.keys(state.texts).some((f) => dirtyFile(f));

const dirtyFile = (f) => state.texts[f] !== undefined && (!state.info?.files[f] || state.texts[f] !== state.info.files[f].text);

/**
 * Show the view in `root`. ctx: {path, design, createEditor (async () => module), onSaved()}.
 */
export async function showElectrical(root, ctx) {
  const reload = !state.ctx || state.ctx.path !== ctx.path;
  state.ctx = ctx;
  if (reload) Object.assign(state, { info: null, tab: null, texts: {}, bases: {}, problems: {} });
  root.replaceChildren(h("div", { class: "muted" }, "Reading the devices' Genius files…"));
  try {
    await load();
  } catch (e) {
    root.replaceChildren(h("div", { class: "problems" }, e.message));
    return;
  }
  render(root);
}

async function load() {
  const info = await api.post("fab/genius", { path: state.ctx.path, design: state.ctx.design });
  const keep = new Set(Object.keys(state.texts).filter((f) => state.info?.files[f] && dirtyFile(f)));
  state.info = info;
  for (const [f, item] of Object.entries(info.files)) {
    // a file with unsaved edits keeps the version it was read at: saving it over someone else's change is refused
    if (keep.has(f)) continue;
    state.texts[f] = item.text;
    state.bases[f] = item.base;
    state.problems[f] = item.problems;
  }
  const files = Object.keys(info.files);
  if (!state.tab || !(state.tab in state.texts)) state.tab = files[0] || null;
}

function deviceOf(file) {
  return state.info.devices.find((d) => d.file === file && d.exists);
}

function render(root) {
  const info = state.info;
  const chosen = new Set(info.chosen);
  const rows = info.devices.map((d) => h("tr", { class: chosen.has(d.device) ? "" : "muted" },
    h("td", {}, d.device,
      d.dim === 1 ? h("span", { class: "dim1", title: "A 1D point (vertical column): SUPREM-IV, then Genius on its 1D column" }, " 1D")
      : d.dim === 3 ? h("span", { class: "dim3", title: "A 3D window: process3d, then Genius on its 3D mesh" }, " 3D")
      : d.dim === 2.5 ? h("span", { class: "dim3", title: "2.5D: extruded 2D into 3D mesh (⊕ row), then Genius on it" }, " 2.5D") : null,
      chosen.has(d.device) ? null : h("span", { class: "muted", title: "Not a device of the DOE (DOE panel → Devices)" }, " (not in the DOE)")),
    h("td", {}, d.type, d.dim === 3 || d.dim === 2.5 ? h("button", { class: "small", style: { marginLeft: "6px" },
      title: d.dim === 3 ? "The 3D device mesh: elements, spacing, crop, width. It decides whether one Id–Vg takes minutes or hours."
        : "The joined 2.5D mesh: width, Z planes, how the width cuts join in, crop, where each width cut applies.",
      onclick: () => mesh3dForm(d, root) }, d.dim === 3 ? "3D mesh…" : "2.5D mesh…") : null),
    h("td", {}, d.exists ? h("a", { href: "#", onclick: (e) => { e.preventDefault(); state.tab = d.file; render(root); } }, "genius/" + d.file)
      : d.named ? h("span", { class: "status-error", title: "layout/devices.json names this file for the device, but it does not exist: the wafers cannot run until it does" }, `missing: genius/${d.file}`)
      : h("span", { class: "muted" }, "none: process only")),
    h("td", {}, d.exists ? statusOf(d.file) : null),
    h("td", {}, d.exists ? null : h("button", { class: "small primary", onclick: () => createFor(d, root) }, "Create test file…")),
    h("td", { class: "muted" }, d.labels.length ? d.labels.join(", ") : "—")));
  const files = Object.keys(state.texts);
  const tabs = h("div", { class: "el-tabs" }, files.map((f) => h("button", {
    class: (f === state.tab ? "on" : "") + (dirtyFile(f) ? " dirty" : ""), onclick: () => { state.tab = f; render(root); },
    title: "Used by " + (info.files[f]?.users || []).join(", "),
  }, f + (dirtyFile(f) ? " •" : ""))));
  const host = h("div", { class: "el-editor" });
  const problems = h("div", { class: "el-problems" });
  const bar = state.tab ? toolbar(root, problems) : null;
  root.replaceChildren(...[
    h("div", { class: "el-head" },
      h("b", {}, "Electrical tests"),
      h("span", { class: "muted" }, " · run on each wafer's final structure after the last cell (⚡ row of the wafer flow). "
        + "CONTACT ID=<name> sits on the conductor under the GDS label of that name in the device's cut.")),
    state.ctx.design?.electrical === false ? h("div", { class: "wz-notice" },
      "The tests are off in this DOE design (DOE panel → Design → Electrical tests): you can edit them, but the wafers end after the process.") : null,
    h("table", { class: "el-devices" },
      h("thead", {}, h("tr", {}, ["Device", "Type", "Genius file", "Check", "", "Labels in its cut"].map((t) => h("th", {}, t)))),
      h("tbody", {}, rows)),
    files.length ? tabs : h("p", { class: "muted" }, "No device has a test file yet: Create test file… gives one a starter file for its type."),
    bar, host, problems].filter(Boolean));
  if (state.tab) mountEditor(host, problems, root);
}

function statusOf(file) {
  const p = state.problems[file] || [];
  return p.length ? h("span", { class: "status-error", title: p.join("\n") }, "⚠ " + p[0].slice(0, 60)) : h("span", { class: "status-ok" }, "✓ ok");
}

async function mountEditor(host, problems, root) {
  const { createEditor } = await state.ctx.createEditor();
  const file = state.tab;
  state.editor?.destroy?.();
  state.editor = createEditor(host, {
    doc: state.texts[file], vocabulary: state.info.vocabulary, height: "100%",
    onSave: () => save(root),
    onChange: (text) => {
      state.texts[file] = text;
      host.closest("#elec-pane")?.querySelector(".el-tabs .on")?.classList.toggle("dirty", dirtyFile(file));
      check(file, problems);
    },
  });
  showProblems(problems, state.problems[file] || []);
}

const check = debounce(async (file, problems) => {
  try {
    const r = await api.post("fab/genius-check", { text: state.texts[file], file });
    state.problems[file] = r.problems;
    if (state.tab === file) showProblems(problems, r.problems);
  } catch (e) { /* keep what is shown */ }
}, 400);

function showProblems(el, problems) {
  el.replaceChildren(problems.length ? h("span", { class: "status-error" }, "⚠ " + problems.join(" · "))
    : h("span", { class: "status-ok" }, "✓ The file reads as Genius tests."));
}

function toolbar(root, problems) {
  const file = state.tab;
  const device = deviceOf(file);
  const type = (device?.type || "nmos").toLowerCase();
  const group = ["npn", "pnp"].includes(type) ? "bipolar" : ["nmos", "pmos", "nfet", "pfet"].includes(type) ? "mos" : "generic";
  const kinds = state.info.kinds[group] || state.info.kinds.mos;
  const users = state.info.files[file]?.users || [];
  return h("div", { class: "el-bar" },
    h("span", { class: "muted" }, `genius/${file}` + (users.length ? ` · ${users.join(", ")}` : "")),
    h("span", { class: "spacer" }),
    h("select", { title: "Add a standard measurement: a test card",
      onchange: (e) => { const k = e.target.value; e.target.value = ""; if (k) cardForm("test", { kind: k, device_type: type }, root); } },
      h("option", { value: "" }, "+ Add test…"),
      kinds.map((k) => h("option", { value: k }, state.info.titles[k] || k))),
    h("button", { title: "Add an electrode: a CONTACT card", onclick: () => cardForm("contact", { labels: device?.labels || [] }, root) }, "+ Contact…"),
    h("button", { title: "The physics models of this device", onclick: () => cardForm("physics", {}, root) }, "Physics…"),
    h("button", { class: dirtyFile(file) ? "primary" : "", title: "Write the file (Ctrl+S)", onclick: () => save(root) }, "Save"),
    dirtyFile(file) ? h("button", { title: "Back to the saved file", onclick: () => { state.texts[file] = state.info.files[file]?.text ?? ""; render(root); } }, "Revert") : null);
}

// insert a card where it belongs: tests at the end, contacts after the last CONTACT (before the first
// test), the physics card in place of the old one (or at the top, after the leading comments)
function placeCard(text, what, card) {
  const lines = text.replace(/\n$/, "").split("\n");
  const isCard = (l, word) => new RegExp(`^\\s*${word}\\b`, "i").test(l);
  if (what === "physics") {
    const at = lines.findIndex((l) => isCard(l, "physics"));
    if (at >= 0) lines[at] = card;
    else {
      let i = 0;
      while (i < lines.length && /^\s*(#|$)/.test(lines[i])) i++;
      lines.splice(i, 0, card);
    }
  } else if (what === "contact") {
    const last = lines.reduce((a, l, i) => (isCard(l, "contact") ? i : a), -1);
    const firstTest = lines.findIndex((l) => isCard(l, "test"));
    const at = last >= 0 ? last + 1 : firstTest >= 0 ? firstTest : lines.length;
    lines.splice(at, 0, card);
  } else {
    if (lines.length && lines[lines.length - 1].trim()) lines.push("");
    lines.push(card);
  }
  return lines.join("\n") + "\n";
}

async function cardForm(what, opts, root) {
  const file = state.tab;
  const text = state.texts[file];
  let spec;
  try {
    spec = await api.post("fab/genius-form", { what, text, contacts: contactsOf(text), ...opts });
  } catch (e) { toast(e.message, "error"); return; }
  const m = modal(what === "test" ? `Add test · ${spec.title}` : spec.title, "el-box");
  const values = {};
  const preview = h("pre", { class: "el-preview" });
  const error = h("div", { class: "problems" });
  const update = debounce(async () => {
    try {
      const r = await api.post("fab/genius-card", { what, kind: opts.kind, values });
      preview.textContent = r.card;
      error.textContent = "";
      insert.disabled = false;
    } catch (e) { error.textContent = e.message; insert.disabled = true; }
  }, 200);
  const insert = h("button", { class: "primary", onclick: () => {
    state.texts[file] = placeCard(state.texts[file], what, preview.textContent);
    m.forceClose();
    render(root);
    toast(what === "physics" ? "Physics card set: Save to keep it" : "Card added: Save to keep it");
  } }, what === "physics" ? "Set" : "Add");
  m.body.append(...[
    what === "test" ? h("p", { class: "muted" }, "Biases in this device's own polarity. Numeric fields can use {{name=value}} to make a DOE factor.") : null,
    form(spec.fields, values, () => update()),
    h("div", { class: "muted" }, "Card:"), preview, error].filter(Boolean));
  m.foot.append(h("button", { onclick: () => m.forceClose() }, "Cancel"), insert);
  update();
}

async function mesh3dForm(device, root) {
  let spec;
  try { spec = await api.post("fab/genius-mesh3d", { path: state.ctx.path, device: device.device }); }
  catch (e) { toast(e.message, "error"); return; }
  const m = modal(spec.title, "el-box");
  const values = {};
  m.body.append(h("p", { class: "muted" }, spec.dim === 2.5
    ? "The base cut's device mesh is extruded across the width into Z planes; each width cut carves its oxide and joins its doping "
      + "where it applies. Contacts are the base cut's (its GDS labels, as in 2D); the gate must sit on the poly (physics poly_depletion=on). "
      + "Every Genius test of this device runs on this mesh, one at a time."
    : "In 3D the contacts are the GDS labels of the window (a label on CONTACT names its opening, "
    + "the gate label on POLY the gate) and the body is the silicon bottom. Every Genius test of this device runs on this mesh, one at a time."),
  form(spec.fields, values, () => {}));
  m.foot.append(h("button", { onclick: () => m.forceClose() }, "Cancel"), h("button", { class: "primary", onclick: async () => {
    try {
      await api.post("fab/genius-mesh3d-save", { path: state.ctx.path, device: device.device, values });
      m.forceClose();
      await load();
      render(root);
      toast(`Saved the ${spec.dim === 2.5 ? "2.5D" : "3D"} mesh of ${device.device} in layout/devices.json`);
      state.ctx.onSaved?.();
    } catch (e) { toast(e.message, "error", 8000); }
  } }, "Save"));
}

const contactsOf = (text) => [...text.matchAll(/^\s*CONTACT\b[^#\n]*?\bID\s*=\s*([\w.:-]+)/gim)].map((x) => x[1]);

async function save(root) {
  const file = state.tab;
  if (!file) return;
  const path = state.ctx.path, sent = state.texts[file];
  try {
    const r = await api.post("fab/genius-save", { path, file, text: sent, base: state.bases[file] || "" });
    if (path !== state.ctx.path) return;
    state.bases[file] = r.base;
    if (state.info.files[file]) state.info.files[file].text = sent;      // saved; text typed since stays unsaved
    await load();
    state.problems[file] = r.problems;
    if (state.texts[file] === sent) render(root);       // else the editor keeps what was typed meanwhile
    toast(r.problems.length ? `Saved genius/${file}, but: ${r.problems[0]}` : `Saved genius/${file}`, r.problems.length ? "error" : "info", 6000);
    state.ctx.onSaved?.();
  } catch (e) { toast(e.message, "error", 8000); }
}

function createFor(device, root) {
  const files = Object.keys(state.info.files);
  const m = modal(`Test file for ${device.device}`, "el-box");
  const choice = { mode: "new", name: device.file || `${device.device}.inp`, share: files[0] || "" };
  const name = h("input", { type: "text", value: choice.name, spellcheck: "false", oninput: (e) => { choice.name = e.target.value; } });
  const share = h("select", { onchange: (e) => { choice.share = e.target.value; } }, files.map((f) => h("option", { value: f }, f)));
  const radio = (mode, label) => h("label", { class: "el-radio" },
    h("input", { type: "radio", name: "el-mode", checked: choice.mode === mode, onchange: () => { choice.mode = mode; } }), label);
  m.body.append(...[
    h("p", {}, `A starter ${device.type.toUpperCase()} file: physics (IALM, Qf, van Dort), contacts on the labels of its cut (`
      + (device.labels.join(", ") || "none") + "; body on the backside unless the cut has a body label) and "
      + (["npn", "pnp"].includes(device.type) ? "Gummel and IC–VCE tests." : "transfer (VT, Idlin, Idsat, …) and output tests at 3.3 V.")
      + " Edit it after."),
    h("div", { class: "el-create" }, radio("new", "New file "), name),
    files.length ? h("div", { class: "el-create" }, radio("share", "Share the file of another device "), share) : null,
    h("p", { class: "muted" }, "A file not named <device>.inp is named in layout/devices.json (\"genius\").")].filter(Boolean));
  m.foot.append(h("button", { onclick: () => m.forceClose() }, "Cancel"), h("button", { class: "primary", onclick: async () => {
    try {
      const r = await api.post("fab/genius-create", { path: state.ctx.path, device: device.device,
        ...(choice.mode === "share" ? { share: choice.share } : { name: choice.name }) });
      m.forceClose();
      await load();
      state.tab = r.file;
      render(root);
      toast(`${device.device} runs genius/${r.file}`);
      state.ctx.onSaved?.();
    } catch (e) { toast(e.message, "error", 8000); }
  } }, "Create"));
}
