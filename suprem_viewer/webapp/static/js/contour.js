// Contour lines over triangles with per-corner values (marching triangles).

// pos: Float32Array (M*6: x0 y0 x1 y1 x2 y2 per triangle), val: Float32Array (M*3), level: number,
// keep: optional Uint8Array per triangle. Returns Float32Array of segments (x0 y0 x1 y1 ...).
export function contourSegments(pos, val, level, keep = null) {
  const m = val.length / 3;
  let out = new Float32Array(1024);
  let n = 0;
  const push = (a, b, c, d) => {
    if (n + 4 > out.length) {
      const o = new Float32Array(out.length * 2);
      o.set(out);
      out = o;
    }
    out[n++] = a; out[n++] = b; out[n++] = c; out[n++] = d;
  };
  const px = [0, 0, 0], py = [0, 0, 0];
  for (let t = 0; t < m; t++) {
    if (keep && !keep[t]) continue;
    const s0 = val[3 * t] - level, s1 = val[3 * t + 1] - level, s2 = val[3 * t + 2] - level;
    if (!(Number.isFinite(s0) && Number.isFinite(s1) && Number.isFinite(s2))) continue;
    const p0 = s0 > 0, p1 = s1 > 0, p2 = s2 > 0;
    if (p0 === p1 && p1 === p2) continue;
    let k = 0;
    const s = [s0, s1, s2];
    for (let e = 0; e < 3; e++) {
      const a = e, b = (e + 1) % 3;
      if ((s[a] > 0) !== (s[b] > 0)) {
        const f = s[a] / (s[a] - s[b]);
        px[k] = pos[6 * t + 2 * a] + f * (pos[6 * t + 2 * b] - pos[6 * t + 2 * a]);
        py[k] = pos[6 * t + 2 * a + 1] + f * (pos[6 * t + 2 * b + 1] - pos[6 * t + 2 * a + 1]);
        k++;
      }
    }
    if (k === 2 && (px[0] !== px[1] || py[0] !== py[1]) && Number.isFinite(px[0] + py[0] + px[1] + py[1])) push(px[0], py[0], px[1], py[1]);
  }
  return out.subarray(0, n);
}
