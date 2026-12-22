"""Epitaxial growth (and film growth into cavities) on the layer-stack wafer.

One arrival-time field T(x, y, z), the thickness clock at which the growth front reaches each point of the
open space, gives every case with the same code: blanket films, selective growth from exposed crystal,
facets, growth over a dielectric, fins that merge, recessed (embedded) source/drains and gaps left under
overhangs. Growth starts on the exposed faces of the seed materials, tops, bottoms and side walls alike, and
goes around whatever is in its way.

The speed is a property of the crystal plane. The exposed crystal is split into terraces (boxes of columns
with a common, at most gently sloping top); from each one every facet plane n advances at its own rate R_n
(relative to the (100) rate), so a point is reached when all of them have passed it:

    T(p) = max_n ( n . p - max over the box of n . s ) / R_n        (kinetic Wulff construction)

A wide flat therefore grows at the (100) rate whatever the {111} rate is, and slow facets move in from its
edges. Without facet rates T is the distance to the box. With them {100} and {110} grow at 1 unless given;
{111} and {311} bound the crystal only if given (their rates depend on the reactor's chemistry, so there are
no built-in values). The wafer goes on past the window's
edges (mirror planes).

This holds along lines of sight through open space. Around corners the front goes on from point to point
(relaxation from column to column with the gauge max_n (n . r) / R_n). The field lives on y levels per column;
interfaces are interpolated on it, which is exact on flat facets. Gaps below an overhang become `gas` layers.
"""
from __future__ import annotations

import math

import numpy as np

from .stack import EPS, GAS, Layer, Stack, new_uid

LEVELS_PER_THICK = 32
MAX_LEVELS = 2000
SLOPE = 0.2             # neighbouring columns whose tops differ by less than this slope are one terrace
FAMILIES = {"100": (1, 0, 0), "110": (1, 1, 0), "111": (1, 1, 1), "311": (3, 1, 1)}


class GrowthShape:
    """Arrival time from a point: gauge(dx, dy, dz) for distances >= 0 (um at the (100) rate 1).

    rates: {"100": 1, "111": 0.4, ...}; empty = isotropic. channel: the crystal direction of the window's x
    axis on a (100) wafer, "110" (the usual flat) or "100" (a wafer turned by 45 degrees). Both make the x
    and z axes mirror lines of the crystal, which is what lets the gauge take distances without sign.
    speed scales an isotropic front (poly beside the crystal)."""

    def __init__(self, rates: dict | None = None, channel: str = "110", speed: float = 1.0):
        self.normals, self.speed = None, float(speed)
        if rates:
            # the flats and the side walls of a fin or trench always count: without a {110} plane nothing
            # would hold back the walls of a long <110> fin
            rates = {"100": 1.0, "110": 1.0, **{str(k): float(v) for k, v in rates.items()}}
            bad = [k for k, v in rates.items() if k not in FAMILIES or not v > 0]
            if bad:
                raise ValueError(f"facet rates need a family of {', '.join(FAMILIES)} and a rate > 0: {bad}")
            if str(channel) not in ("110", "100"):
                raise ValueError(f"channel direction {channel!r}: 110 or 100")
            s = math.sqrt(0.5)
            axes = {"110": ((s, s, 0), (0, 0, 1), (s, -s, 0)), "100": ((1, 0, 0), (0, 0, 1), (0, 1, 0))}[str(channel)]
            out = set()
            for family, rate in rates.items():
                a = np.array(FAMILIES[family], float) / np.linalg.norm(FAMILIES[family])
                for perm in {(i, j, k) for i in range(3) for j in range(3) for k in range(3) if len({i, j, k}) == 3}:
                    for sign in np.ndindex(2, 2, 2):
                        n = a[list(perm)] * (1 - 2 * np.array(sign))
                        out.add(tuple(np.round(np.abs(np.array(axes) @ n) / rate, 12)))
            self.normals = np.array(sorted(out))

    def rise(self):
        """The fastest vertical speed: a wide flat, or a point where the facets around it are fast."""
        return self.speed if self.normals is None else max(1.0, 1.0 / float(self(0.0, 1.0, 0.0)))

    def from_box(self, dx, dy, dz):
        """Arrival time from a box; dx, dy, dz: signed distances from its faces (negative: inside its span)."""
        if self.normals is None:
            return self(np.maximum(dx, 0.0), np.maximum(dy, 0.0), np.maximum(dz, 0.0))
        return np.maximum(self(dx, dy, dz), 0.0)

    def __call__(self, dx, dy, dz):
        if self.normals is None:
            return np.sqrt(dx * dx + dy * dy + dz * dz) / self.speed
        best = None
        for nx, ny, nz in self.normals:
            v = nx * dx + ny * dy + nz * dz
            best = v if best is None else np.maximum(best, v)
        return best


class Front:
    """Arrival times of one or two growing materials over the open space of `stack`.

    growths: [(name, seed materials, shape)]; where two materials compete the earlier one takes the place."""

    def __init__(self, stack: Stack, thick: float, growths):
        self.stack = stack.copy()
        self.thick = float(thick)
        if not self.thick > 0:
            raise ValueError("growth needs a thickness > 0")
        self.names = [g[0] for g in growths]
        self.shapes = [g[2] for g in growths]
        st = self.stack
        nx, nz = st.shape
        self.nc = nx * nz
        nl = len(st.layers)
        y_if = st.interfaces().reshape(nl + 1, -1)
        present = np.stack([l.T.ravel() > EPS for l in st.layers])
        self.y_top, self.y_bot, self.present = y_if[1:], y_if[:-1], present
        self.gas_layers = [k for k, l in enumerate(st.layers) if l.material == GAS]
        surf = st.surface().ravel()
        self.surf = surf
        # y levels: from above the highest point a front can reach to the deepest open floor
        rise = max(s.rise() for s in self.shapes) * self.thick
        lo = float(surf.min()) - rise
        hi = max([float(surf.max())] + [float(self.y_bot[k][present[k]].max())
                                        for k in self.gas_layers if present[k].any()])
        self.dy = max(self.thick / LEVELS_PER_THICK, (hi - lo) / MAX_LEVELS)
        if self.dy > self.thick / 4:
            raise ValueError(f"a {1e3 * self.thick:g} nm film on {1e3 * (hi - lo):g} nm of topography is too thin "
                             "for the front solver")
        lo -= 2.5 * self.dy
        ny = int(math.ceil((hi - lo) / self.dy)) + 1
        self.y = lo + self.dy * (np.arange(ny) + 0.5)
        gas = self.y[None, :] < surf[:, None]
        for k in self.gas_layers:
            gas |= present[k][:, None] & (self.y > self.y_top[k][:, None]) & (self.y < self.y_bot[k][:, None])
        self.gas = self._open_to_ambient(gas, nx, nz)
        # two open levels of a column are joined if no solid level lies between them
        self.rid = np.cumsum(~self.gas, axis=1).astype(np.int32)
        self._offsets = {}
        self.seeds = [np.array([l.material in seeds for l in st.layers]) for _, seeds, _ in growths]
        self.t = [self._solve(is_seed, shape) for is_seed, (_, _, shape) in zip(self.seeds, growths)]

    def _open_to_ambient(self, gas, nx, nz):
        """A sealed void gets no precursor: only the space connected to the outside is open."""
        if not self.gas_layers:
            return gas
        from scipy.ndimage import label
        lab, _ = label(gas.reshape(nx, nz, -1))
        return gas & np.isin(lab, np.unique(lab[:, :, 0])).reshape(gas.shape)

    def _pairs(self, ox, oz):
        """(target columns, source columns, dx centre, dz centre, dx to the source's edge, dz likewise,
        side columns of a diagonal step or None)"""
        if (ox, oz) not in self._offsets:
            st = self.stack
            nx, nz = st.shape
            ix, iz = np.meshgrid(np.arange(nx), np.arange(nz), indexing="ij")
            ok = (ix + ox >= 0) & (ix + ox < nx) & (iz + oz >= 0) & (iz + oz < nz)
            ix, iz = ix[ok], iz[ok]
            jx, jz = ix + ox, iz + oz
            xc, zc = st.xc, st.zc
            hx, hz = 0.5 * np.diff(st.xe), 0.5 * np.diff(st.ze)
            dx, dz = np.abs(xc[jx] - xc[ix]), np.abs(zc[jz] - zc[iz])
            sides = (jx * nz + iz, ix * nz + jz) if abs(ox) == 1 and abs(oz) == 1 else None
            self._offsets[(ox, oz)] = (ix * nz + iz, jx * nz + jz, dx, dz,
                                       np.maximum(dx - hx[jx], 0.0), np.maximum(dz - hz[jz], 0.0), sides)
        return self._offsets[(ox, oz)]

    RING = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]

    def _solve(self, is_seed, shape):
        y, dy, gas, rid = self.y, self.dy, self.gas, self.rid
        ny = len(y)
        limit = self.thick + 2.0 * float(shape(0.0, dy, 0.0))
        t = np.full((self.nc, ny), np.inf)
        slope = float(shape(0.0, 1.0, 0.0))
        for box in self._boxes(is_seed):
            self._from_box(t, shape, limit, slope, *box)
        return t

    def _is_open(self, c, y):
        """Is the point at depth y in column c open space? (exact interfaces, not levels)"""
        out = y <= self.surf[c] + 1e-9
        for k in self.gas_layers:
            out |= self.present[k][c] & (y >= self.y_top[k][c] - 1e-9) & (y <= self.y_bot[k][c] + 1e-9)
        return out

    def _boxes(self, is_seed):
        """The exposed crystal as boxes: (top, bottom (nc,), top open?, bottom open?, (ix0, ix1, iz0, iz1))."""
        st = self.stack
        nx, nz = st.shape
        # the crystal of each column as intervals: neighbouring seed layers are one crystal
        spans = [[] for _ in range(self.nc)]
        for c in range(self.nc):
            cur, below = None, None
            for k in np.nonzero(self.present[:, c])[0]:
                m = st.layers[k].material
                if is_seed[k]:
                    if cur is None:
                        cur = [self.y_top[k, c], self.y_bot[k, c], False, below == GAS]
                    cur[0] = self.y_top[k, c]
                elif cur is not None:
                    cur[2] = m == GAS
                    spans[c].append(cur)
                    cur = None
                below = m
            if cur is not None:
                cur[2] = True
                spans[c].append(cur)
        gx, gz = np.diff(st.xc), np.diff(st.zc)
        for q in range(max(len(v) for v in spans)):
            has = np.array([len(v) > q for v in spans]).reshape(nx, nz)
            if not has.any():
                break
            top, bot, up, down = (np.array([v[q][a] if len(v) > q else 0.0 for v in spans]).reshape(nx, nz)
                                  for a in range(4))
            up, down = up > 0, down > 0
            # a crystal with no open face beside, above or below it cannot grow
            joined = [has[1:] & has[:-1] & (up[1:] == up[:-1]) & (np.abs(np.diff(top, axis=0)) <= SLOPE * gx[:, None] + EPS),
                      has[:, 1:] & has[:, :-1] & (up[:, 1:] == up[:, :-1])
                      & (np.abs(np.diff(top, axis=1)) <= SLOPE * gz + EPS)]
            left = has.copy()
            seen = set()
            while left.any():
                i, k = np.argwhere(left)[0]
                for first in (0, 1):
                    box = self._grow_box(i, k, first, has, joined)
                    left[box[0]:box[1], box[2]:box[3]] = False
                    if box not in seen:
                        seen.add(box)
                        yield top, bot, up, down, box

    @staticmethod
    def _grow_box(i, k, first, has, joined):
        """The largest rectangle of joined columns around (i, k), stretched along axis `first` first."""
        nx, nz = has.shape
        b = [i, i + 1, k, k + 1]
        for axis in (first, 1 - first):
            for side in (0, 1):
                while True:
                    e = b[2 * axis + side]
                    if e == (0 if side == 0 else (nx, nz)[axis]):
                        break
                    new = e - 1 if side == 0 else e
                    link = min(new, new + 1) if side == 0 else new - 1
                    across = slice(b[2], b[3]) if axis == 0 else slice(b[0], b[1])
                    line = (new, across) if axis == 0 else (across, new)
                    step = (link, across) if axis == 0 else (across, link)
                    ok = has[line].all() and joined[axis][step].all()
                    if ok:                                   # and joined along the new line itself
                        a, z = (b[2], b[3]) if axis == 0 else (b[0], b[1])
                        along = joined[1 - axis][(new, slice(a, z - 1)) if axis == 0 else (slice(a, z - 1), new)]
                        ok = along.all()
                    if not ok:
                        break
                    b[2 * axis + side] += -1 if side == 0 else 1
        return tuple(int(v) for v in b)

    def _from_box(self, t, shape, limit, slope, top, bot, up, down, box):
        """t = min(t, arrival from one box): in its line of sight, then around the corners."""
        st, y, dy, gas = self.stack, self.y, self.dy, self.gas
        nx, nz = st.shape
        i0, i1, k0, k1 = box
        xc, zc = st.xc, st.zc
        far = 1e3 * (self.y[-1] - self.y[0] + self.thick)
        # signed distance from the box's sides; a side on the window's edge has no end
        x0, x1 = (st.xe[i0] if i0 else -far), (st.xe[i1] if i1 < nx else far)
        z0, z1 = (st.ze[k0] if k0 else -far), (st.ze[k1] if k1 < nz else far)
        dx, dz = np.maximum(x0 - xc, xc - x1), np.maximum(z0 - zc, zc - z1)
        near = shape.from_box(dx[:, None], -far, dz[None, :]) <= limit      # beside a tall face
        ix, iz = np.nonzero(near)
        c = ix * nz + iz
        # the box's nearest column to each target: its height is the terrace's height there
        jx, jz = np.clip(ix, i0, i1 - 1), np.clip(iz, k0, k1 - 1)
        yt, yb = top[jx, jz][:, None], bot[jx, jz][:, None]
        # the exposed face ends where the space beside the box does: its lower facets start there
        ring = np.zeros((nx, nz), bool)
        ring[max(i0 - 1, 0):i1 + 1, k0:k1] = ring[i0:i1, max(k0 - 1, 0):k1 + 1] = True
        ring[i0:i1, k0:k1] = False
        ring = np.nonzero(ring.ravel())[0]
        if ring.size:
            foot = float(self.surf[ring].max())
            for k in self.gas_layers:
                if self.present[k][ring].any():
                    foot = max(foot, float(self.y_bot[k][ring][self.present[k][ring]].max()))
            yb = np.maximum(np.minimum(yb, foot), yt)
        ut, ub = up[jx, jz][:, None], down[jx, jz][:, None]
        D = np.maximum(yt - y, y - yb)
        cand = shape.from_box(dx[ix][:, None], D, dz[iz][:, None])
        inside = (dx[ix] <= 0) & (dz[iz] <= 0)
        ahead = gas[c] & (cand <= limit) & (cand < t[c])     # where this box could be the first
        ok = ahead.copy()
        if inside.any():
            # straight above (below) the box: nothing in between, and that face is open
            r = self.rid[c]
            m = np.arange(len(c))
            ja = np.clip(np.searchsorted(y, yt[:, 0]) - 1, 0, len(y) - 1)
            jb = np.clip(np.searchsorted(y, yb[:, 0], side="right"), 0, len(y) - 1)
            free = ((y < yt) & ut & gas[c, ja][:, None] & (r == r[m, ja][:, None])) \
                | ((y > yb) & ub & gas[c, jb][:, None] & (r == r[m, jb][:, None]))
            ok &= ~inside[:, None] | free
        a, b = np.nonzero(ok & ~inside[:, None])
        if a.size:
            # the ray from the box's nearest point; from a covered face it starts on the side wall below it
            sx, sz = np.clip(xc[ix[a]], st.xe[i0], st.xe[i1]), np.clip(zc[iz[a]], st.ze[k0], st.ze[k1])
            lo = np.where(ut[a, 0], yt[a, 0], yt[a, 0] + 10 * EPS)
            hi = np.where(ub[a, 0], yb[a, 0], yb[a, 0] - 10 * EPS)
            sy = np.clip(y[b], lo, np.maximum(hi, lo))
            px, pz, py = xc[ix[a]], zc[iz[a]], y[b]
            steps = max(int(np.max(np.abs(ix[a] - jx[a]) + np.abs(iz[a] - jz[a]))), int(np.max(np.abs(py - sy)) / dy))
            clear = np.ones(a.size, bool)
            for f in (np.arange(min(2 * steps + 1, 48)) + 0.5) / min(2 * steps + 1, 48):
                qx = np.clip(np.searchsorted(st.xe, sx + f * (px - sx), side="right") - 1, 0, nx - 1)
                qz = np.clip(np.searchsorted(st.ze, sz + f * (pz - sz), side="right") - 1, 0, nz - 1)
                # on the box's own edge the ray is already outside it
                on = (qx >= i0) & (qx < i1) & (qz >= k0) & (qz < k1)
                clear &= on | self._is_open(qx * nz + qz, sy + f * (py - sy))
            ok[a, b] = clear
        if not ok.any():
            return
        shadow = ahead & ~ok
        if shadow.any():
            own = np.full((self.nc, len(y)), np.inf)
            own[c] = np.where(ok, cand, np.inf)
            free = np.zeros(own.shape, bool)
            free[c] = shadow
            self._relax(own, free, shape, limit, slope)
            # nowhere earlier than the facet planes themselves
            t[c] = np.minimum(t[c], np.where(ahead, np.maximum(own[c], cand), np.inf))
        else:
            t[c] = np.where(ok, cand, t[c])

    def _relax(self, t, free, shape, limit, slope):
        """Carry the front from point to point into the levels `free`, through open space (in place)."""
        gas, rid, dy = self.gas, self.rid, self.dy
        ny = t.shape[1]
        big = 1e3 * (limit + slope * dy * ny)
        climb = slope * dy * np.arange(ny)

        def vertical(rows):
            v = t[rows]
            r = rid[rows] * big
            down = np.minimum.accumulate(v - climb - r, axis=1) + climb + r
            up = np.minimum.accumulate((v + climb + r)[:, ::-1], axis=1)[:, ::-1] - climb - r
            w = np.minimum(v, np.minimum(down, up))
            t[rows] = np.where(free[rows] & (w <= limit), w, v)

        offsets = list(self.RING)
        if shape.normals is None:                 # rounder spheres: the in-between directions as well
            offsets += [(a, b) for a in (-2, -1, 1, 2) for b in (-2, -1, 1, 2) if abs(a) != abs(b)]
        h = np.concatenate([np.diff(self.stack.xe), np.diff(self.stack.ze)])
        reach = int(np.clip(math.ceil(3 * float(np.median(h)) / dy), 2, 8))
        active, todo = np.isfinite(t).any(axis=1), free.any(axis=1)
        vertical(np.nonzero(active)[0])
        for _ in range(4 * sum(self.stack.shape)):
            changed = np.zeros(self.nc, bool)
            for ox, oz in offsets:
                c, n, dx, dz, _, _, sides = self._pairs(ox, oz)
                near = active[n] & todo[c] & (shape(dx, 0.0, dz) <= limit)
                if not near.any():
                    continue
                c, n, dx, dz = c[near], n[near], dx[near, None], dz[near, None]
                gc, gn, rc, rn = gas[c] & free[c], gas[n], rid[c], rid[n]
                if abs(ox) == 2 or abs(oz) == 2:  # a long step passes over the column between
                    st_z = self.stack.shape[1]
                    mid = [c + (ox // 2 if abs(ox) == 2 else a) * st_z + (oz // 2 if abs(oz) == 2 else b)
                           for a, b in ((0, 0), (ox if abs(ox) == 1 else 0, oz if abs(oz) == 1 else 0))]
                    gc = gc & gas[mid[0]] & gas[mid[1]]
                elif sides is not None:
                    gc = gc & (gas[sides[0][near]] | gas[sides[1][near]])
                src, best = t[n], t[c]
                new = best.copy()
                for m in range(-reach, reach + 1):
                    i = slice(max(0, -m), ny - max(0, m))         # target levels
                    j = slice(max(0, m), ny - max(0, -m))         # source levels
                    cand = src[:, j] + shape(dx, abs(m) * dy, dz)
                    ok = gc[:, i] & gn[:, j]
                    if m:                                          # up or down inside one of the two columns
                        ok &= (gas[c][:, j] & (rc[:, i] == rc[:, j])) | (gn[:, i] & (rn[:, i] == rn[:, j]))
                    new[:, i] = np.where(ok & (cand <= limit), np.minimum(new[:, i], cand), new[:, i])
                better = (new < best - 1e-9 * self.thick).any(axis=1)
                if better.any():
                    t[c[better]] = new[better]
                    changed[c[better]] = True
            if not changed.any():
                return
            vertical(np.nonzero(changed)[0])
            active = changed
        raise RuntimeError("the growth front did not settle")

    # ------------------------------------------------------------ geometry at a clock
    def at(self, clock: float, uids=None):
        """(stack with the growth up to `clock`, {material name: indices of its layers}). uids: layer
        identities per name (the same for every clock of a run, so that profiles can follow)."""
        uids = uids or [frozenset([new_uid()]) for _ in self.names]
        t = np.stack(self.t)
        owner = np.argmin(t, axis=0)
        first = np.min(t, axis=0)
        owner = np.where(first <= clock, owner, -1)
        st = self.stack.copy()
        gaps = [(k, self.y_top[k], self.y_bot[k], self.present[k]) for k in self.gas_layers]
        gaps.append((None, np.full(self.nc, -np.inf), self.surf, np.ones(self.nc, bool)))
        placed = {}
        for k, g_top, g_bot, here in gaps:
            runs = {}
            for c in np.nonzero(here & np.isfinite(first).any(axis=1))[0]:
                r = self._runs(c, owner[c], first[c], clock, g_top[c], g_bot[c])
                if r:
                    runs[c] = r
            if runs:
                placed[k] = self._slots(runs, uids, g_top, g_bot, here, buried=k is not None)
        layers = []
        for k, layer in enumerate(st.layers):
            layers += placed.get(k, [layer])
        layers += placed.get(None, [])
        st.layers = [layers[0]] + [l for l in layers[1:] if l.T.max() > EPS]
        where = {name: [i for i, l in enumerate(st.layers) if l.uids == u] for name, u in zip(self.names, uids)}
        return st, where

    def _runs(self, c, owner, first, clock, g_top, g_bot):
        """[(y bottom, y top, material index)] grown in one gap of column c, bottom up."""
        y, dy = self.y, self.dy
        idx = np.nonzero((y > g_top) & (y < g_bot) & self.gas[c])[0]
        if not idx.size:
            return []
        a, b = idx[0], idx[-1]
        if not (owner[idx] >= 0).any():
            # a film thinner than one level on a crystal floor: carried back from the level above it
            floor = np.nonzero(self.present[:, c] & (np.abs(self.y_top[:, c] - g_bot) < 1e-9))[0]
            w = next((w for w, s in enumerate(self.seeds) if floor.size and s[floor[-1]]), None)
            if w is None or not np.isfinite(self.t[w][c, b]):
                return []
            up = y[b] + (self.t[w][c, b] - clock) * self.shapes[w].rise()
            return [(g_bot, up, w)] if g_bot - up > 10 * EPS else []
        out, j = [], b
        while j >= a:
            w = owner[j]
            if w < 0:
                j -= 1
                continue
            e = j
            while e - 1 >= a and owner[e - 1] == w:
                e -= 1

            def edge(k, step):
                """The front between level k (grown) and the next one."""
                q = k + step
                if q < a or q > b:                        # up to the solid that ends the gap
                    end = g_bot if step > 0 else g_top
                    return end if np.isfinite(end) else y[k]
                if owner[q] >= 0:                         # meets the other material: equal arrival
                    ta, tb = self.t[w][c], self.t[owner[q]][c]
                    da, db = tb[k] - ta[k], ta[q] - tb[q]
                    f = da / (da + db) if np.isfinite(da + db) and da + db > 0 else 0.5
                    return y[k] + step * dy * f
                if np.isfinite(first[q]):
                    return y[k] + step * dy * min(max((clock - first[k]) / (first[q] - first[k]), 0.0), 1.0)
                return y[k] + step * min((clock - first[k]) * self.shapes[w].rise(), 0.5 * dy)
            lo, up = edge(j, 1), edge(e, -1)
            if out:
                lo = min(lo, out[-1][1])
            if lo - up > 10 * EPS:
                if lo - up > 0 and not out and g_bot - lo < 10 * EPS:
                    lo = g_bot
                out.append((lo, up, int(w)))
            j = e - 1
        return out

    def _slots(self, runs, uids, g_top, g_bot, here, buried):
        """The gap's layers, bottom up: gas and growth in turn, the last gas only in a buried gap."""
        shape = self.stack.shape
        n = max(len(r) for r in runs.values())
        T = np.zeros((n, 1 + len(self.names), self.nc))
        end = g_bot.copy()
        for c, r in runs.items():
            y = g_bot[c]
            for q, (lo, up, w) in enumerate(r):
                T[q, 0, c] = y - lo
                T[q, 1 + w, c] = lo - up
                y = up
            end[c] = y
        out = []
        for q in range(n):
            out.append(Layer(GAS, T[q, 0].reshape(shape)))
            for w, name in enumerate(self.names):
                out.append(Layer(name, T[q, 1 + w].reshape(shape), uids[w]))
        if buried:
            out.append(Layer(GAS, np.where(here, end - np.where(here, g_top, 0.0), 0.0).reshape(shape)))
        return out


def open_gaps(stack: Stack) -> dict:
    """{index of a gas layer: bool (nx, nz), where the ambient reaches it}. A sealed void is not reached."""
    nx, nz = stack.shape
    surf = stack.surface()
    y_if = stack.interfaces()
    gaps = [k for k, l in enumerate(stack.layers) if l.material == GAS]
    reached = {k: np.zeros((nx, nz), bool) for k in gaps}

    def touches(top, bot, k, axis, step):
        """Does the open interval (top, bot) of the neighbouring column meet gap k?"""
        a, b = np.full((nx, nz), np.inf), np.full((nx, nz), -np.inf)
        src = [slice(None)] * 2
        dst = [slice(None)] * 2
        src[axis], dst[axis] = (slice(1, None), slice(None, -1)) if step > 0 else (slice(None, -1), slice(1, None))
        a[tuple(dst)], b[tuple(dst)] = top[tuple(src)], bot[tuple(src)]
        return (np.minimum(b, y_if[k]) - np.maximum(a, y_if[k + 1])) > EPS
    sides = [(axis, step) for axis in (0, 1) for step in (1, -1)]
    while True:
        news = False
        for k in gaps:
            hit = reached[k].copy()
            for axis, step in sides:
                hit |= touches(np.full((nx, nz), -np.inf), surf, k, axis, step)
                for q in gaps:
                    hit |= touches(np.where(reached[q], y_if[q + 1], np.inf), np.where(reached[q], y_if[q], -np.inf),
                                   k, axis, step)
            for q in gaps:                                # one gap on top of the other
                if q != k:
                    meet = np.minimum(np.abs(y_if[q] - y_if[k + 1]), np.abs(y_if[q + 1] - y_if[k]))
                    hit |= reached[q] & (stack.layers[q].T > EPS) & (meet < EPS)
            hit &= stack.layers[k].T > EPS
            news |= bool((hit & ~reached[k]).any())
            reached[k] = hit
        if not news:
            return reached


def gap_height(stack: Stack) -> float:
    """The tallest gap; gas layers on top of each other are one."""
    best, run = 0.0, np.zeros(stack.shape)
    for l in stack.layers:
        run = np.where(l.T > EPS, run + l.T if l.material == GAS else 0.0, run)
        best = max(best, float(run.max()))
    return best


def fill_gaps(stack: Stack, material: str):
    """Fill the gaps the ambient reaches (in place); a sealed void stays."""
    reached = open_gaps(stack)
    layers = []
    for k, layer in enumerate(stack.layers):
        if k in reached:
            layers.append(Layer(material, np.where(reached[k], layer.T, 0.0)))
            layer = Layer(GAS, np.where(reached[k], 0.0, layer.T), layer.uids)
        layers.append(layer)
    stack.layers = [layers[0]] + [l for l in layers[1:] if l.T.max() > EPS]


def deposit_conformal(stack: Stack, material: str, thick: float):
    """Conformal film on every surface the ambient reaches, the undersides of overhangs included."""
    solids = {l.material for l in stack.layers} - {GAS}
    new, where = Front(stack, thick, [(material, solids, GrowthShape())]).at(thick)
    for i in where[material]:
        new.layers[i].uids = frozenset([new_uid()])
    return new
