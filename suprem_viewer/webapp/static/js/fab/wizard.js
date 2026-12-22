// Process wizards of the Wafer Fab page. The fields and the cards they write come from the server
// (fab/wizard, fab/wizard-cards: workbench/process_cards.py), the same as the Tk workbench's wizards.

import { h, debounce } from "../util.js";
import * as api from "../api.js";

export const STEPS = ["Deposit", "Implant", "Diffuse", "Oxidize", "Etch"];
const TITLES = { Deposit: "Deposit", Implant: "Implant", Diffuse: "Anneal", Oxidize: "Oxidation", Etch: "Etch",
  Regrid: "Adaptive regrid", Checkpoint: "Save checkpoint", MaskGrid: "Mask / Grid", Film3D: "Epitaxy / Stress / Sideways etch (3D)",
  Extract: "Extract measurement", Report: "Report item", Model: "Model cards", Structure: "Starting structure" };

function control(field, value, onChange) {
  const id = "wz-" + field.name.replace(/\W/g, "_");
  let el;
  if (field.kind === "points" || field.kind === "textarea") {
    el = h("textarea", { id, rows: 5, class: "wz-points",
      placeholder: field.kind === "points" ? "0, -1\n1, -1\n1, 0" : "# Heading\n\nNotes..." });
    el.value = value ?? "";
    el.addEventListener("input", () => onChange(el.value));
  } else if (field.choices && !field.free) {
    el = h("select", { id }, field.choices.map((c) => h("option", { value: c.value }, c.label || "—")));
    el.value = value ?? field.default ?? "";
    el.addEventListener("change", () => onChange(el.value));
  } else {
    el = h("input", { id, type: "text", autocomplete: "off", spellcheck: "false" });
    if (field.free) {             // a mask name of the deck, or another one typed in
      const list = h("datalist", { id: id + "-list" }, field.choices.map((c) => h("option", { value: c.value })));
      el.setAttribute("list", id + "-list");
      el.value = value ?? field.default ?? "";
      el.addEventListener("input", () => onChange(el.value));
      return [el, list];
    }
    el.value = value ?? field.default ?? "";
    el.addEventListener("input", () => onChange(el.value));
  }
  return [el];
}

export function form(fields, values, onChange) {
  return h("div", { class: "wz-form" }, fields.map((f) => {
    if (!(f.name in values)) values[f.name] = f.default ?? "";
    return h("div", { class: "wz-row" },
      h("label", { for: "wz-" + f.name.replace(/\W/g, "_") }, f.label),
      h("div", { class: "wz-ctl" }, control(f, values[f.name], (v) => { values[f.name] = v; onChange(f); })),
      h("div", { class: "wz-hint" }, f.hint || ""));
  }));
}

/**
 * Open a wizard. op: a process step, "Model" or "Structure". deckText: the deck being edited (its
 * mask names). onInsert(text, title) receives the cards. insertLabel: the button's label.
 */
export async function openWizard({ op, deckText = "", onInsert, insertLabel = "Insert", askTitle = false, onAppend = null, appendLabel = "Append to cell" }) {
  const step = op !== "Model";
  const state = { values: {}, mode: "all", models: [], modelCard: "method", modelValues: {}, tab: step ? "step" : "models" };
  let first;
  try {
    first = await api.post("fab/wizard", step ? { op, text: deckText } : { op: "Model", card: "method" });
  } catch (e) {
    alert(e.message);
    return;
  }
  const modelCards = first.model_cards || first.cards || [];
  const hasModels = step && modelCards.length > 0;
  if (first.mode) state.mode = first.mode;
  let stepFields = step ? first.fields : [];
  let modelFields = step ? null : first.fields;

  const preview = h("pre", { class: "wz-preview" });
  const notice = h("div", { class: "wz-notice" });
  const insert = h("button", { class: "primary", disabled: true }, insertLabel);
  const appendBtn = onAppend ? h("button", { disabled: true, title: "Append these cards into the cell above instead of creating a new cell" }, appendLabel) : null;
  const titleInput = h("input", { type: "text", class: "wz-title", value: TITLES[op] || op, title: "Title of the new cell" });
  const body = h("div", { class: "wz-body" });
  const tabs = h("div", { class: "insp-tabs wz-tabs" });
  const queued = h("div", { class: "wz-queued" });

  const refresh = debounce(async () => {
    const models = [...state.models];
    if (Object.values(state.modelValues).some((v) => v)) models.push({ card: state.modelCard, values: { ...state.modelValues } });
    try {
      const r = await api.post("fab/wizard-cards", { op: step ? op : "Model", mode: state.mode, values: state.values, models });
      preview.textContent = r.text || "";
      notice.textContent = r.error || (models.length && step ? "Model cards come before the process step." : "");
      notice.classList.toggle("err", !!r.error);
      insert.disabled = !r.text;
      if (appendBtn) appendBtn.disabled = !r.text;
    } catch (e) {
      notice.textContent = e.message;
      notice.classList.add("err");
      insert.disabled = true;
      if (appendBtn) appendBtn.disabled = true;
    }
  }, 150);

  async function loadModel(card) {
    state.modelCard = card;
    state.modelValues = {};
    modelFields = (await api.post("fab/wizard", { op: "Model", card })).fields;
    render();
    refresh();
  }

  async function setMode(mode) {
    const keep = state.values;
    const prevFields = stepFields;
    state.mode = mode;
    stepFields = (await api.post("fab/wizard", { op, mode, text: deckText })).fields;
    if (op === "Etch") {
      const allowed = new Set(stepFields.map((f) => f.name));
      state.values = Object.fromEntries(Object.entries(keep).filter(([k]) => allowed.has(k)));
      const mat = stepFields.find((f) => f.name === "material");
      if (mat && state.values.material && !mat.choices.some((c) => c.value === state.values.material)) delete state.values.material;
    } else {
      const next = {};
      for (const k of ["artifact", "file", "device"]) {
        const oldF = prevFields.find((f) => f.name === k);
        const newF = stepFields.find((f) => f.name === k);
        if (oldF && newF && oldF.label === newF.label && keep[k]) next[k] = keep[k];
      }
      state.values = next;
    }
    render();
    refresh();
  }

  function render() {
    tabs.replaceChildren(...(step ? [
      h("button", { class: state.tab === "step" ? "on" : "", onclick: () => { state.tab = "step"; render(); } },
        op === "Structure" ? "Structure" : (op === "Extract" ? "Extraction" : (op === "Report" ? "Report" : "Process step"))),
      hasModels ? h("button", { class: state.tab === "models" ? "on" : "", onclick: () => {
        state.tab = "models";
        if (modelFields) render(); else loadModel(state.modelCard);
      } },
        "Models and coefficients" + (state.models.length ? ` (${state.models.length})` : "")) : null,
    ].filter(Boolean) : []));
    if (state.tab === "step") {
      const parts = [];
      if (first.modes) {
        const modes = h("select", { id: "wz-mode" }, first.modes.map((m) => h("option", { value: m.value }, m.label)));
        modes.value = state.mode;
        modes.addEventListener("change", () => setMode(modes.value));
        parts.push(h("div", { class: "wz-row" }, h("label", { for: "wz-mode" }, first.mode_label || "Mode"),
          h("div", { class: "wz-ctl" }, modes),
          h("div", { class: "wz-hint" }, first.mode_hint || "")));
      }
      parts.push(form(stepFields, state.values, () => refresh()));
      body.replaceChildren(...parts);
    } else {
      const pick = h("select", {}, modelCards.map((c) => h("option", { value: c }, c)));
      pick.value = state.modelCard;
      pick.addEventListener("change", () => loadModel(pick.value));
      const queue = h("button", { title: "Keep this card and fill in another" }, "Queue card");
      queue.addEventListener("click", async () => {
        if (!Object.values(state.modelValues).some((v) => v)) return;
        const r = await api.post("fab/wizard-cards", { op: "Model", models: [{ card: state.modelCard, values: state.modelValues }] });
        if (r.error) { notice.textContent = r.error; notice.classList.add("err"); return; }
        state.models.push({ card: state.modelCard, values: { ...state.modelValues } });
        loadModel(state.modelCard);
      });
      queued.replaceChildren(...state.models.map((m, i) => h("div", { class: "prune-item" },
        h("code", {}, m.card + " " + Object.entries(m.values).filter(([, v]) => v).map(([k, v]) => `${k}=${v}`).join(" ")),
        h("button", { class: "icon", title: "Remove", onclick: () => { state.models.splice(i, 1); render(); refresh(); } }, "✕"))));
      body.replaceChildren(h("div", { class: "wz-row" }, h("label", {}, "Model card"), h("div", { class: "wz-ctl wz-inline" }, pick, queue),
        h("div", { class: "wz-hint" }, "Coefficients written before the step; leave a field empty to keep its value.")),
      queued, form(modelFields || [], state.modelValues, () => refresh()));
    }
  }

  const close = () => { overlay.remove(); document.removeEventListener("keydown", onKey, true); };
  const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  insert.addEventListener("click", () => {
    const text = preview.textContent;
    if (!text) return;
    close();
    onInsert(text, titleInput.value.trim() || TITLES[op] || op);
  });
  if (appendBtn) {
    appendBtn.addEventListener("click", () => {
      const text = preview.textContent;
      if (!text) return;
      close();
      onAppend(text);
    });
  }
  const overlay = h("div", { class: "modal wz" },
    h("div", { class: "modal-box wz-box" },
      h("div", { class: "modal-head" }, h("b", {}, `${TITLES[op] || op} wizard`), h("button", { class: "icon", title: "Close (Esc)", onclick: close }, "✕")),
      tabs,
      body,
      h("div", { class: "wz-out" }, h("div", { class: "note" }, "Deck cards"), preview, notice),
      h("div", { class: "modal-foot" },
        askTitle ? h("label", { class: "wz-title-row" }, "Cell title ", titleInput) : null,
        h("span", { class: "spacer" }),
        h("button", { onclick: close }, "Cancel"), appendBtn, insert)));
  document.body.append(overlay);
  document.addEventListener("keydown", onKey, true);
  render();
  refresh();
  body.querySelector("input, select, textarea")?.focus();
}
