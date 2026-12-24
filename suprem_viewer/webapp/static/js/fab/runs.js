// Wafer runs of every deck (fab/runs), whatever deck the page shows: the header badge and its menu
// (open or stop a deck's run, the shared limit of CPU cores), "●" on running decks in
// the deck list, and a notice when a run of another deck finishes.

import { h, toast } from "../util.js";
import * as api from "../api.js";

const POLL_MS = 3000;

export function watchAllRuns({ badge, select, currentPath, openDeck, onSettings }) {
  let runs = [];
  let slots = null;
  let slots3d = null;
  let geniusCores = null;
  let active = null;                 // paths running at the last poll (null: not polled yet)
  let menu = null;

  const counts = (r) => Object.entries(r.segments).filter(([, n]) => n).map(([k, n]) => `${n} ${k}`).join(", ");

  function markOptions() {
    const running = new Set(runs.filter((r) => r.active).map((r) => r.path));
    for (const o of select.options) {
      if (!o.value) continue;
      if (o.dataset.label === undefined) o.dataset.label = o.textContent;
      o.textContent = (running.has(o.value) ? "● " : "") + o.dataset.label;
    }
  }

  function renderBadge() {
    const now = runs.filter((r) => r.active);
    badge.hidden = now.length === 0;
    badge.textContent = `⟳ ${now.length} running`;
    badge.title = now.map((r) => `${r.name}: ${counts(r)}`).join("\n")
      + (slots ? `\nCPU cores: ${slots.used} of ${slots.limit} in use (all decks)` : "");
    if (menu) renderMenu();
  }

  function renderMenu() {
    const now = runs.filter((r) => r.active);
    const limit = h("input", { type: "number", min: "1", max: "256", value: String(slots?.limit ?? ""), class: "runs-limit" });
    limit.addEventListener("change", async () => {
      try {
        const r = await api.post("fab/run-limit", { limit: Number(limit.value) });
        toast(`SUPREM-IV and Genius use at most ${r.limit} CPU core${r.limit === 1 ? "" : "s"}, all decks together`);
        poll();
      } catch (e) { toast(e.message, "error"); }
    });
    const cores = h("input", {
      type: "number", min: "1", max: String(geniusCores?.max ?? 64),
      value: String(geniusCores?.cores ?? ""), class: "runs-limit",
      disabled: Boolean(geniusCores?.env),
      title: geniusCores?.env
        ? "Overridden by TCAD_GENIUS_CORES environment variable"
        : "MPI processes per Genius run (saved in Open TCAD settings)",
    });
    cores.addEventListener("change", async () => {
      try {
        const r = await api.post("fab/genius-cores", { cores: Math.round(Number(cores.value)) });
        toast(`Genius will use ${r.cores} CPU core${r.cores === 1 ? "" : "s"} (MPI) per run`);
        poll();
      } catch (e) { toast(e.message, "error"); }
    });
    menu.replaceChildren(
      ...(now.length ? now.map((r) => h("div", { class: "runs-row" + (r.path === currentPath() ? " here" : "") },
        h("div", { class: "runs-text", title: r.path }, h("b", {}, r.name), h("span", { class: "muted small" }, counts(r) + " segments")),
        r.path === currentPath() ? h("span", { class: "muted small" }, "shown") : h("button", { onclick: () => { close(); openDeck(r.path); } }, "Open"),
        h("button", { title: "Stop this deck's wafers (finished nodes are kept)", onclick: async () => {
          try { await api.post("fab/stop", { path: r.path }); toast("Stopping " + r.name + "…"); } catch (e) { toast(e.message, "error"); }
        } }, "■ Stop")))
        : [h("div", { class: "muted pad" }, "No wafers are running.")]),
      h("div", { class: "runs-foot" }, h("label", { title: "A SUPREM-IV run takes one core, a Genius test as many as set below" }, "CPU cores for all decks: "), limit,
        h("span", { class: "muted small" }, slots ? ` ${slots.used} in use` : "")),
      h("div", { class: "runs-foot" }, h("label", {}, "Genius CPU cores (MPI per run): "), cores,
        h("span", { class: "muted small" }, geniusCores?.env ? " (env)" : geniusCores ? ` max ${geniusCores.max}` : "")));
  }

  function close() {
    menu?.remove();
    menu = null;
    document.removeEventListener("pointerdown", outside, true);
    document.removeEventListener("keydown", onKey, true);
  }
  const outside = (e) => { if (menu && !menu.contains(e.target) && e.target !== badge) close(); };
  const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  badge.addEventListener("click", () => {
    if (menu) { close(); return; }
    menu = h("div", { class: "runs-menu" });
    const box = badge.getBoundingClientRect();
    menu.style.top = `${box.bottom + 4}px`;
    menu.style.right = `${Math.max(8, window.innerWidth - box.right)}px`;
    document.body.append(menu);
    renderMenu();
    document.addEventListener("pointerdown", outside, true);
    document.addEventListener("keydown", onKey, true);
  });

  async function poll() {
    let r;
    try { r = await api.get("fab/runs"); } catch { return; }
    runs = r.runs;
    const limits = () => JSON.stringify([geniusCores, slots?.limit, slots3d?.limit]);
    const prev = limits();
    slots = r.slots;
    slots3d = r.slots_3d;
    geniusCores = r.genius_cores || geniusCores;
    if (limits() !== prev) onSettings?.({ geniusCores, slots, slots3d });
    const now = new Set(runs.filter((x) => x.active).map((x) => x.path));
    if (active) {
      for (const path of active) {
        if (now.has(path) || path === currentPath()) continue;   // the shown deck reports its own run
        const done = runs.find((x) => x.path === path);
        if (done) toast(`${done.name}: ${done.message || "finished"}`, done.errors ? "error" : "info", 8000);
      }
    }
    active = now;
    markOptions();
    renderBadge();
  }

  poll();
  setInterval(poll, POLL_MS);
  return { refresh: () => { markOptions(); poll(); } };
}
