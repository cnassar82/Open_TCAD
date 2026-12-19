// New project and Devices dialogs of the Wafer Fab page. The server does the work with the same
// code as the Tk workbench (new_project, device_specs): fab/project-new, fab/devices*, fab/device-*.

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

/** Examples: copy a shipped example into the projects folder (once, as the Tk workbench does) and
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
  m.body.append(
    h("p", { class: "muted pj-intro" }, `An example is copied into your projects folder (${r.projects}) the first time you open it, `
      + "and you work on that copy. Each runs its device layouts: turn them on and off under Devices in the DOE panel."),
    h("div", { class: "ex-list" }, r.examples.length ? r.examples.map((ex) => h("div", { class: "ex-row" },
      h("div", { class: "ex-text" }, h("b", {}, ex.title), h("span", { class: "muted small" }, ex.copy ? `${ex.name} · your copy: ${ex.copy}` : ex.name)),
      ex.copy
        ? h("div", { class: "ex-btns" },
          h("button", { class: "primary", onclick: () => go(ex.name, false) }, "Open my copy"),
          h("button", { title: `Copy the shipped example again, as ${ex.name}_2 (or the next free name)`, onclick: () => go(ex.name, true) }, "New copy"))
        : h("div", { class: "ex-btns" }, h("button", { class: "primary", onclick: () => go(ex.name, false) }, "Copy and open"))))
      : h("p", { class: "muted pad" }, "No example projects are installed.")));
  m.foot.append(h("button", { onclick: () => m.close() }, "Close"));
}

// ---- Devices: a GDS cell and a straight cut per device (layout/devices.json)

const MASK_COLOURS = ["#38bdf8", "#f59e0b", "#a78bfa", "#4ade80", "#f87171", "#2dd4bf", "#f472b6", "#a3e635", "#fb923c", "#94a3b8"];
// a device is a 2D cut (a line across the cell: SUPREM-IV) or a 3D window (a rectangle: process3d)
const FIELDS = [["name", "Device name"], ["kind", "Simulated as"], ["cell", "GDS cell"],
  ["x0", { cut: "Cut start X (µm)", window: "Window corner X (µm)" }], ["y0", { cut: "Cut start Y (µm)", window: "Window corner Y (µm)" }],
  ["x1", { cut: "Cut end X (µm)", window: "Opposite corner X (µm)" }], ["y1", { cut: "Cut end Y (µm)", window: "Opposite corner Y (µm)" }],
  ["origin", { cut: "Deck X at cut start (µm)" }], ["description", "Description"]];

function formValues(name, spec) {
  spec = spec || {};
  const kind = window3d(spec) ? "window" : "cut";
  const cut = (kind === "window" ? spec.window : spec.cut) || [[0, 0], [1, 0]];
  return { name: name || "", kind, cell: spec.cell || "", x0: cut[0][0], y0: cut[0][1], x1: cut[1][0], y1: cut[1][1],
    origin: spec.origin ?? 0, description: spec.description || "" };
}

// a device for process3d: a 3D layout window and no 2D cut (shown, not edited here)
const window3d = (spec) => spec && !spec.cut && !!spec.window;

/** Devices of a mask deck. onSaved(answer) gets the server's answer (with the deck's new tree). */
export async function openDevices({ path, design, onSaved }) {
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

  function renderHead() {
    const masks = Object.entries(info.masks);
    head.replaceChildren(...[
      info.file ? h("div", {}, h("span", { class: "muted" }, "Devices file "), h("code", {}, info.file),
        info.gds ? h("span", { class: "muted" }, " · GDS ") : null, info.gds ? h("code", {}, basename(info.gds)) : null) : null,
      h("div", { class: "muted small" }, masks.length ? "Mask layers of the deck: " + masks.map(([n, g]) => `${n} ${g}`).join(", ")
        : "The deck has no `mask name=… gds=…` cards: openings cannot be shown."),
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
          h("b", {}, n, window3d(spec) ? h("span", { class: "dim3", title: "Simulated in 3D (process3d) on this window" }, " 3D") : null),
          h("span", { class: "muted" }, spec.cell || "(top cell)"),
          h("span", { class: "muted small" }, window3d(spec) ? `window (${spec.window[0]}) – (${spec.window[1]})`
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
    const kind = st.values.kind === "window" ? "window" : "cut";
    const inputs = FIELDS.filter(([, label]) => typeof label === "string" || label[kind]).map(([k, label]) => {
      label = typeof label === "string" ? label : label[kind];
      let el;
      if (k === "kind") {
        el = h("select", { title: "2D: SUPREM-IV on the cross-section under a line. 3D: process3d on the volume under a rectangle." },
          h("option", { value: "cut" }, "2D cut (a line)"), h("option", { value: "window" }, "3D window (a rectangle)"));
        el.value = kind;
        el.addEventListener("change", () => { st.values.kind = el.value; renderForm(); check(); });
      } else if (k === "cell" && info.cells.length) {
        el = h("select", {}, h("option", { value: "" }, "(top cell)"), info.cells.map((c) => h("option", { value: c }, c)));
        el.value = st.values.cell || "";
        el.addEventListener("change", () => { st.values.cell = el.value; drawPicture(); check(); });
      } else {
        el = h("input", { type: "text", spellcheck: "false" });
        el.value = st.values[k];
        el.addEventListener("input", () => { st.values[k] = el.value; if (k.match(/^[xy][01]$/)) drawCut(); check(); });
      }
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
      try { st.picture = await api.post("fab/device-picture", { path, data: st.data, cell }); }
      catch (e) { st.picture = null; svg.replaceChildren(); notice.textContent = e.message; return; }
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
    const legend = p.layers.map((l, i) => `<span style="color:${MASK_COLOURS[i % MASK_COLOURS.length]}">■</span> ${l.mask}`).join("  ");
    svg.replaceChildren(g);
    legendEl.innerHTML = legend + (p.truncated ? "  (some polygons not drawn)" : "")
      + (st.values?.kind === "window" ? "  · drag a rectangle: the 3D window" : "  · drag to draw the cut (Shift: any angle)");
    drawCut();
  }
  const legendEl = h("div", { class: "muted small dv-legend" });

  function drawCut() {
    svg.querySelector(".cut")?.remove();
    if (!st.values) return;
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
    svg.setPointerCapture(e.pointerId);
  });
  svg.addEventListener("pointermove", (e) => {
    if (!drag) return;
    let [x, y] = toLayout(e);
    if (!e.shiftKey && st.values.kind !== "window") {   // straight cuts by default; a window is any rectangle
      if (Math.abs(x - drag[0]) >= Math.abs(y - drag[1])) y = drag[1]; else x = drag[0];
    }
    Object.assign(st.values, { x0: round(drag[0]), y0: round(drag[1]), x1: round(x), y1: round(y) });
    for (const k of ["x0", "y0", "x1", "y1"]) { const el = form.querySelector(`[data-k=${k}]`); if (el) el.value = st.values[k]; }
    drawCut();
  });
  svg.addEventListener("pointerup", () => { if (drag) { drag = null; check(); } });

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
