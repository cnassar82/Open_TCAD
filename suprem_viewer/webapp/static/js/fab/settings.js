// Settings dialog of the Wafer Fab page: the SUPREM-IV options and run limits every run of this server uses
// (fab/settings, fab/settings-save: workbench/tcad_paths.py, run_guard.py).

import { h, toast } from "../util.js";
import * as api from "../api.js";
import { modal } from "./project.js";

/** onSaved() runs after a save: the options are part of the wafers' cache keys. */
export async function openSettings({ onSaved }) {
  let r;
  try { r = await api.get("fab/settings"); } catch (e) { toast(e.message, "error", 7000); return; }
  const m = modal("Settings", "pj-small");
  const inputs = [];
  const fields = (group) => h("div", { class: "pj-form st-form" }, r[group].flatMap((f) => {
    const input = h("input", { type: "text", inputmode: "decimal", value: f.value, placeholder: f.default, spellcheck: "false" });
    inputs.push([group, f.name, input]);
    return [h("label", {}, f.label), input, h("span", { class: "muted small" }, `default ${f.default}`)];
  }));
  const problem = h("div", { class: "wz-notice", hidden: true });
  m.body.append(
    h("p", { class: "muted pj-intro" }, "An empty field keeps the default. Numbers only."),
    h("h4", { class: "st-head" }, "SUPREM-IV options"),
    h("p", { class: "muted pj-intro" }, "Used by every SUPREM-IV run started from now on. Changing one makes the wafers run again from the start."),
    fields("options"),
    h("h4", { class: "st-head" }, "Run limits"),
    h("p", { class: "muted pj-intro" }, "A SUPREM-IV run that passes a limit is stopped and marked failed with the reason."),
    fields("limits"),
    h("h4", { class: "st-head" }, "In use"),
    h("div", { class: "pj-form st-form st-paths" }, r.paths.flatMap(([label, value]) => [h("label", {}, label), h("code", { class: "st-path" }, value)])),
    h("p", { class: "muted pj-intro st-file" }, `Saved in ${r.file}`),
    problem);
  m.foot.append(
    h("button", { onclick: () => m.close() }, "Cancel"),
    h("button", { class: "primary", onclick: async () => {
      const body = { options: {}, limits: {} };
      for (const [group, name, input] of inputs) body[group][name] = input.value.trim();
      try {
        await api.post("fab/settings-save", body);
        m.forceClose();
        toast("Settings saved");
        onSaved();
      } catch (e) { problem.textContent = e.message; problem.hidden = false; }
    } }, "Save"));
}
