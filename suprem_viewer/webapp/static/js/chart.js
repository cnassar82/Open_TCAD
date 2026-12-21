// Line chart on a 2D canvas: linear / log axes, box zoom (drag), pan (right drag or shift drag),
// wheel zoom, double click to reset, hover readout of every series at the cursor, legend that
// toggles series, and background bands (the materials a profile line crosses).

import { theme, fitCanvas, roundRect } from "./overlay.js";
import { niceTicks, tickLabel, fmt, fmtSci, rafThrottle, decades } from "./util.js";

export const SERIES_COLOURS = ["#2563eb", "#dc2626", "#16a34a", "#9333ea", "#ea580c", "#0891b2", "#db2777", "#65a30d", "#475569", "#ca8a04"];
// High-contrast overlay colours legible on both dark (#0f1218) and light (#ffffff) plot backgrounds.
export const OVERLAY_COLOURS = ["#f59e0b", "#ec4899", "#22c55e", "#06b6d4", "#a855f7", "#ef4444"];

export class Chart {
  constructor(parent, { onHover } = {}) {
    this.el = document.createElement("div");
    this.el.className = "chart";
    this.c = document.createElement("canvas");
    this.el.append(this.c);
    parent.append(this.el);
    this.ctx = this.c.getContext("2d");
    this.series = [];
    this.bands = [];
    this.xlog = false;
    this.ylog = false;
    this.xlabel = "";
    this.ylabel = "";
    this.title = "";
    this.view = null;
    this.hover = null;
    this.onHover = onHover || (() => {});
    this.render = rafThrottle(() => this._draw());
    this.ro = new ResizeObserver(() => { fitCanvas(this.c, this.el.clientWidth, this.el.clientHeight); this.render(); });
    this.ro.observe(this.el);
    this._events();
  }

  destroy() {
    this.ro.disconnect();
    this.destroyed = true;
    this.c.width = this.c.height = 1;
  }

  set(opts) {
    Object.assign(this, opts);
    if (opts.series || opts.xlog !== undefined || opts.ylog !== undefined) {
      if (!opts.keepView) this.view = null;
    }
    this.render();
  }

  _tx(v, log) { return log ? (v > 0 ? Math.log10(v) : NaN) : v; }

  _auto() {
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const s of this.series) {
      if (s.hidden) continue;
      for (let i = 0; i < s.x.length; i++) {
        const x = this._tx(s.x[i], this.xlog), y = this._tx(s.y[i], this.ylog);
        if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
        if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
      }
    }
    if (this.xFixed) {
      // a fixed x range (a profile line's length); on a log axis its non-positive start is left out
      const a = this._tx(this.xFixed[0], this.xlog), b = this._tx(this.xFixed[1], this.xlog);
      if (Number.isFinite(b)) { x1 = b; if (Number.isFinite(a)) x0 = a; else if (!(x0 < x1)) x0 = x1 - 1; }
    }
    if (!(x1 >= x0)) { x0 = 0; x1 = 1; }
    if (!(y1 >= y0)) { y0 = 0; y1 = 1; }
    if (x1 === x0) { x0 -= 0.5; x1 += 0.5; }
    if (y1 === y0) { const d = Math.abs(y0) * 0.1 || 0.5; y0 -= d; y1 += d; }
    const py = (y1 - y0) * 0.05;
    return { x0, x1, y0: y0 - py, y1: y1 + py };
  }

  plotRect() {
    const W = this.el.clientWidth, H = this.el.clientHeight;
    return { x: 70, y: this.title ? 30 : 14, w: Math.max(W - 70 - 18, 10), h: Math.max(H - (this.title ? 30 : 14) - 46, 10) };
  }

  sx(v) { const p = this.plotRect(), V = this.view; return p.x + ((this._tx(v, this.xlog) - V.x0) / (V.x1 - V.x0)) * p.w; }
  sy(v) { const p = this.plotRect(), V = this.view; return p.y + p.h - ((this._tx(v, this.ylog) - V.y0) / (V.y1 - V.y0)) * p.h; }

  // data -> screen with the layout read once (for loops over many points)
  _mappers() {
    const p = this.plotRect(), V = this.view, xl = this.xlog, yl = this.ylog;
    const fx = p.w / (V.x1 - V.x0), fy = p.h / (V.y1 - V.y0);
    return [(v) => p.x + ((xl ? (v > 0 ? Math.log10(v) : NaN) : v) - V.x0) * fx,
      (v) => p.y + p.h - ((yl ? (v > 0 ? Math.log10(v) : NaN) : v) - V.y0) * fy];
  }

  // a view is usable when both spans are finite, positive and resolvable in double precision
  _okView(V) {
    const ok = (a, b, log) => Number.isFinite(a) && Number.isFinite(b) && b > a
      && b - a > 1e-12 * Math.max(Math.abs(a), Math.abs(b), 1e-300) && (log ? b - a < 400 : b - a < 1e300);
    return ok(V.x0, V.x1, this.xlog) && ok(V.y0, V.y1, this.ylog);
  }
  inv(X, Y) {
    const p = this.plotRect(), V = this.view;
    const x = V.x0 + ((X - p.x) / p.w) * (V.x1 - V.x0), y = V.y0 + ((p.y + p.h - Y) / p.h) * (V.y1 - V.y0);
    return [this.xlog ? Math.pow(10, x) : x, this.ylog ? Math.pow(10, y) : y, x, y];
  }

  _ticks(lo, hi, log, n) {
    if (log) {
      const out = [];
      const step = Math.max(1, Math.ceil((hi - lo) / n));
      for (const d of decades(Math.ceil(lo), Math.floor(hi), step)) out.push({ v: d, text: `1e${d}` });
      if (out.length < 2) return niceTicks(lo, hi, n).map((d) => ({ v: d, text: fmtSci(Math.pow(10, d), 2) }));
      return out;
    }
    const t = niceTicks(lo, hi, n);
    const st = t.length > 1 ? t[1] - t[0] : 1;
    return t.map((v) => ({ v, text: tickLabel(v, st) }));
  }

  _draw() {
    if (this.destroyed) return;
    const ctx = this.ctx, th = theme(), dpr = window.devicePixelRatio || 1;
    const W = this.el.clientWidth, H = this.el.clientHeight;
    if (W && H) fitCanvas(this.c, W, H);                  // devicePixelRatio may change
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = th.bg;
    ctx.fillRect(0, 0, W, H);
    if (!this.view) this.view = this._auto();
    const p = this.plotRect(), V = this.view;
    ctx.font = th.font;
    // bands
    for (const b of this.bands) {
      // on a log x axis a band starting at or below 0 starts at the left edge
      const sa = this.xlog && b.x0 <= 0 ? p.x : this.sx(b.x0);
      const a = Math.max(p.x, sa), c = Math.min(p.x + p.w, this.sx(b.x1));
      if (!(c > a)) continue;
      ctx.globalAlpha = 0.16;
      ctx.fillStyle = b.colour;
      ctx.fillRect(a, p.y, c - a, p.h);
      ctx.globalAlpha = 0.7;
      ctx.fillStyle = th.muted;
      if (c - a > 40) { ctx.textAlign = "center"; ctx.textBaseline = "top"; ctx.fillText(b.label, (a + c) / 2, p.y + 4); }
      ctx.globalAlpha = 1;
    }
    // grid + ticks
    const xt = this._ticks(V.x0, V.x1, this.xlog, Math.max(2, Math.floor(p.w / 90)));
    const yt = this._ticks(V.y0, V.y1, this.ylog, Math.max(2, Math.floor(p.h / 50)));
    ctx.strokeStyle = th.grid;
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (const t of xt) { const X = p.x + ((t.v - V.x0) / (V.x1 - V.x0)) * p.w; ctx.moveTo(X, p.y); ctx.lineTo(X, p.y + p.h); }
    for (const t of yt) { const Y = p.y + p.h - ((t.v - V.y0) / (V.y1 - V.y0)) * p.h; ctx.moveTo(p.x, Y); ctx.lineTo(p.x + p.w, Y); }
    ctx.stroke();
    ctx.fillStyle = th.fg;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (const t of xt) ctx.fillText(t.text, p.x + ((t.v - V.x0) / (V.x1 - V.x0)) * p.w, p.y + p.h + 6);
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (const t of yt) ctx.fillText(t.text, p.x - 6, p.y + p.h - ((t.v - V.y0) / (V.y1 - V.y0)) * p.h);
    ctx.fillStyle = th.muted;
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.fillText(this.xlabel, p.x + p.w / 2, H - 4);
    ctx.save();
    ctx.translate(13, p.y + p.h / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textBaseline = "middle";
    ctx.fillText(this.ylabel, 0, 0);
    ctx.restore();
    if (this.title) {
      ctx.fillStyle = th.fg;
      ctx.textAlign = "left";
      ctx.textBaseline = "top";
      ctx.font = "600 " + th.font;
      ctx.fillText(this.title, p.x, 8);
      ctx.font = th.font;
    }
    // series
    ctx.save();
    ctx.beginPath();
    ctx.rect(p.x, p.y, p.w, p.h);
    ctx.clip();
    const [mx, my] = this._mappers();
    for (const s of this.series) {
      if (s.hidden) continue;
      ctx.strokeStyle = s.colour;
      ctx.fillStyle = s.colour;
      ctx.lineWidth = s.width || 1.8;
      ctx.setLineDash(s.dash || []);
      if (!s.marker || s.line) {
        ctx.beginPath();
        let pen = false;
        for (let i = 0; i < s.x.length; i++) {
          const X = mx(s.x[i]), Y = my(s.y[i]);
          if (!Number.isFinite(X) || !Number.isFinite(Y)) { pen = false; continue; }
          if (pen) ctx.lineTo(X, Y); else ctx.moveTo(X, Y);
          pen = true;
        }
        ctx.stroke();
      }
      if (s.marker) {
        ctx.setLineDash([]);
        ctx.lineWidth = 1.6;
        for (let i = 0; i < s.x.length; i++) {
          const X = mx(s.x[i]), Y = my(s.y[i]);
          if (!Number.isFinite(X) || !Number.isFinite(Y)) continue;
          ctx.beginPath();
          ctx.arc(X, Y, 3.4, 0, 2 * Math.PI);
          ctx.stroke();
        }
      }
    }
    ctx.setLineDash([]);
    // hover
    if (this.hover) {
      ctx.strokeStyle = th.muted;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(this.hover.X, p.y);
      ctx.lineTo(this.hover.X, p.y + p.h);
      ctx.stroke();
      for (const r of this.hover.rows) {
        ctx.fillStyle = r.colour;
        ctx.beginPath();
        ctx.arc(r.X, r.Y, 3.5, 0, 2 * Math.PI);
        ctx.fill();
      }
    }
    if (this.drag && this.drag.box) {
      const d = this.drag;
      ctx.strokeStyle = th.accent;
      ctx.setLineDash([4, 3]);
      ctx.strokeRect(Math.min(d.X0, d.X1), Math.min(d.Y0, d.Y1), Math.abs(d.X1 - d.X0), Math.abs(d.Y1 - d.Y0));
    }
    ctx.restore();
    ctx.strokeStyle = th.frame;
    ctx.strokeRect(p.x + 0.5, p.y + 0.5, p.w - 1, p.h - 1);
    this._legend(ctx, p, th);
    if (this.hover && this.hover.rows.length) this._tooltip(ctx, p, th);
  }

  _legend(ctx, p, th) {
    const items = this.series.filter((s) => s.label && !s.nolegend);
    this.legendBoxes = [];
    if (!items.length) return;
    ctx.font = th.font;
    const lh = 17, pad = 8, sw = 22;
    const w = Math.min(Math.max(...items.map((s) => ctx.measureText(s.label).width)) + sw + pad * 3, p.w * 0.6);
    const h = items.length * lh + pad;
    const x = p.x + p.w - w - 8, y = p.y + 8;
    ctx.fillStyle = th.panel;
    ctx.strokeStyle = th.frame;
    roundRect(ctx, x, y, w, h, 6);
    ctx.fill();
    ctx.stroke();
    ctx.textBaseline = "middle";
    ctx.textAlign = "left";
    items.forEach((s, i) => {
      const yy = y + pad / 2 + i * lh + lh / 2;
      ctx.globalAlpha = s.hidden ? 0.35 : 1;
      ctx.strokeStyle = s.colour;
      ctx.lineWidth = 2;
      ctx.setLineDash(s.dash || []);
      ctx.beginPath();
      if (s.marker && !s.line) { ctx.arc(x + pad + sw / 2, yy, 3.2, 0, 2 * Math.PI); }
      else { ctx.moveTo(x + pad, yy); ctx.lineTo(x + pad + sw, yy); }
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = th.fg;
      ctx.fillText(s.label, x + pad * 2 + sw, yy, w - sw - pad * 3);
      ctx.globalAlpha = 1;
      this.legendBoxes.push({ x, y: yy - lh / 2, w, h: lh, s });
    });
  }

  _tooltip(ctx, p, th) {
    const rows = this.hover.rows;
    ctx.font = th.font;
    const lines = [`x = ${fmt(this.hover.x, 5)}`, ...rows.map((r) => `${r.label}: ${r.text}`)];
    const w = Math.max(...lines.map((l) => ctx.measureText(l).width)) + 18;
    const h = lines.length * 16 + 8;
    let x = this.hover.X + 14;
    if (x + w > p.x + p.w) x = this.hover.X - w - 14;
    const y = p.y + p.h - h - 8;
    ctx.fillStyle = th.panel;
    ctx.strokeStyle = th.frame;
    roundRect(ctx, x, y, w, h, 6);
    ctx.fill();
    ctx.stroke();
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    lines.forEach((l, i) => {
      ctx.fillStyle = i === 0 ? th.muted : rows[i - 1].colour;
      ctx.fillText(l, x + 9, y + 5 + i * 16);
    });
  }

  _hoverAt(X, Y) {
    const p = this.plotRect();
    if (X < p.x || X > p.x + p.w || Y < p.y || Y > p.y + p.h) { this.hover = null; return; }
    const [x, , tx] = this.inv(X, Y);
    const rows = [];
    for (const s of this.series) {
      if (s.hidden || !s.x.length) continue;
      // nearest sample in x (series need not be sorted)
      let best = -1, bd = Infinity;
      for (let i = 0; i < s.x.length; i++) {
        const v = this._tx(s.x[i], this.xlog);
        const d = Math.abs(v - tx);
        if (d < bd && Number.isFinite(this._tx(s.y[i], this.ylog))) { bd = d; best = i; }
      }
      if (best < 0) continue;
      const pxDist = Math.abs(this.sx(s.x[best]) - X);
      if (pxDist > 40) continue;
      rows.push({ label: s.label || "", colour: s.colour, X: this.sx(s.x[best]), Y: this.sy(s.y[best]),
        text: s.format ? s.format(s.y[best]) : (Math.abs(s.y[best]) >= 1e5 || (Math.abs(s.y[best]) < 1e-3 && s.y[best] !== 0) ? fmtSci(s.y[best], 4) : fmt(s.y[best], 5)) });
    }
    this.hover = { X, x, rows };
    this.onHover(this.hover);
  }

  _events() {
    const el = this.c;
    el.addEventListener("contextmenu", (e) => e.preventDefault());
    el.addEventListener("pointerdown", (e) => {
      if (!this.view) return;
      const r = el.getBoundingClientRect(), X = e.clientX - r.left, Y = e.clientY - r.top;
      const hit = (this.legendBoxes || []).find((b) => X >= b.x && X <= b.x + b.w && Y >= b.y && Y <= b.y + b.h);
      if (hit && e.button === 0) { hit.s.hidden = !hit.s.hidden; this.render(); return; }
      el.setPointerCapture(e.pointerId);
      this.drag = { X0: X, Y0: Y, X1: X, Y1: Y, box: e.button === 0 && !e.shiftKey, view: { ...this.view } };
    });
    el.addEventListener("pointermove", (e) => {
      const r = el.getBoundingClientRect(), X = e.clientX - r.left, Y = e.clientY - r.top;
      const d = this.drag;
      if (d) {
        d.X1 = X; d.Y1 = Y;
        if (!d.box) {
          const p = this.plotRect(), V = d.view;
          const dx = ((X - d.X0) / p.w) * (V.x1 - V.x0), dy = ((Y - d.Y0) / p.h) * (V.y1 - V.y0);
          const nv = { x0: V.x0 - dx, x1: V.x1 - dx, y0: V.y0 + dy, y1: V.y1 + dy };
          if (this._okView(nv)) this.view = nv;
        }
        this.render();
        return;
      }
      const had = !!(this.hover && this.hover.rows && this.hover.rows.length);
      this._hoverAt(X, Y);
      const has = !!(this.hover && this.hover.rows && this.hover.rows.length);
      if (had || has) this.render();      // nothing to redraw when no readout shows or showed
    });
    el.addEventListener("pointerleave", () => { this.hover = null; this.render(); });
    el.addEventListener("pointercancel", () => { this.drag = null; this.render(); });
    el.addEventListener("pointerup", () => {
      const d = this.drag;
      this.drag = null;
      if (d && d.box && Math.abs(d.X1 - d.X0) > 6 && Math.abs(d.Y1 - d.Y0) > 6) {
        const a = this.inv(Math.min(d.X0, d.X1), Math.max(d.Y0, d.Y1)), b = this.inv(Math.max(d.X0, d.X1), Math.min(d.Y0, d.Y1));
        const nv = { x0: a[2], x1: b[2], y0: a[3], y1: b[3] };
        if (this._okView(nv)) this.view = nv;
      }
      this.render();
    });
    el.addEventListener("wheel", (e) => {
      e.preventDefault();
      if (!this.view) return;
      const r = el.getBoundingClientRect(), X = e.clientX - r.left, Y = e.clientY - r.top;
      const [, , tx, ty] = this.inv(X, Y);
      const f = Math.exp(e.deltaY * (e.deltaMode ? 0.05 : 0.0015));
      const V = this.view;
      const zx = !e.altKey, zy = !e.ctrlKey || e.altKey;
      const nv = {
        x0: zx ? tx + (V.x0 - tx) * f : V.x0, x1: zx ? tx + (V.x1 - tx) * f : V.x1,
        y0: zy ? ty + (V.y0 - ty) * f : V.y0, y1: zy ? ty + (V.y1 - ty) * f : V.y1,
      };
      if (this._okView(nv)) this.view = nv;          // no zoom to nothing or to infinity
      this.render();
    }, { passive: false });
    el.addEventListener("dblclick", () => { this.view = null; this.render(); });
  }

  resetView() { this.view = null; this.render(); }

  toCanvas() {
    const h = this.hover;
    this.hover = null;
    this._draw();
    const c = document.createElement("canvas");
    c.width = this.c.width;
    c.height = this.c.height;
    c.getContext("2d").drawImage(this.c, 0, 0);
    this.hover = h;
    this.render();
    return c;
  }
}
