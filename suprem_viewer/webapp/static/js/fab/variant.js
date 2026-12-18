// The variant editor of the Wafer Fab page: one variant of a cell, as it runs when chosen. The deck
// keeps the variants a plain run does not use commented out with `#%> ` (fab_flow variant edits).

import { h } from "../util.js";

/**
 * cell: the cell (fab_flow summary); name: the variant to edit, or null to add one.
 * createEditor: the editor bundle's factory. vocabulary: completion words.
 * act(op, args) performs a fab/edit operation and resolves to its answer (null on error).
 */
export function openVariant({ cell, name, createEditor, vocabulary, act }) {
  const adding = name === null;
  const variants = cell.variants || [];
  const first = !variants.length;
  const active = cell.active_variant;
  // a new variant starts as a copy of what runs now: the active variant, or the cell's lines
  const body = adding ? (first ? cell.body : cell.variant_bodies[active] || "") : cell.variant_bodies[name] || "";
  const nameIn = h("input", { type: "text", placeholder: "e.g. wet", value: adding ? "" : name, disabled: !adding, spellcheck: "false" });
  const currentIn = h("input", { type: "text", value: "base", spellcheck: "false", title: "The cell's lines as they are now become this variant" });
  const host = h("div", { class: "variant-editor" });
  const notice = h("div", { class: "wz-notice" });
  let editor;
  const close = () => { editor?.destroy(); overlay.remove(); document.removeEventListener("keydown", onKey, true); };
  const onKey = (e) => { if (e.key === "Escape" && !e.defaultPrevented) { e.stopPropagation(); close(); } };
  const run = async (op, args) => {
    const r = await act(op, { cell: cell.id, ...args });
    if (r) close();
  };
  const save = () => {
    if (adding) {
      const n = nameIn.value.trim();
      if (!n) { notice.textContent = "Give the variant a name."; notice.classList.add("err"); nameIn.focus(); return; }
      run("variant-add", { name: n, body: editor.text(), current: currentIn.value.trim() || "base" });
    } else {
      run("variant-edit", { name, body: editor.text() });
    }
  };
  const isActive = !adding && name === active;
  const overlay = h("div", { class: "modal wz" },
    h("div", { class: "modal-box variant-box" },
      h("div", { class: "modal-head" },
        h("b", {}, adding ? `New variant of ${cell.index + 1}. ${cell.title}` : `Variant “${name}” of ${cell.index + 1}. ${cell.title}`),
        h("button", { class: "icon", title: "Close (Esc)", onclick: close }, "✕")),
      h("div", { class: "variant-fields" },
        h("label", {}, "Name ", nameIn),
        adding && first ? h("label", { title: "The cell's lines as they are now become this variant" }, "Current lines become ", currentIn) : null,
        h("span", { class: "muted small" }, isActive ? "A plain run of the deck uses this variant." : adding ? "Added commented out: a plain run keeps using the current lines." : "Commented out in the deck: the DOE chooses it.")),
      host,
      h("div", { class: "variant-out" }, notice),
      h("div", { class: "modal-foot" },
        !adding ? h("button", { title: "Remove this variant from the cell", onclick: () => {
          if (confirm(`Delete the variant “${name}”?`)) run("variant-delete", { name });
        } }, "Delete") : null,
        !adding && !isActive ? h("button", { title: "Make a plain run of the deck use this variant", onclick: () => run("variant-choose", { name }) }, "Use in plain runs") : null,
        h("span", { class: "spacer" }),
        h("button", { onclick: close }, "Cancel"),
        h("button", { class: "primary", title: "Ctrl+Enter", onclick: save }, adding ? "Add variant" : "Apply"))));
  document.body.append(overlay);
  document.addEventListener("keydown", onKey, true);
  editor = createEditor(host, { doc: body, vocabulary, height: "100%", onDone: save, onCancel: close });
  (adding ? nameIn : editor).focus();
}
