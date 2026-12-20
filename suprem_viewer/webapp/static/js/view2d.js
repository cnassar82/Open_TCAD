// 2D structure view: WebGL triangles (material colours or a field through a colour table), mesh
// edges, and a canvas layer for axes, colour bar, legend, contour lines and the interactive tools.
//
// Tools: pan (drag), zoom box, line (profile), x-range (thicknesses). Wheel zooms about the cursor,
// right/middle drag pans in every tool, double click fits the structure.

import { program, buffer, attrib, lutTexture, dataTexture, LUT_GLSL } from "./glutil.js";
import { lut } from "./colormaps.js";
import { theme, drawColorbar, drawLegend, fitCanvas } from "./overlay.js";
import { niceTicks, tickLabel, hexToRgb, rafThrottle } from "./util.js";

const VS = `#version 300 es
in vec2 a_pos; in float a_t; in float a_reg;
uniform vec4 u_xf;
out float v_t; flat out int v_reg;
void main() {
  v_t = a_t; v_reg = int(a_reg + 0.5);
  gl_Position = vec4(a_pos.x * u_xf.x + u_xf.z, a_pos.y * u_xf.y + u_xf.w, 0.0, 1.0);
}`;
const FS = `#version 300 es
precision highp float;
in float v_t; flat in int v_reg;
uniform sampler2D u_regs; uniform int u_mode; uniform float u_alpha;
${LUT_GLSL}
out vec4 o;
void main() {
  vec4 rc = texelFetch(u_regs, ivec2(v_reg, 0), 0);
  if (rc.a < 0.01) discard;
  vec4 c = (u_mode == 0 || rc.a < 0.7) ? vec4(rc.rgb, 1.0) : lutColour(v_t);
  o = vec4(c.rgb, u_alpha);
}`;
const LVS = `#version 300 es
in vec2 a_pos; uniform vec4 u_xf;
void main() { gl_Position = vec4(a_pos.x * u_xf.x + u_xf.z, a_pos.y * u_xf.y + u_xf.w, 0.0, 1.0); }`;
const LFS = `#version 300 es
precision highp float; uniform vec4 u_col; out vec4 o; void main() { o = u_col; }`;

export class View2D {
  constructor(parent, { onHover, onTool, onView } = {}) {
    this.el = document.createElement("div");
    this.el.className = "plot2d";
    this.glc = document.createElement("canvas");
    this.ov = document.createElement("canvas");
    this.ov.className = "overlay";
    this.el.append(this.glc, this.ov);
    parent.append(this.el);
    this.gl = this.glc.getContext("webgl2", { antialias: true, preserveDrawingBuffer: true, alpha: false });
    this.glc.addEventListener("webglcontextlost", (e) => {
      e.preventDefault();
      if (this.lost) return;
      this.lost = true;
      const note = document.createElement("div");
      note.className = "gl-lost";
      note.textContent = "The graphics card dropped this view. Reload the page (F5) to draw it again.";
      this.el.append(note);
      window.dispatchEvent(new CustomEvent("otv-webgl-lost", { detail:
        "The graphics card dropped this view (WebGL context lost). Reload the page (F5) to draw it again." }));
    });
    if (!this.gl) throw new Error("WebGL2 is not available in this browser");
    this.ctx = this.ov.getContext("2d");
    this.onHover = onHover || (() => {});
    this.onTool = onTool || (() => {});
    this.onView = onView || (() => {});
    this.prog = program(this.gl, VS, FS);
    this.lprog = program(this.gl, LVS, LFS);
    this.lutTex = lutTexture(this.gl, lut("viridis"));
    this.regTex = null;
    this.mode = 0;              // 0 material, 1 field
    this.scale = null;          // colour scale (field mode)
    this.showMesh = false;
    this.yStretch = 1;
    this.yDown = true;
    this.labels = ["x (µm)", "y (µm)"];
    this.overlays = [];         // {kind:"segments", data, colour, width, dash} | {kind:"line", ...}
    this.legend = [];
    this.tool = "pan";
    this.view = null;
    this.drag = null;
    this.margin = { l: 62, r: 20, t: 12, b: 42 };
    this.render = rafThrottle(() => this._draw());
    this.ro = new ResizeObserver(() => this._resize());
    this.ro.observe(this.el);
    this._events();
  }

  // ---------------------------------------------------------------- data
  setMesh(points, triangles, triRegion, regions, { yDown = true, labels } = {}) {
    const gl = this.gl;
    const m = triangles.length / 3;
    this.m = m;
    this.points = points;
    this.triangles = triangles;
    this.triRegion = triRegion;
    const pos = new Float32Array(m * 6);
    const reg = new Float32Array(m * 3);
    this.slot = new Map(regions.map((r, i) => [r.id, i]));
    for (let t = 0; t < m; t++) {
      for (let k = 0; k < 3; k++) {
        const n = triangles[3 * t + k];
        pos[6 * t + 2 * k] = points[2 * n];
        pos[6 * t + 2 * k + 1] = points[2 * n + 1];
        reg[3 * t + k] = this.slot.get(triRegion[t]) ?? 0;
      }
    }
    this.cornerPos = pos;
    // a re-cut replaces the mesh: free the previous GPU buffers first
    for (const b of [this.posBuf, this.regBuf, this.tBuf, this.edgeBuf]) if (b) gl.deleteBuffer(b);
    this.posBuf = buffer(gl, pos);
    this.regBuf = buffer(gl, reg);
    this.tBuf = buffer(gl, new Float32Array(m * 3), null, gl.DYNAMIC_DRAW);
    // unique edges for the mesh overlay
    const seen = new Set();
    const edges = [];
    const nv = points.length / 2;
    for (let t = 0; t < m; t++) {
      for (let k = 0; k < 3; k++) {
        const a = triangles[3 * t + k], b = triangles[3 * t + (k + 1) % 3];
        const key = a < b ? a * nv + b : b * nv + a;        // < 2^53 for any mesh
        if (seen.has(key)) continue;
        seen.add(key);
        edges.push(points[2 * a], points[2 * a + 1], points[2 * b], points[2 * b + 1]);
      }
    }
    this.nEdges = edges.length / 4;
    this.edgeBuf = buffer(gl, new Float32Array(edges));
    this.regions = regions;
    this.setRegionStyle(regions.map(() => ({ visible: true, field: true })));
    this.yDown = yDown;
    if (labels) this.labels = labels;
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (let i = 0; i < points.length; i += 2) {
      const x = points[i], y = points[i + 1];
      if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
    if (!(x1 >= x0)) { x0 = 0; x1 = 1; }       // no points: an empty unit frame
    if (!(y1 >= y0)) { y0 = 0; y1 = 1; }
    this.bounds = [x0, x1, y0, y1];
    this._buildGrid();
    this.view = null;
    this.render();
  }

  // per region: {visible, field} (field false: material colour even in field mode, e.g. metals)
  setRegionStyle(styles) {
    const n = this.regions.length;
    const data = new Uint8Array(Math.max(n, 1) * 4);
    this.regions.forEach((r, i) => {
      const [cr, cg, cb] = hexToRgb(r.colour);
      data[4 * i] = cr * 255; data[4 * i + 1] = cg * 255; data[4 * i + 2] = cb * 255;
      const s = styles[i] || { visible: true, field: true };
      data[4 * i + 3] = !s.visible ? 0 : s.field ? 255 : 100;   // 100: material colour even in field mode
    });
    this.regionStyles = styles;
    this.regTex = dataTexture(this.gl, data, Math.max(n, 1), this.regTex);
    this.render();
  }

  // colour coordinates per corner (Float32Array M*3) and their scale; null -> material colours
  setColours(tCorner, scale) {
    const gl = this.gl;
    this.scale = scale;
    const mode = tCorner ? 1 : 0;
    const refit = mode !== this.mode && !this.userView;     // the colour bar takes plot width
    this.mode = mode;
    if (refit && this.view) this.fit();
    if (tCorner) {
      gl.bindBuffer(gl.ARRAY_BUFFER, this.tBuf);
      gl.bufferData(gl.ARRAY_BUFFER, tCorner, gl.DYNAMIC_DRAW);
      lutTexture(gl, lut(scale.cmap), this.lutTex);
    }
    this.render();
  }

  setOverlays(list) { this.overlays = list; this.render(); }
  setLegend(items) { this.legend = items; this.render(); }
  setTool(t) { this.tool = t; this.el.dataset.tool = t; }

  // the full-height (v) or full-width (h) line through (wx, wy), top to bottom / left to right
  _axisLine(d, wx, wy) {
    const [x0, x1, y0, y1] = this.bounds;
    const top = this.yDown ? y0 : y1, bottom = this.yDown ? y1 : y0;
    if (d.axis === "v") Object.assign(d, { x0: wx, x1: wx, y0: top, y1: bottom });
    else Object.assign(d, { x0, x1, y0: wy, y1: wy });
  }

  // ---------------------------------------------------------------- geometry helpers
  plotRect() {
    const W = this.el.clientWidth, H = this.el.clientHeight;
    const r = this.margin.r + (this.mode ? 96 : 0);
    return { x: this.margin.l, y: this.margin.t, w: Math.max(W - this.margin.l - r, 10), h: Math.max(H - this.margin.t - this.margin.b, 10) };
  }

  fit() {
    if (!this.bounds) return;
    const p = this.plotRect();
    const [x0, x1, y0, y1] = this.bounds;
    const bw = Math.max(x1 - x0, 1e-9), bh = Math.max((y1 - y0) * this.yStretch, 1e-9);
    // a pane squeezed to almost nothing still gets a positive, finite scale
    const s = 0.96 * Math.max(Math.min(p.w / bw, p.h / bh), 1e-6);
    this.view = { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, s };
    this.userView = false;          // keep fitting on resize until the user pans or zooms
    this.render();
    this.onView(this.view);
  }

  // free the GPU memory and the WebGL context now (Chrome keeps only ~16 contexts per page)
  destroy() {
    this.ro.disconnect();
    const gl = this.gl;
    if (gl && !gl.isContextLost()) {
      for (const b of [this.posBuf, this.regBuf, this.tBuf, this.edgeBuf]) if (b) gl.deleteBuffer(b);
      for (const x of [this.lutTex, this.regTex]) if (x) gl.deleteTexture(x);
      gl.deleteProgram(this.prog.p);
      gl.deleteProgram(this.lprog.p);
      const ext = gl.getExtension("WEBGL_lose_context");
      this.lost = true;                 // no message: this loss is on purpose
      if (ext) ext.loseContext();
    }
    this.glc.width = this.glc.height = 1;
    this.ov.width = this.ov.height = 1;
  }

  setView(v) { this.view = { ...v, s: this._limitScale(v.s) }; this.userView = true; this.render(); }

  // zoom stays between 1/1000 of the structure in view and a window 1e-6 of its size
  _limitScale(s) {
    if (!this.bounds) return s;
    const p = this.plotRect(), [x0, x1, y0, y1] = this.bounds;
    const size = Math.max(x1 - x0, (y1 - y0) * this.yStretch, 1e-9);
    const px = Math.max(Math.min(p.w, p.h), 1);
    const lo = px / (size * 1e3), hi = px / (size * 1e-6);
    return Number.isFinite(s) && s > 0 ? Math.min(Math.max(s, lo), hi) : lo * 1e3;
  }

  toScreen(x, y) {
    return this._screenFn()(x, y);
  }

  // world -> screen with the layout read once (for loops over many points)
  _screenFn() {
    const p = this.plotRect(), v = this.view, d = this.yDown ? 1 : -1;
    const ox = p.x + p.w / 2 - v.cx * v.s, sy = d * v.s * this.yStretch, oy = p.y + p.h / 2 - v.cy * sy, sx = v.s;
    return (x, y) => [ox + x * sx, oy + y * sy];
  }

  toWorld(X, Y) {
    const p = this.plotRect(), v = this.view, d = this.yDown ? 1 : -1;
    return [v.cx + (X - p.x - p.w / 2) / v.s, v.cy + d * (Y - p.y - p.h / 2) / (v.s * this.yStretch)];
  }

  // ---------------------------------------------------------------- point location
  _buildGrid() {
    const [x0, x1, y0, y1] = this.bounds;
    const m = this.m;
    const n = Math.max(1, Math.round(Math.sqrt(m / 2)));
    const gw = n, gh = n;
    const fx = gw / Math.max(x1 - x0, 1e-12), fy = gh / Math.max(y1 - y0, 1e-12);
    const cell = (x, y) => [Math.min(gw - 1, Math.max(0, Math.floor((x - x0) * fx))), Math.min(gh - 1, Math.max(0, Math.floor((y - y0) * fy)))];
    const count = new Uint32Array(gw * gh + 1);
    const P = this.cornerPos;
    const box = new Int32Array(m * 4);
    for (let t = 0; t < m; t++) {
      const xs = [P[6 * t], P[6 * t + 2], P[6 * t + 4]], ys = [P[6 * t + 1], P[6 * t + 3], P[6 * t + 5]];
      const [i0, j0] = cell(Math.min(...xs), Math.min(...ys));
      const [i1, j1] = cell(Math.max(...xs), Math.max(...ys));
      box.set([i0, j0, i1, j1], 4 * t);
      for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) count[j * gw + i + 1]++;
    }
    for (let k = 1; k < count.length; k++) count[k] += count[k - 1];
    const fill = count.slice();
    const items = new Int32Array(count[count.length - 1]);
    for (let t = 0; t < m; t++) {
      const [i0, j0, i1, j1] = box.subarray(4 * t, 4 * t + 4);
      for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) items[fill[j * gw + i]++] = t;
    }
    this.grid = { x0, y0, fx, fy, gw, gh, start: count, items };
  }

  // {tri, w: [w0, w1, w2]} of the triangle containing (x, y), or null
  locate(x, y) {
    const g = this.grid;
    if (!g) return null;
    let i = Math.floor((x - g.x0) * g.fx), j = Math.floor((y - g.y0) * g.fy);
    if (i === g.gw && x <= g.x0 + g.gw / g.fx * (1 + 1e-12)) i = g.gw - 1;     // on the right / bottom edge
    if (j === g.gh && y <= g.y0 + g.gh / g.fy * (1 + 1e-12)) j = g.gh - 1;
    if (i < 0 || j < 0 || i >= g.gw || j >= g.gh) return null;
    const P = this.cornerPos;
    for (let k = g.start[j * g.gw + i]; k < g.start[j * g.gw + i + 1]; k++) {
      const t = g.items[k];
      if (this.regionStyles && this.regionStyles[this.slot.get(this.triRegion[t])]?.visible === false) continue;
      const ax = P[6 * t], ay = P[6 * t + 1], bx = P[6 * t + 2], by = P[6 * t + 3], cx = P[6 * t + 4], cy = P[6 * t + 5];
      const den = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay);
      if (den === 0) continue;
      const l1 = ((x - ax) * (cy - ay) - (cx - ax) * (y - ay)) / den;
      const l2 = ((bx - ax) * (y - ay) - (x - ax) * (by - ay)) / den;
      const l0 = 1 - l1 - l2;
      const e = -1e-9;
      if (l0 >= e && l1 >= e && l2 >= e) return { tri: t, w: [l0, l1, l2] };
    }
    return null;
  }

  // ---------------------------------------------------------------- drawing
  _resize() {
    const W = this.el.clientWidth, H = this.el.clientHeight;
    if (!W || !H) return;
    fitCanvas(this.glc, W, H);
    fitCanvas(this.ov, W, H);
    const p = this.plotRect();
    if (!this.view || !this.userView) this.fit();
    else if (this._plot && this._plot.w > 0 && this._plot.h > 0) {
      // a zoomed view keeps the region it shows when the pane changes size (maximize / restore)
      this.view.s = this._limitScale(this.view.s * Math.min(p.w / this._plot.w, p.h / this._plot.h));
    }
    this._plot = { w: p.w, h: p.h };
    this.render();
  }

  _xf() {
    const p = this.plotRect(), v = this.view, d = this.yDown ? 1 : -1;
    const sx = (2 * v.s) / p.w, sy = (-d * 2 * v.s * this.yStretch) / p.h;
    return [sx, sy, -v.cx * sx, -v.cy * sy];
  }

  _draw() {
    if (this.lost) return;
    const W0 = this.el.clientWidth, H0 = this.el.clientHeight;
    if (W0 && H0) { fitCanvas(this.glc, W0, H0); fitCanvas(this.ov, W0, H0); }   // devicePixelRatio may change
    const gl = this.gl;
    if (!this.view && this.bounds) this.fit();
    const th = theme();
    const dpr = window.devicePixelRatio || 1;
    const [br, bg, bb] = hexToRgb(th.bg);
    gl.viewport(0, 0, this.glc.width, this.glc.height);
    gl.clearColor(br, bg, bb, 1);
    gl.disable(gl.SCISSOR_TEST);
    gl.clear(gl.COLOR_BUFFER_BIT);
    if (!this.m || !this.view) return this._drawOverlay(th);
    const p = this.plotRect();
    const H = this.el.clientHeight;
    const vp = [Math.round(p.x * dpr), Math.round((H - p.y - p.h) * dpr), Math.round(p.w * dpr), Math.round(p.h * dpr)];
    gl.viewport(...vp);
    gl.enable(gl.SCISSOR_TEST);
    gl.scissor(...vp);
    const xf = this._xf();
    const P = this.prog;
    gl.useProgram(P.p);
    attrib(gl, P, "a_pos", this.posBuf, 2);
    attrib(gl, P, "a_reg", this.regBuf, 1);
    attrib(gl, P, "a_t", this.tBuf, 1);
    gl.uniform4fv(P.u.u_xf, xf);
    gl.uniform1i(P.u.u_mode, this.mode);
    gl.uniform1f(P.u.u_alpha, 1);
    gl.uniform4fv(P.u.u_nan, [0.71, 0.71, 0.71, 1]);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.lutTex);
    gl.uniform1i(P.u.u_lut, 0);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.regTex);
    gl.uniform1i(P.u.u_regs, 1);
    gl.drawArrays(gl.TRIANGLES, 0, this.m * 3);
    if (this.showMesh) {
      const L = this.lprog;
      gl.useProgram(L.p);
      attrib(gl, L, "a_pos", this.edgeBuf, 2);
      gl.uniform4fv(L.u.u_xf, xf);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.uniform4fv(L.u.u_col, this.mode ? [0, 0, 0, 0.35] : [0.1, 0.1, 0.1, 0.45]);
      gl.drawArrays(gl.LINES, 0, this.nEdges * 2);
      gl.disable(gl.BLEND);
    }
    gl.disable(gl.SCISSOR_TEST);
    this._drawOverlay(th);
  }

  _drawOverlay(th) {
    const ctx = this.ctx;
    const dpr = window.devicePixelRatio || 1;
    const W = this.el.clientWidth, H = this.el.clientHeight;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    if (!this.view) return;
    const p = this.plotRect();
    // overlays (clipped to the plot)
    ctx.save();
    ctx.beginPath();
    ctx.rect(p.x, p.y, p.w, p.h);
    ctx.clip();
    for (const o of this.overlays) this._drawItem(ctx, o, th);
    if (this.drag && this.drag.kind !== "pan") this._drawItem(ctx, this.drag.preview(), th);
    ctx.restore();
    // frame, ticks, labels
    ctx.strokeStyle = th.frame;
    ctx.lineWidth = 1;
    ctx.strokeRect(p.x + 0.5, p.y + 0.5, p.w - 1, p.h - 1);
    ctx.fillStyle = th.fg;
    ctx.font = th.font;
    const [wx0, wy0] = this.toWorld(p.x, p.y), [wx1, wy1] = this.toWorld(p.x + p.w, p.y + p.h);
    const xt = niceTicks(Math.min(wx0, wx1), Math.max(wx0, wx1), Math.max(2, Math.floor(p.w / 90)));
    const yt = niceTicks(Math.min(wy0, wy1), Math.max(wy0, wy1), Math.max(2, Math.floor(p.h / 60)));
    const xs = xt.length > 1 ? xt[1] - xt[0] : 1, ys = yt.length > 1 ? yt[1] - yt[0] : 1;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (const v of xt) {
      const [X] = this.toScreen(v, 0);
      if (X < p.x - 0.5 || X > p.x + p.w + 0.5) continue;
      ctx.beginPath(); ctx.moveTo(X, p.y + p.h); ctx.lineTo(X, p.y + p.h + 5); ctx.stroke();
      ctx.fillText(tickLabel(v, xs), X, p.y + p.h + 7);
    }
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (const v of yt) {
      const [, Y] = this.toScreen(0, v);
      if (Y < p.y - 0.5 || Y > p.y + p.h + 0.5) continue;
      ctx.beginPath(); ctx.moveTo(p.x - 5, Y); ctx.lineTo(p.x, Y); ctx.stroke();
      ctx.fillText(tickLabel(v, ys), p.x - 7, Y);
    }
    ctx.fillStyle = th.muted;
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.fillText(this.labels[0], p.x + p.w / 2, H - 4);
    ctx.save();
    ctx.translate(14, p.y + p.h / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textBaseline = "middle";
    ctx.fillText(this.labels[1] + (this.yStretch !== 1 ? `  (×${this.yStretch})` : ""), 0, 0);
    ctx.restore();
    if (this.mode && this.scale) {
      drawColorbar(ctx, { x: p.x + p.w + 34, y: p.y + 4, w: 16, h: Math.min(p.h - 8, 420) }, this.scale, th);
    } else if (this.legend.length) {
      drawLegend(ctx, p, this.legend, th);
    }
  }

  _drawItem(ctx, o, th) {
    if (!o) return;
    ctx.save();
    ctx.strokeStyle = o.colour || th.fg;
    ctx.fillStyle = o.colour || th.fg;
    ctx.lineWidth = o.width || 1.5;
    if (o.dash) ctx.setLineDash(o.dash);
    if (o.kind === "segments") {
      const d = o.data;
      const p = this.plotRect(), v = this.view, dir = this.yDown ? 1 : -1;
      const sx = v.s, sy = dir * v.s * this.yStretch, ox = p.x + p.w / 2 - v.cx * sx, oy = p.y + p.h / 2 - v.cy * sy;
      ctx.beginPath();
      for (let i = 0; i < d.length; i += 4) {
        ctx.moveTo(ox + d[i] * sx, oy + d[i + 1] * sy);
        ctx.lineTo(ox + d[i + 2] * sx, oy + d[i + 3] * sy);
      }
      ctx.stroke();
    } else if (o.kind === "line") {
      const [a, b] = this.toScreen(o.x0, o.y0), [c, e] = this.toScreen(o.x1, o.y1);
      ctx.beginPath(); ctx.moveTo(a, b); ctx.lineTo(c, e); ctx.stroke();
      ctx.setLineDash([]);
      for (const [x, y] of [[a, b], [c, e]]) { ctx.beginPath(); ctx.arc(x, y, 4, 0, 2 * Math.PI); ctx.fill(); }
      if (o.label) { ctx.font = th.font; ctx.fillText(o.label, c + 6, e - 6); }
    } else if (o.kind === "xrange") {
      const p = this.plotRect();
      const [a] = this.toScreen(o.x0, 0), [c] = this.toScreen(o.x1, 0);
      ctx.globalAlpha = 0.12;
      ctx.fillRect(Math.min(a, c), p.y, Math.abs(c - a), p.h);
      ctx.globalAlpha = 1;
      ctx.beginPath(); ctx.moveTo(a, p.y); ctx.lineTo(a, p.y + p.h); ctx.moveTo(c, p.y); ctx.lineTo(c, p.y + p.h); ctx.stroke();
    } else if (o.kind === "box") {
      ctx.setLineDash([4, 3]);
      const [a, b] = this.toScreen(o.x0, o.y0), [c, e] = this.toScreen(o.x1, o.y1);
      ctx.strokeRect(Math.min(a, c), Math.min(b, e), Math.abs(c - a), Math.abs(e - b));
    } else if (o.kind === "vectors") {
      this._drawVectors(ctx, o, th);
    }
    ctx.restore();
  }

  _drawVectors(ctx, o, th) {
    const data = o.data;
    const maxMag = o.maxMag || 0;
    if (!data || !data.length || !(maxMag > 0)) return;
    const p = this.plotRect(), v = this.view, dir = this.yDown ? 1 : -1;
    const sx = v.s, sy = dir * v.s * this.yStretch;
    const ox = p.x + p.w / 2 - v.cx * sx, oy = p.y + p.h / 2 - v.cy * sy;
    const spacing = Math.max(12, o.spacing || 30);
    const dx = spacing / Math.max(Math.abs(sx), 1e-12);
    const dy = spacing / Math.max(Math.abs(sy), 1e-12);
    const [wx0, wy0] = this.toWorld(p.x, p.y);
    const [wx1, wy1] = this.toWorld(p.x + p.w, p.y + p.h);
    const xMin = Math.min(wx0, wx1), xMax = Math.max(wx0, wx1);
    const yMin = Math.min(wy0, wy1), yMax = Math.max(wy0, wy1);
    const ix0 = Math.floor(xMin / dx), ix1 = Math.ceil(xMax / dx);
    const iy0 = Math.floor(yMin / dy), iy1 = Math.ceil(yMax / dy);
    if ((ix1 - ix0 + 1) * (iy1 - iy0 + 1) > 12000) return;

    const mode = o.mode || "log";
    const cutoff = maxMag * (mode === "linear" ? 1e-3 : 1e-6);
    const sc = Math.max(0.15, Number(o.scale) || 1);
    const baseLen = 22 * sc;
    const shaftW = Math.max(1.1, Math.min(3.5, 1.5 * Math.sqrt(sc)));
    const decades = 5;
    const arrows = [];

    for (let iy = iy0; iy <= iy1; iy++) {
      const wy = (iy + 0.5) * dy;
      for (let ix = ix0; ix <= ix1; ix++) {
        const wx = (ix + 0.5) * dx;
        const hit = this.locate(wx, wy);
        if (!hit) continue;
        const t = hit.tri;
        const vx = data[2 * t], vy = data[2 * t + 1];
        const mag = Math.hypot(vx, vy);
        if (!Number.isFinite(mag) || mag <= cutoff) continue;
        let frac;
        if (mode === "uniform") frac = 0.8;
        else if (mode === "linear") {
          frac = Math.min(1, mag / maxMag);
          if (frac < 0.02) continue;
        } else {
          frac = Math.min(1, Math.max(0.18, (Math.log10(mag / maxMag) + decades) / decades));
        }
        const svx = vx * sx, svy = vy * sy;
        const smag = Math.hypot(svx, svy);
        if (!(smag > 0)) continue;
        const ux = svx / smag, uy = svy / smag;
        const L = baseLen * frac;
        const headLen = Math.min(L * 0.48, Math.max(4.0, 7.0 * Math.sqrt(sc)));
        const headW = headLen * 0.52;
        const X = ox + wx * sx, Y = oy + wy * sy;
        const x0 = X - ux * L * 0.5, y0 = Y - uy * L * 0.5;
        const x1 = X + ux * L * 0.5, y1 = Y + uy * L * 0.5;
        const xs = x1 - ux * headLen * 0.72, ys = y1 - uy * headLen * 0.72;
        const bx = x1 - ux * headLen, by = y1 - uy * headLen;
        const px = -uy * headW, py = ux * headW;
        arrows.push([x0, y0, xs, ys, x1, y1, bx + px, by + py, bx - px, by - py]);
      }
    }
    if (!arrows.length) return;

    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    // Halo pass for contrast against any colormap
    ctx.strokeStyle = o.halo || "rgba(0,0,0,0.65)";
    ctx.lineWidth = shaftW + 2;
    ctx.beginPath();
    for (const a of arrows) {
      ctx.moveTo(a[0], a[1]); ctx.lineTo(a[2], a[3]);
      ctx.moveTo(a[6], a[7]); ctx.lineTo(a[4], a[5]); ctx.lineTo(a[8], a[9]);
    }
    ctx.stroke();

    // Foreground shaft + filled arrowhead pass
    ctx.strokeStyle = o.colour || th.fg;
    ctx.fillStyle = o.colour || th.fg;
    ctx.lineWidth = shaftW;
    ctx.beginPath();
    for (const a of arrows) { ctx.moveTo(a[0], a[1]); ctx.lineTo(a[2], a[3]); }
    ctx.stroke();

    ctx.beginPath();
    for (const a of arrows) {
      ctx.moveTo(a[4], a[5]);
      ctx.lineTo(a[6], a[7]);
      ctx.lineTo(a[8], a[9]);
      ctx.closePath();
    }
    ctx.fill();
  }

  // composite PNG of the plot (GL + overlay)
  toCanvas() {
    this._draw();
    const c = document.createElement("canvas");
    c.width = this.glc.width;
    c.height = this.glc.height;
    const ctx = c.getContext("2d");
    ctx.drawImage(this.glc, 0, 0);
    ctx.drawImage(this.ov, 0, 0);
    return c;
  }

  // ---------------------------------------------------------------- events
  _events() {
    const el = this.ov;
    el.addEventListener("contextmenu", (e) => e.preventDefault());
    el.addEventListener("wheel", (e) => {
      e.preventDefault();
      if (!this.view) return;
      const r = el.getBoundingClientRect();
      const X = e.clientX - r.left, Y = e.clientY - r.top;
      const [wx, wy] = this.toWorld(X, Y);
      const f = Math.exp(Math.max(-2, Math.min(2, -e.deltaY * (e.deltaMode ? 0.05 : 0.0015))));
      this.view.s = this._limitScale(this.view.s * f);
      const [nx, ny] = this.toWorld(X, Y);
      this.view.cx += wx - nx;
      this.view.cy += wy - ny;
      this.userView = true;
      this.render();
      this.onView(this.view);
    }, { passive: false });
    el.addEventListener("dblclick", () => this.fit());
    el.addEventListener("pointerdown", (e) => {
      if (!this.view) return;
      el.setPointerCapture(e.pointerId);
      const r = el.getBoundingClientRect();
      const X = e.clientX - r.left, Y = e.clientY - r.top;
      const [wx, wy] = this.toWorld(X, Y);
      const pan = e.button !== 0 || this.tool === "pan";
      if (pan) {
        this.drag = { kind: "pan", X, Y, cx: this.view.cx, cy: this.view.cy };
        return;
      }
      const d = { kind: this.tool, x0: wx, y0: wy, x1: wx, y1: wy, shift: e.shiftKey };
      // vertical / horizontal 1D cut: a line through the whole structure, moved by dragging
      if (this.tool === "vcut" || this.tool === "hcut") {
        d.kind = "line";
        d.axis = this.tool === "vcut" ? "v" : "h";
        this._axisLine(d, wx, wy);
      }
      d.preview = () => {
        if (d.kind === "zoom") return { kind: "box", x0: d.x0, y0: d.y0, x1: d.x1, y1: d.y1 };
        if (d.kind === "line") return { kind: "line", x0: d.x0, y0: d.y0, x1: d.x1, y1: d.y1, colour: theme().accent, width: 2 };
        if (d.kind === "xrange") return { kind: "xrange", x0: d.x0, x1: d.x1, colour: theme().accent };
        return null;
      };
      this.drag = d;
    });
    el.addEventListener("pointermove", (e) => {
      const r = el.getBoundingClientRect();
      const X = e.clientX - r.left, Y = e.clientY - r.top;
      if (!this.view) return;
      const [wx, wy] = this.toWorld(X, Y);
      const d = this.drag;
      if (d && d.kind === "pan") {
        const dpx = X - d.X, dpy = Y - d.Y;
        this.view.cx = d.cx - dpx / this.view.s;
        this.view.cy = d.cy - (this.yDown ? 1 : -1) * dpy / (this.view.s * this.yStretch);
        this.userView = true;
        this.render();
        this.onView(this.view);
      } else if (d && d.axis) {
        this._axisLine(d, wx, wy);
        this.render();
      } else if (d) {
        d.x1 = wx; d.y1 = wy;
        if (d.kind === "line" && e.shiftKey) {   // snap to vertical / horizontal
          if (Math.abs(d.x1 - d.x0) * this.view.s < Math.abs(d.y1 - d.y0) * this.view.s * this.yStretch) d.x1 = d.x0;
          else d.y1 = d.y0;
        }
        this.render();
      }
      const p = this.plotRect();
      const inside = X >= p.x && X <= p.x + p.w && Y >= p.y && Y <= p.y + p.h;
      this.onHover(inside ? { x: wx, y: wy, hit: this.locate(wx, wy) } : null);
    });
    el.addEventListener("pointerleave", () => this.onHover(null));
    el.addEventListener("pointercancel", () => { this.drag = null; this.render(); });
    el.addEventListener("pointerup", () => {
      const d = this.drag;
      this.drag = null;
      if (!d || d.kind === "pan") return;
      if (d.kind === "zoom") {
        const [a, b] = this.toScreen(d.x0, d.y0), [c, e] = this.toScreen(d.x1, d.y1);
        if (Math.abs(c - a) > 6 && Math.abs(e - b) > 6) {
          const p = this.plotRect();
          const s = this._limitScale(this.view.s * Math.min(p.w / Math.abs(c - a), p.h / Math.abs(e - b)));
          this.view = { cx: (d.x0 + d.x1) / 2, cy: (d.y0 + d.y1) / 2, s };
          this.userView = true;
          this.onView(this.view);
        }
        this.render();
        return;
      }
      this.render();
      this.onTool(d.kind, { x0: d.x0, y0: d.y0, x1: d.x1, y1: d.y1 });
    });
  }
}
