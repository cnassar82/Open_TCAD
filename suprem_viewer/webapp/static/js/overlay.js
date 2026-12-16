// Canvas-2D decorations shared by the 2D and 3D views: colour bar, material legend, theme colours.

import { lut } from "./colormaps.js";
import { cssVar } from "./util.js";

// computed CSS colours, read once per theme (getComputedStyle per frame is slow)
let themeCache = null, themeKey = null;
export function theme() {
  const key = document.documentElement.dataset.theme || "";
  if (themeCache && themeKey === key) return themeCache;
  themeKey = key;
  return (themeCache = readTheme());
}

function readTheme() {
  return {
    bg: cssVar("--plot-bg") || "#ffffff",
    fg: cssVar("--plot-fg") || "#222",
    muted: cssVar("--plot-muted") || "#777",
    grid: cssVar("--plot-grid") || "rgba(0,0,0,0.08)",
    frame: cssVar("--plot-frame") || "#999",
    accent: cssVar("--accent") || "#0ea5e9",
    panel: cssVar("--plot-panel") || "rgba(255,255,255,0.85)",
    font: cssVar("--plot-font") || "12px system-ui, sans-serif",
  };
}

const lutCache = new Map();
function lutCanvas(name) {
  if (lutCache.has(name)) return lutCache.get(name);
  const c = document.createElement("canvas");
  c.width = 1;
  c.height = 256;
  const ctx = c.getContext("2d");
  const img = ctx.createImageData(1, 256);
  const t = lut(name);
  for (let i = 0; i < 256; i++) for (let j = 0; j < 4; j++) img.data[(255 - i) * 4 + j] = t[i * 4 + j];
  ctx.putImageData(img, 0, 0);
  lutCache.set(name, c);
  return c;
}

// vertical colour bar in rect {x, y, w, h} (CSS px) with the scale's ticks and label
export function drawColorbar(ctx, rect, scale, th) {
  const { x, y, w, h } = rect;
  if (!(h > 0) || !(w > 0)) return;
  ctx.save();
  ctx.imageSmoothingEnabled = true;
  ctx.drawImage(lutCanvas(scale.cmap), x, y, w, h);
  ctx.strokeStyle = th.frame;
  ctx.lineWidth = 1;
  ctx.strokeRect(x + 0.5, y + 0.5, w - 1, h - 1);
  ctx.fillStyle = th.fg;
  ctx.font = th.font;
  ctx.textBaseline = "middle";
  ctx.textAlign = "left";
  let lastY = Infinity;
  for (const k of scale.ticks) {
    const ty = y + h - k.t * h;
    ctx.beginPath();
    ctx.moveTo(x + w, ty);
    ctx.lineTo(x + w + 4, ty);
    ctx.stroke();
    if (Math.abs(lastY - ty) >= 13) {
      ctx.fillText(k.text, x + w + 6, ty);
      lastY = ty;
    }
  }
  ctx.translate(x - 8, y + h / 2);
  ctx.rotate(-Math.PI / 2);
  ctx.textAlign = "center";
  ctx.textBaseline = "bottom";
  ctx.fillText(scale.label, 0, 0);
  ctx.restore();
}

// legend box at the top right of `plot` with [{colour, text}]
export function drawLegend(ctx, plot, items, th) {
  if (!items.length) return;
  ctx.save();
  ctx.font = th.font;
  const pad = 8, sw = 12, lh = 18;
  const w = Math.max(...items.map((i) => ctx.measureText(i.text).width)) + sw + pad * 3;
  const h = items.length * lh + pad * 1.2;
  const x = plot.x + plot.w - w - 10, y = plot.y + 10;
  ctx.fillStyle = th.panel;
  ctx.strokeStyle = th.frame;
  roundRect(ctx, x, y, w, h, 6);
  ctx.fill();
  ctx.stroke();
  ctx.textBaseline = "middle";
  items.forEach((it, i) => {
    const yy = y + pad + i * lh + lh / 2 - 2;
    ctx.fillStyle = it.colour;
    roundRect(ctx, x + pad, yy - sw / 2, sw, sw, 3);
    ctx.fill();
    ctx.strokeStyle = "rgba(0,0,0,0.35)";
    ctx.stroke();
    ctx.fillStyle = th.fg;
    ctx.fillText(it.text, x + pad * 2 + sw, yy);
  });
  ctx.restore();
}

export function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

// device-pixel-ratio aware canvas sizing; returns true when the size changed
export function fitCanvas(canvas, w, h) {
  const dpr = window.devicePixelRatio || 1;
  const W = Math.max(1, Math.round(w * dpr)), H = Math.max(1, Math.round(h * dpr));
  if (canvas.width === W && canvas.height === H) return false;
  canvas.width = W;
  canvas.height = H;
  canvas.style.width = w + "px";
  canvas.style.height = h + "px";
  return true;
}
