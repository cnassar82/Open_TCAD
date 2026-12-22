"""Per-column volume cells over a layer stack, doping fields and their remap.

Every column gets its own 1D cell list from its surface to the substrate bottom, with a
cell boundary on each of its layer interfaces (graded from them) and the deck's `line y`
spacings in the bulk. Cells are stored flat, column by column, top to bottom:

    col[i], y0[i] < y1[i], layer[i] (index into stack.layers), mat[i]
    start[c] .. start[c+1]: the cells of column c (c = ix * nz + iz)
"""
from __future__ import annotations

import numpy as np

from .grid import graded_lines, line_spacing
from .stack import EPS, Stack, like



def column_keys(*meshes):
    """(stride, y0) for flat per-column keys col * stride + (y - y0): every column's y
    range maps into its own interval, whatever the depth span of the meshes."""
    lo = min(float(m.y0.min()) for m in meshes if m.n)
    hi = max(float(m.y1.max()) for m in meshes if m.n)
    return (hi - lo) + 1.0, lo


class ColumnMesh:
    def __init__(self, stack: Stack, background=((0.0, 0.01), (10.0, 1.0)), *,
                 h_if: float = 0.002, ratio: float = 1.3, h_max: float = 1.0):
        self.stack = stack
        self.background = [(float(a), float(b)) for a, b in background]
        self.h_if, self.ratio, self.h_max = h_if, ratio, h_max
        self._bg = line_spacing(self.background)
        nx, nz = stack.shape
        y_if = stack.interfaces()                       # (nl + 1, nx, nz)
        present = np.stack([l.T > EPS for l in stack.layers])  # (nl, nx, nz)
        cache: dict = {}
        cols, starts, Y0, Y1, LAY = [], [0], [], [], []
        for ix in range(nx):
            for iz in range(nz):
                ks = np.nonzero(present[:, ix, iz])[0]
                if not ks.size:
                    raise ValueError(f"column ({ix}, {iz}) holds no material (no layer thicker "
                                     f"than {EPS} um)")
                yi = y_if[:, ix, iz]
                # 1e-10 um: columns share cells only if their interfaces agree well below the
                # remap's 1e-9 um same-position test
                key = tuple(np.round(np.concatenate([yi[ks], yi[ks + 1]]), 10)) + tuple(ks)
                hit = cache.get(key)
                if hit is None:
                    hit = cache[key] = self._column_cells(yi, ks)
                yb, lay = hit
                Y0.append(yb[:-1])
                Y1.append(yb[1:])
                LAY.append(lay)
                cols.append(np.full(len(lay), ix * nz + iz))
                starts.append(starts[-1] + len(lay))
        self.col = np.concatenate(cols)
        self.y0 = np.concatenate(Y0)
        self.y1 = np.concatenate(Y1)
        self.layer = np.concatenate(LAY)
        self.start = np.array(starts)
        self.set_materials()
        self.fields: dict[str, np.ndarray] = {}
        self.n_unique = len(cache)

    # -------------------------------------------------------------- building
    def _column_cells(self, yi, ks):
        """Cell boundaries and layer index of one column (layers ks present, bottom up)."""
        top, bottom = yi[ks[-1] + 1], yi[0]
        anchors = []
        for k in ks:
            T = yi[k] - yi[k + 1]
            h = max(min(self.h_if, T / 3.0), 1e-4)
            for y in (yi[k], yi[k + 1]):
                anchors.append((y, h))
        yb = graded_lines(top, bottom, anchors, spac=self.h_max, ratio=self.ratio,
                          end_spac=min(a[1] for a in anchors), cap=self._bg)
        mid = 0.5 * (yb[:-1] + yb[1:])
        # layer of each cell: interfaces yi decrease with k
        lay = np.searchsorted(-yi, -mid) - 1
        lay = np.clip(lay, 0, len(yi) - 2)
        return yb, lay

    def set_materials(self):
        """mat: the material whose physics a cell uses; name: the material it is (sige, teos, ...)."""
        names = [l.material for l in self.stack.layers]
        self.name = np.array(names, dtype=object)[self.layer]
        self.mat = np.array([like(m) for m in names], dtype=object)[self.layer]

    # --------------------------------------------------------------- queries
    @property
    def n(self):
        return len(self.y0)

    @property
    def h(self):
        return self.y1 - self.y0

    def column_xz(self):
        nz = self.stack.shape[1]
        ix, iz = np.divmod(self.col, nz)
        return ix, iz

    def volume(self):
        """Cell volumes, um^3."""
        ix, iz = self.column_xz()
        dx = np.diff(self.stack.xe)[ix]
        dz = np.diff(self.stack.ze)[iz]
        return dx * dz * self.h

    def total(self, name: str, material: str | None = None) -> float:
        """Integral of a field (cm^-3 um^3)."""
        v = self.fields[name] * self.volume()
        if material is not None:
            v = v[self.mat == material]
        return float(v.sum())

    def add_field(self, name):
        if name not in self.fields:
            self.fields[name] = np.zeros(self.n)
        return self.fields[name]

    # ----------------------------------------------------------------- remap
    def remapped(self, new_stack: Stack, transfer=None, follow_top=None, fixed=frozenset()) -> "ColumnMesh":
        """A mesh on new_stack with every field carried over conservatively.

        Each new layer takes the dopant of the old layers whose ids it holds (merges unite
        ids), placed by the edge of the layer that did not move: bottom fixed -> material
        added or removed on top; same thickness -> rigid shift; else top fixed -> added or
        removed at the bottom (oxide growing into silicon). Material that is new holds no
        dopant. `transfer` (optional) is called as transfer(old_mesh, new_mesh) to move the
        dopant of converted material (silicon consumed by oxidation). `follow_top`: layer
        uids whose dopant moves rigidly with the layer top (oxidising semiconductor: the
        moving-interface frame; the slab dropped at the bottom is the caller's business).
        `fixed`: layer uids whose dopant stays in place whatever edges move (growing epitaxy).
        """
        new = ColumnMesh(new_stack, self.background, h_if=self.h_if, ratio=self.ratio,
                         h_max=self.h_max)
        if not self.fields:
            if transfer:
                transfer(self, new)
            return new
        old_stack = self.stack
        oy = old_stack.interfaces().reshape(len(old_stack.layers) + 1, -1)
        ny = new_stack.interfaces().reshape(len(new_stack.layers) + 1, -1)
        ncol = oy.shape[1]
        nl = len(new_stack.layers)
        shift = np.zeros((nl, ncol))
        lo = np.full((nl, ncol), np.nan)   # old group extent (top, bottom) in old coords
        hi = np.full((nl, ncol), np.nan)
        gapped = {}                        # new layer -> its old layers, if not contiguous
        for L, layer in enumerate(new_stack.layers):
            group = [k for k, ol in enumerate(old_stack.layers) if ol.uids & layer.uids]
            if not group:
                continue
            if max(group) - min(group) + 1 != len(group):
                gapped[L] = group
            ob, ot = oy[min(group)], oy[max(group) + 1]       # bottom y, top y (old)
            nb, nt = ny[L], ny[L + 1]
            same_bottom = np.abs(nb - ob) < 1e-9
            same_thick = np.abs((nb - nt) - (ob - ot)) < 1e-9
            s = np.where(same_bottom, 0.0, np.where(same_thick, nb - ob, nt - ot))
            if follow_top and (layer.uids & follow_top):
                s = nt - ot
            if layer.uids & fixed:
                s = np.zeros_like(ot)
            shift[L], lo[L], hi[L] = s, ot, ob
        # flat cumulative of every old field: keys col*stride + y at old cell boundaries
        KEY, y_ref = column_keys(self, new)
        okey_top = self.col * KEY + (self.y0 - y_ref)
        okey_bot = self.col * KEY + (self.y1 - y_ref)
        keys = np.empty(2 * self.n)
        keys[0::2], keys[1::2] = okey_top, okey_bot
        L = new.layer
        c = new.col
        s = shift[L, c]
        a = np.clip(new.y0 - s, lo[L, c], hi[L, c])
        b = np.clip(new.y1 - s, lo[L, c], hi[L, c])
        valid = ~np.isnan(a)
        a = np.where(valid, a, 0.0)
        b = np.where(valid, b, 0.0)
        ka, kb = c * KEY + (a - y_ref), c * KEY + (b - y_ref)

        def mapped(q):
            cum_bot = np.cumsum(q)
            # restart the sum at each column
            base = np.repeat(np.concatenate([[0.0], cum_bot[self.start[1:-1] - 1]]),
                             np.diff(self.start))
            cb = cum_bot - base
            vals = np.empty(2 * self.n)
            vals[0::2], vals[1::2] = cb - q, cb
            return np.interp(ka, keys, vals), np.interp(kb, keys, vals)

        for name, conc in self.fields.items():
            q = conc * self.h
            Qa, Qb = mapped(q)
            # a new layer merged from old layers with another layer between them: its
            # extent spans that layer, whose dopant is not its own
            for Lg, group in gapped.items():
                sel = L == Lg
                Qa[sel], Qb[sel] = (v[sel] for v in mapped(np.where(np.isin(self.layer, group), q, 0.0)))
            out = np.where(valid, (Qb - Qa) / np.maximum(new.h, 1e-30), 0.0)
            new.fields[name] = out if name.startswith("stress_") else np.maximum(out, 0.0)
        if transfer:
            transfer(self, new)
        return new
