"""Data model of the web viewer: structures, per-material values, 3D faces, cuts and iso-surfaces.

Everything the browser draws is prepared here as flat numpy arrays. The browser never sees a
SUPREM solution table or a VTU file; it gets

- 2D: points, triangles, triangle regions and, per field, the value at each triangle corner as the
  triangle's own material sees it (an interface node has one value per material), plus one value per
  triangle (the cell value, or the mean of its corners);
- 3D: points, the faces of every region (outer faces and the faces between cells of the region, so a
  clipped structure shows its inside), and one value per point (Genius writes one copy of an interface
  node per region, so per-point is already per-material);
- cuts of a 3D structure as ordinary 2D structures, so a cut has every 2D tool.

The file readers stay in suprem_viewer.py and viewer_3d.py (the reports and the tests use them).
"""
from __future__ import annotations

import math
import sys
import threading
from collections import OrderedDict
from dataclasses import dataclass, field as dc_field
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
if str(_HERE.parent) not in sys.path:
    sys.path.insert(0, str(_HERE.parent))

import suprem_viewer as sv  # noqa: E402
import viewer_3d as v3d  # noqa: E402

STRUCTURE_SUFFIXES = {".str", ".vtu", ".tif", ".tif3d", ".s4", ".sol"}
CURVE_SUFFIXES = set(sv.CURVE_SUFFIXES)

# material name (case-folded) -> colour; anything else gets a stable colour from a palette.
# The usual TCAD colours: oxide blue, nitride green, poly red, oxynitride halfway between oxide
# and nitride (SUPREM-IV names: SiO2, Si3N4, Poly, OxNi; Genius: SiO2, Si3N4, PolySi).
OXIDE, NITRIDE, POLY, OXYNITRIDE = "#7fb8e6", "#5cb85c", "#d64541", "#6eb8a1"
MATERIAL_COLOURS = {
    "silicon": "#c9b79c", "si": "#c9b79c",
    "oxide": OXIDE, "sio2": OXIDE, "ox": OXIDE,
    "poly": POLY, "polysi": POLY, "polysilicon": POLY,
    "nitride": NITRIDE, "si3n4": NITRIDE,
    "hfo2": "#b07cc6",
    "oxynitride": OXYNITRIDE, "oxni": OXYNITRIDE, "sion": OXYNITRIDE,
    "aluminum": "#b0b7c3", "al": "#b0b7c3",
    "photoresist": "#e0b84f", "resist": "#e0b84f",
    "tisi2": "#8d9db0", "ti": "#8d9db0", "tin": "#a9b4c0", "w": "#7d8796", "mo": "#93a1ad",
    "molybdenum": "#93a1ad", "cosi2": "#8a98a6", "nisi": "#8a98a6", "elec": "#aab2bd",
    "electrode": "#aab2bd", "metal": "#aab2bd", "cu": "#c78a5a", "copper": "#c78a5a",
    "gaas": "#a3c585", "sic": "#88b0a0", "sige": "#c4a7d8", "ge": "#c4a7d8", "germanium": "#c4a7d8",
    "glass": "#a8d8d0", "sapphire": "#b8d0e8", "air": "#e8eef5", "vacuum": "#e8eef5",
}
_PALETTE = ("#e6a157", "#5fb38f", "#c27bb3", "#6c9bd2", "#d4c35a", "#8fa86b", "#d0806b", "#7bc4c4")
SEMICONDUCTORS = sv._SEMICONDUCTOR_NAMES
METALS = sv._METAL_NAMES

# fields shown first in the field menus, by logical name
_PREFERRED = ("NetDoping", "NetActive", "Donor", "Acceptor")
_ALIASES = {
    "NetDoping": ("net_doping[cm-3]", "NetDoping", "net_doping", "Net Doping"),
    "NetActive": ("NetActive",),
    "Donor": ("Nd[cm-3]", "Donor", "donor"),
    "Acceptor": ("Na[cm-3]", "Acceptor", "acceptor"),
}


def material_colour(name: str, index: int = 0) -> str:
    return MATERIAL_COLOURS.get(name.casefold(), _PALETTE[index % len(_PALETTE)])


def _region_info(regions: dict) -> list[dict]:
    out = []
    for i, (rid, region) in enumerate(sorted(regions.items())):
        name = region.material
        out.append({"id": int(rid), "material": name, "material_id": int(region.material_id),
                    "colour": material_colour(name, i),
                    "metal": name.casefold() in METALS,
                    "semiconductor": name.casefold() in SEMICONDUCTORS,
                    "silicon": name.casefold() in ("silicon", "si") or region.material_id == 3})
    return out


def field_kind(name: str) -> dict:
    """Hints for the browser: default log scale and the signed doping map."""
    low = name.casefold()
    doping = name in _ALIASES or low.startswith(("net_doping", "nd[", "na[")) or name in (
        "Boron", "Phosphorus", "Arsenic", "Antimony", "Aluminum", "Indium", "Gallium") or (
        low.endswith("active") and low[:-6] in ("boron", "phosphorus", "arsenic", "antimony", "aluminum"))
    density = "cm-3" in low or doping or low in ("electron", "hole", "interstitial", "vacancy")
    return {"name": name, "label": sv.NET_LABELS.get(name, name), "log": bool(density),
            "signed": sv.is_net_field(name), "doping": bool(doping)}


# ----------------------------------------------------------------------------------------- 2D
@dataclass
class Doc2D:
    id: str
    path: Path
    structure: object
    title: str
    axis_labels: tuple = ("x (µm)", "y (µm)")
    parent: str | None = None
    cut: dict | None = None
    _fields: dict = dc_field(default_factory=dict)
    kind: str = "2d"
    # one build of each cache even when the browser sends several requests at once (slider drags)
    _lock: object = dc_field(default_factory=threading.RLock, repr=False)

    @property
    def nbytes(self) -> int:
        s = self.structure
        return int(s.points.nbytes + s.triangles.nbytes) * 4

    def fields(self) -> list[str]:
        names = [n for n in self.structure.fields if n != "Material"]
        logical = [n for n in _PREFERRED if n in names]
        stored = {a for n in logical for a in _ALIASES[n]}
        rest = [n for n in names if n not in logical and n not in stored]
        return logical + rest

    def scene(self) -> tuple[dict, dict]:
        s = self.structure
        pts = np.nan_to_num(np.asarray(s.points, dtype=np.float64).reshape(-1, 2), nan=0.0)
        lo, hi = (pts.min(0), pts.max(0)) if len(pts) else (np.zeros(2), np.zeros(2))
        meta = {"kind": "2d", "id": self.id, "title": self.title, "path": str(self.path),
                "regions": _region_info(s.regions), "fields": [field_kind(n) for n in self.fields()],
                "bounds": [[float(lo[0]), float(hi[0])], [float(lo[1]), float(hi[1])]],
                "axis_labels": list(self.axis_labels), "parent": self.parent, "cut": self.cut,
                "n_points": int(len(pts)), "n_triangles": int(len(s.triangles)),
                "has_carriers": bool(sv.has_carrier_solution(s)),
                "vectors": sv.vector_field_info(s),
                "y_down": self.cut is None or self.cut.get("axis") != "y"}
        arrays = {"points": pts.astype(np.float32),
                  "triangles": np.asarray(s.triangles, dtype=np.int32),
                  "tri_region": np.asarray(s.triangle_regions, dtype=np.int32)}
        return meta, arrays

    def field(self, name: str) -> tuple[np.ndarray, np.ndarray]:
        """(corner values (M, 3), triangle values (M,)) of `name`, NaN where it is undefined."""
        if name in self._fields:
            return self._fields[name]
        with self._lock:
            return self._field(name)

    def _field(self, name: str) -> tuple[np.ndarray, np.ndarray]:
        if name in self._fields:
            return self._fields[name]
        s = self.structure
        tri = np.asarray(s.triangles)
        regs = np.asarray(s.triangle_regions)
        corner = np.full(tri.shape, np.nan)
        have_nodes = False
        owners: dict[int, list[int]] = {}
        for rid, region in s.regions.items():
            owners.setdefault(region.material_id, []).append(int(rid))
        for material_id, rids in owners.items():
            sel = np.isin(regs, rids)
            if not sel.any():
                continue
            values = sv.node_field_values(s, name, material_id)
            if values is None:
                continue
            have_nodes = True
            corner[sel] = values[tri[sel]]
        if have_nodes:
            with np.errstate(invalid="ignore"), _quiet():
                flat = np.nanmean(corner, axis=1)
        else:
            flat = np.asarray(sv.scalar_values(s, name), dtype=float)
            corner = np.repeat(flat[:, None], 3, axis=1)
        out = (corner.astype(np.float32), flat.astype(np.float32))
        self._fields[name] = out
        return out

    def depletion(self) -> np.ndarray:
        """log10(majority / |N|) at the triangle corners of semiconductor triangles (NaN elsewhere);
        the depletion edge is its contour at log10(DEPLETION_FRACTION)."""
        key = "__depletion"
        if key in self._fields:
            return self._fields[key][0]
        with self._lock:
            if key not in self._fields:
                self._fields[key] = (self._depletion(), None)
            return self._fields[key][0]

    def vector(self, name: str) -> tuple[np.ndarray, float, str]:
        """Per-triangle 2D vectors (M, 2) float32, max finite magnitude, and unit string."""
        key = f"__vec_{name}"
        if key in self._fields:
            return self._fields[key]
        with self._lock:
            if key not in self._fields:
                raw = np.asarray(sv.vector_values(self.structure, name), dtype=np.float32)
                if raw.ndim != 2 or raw.shape[1] != 2:
                    raise ValueError(f"vector field {name!r} has unexpected shape {raw.shape}")
                mag = np.hypot(raw[:, 0], raw[:, 1])
                fin = mag[np.isfinite(mag)]
                max_mag = float(fin.max()) if fin.size else 0.0
                info = next((v for v in sv.vector_field_info(self.structure) if v["name"] == name), None)
                unit = info["unit"] if info else ""
                self._fields[key] = (np.ascontiguousarray(raw, dtype=np.float32), max_mag, unit)
            return self._fields[key]

    def _depletion(self) -> np.ndarray:
        s = self.structure
        if not sv.has_carrier_solution(s):
            raise ValueError("this structure has no electron and hole densities")
        semi = sv.semiconductor_triangles(s)
        n = sv.semiconductor_point_values(s, "Electron", semi)
        p = sv.semiconductor_point_values(s, "Hole", semi)
        net = sv.semiconductor_point_values(s, "NetDoping", semi)
        majority = np.where(net >= 0.0, n, p)
        with np.errstate(invalid="ignore", divide="ignore"):
            ratio = np.log10(np.maximum(majority, 1.0) / np.maximum(np.abs(net), 1.0))
        corner = ratio[np.asarray(s.triangles)]
        corner[~semi] = np.nan
        return corner.astype(np.float32)

    # ---- tools
    def locate(self, xs: np.ndarray, ys: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Triangle index (-1 outside) and barycentric weights of each sample point."""
        finder = self._finder()
        tri = finder(xs, ys)
        pts = np.asarray(self.structure.points, dtype=float)
        t = np.asarray(self.structure.triangles)
        w = np.zeros((len(xs), 3))
        ok = tri >= 0
        if ok.any():
            a, b, c = (pts[t[tri[ok], k]] for k in range(3))
            v0, v1 = b - a, c - a
            v2 = np.c_[xs[ok], ys[ok]] - a
            den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
            den = np.where(den == 0, 1e-300, den)
            l1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
            l2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
            w[ok] = np.c_[1 - l1 - l2, l1, l2]
        return tri, w

    def _finder(self):
        f = self._fields.get("__finder")
        if f is None:
            with self._lock:
                f = self._fields.get("__finder")
                if f is None:
                    s = self.structure
                    f = GridFinder(np.asarray(s.points, dtype=float), np.asarray(s.triangles))
                    self._fields["__finder"] = f
        return f

    def profile(self, names: list[str], x0, y0, x1, y1, samples: int) -> dict:
        samples = int(min(max(samples, 2), 20000))
        xs = np.linspace(x0, x1, samples)
        ys = np.linspace(y0, y1, samples)
        tri, w = self.locate(xs, ys)
        ok = tri >= 0
        regs = np.full(samples, -1, dtype=np.int64)
        regs[ok] = np.asarray(self.structure.triangle_regions)[tri[ok]]
        series = {}
        for name in names:
            corner, _ = self.field(name)
            v = np.full(samples, np.nan)
            v[ok] = np.einsum("ij,ij->i", corner[tri[ok]].astype(float), w[ok])
            series[name] = v
        dist = np.hypot(xs - x0, ys - y0)
        start = None
        if abs(x1 - x0) < 1e-12 and y1 > y0:
            si = [r["id"] for r in _region_info(self.structure.regions) if r["silicon"]]
            hit = np.nonzero(np.isin(regs, si))[0]
            start = float(dist[hit[0]]) if len(hit) else None
        return {"distance": dist, "x": xs, "y": ys, "region": regs, "series": series,
                "silicon_start": start}

    def thickness(self, xs: np.ndarray) -> list[dict]:
        """Material layers crossed by vertical lines at xs (top, bottom, thickness), vectorized."""
        s = self.structure
        P = np.asarray(s.points, dtype=float)[np.asarray(s.triangles)]   # (M, 3, 2)
        regs = np.asarray(s.triangle_regions)
        good = np.isfinite(P).all(axis=(1, 2))
        xmin, xmax = P[..., 0].min(1), P[..., 0].max(1)
        rows = []
        for x in np.atleast_1d(xs):
            sel = np.nonzero(good & (xmin <= x + 1e-12) & (xmax >= x - 1e-12))[0]
            if not len(sel):
                continue
            Q = P[sel]
            hits = []
            for e in range(3):
                a, b = Q[:, e], Q[:, (e + 1) % 3]
                dx = b[:, 0] - a[:, 0]
                with np.errstate(divide="ignore", invalid="ignore"):
                    t = np.where(np.abs(dx) > 1e-15, (x - a[:, 0]) / dx, np.nan)
                y = a[:, 1] + t * (b[:, 1] - a[:, 1])
                y = np.where((t >= -1e-12) & (t <= 1 + 1e-12), y, np.nan)
                hits.append(y)
                vert = (np.abs(dx) <= 1e-15) & (np.abs(x - a[:, 0]) <= 1e-12)
                hits.append(np.where(vert, a[:, 1], np.nan))
                hits.append(np.where(vert, b[:, 1], np.nan))
            H = np.column_stack(hits)
            with _quiet():
                lo, hi = np.nanmin(H, 1), np.nanmax(H, 1)
            keep = np.isfinite(lo) & (hi - lo > 1e-12)
            for rid in np.unique(regs[sel][keep]):
                region = s.regions.get(int(rid))
                if region is None:
                    continue
                m = keep & (regs[sel] == rid)
                for top, bottom in sv._merged_intervals(list(zip(lo[m], hi[m]))):
                    rows.append({"x_um": float(x), "region": region.index,
                                 "material_id": region.material_id, "material": region.material,
                                 "top_y_um": float(top), "bottom_y_um": float(bottom),
                                 "thickness_um": float(bottom - top)})
        return rows


class GridFinder:
    """Point location in any triangle set (cuts duplicate nodes per material, so it need not be a
    valid triangulation): a uniform grid of buckets holding the triangles whose bounding box
    overlaps them; a query tests only its bucket. Vectorized build and query."""

    def __init__(self, pts: np.ndarray, tri: np.ndarray):
        tri = np.asarray(tri, dtype=np.int64).reshape(-1, 3)
        P = np.asarray(pts, dtype=float)[tri]                          # (M, 3, 2)
        good = np.isfinite(P).all(axis=(1, 2))
        self.ids = np.nonzero(good)[0]                                 # finite triangles only
        P = P[good]
        self.P = P
        m = len(P)
        lo, hi = (P.min(axis=(0, 1)), P.max(axis=(0, 1))) if m else (np.zeros(2), np.ones(2))
        n = min(256, max(1, int(round(math.sqrt(max(m, 1) / 2)))))
        self.lo, self.n = lo, n
        self.f = n / np.maximum(hi - lo, 1e-12)
        c0 = self._cell(P.min(axis=1))                                # (M, 2) first cell (i, j)
        c1 = self._cell(P.max(axis=1))
        ni, nj = c1[:, 0] - c0[:, 0] + 1, c1[:, 1] - c0[:, 1] + 1
        cnt = ni * nj
        owner = np.repeat(np.arange(m), cnt)
        k = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt)   # index within each box
        ci = c0[owner, 0] + k % ni[owner]
        cj = c0[owner, 1] + k // ni[owner]
        cell = cj * n + ci
        order = np.argsort(cell, kind="stable")
        self.items = owner[order]
        self.start = np.searchsorted(cell[order], np.arange(n * n + 1))

    def _cell(self, xy):
        return np.clip(np.floor((xy - self.lo) * self.f).astype(np.int64), 0, self.n - 1)

    def __call__(self, xs, ys):
        xs, ys = np.asarray(xs, float), np.asarray(ys, float)
        out = np.full(len(xs), -1, dtype=np.int64)
        q = np.c_[xs, ys]
        c = self._cell(q)
        inside_box = np.all((q >= self.lo - 1e-12) & ((q - self.lo) * self.f <= self.n + 1e-9), axis=1)
        cell = c[:, 1] * self.n + c[:, 0]
        a, b = self.start[cell], self.start[cell + 1]
        cnt = np.where(inside_box, b - a, 0)
        if not cnt.sum():
            return out
        who = np.repeat(np.arange(len(xs)), cnt)
        k = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        t = self.items[a[who] + k]
        A, B, C = self.P[t, 0], self.P[t, 1], self.P[t, 2]
        x, y = xs[who], ys[who]
        side = lambda p, r: (r[:, 0] - p[:, 0]) * (y - p[:, 1]) - (r[:, 1] - p[:, 1]) * (x - p[:, 0])
        s1, s2, s3 = side(A, B), side(B, C), side(C, A)
        scale = np.abs((B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0]))
        e = 1e-12 * np.maximum(scale, 1e-300)
        hit = (((s1 >= -e) & (s2 >= -e) & (s3 >= -e)) | ((s1 <= e) & (s2 <= e) & (s3 <= e))) & (scale > 0)
        hw, ht = who[hit], t[hit]
        first = np.unique(hw, return_index=True)[1]                    # the first triangle per point
        out[hw[first]] = self.ids[ht[first]]
        return out


class _quiet:
    def __enter__(self):
        import warnings
        self._w = warnings.catch_warnings()
        self._w.__enter__()
        warnings.simplefilter("ignore", RuntimeWarning)

    def __exit__(self, *exc):
        self._w.__exit__(*exc)


# ----------------------------------------------------------------------------------------- 3D
# prism -> 3 tets, conforming between neighbours (the diagonal of every quad face goes through its
# smallest global node, so two prisms sharing a face split it alike)
_PRISM_PERMS = np.array([[0, 1, 2, 3, 4, 5], [1, 2, 0, 4, 5, 3], [2, 0, 1, 5, 3, 4],
                         [3, 5, 4, 0, 2, 1], [4, 3, 5, 1, 0, 2], [5, 4, 3, 2, 1, 0]])
_KUHN = ((0, 1, 3, 7), (0, 1, 5, 7), (0, 2, 3, 7), (0, 2, 6, 7), (0, 4, 5, 7), (0, 4, 6, 7))


def prism_tets(prisms: np.ndarray) -> np.ndarray:
    if not len(prisms):
        return np.zeros((0, 4), dtype=np.int64)
    p = np.asarray(prisms, dtype=np.int64)
    q = np.take_along_axis(p, _PRISM_PERMS[np.argmin(p, axis=1)], axis=1)
    a = np.minimum(q[:, 1], q[:, 5]) < np.minimum(q[:, 2], q[:, 4])
    t = np.empty((len(q), 3, 4), dtype=np.int64)
    t[a, 0] = q[a][:, [0, 1, 2, 5]]
    t[a, 1] = q[a][:, [0, 1, 5, 4]]
    t[~a, 0] = q[~a][:, [0, 1, 2, 4]]
    t[~a, 1] = q[~a][:, [0, 4, 2, 5]]
    t[:, 2] = q[:, [0, 4, 5, 3]]
    return t.reshape(-1, 4)


def hex_tets(hexes: np.ndarray) -> np.ndarray:
    """VTK hexahedron (0-3 bottom, 4-7 top, counter-clockwise) -> 6 Kuhn tets."""
    if not len(hexes):
        return np.zeros((0, 4), dtype=np.int64)
    h = np.asarray(hexes, dtype=np.int64)
    # VTK order -> tensor order (bit0 = +u, bit1 = +v, bit2 = +w)
    t = h[:, [0, 1, 3, 2, 4, 5, 7, 6]]
    return np.concatenate([t[:, list(k)] for k in _KUHN])


# cell faces (VTK node order): triangles and quads, outward-or-inward does not matter here
_TET_FACES = ((0, 1, 2), (0, 1, 3), (1, 2, 3), (0, 2, 3))
_PRISM_FACES = ((0, 1, 2), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5))
_HEX_FACES = ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))


def region_faces(s3d) -> dict[int, dict[str, np.ndarray]]:
    """Per region: 'outer' triangles (faces on the region's boundary) and 'inner' triangles
    (faces between two cells of the region, drawn once), as node index triples."""
    tris, quads = [], []      # (nodes, cell id, region)
    cell = 0
    for cells, regs, faces in ((s3d.tets, s3d.tet_regions, _TET_FACES),
                               (s3d.prisms, s3d.prism_regions, _PRISM_FACES),
                               (s3d.hexes, s3d.hex_regions, _HEX_FACES)):
        cells = np.asarray(cells, dtype=np.int64)
        if not len(cells):
            continue
        ids = np.arange(cell, cell + len(cells))
        cell += len(cells)
        regs = np.asarray(regs, dtype=np.int64)
        for f in faces:
            (tris if len(f) == 3 else quads).append((cells[:, list(f)], ids, regs))
    out: dict[int, dict[str, list]] = {}
    pts = np.asarray(s3d.points, dtype=np.float64)
    lo_b, hi_b = (np.nanmin(pts, 0), np.nanmax(pts, 0)) if len(pts) else (np.zeros(3), np.zeros(3))
    tol = 1e-9 * max(1.0, float(np.nanmax(np.abs(pts))) if len(pts) else 1.0)
    lonely_wall = [False]     # an unmatched side face inside the domain: columns do not conform

    def collect(group, k):
        if not group:
            return
        nodes = np.concatenate([g[0] for g in group])
        regs = np.concatenate([g[2] for g in group])
        key = np.sort(nodes, axis=1)
        _, first, inverse, counts = np.unique(key, axis=0, return_index=True, return_inverse=True,
                                              return_counts=True)
        inverse = inverse.ravel()
        # a face seen twice: inner if both cells are in one region (nodes are region-local in
        # Genius files, so a face shared across regions is rare; treat it as outer for both)
        order = np.argsort(inverse, kind="stable")
        inv_sorted = inverse[order]
        starts = np.r_[0, np.nonzero(np.diff(inv_sorted))[0] + 1]
        n = counts[inv_sorted[starts]]
        a = order[starts]
        b = np.where(n > 1, order[np.minimum(starts + 1, len(order) - 1)], -1)
        same = (n > 1) & (regs[a] == regs[np.maximum(b, 0)])
        face_nodes = nodes[a]
        if k == 4 and len(s3d.hexes) and not len(s3d.tets) and not len(s3d.prisms):
            F = pts[face_nodes[n == 1]]                                   # (L, 4, 3)
            vert = np.ptp(F[:, :, 1], axis=1) > tol
            on_side = np.zeros(len(F), bool)
            for ax in (0, 2):
                c = F[:, :, ax]
                flat = np.ptp(c, axis=1) <= tol
                on_side |= flat & ((np.abs(c[:, 0] - lo_b[ax]) <= tol) | (np.abs(c[:, 0] - hi_b[ax]) <= tol))
            lonely_wall[0] = bool((vert & ~on_side).any())
        if k == 4:   # split quads along the diagonal through the smallest node (conforming)
            q = face_nodes
            m = np.argmin(q, axis=1)
            q = np.take_along_axis(q, (m[:, None] + np.arange(4)[None, :]) % 4, axis=1)
            tri = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
            rep = 2
        else:
            tri, rep = face_nodes, 1
        ra = np.tile(regs[a], rep)
        sm = np.tile(same, rep)
        # outer faces of region b (a different region on the other side)
        other = np.tile(np.where((n > 1) & ~same, regs[np.maximum(b, 0)], -1), rep)
        for r in np.unique(ra):
            d = out.setdefault(int(r), {"outer": [], "inner": []})
            d["outer"].append(tri[(ra == r) & ~sm])
            d["inner"].append(tri[(ra == r) & sm])
        for r in np.unique(other[other >= 0]):
            d = out.setdefault(int(r), {"outer": [], "inner": []})
            d["outer"].append(tri[other == r])

    collect(tris, 3)
    collect(quads, 4)
    if lonely_wall[0]:
        # process3d box columns, each with its own depth cells: exact face matching would draw every
        # wall between two columns of one region; draw the walls only where the region changes
        from webgl_3d import _box_column_surface
        res = _box_column_surface(pts, s3d.hexes, s3d.hex_regions)
        if res is not None:
            tri, treg = res
            for d in out.values():
                d["outer"] = []
            for r in np.unique(treg):
                out.setdefault(int(r), {"outer": [], "inner": []})["outer"] = [tri[treg == r]]
    return {r: {k: (np.concatenate(v).astype(np.int32) if v else np.zeros((0, 3), np.int32))
                for k, v in d.items()} for r, d in out.items()}


def march_tets(points: np.ndarray, tets: np.ndarray, s: np.ndarray):
    """Zero set of the nodal scalar `s` over linear tets.

    Returns (edge_a, edge_b, t, triangles, tet_of_triangle): the surface vertices lie on the mesh
    edges (a, b) at a + t (b - a); triangles index those vertices."""
    s = np.asarray(s, dtype=np.float64)
    tets = np.asarray(tets, dtype=np.int64)
    sv_ = s[tets]
    ok = np.isfinite(sv_).all(1)
    pos = sv_ > 0
    npos = pos.sum(1)
    hit = np.nonzero(ok & (npos > 0) & (npos < 4))[0]
    if not len(hit):
        z = np.zeros(0, dtype=np.int64)
        return z, z, np.zeros(0), np.zeros((0, 3), dtype=np.int64), z
    T = tets[hit]
    P = pos[hit]
    k = npos[hit]
    pairs, owner = [], []
    # one vertex alone on its side: a triangle on its three edges
    lone = (k == 1) | (k == 3)
    if lone.any():
        Tl, Pl = T[lone], P[lone]
        odd = np.where((k[lone] == 1)[:, None], Pl, ~Pl)
        i = np.argmax(odd, axis=1)
        others = np.array([[1, 2, 3], [0, 2, 3], [0, 1, 3], [0, 1, 2]])[i]
        a = Tl[np.arange(len(Tl)), i]
        e = np.stack([np.stack([a, Tl[np.arange(len(Tl)), others[:, j]]], 1) for j in range(3)], 1)
        pairs.append(e)                               # (L, 3, 2)
        owner.append(hit[lone])
    two = k == 2
    if two.any():
        Tt, Pt = T[two], P[two]
        ip = np.argsort(~Pt, axis=1, kind="stable")    # positives first
        a, b, c, d = (Tt[np.arange(len(Tt)), ip[:, j]] for j in range(4))
        ac, ad, bd, bc = (np.stack(x, 1) for x in ((a, c), (a, d), (b, d), (b, c)))
        pairs.append(np.stack([ac, ad, bd], 1))
        pairs.append(np.stack([ac, bd, bc], 1))
        owner += [hit[two], hit[two]]
    E = np.concatenate(pairs)                         # (K, 3, 2)
    owner = np.concatenate(owner)
    lo, hi = E.min(2), E.max(2)
    n = len(s)
    key = (lo * n + hi).ravel()
    uk, inv = np.unique(key, return_inverse=True)
    ea, eb = uk // n, uk % n
    sa, sb = s[ea], s[eb]
    t = sa / (sa - sb)
    return ea, eb, t, inv.reshape(-1, 3), owner


@dataclass
class Doc3D:
    id: str
    path: Path
    s3d: object
    title: str
    kind: str = "3d"
    _cache: dict = dc_field(default_factory=dict)
    # requests run on threads (slider drags send several at once): every cache read, build and
    # eviction holds the lock, so each cache is built once and never changes while iterated
    _lock: object = dc_field(default_factory=threading.RLock, repr=False)

    @property
    def nbytes(self) -> int:
        s = self.s3d
        return int(s.points.nbytes + s.prisms.nbytes + s.tets.nbytes + s.hexes.nbytes) * 6

    def fields(self) -> list[str]:
        names = [n for n in self.s3d.point_fields] + [n for n in self.s3d.cell_fields
                                                      if n not in ("region", "boundary", "partition")]
        logical = [n for n in _PREFERRED if any(a in names for a in _ALIASES[n])]
        stored = {a for n in logical for a in _ALIASES[n]}
        return logical + [n for n in names if n not in stored]

    def _stored(self, name: str) -> str | None:
        for a in (name, *_ALIASES.get(name, ())):
            if a in self.s3d.point_fields or a in self.s3d.cell_fields:
                return a
        return None

    def tets(self) -> tuple[np.ndarray, np.ndarray]:
        with self._lock:
            if "tets" not in self._cache:
                s = self.s3d
                parts = [(np.asarray(s.tets, dtype=np.int64).reshape(-1, 4), np.asarray(s.tet_regions))]
                if len(s.prisms):
                    parts.append((prism_tets(s.prisms), np.repeat(np.asarray(s.prism_regions), 3)))
                if len(s.hexes):
                    parts.append((hex_tets(s.hexes), np.tile(np.asarray(s.hex_regions), 6)))
                self._cache["tets"] = (np.concatenate([p[0] for p in parts]),
                                       np.concatenate([p[1] for p in parts]).astype(np.int64))
            return self._cache["tets"]

    def _tet_cell(self) -> np.ndarray:
        """Cell of each tet of tets(), counted over [tets, prisms, hexes]."""
        s = self.s3d
        nt, npr, nh = len(s.tets), len(s.prisms), len(s.hexes)
        return np.concatenate([np.arange(nt), np.repeat(np.arange(npr) + nt, 3),
                               np.tile(np.arange(nh) + nt + npr, 6)]).astype(np.int64)

    def _cell_values(self, stored: str) -> np.ndarray:
        """Values of a cell field per cell over [tets, prisms, hexes]. VTU files keep cell data in
        file order (cell types interleaved, boundary faces included): cell_index maps them."""
        s = self.s3d
        cv = np.asarray(s.cell_fields[stored], dtype=np.float64)
        idx = getattr(s, "cell_index", None)
        n = len(s.tets) + len(s.prisms) + len(s.hexes)
        if idx is not None:
            order = np.concatenate([np.asarray(idx[k], dtype=np.int64) for k in ("tets", "prisms", "hexes")])
            if len(order) != n or (len(order) and order.max() >= len(cv)):
                raise ValueError(f"cell field {stored!r} does not match the cells")
            return cv[order]
        if len(cv) != n:
            raise ValueError(f"cell field {stored!r} has {len(cv)} values for {n} cells")
        return cv

    def _cell_vector_values(self, stored: str) -> np.ndarray:
        """3D vector values per cell over [tets, prisms, hexes] using cell_index when present."""
        s = self.s3d
        cv = np.asarray((s.vector_cell_fields or {})[stored], dtype=np.float64)
        idx = getattr(s, "cell_index", None)
        n = len(s.tets) + len(s.prisms) + len(s.hexes)
        if idx is not None:
            order = np.concatenate([np.asarray(idx[k], dtype=np.int64) for k in ("tets", "prisms", "hexes")])
            if len(order) != n or (len(order) and order.max() >= len(cv)):
                raise ValueError(f"cell vector field {stored!r} does not match the cells")
            return cv[order]
        if len(cv) != n:
            raise ValueError(f"cell vector field {stored!r} has {len(cv)} values for {n} cells")
        return cv

    def scene(self) -> tuple[dict, dict]:
        s = self.s3d
        with self._lock:
            if "faces" not in self._cache:
                self._cache["faces"] = region_faces(s)
            faces = self._cache["faces"]
        pts = np.asarray(s.points, dtype=np.float64).reshape(-1, 3)
        fin = pts[np.isfinite(pts).all(1)]
        lo, hi = (fin.min(0), fin.max(0)) if len(fin) else (np.zeros(3), np.zeros(3))
        arrays = {"points": np.nan_to_num(pts).astype(np.float32)}
        regions = _region_info(s.regions)
        for r in regions:
            f = faces.get(r["id"], {"outer": np.zeros((0, 3), np.int32), "inner": np.zeros((0, 3), np.int32)})
            arrays[f"outer_{r['id']}"] = f["outer"]
            arrays[f"inner_{r['id']}"] = f["inner"]
            used = np.unique(f["outer"]) if len(f["outer"]) else np.zeros(0, np.int64)
            q = pts[used]
            q = q[np.isfinite(q).all(1)]
            if len(q):
                rl, rh = q.min(0), q.max(0)
                r["bounds"] = [[float(rl[i]), float(rh[i])] for i in range(3)]
        n_cells = len(s.tets) + len(s.prisms) + len(s.hexes)
        meta = {"kind": "3d", "id": self.id, "title": self.title, "path": str(self.path),
                "regions": regions, "fields": [field_kind(n) for n in self.fields()],
                "bounds": [[float(lo[i]), float(hi[i])] for i in range(3)],
                "n_points": int(len(pts)), "n_cells": int(n_cells),
                "cells": {"tets": int(len(s.tets)), "prisms": int(len(s.prisms)), "hexes": int(len(s.hexes))}}
        return meta, arrays

    def field(self, name: str) -> np.ndarray:
        key = "f:" + name
        with self._lock:
            if key in self._cache:
                return self._cache[key]
            s = self.s3d
            stored = self._stored(name)
            if stored is None:
                raise ValueError(f"unknown field {name!r}")
            if stored in s.point_fields:
                v = np.asarray(s.point_fields[stored], dtype=np.float64)
            else:
                v = self._cell_to_nodes(self._cell_values(stored))
            self._cache[key] = v
            return v

    def _cell_to_nodes(self, cv: np.ndarray) -> np.ndarray:
        """Cell values -> nodes: the mean over the cells around each node, each cell counted once
        (not once per sub-tet), cells without a finite value left out."""
        s = self.s3d
        acc = np.zeros(len(s.points))
        cnt = np.zeros(len(s.points))
        off = 0
        for cells in (s.tets, s.prisms, s.hexes):
            cells = np.asarray(cells, dtype=np.int64)
            if not len(cells):
                continue
            vals = cv[off:off + len(cells)]
            off += len(cells)
            ok = np.isfinite(vals)
            for j in range(cells.shape[1]):
                np.add.at(acc, cells[ok, j], vals[ok])
                np.add.at(cnt, cells[ok, j], 1.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(cnt > 0, acc / np.maximum(cnt, 1), np.nan)

    def _plane(self, axis: str, value: float):
        ai = {"x": 0, "y": 1, "z": 2}[axis]
        pts = np.asarray(self.s3d.points, dtype=np.float64)
        if not len(pts):
            raise ValueError("the structure has no points")
        lo, hi = float(np.nanmin(pts[:, ai])), float(np.nanmax(pts[:, ai]))
        eps = 1e-9 * max(1.0, hi - lo)
        value = float(value)
        if not np.isfinite(value):
            raise ValueError(f"the {axis} position must be a finite number")
        # a plane on an end face cuts nothing: move it just inside (both ends alike). Slider values
        # may miss the end by a rounding, so "on the face" allows a little; further out is an error
        tol = max(2 * eps, 1e-6 * (hi - lo))
        if value < lo - tol or value > hi + tol:
            raise ValueError(f"{axis} = {value:g} is outside the structure ({lo:g} to {hi:g})")
        if hi - lo > 4 * eps:
            value = min(max(value, lo + 2 * eps), hi - 2 * eps)
        d = pts[:, ai] - value
        d = np.where(np.abs(d) < eps, eps, d)
        return ai, pts, d

    def slice(self, axis: str, value: float) -> sv.SupremStructure:
        ai, pts, d = self._plane(axis, value)
        u, w = {0: (2, 1), 1: (0, 2), 2: (0, 1)}[ai]
        tets, regs = self.tets()
        ea, eb, t, tri, owner = march_tets(pts, tets, d)
        if not len(tri):
            raise ValueError(f"the plane {axis} = {value:g} µm does not cut the structure")
        P = pts[ea] + t[:, None] * (pts[eb] - pts[ea])
        uv = np.c_[P[:, u], P[:, w]]
        # one orientation for every triangle (the 2D tools assume nothing, but keep it tidy)
        A = uv[tri]
        cross = (A[:, 1, 0] - A[:, 0, 0]) * (A[:, 2, 1] - A[:, 0, 1]) - (A[:, 2, 0] - A[:, 0, 0]) * (A[:, 1, 1] - A[:, 0, 1])
        tri = np.where((cross < 0)[:, None], tri[:, [0, 2, 1]], tri)
        keep = np.abs(cross) > 1e-18
        tri, owner = tri[keep], owner[keep]
        fields = {}
        for name, vals in self.s3d.point_fields.items():
            vals = np.asarray(vals, dtype=np.float64)
            fields[name] = vals[ea] + t * (vals[eb] - vals[ea])
        cells = {}
        tet_cell = self._tet_cell()[owner]
        for name in self.s3d.cell_fields:
            if name in ("region", "boundary", "partition"):
                continue
            try:
                cells[name] = self._cell_values(name)[tet_cell]      # one value per cut triangle
            except ValueError:
                continue
        vectors = {}
        for name in (getattr(self.s3d, "vector_cell_fields", None) or {}):
            try:
                cv = self._cell_vector_values(name)[tet_cell]
                vectors[name] = cv[:, [u, w]]
            except ValueError:
                continue
        for name, vals in (getattr(self.s3d, "vector_point_fields", None) or {}).items():
            if name not in vectors and len(vals) >= len(pts):
                v_uw = np.asarray(vals, dtype=np.float64)[:, [u, w]]
                interp = v_uw[ea] + t[:, None] * (v_uw[eb] - v_uw[ea])
                vectors[name] = interp[tri].mean(axis=1)
        return sv.SupremStructure(path=self.path, points=uv, triangles=tri.astype(np.int32),
                                  triangle_regions=regs[owner].astype(np.int32), regions=self.s3d.regions,
                                  solution_ids=[], solution_names=[], solutions={},
                                  point_fields=fields, cell_fields=cells, vector_fields=vectors or None)

    def section(self, axis: str, value: float) -> dict:
        """Planar section for a clip-plane cap: vertices on mesh edges (a, b, t) so the browser
        interpolates any point field itself, triangles sorted by region."""
        key = ("section", axis, round(float(value), 9))
        with self._lock:
            if key in self._cache:
                return self._cache[key]
            ai, pts, d = self._plane(axis, value)
            tets, regs = self.tets()
            ea, eb, t, tri, owner = march_tets(pts, tets, d)
            reg = regs[owner]
            order = np.argsort(reg, kind="stable")
            tri, reg = tri[order], reg[order]
            ranges = []
            for r in np.unique(reg):
                idx = np.nonzero(reg == r)[0]
                ranges.append({"region": int(r), "start": int(idx[0]) * 3, "count": int(len(idx)) * 3})
            out = {"a": ea.astype(np.int32), "b": eb.astype(np.int32), "t": t.astype(np.float32),
                   "triangles": tri.astype(np.int32), "ranges": ranges}
            old = [k for k in self._cache if isinstance(k, tuple) and k[0] == "section"]
            for k in old[:max(0, len(old) - 47)]:          # keep the 48 latest sections
                del self._cache[k]
            self._cache[key] = out
            return out

    def iso(self, name: str, level: float, regions: list[int] | None, mode: str = "linear") -> dict:
        """Iso-surface of a field: mode 'linear' (field = level), 'abs' (|field| = level) or
        'signed' (sign(field) log10(max(|field|, 1)) = level)."""
        v = self.field(name)
        with np.errstate(invalid="ignore", divide="ignore"):
            if mode == "abs":
                s = np.abs(v) - level
            elif mode == "signed":
                s = np.sign(v) * np.log10(np.maximum(np.abs(v), 1.0)) - level
            elif mode == "linear":
                s = v - level
            else:
                raise ValueError(f"unknown iso mode {mode!r}")
        # a node exactly on the level would give zero-area triangles: nudge it to the positive side
        fin = s[np.isfinite(s)]
        nudge = 1e-12 * max(1.0, float(np.abs(fin).max()) if len(fin) else 1.0)
        s = np.where(s == 0, nudge, s)
        tets, regs = self.tets()
        if regions is not None:
            sel = np.isin(regs, regions)
            tets, regs = tets[sel], regs[sel]
        pts = np.asarray(self.s3d.points, dtype=np.float64)
        ea, eb, t, tri, owner = march_tets(pts, tets, s)
        P = pts[ea] + t[:, None] * (pts[eb] - pts[ea])
        if len(tri):
            A = P[tri]
            area2 = np.linalg.norm(np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]), axis=1)
            # drop triangles below what the float32 positions the browser gets can resolve
            ext = float(np.nanmax(np.abs(pts))) if len(pts) else 1.0
            keep = area2 > (2e-6 * max(ext, 1e-30)) ** 2
            tri, owner = tri[keep], owner[keep]
        return {"positions": P.astype(np.float32), "triangles": tri.astype(np.int32),
                "region": regs[owner].astype(np.int32)}

    def _probe_grid(self):
        """Uniform 3D grid of buckets holding the tets whose bounding box overlaps them (any aspect
        ratio: a long thin tet is in every bucket it crosses)."""
        with self._lock:
            g = self._cache.get("probe_grid")
            if g is not None:
                return g
            tets, _ = self.tets()
            pts = np.nan_to_num(np.asarray(self.s3d.points, dtype=np.float64))
            tlo = pts[tets[:, 0]].copy()
            thi = tlo.copy()
            for c in range(1, 4):
                q = pts[tets[:, c]]
                np.minimum(tlo, q, out=tlo)
                np.maximum(thi, q, out=thi)
            lo, hi = (tlo.min(0), thi.max(0)) if len(tets) else (np.zeros(3), np.ones(3))
            # finest grid whose bucket entries stay within a budget (flat, wide cells span many)
            budget = max(3 * len(tets), 1 << 20)
            n = int(min(128, max(1, round((len(tets) / 4) ** (1 / 3)))))
            while True:
                f = n / np.maximum(hi - lo, 1e-12)
                c0 = np.clip(np.floor((tlo - lo) * f), 0, n - 1).astype(np.int32)
                c1 = np.clip(np.floor((thi - lo) * f), 0, n - 1).astype(np.int32)
                span = c1 - c0 + 1
                cnt = span.prod(1, dtype=np.int64)
                if n == 1 or cnt.sum() <= budget:
                    break
                n = max(1, n * 2 // 3)
            del tlo, thi
            owner = np.repeat(np.arange(len(tets), dtype=np.int32), cnt)
            k = (np.arange(cnt.sum(), dtype=np.int64) - np.repeat(np.cumsum(cnt) - cnt, cnt)).astype(np.int32)
            sx, sy = span[owner, 0], span[owner, 1]
            key = c0[owner, 0] + k % sx
            key += n * (c0[owner, 1] + (k // sx) % sy)
            key += n * n * (c0[owner, 2] + k // (sx * sy))
            del k, sx, sy
            order = np.argsort(key, kind="stable")
            g = {"lo": lo, "f": f, "n": n, "items": owner[order],
                 "start": np.searchsorted(key[order], np.arange(n ** 3 + 1))}
            self._cache["probe_grid"] = g
            return g

    def probe(self, x: float, y: float, z: float) -> dict | None:
        """Region and field values at a point (the tet containing it)."""
        tets, regs = self.tets()
        if not len(tets):
            return None
        pts = np.asarray(self.s3d.points, dtype=np.float64)
        p = np.array([x, y, z], dtype=np.float64)
        if not np.isfinite(p).all():
            return None
        g = self._probe_grid()
        q = (p - g["lo"]) * g["f"]
        if (q < -1e-9).any() or (q > g["n"] + 1e-9).any():
            return None
        c = np.clip(np.floor(q).astype(np.int64), 0, g["n"] - 1)
        b = (c[2] * g["n"] + c[1]) * g["n"] + c[0]
        cand = g["items"][g["start"][b]:g["start"][b + 1]]
        if not len(cand):
            return None
        T = pts[tets[cand]]                                         # (K, 4, 3)
        M = np.stack([T[:, 1] - T[:, 0], T[:, 2] - T[:, 0], T[:, 3] - T[:, 0]], axis=2)
        det = np.linalg.det(M)
        good = np.abs(det) > 1e-30
        if not good.any():
            return None
        l = np.linalg.solve(M[good], (p - T[good, 0])[:, :, None])[:, :, 0]
        w = np.c_[1 - l.sum(1), l]
        inside = np.nonzero((w >= -1e-6).all(1))[0]
        if not len(inside):
            return None
        j = inside[np.argmax(w[inside].min(1))]                     # the most interior hit
        k = cand[good][j]
        vals = {}
        for name in self.fields():
            try:
                vals[name] = float(w[j] @ self.field(name)[tets[k]])
            except ValueError:
                pass
        return {"region": int(regs[k]), "values": vals}


# ----------------------------------------------------------------------------------- documents
@dataclass
class CurveDoc:
    id: str
    path: Path
    title: str
    kind: str = "curves"
    nbytes: int = 0


class Store:
    """Open documents by id; least recently used ones are dropped past a memory budget."""

    def __init__(self, budget_bytes: int = 3 << 30):
        self.docs: OrderedDict[str, object] = OrderedDict()
        self.budget = budget_bytes
        self.lock = threading.RLock()
        self._n = 0

    def _new_id(self) -> str:
        with self.lock:                      # concurrent /api/open and /api/cut requests
            self._n += 1
            return f"d{self._n}"

    def get(self, doc_id: str):
        with self.lock:
            doc = self.docs.get(doc_id)
            if doc is None:
                raise KeyError(f"document {doc_id} is not open (closed or dropped to save memory)")
            self.docs.move_to_end(doc_id)
            return doc

    def _add(self, doc):
        with self.lock:
            self.docs[doc.id] = doc
            total = sum(getattr(d, "nbytes", 0) for d in self.docs.values())
            while total > self.budget and len(self.docs) > 1:
                old_id, old = next(iter(self.docs.items()))
                if old_id == doc.id:
                    break
                total -= getattr(old, "nbytes", 0)
                del self.docs[old_id]
        return doc

    def close(self, doc_id: str):
        with self.lock:
            self.docs.pop(doc_id, None)
            for k in [k for k, d in self.docs.items() if getattr(d, "parent", None) == doc_id]:
                self.docs.pop(k, None)

    def find(self, path: Path):
        """The open document of `path`, unless the file changed on disk since it was read: then
        the file is read again (panes still showing the old document keep it until closed)."""
        now = _stamp(path)
        with self.lock:
            for doc in self.docs.values():
                if getattr(doc, "parent", None) is None and doc.path == path and getattr(doc, "stamp", None) == now:
                    return doc
        return None

    def open(self, path: str | Path):
        path = Path(path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"{path} does not exist")
        existing = self.find(path)
        if existing is not None:
            return existing
        stamp = _stamp(path)                 # before reading: a write during the read is seen next time
        doc = self._read(path)
        doc.stamp = stamp
        return self._add(doc)

    def _read(self, path: Path):
        name = path.name
        if sv.is_curve_file(path):
            return CurveDoc(self._new_id(), path, name)
        suffix = path.suffix.lower()
        if suffix == ".tif3d":
            return Doc3D(self._new_id(), path, v3d.read_tif3d(path, sv.Region), name)
        if suffix == ".vtu":
            s3d = v3d.read_vtu_3d(path, sv._read_vtu_array, sv._vtu_region_map, sv.Region)
            if len(s3d.tets) + len(s3d.prisms) + len(s3d.hexes):
                return Doc3D(self._new_id(), path, s3d, name)
        if suffix not in STRUCTURE_SUFFIXES:
            try:
                sv._workbench_module("curves").read_table(path)
                return CurveDoc(self._new_id(), path, name)
            except (OSError, UnicodeDecodeError, ValueError):
                pass
        structure = sv.read_structure(path)
        return Doc2D(self._new_id(), path, structure, name)

    def cut(self, doc_id: str, axis: str, value: float):
        doc = self.get(doc_id)
        if not isinstance(doc, Doc3D):
            raise ValueError("cuts are made from 3D structures")
        axis = axis.lower()
        s2 = doc.slice(axis, value)
        labels = {"x": ("z (µm)", "y (µm)"), "y": ("x (µm)", "z (µm)"), "z": ("x (µm)", "y (µm)")}[axis]
        title = f"{doc.title} · {axis} = {value:.4g} µm"
        return self._add(Doc2D(self._new_id(), doc.path, s2, title, labels, parent=doc.id,
                               cut={"axis": axis, "value": float(value)}))


def _stamp(path: Path):
    try:
        st = path.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


# --------------------------------------------------------------------------------------- curves
def curve_payload(path: Path) -> dict:
    sources, preferred = sv.load_curve_sources(path)
    names = sv.curve_column_names(sources)
    out = []
    for src in sources:
        cols = {}
        for n in names:
            v = sv.curve_values(src, n)
            if v is not None:
                cols[n] = [None if not math.isfinite(x) else float(x) for x in v]
        out.append({"label": src.label, "y": src.y, "columns": cols})
    measurement = None
    if path.name.endswith(".measurement.json"):
        import json
        measurement = json.loads(path.read_text(encoding="utf-8"))
    x, y = preferred or (None, None)
    if x not in names:
        x = next((n for n in names if n.startswith("Vapp(") and len(set(out[0]["columns"].get(n, []))) > 1),
                 names[0] if names else None)
    if y not in names and not any(s.y for s in sources):
        cur = [n for n in names if n.startswith("I(") and not n.startswith("I(region_")]
        size = lambda n: max((abs(v) for v in out[0]["columns"].get(n, []) if v is not None), default=0.0)
        y = max(cur, key=size) if cur else (names[min(1, len(names) - 1)] if names else None)
    return {"label": sv.result_label(path), "path": str(path), "names": names, "sources": out,
            "x": x, "y": y, "per_curve": any(s.y for s in sources), "width_um": sv.device_width_um(path),
            "measurement": measurement, "summary": sv.measurement_summary(measurement),
            "reference_dir": str(sv.reference_csv_dir(path) or path.parent)}


def extract_curves(path: Path, x: str, y: str, method: str, criterion: float, width: float = 1.0) -> dict:
    """VT / BVDSS at a current criterion and, for transfer curves, linear VT, gm and SS. Currents are
    scaled by `width` (µm; Genius currents are per µm) as the plot shows them."""
    electrical = sv._workbench_module("electrical")
    sources, _ = sv.load_curve_sources(path)
    rows = []
    for src in sources:
        y_name = src.y or y
        xs, ys = sv.curve_values(src, x), sv.curve_values(src, y_name)
        if xs is None or ys is None:
            rows.append({"curve": src.label, "status": "column_missing"})
            continue
        if width != 1.0 and str(y_name).upper().startswith(("I(", "IE(", "IH(")):
            ys = np.asarray(ys, dtype=float) * width
        res = electrical.current_crossing(list(xs), list(ys), criterion, low_drive_first=True)
        row = {"curve": src.label, "voltage_V": res.get("voltage_V"), "last_voltage_V": res.get("last_voltage_V"),
               "max_abs_Id_A": res.get("max_abs_Id_A"), "status": res.get("status")}
        if method == "VT":
            order = np.argsort(xs)
            u, i = list(np.asarray(xs)[order]), list(np.abs(np.asarray(ys))[order])
            vds = _drain_bias(src)
            row["Vds_V"] = vds
            lin = electrical.linear_threshold(u, i, vds or 0.0)
            if lin:
                row["VT_lin_V"], row["gm_max_S"] = lin
            ss = electrical.subthreshold_swing(u, i)
            if ss is not None:
                row["SS_mV_dec"] = ss
        rows.append(row)
    return {"method": method, "criterion_A": criterion, "x": x, "y": y, "width_um": width, "rows": rows}


def _drain_bias(src) -> float | None:
    """VDS of a transfer curve: a constant, nonzero drain voltage (minus the source's)."""
    names = [sv.terminal_column(c) for c in src.columns]
    def col(word):
        name = next((n for n in names if n.startswith("Vapp(") and word in n.casefold()), None)
        return sv.curve_values(src, name) if name else None
    vd, vs = col("drain"), col("source")
    if vd is None or not len(vd):
        return None
    v = np.asarray(vd, dtype=float) - (np.asarray(vs, dtype=float) if vs is not None else 0.0)
    v = v[np.isfinite(v)]
    if not len(v) or abs(v[0]) < 1e-9 or np.ptp(v) > 1e-8:
        return None
    return float(v[0])


def overlay_series(path: Path) -> list[dict]:
    return [{"label": label, "x_name": xn, "y_name": yn, "x": _list(x), "y": _list(y)}
            for label, xn, yn, x, y in sv.read_overlay_csv(path)]


def _list(a) -> list:
    return [None if not math.isfinite(float(v)) else float(v) for v in np.asarray(a, dtype=float)]
