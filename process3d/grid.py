"""Graded 1D grid lines (column grid in x and z, cell lists in y)."""
from __future__ import annotations

import numpy as np

TOL = 1e-6  # um: positions closer than this are one line


def graded_lines(lo: float, hi: float, anchors=(), *, spac: float = 0.1,
                 ratio: float = 1.3, end_spac: float | None = None, cap=None,
                 end_spac_hi: float | None = None) -> np.ndarray:
    """Lines from lo to hi with a line on every anchor.

    anchors: iterable of (position, spacing). Spacing grows away from each anchor by at most
    `ratio` per cell and never exceeds `spac` or cap(x) (optional callable). The ends get
    `end_spac` (default `spac`); `end_spac_hi`, if given, the hi end instead.
    """
    if hi <= lo:
        raise ValueError(f"empty interval [{lo}, {hi}]")
    if not spac > 0 or (end_spac is not None and not end_spac > 0) \
            or (end_spac_hi is not None and not end_spac_hi > 0):
        raise ValueError(f"grid spacing must be positive (spac={spac}, end_spac={end_spac})")
    if hi - lo <= TOL:
        return np.array([lo, hi], float)
    end = spac if end_spac is None else end_spac
    end_hi = end if end_spac_hi is None else end_spac_hi
    pts = [(lo, end), (hi, end_hi)]
    pts += [(float(p), float(s)) for p, s in anchors if lo - TOL <= p <= hi + TOL]
    pts.sort()
    merged: list[list[float]] = []
    for p, s in pts:
        p = min(max(p, lo), hi)
        if merged and p - merged[-1][0] <= TOL:
            merged[-1][1] = min(merged[-1][1], s)
        else:
            merged.append([p, s])
    # the ends stay exactly lo and hi (an anchor within TOL of an end merged into it)
    merged[0][0], merged[-1][0] = lo, hi
    if len(merged) == 1:
        merged.append([hi, end_hi])
    pos = np.array([m[0] for m in merged])
    sp = np.array([max(m[1], 1e-5) for m in merged])
    g = max(ratio - 1.0, 1e-3)

    def size(x):
        h = min(spac, float(np.min(sp + g * np.abs(x - pos))))
        return min(h, cap(x)) if cap is not None else h

    lines = [pos[0]]
    for a, b in zip(pos[:-1], pos[1:]):
        seg = [a]
        x = a
        while x < b - 1e-12:
            h = size(x)
            h = min(h, size(x + h))  # not larger than the spacing where the step lands
            x += h
            seg.append(x)
        # the march overshoots b: scale the segment down so its last line is b (ratios kept,
        # no cell larger than asked)
        seg = a + (np.array(seg) - a) * (b - a) / (seg[-1] - a)
        lines.extend(seg[1:])
    return np.array(lines)


def centers(edges: np.ndarray) -> np.ndarray:
    return 0.5 * (edges[:-1] + edges[1:])


def line_spacing(lines):
    """Spacing function of SUPREM `line` cards [(loc, spac)]: geometric between cards,
    constant beyond the ends."""
    pts = sorted((float(a), float(b)) for a, b in lines)
    locs = np.array([p[0] for p in pts])
    logs = np.log([p[1] for p in pts])

    def f(x):
        return float(np.exp(np.interp(x, locs, logs)))
    return f
