// Minimal WebGL2 helpers.

export function program(gl, vsrc, fsrc) {
  const sh = (type, src) => {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) + "\n" + src);
    return s;
  };
  const p = gl.createProgram();
  const vs = sh(gl.VERTEX_SHADER, vsrc), fs = sh(gl.FRAGMENT_SHADER, fsrc);
  gl.attachShader(p, vs);
  gl.attachShader(p, fs);
  gl.linkProgram(p);
  // the linked program keeps the code: the shader objects can go
  gl.detachShader(p, vs);
  gl.detachShader(p, fs);
  gl.deleteShader(vs);
  gl.deleteShader(fs);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  const u = {};
  const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
  for (let i = 0; i < n; i++) {
    const info = gl.getActiveUniform(p, i);
    u[info.name.replace(/\[0\]$/, "")] = gl.getUniformLocation(p, info.name);
  }
  const a = {};
  const na = gl.getProgramParameter(p, gl.ACTIVE_ATTRIBUTES);
  for (let i = 0; i < na; i++) {
    const info = gl.getActiveAttrib(p, i);
    a[info.name] = gl.getAttribLocation(p, info.name);
  }
  return { p, u, a };
}

// attribute location (cached at link time; -1 when the shader does not use it)
export function loc(prog, name) {
  return name in prog.a ? prog.a[name] : -1;
}

export function buffer(gl, data, target = null, usage = null) {
  const b = gl.createBuffer();
  const t = target || gl.ARRAY_BUFFER;
  gl.bindBuffer(t, b);
  gl.bufferData(t, data, usage || gl.STATIC_DRAW);
  return b;
}

export function attrib(gl, prog, name, buf, size, type = null) {
  const l = loc(prog, name);
  if (l < 0) return;
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.enableVertexAttribArray(l);
  gl.vertexAttribPointer(l, size, type || gl.FLOAT, false, 0, 0);
}

// a constant value for an attribute (no buffer)
export function constAttrib(gl, prog, name, value) {
  const l = loc(prog, name);
  if (l < 0) return;
  gl.disableVertexAttribArray(l);
  gl.vertexAttrib1f(l, value);
}

export function lutTexture(gl, rgba, tex = null) {
  tex = tex || gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, rgba.length / 4, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, rgba);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  return tex;
}

export function dataTexture(gl, rgba, width, tex = null) {
  tex = tex || gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, width, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, rgba);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  return tex;
}

// GLSL: colour lookup shared by the 2D and 3D shaders.
// "No value" vertices carry t = NAN_T (-1e6); valid ones are clamped to [T_MIN, T_MAX] (see
// colormaps.js). Across a triangle with one no-value corner the interpolated t falls below -1e3 as
// soon as that corner weighs more than ~1e-3, so the whole triangle shows the no-value colour
// instead of a fringe of the lowest colour.
export const LUT_GLSL = `
uniform sampler2D u_lut;
uniform vec4 u_nan;
vec4 lutColour(float t) {
  if (t < -1.0e3) return u_nan;
  float c = clamp(t, 0.0, 1.0);
  return vec4(texture(u_lut, vec2(c * (255.0 / 256.0) + 0.5 / 256.0, 0.5)).rgb, 1.0);
}
`;
