// The wafer flow: the DOE tree as SVG, each row level with its recipe card.
// x comes from the wafers a node holds (wafer n sits in slot n), y from the card of its cell.

const NS = "http://www.w3.org/2000/svg";
const NODE_H = 22, PAD = 18;

function el(tag, attrs = {}, text = null) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) e.setAttribute(k, v);
  if (text !== null) e.textContent = text;
  return e;
}

export class TreeView {
  constructor(svg, host, { onSelect }) {
    this.svg = svg;
    this.host = host;
    this.onSelect = onSelect;
    this.slot = 64;
    this.panX = 0;
    this.tree = null;
    this.rows = [];
    this.selected = null;
    this.marked = new Set();    // nodes picked for comparison (Ctrl+click)
    this._pan();
  }

  // rowY: centre line of each cell's card header, in the scroll content's coordinates
  render(tree, rowY, height) {
    this.tree = tree;
    this.rows = rowY;
    this.height = height;
    this.draw();
  }

  fit() {
    const n = this.tree?.wafers?.length || 1;
    const width = this.host.clientWidth - 2 * PAD;
    this.slot = Math.max(40, Math.min(140, width / n));
    this.panX = 0;
    this.draw();
  }

  zoom(factor, anchorX = null) {
    const old = this.slot;
    this.slot = Math.max(24, Math.min(260, this.slot * factor));
    if (anchorX !== null) this.panX = anchorX - ((anchorX - this.panX - PAD) * this.slot) / old - PAD;
    this.draw();
  }

  select(id) {
    this.selected = id;
    this.draw();
  }

  x(node) {
    const w = node.wafers;
    const mid = w.reduce((a, b) => a + b, 0) / w.length;
    return PAD + this.panX + (mid - 0.5) * this.slot;
  }

  related(id) {
    // the selected node, its ancestors, and the nodes below it (their wafers are all its own)
    const nodes = this.tree?.nodes || [];
    const byId = new Map(nodes.map((n) => [n.id, n]));
    const out = new Set();
    const sel = nodes.find((n) => n.id === id);
    if (!sel) return out;
    const up = [sel];                    // the parents, and a 2.5D assembly's input cuts
    while (up.length) {
      const cur = up.pop();
      if (!cur || out.has(cur.id + ":" + cur.row)) continue;
      out.add(cur.id + ":" + cur.row);
      up.push(byId.get(cur.parent), ...Object.values(cur.inputs || {}).map((i) => byId.get(i)));
    }
    const mine = new Set(sel.wafers);
    for (const n of nodes) if (n.row > sel.row && n.wafers.every((w) => mine.has(w))) out.add(n.id + ":" + n.row);
    return out;
  }

  draw() {
    const svg = this.svg, tree = this.tree;
    svg.replaceChildren();
    if (!tree) return;
    const width = Math.max(this.host.clientWidth, PAD * 2 + this.panX + (tree.wafers.length + 0.5) * this.slot);
    svg.setAttribute("width", width);
    svg.setAttribute("height", this.height);
    const guides = el("g"), edges = el("g"), nodes = el("g");
    svg.append(guides, edges, nodes);
    for (const y of this.rows) guides.append(el("line", { class: "guide", x1: 0, x2: width, y1: y, y2: y }));
    const hl = this.selected ? this.related(this.selected) : new Set();
    const pos = new Map(), at = new Map();
    for (const n of tree.nodes) {
      pos.set(n.id + ":" + n.row, { x: this.x(n), y: this.rows[n.row] });
      at.set(n.id, n.id + ":" + n.row);
    }
    const edge = (from, n, cls) => {
      const a = pos.get(at.get(from)), b = pos.get(n.id + ":" + n.row);
      if (!a || !b) return;
      const y0 = a.y + NODE_H / 2, y1 = b.y - NODE_H / 2, my = (y0 + y1) / 2;
      const on = hl.has(n.id + ":" + n.row) && hl.has(at.get(from));
      edges.append(el("path", { class: cls + (on ? " hl" : ""), d: `M${a.x},${y0} C${a.x},${my} ${b.x},${my} ${b.x},${y1}` }));
    };
    for (const n of tree.nodes) {
      if (n.parent) edge(n.parent, n, "edge");
      for (const input of Object.values(n.inputs || {})) edge(input, n, "edge input");   // the width cuts a 2.5D assembly joins
    }
    for (const n of tree.nodes) {
      const p = pos.get(n.id + ":" + n.row);
      if (p.y === undefined) continue;
      const tag = n.dim === 1 ? "1D" : n.dim === 3 ? "3D" : n.dim === 2.5 ? "2.5D" : "";
      const w = Math.max(36, n.label.length * 7 + 24) + (tag ? tag.length * 6 + 6 : 0);
      const key = n.id + ":" + n.row;
      const g = el("g", {
        class: "node" + (n.passthrough ? " pass" : "") + (n.kind === "electrical" ? " elec" : "") + (n.kind === "assembly" ? " asm" : "")
          + (n.dim === 1 ? " d1" : "") + (n.dim === 3 ? " d3" : "") + (n.dim === 2.5 ? " d25" : "")
          + (tree.wafers[n.wafers[0] - 1]?.input && n.wafers.every((w) => tree.wafers[w - 1]?.input) ? " input" : "") + (this.selected === n.id ? " sel" : "") + (hl.has(key) ? " hl" : "")
          + (this.marked.has(n.id) ? " mark" : "") + (n.changed ? " changed" : ""),
        transform: `translate(${p.x - w / 2},${p.y - NODE_H / 2})`,
      });
      const cell = n.row < tree.flow.cells.length ? tree.flow.cells[n.row] : n.row === tree.assembly?.index ? tree.assembly : tree.electrical;
      const feeds = [...new Set(n.wafers.flatMap((w) => tree.wafers[w - 1]?.input_of || []))];
      const inputNames = Object.keys(n.inputs || {});
      const tip = `Wafers ${n.label} · ${cell.title}${n.genius ? ` (${n.genius})` : ""}`
        + (n.dim === 1 ? " · 1D (column)" : n.dim === 3 ? " · 3D (process3d)" : "")
        + (n.kind === "assembly" ? (inputNames.length ? ` · joins ${inputNames.join(", ")} to the base cut (2.5D)` : " · extrudes the base cut into 3D (2.5D)") : n.dim === 2.5 ? " · 2.5D" : "")
        + (feeds.length ? `\na width cut of 2.5D wafer ${feeds.join(", ")}` : "")
        + `\nstatus: ${n.status}` + (n.passthrough ? "\nno process step for these wafers here" : "")
        + (n.changed ? "\nchanged since it ran: the deck, its input files or the SUPREM-IV settings are not the ones of its result" : "");
      g.append(el("title", {}, tip));
      g.append(el("rect", { width: w, height: NODE_H, rx: 11 }));
      g.append(el("circle", { class: "dot st-" + (n.changed ? "changed" : n.status), cx: 11, cy: NODE_H / 2, r: 4 }));
      g.append(el("text", { x: 20, y: NODE_H / 2 + 4 }, n.label));
      if (tag) g.append(el("text", { class: "d3tag", x: w - tag.length * 6 - 10, y: NODE_H / 2 + 4 }, tag));
      g.addEventListener("click", (e) => { e.stopPropagation(); this.onSelect(n, e); });
      nodes.append(g);
    }
  }

  _pan() {
    const host = this.host;
    let start = null;
    host.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || e.target.closest(".node")) return;
      start = { x: e.clientX, pan: this.panX, moved: false };
      host.setPointerCapture(e.pointerId);
    });
    host.addEventListener("pointermove", (e) => {
      if (!start) return;
      const dx = e.clientX - start.x;
      if (Math.abs(dx) > 3) { start.moved = true; host.classList.add("panning"); }
      this.panX = start.pan + dx;
      this.draw();
    });
    const end = (e) => {
      if (start && !start.moved && !e.target.closest?.(".node")) this.onSelect(null);
      start = null;
      host.classList.remove("panning");
    };
    host.addEventListener("pointerup", end);
    host.addEventListener("pointercancel", () => { start = null; host.classList.remove("panning"); });
    host.addEventListener("wheel", (e) => {
      if (e.ctrlKey) {
        e.preventDefault();
        const r = host.getBoundingClientRect();
        this.zoom(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - r.left);
      } else if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
        e.preventDefault();
        this.panX -= e.shiftKey ? e.deltaY : e.deltaX;
        this.draw();
      }
    }, { passive: false });
  }
}
