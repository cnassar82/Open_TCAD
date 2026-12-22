"""Isotropic etch that also works sideways: under masks, into the sides of a layer stack, inside open gaps.

The etchant starts on every face of the material that the ambient touches and moves through that material
alone, at the same speed in every direction. T(x, y, z) is the etched depth at which it reaches each point:
exact from the faces themselves, then carried from point to point through the material (the relaxation of the
growth front in epitaxy.py). What lies behind another material is reached only by a way around it. What is
left under an overhang becomes a `gas` layer.
"""
from __future__ import annotations

import math

import numpy as np

from .epitaxy import MAX_LEVELS, Front, GrowthShape, open_gaps
from .stack import EPS, GAS, Layer, Stack, material_name

LEVELS_PER_THICK = 32


class EtchFront(Front):
    """Arrival times of an etchant in `material`, up to the depth `thick` (um)."""

    def __init__(self, stack: Stack, material: str, thick: float):
        self.stack = st = stack
        self.thick = float(thick)
        if not self.thick > 0:
            raise ValueError("an isotropic etch needs a depth > 0")
        nx, nz = st.shape
        self.nc = nx * nz
        nl = len(st.layers)
        y_if = st.interfaces().reshape(nl + 1, -1)
        self.y_top, self.y_bot = y_if[1:], y_if[:-1]
        self.present = np.stack([l.T.ravel() > EPS for l in st.layers])
        self.target = [k for k, l in enumerate(st.layers) if l.material == material]
        reached = open_gaps(st)
        # the open space of each column as intervals (top, bottom), the ambient first
        self.open = [(np.full(self.nc, -np.inf), st.surface().ravel())]
        for k, r in reached.items():
            r = r.ravel()
            self.open.append((np.where(r, self.y_top[k], np.inf), np.where(r, self.y_bot[k], -np.inf)))
        self.y = None
        here = [self.present[k] for k in self.target]
        if not any(h.any() for h in here):
            return
        lo = min(float(self.y_top[k][h].min()) for k, h in zip(self.target, here) if h.any())
        hi = max(float(self.y_bot[k][h].max()) for k, h in zip(self.target, here) if h.any())
        hi = min(hi, max(float(b[np.isfinite(b)].max()) for _, b in self.open if np.isfinite(b).any()) + 1.1 * self.thick)
        thin = min(float((self.y_bot[k] - self.y_top[k])[h].min()) for k, h in zip(self.target, here) if h.any())
        self.dy = max(min(self.thick / LEVELS_PER_THICK, max(thin / 4, self.thick / 256)), (hi - lo) / MAX_LEVELS)
        if self.dy > self.thick / 4:
            raise ValueError(f"an etch of {1e3 * self.thick:g} nm on {1e3 * (hi - lo):g} nm of topography is too "
                             "shallow for the front solver")
        self.y = lo + self.dy * (np.arange(int(math.ceil((hi - lo) / self.dy)) + 1) + 0.5)
        y = self.y
        self.gas = np.zeros((self.nc, len(y)), bool)               # where the front may go: the material itself
        for k in self.target:
            self.gas |= self.present[k][:, None] & (y > self.y_top[k][:, None]) & (y < self.y_bot[k][:, None])
        self.rid = np.cumsum(~self.gas, axis=1).astype(np.int32)
        self._offsets = {}
        self.t = self._start()
        shape = GrowthShape()
        self._relax(self.t, self.gas, shape, self.thick + 2 * self.dy, 1.0)

    def _start(self):
        """Depth below the open faces: straight up and down, and from the columns around."""
        y, gas = self.y, self.gas
        ny = len(y)
        t = np.full(gas.shape, np.inf)
        # vertically: the run of material a level lies in ends at open space
        for top, bot in self.open:
            for face, sign in ((bot, 1.0), (top, -1.0)):           # material below an open space, above one
                ok = np.isfinite(face)
                touching = np.zeros(self.nc, bool)
                for k in self.target:
                    edge = self.y_top[k] if sign > 0 else self.y_bot[k]
                    touching |= self.present[k] & (np.abs(edge - np.where(ok, face, 1e9)) < 2 * EPS)
                c = np.nonzero(touching)[0]
                if not c.size:
                    continue
                d = sign * (y - face[c][:, None])
                first = np.clip(np.searchsorted(y, face[c]) - (sign < 0), 0, ny - 1)
                run = self.rid[c, first][:, None]
                t[c] = np.minimum(t[c], np.where(gas[c] & (d >= 0) & (self.rid[c] == run), d, np.inf))
        # sideways, to the edge of the open column
        for ox, oz in self.RING:
            c, n, _, _, ex, ez, sides = self._pairs(ox, oz)
            use = gas[c].any(axis=1)
            c, n, e2 = c[use], n[use], (ex ** 2 + ez ** 2)[use][:, None]
            free = gas[c]
            if sides is not None:                                  # around a corner, not through a closed one
                s = [q[use] for q in sides]
                free = free & (self._passes(s[0]) | self._passes(s[1]))
            for top, bot in self.open:
                a, b = top[n][:, None], bot[n][:, None]
                if not (b > a).any():
                    continue
                dv = np.maximum(np.maximum(a - y, y - b), 0.0)
                d = np.sqrt(e2 + dv * dv)
                # above or below the opening: the material must reach down to it in this column
                d = np.where(free & (b > a) & (d <= self.thick + 2 * self.dy), d, np.inf)
                away = np.isfinite(d) & (dv > 0)
                if away.any():
                    r, m = self.rid[c], np.arange(len(c))

                    def run_at(level, end):                        # in the run of material that meets the opening's end
                        q = np.clip(level, 0, ny - 1)
                        met = gas[c, q] & (np.abs(y[q] - end[:, 0]) <= self.dy)
                        return (r == r[m, q][:, None]) & met[:, None]
                    same = np.where(y < a, run_at(np.searchsorted(y, a[:, 0]) - 1, a) | run_at(np.searchsorted(y, a[:, 0]), a),
                                    run_at(np.searchsorted(y, b[:, 0]), b) | run_at(np.searchsorted(y, b[:, 0]) - 1, b))
                    d = np.where(away & ~same, np.inf, d)
                t[c] = np.minimum(t[c], d)
        return t

    def _passes(self, c):
        """Levels of the columns c the etchant can be in: the material or open space."""
        out = self.gas[c].copy()
        for top, bot in self.open:
            out |= (self.y > top[c][:, None]) & (self.y < bot[c][:, None])
        return out

    def removed(self, c, k):
        """[(y bottom, y top)] etched out of layer k in column c, bottom up."""
        y, t, dy, depth = self.y, self.t[c], self.dy, self.thick
        top, bot = self.y_top[k, c], self.y_bot[k, c]
        idx = np.nonzero((y > top) & (y < bot))[0]
        if not idx.size:
            return []
        a, b = idx[0], idx[-1]

        def edge(j, step):
            q = j + step
            end = bot if step > 0 else top
            if q < 0 or q >= len(y) or not self.gas[c, q]:         # up to the end of the material
                return end if a <= q <= b or j in (a, b) else y[j]
            f = (depth - t[j]) / (t[q] - t[j]) if np.isfinite(t[q]) and t[q] > t[j] else (depth - t[j]) / dy
            v = y[j] + step * dy * min(max(f, 0.0), 1.0)
            return min(v, bot) if step > 0 else max(v, top)
        out, j = [], b
        gone = t <= depth
        while j >= a:
            if not gone[j]:
                j -= 1
                continue
            e = j
            while e - 1 >= a and gone[e - 1]:
                e -= 1
            lo = bot if j == b and (b + 1 >= len(y) or not self.gas[c, b + 1] or gone[b + 1]) else edge(j, 1)
            up = top if e == a and (a == 0 or not self.gas[c, a - 1] or gone[a - 1]) else edge(e, -1)
            if lo - up > 10 * EPS:
                out.append((lo, up))
            j = e - 1
        return out


def etch_undercut(stack: Stack, material: str, thick: float):
    """(stack after an isotropic etch of `material` by `thick`, ids of the layers it cut). The dopant of
    what is left stays where it is."""
    material = material_name(material)
    st = stack.copy()
    front = EtchFront(st, material, thick)
    if front.y is None:
        return st, frozenset()
    shape, layers, cut = st.shape, [], frozenset()
    reach = (front.t <= front.thick).any(axis=1)
    for k, layer in enumerate(st.layers):
        runs = {}
        if k in front.target:
            runs = {c: r for c in np.nonzero(front.present[k] & reach)[0] if (r := front.removed(c, k))}
        if not runs:
            layers.append(layer)
            continue
        cut |= layer.uids
        n = max(len(r) for r in runs.values())
        rest, gap = np.zeros((n + 1, front.nc)), np.zeros((n, front.nc))
        rest[0] = layer.T.ravel()
        for c, r in runs.items():
            y = front.y_bot[k, c]
            for q, (lo, up) in enumerate(r):
                rest[q, c], gap[q, c], y = max(y - lo, 0.0), lo - up, up
            rest[len(r), c] = max(y - front.y_top[k, c], 0.0)
        for q in range(n + 1):
            T = np.where(rest[q] > 2 * EPS, rest[q], 0.0) if k else rest[q]
            if q and gap[q - 1].any():
                layers.append(Layer(GAS, (gap[q - 1]).reshape(shape)))
            layers.append(Layer(material, T.reshape(shape), layer.uids))
            lost = rest[q] - T                                     # a sliver goes with the gap beside it
            if lost.any():
                layers.append(Layer(GAS, lost.reshape(shape)))
    st.layers = layers
    covered = np.zeros(shape, bool)
    for layer in reversed(st.layers):                              # what is open from above is no gap
        if layer.material == GAS:
            layer.T = np.where(covered, layer.T, 0.0)
        covered |= (layer.T > EPS) & (layer.material != GAS)
    st.layers = [st.layers[0]] + [l for l in st.layers[1:] if l.T.max() > EPS]
    return st, cut
