"""2D Genius TIF -> 3D PRISM6 TIF3D extruder for Tier-1 3D TCAD studies.

Extrudes a 2D triangular Genius device mesh (`device.tif`, as produced by
`workbench/convert.py`) along the Z (width) axis into 6-node right triangular
prisms (`PRISM6` / `PRISM6_FVM`), optionally carving a 3D Shallow Trench
Isolation (STI) region for z > W/2 (half-width symmetry) so narrow-width
3D effects (STI corner fringing / inverse narrow-width effect) can be simulated
directly on 2D SUPREM process flows.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np


@dataclass
class CutSpec:
    """Specification for an additional 2D TIF cut fused into a 3D prism mesh.

    Parameters
    ----------
    tif_path : Path
        2D Genius `.tif` file representing this cut.
    orientation : str
        `"Z-Y"` for an orthogonal width cut (horizontal coord -> 3D Z), or
        `"X-Y"` for a parallel cross-section applied over a Z interval.
    blend : str
        Doping combination mode: `"max"` (envelope, default), `"add"`, `"replace"`, or `"scale"`.
        `"scale"` (Z-Y cuts) keeps the base cut exact at Z = 0 and takes only how this cut's doping
        changes across the width, per species: base * min(1, cut(z) / cut(0)) + max(0, cut(z) - cut(0))
        (a S/D that ends at the active edge falls off; a field implant is added).
    apply_material : bool
        If True, Silicon prisms whose centroid falls inside Oxide in this cut are
        carved into SiO2 (e.g. real LOCOS bird's beak or STI sidewall).
    x_range : (x_lo, x_hi), optional
        Restrict this cut to 3D X in [x_lo, x_hi].
    z_range : (z_lo, z_hi), optional
        Restrict this cut to 3D Z in [z_lo, z_hi].
    origin_shift : float
        Coordinate offset subtracted from the cut's horizontal axis before mapping
        to 3D Z (for `"Z-Y"`) or 3D X (for `"X-Y"`), i.e. `coord_3d = u_cut - origin_shift`.
    align_si_top : bool
        Automatically align this cut's top Silicon surface Y to the base cut's Y.
    mirror : bool
        Reverse the cut's horizontal axis: `coord_3d = origin_shift - u_cut` (a width cut drawn
        toward the base cut instead of away from it).
    align : str
        `"top"` (default): align the cut's highest silicon to the base's highest silicon (see
        align_si_top), and lift the plane's top surface by the cut's LOCOS rise. `"surface"`:
        place the cut so that its silicon surface at Z = 0 (where it crosses the base cut) sits
        on the base's silicon surface at each X. Where the cut has a gate, its oxide there sets how far
        each plane's gate stack is lifted (gate_oxide). For a Z-Y cut.
    recess_tol : float
        With align="surface": carve only where the cut's silicon surface lies more than this
        (um) below its surface at Z = 0, so that nm differences between the two 2D runs do not
        carve the inversion layer.
    """

    tif_path: Path
    orientation: str = "Z-Y"
    blend: str = "max"
    apply_material: bool = True
    x_range: Optional[Tuple[float, float]] = None
    z_range: Optional[Tuple[float, float]] = None
    origin_shift: float = 0.0
    align_si_top: bool = True
    mirror: bool = False
    align: str = "top"
    recess_tol: float = 0.0


def _silicon_surface(xs: np.ndarray, ys: np.ndarray, tris: np.ndarray, step: float = 0.005):
    """The top of the silicon over the horizontal axis of a 2D mesh: f(x) -> y (y grows down),
    from the silicon triangles (rows of node indices) binned at `step` um."""
    tx, ty = xs[tris], ys[tris]
    lo, hi = float(tx.min()), float(tx.max())
    n = max(1, int(np.ceil((hi - lo) / step)) + 1)
    top = np.full(n, np.inf)
    first = np.floor((tx.min(axis=1) - lo) / step).astype(int)
    last = np.ceil((tx.max(axis=1) - lo) / step).astype(int)
    tmin = ty.min(axis=1)
    for a, b, y in zip(first, np.minimum(last, n - 1), tmin):
        seg = top[a:b + 1]
        np.minimum(seg, y, out=seg)
    known = np.isfinite(top)
    if not known.all():
        idx = np.arange(n)
        top = np.interp(idx, idx[known], top[known])

    def surface(x):
        i = np.clip(np.rint((np.asarray(x, dtype=np.float64) - lo) / step).astype(int), 0, n - 1)
        return top[i]

    return surface


def _envelope(xs: np.ndarray, ys: np.ndarray, tris: np.ndarray, step: float = 0.002):
    """The smallest y of a part of a 2D mesh over its horizontal axis, f(x) -> y, along the triangles' own
    edges (_silicon_surface takes each triangle's highest corner over all its width, which on a slope is
    some nm off: too much for an oxide of 8 nm)."""
    lo, hi = float(xs[tris].min()), float(xs[tris].max())
    at = np.linspace(lo, hi, max(2, int(np.ceil((hi - lo) / step)) + 1))
    top = np.full(len(at), np.inf)
    edges = np.unique(np.sort(np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [0, 2]]]), axis=1), axis=0)
    for a, b in edges:
        if xs[a] > xs[b]:
            a, b = b, a
        i, j = np.searchsorted(at, xs[a] - 1e-12), np.searchsorted(at, xs[b] + 1e-12)
        if j > i:
            f = (at[i:j] - xs[a]) / max(xs[b] - xs[a], 1e-12)
            top[i:j] = np.minimum(top[i:j], ys[a] + np.clip(f, 0, 1) * (ys[b] - ys[a]))
    known = np.isfinite(top)
    return lambda x: np.interp(np.asarray(x, dtype=np.float64), at[known], top[known])


SCALE_FLOOR = 1e10   # cm^-3: blend "scale" ratios below the background doping are not trusted


def silicon_contact_centres(tif2d_path: Path) -> Dict[str, float]:
    """{contact: X of the middle of its silicon face} of a 2D TIF (its Elec regions where they touch
    silicon): where extrude_tif2d_to_tif3d evaluates contact_z_max."""
    m2 = parse_tif2d(Path(tif2d_path))
    elec = {rid: name for rid, (mat, name) in m2.regions.items() if mat == "Elec"}
    si = {rid for rid, (mat, _) in m2.regions.items() if _map_material(mat) == "Silicon"}
    owner: Dict[Tuple[int, int], set] = {}
    for rid, a, b, c in m2.tris:
        for u, v in ((a, b), (b, c), (c, a)):
            owner.setdefault((u, v) if u < v else (v, u), set()).add(rid)
    spans: Dict[str, List[float]] = {}
    for (u, v), rids in owner.items():
        names = [elec[r] for r in rids if r in elec]
        if names and rids & si:
            x = 0.5 * (m2.nodes[u][0] + m2.nodes[v][0])
            spans.setdefault(names[0], []).append(x)
    return {name: 0.5 * (min(xs) + max(xs)) for name, xs in spans.items()}


def surface_planes(spec: CutSpec, z_max: float, dy_step: float = 0.01, dz_max: float = 0.3,
                   sample: float = 0.002) -> List[float]:
    """Z planes (0 to z_max) that follow a Z-Y width cut: a new plane once the cut's silicon surface
    has dropped by dy_step, or by its whole drop so far if that is more, since the last plane (fine
    at the LOCOS bird's beak tip or an STI edge, coarse under thick field oxide), or the oxide under its
    gate has become half as thick again (2026-12-24: a strip of 76 nm across the width kept the gate
    oxide of the channel where the cut has four times as much), and at most dz_max apart. The spec must
    use align="surface"."""
    pc = _PreparedCut(spec, 0.0, lambda x: np.zeros(np.shape(x)))
    u = np.arange(0.0, z_max + sample / 2, sample)
    drop = pc.surface(u) - pc.s0
    oxide = np.ones(len(u)) if pc._oxide is None else pc._oxide(u)
    planes, last = [0.0], 0
    for i in range(1, len(u)):
        if (abs(drop[i] - drop[last]) > max(dy_step, abs(drop[last])) or oxide[i] > 1.5 * oxide[last]
                or u[i] - u[last] >= dz_max - 1e-9):
            planes.append(float(u[i]))
            last = i
    if z_max - planes[-1] > sample:
        planes.append(float(z_max))
    else:
        planes[-1] = float(z_max)
    return planes


class _PreparedCut:
    """Fast vectorized 2D triangulation sampler for an additional CutSpec."""

    def __init__(self, spec: CutSpec, base_y_si_top: float, base_surface=None):
        import matplotlib.tri as mtri

        self.spec = spec
        m2 = parse_tif2d(Path(spec.tif_path))

        # Keep non-Elec triangles
        elec_regs = {rid for rid, (mat, _) in m2.regions.items() if mat == "Elec"}
        kept = [(rid, a, b, c) for rid, a, b, c in m2.tris if rid not in elec_regs]
        if not kept:
            raise ValueError(f"Additional cut {spec.tif_path} has no non-Elec triangles.")

        used_nodes = sorted({n for _, a, b, c in kept for n in (a, b, c)})
        old_to_new = {old: i for i, old in enumerate(used_nodes)}
        sign = -1.0 if spec.mirror else 1.0
        u_arr = np.array([sign * (m2.nodes[n][0] - spec.origin_shift) for n in used_nodes], dtype=np.float64)
        y_arr = np.array([m2.nodes[n][1] for n in used_nodes], dtype=np.float64)

        reg_mat = {rid: _map_material(mat) for rid, (mat, _) in m2.regions.items()}
        si_tris = [t for t in kept if reg_mat.get(t[0]) == "Silicon"]
        self.surface_mode = spec.align == "surface"
        self._si_nodes = None
        if self.surface_mode:
            if base_surface is None or not si_tris:
                raise ValueError(f"Cut {spec.tif_path}: align=surface needs silicon in the cut and the base.")
            si_idx = np.array([[old_to_new[a], old_to_new[b], old_to_new[c]] for _, a, b, c in si_tris])
            self.surface = _silicon_surface(u_arr, y_arr, si_idx)
            self.s0 = float(self.surface(0.0))
            self.base_surface = base_surface
        elif spec.align_si_top and si_tris:
            cut_y_si_top = min(m2.nodes[n][1] for _, a, b, c in si_tris for n in (a, b, c))
            y_arr = y_arr + (base_y_si_top - cut_y_si_top)

        tris = np.empty((len(kept), 3), dtype=np.int32)
        is_ox = np.zeros(len(kept), dtype=bool)
        is_si = np.zeros(len(kept), dtype=bool)
        for i, (rid, a, b, c) in enumerate(kept):
            na, nb, nc = old_to_new[a], old_to_new[b], old_to_new[c]
            # Ensure CCW for matplotlib Triangulation
            if (u_arr[nb] - u_arr[na]) * (y_arr[nc] - y_arr[na]) - (y_arr[nb] - y_arr[na]) * (
                u_arr[nc] - u_arr[na]
            ) < 0.0:
                nb, nc = nc, nb
            tris[i] = (na, nb, nc)
            mt = reg_mat.get(rid, "")
            if mt == "SiO2":
                is_ox[i] = True
            elif mt == "Silicon":
                is_si[i] = True

        # the gate over this cut (poly, or exported as an electrode), over oxide where the cut crosses the base
        gate = [(a, b, c) for rid, a, b, c in m2.tris if m2.regions[rid][0] in ("Poly", "PolySi", "Elec")]
        self._oxide = None
        if self.surface_mode and gate:
            ids = sorted({n for t in gate for n in t})
            at = {n: i for i, n in enumerate(ids)}
            bottom = _envelope(np.array([sign * (m2.nodes[n][0] - spec.origin_shift) for n in ids], dtype=np.float64),
                               np.array([-m2.nodes[n][1] for n in ids], dtype=np.float64),
                               np.array([[at[n] for n in t] for t in gate]))
            top = _envelope(u_arr, y_arr, si_idx)
            if top(0.0) + bottom(0.0) > 5e-4:         # not a silicide on the silicon
                self._oxide = lambda u: top(u) + bottom(u)

        self.u = u_arr
        self.y = y_arr
        self.tris = tris
        self.is_ox = is_ox
        self.is_si = is_si
        self.triang = mtri.Triangulation(u_arr, y_arr, tris)
        self.finder = self.triang.get_trifinder()

        # Nodal Donor / Acceptor for Silicon
        d_idx = next((i for i, s in enumerate(m2.sol_names) if s.lower().startswith("don")), None)
        a_idx = next((i for i, s in enumerate(m2.sol_names) if s.lower().startswith("acc")), None)
        self.donor = np.zeros(len(used_nodes), dtype=np.float64)
        self.accept = np.zeros(len(used_nodes), dtype=np.float64)
        if d_idx is not None and a_idx is not None:
            for i, old_n in enumerate(used_nodes):
                vals = m2.nodal_sol.get((old_n, "Si"))
                if vals is not None:
                    self.donor[i] = max(0.0, vals[d_idx])
                    self.accept[i] = max(0.0, vals[a_idx])

    def gate_oxide(self, u):
        """How much thicker the oxide under this cut's gate is at u than at u = 0 (um); None without a gate."""
        return None if self._oxide is None else self._oxide(u) - self._oxide(0.0)

    def drop(self, u):
        """How far the silicon is carved at u (um below its surface): down to this cut's own surface, but
        under a gate no more than the oxide has grown (where the gate follows a sloping surface with the same
        oxide, the silicon stays); 0 within recess_tol."""
        d = self.surface(u) - self.s0
        if self._oxide is not None:
            d = np.minimum(d, np.maximum(self.gate_oxide(u), 0.0))
        return np.where(d > self.spec.recess_tol, d, 0.0)

    def _window_mask(self, x: np.ndarray, z: np.ndarray) -> np.ndarray:
        mask = np.ones(len(x), dtype=bool)
        if self.spec.x_range is not None:
            mask &= (x >= self.spec.x_range[0]) & (x <= self.spec.x_range[1])
        if self.spec.z_range is not None:
            mask &= (z >= self.spec.z_range[0]) & (z <= self.spec.z_range[1])
        return mask

    def _query_coords(self, x: np.ndarray, y: np.ndarray, z: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        if self.surface_mode:          # the cut's Z = 0 surface on the base's surface at this X
            return z, y + (self.s0 - self.base_surface(x))
        if self.spec.orientation.upper().startswith("Z"):
            return z, y
        return x, y

    def query_oxide_top(self, z_val: float, base_y_si_top: float) -> float:
        """Return the minimum (highest) Oxide Y at horizontal coordinate `z_val` for a Z-Y cut.

        Returns `base_y_si_top` if no Oxide rises above `base_y_si_top` at `z_val`.
        """
        if self.surface_mode or not self.spec.orientation.upper().startswith("Z"):
            return base_y_si_top
        if self.spec.z_range is not None and not (self.spec.z_range[0] <= z_val <= self.spec.z_range[1]):
            return base_y_si_top
        # Sample along Y above base_y_si_top using the triangulation finder
        ox_idx = np.where(self.is_ox)[0]
        if not len(ox_idx):
            return base_y_si_top
        y_min_ox = float(self.y[self.tris[ox_idx]].min())
        if y_min_ox >= base_y_si_top:
            return base_y_si_top
        # Scan UPWARD from base_y_si_top through the contiguous Oxide layer touching Silicon,
        # stopping as soon as we leave Oxide (into PolySi or air). This captures the true
        # LOCOS bird's-beak elevation while ignoring any oxide/spacer sitting ABOVE PolySi!
        ys = np.linspace(base_y_si_top, y_min_ox, 120)
        us = np.full_like(ys, float(z_val))
        tidx = self.finder(us, ys)
        hit_ox = (tidx >= 0) & self.is_ox[np.maximum(tidx, 0)]
        # Walk upward from Silicon surface: allow 1 step tolerance at the Si/Ox interface,
        # then follow the contiguous Oxide run upward.
        y_top = base_y_si_top
        started = False
        for k in range(len(ys)):
            if hit_ox[k]:
                started = True
                y_top = float(ys[k])
            elif started:
                break
            elif k > 2:
                break
        # Ignore thin gate oxide (< 25 nm) so active channel stays flat
        if base_y_si_top - y_top < 0.025:
            return base_y_si_top
        return y_top

    def query_is_oxide(self, x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
        mask = self._window_mask(x, z)
        out = np.zeros(len(x), dtype=bool)
        if not np.any(mask):
            return out
        uq, yq = self._query_coords(x[mask], y[mask], z[mask])
        tidx = self.finder(uq, yq)
        hit = tidx >= 0
        ox_hit = np.zeros(len(uq), dtype=bool)
        ox_hit[hit] = self.is_ox[tidx[hit]]
        if self._oxide is not None:
            # by depth, not by what the cut has at that point: at the tip of a bird's beak the gate dips below
            # the old surface, and the silicon there, "in the poly", stayed as a skin of 1-4 nm right under the
            # gate oxide.  It turned on 0.15 V early (2026-12-24)
            out[mask] = yq - self.s0 < self.drop(uq)
            return out
        if self.surface_mode:          # only where the cut's surface is really recessed (LOCOS)
            ox_hit &= (self.surface(uq) - self.s0) > self.spec.recess_tol
        out[mask] = ox_hit
        return out

    def _nearest_si(self, u: np.ndarray, y: np.ndarray, chunk: int = 2048) -> np.ndarray:
        """Index of this cut's nearest silicon node to each (u, y)."""
        if self._si_nodes is None:
            self._si_nodes = np.unique(self.tris[self.is_si].ravel())
        su, sy = self.u[self._si_nodes], self.y[self._si_nodes]
        out = np.empty(len(u), dtype=np.int64)
        for i in range(0, len(u), chunk):
            d2 = (u[i:i + chunk, None] - su[None, :]) ** 2 + (y[i:i + chunk, None] - sy[None, :]) ** 2
            out[i:i + chunk] = self._si_nodes[np.argmin(d2, axis=1)]
        return out

    def query_doping(
        self, x: np.ndarray, y: np.ndarray, z: np.ndarray
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        n = len(x)
        valid = np.zeros(n, dtype=bool)
        d_out = np.zeros(n, dtype=np.float64)
        a_out = np.zeros(n, dtype=np.float64)
        mask = self._window_mask(x, z)
        if not np.any(mask):
            return valid, d_out, a_out

        idx_all = np.where(mask)[0]
        uq, yq = self._query_coords(x[idx_all], y[idx_all], z[idx_all])
        tidx = self.finder(uq, yq)
        hit_si = (tidx >= 0) & self.is_si[np.maximum(tidx, 0)]
        if self.surface_mode and not hit_si.all():
            # a silicon node of the base that misses this cut's silicon (the bottom nodes of a prism
            # carved by its centroid, a node a few Å past the cut's surface) takes the doping of the
            # cut's nearest silicon node, not the base's: no stray S/D sheet along the LOCOS bottom
            miss = idx_all[~hit_si]
            near = self._nearest_si(uq[~hit_si], yq[~hit_si])
            valid[miss] = True
            d_out[miss] = self.donor[near]
            a_out[miss] = self.accept[near]
        if not np.any(hit_si):
            return valid, d_out, a_out

        sel = idx_all[hit_si]
        ts = self.tris[tidx[hit_si]]  # (K, 3)
        u0, u1, u2 = self.u[ts[:, 0]], self.u[ts[:, 1]], self.u[ts[:, 2]]
        y0, y1, y2 = self.y[ts[:, 0]], self.y[ts[:, 1]], self.y[ts[:, 2]]
        up, yp = uq[hit_si], yq[hit_si]

        det = (y1 - y2) * (u0 - u2) + (u2 - u1) * (y0 - y2)
        det = np.where(np.abs(det) < 1e-30, 1e-30, det)
        w0 = np.clip(((y1 - y2) * (up - u2) + (u2 - u1) * (yp - y2)) / det, 0.0, 1.0)
        w1 = np.clip(((y2 - y0) * (up - u2) + (u0 - u2) * (yp - y2)) / det, 0.0, 1.0)
        w2 = np.clip(1.0 - w0 - w1, 0.0, 1.0)
        wsum = w0 + w1 + w2
        w0, w1, w2 = w0 / wsum, w1 / wsum, w2 / wsum

        valid[sel] = True
        d_out[sel] = w0 * self.donor[ts[:, 0]] + w1 * self.donor[ts[:, 1]] + w2 * self.donor[ts[:, 2]]
        a_out[sel] = w0 * self.accept[ts[:, 0]] + w1 * self.accept[ts[:, 1]] + w2 * self.accept[ts[:, 2]]
        return valid, d_out, a_out


@dataclass
class Mesh2D:
    nodes: Dict[int, Tuple[float, float]]
    regions: Dict[int, Tuple[str, str]]  # id -> (material, name)
    tris: List[Tuple[int, int, int, int]]  # (reg_id, n1, n2, n3)
    sol_names: List[str]
    nodal_sol: Dict[Tuple[int, str], List[float]]  # (node_id, mat_name) -> vals


def parse_tif2d(path: Path) -> Mesh2D:
    """Parse a 2D Genius TIF file (1-based node/region IDs)."""
    nodes: Dict[int, Tuple[float, float]] = {}
    regions: Dict[int, Tuple[str, str]] = {}
    tris: List[Tuple[int, int, int, int]] = []
    sol_names: List[str] = []
    nodal_sol: Dict[Tuple[int, str], List[float]] = {}

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            p = line.split()
            if not p:
                continue
            tag = p[0]
            if tag == "c":
                nodes[int(p[1])] = (float(p[2]), float(p[3]))
            elif tag == "r":
                regions[int(p[1])] = (p[2], p[3])
            elif tag == "t":
                tris.append((int(p[2]), int(p[3]), int(p[4]), int(p[5])))
            elif tag == "s":
                sol_names = p[2:]
            elif tag == "n":
                nid = int(p[1])
                mat = p[2]
                vals = [float(v) for v in p[3 : 3 + len(sol_names)]]
                nodal_sol[(nid, mat)] = vals

    return Mesh2D(
        nodes=nodes,
        regions=regions,
        tris=tris,
        sol_names=sol_names,
        nodal_sol=nodal_sol,
    )


def _signed_area(p0: Tuple[float, float], p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
    return 0.5 * ((p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0]))


def _map_material(mat: str) -> str:
    m = mat.strip()
    if m in ("Ox", "Oxide", "SiO2"):
        return "SiO2"
    if m in ("Si", "Silicon"):
        return "Silicon"
    if m in ("PolySi", "Poly", "Polysilicon"):
        return "PolySi"
    return m


def graded_z_planes(
    half_width_um: float,
    sti_width_um: float = 0.25,
    n_active: int = 6,
    n_sti: int = 3,
    corner_dz_um: float = 0.010,
) -> List[float]:
    """Build Z-planes on [0, half_width + sti_width] graded toward z = half_width.

    When sti_width_um <= 0, returns uniform planes on [0, half_width_um].
    """
    if sti_width_um <= 0.0:
        n = max(1, n_active)
        return [half_width_um * i / n for i in range(n + 1)]

    def _geometric_steps(length: float, n: int, dz0: float) -> List[float]:
        if n <= 1:
            return [length]
        dz0 = min(dz0, length / n)
        if dz0 >= length / n * 0.999:
            return [length / n] * n
        # Solve dz0 * (r^n - 1) / (r - 1) = length for r > 1 via bisection
        lo, hi = 1.0 + 1e-9, 10.0
        while dz0 * (hi**n - 1.0) / (hi - 1.0) < length:
            hi *= 2.0
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            s = dz0 * (mid**n - 1.0) / (mid - 1.0)
            if s < length:
                lo = mid
            else:
                hi = mid
        r = 0.5 * (lo + hi)
        steps = [dz0 * (r**i) for i in range(n)]
        scale = length / sum(steps)
        return [s * scale for s in steps]

    # Active side: fine near z = half_width_um, coarser toward symmetry plane z = 0
    act_steps = list(reversed(_geometric_steps(half_width_um, n_active, corner_dz_um)))
    # STI side: fine near z = half_width_um, coarser toward outer STI boundary
    sti_steps = _geometric_steps(sti_width_um, n_sti, corner_dz_um)

    zs = [0.0]
    for ds in act_steps:
        zs.append(zs[-1] + ds)
    zs[-1] = half_width_um  # exact corner coordinate
    for ds in sti_steps:
        zs.append(zs[-1] + ds)
    zs[-1] = half_width_um + sti_width_um
    return zs


def _gate_lift(cuts, z_planes, coords, tris, prisms, silicon, base_surface) -> np.ndarray:
    """How far each node of each Z plane is lifted (um, [plane][node]), so that the oxide under the gate has
    the thickness of the width cut.

    LOCOS oxide grows up as much as down. The width cuts only carve silicon, so the joined mesh had half of
    the field oxide (2026-12-24). Everything over the silicon goes up as one piece; carved silicon (now oxide) is
    stretched between that and the silicon left below it; silicon never moves."""
    lift = np.zeros((len(z_planes), len(coords)))
    cuts = [pc for pc in cuts if pc.gate_oxide(0.0) is not None]
    if not cuts:
        return lift
    n2d = len(coords)
    xy, tri = np.asarray(coords, dtype=np.float64), np.array([t[1:] for t in tris])
    kept = np.zeros(lift.shape, dtype=bool)                          # nodes of silicon prisms, per plane
    for reg, *nodes in prisms:
        if reg in silicon:
            for n in nodes:
                kept[n // n2d, n % n2d] = True
    depth = xy[:, 1] - base_surface(xy[:, 0])
    x0, bin_um = xy[:, 0].min(), 0.02
    column = ((xy[:, 0] - x0) / bin_um).astype(int)
    under = np.zeros(len(xy), dtype=bool)                            # nodes in the X ranges of the gate's cuts
    for pc in cuts:
        lo, hi = pc.spec.x_range or (-np.inf, np.inf)
        under |= (xy[:, 0] >= lo) & (xy[:, 0] <= hi)
    for k, z in enumerate(z_planes):
        # the stretch ends at the shallowest silicon left near each node (the carving follows the triangles)
        floor = np.full(int((xy[:, 0].max() - x0) / bin_um) + 1, np.inf)
        np.minimum.at(floor, column[kept[k]], np.maximum(depth[kept[k]], 0.0))
        near = floor.copy()
        for o in (1, 2):
            near[o:], near[:-o] = np.minimum(near[o:], floor[:-o]), np.minimum(near[:-o], floor[o:])
        left = floor[np.unique(column[under])]                       # the typical depth carved under the gate
        carved = float(np.median(left[np.isfinite(left)])) if np.isfinite(left).any() else 0.0
        up = max(float(pc.gate_oxide(z)) for pc in cuts) - carved
        if abs(up) < 1e-6:
            continue
        wide = np.where(np.isfinite(near), near, carved)[column]
        share = np.where(depth <= 1e-6, 1.0, np.clip(1 - depth / np.maximum(wide, 1e-9), 0.0, 1.0))
        share[kept[k]] = 0.0
        for _ in range(20):                                          # a stretched triangle must not turn over
            y = xy[:, 1] - up * share
            a, b, c = tri.T
            area = lambda v: (xy[b, 0] - xy[a, 0]) * (v[c] - v[a]) - (xy[c, 0] - xy[a, 0]) * (v[b] - v[a])
            bad = area(y) * np.sign(area(xy[:, 1])) <= 0
            if not bad.any():
                break
            inner = np.unique(tri[bad])
            inner = inner[(share[inner] < 1) & (share[inner] > 0)]
            if not len(inner):
                raise ValueError(f"2.5D mesh: the gate cannot be lifted by {up * 1000:.0f} nm at Z = {z:.3f} um.")
            share[inner] = 0.0
        else:
            raise ValueError(f"2.5D mesh: the oxide at Z = {z:.3f} um could not be stretched.")
        lift[k] = up * share
    return lift


def extrude_tif2d_to_tif3d(
    tif2d_path: Path,
    tif3d_path: Path,
    z_planes: Sequence[float],
    *,
    x_range: Optional[Tuple[float, float]] = None,
    y_max: Optional[float] = None,
    z_sti: Optional[float] = None,
    sti_depth_um: float = 0.35,
    drop_elec_regions: bool = True,
    body_contact_name: Optional[str] = "body",
    extra_cuts: Sequence[CutSpec] = (),
    contact_z_max=None,
) -> dict:
    """Extrude a 2D Genius TIF mesh into a 3D PRISM6 TIF3D mesh.

    Parameters
    ----------
    tif2d_path : Path
        Input 2D Genius TIF file.
    tif3d_path : Path
        Output 3D TIF3D file (with `p` prisms and `q` quad boundary faces).
    z_planes : Sequence[float]
        Strictly increasing Z coordinates in um (at least 2 values).
    x_range : (xlo, xhi), optional
        Crop 2D triangles by centroid x in [xlo, xhi].
    y_max : float, optional
        Crop 2D triangles by centroid y <= y_max.
    z_sti : float, optional
        If provided, slabs with z_mid > z_sti convert Silicon triangles above
        (y_si_top + sti_depth_um) into SiO2 (STI trench), while PolySi gate
        continues over the STI and S/D contacts stay on active Silicon only.
    sti_depth_um : float
        STI trench depth below the top Silicon surface (um).
    drop_elec_regions : bool
        If True (recommended), converts 2D `Elec` metal cap regions into 3D
        ohmic boundary quad faces on their interface with Si/PolySi, reducing
        3D mesh size by ~30%.
    body_contact_name : str
        Name of the bottom substrate ohmic contact boundary.
    contact_z_max : callable, optional
        x -> the largest Z a contact on silicon reaches at that X (the contact opening's extent
        across the width, from the layout), taken at the middle of each contact. Its faces on a
        slab are kept only if the slab ends there or before; put a Z plane at each such Z.
        None: contacts span every slab.
    """
    z_planes = [float(z) for z in z_planes]
    if len(z_planes) < 2 or any(z_planes[i + 1] <= z_planes[i] for i in range(len(z_planes) - 1)):
        raise ValueError("z_planes must be strictly increasing with at least 2 entries.")

    m2 = parse_tif2d(Path(tif2d_path))

    # Identify Elec regions (metal contact caps in 2D TIF)
    elec_regs = {rid: name for rid, (mat, name) in m2.regions.items() if mat == "Elec"}

    # Map undirected edges belonging to Elec regions -> contact name
    elec_edges: Dict[Tuple[int, int], str] = {}
    if drop_elec_regions and elec_regs:
        for rid, a, b, c in m2.tris:
            if rid in elec_regs:
                cname = elec_regs[rid]
                for u, v in ((a, b), (b, c), (c, a)):
                    key = (u, v) if u < v else (v, u)
                    elec_edges[key] = cname

    # Filter 2D triangles
    kept_tris: List[Tuple[int, int, int, int]] = []
    for rid, a, b, c in m2.tris:
        if drop_elec_regions and rid in elec_regs:
            continue
        xa, ya = m2.nodes[a]
        xb, yb = m2.nodes[b]
        xc, yc = m2.nodes[c]
        cx = (xa + xb + xc) / 3.0
        cy = (ya + yb + yc) / 3.0
        if x_range is not None and not (x_range[0] <= cx <= x_range[1]):
            continue
        if y_max is not None and cy > y_max:
            continue
        # Ensure positive (CCW) orientation in x-y so +z extrusion has positive volume
        if _signed_area((xa, ya), (xb, yb), (xc, yc)) < 0.0:
            b, c = c, b
        kept_tris.append((rid, a, b, c))

    if not kept_tris:
        raise ValueError("No 2D triangles remained after cropping.")

    # Compact 2D nodes to 0..N2d-1
    used_old_nodes = sorted({n for _, a, b, c in kept_tris for n in (a, b, c)})
    old_to_new_node = {old: idx for idx, old in enumerate(used_old_nodes)}
    coords_2d = [m2.nodes[old] for old in used_old_nodes]
    n2d = len(coords_2d)

    # Compact kept 2D regions to 0..Nreg-1
    used_old_regs = sorted({rid for rid, _, _, _ in kept_tris})
    old_to_new_reg = {old: idx for idx, old in enumerate(used_old_regs)}
    # Region list: (tif3d_mat, name, orig_tif2d_mat)
    reg_list: List[Tuple[str, str, str]] = []
    for old_r in used_old_regs:
        mat2d, name = m2.regions[old_r]
        reg_list.append((_map_material(mat2d), name, mat2d))

    # Find silicon top surface y and bottom y (for STI depth & body contact)
    si_reg_indices = {i for i, (m3, _, _) in enumerate(reg_list) if m3 == "Silicon"}
    si_ys = [
        coords_2d[old_to_new_node[n]][1]
        for rid, a, b, c in kept_tris
        if old_to_new_reg[rid] in si_reg_indices
        for n in (a, b, c)
    ]
    if not si_ys:
        raise ValueError("No Silicon triangles found in cropped 2D mesh.")
    y_si_top = min(si_ys)
    y_si_bot = max(si_ys)
    y_sti_bot = y_si_top + sti_depth_um

    # Prepare any additional 2D cuts (multi-cut 3D synthesis)
    base_surface = None
    if any(cs.align == "surface" for cs in extra_cuts):
        # from the whole base mesh: at a crop edge the cropped mesh keeps only the deep triangles
        ids = sorted(m2.nodes)
        at = {n: i for i, n in enumerate(ids)}
        xy = np.array([m2.nodes[n] for n in ids], dtype=np.float64)
        si_rows = np.array([[at[a], at[b], at[c]] for rid, a, b, c in m2.tris
                            if _map_material(m2.regions[rid][0]) == "Silicon"])
        base_surface = _silicon_surface(xy[:, 0], xy[:, 1], si_rows)
    prepared_cuts = [_PreparedCut(cs, y_si_top, base_surface) for cs in extra_cuts]
    needs_oxide_reg = (z_sti is not None) or any(pc.spec.apply_material for pc in prepared_cuts)

    # Ensure we have an oxide region to assign STI/LOCOS prisms to
    sti_ox_reg_idx: Optional[int] = None
    if needs_oxide_reg:
        for i, (m3, name, _) in enumerate(reg_list):
            if m3 == "SiO2":
                sti_ox_reg_idx = i
                break
        if sti_ox_reg_idx is None:
            sti_ox_reg_idx = len(reg_list)
            reg_list.append(("SiO2", "sti_oxide", "Ox"))

    # Remap kept triangles and count edge occurrences to find outer boundary edges
    tris_2d: List[Tuple[int, int, int, int]] = []
    edge_count: Dict[Tuple[int, int], int] = {}
    edge_reg: Dict[Tuple[int, int], int] = {}
    for rid, a, b, c in kept_tris:
        nr = old_to_new_reg[rid]
        na, nb, nc = old_to_new_node[a], old_to_new_node[b], old_to_new_node[c]
        tris_2d.append((nr, na, nb, nc))
        for u, v in ((na, nb), (nb, nc), (nc, na)):
            key = (u, v) if u < v else (v, u)
            edge_count[key] = edge_count.get(key, 0) + 1
            edge_reg[key] = nr

    # Classify 2D contact edges: (u, v, contact_name, active_only)
    contact_edges_2d: List[Tuple[int, int, str, bool, bool]] = []   # u, v, name, active only, on silicon
    contact_names_set: List[str] = []

    def _add_contact_name(name: str) -> int:
        if name not in contact_names_set:
            contact_names_set.append(name)
        return contact_names_set.index(name)

    # 1) Electrode edges from dropped Elec caps
    if drop_elec_regions and elec_edges:
        for (u_old, v_old), cname in elec_edges.items():
            if u_old in old_to_new_node and v_old in old_to_new_node:
                u = old_to_new_node[u_old]
                v = old_to_new_node[v_old]
                key = (u, v) if u < v else (v, u)
                if edge_count.get(key, 0) == 1:
                    r_edge = edge_reg[key]
                    mat_edge = reg_list[r_edge][0]
                    if mat_edge not in ("Silicon", "PolySi"):
                        continue
                    # S/D contacts on Silicon are active-only when STI is present;
                    # gate contact on PolySi spans both active and STI!
                    active_only = (z_sti is not None) and (mat_edge == "Silicon")
                    _add_contact_name(cname)
                    contact_edges_2d.append((u, v, cname, active_only, mat_edge == "Silicon"))

    # 2) Bottom body contact on outer bottom-facing Si edges (optional)
    if body_contact_name:
        y_mid_cut = y_si_top + 0.5 * (y_si_bot - y_si_top)
        for nr, na, nb, nc in tris_2d:
            if nr not in si_reg_indices:
                continue
            for u, v, w in ((na, nb, nc), (nb, nc, na), (nc, na, nb)):
                key = (u, v) if u < v else (v, u)
                if edge_count[key] != 1:
                    continue
                xu, yu = coords_2d[u]
                xv, yv = coords_2d[v]
                _, yw = coords_2d[w]
                ym = 0.5 * (yu + yv)
                # Bottom-facing outer edge: mostly horizontal, below mid-depth, and
                # the opposite vertex w lies above the edge (yw < ym in +y-down coords).
                if abs(xv - xu) > abs(yv - yu) and ym > y_mid_cut and yw < ym:
                    _add_contact_name(body_contact_name)
                    contact_edges_2d.append((u, v, body_contact_name, False, False))

    contact_to_bc = {name: idx for idx, name in enumerate(contact_names_set)}
    contact_reach = {}
    if contact_z_max is not None:
        for name in contact_names_set:
            xs = [0.5 * (coords_2d[u][0] + coords_2d[v][0]) for u, v, cname, _, on_si in contact_edges_2d
                  if on_si and cname == name]
            if xs:
                contact_reach[name] = float(contact_z_max(0.5 * (min(xs) + max(xs))))

    # Pre-resolve 2D nodal (Donor, Acceptor) per original material
    donor_idx = next((i for i, s in enumerate(m2.sol_names) if s.lower().startswith("don")), None)
    accept_idx = next((i for i, s in enumerate(m2.sol_names) if s.lower().startswith("acc")), None)
    if donor_idx is None or accept_idx is None:
        raise ValueError(f"Could not find Donor/Accept in 2D TIF solution header: {m2.sol_names}")

    # Precompute 2D triangle centroids for fast vectorized slab material classification
    n_tris_2d = len(tris_2d)
    tri_cx = np.array(
        [(coords_2d[a][0] + coords_2d[b][0] + coords_2d[c][0]) / 3.0 for _, a, b, c in tris_2d],
        dtype=np.float64,
    )
    tri_cy = np.array(
        [(coords_2d[a][1] + coords_2d[b][1] + coords_2d[c][1]) / 3.0 for _, a, b, c in tris_2d],
        dtype=np.float64,
    )
    tri_is_si = np.array([nr in si_reg_indices for nr, _, _, _ in tris_2d], dtype=bool)
    # Map undirected edge -> owning 2D triangle index (for active-only S/D contact check)
    edge_to_tri: Dict[Tuple[int, int], int] = {}
    for ti, (_, na, nb, nc) in enumerate(tris_2d):
        for u, v in ((na, nb), (nb, nc), (nc, na)):
            key = (u, v) if u < v else (v, u)
            edge_to_tri[key] = ti

    # Extrude into 3D PRISM6!
    nz = len(z_planes)
    n_slabs = nz - 1
    n3d = n2d * nz

    # Track semiconductor (node3d, reg3d) pairs that need doping records
    semicon_regs = {i for i, (m3, _, _) in enumerate(reg_list) if m3 in ("Silicon", "PolySi")}
    semicon_node_reg: Dict[Tuple[int, int], Tuple[int, str, int, int]] = {}  # -> (old_nid, orig_mat, n2_idx, k_plane)

    prisms: List[Tuple[int, int, int, int, int, int, int]] = []
    qfaces: List[Tuple[int, int, int, int, int]] = []

    mat_cuts = [pc for pc in prepared_cuts if pc.spec.apply_material]

    for k in range(n_slabs):
        z0, z1 = z_planes[k], z_planes[k + 1]
        z_mid = 0.5 * (z0 + z1)
        in_sti = (z_sti is not None) and (z_mid > z_sti)
        off0 = k * n2d
        off1 = (k + 1) * n2d

        # Determine which Silicon triangles become Oxide on this Z-slab
        carve_to_ox = np.zeros(n_tris_2d, dtype=bool)
        if in_sti:
            carve_to_ox |= tri_is_si & (tri_cy < y_sti_bot)
        if mat_cuts:
            z_arr = np.full(n_tris_2d, z_mid, dtype=np.float64)
            for pc in mat_cuts:
                carve_to_ox |= tri_is_si & pc.query_is_oxide(tri_cx, tri_cy, z_arr)

        for ti, (nr, na, nb, nc) in enumerate(tris_2d):
            reg_3d = sti_ox_reg_idx if carve_to_ox[ti] else nr

            p0, p1, p2 = off0 + na, off0 + nb, off0 + nc
            p3, p4, p5 = off1 + na, off1 + nb, off1 + nc
            prisms.append((reg_3d, p0, p1, p2, p3, p4, p5))

            if reg_3d in semicon_regs:
                orig_mat = reg_list[reg_3d][2]
                for n2_idx, n3_idx, kp in (
                    (na, p0, k),
                    (nb, p1, k),
                    (nc, p2, k),
                    (na, p3, k + 1),
                    (nb, p4, k + 1),
                    (nc, p5, k + 1),
                ):
                    semicon_node_reg[(n3_idx, reg_3d)] = (used_old_nodes[n2_idx], orig_mat, n2_idx, kp)

        # Contact quad faces on this slab
        for u, v, cname, active_only, on_si in contact_edges_2d:
            if on_si and cname in contact_reach and z_planes[k + 1] > contact_reach[cname] + 1e-9:
                continue
            key = (u, v) if u < v else (v, u)
            owner_ti = edge_to_tri.get(key)
            if owner_ti is not None and carve_to_ox[owner_ti]:
                continue
            if active_only and in_sti:
                continue
            bc_id = contact_to_bc[cname]
            qfaces.append((off0 + u, off0 + v, off1 + v, off1 + u, bc_id))

    # Assemble 3D nodal doping and fuse any additional cuts
    sorted_semicon = sorted(semicon_node_reg.items())
    n_sol = len(sorted_semicon)
    sol_donor = np.zeros(n_sol, dtype=np.float64)
    sol_accept = np.zeros(n_sol, dtype=np.float64)
    sol_x = np.zeros(n_sol, dtype=np.float64)
    sol_y = np.zeros(n_sol, dtype=np.float64)
    sol_z = np.zeros(n_sol, dtype=np.float64)
    sol_is_si = np.zeros(n_sol, dtype=bool)

    for idx_s, ((n3_idx, reg_3d), (old_nid, orig_mat, n2_idx, kp)) in enumerate(sorted_semicon):
        vals = m2.nodal_sol.get((old_nid, orig_mat))
        if vals is None:
            vals = m2.nodal_sol.get((old_nid, "Si"), [0.0, 0.0])
        sol_donor[idx_s] = max(0.0, vals[donor_idx])
        sol_accept[idx_s] = max(0.0, vals[accept_idx])
        sol_x[idx_s], sol_y[idx_s] = coords_2d[n2_idx]
        sol_z[idx_s] = z_planes[kp]
        sol_is_si[idx_s] = reg_3d in si_reg_indices

    if prepared_cuts and np.any(sol_is_si):
        si_idx = np.where(sol_is_si)[0]
        sx, sy, sz = sol_x[si_idx], sol_y[si_idx], sol_z[si_idx]
        for pc in prepared_cuts:
            valid, d_cut, a_cut = pc.query_doping(sx, sy, sz)
            if not np.any(valid):
                continue
            blend = pc.spec.blend.lower()
            if blend == "scale":
                valid0, d0, a0 = pc.query_doping(sx, sy, np.zeros_like(sz))
                both = valid & valid0
                hit_global = si_idx[both]
                for sol, cut_z, cut_0 in ((sol_donor, d_cut[both], d0[both]), (sol_accept, a_cut[both], a0[both])):
                    fall = np.minimum(1.0, (cut_z + SCALE_FLOOR) / (cut_0 + SCALE_FLOOR))
                    sol[hit_global] = sol[hit_global] * fall + np.maximum(0.0, cut_z - cut_0)
                continue
            hit_global = si_idx[valid]
            if blend == "add":
                sol_donor[hit_global] += d_cut[valid]
                sol_accept[hit_global] += a_cut[valid]
            elif blend == "replace":
                sol_donor[hit_global] = d_cut[valid]
                sol_accept[hit_global] = a_cut[valid]
            else:  # "max" (envelope)
                sol_donor[hit_global] = np.maximum(sol_donor[hit_global], d_cut[valid])
                sol_accept[hit_global] = np.maximum(sol_accept[hit_global], a_cut[valid])

    # Compute optional vertical LOCOS bird's-beak elevation dy_bump(z_k) <= 0 (rises above y_si_top)
    # for each Z-plane from any Z-Y cut with apply_material=True.
    plane_dy_bump = np.zeros(nz, dtype=np.float64)
    if mat_cuts:
        for k, z_val in enumerate(z_planes):
            y_top_best = y_si_top
            for pc in mat_cuts:
                y_top = pc.query_oxide_top(z_val, y_si_top)
                if y_top < y_top_best:
                    y_top_best = y_top
            plane_dy_bump[k] = y_top_best - y_si_top  # <= 0 (upward in +Y-down coords)

    lifted = _gate_lift(mat_cuts, z_planes, coords_2d, tris_2d, prisms, si_reg_indices, base_surface)

    # Write TIF3D file
    tif3d_path = Path(tif3d_path)
    tif3d_path.parent.mkdir(parents=True, exist_ok=True)
    y_taper_depth = 0.25  # smooth vertical taper from y_si_top down into field oxide
    with open(tif3d_path, "w", encoding="utf-8") as out:
        out.write("h TIF3D V1.1\n")
        for k, z in enumerate(z_planes):
            off = k * n2d
            dy_b = float(plane_dy_bump[k])
            for i, (x, y) in enumerate(coords_2d):
                if dy_b < -1e-6:
                    if y <= y_si_top:
                        y_out = y + dy_b
                    elif y < y_si_top + y_taper_depth:
                        frac = 1.0 - (y - y_si_top) / y_taper_depth
                        y_out = y + dy_b * frac
                    else:
                        y_out = y
                else:
                    y_out = y - lifted[k][i]
                out.write(f"c {off + i} {x:.8g} {y_out:.8g} {z:.8g}\n")

        for r_idx, (mat3d, name, _) in enumerate(reg_list):
            out.write(f"r {r_idx} {mat3d} {name}\n")

        for bc_id, cname in enumerate(contact_names_set):
            out.write(f"i {bc_id} {cname} {bc_id}\n")

        for q_idx, (n0, n1, n2, n3, bc_id) in enumerate(qfaces):
            out.write(f"q {q_idx} {n0} {n1} {n2} {n3} {bc_id}\n")

        for p_idx, (reg_3d, p0, p1, p2, p3, p4, p5) in enumerate(prisms):
            out.write(f"p {p_idx} {reg_3d} {p0} {p1} {p2} {p3} {p4} {p5}\n")

        out.write("s 2 Donor Acceptor\n")
        out.write("u 2 cm^-3 cm^-3\n")
        for idx_s, ((n3_idx, reg_3d), _) in enumerate(sorted_semicon):
            out.write(f"n {n3_idx} {reg_3d} {sol_donor[idx_s]:.8e} {sol_accept[idx_s]:.8e}\n")

    return {
        "n2d_nodes": n2d,
        "n2d_tris": len(tris_2d),
        "n3d_nodes": n3d,
        "n3d_prisms": len(prisms),
        "n3d_qfaces": len(qfaces),
        "z_planes": z_planes,
        "z_sti": z_sti,
        "y_si_top": y_si_top,
        "y_sti_bot": y_sti_bot if z_sti is not None else None,
        "regions": [(i, m, nm) for i, (m, nm, _) in enumerate(reg_list)],
        "contacts": list(contact_names_set),
    }
