// File browser (the left sidebar) and the file picker dialog, both on the server's file system.

import { h, basename } from "./util.js";
import * as api from "./api.js";

const ICON = { dir: "📁", structure: "▱", curve: "∿", other: "·" };

export class FileBrowser {
  constructor(parent, { dir = null, onOpen, filter = null, compact = false } = {}) {
    this.onOpen = onOpen;
    this.filter = filter;
    this.showAll = false;
    this.entries = [];                  // nothing listed yet (filter and "all" work before the first answer)
    this.dir = this.parent = this.home = null;
    this.pathEl = h("div", { class: "fb-path" });
    this.search = h("input", { type: "search", placeholder: "Filter…", class: "fb-search" });
    this.list = h("div", { class: "fb-list" });
    this.el = h("div", { class: "fb" + (compact ? " compact" : "") },
      h("div", { class: "fb-bar" },
        h("button", { class: "icon", title: "Up one folder", onclick: () => this.parent && this.go(this.parent) }, "↑"),
        h("button", { class: "icon", title: "Home folder", onclick: () => this.home && this.go(this.home) }, "⌂"),
        h("button", { class: "icon", title: "Reload", onclick: () => this.dir && this.go(this.dir) }, "⟳"),
        this.search,
        h("label", { class: "mini fb-all", title: "Show every file" }, h("input", { type: "checkbox", onchange: (e) => { this.showAll = e.target.checked; this.render(); } }), "all")),
      this.pathEl, this.list);
    this.search.addEventListener("input", () => this.render());
    parent.append(this.el);
    this.go(dir || localStorage.getItem("otv.dir") || "");
  }

  async go(dir) {
    const seq = (this._seq = (this._seq || 0) + 1);
    try {
      const r = await api.get("ls", dir ? { dir } : {});
      if (seq !== this._seq) return;                  // a later click is on its way
      this.dir = r.dir;
      this.parent = r.parent;
      this.home = r.home;
      this.entries = r.entries;
      localStorage.setItem("otv.dir", r.dir);
      this.pathEl.replaceChildren(...crumbs(r.dir, (p) => this.go(p)));
      this.render();
    } catch (e) {
      if (seq === this._seq) this.list.replaceChildren(h("div", { class: "muted pad" }, e.message));
    }
  }

  render() {
    const q = this.search.value.trim().toLowerCase();
    const items = this.entries.filter((e) =>
      (e.type === "dir" || this.showAll || (this.filter ? this.filter(e) : e.type !== "other"))
      && (!q || e.name.toLowerCase().includes(q)));
    this.list.replaceChildren(...items.map((e) => {
      const el = h("div", { class: `fb-item ${e.type}`, title: e.path },
        h("span", { class: "fb-ico" }, ICON[e.type] || "·"), h("span", { class: "fb-name" }, e.name),
        e.size !== null && e.type !== "dir" ? h("span", { class: "fb-size" }, size(e.size)) : null);
      el.addEventListener("click", () => {
        for (const s of this.list.querySelectorAll(".sel")) s.classList.remove("sel");
        el.classList.add("sel");
        this.selected = e;
        if (e.type === "dir") this.go(e.path);
      });
      el.addEventListener("dblclick", () => { if (e.type !== "dir") this.onOpen(e.path); });
      return el;
    }));
    if (!items.length) this.list.append(h("div", { class: "muted pad" }, q ? "No match" : "No structure or result files here"));
  }
}

function crumbs(path, go) {
  const parts = path.split("/").filter(Boolean);
  const out = [h("span", { class: "crumb", onclick: () => go("/") }, "/")];
  let acc = "";
  parts.forEach((p, i) => {
    acc += "/" + p;
    const target = acc;
    out.push(h("span", { class: "crumb", onclick: () => go(target) }, p));
    if (i < parts.length - 1) out.push(h("span", { class: "sep" }, "/"));
  });
  return out;
}

function size(n) {
  if (n < 1024) return n + " B";
  if (n < 1 << 20) return (n / 1024).toFixed(0) + " kB";
  if (n < 1 << 30) return (n / (1 << 20)).toFixed(1) + " MB";
  return (n / (1 << 30)).toFixed(2) + " GB";
}

// modal picker; resolves to a path or null
export function pickFile({ title = "Open", start = null, filter = null } = {}) {
  return new Promise((resolve) => {
    const dir = start || null;          // a file lists its folder (the server tells files from folders)
    let fb;
    const close = (v) => { modal.remove(); resolve(v); };
    const box = h("div", { class: "modal-box" },
      h("div", { class: "modal-head" }, h("b", {}, title), h("button", { class: "icon", onclick: () => close(null) }, "✕")));
    const body = h("div", { class: "modal-body" });
    box.append(body, h("div", { class: "modal-foot" },
      h("button", { onclick: () => close(null) }, "Cancel"),
      h("button", { class: "primary", onclick: () => { if (fb.selected && fb.selected.type !== "dir") close(fb.selected.path); } }, "Open")));
    const modal = h("div", { class: "modal" }, box);
    modal.addEventListener("pointerdown", (e) => { if (e.target === modal) close(null); });
    document.body.append(modal);
    fb = new FileBrowser(body, { dir, filter, onOpen: (p) => close(p) });
  });
}

export { basename };
