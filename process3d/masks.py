"""GDS mask layers of a 3D device window: polygons, column coverage, grid anchors.

A 3D device in a devices file (layout/devices.json) names a GDS cell and a rectangular
window instead of a cutline:

    "nmos_3d": {"cell": "NMOS_2X2", "window": [[0, -1.6], [10.15, 2.4]]}

Coordinates inside process3d are relative to the window's lower-left corner: x = GDS x - x0,
z = GDS y - y0. Polygons are kept out to PAD um beyond the window, so a grow/shrink/shift
acts on the drawn shapes, not on shapes cut at the window border (a shrink would notch
them there, a grow or shift could not bring in a shape just outside). Column coverage only
tests centres inside the window, so nothing needs clipping afterwards.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "suprem4" / "tools"))
import maskdeck  # noqa: E402  (mask card syntax shared with the 2D renderer)

PAD = 5.0  # um kept around the window for grow / shrink / shift / halo
GDS_PRECISION = 1e-6  # um: gdstk rounds polygon operations to 1 nm by default


@dataclass
class Layout3D:
    """Mask polygons of one device window, in window coordinates (um)."""
    width_x: float
    width_z: float
    polygons: dict = field(default_factory=dict)   # mask name -> [ndarray (n, 2)]
    labels: dict = field(default_factory=dict)     # text -> (mask name, (x, z))
    origin: tuple = (0.0, 0.0)                     # GDS coordinates of the window corner
    source: str = ""

    def drawn(self, name: str):
        if name not in self.polygons:
            raise ValueError(f"mask {name} is not defined by a `mask name=` card")
        return self.polygons[name]


def load_layout3d(devices_file, device: str, layer_map: dict) -> Layout3D:
    """Every mapped GDS layer of `device`'s cell, clipped to its window plus PAD."""
    import gdstk

    devices_file = Path(devices_file)
    data = json.loads(devices_file.read_text())
    devices = data.get("devices") or {}
    if device not in devices:
        raise ValueError(f"{devices_file}: no device {device!r} (have {', '.join(devices)})")
    spec = devices[device]
    if "window" not in spec:
        raise ValueError(f"{devices_file}: 3D device {device} needs \"window\": [[x0, y0], [x1, y1]]")
    (x0, y0), (x1, y1) = spec["window"]
    x0, x1 = sorted((float(x0), float(x1)))
    y0, y1 = sorted((float(y0), float(y1)))
    gds = devices_file.parent / (spec.get("gds") or data.get("gds") or "")
    library = gdstk.read_gds(str(gds), unit=1e-6)
    cells = {cell.name: cell for cell in library.cells}
    name = spec.get("cell") or library.top_level()[0].name
    if name not in cells:
        raise ValueError(f"{gds.name}: no cell {name!r}")
    cell = cells[name]
    box = gdstk.rectangle((x0 - PAD, y0 - PAD), (x1 + PAD, y1 + PAD))
    layout = Layout3D(x1 - x0, y1 - y0, origin=(x0, y0),
                      source=f"{gds.name}:{name} window ({x0}, {y0})-({x1}, {y1})")
    by_pair = {}
    for mask, (layer, datatype) in layer_map.items():
        polys = cell.get_polygons(layer=layer, datatype=datatype)
        clipped = gdstk.boolean(polys, box, "and", precision=GDS_PRECISION) if polys else []
        layout.polygons[mask] = [p.points - (x0, y0) for p in clipped]
        by_pair[(layer, datatype)] = mask
    for label in cell.get_labels():
        mask = by_pair.get((label.layer, label.texttype))
        if mask is not None:
            lx, ly = label.origin
            if x0 <= lx <= x1 and y0 <= ly <= y1:
                layout.labels[label.text] = (mask, (lx - x0, ly - y0))
    return layout


def transformed(polys, *, grow: float = 0.0, shrink: float = 0.0,
                shift_x: float = 0.0, shift_z: float = 0.0):
    """Grow / shrink (um per side, square corners) and shift drawn polygons. Touching
    shapes are united first, so a shrink does not open a slit between them. gdstk is
    needed only for a grow or shrink (a synthetic layout without it can still shift)."""
    polys = [np.asarray(p, float) + (shift_x, shift_z) for p in polys]
    d = grow - shrink
    if abs(d) > 1e-12 and polys:
        import gdstk

        polys = [p.points for p in gdstk.offset([gdstk.Polygon(p) for p in polys], d,
                                                join="miter", use_union=True, precision=GDS_PRECISION)]
    return polys


def coverage(polys, xc: np.ndarray, zc: np.ndarray) -> np.ndarray:
    """Boolean (nx, nz): column centres inside any polygon."""
    out = np.zeros((len(xc), len(zc)), bool)
    if not polys:
        return out
    X, Z = np.meshgrid(xc, zc, indexing="ij")
    px, pz = X.ravel(), Z.ravel()
    inside = np.zeros(px.shape, bool)
    for poly in polys:
        p = np.asarray(poly, float)
        # bounding-box prefilter: only the points that can be inside
        cand = ((px >= p[:, 0].min()) & (px <= p[:, 0].max())
                & (pz >= p[:, 1].min()) & (pz <= p[:, 1].max()) & ~inside)
        if not cand.any():
            continue
        idx = np.nonzero(cand)[0]
        inside[idx] |= _inside_points(p, px[idx], pz[idx])
    return inside.reshape(X.shape)


def _inside_points(p, px, pz):
    """Even-odd ray cast of points (px, pz) against polygon p (vectorised over points)."""
    xi, zi = p[:, 0], p[:, 1]
    xj, zj = np.roll(xi, 1), np.roll(zi, 1)
    hit = np.zeros(px.shape, bool)
    for a, b, c, d in zip(xi, zi, xj, zj):
        if b == d:
            continue
        hit ^= ((b > pz) != (d > pz)) & (px < (c - a) * (pz - b) / (d - b) + a)
    return hit


def edge_anchors(polys, width_x: float, width_z: float, spacing: float):
    """(x anchors, z anchors): every polygon vertex coordinate inside the window."""
    ax, az = [], []
    for p in polys:
        for x, z in np.asarray(p, float):
            if 1e-9 < x < width_x - 1e-9:
                ax.append((float(x), spacing))
            if 1e-9 < z < width_z - 1e-9:
                az.append((float(z), spacing))
    return ax, az


def signed_distance(polys, xc: np.ndarray, zc: np.ndarray) -> np.ndarray:
    """(nx, nz): distance (um) of every column centre from the edge of the drawn shapes,
    negative inside. The shapes are united first, so an edge two of them share is none."""
    if not polys:
        return np.full((len(xc), len(zc)), np.inf)
    if len(polys) > 1:
        import gdstk

        polys = [p.points for p in gdstk.boolean([gdstk.Polygon(p) for p in polys], [], "or",
                                                 precision=GDS_PRECISION)]
    X, Z = np.meshgrid(xc, zc, indexing="ij")
    best = np.full(X.shape, np.inf)
    for poly in polys:
        p = np.asarray(poly, float)
        for (ax, az), (bx, bz) in zip(p, np.roll(p, -1, axis=0)):
            dx, dz = bx - ax, bz - az
            L2 = dx * dx + dz * dz
            if L2 <= 0:
                continue
            t = np.clip(((X - ax) * dx + (Z - az) * dz) / L2, 0.0, 1.0)
            best = np.minimum(best, np.hypot(X - ax - t * dx, Z - az - t * dz))
    return np.where(coverage(polys, xc, zc), -best, best)
