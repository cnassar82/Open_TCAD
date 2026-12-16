// 3D structure view (WebGL2).
//
// Every region carries its outer faces and the faces between its own cells, so the clip box (a
// fragment discard) opens the solid and shows the field inside it. See-through regions draw their
// outer faces only, blended after the opaque ones. Iso-surfaces and the cut-plane preview are extra
// meshes in world coordinates. Display coordinates: (x, -y * stretch, z), depth y points down.

import { program, buffer, attrib, constAttrib, lutTexture, LUT_GLSL } from "./glutil.js";
import { lut, isNanT } from "./colormaps.js";
import { theme, drawColorbar, drawLegend, fitCanvas } from "./overlay.js";
import { hexToRgb, rafThrottle } from "./util.js";

const VS = `#version 300 es
in vec3 a_pos; in float a_t;
uniform mat4 u_mvp; uniform mat4 u_mv;
out vec3 v_world; out vec3 v_eye; out float v_t;
void main() {
  v_world = a_pos; v_t = a_t;
  v_eye = (u_mv * vec4(a_pos, 1.0)).xyz;
  gl_Position = u_mvp * vec4(a_pos, 1.0);
}`;
const FS = `#version 300 es
precision highp float;
in vec3 v_world; in vec3 v_eye; in float v_t;
uniform vec3 u_lo; uniform vec3 u_hi;
uniform vec4 u_col; uniform int u_mode; uniform float u_alpha; uniform float u_shade;
uniform highp sampler2D u_near; uniform int u_useNear;
${LUT_GLSL}
out vec4 o;
void main() {
  if (any(lessThan(v_world, u_lo)) || any(greaterThan(v_world, u_hi))) discard;
  // a see-through region shows its nearest surface only: u_near holds that surface's depth
  if (u_useNear == 1 && gl_FragCoord.z > texelFetch(u_near, ivec2(gl_FragCoord.xy), 0).r + 1.0e-7) discard;
  // face light from the screen-space normal; lines and edge-on triangles have none (no NaN)
  float light = 1.0;
  if (u_shade > 0.0) {
    vec3 g = cross(dFdx(v_eye), dFdy(v_eye));
    float l2 = dot(g, g);
    float nz = l2 > 0.0 ? abs(g.z) * inversesqrt(l2) : 1.0;
    light = mix(1.0, 0.45 + 0.55 * nz, u_shade);
  }
  vec4 base = u_mode == 1 ? lutColour(v_t) : u_col;
  o = vec4(base.rgb * light, u_alpha);
}`;

// ---------------------------------------------------------------- mat4 (column-major)
const M = {
  mul(a, b) {
    const o = new Float32Array(16);
    for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) {
      let s = 0;
      for (let k = 0; k < 4; k++) s += a[k * 4 + j] * b[i * 4 + k];
      o[i * 4 + j] = s;
    }
    return o;
  },
  persp(fovy, aspect, near, far) {
    const f = 1 / Math.tan(fovy / 2), nf = 1 / (near - far);
    return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0]);
  },
  ortho(l, r, b, t, n, f) {
    return new Float32Array([2 / (r - l), 0, 0, 0, 0, 2 / (t - b), 0, 0, 0, 0, -2 / (f - n), 0,
      -(r + l) / (r - l), -(t + b) / (t - b), -(f + n) / (f - n), 1]);
  },
  lookAt(e, c, up) {
    const z = norm(sub(e, c)), x = norm(cross(up, z)), y = cross(z, x);
    return new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0,
      -dot(x, e), -dot(y, e), -dot(z, e), 1]);
  },
  scale(sx, sy, sz) {
    return new Float32Array([sx, 0, 0, 0, 0, sy, 0, 0, 0, 0, sz, 0, 0, 0, 0, 1]);
  },
};
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => { const l = Math.hypot(...a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };

export const PRESETS = {
  iso: { yaw: 0.6, pitch: 0.45 }, front: { yaw: 0, pitch: 0 }, side: { yaw: Math.PI / 2, pitch: 0 },
  top: { yaw: 0, pitch: Math.PI / 2 - 1e-3 }, isoBack: { yaw: Math.PI + 0.6, pitch: 0.45 },
};

export class View3D {
  constructor(parent, { onPick, onView } = {}) {
    this.el = document.createElement("div");
    this.el.className = "plot3d";
    this.glc = document.createElement("canvas");
    this.ov = document.createElement("canvas");
    this.ov.className = "overlay";
    this.el.append(this.glc, this.ov);
    parent.append(this.el);
    const gl = this.glc.getContext("webgl2", { antialias: true, preserveDrawingBuffer: true, alpha: false });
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
    if (!gl) throw new Error("WebGL2 is not available in this browser");
    this.gl = gl;
    this.ctx = this.ov.getContext("2d");
    this.prog = program(gl, VS, FS);
    this.lutTex = lutTexture(gl, lut("viridis"));
    this.onPick = onPick || (() => {});
    this.onView = onView || (() => {});
    this.regions = [];
    this.isos = [];
    this.mode = 0;
    this.scale = null;
    this.yStretch = 1;
    this.mirror = false;
    this.showEdges = false;
    this.clip = null;               // [[x0,x1],[y0,y1],[z0,z1]] world
    this.plane = null;              // {axis, value}
    this.cam = { yaw: 0.6, pitch: 0.45, dist: 10, target: [0, 0, 0], ortho: false, fov: 0.6 };
    this.legend = [];
    this.render = rafThrottle(() => this._draw());
    this.ro = new ResizeObserver(() => this._resize());
    this.ro.observe(this.el);
    this._events();
  }

  // points: Float32Array N*3; regions: [{id, colour, outer: Int32Array, inner: Int32Array, ...}]
  _freeMesh() {
    const gl = this.gl;
    for (const b of [this.posBuf, this.tBuf]) if (b) gl.deleteBuffer(b);
    for (const r of this.regions || []) for (const b of [r.outerBuf, r.innerBuf]) if (b) gl.deleteBuffer(b.buf);
    for (const r of this.regions || []) if (r.edgeBuf) gl.deleteBuffer(r.edgeBuf);
  }

  // free the GPU memory and the WebGL context now (Chrome keeps only ~16 contexts per page)
  destroy() {
    this.ro.disconnect();
    const gl = this.gl;
    if (gl && !gl.isContextLost()) {
      this._freeMesh();
      for (const c of this.caps || []) { gl.deleteBuffer(c.pbuf); gl.deleteBuffer(c.tbuf); gl.deleteBuffer(c.ibuf); }
      for (const i of this.isos || []) { if (i.pbuf) gl.deleteBuffer(i.pbuf); if (i.ibuf) gl.deleteBuffer(i.ibuf); }
      if (this.lutTex) gl.deleteTexture(this.lutTex);
      if (this.planeBuf) { gl.deleteBuffer(this.planeBuf.p); gl.deleteBuffer(this.planeBuf.i); }
      if (this.near) { gl.deleteFramebuffer(this.near.fb); gl.deleteTexture(this.near.tex); }
      gl.deleteProgram(this.prog.p);
      const ext = gl.getExtension("WEBGL_lose_context");
      this.lost = true;
      if (ext) ext.loseContext();
    }
    this.glc.width = this.glc.height = 1;
    this.ov.width = this.ov.height = 1;
    this.destroyed = true;
  }

  setMesh(points, regions, bounds) {
    const gl = this.gl;
    this.points = points;
    this.bounds = bounds;
    this._freeMesh();
    for (const c of this.caps || []) { gl.deleteBuffer(c.pbuf); gl.deleteBuffer(c.tbuf); gl.deleteBuffer(c.ibuf); }
    for (const i of this.isos || []) { gl.deleteBuffer(i.pbuf); gl.deleteBuffer(i.ibuf); }
    this.caps = [];
    this.isos = [];
    this.posBuf = buffer(gl, points);
    this.tBuf = buffer(gl, new Float32Array(points.length / 3), null, gl.DYNAMIC_DRAW);
    this.regions = regions.map((r) => {
      const idx = (a) => (a && a.length ? { buf: buffer(gl, new Uint32Array(a.buffer, a.byteOffset, a.length), gl.ELEMENT_ARRAY_BUFFER), n: a.length } : null);
      return { ...r, outerBuf: idx(r.outer), innerBuf: idx(r.inner), visible: true, opacity: 1, field: true, edgeBuf: null,
        box: triBox(points, r.outer, r.inner) };
    });
    this.clip = bounds.map((b) => [b[0] - 1, b[1] + 1]);
    this.fit();
  }

  setColours(tPoint, scale) {
    const gl = this.gl;
    this.scale = scale;
    this.mode = tPoint ? 1 : 0;
    this.tPoint = tPoint;
    if (tPoint) {
      gl.bindBuffer(gl.ARRAY_BUFFER, this.tBuf);
      gl.bufferData(gl.ARRAY_BUFFER, tPoint, gl.DYNAMIC_DRAW);
      lutTexture(gl, lut(scale.cmap), this.lutTex);
    }
    for (const c of this.caps || []) this._capColours(c);
    this.render();
  }

  // exact sections at the clip planes: [{axis, value, a, b, t, triangles, ranges}]
  setCaps(list) {
    const gl = this.gl;
    for (const c of this.caps || []) { gl.deleteBuffer(c.pbuf); gl.deleteBuffer(c.tbuf); gl.deleteBuffer(c.ibuf); }
    const P = this.points;
    this.caps = list.map((c) => {
      const n = c.a.length;
      const pos = new Float32Array(n * 3);
      for (let i = 0; i < n; i++) {
        const a = 3 * c.a[i], b = 3 * c.b[i], f = c.t[i];
        for (let k = 0; k < 3; k++) pos[3 * i + k] = P[a + k] + f * (P[b + k] - P[a + k]);
      }
      const cap = { ...c, pos, pbuf: buffer(gl, pos), tbuf: buffer(gl, new Float32Array(n), null, gl.DYNAMIC_DRAW),
        ibuf: buffer(gl, new Uint32Array(c.triangles.buffer, c.triangles.byteOffset, c.triangles.length), gl.ELEMENT_ARRAY_BUFFER) };
      this._capColours(cap);
      return cap;
    });
    this.render();
  }

  _capColours(c) {
    if (!this.tPoint) return;
    const n = c.a.length, tv = new Float32Array(n), T = this.tPoint;
    for (let i = 0; i < n; i++) {
      const ta = T[c.a[i]], tb = T[c.b[i]];
      tv[i] = isNanT(ta) || isNanT(tb) ? (isNanT(ta) ? tb : ta) : ta + c.t[i] * (tb - ta);
    }
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, c.tbuf);
    gl.bufferData(gl.ARRAY_BUFFER, tv, gl.DYNAMIC_DRAW);
  }

  _drawCaps(translucent) {
    const gl = this.gl, P = this.prog;
    if (!this.caps || !this.caps.length) return;
    const clip = this._clipTol();
    for (const c of this.caps) {
      const ai = { x: 0, y: 1, z: 2 }[c.axis];
      const lo = [clip[0][0], clip[1][0], clip[2][0]], hi = [clip[0][1], clip[1][1], clip[2][1]];
      const span = this.bounds[ai][1] - this.bounds[ai][0];
      lo[ai] = c.value - 1e-4 * span;
      hi[ai] = c.value + 1e-4 * span;
      gl.uniform3fv(P.u.u_lo, lo);
      gl.uniform3fv(P.u.u_hi, hi);
      attrib(gl, P, "a_pos", c.pbuf, 3);
      attrib(gl, P, "a_t", c.tbuf, 1);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, c.ibuf);
      for (const rg of c.ranges) {
        const r = this.regions.find((q) => q.id === rg.region);
        if (!r || !r.visible || (r.opacity < 0.999) !== translucent) continue;
        const [cr, cg, cb] = hexToRgb(r.colour);
        gl.uniform4fv(P.u.u_col, [cr, cg, cb, 1]);
        gl.uniform1i(P.u.u_mode, this.mode && r.field ? 1 : 0);
        gl.uniform1f(P.u.u_alpha, translucent ? r.opacity : 1);
        gl.drawElements(gl.TRIANGLES, rg.count, gl.UNSIGNED_INT, rg.start * 4);
      }
    }
    gl.uniform3fv(P.u.u_lo, [clip[0][0], clip[1][0], clip[2][0]]);
    gl.uniform3fv(P.u.u_hi, [clip[0][1], clip[1][1], clip[2][1]]);
    attrib(gl, P, "a_pos", this.posBuf, 3);
    attrib(gl, P, "a_t", this.tBuf, 1);
  }

  setRegion(id, props) {
    const r = this.regions.find((q) => q.id === id);
    if (r) Object.assign(r, props);
    this.render();
  }

  // isos: [{positions: Float32Array, triangles: Int32Array, colour, opacity}]
  setIsos(list) {
    const gl = this.gl;
    for (const i of this.isos) { gl.deleteBuffer(i.pbuf); gl.deleteBuffer(i.ibuf); }
    this.isos = list.filter((i) => i.triangles.length).map((i) => ({
      ...i, pbuf: buffer(gl, i.positions), ibuf: buffer(gl, new Uint32Array(i.triangles.buffer, i.triangles.byteOffset, i.triangles.length), gl.ELEMENT_ARRAY_BUFFER), n: i.triangles.length,
    }));
    this.render();
  }

  setClip(clip) { this.clip = clip; this.render(); }
  setPlane(plane) { this.plane = plane; this.render(); }
  setLegend(items) { this.legend = items; this.render(); }

  setEdges(on) {
    this.showEdges = on;
    if (on) {
      const nv = this.points.length / 3;
      for (const r of this.regions) {
        if (r.edgeBuf || !r.outer || !r.outer.length) continue;
        const t = r.outer, seen = new Set(), out = [];
        for (let k = 0; k < t.length; k += 3) {
          for (let e = 0; e < 3; e++) {
            const a = t[k + e], b = t[k + (e + 1) % 3];
            const key = a < b ? a * nv + b : b * nv + a;      // < 2^53 for any mesh a GPU holds
            if (!seen.has(key)) { seen.add(key); out.push(a, b); }
          }
        }
        if (r.edgeBuf) this.gl.deleteBuffer(r.edgeBuf);
        r.edgeBuf = buffer(this.gl, new Uint32Array(out), this.gl.ELEMENT_ARRAY_BUFFER);
        r.nEdge = out.length;
      }
    }
    this.render();
  }

  preset(name) {
    Object.assign(this.cam, PRESETS[name] || PRESETS.iso);
    this.render();
    this.onView(this.cam);
  }

  fit() {
    if (!this.bounds) return;
    const b = this.bounds, ys = this.yStretch;
    const z = this._zRange();
    const c = [(b[0][0] + b[0][1]) / 2, -((b[1][0] + b[1][1]) / 2) * ys, (z[0] + z[1]) / 2];
    const r = 0.5 * Math.hypot(b[0][1] - b[0][0], (b[1][1] - b[1][0]) * ys, z[1] - z[0]);
    this.radius = Math.max(r, 1e-9);
    this.cam.target = c;
    this.cam.dist = r / Math.sin(this.cam.fov / 2) * 1.05;
    this.render();
    this.onView(this.cam);
  }

  // z extent of what is drawn: the structure and, mirrored, its copy at -z
  _zRange() {
    const z = this.bounds[2];
    return this.mirror ? [Math.min(z[0], -z[1]), Math.max(z[1], -z[0])] : [z[0], z[1]];
  }

  _matrices() {
    const W = this.el.clientWidth, H = this.el.clientHeight;
    const c = this.cam;
    const dir = [Math.cos(c.pitch) * Math.sin(c.yaw), Math.sin(c.pitch), Math.cos(c.pitch) * Math.cos(c.yaw)];
    const eye = [c.target[0] + c.dist * dir[0], c.target[1] + c.dist * dir[1], c.target[2] + c.dist * dir[2]];
    const view = M.lookAt(eye, c.target, [0, 1, 0]);
    const aspect = W / Math.max(H, 1);
    const near = c.dist / 200, far = c.dist * 20;
    // the field of view spans the pane's shorter side, so a tall narrow pane (a restored one,
    // a grid cell) shows the same scene as a wide one instead of cropping its sides
    const k = Math.min(aspect, 1);
    let proj;
    if (c.ortho) {
      const hh = c.dist * Math.tan(c.fov / 2) / k;
      proj = M.ortho(-hh * aspect, hh * aspect, -hh, hh, -far, far);
    } else proj = M.persp(2 * Math.atan(Math.tan(c.fov / 2) / k), aspect, near, far);
    return { view, proj, eye, dir };
  }

  // ---------------------------------------------------------------- drawing
  _resize() {
    const W = this.el.clientWidth, H = this.el.clientHeight;
    if (!W || !H) return;
    fitCanvas(this.glc, W, H);
    fitCanvas(this.ov, W, H);
    this.render();
  }

  _draw() {
    if (this.lost) return;
    const W0 = this.el.clientWidth, H0 = this.el.clientHeight;
    if (W0 && H0) { fitCanvas(this.glc, W0, H0); fitCanvas(this.ov, W0, H0); }   // devicePixelRatio may change
    const gl = this.gl, th = theme();
    const [br, bg, bb] = hexToRgb(th.bg);
    gl.viewport(0, 0, this.glc.width, this.glc.height);
    gl.clearColor(br, bg, bb, 1);
    gl.clearDepth(1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (!this.points) return this._overlay(th);
    const { view, proj } = this._matrices();
    const P = this.prog;
    gl.useProgram(P.p);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.lutTex);
    gl.uniform1i(P.u.u_lut, 0);
    gl.uniform1i(P.u.u_near, 1);
    gl.uniform1i(P.u.u_useNear, 0);
    gl.uniform4fv(P.u.u_nan, [0.71, 0.71, 0.71, 1]);
    const clip = this._clipTol();
    gl.uniform3fv(P.u.u_lo, [clip[0][0], clip[1][0], clip[2][0]]);
    gl.uniform3fv(P.u.u_hi, [clip[0][1], clip[1][1], clip[2][1]]);
    const copies = this.mirror ? [1, -1] : [1];
    const setModel = (mz) => {
      const model = M.scale(1, -this.yStretch, mz);
      const mv = M.mul(view, model);
      gl.uniformMatrix4fv(P.u.u_mv, false, mv);
      gl.uniformMatrix4fv(P.u.u_mvp, false, M.mul(proj, mv));
      // a mirrored copy flips the winding: face culling is off, so nothing else to do
    };
    const bindMesh = () => {
      attrib(gl, P, "a_pos", this.posBuf, 3);
      attrib(gl, P, "a_t", this.tBuf, 1);
    };
    const drawIdx = (b, n, mode = gl.TRIANGLES) => {
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, b);
      gl.drawElements(mode, n, gl.UNSIGNED_INT, 0);
    };
    // opaque regions: outer faces, then (only when the clip box cuts into the structure) the faces
    // between cells, pushed back in depth so the outer faces win where the two meet
    const cutting = this._cutting();
    for (const mz of copies) {
      setModel(mz);
      bindMesh();
      gl.uniform1f(P.u.u_shade, 1);
      gl.uniform1f(P.u.u_alpha, 1);
      for (const pass of cutting ? ["outer", "inner"] : ["outer"]) {
        // faces sit a little behind the edge lines drawn on them (no z-fighting); faces between
        // cells further still, so outer faces win where the two meet
        if (pass === "inner") { gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(2, 8); }
        else if (this.showEdges) { gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1, 1); }
        for (const r of this.regions) {
          if (!r.visible || r.opacity < 0.999) continue;
          const b = pass === "outer" ? r.outerBuf : r.innerBuf;
          if (!b) continue;
          const [cr, cg, cb] = hexToRgb(r.colour);
          gl.uniform4fv(P.u.u_col, [cr, cg, cb, 1]);
          gl.uniform1i(P.u.u_mode, this.mode && r.field ? 1 : 0);
          drawIdx(b.buf, b.n);
        }
        gl.disable(gl.POLYGON_OFFSET_FILL);
      }
      if (cutting) { gl.uniform1f(P.u.u_shade, 0.35); this._drawCaps(false); gl.uniform1f(P.u.u_shade, 1); }
      // iso-surfaces (opaque ones)
      for (const iso of this.isos) {
        if (iso.opacity < 0.999) continue;
        this._drawIso(iso);
      }
    }
    if (this.showEdges) {
      for (const mz of copies) {
        setModel(mz);
        bindMesh();
        gl.uniform1i(P.u.u_mode, 0);
        gl.uniform1f(P.u.u_shade, 0);
        gl.uniform1f(P.u.u_alpha, 1);
        gl.uniform4fv(P.u.u_col, [0.08, 0.08, 0.1, 1]);
        for (const r of this.regions) if (r.visible && r.edgeBuf) drawIdx(r.edgeBuf, r.nEdge, gl.LINES);
      }
    }
    // see-through regions and isos, then the cut plane. The depth buffer keeps the opaque scene
    // only: anything see-through is drawn without writing depth, so a region behind or inside
    // another one, the caps, the mirrored copy and the plane all still show through it.
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthMask(false);
    const { eye } = this._matrices();
    const see = [];
    for (const mz of copies) for (const r of this.regions) {
      if (!r.visible || r.opacity >= 0.999 || !r.outerBuf) continue;
      let d = 0;
      if (r.box) {
        const c = [(r.box[0] + r.box[3]) / 2, -((r.box[1] + r.box[4]) / 2) * this.yStretch, ((r.box[2] + r.box[5]) / 2) * mz];
        d = Math.hypot(c[0] - eye[0], c[1] - eye[1], c[2] - eye[2]);
      }
      see.push({ mz, r, d });
    }
    see.sort((a, b) => b.d - a.d);                          // back to front
    // see-through isos first: they lie inside regions, whose nearest surface then blends over them
    for (const mz of copies) {
      setModel(mz);
      for (const iso of this.isos) if (iso.opacity < 0.999) this._drawIso(iso);
    }
    const near = see.length ? this._nearTarget() : null;
    for (const { mz, r } of see) {
      setModel(mz);
      bindMesh();
      gl.uniform1f(P.u.u_shade, 1);
      gl.uniform1i(P.u.u_mode, this.mode && r.field ? 1 : 0);
      // 1) the region's nearest surface into its own depth texture (the opaque scene does not
      //    matter here: the colour pass tests against it in the main depth buffer)
      gl.bindFramebuffer(gl.FRAMEBUFFER, near.fb);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, null);                  // no feedback loop while it is the target
      gl.disable(gl.BLEND);
      gl.depthMask(true);
      gl.depthFunc(gl.LESS);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.uniform1i(P.u.u_useNear, 0);
      drawIdx(r.outerBuf.buf, r.outerBuf.n);
      // 2) colour where the region's surface is that nearest one and in front of the opaque scene
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.bindTexture(gl.TEXTURE_2D, near.tex);
      gl.activeTexture(gl.TEXTURE0);
      gl.enable(gl.BLEND);
      gl.depthMask(false);
      gl.depthFunc(gl.LEQUAL);
      gl.uniform1i(P.u.u_useNear, 1);
      const [cr, cg, cb] = hexToRgb(r.colour);
      gl.uniform4fv(P.u.u_col, [cr, cg, cb, 1]);
      gl.uniform1f(P.u.u_alpha, r.opacity);
      drawIdx(r.outerBuf.buf, r.outerBuf.n);
      gl.uniform1i(P.u.u_useNear, 0);
    }
    if (cutting) {
      for (const mz of copies) {
        setModel(mz);
        gl.uniform1f(P.u.u_shade, 0.35);
        this._drawCaps(true);
        gl.uniform1f(P.u.u_shade, 1);
      }
    }
    if (this.plane) this._drawPlane(view, proj);
    gl.depthMask(true);
    gl.disable(gl.BLEND);
    this._overlay(th);
  }

  // offscreen depth target, canvas sized, for the nearest surface of one see-through region
  _nearTarget() {
    const gl = this.gl, W = this.glc.width, H = this.glc.height;
    if (this.near && this.near.W === W && this.near.H === H) return this.near;
    if (this.near) { gl.deleteFramebuffer(this.near.fb); gl.deleteTexture(this.near.tex); }
    const tex = gl.createTexture();
    gl.activeTexture(gl.TEXTURE1);                           // unit 0 holds the colour map
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT32F, W, H);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST],
      [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    const fb = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, tex, 0);
    gl.drawBuffers([gl.NONE]);
    gl.readBuffer(gl.NONE);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.bindTexture(gl.TEXTURE_2D, null);
    gl.activeTexture(gl.TEXTURE0);
    this.near = { fb, tex, W, H };
    return this.near;
  }

  // the clip box widened by a hair: faces lying on it (the outer walls) must not flicker away
  _clipTol() {
    if (!this.clip || !this.bounds) return [[-1e30, 1e30], [-1e30, 1e30], [-1e30, 1e30]];
    return this.clip.map((c, i) => {
      const e = 1e-5 * Math.max(this.bounds[i][1] - this.bounds[i][0], 1e-9);
      return [c[0] - e, c[1] + e];
    });
  }

  // does the clip box remove part of the structure (so faces inside it are exposed)?
  _cutting() {
    if (!this.clip || !this.bounds) return false;
    return this.clip.some((c, i) => {
      const b = this.bounds[i], tol = 1e-6 * Math.max(b[1] - b[0], 1e-9);
      return c[0] > b[0] + tol || c[1] < b[1] - tol;
    });
  }

  _drawIso(iso) {
    const gl = this.gl, P = this.prog;
    attrib(gl, P, "a_pos", iso.pbuf, 3);
    constAttrib(gl, P, "a_t", 0);
    const [cr, cg, cb] = hexToRgb(iso.colour);
    gl.uniform4fv(P.u.u_col, [cr, cg, cb, 1]);
    gl.uniform1i(P.u.u_mode, 0);
    gl.uniform1f(P.u.u_alpha, iso.opacity);
    gl.uniform1f(P.u.u_shade, 1);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, iso.ibuf);
    gl.drawElements(gl.TRIANGLES, iso.n, gl.UNSIGNED_INT, 0);
    attrib(gl, P, "a_pos", this.posBuf, 3);
    attrib(gl, P, "a_t", this.tBuf, 1);
  }

  _drawPlane(view, proj) {
    const gl = this.gl, P = this.prog, b = this.bounds, { axis, value } = this.plane;
    const ai = { x: 0, y: 1, z: 2 }[axis];
    const corners = new Float32Array(12);
    const u = (ai + 1) % 3, w = (ai + 2) % 3;
    const ext = [b[0], b[1], this._zRange()];              // mirrored: the plane spans both copies
    [[0, 0], [1, 0], [1, 1], [0, 1]].forEach(([i, j], k) => {
      corners[3 * k + ai] = value;
      corners[3 * k + u] = ext[u][i];
      corners[3 * k + w] = ext[w][j];
    });
    if (!this.planeBuf) {
      this.planeBuf = { p: buffer(gl, corners, null, gl.DYNAMIC_DRAW), i: buffer(gl, new Uint32Array([0, 1, 2, 0, 2, 3]), gl.ELEMENT_ARRAY_BUFFER) };
    } else {
      gl.bindBuffer(gl.ARRAY_BUFFER, this.planeBuf.p);
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, corners);
    }
    const model = M.scale(1, -this.yStretch, 1);
    const mv = M.mul(view, model);
    gl.uniformMatrix4fv(P.u.u_mv, false, mv);
    gl.uniformMatrix4fv(P.u.u_mvp, false, M.mul(proj, mv));
    gl.uniform3fv(P.u.u_lo, [-1e30, -1e30, -1e30]);
    gl.uniform3fv(P.u.u_hi, [1e30, 1e30, 1e30]);
    attrib(gl, P, "a_pos", this.planeBuf.p, 3);
    constAttrib(gl, P, "a_t", 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.planeBuf.i);
    const [cr, cg, cb] = hexToRgb(theme().accent);
    gl.uniform4fv(P.u.u_col, [cr, cg, cb, 1]);
    gl.uniform1i(P.u.u_mode, 0);
    gl.uniform1f(P.u.u_alpha, 0.22);
    gl.uniform1f(P.u.u_shade, 0);
    gl.drawElements(gl.TRIANGLES, 6, gl.UNSIGNED_INT, 0);
  }

  _overlay(th) {
    const ctx = this.ctx, dpr = window.devicePixelRatio || 1;
    const W = this.el.clientWidth, H = this.el.clientHeight;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    if (!this.points) return;
    // axis triad
    const { view } = this._matrices();
    const o = [54, H - 54], L = 34;
    const axes = [["x", [1, 0, 0], "#e5484d"], ["y", [0, -1, 0], "#30a46c"], ["z", [0, 0, 1], "#3e63dd"]];
    ctx.lineWidth = 2;
    ctx.font = "bold 12px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (const [name, v, col] of axes) {
      const sx = view[0] * v[0] + view[4] * v[1] + view[8] * v[2];
      const sy = view[1] * v[0] + view[5] * v[1] + view[9] * v[2];
      ctx.strokeStyle = col;
      ctx.fillStyle = col;
      ctx.beginPath();
      ctx.moveTo(o[0], o[1]);
      ctx.lineTo(o[0] + sx * L, o[1] - sy * L);
      ctx.stroke();
      ctx.fillText(name, o[0] + sx * (L + 10), o[1] - sy * (L + 10));
    }
    if (this.mode && this.scale) {
      const ch = Math.min(H - 60, 360);
      if (ch > 20) drawColorbar(ctx, { x: W - 92, y: 20, w: 16, h: ch }, this.scale, th);
    } else if (this.legend.length) {
      drawLegend(ctx, { x: 0, y: 0, w: W, h: H }, this.legend, th);
    }
  }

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

  // ---------------------------------------------------------------- picking
  // nearest visible face under the screen point (CSS px): {point (world), region, nodes, w}.
  // Tests what is drawn: outer faces, the faces between cells and the exact caps only while the clip
  // box cuts the structure, everything inside the (slightly widened) clip box.
  pick(X, Y) {
    if (!this.points) return null;
    const W = this.el.clientWidth, H = this.el.clientHeight;
    if (!W || !H) return null;
    const { view, proj } = this._matrices();
    const nx = (2 * X) / W - 1, ny = 1 - (2 * Y) / H;
    const inv = invert(M.mul(proj, view));
    const unp = (z) => {
      const v = [nx, ny, z, 1];
      const r = [0, 0, 0, 0];
      for (let i = 0; i < 4; i++) for (let k = 0; k < 4; k++) r[i] += inv[k * 4 + i] * v[k];
      return [r[0] / r[3], r[1] / r[3], r[2] / r[3]];
    };
    const a = unp(-1), b = unp(1);
    const best = { t: Infinity };
    const copies = this.mirror ? [1, -1] : [1];
    const cutting = this._cutting();
    const clip = this._clipTol();
    const cx0 = clip[0][0], cx1 = clip[0][1], cy0 = clip[1][0], cy1 = clip[1][1], cz0 = clip[2][0], cz1 = clip[2][1];
    // Möller-Trumbore on scalar locals (no per-triangle allocations)
    const test = (P, arr, k0, k1, o, d, hitInfo) => {
      const ox = o[0], oy = o[1], oz = o[2], dx = d[0], dy = d[1], dz = d[2];
      for (let k = k0; k < k1; k += 3) {
        const i0 = 3 * arr[k], i1 = 3 * arr[k + 1], i2 = 3 * arr[k + 2];
        const ax = P[i0], ay = P[i0 + 1], az = P[i0 + 2];
        const e1x = P[i1] - ax, e1y = P[i1 + 1] - ay, e1z = P[i1 + 2] - az;
        const e2x = P[i2] - ax, e2y = P[i2 + 1] - ay, e2z = P[i2 + 2] - az;
        const px = dy * e2z - dz * e2y, py = dz * e2x - dx * e2z, pz = dx * e2y - dy * e2x;
        const det = e1x * px + e1y * py + e1z * pz;
        if (Math.abs(det) < 1e-30) continue;
        const tx = ox - ax, ty = oy - ay, tz = oz - az;
        const u = (tx * px + ty * py + tz * pz) / det;
        if (u < 0 || u > 1) continue;
        const qx = ty * e1z - tz * e1y, qy = tz * e1x - tx * e1z, qz = tx * e1y - ty * e1x;
        const v = (dx * qx + dy * qy + dz * qz) / det;
        if (v < 0 || u + v > 1) continue;
        const t = (e2x * qx + e2y * qy + e2z * qz) / det;
        if (t < 0 || t >= best.t) continue;
        const hx = ox + t * dx, hy = oy + t * dy, hz = oz + t * dz;
        if (hx < cx0 || hx > cx1 || hy < cy0 || hy > cy1 || hz < cz0 || hz > cz1) continue;
        best.t = t;
        best.point = [hx, hy, hz];
        hitInfo(k, u, v);
      }
    };
    for (const mz of copies) {
      // ray in world coordinates of this copy
      const toW = (p) => [p[0], -p[1] / this.yStretch, p[2] * mz];
      const o = toW(a), e = toW(b), d = sub(e, o);
      for (const r of this.regions) {
        if (!r.visible || r.opacity < 0.3) continue;
        if (r.box && !rayHitsBox(o, d, r.box, best.t)) continue;
        for (const arr of cutting ? [r.outer, r.inner] : [r.outer]) {
          if (!arr || !arr.length) continue;
          test(this.points, arr, 0, arr.length, o, d, (k, u, v) => Object.assign(best, {
            region: r.id, nodes: [arr[k], arr[k + 1], arr[k + 2]], w: [1 - u - v, u, v], cap: null }));
        }
      }
      if (!cutting) continue;
      for (const c of this.caps || []) {
        for (const rg of c.ranges) {
          const r = this.regions.find((q) => q.id === rg.region);
          if (!r || !r.visible || r.opacity < 0.3) continue;
          const tri = c.triangles;
          test(c.pos, tri, rg.start, rg.start + rg.count, o, d, (k, u, v) => {
            // a cap vertex lies on the edge (a, b): weights go to the edge ends
            const ws = [1 - u - v, u, v], nodes = [], w = [];
            for (let j = 0; j < 3; j++) {
              const q = tri[k + j];
              nodes.push(c.a[q], c.b[q]);
              w.push(ws[j] * (1 - c.t[q]), ws[j] * c.t[q]);
            }
            Object.assign(best, { region: r.id, nodes, w, cap: c.axis });
          });
        }
      }
    }
    return best.point ? best : null;
  }

  // ---------------------------------------------------------------- events
  _events() {
    const el = this.ov;
    let drag = null;
    el.addEventListener("contextmenu", (e) => e.preventDefault());
    el.addEventListener("pointerdown", (e) => {
      el.setPointerCapture(e.pointerId);
      drag = { x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, pan: e.button !== 0 || e.shiftKey };
    });
    el.addEventListener("pointermove", (e) => {
      if (!drag) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      drag.x = e.clientX;
      drag.y = e.clientY;
      const c = this.cam;
      if (drag.pan) {
        const W = this.el.clientWidth, H = this.el.clientHeight;
        const s = (2 * c.dist * Math.tan(c.fov / 2)) / Math.max(Math.min(W, H), 1);   // same span as the projection
        const { view } = this._matrices();
        const right = [view[0], view[4], view[8]], up = [view[1], view[5], view[9]];
        for (let i = 0; i < 3; i++) c.target[i] += (-dx * right[i] + dy * up[i]) * s;
      } else {
        c.yaw -= dx * 0.008;
        c.pitch = Math.max(-Math.PI / 2 + 1e-3, Math.min(Math.PI / 2 - 1e-3, c.pitch + dy * 0.008));
      }
      this.render();
      this.onView(c);
    });
    el.addEventListener("pointercancel", () => { drag = null; });
    el.addEventListener("pointerup", (e) => {
      const d = drag;
      drag = null;
      if (d && Math.hypot(e.clientX - d.x0, e.clientY - d.y0) < 4 && e.button === 0) {
        const r = el.getBoundingClientRect();
        this.onPick(this.pick(e.clientX - r.left, e.clientY - r.top));
      }
    });
    el.addEventListener("wheel", (e) => {
      e.preventDefault();
      const r = this.radius || 1;
      const next = this.cam.dist * Math.exp(Math.max(-2, Math.min(2, e.deltaY * (e.deltaMode ? 0.05 : 0.0012))));
      if (Number.isFinite(next)) this.cam.dist = Math.min(Math.max(next, r * 1e-3), r * 1e3);
      this.render();
      this.onView(this.cam);
    }, { passive: false });
    el.addEventListener("dblclick", () => this.fit());
  }
}

function invert(m) {
  const inv = new Float32Array(16);
  inv[0] = m[5] * m[10] * m[15] - m[5] * m[11] * m[14] - m[9] * m[6] * m[15] + m[9] * m[7] * m[14] + m[13] * m[6] * m[11] - m[13] * m[7] * m[10];
  inv[4] = -m[4] * m[10] * m[15] + m[4] * m[11] * m[14] + m[8] * m[6] * m[15] - m[8] * m[7] * m[14] - m[12] * m[6] * m[11] + m[12] * m[7] * m[10];
  inv[8] = m[4] * m[9] * m[15] - m[4] * m[11] * m[13] - m[8] * m[5] * m[15] + m[8] * m[7] * m[13] + m[12] * m[5] * m[11] - m[12] * m[7] * m[9];
  inv[12] = -m[4] * m[9] * m[14] + m[4] * m[10] * m[13] + m[8] * m[5] * m[14] - m[8] * m[6] * m[13] - m[12] * m[5] * m[10] + m[12] * m[6] * m[9];
  inv[1] = -m[1] * m[10] * m[15] + m[1] * m[11] * m[14] + m[9] * m[2] * m[15] - m[9] * m[3] * m[14] - m[13] * m[2] * m[11] + m[13] * m[3] * m[10];
  inv[5] = m[0] * m[10] * m[15] - m[0] * m[11] * m[14] - m[8] * m[2] * m[15] + m[8] * m[3] * m[14] + m[12] * m[2] * m[11] - m[12] * m[3] * m[10];
  inv[9] = -m[0] * m[9] * m[15] + m[0] * m[11] * m[13] + m[8] * m[1] * m[15] - m[8] * m[3] * m[13] - m[12] * m[1] * m[11] + m[12] * m[3] * m[9];
  inv[13] = m[0] * m[9] * m[14] - m[0] * m[10] * m[13] - m[8] * m[1] * m[14] + m[8] * m[2] * m[13] + m[12] * m[1] * m[10] - m[12] * m[2] * m[9];
  inv[2] = m[1] * m[6] * m[15] - m[1] * m[7] * m[14] - m[5] * m[2] * m[15] + m[5] * m[3] * m[14] + m[13] * m[2] * m[7] - m[13] * m[3] * m[6];
  inv[6] = -m[0] * m[6] * m[15] + m[0] * m[7] * m[14] + m[4] * m[2] * m[15] - m[4] * m[3] * m[14] - m[12] * m[2] * m[7] + m[12] * m[3] * m[6];
  inv[10] = m[0] * m[5] * m[15] - m[0] * m[7] * m[13] - m[4] * m[1] * m[15] + m[4] * m[3] * m[13] + m[12] * m[1] * m[7] - m[12] * m[3] * m[5];
  inv[14] = -m[0] * m[5] * m[14] + m[0] * m[6] * m[13] + m[4] * m[1] * m[14] - m[4] * m[2] * m[13] - m[12] * m[1] * m[6] + m[12] * m[2] * m[5];
  inv[3] = -m[1] * m[6] * m[11] + m[1] * m[7] * m[10] + m[5] * m[2] * m[11] - m[5] * m[3] * m[10] - m[9] * m[2] * m[7] + m[9] * m[3] * m[6];
  inv[7] = m[0] * m[6] * m[11] - m[0] * m[7] * m[10] - m[4] * m[2] * m[11] + m[4] * m[3] * m[10] + m[8] * m[2] * m[7] - m[8] * m[3] * m[6];
  inv[11] = -m[0] * m[5] * m[11] + m[0] * m[7] * m[9] + m[4] * m[1] * m[11] - m[4] * m[3] * m[9] - m[8] * m[1] * m[7] + m[8] * m[3] * m[5];
  inv[15] = m[0] * m[5] * m[10] - m[0] * m[6] * m[9] - m[4] * m[1] * m[10] + m[4] * m[2] * m[9] + m[8] * m[1] * m[6] - m[8] * m[2] * m[5];
  let det = m[0] * inv[0] + m[1] * inv[4] + m[2] * inv[8] + m[3] * inv[12];
  det = det ? 1 / det : 0;
  for (let i = 0; i < 16; i++) inv[i] *= det;
  return inv;
}

// [xmin, ymin, zmin, xmax, ymax, zmax] of the nodes of some triangle lists (null when empty)
function triBox(P, ...lists) {
  const b = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
  for (const arr of lists) {
    if (!arr) continue;
    for (let k = 0; k < arr.length; k++) {
      const i = 3 * arr[k];
      for (let j = 0; j < 3; j++) {
        const v = P[i + j];
        if (v < b[j]) b[j] = v;
        if (v > b[j + 3]) b[j + 3] = v;
      }
    }
  }
  return b[0] <= b[3] ? b : null;
}

// does the ray o + t d (0 <= t < tmax) meet the box (slab test, a hair widened)?
function rayHitsBox(o, d, box, tmax) {
  let t0 = 0, t1 = tmax;
  for (let j = 0; j < 3; j++) {
    const e = 1e-6 * Math.max(box[j + 3] - box[j], 1e-12);
    const lo = box[j] - e, hi = box[j + 3] + e;
    if (Math.abs(d[j]) < 1e-300) { if (o[j] < lo || o[j] > hi) return false; continue; }
    let a = (lo - o[j]) / d[j], b = (hi - o[j]) / d[j];
    if (a > b) [a, b] = [b, a];
    t0 = Math.max(t0, a);
    t1 = Math.min(t1, b);
    if (t0 > t1) return false;
  }
  return true;
}
