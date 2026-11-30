"""Extract data series from the vector Excel charts of UCB/ERL M05/15 (CMOS161).

Each chart: page, plot-area box in page points (x0, x1, y_top, y_bottom) = axis extents, axis
ranges (xmin, xmax, ymin, ymax), log flags.  Lines (open polylines) and markers (small closed
shapes or single-point marker paths) are collected per colour inside the box.
"""
import json
import math
import sys
from collections import defaultdict
from svgpaths import paths, color


def area_boxes(svg, fill='#c0c0c0'):
    """grey plot areas (Excel default) on the page, top to bottom"""
    boxes = []
    for p in paths(svg):
        if color(p['fill']) == fill:
            for pts, cl in p['sub']:
                if len(pts) >= 4:
                    xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
                    boxes.append((min(xs), max(xs), min(ys), max(ys)))
    return sorted(set(boxes), key=lambda b: b[2])


def cluster(ms, r):
    """merge marker fragments closer than r (pts) into their mean"""
    groups = []
    for a, b in sorted(ms):
        for g in groups:
            if abs(g[0] / g[2] - a) < r and abs(g[1] / g[2] - b) < r:
                g[0] += a; g[1] += b; g[2] += 1
                break
        else:
            groups.append([a, b, 1])
    return sorted((g[0] / g[2], g[1] / g[2]) for g in groups)


def extract(svg, box, xr, yr, xlog=False, ylog=False, tol=3.0):
    x0, x1, yt, yb = box
    xmin, xmax, ymin, ymax = xr + yr

    def X(px):
        f = (px - x0) / (x1 - x0)
        return 10 ** (math.log10(xmin) + f * (math.log10(xmax) - math.log10(xmin))) if xlog else xmin + f * (xmax - xmin)

    def Y(py):
        f = (yb - py) / (yb - yt)
        return 10 ** (math.log10(ymin) + f * (math.log10(ymax) - math.log10(ymin))) if ylog else ymin + f * (ymax - ymin)

    inside = lambda q: x0 - tol <= q[0] <= x1 + tol and yt - tol <= q[1] <= yb + tol
    lines, marks = defaultdict(list), defaultdict(list)
    for p in paths(svg):
        col = color(p['stroke']) if p['stroke'] and p['stroke'] != 'none' else color(p['fill'])
        if col in (None, 'none', '#c0c0c0', '#ffffff', '#808080'):
            continue
        for pts, cl in p['sub']:
            if not pts or not all(inside(q) for q in pts):
                continue
            xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
            size = max(max(xs) - min(xs), max(ys) - min(ys))
            if cl and size < 8:
                marks[col].append((sum(xs) / len(xs), sum(ys) / len(ys)))
            elif not cl and len(pts) >= 3 and p['width'] > 0.3:
                lines[col].append(pts)
            elif not cl and len(pts) == 2 and p['width'] > 0.3 and size < 8:   # 'x' marker strokes
                marks[col + '_x'].append(((xs[0] + xs[1]) / 2, (ys[0] + ys[1]) / 2))
    out = {}
    for col, ls in lines.items():
        ls = sorted((l for l in ls if len(l) >= 5), key=lambda l: sum(q[1] for q in l) / len(l))
        for k, l in enumerate(ls):   # top (highest y value) first
            out[f'{col}:line{k}'] = [(X(a), Y(b)) for a, b in l]
    for col, ms in marks.items():
        uniq = cluster(ms, 2.6 if col.endswith('_x') else 0.3)
        out[col + ':markers'] = [(X(a), Y(b)) for a, b in uniq]
    return out


if __name__ == '__main__':
    svg = sys.argv[1]
    for b in area_boxes(svg):
        print('area', [round(v, 2) for v in b])


def ticks(svg, box, tol=6):
    """x tick positions along the bottom edge and y tick positions along the left/right edge (page pts)"""
    x0, x1, yt, yb = box
    xt, yl, yr = set(), set(), set()
    for p in paths(svg):
        if color(p['stroke']) != '#000000' or p['width'] > 0.3:
            continue
        for pts, cl in p['sub']:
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
