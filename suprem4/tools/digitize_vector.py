"""Extract data series from vector charts in SVG pages exported by pdftocairo.

Combines SVG path parsing (formerly decks/ucbcmos161/tools/svgpaths.py) with
plot-area and curve/marker extraction (formerly decks/ucbcmos161/tools/digitize.py).
"""

from __future__ import annotations

from collections import defaultdict
import math
import re
import sys
import xml.etree.ElementTree as ET

NUM = r"-?\d+(?:\.\d+)?(?:e-?\d+)?"


def matrix(t: str | None) -> tuple[float, float, float, float, float, float]:
    if not t:
        return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    m = re.match(r"matrix\(([^)]*)\)", t)
    if not m:
        return (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    vals = tuple(float(v) for v in m[1].replace(",", " ").split())
    return vals  # type: ignore[return-value]


def mul(m, n):
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (
        a * A + c * B,
        b * A + d * B,
        a * C + c * D,
        b * C + d * D,
        a * E + c * F + e,
        b * E + d * F + f,
    )


def subpaths(d: str):
    """[(points, closed)] for M/L/Z/C paths (curves: end points only)."""
    out, cur, closed = [], [], False
    toks = re.findall(r"[MLCZ]|" + NUM, d)
    i, cmd = 0, None
    while i < len(toks):
        t = toks[i]
        if t in "MLCZ":
            cmd = t
            i += 1
            if t == "Z":
                closed = True
            if t == "M":
                if cur:
                    out.append((cur, closed))
                cur, closed = [], False
            continue
        if cmd in ("M", "L"):
            cur.append((float(toks[i]), float(toks[i + 1])))
            i += 2
        elif cmd == "C":
            cur.append((float(toks[i + 4]), float(toks[i + 5])))
            i += 6
        else:
            i += 1
    if cur:
        out.append((cur, closed))
    return out


def paths(svg):
    """Return list of dict(stroke, fill, width, sub=[(pts, closed)]) in page coordinates."""
    root = ET.parse(svg).getroot()
    res = []

    def walk(el, m):
        m = mul(m, matrix(el.get("transform")))
        tag = el.tag.split("}")[-1]
        if tag in ("defs", "symbol", "clipPath", "mask"):
            return
        if tag == "path" and el.get("d") and (el.get("stroke") or el.get("fill")):
            a, b, c, d_, e, f = m
            sp = [
                ([(a * x + c * y + e, b * x + d_ * y + f) for x, y in pts], cl)
                for pts, cl in subpaths(el.get("d"))
            ]
            res.append(
                dict(
                    stroke=el.get("stroke"),
                    fill=el.get("fill"),
                    width=float(el.get("stroke-width") or 0),
                    sub=sp,
                )
            )
        for ch in el:
            walk(ch, m)

    walk(root, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0))
    return res


def color(s: str | None) -> str | None:
    if not s or not s.startswith("rgb"):
        return s
    v = [round(float(x.strip(" %")) * 2.55) for x in s[4:-1].split(",")]
    return "#%02x%02x%02x" % tuple(v)


def area_boxes(svg, fill: str = "#c0c0c0"):
    """Grey plot areas (Excel default) on the page, top to bottom."""
    boxes = []
    for p in paths(svg):
        if color(p["fill"]) == fill:
            for pts, _cl in p["sub"]:
                if len(pts) >= 4:
                    xs = [q[0] for q in pts]
                    ys = [q[1] for q in pts]
                    boxes.append((min(xs), max(xs), min(ys), max(ys)))
    return sorted(set(boxes), key=lambda b: b[2])


def cluster(ms, r: float):
    """Merge marker fragments closer than r (pts) into their mean."""
    groups = []
    for a, b in sorted(ms):
        for g in groups:
            if abs(g[0] / g[2] - a) < r and abs(g[1] / g[2] - b) < r:
                g[0] += a
                g[1] += b
                g[2] += 1
                break
        else:
            groups.append([a, b, 1])
    return sorted((g[0] / g[2], g[1] / g[2]) for g in groups)


def extract(svg, box, xr, yr, xlog: bool = False, ylog: bool = False, tol: float = 3.0):
    x0, x1, yt, yb = box
    xmin, xmax, ymin, ymax = xr + yr

    def X(px):
        f = (px - x0) / (x1 - x0)
        return (
            10 ** (math.log10(xmin) + f * (math.log10(xmax) - math.log10(xmin)))
            if xlog
            else xmin + f * (xmax - xmin)
        )

    def Y(py):
        f = (yb - py) / (yb - yt)
        return (
            10 ** (math.log10(ymin) + f * (math.log10(ymax) - math.log10(ymin)))
            if ylog
            else ymin + f * (ymax - ymin)
        )

    inside = lambda q: x0 - tol <= q[0] <= x1 + tol and yt - tol <= q[1] <= yb + tol
    lines, marks = defaultdict(list), defaultdict(list)
    for p in paths(svg):
        col = color(p["stroke"]) if p["stroke"] and p["stroke"] != "none" else color(p["fill"])
        if col in (None, "none", "#c0c0c0", "#ffffff", "#808080"):
            continue
        for pts, cl in p["sub"]:
            if not pts or not all(inside(q) for q in pts):
                continue
            xs = [q[0] for q in pts]
            ys = [q[1] for q in pts]
            size = max(max(xs) - min(xs), max(ys) - min(ys))
            if cl and size < 8:
                marks[col].append((sum(xs) / len(xs), sum(ys) / len(ys)))
            elif not cl and len(pts) >= 3 and p["width"] > 0.3:
                lines[col].append(pts)
            elif not cl and len(pts) == 2 and p["width"] > 0.3 and size < 8:
                marks[col + "_x"].append(((xs[0] + xs[1]) / 2, (ys[0] + ys[1]) / 2))
    out = {}
    for col, ls in lines.items():
        ls = sorted((l for l in ls if len(l) >= 5), key=lambda l: sum(q[1] for q in l) / len(l))
        for k, l in enumerate(ls):
            out[f"{col}:line{k}"] = [(X(a), Y(b)) for a, b in l]
    for col, ms in marks.items():
        uniq = cluster(ms, 2.6 if col.endswith("_x") else 0.3)
        out[col + ":markers"] = [(X(a), Y(b)) for a, b in uniq]
    return out


def ticks(svg, box, tol: float = 6.0):
    """x tick positions along the bottom edge and y tick positions along left/right edges (pts)."""
    x0, x1, yt, yb = box
    xt, yl, yr = set(), set(), set()
    for p in paths(svg):
        if color(p["stroke"]) != "#000000" or p["width"] > 0.3:
            continue
        for pts, _cl in p["sub"]:
            if len(pts) != 2:
                continue
            (a, b), (c, d) = pts
            if abs(a - c) < 0.01 and abs(b - d) < 8 and abs(max(b, d) - yb) < tol and x0 - tol <= a <= x1 + tol:
                xt.add(round(a, 2))
            if abs(b - d) < 0.01 and abs(a - c) < 8 and yt - tol <= b <= yb + tol:
                if abs(max(a, c) - x0) < tol or abs(min(a, c) - x0) < tol:
                    yl.add(round(b, 2))
                elif abs(min(a, c) - x1) < tol or abs(max(a, c) - x1) < tol:
                    yr.add(round(b, 2))
    return sorted(xt), sorted(yl), sorted(yr)


if __name__ == "__main__":
    svg_path = sys.argv[1]
    for b in area_boxes(svg_path):
        print("area", [round(v, 2) for v in b])
