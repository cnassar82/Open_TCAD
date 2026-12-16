"""Zero-dependency, offline, GPU-accelerated WebGL2 3D TCAD viewer.

Serves a self-contained HTML5 + WebGL2 application over localhost with:
- Smooth 60 FPS GPU orbit (left-drag), pan (right-drag / Shift+drag), zoom (scroll)
- 1-click camera presets (Iso, Front X-Y, Side Z-Y, Top X-Z, Reset)
- Live 60 FPS GPU clipping planes (X, Y, Z min/max cutaway sliders)
- Per-material visibility & opacity (e.g., fade/hide SiO2 to inspect Si + PolySi)
- Field selector (Material, Net Doping, Donor, Acceptor, potential, electrons, holes...)
  with log10, abs, auto/manual scale, and live Viridis/coolwarm colorbar
- Mirror Z=0 symmetry toggle and Wireframe overlay
- Exact 2D planar slice panel (Z/X/Y cut) rendered on demand via `/api/slice`
"""
from __future__ import annotations

import base64
import http.server
import io
import json
import os
import socketserver
import threading
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

_ACTIVE_SERVER: socketserver.TCPServer | None = None
_ACTIVE_LOCK = threading.Lock()


_HEX_SIDES = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def _box_column_surface(pts, hexes, regs):
    """Region surfaces of a mesh of axis-aligned boxes stacked in columns (process3d), or
    None for any other hexahedral mesh.

    Such meshes do not conform across columns: each column has its own depth cells. So
    side walls are drawn only over the depth ranges where the neighbouring column holds a
    different region, and each wall strip is triangulated through every node on its two
    vertical edges (zipper), so the surface is watertight without sliver triangles.
    Horizontal faces are kept when no box of the same region shares them."""
    hexes = np.asarray(hexes, dtype=np.int64)
    regs = np.asarray(regs, dtype=np.int64)
    tol = 1e-6 * max(1.0, float(np.abs(pts).max()))
    q = np.round(pts / tol).astype(np.int64)
    c = q[hexes]                                            # (M, 8, 3)
    lo, hi = c.min(axis=1), c.max(axis=1)
    if not np.all((np.abs(c - lo[:, None, :]) <= 1) | (np.abs(c - hi[:, None, :]) <= 1)):
        return None
    tris: List[Tuple[int, int, int]] = []
    tri_regs: List[int] = []
    # horizontal faces (constant y): vertex matching per region
    sides = np.array(_HEX_SIDES)
    quads = hexes[:, sides].reshape(-1, 4)
    qreg = np.repeat(regs, len(_HEX_SIDES))
    cq = q[quads]
    horiz = np.all(np.abs(cq[:, :, 1] - cq[:, :1, 1]) <= 1, axis=1)
    hq, hr = quads[horiz], qreg[horiz]
    keys = np.column_stack([hr, np.sort(hq, axis=1)])
    _, inv, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    keep = counts[inv.ravel()] == 1
    for quad, r in zip(hq[keep], hr[keep]):
        tris += [(quad[0], quad[1], quad[2]), (quad[0], quad[2], quad[3])]
        tri_regs += [int(r), int(r)]
    # nodes of each region's cells on every vertical corner line (r, x, z), sorted by y. A wall of
    # region r uses r's own nodes only: where regions keep separate nodes at an interface, a node of
    # the other region carries the other material's values (oxide doping on a poly wall)
    lines: Dict[Tuple[int, int, int], Tuple[np.ndarray, np.ndarray]] = {}
    for r in np.unique(regs):
        nodes = np.unique(hexes[regs == r])
        qn = q[nodes]
        order = np.lexsort((qn[:, 1], qn[:, 2], qn[:, 0]))
        qo = qn[order]
        brk = np.nonzero((np.diff(qo[:, 0]) != 0) | (np.diff(qo[:, 2]) != 0))[0] + 1
        for seg in np.split(np.arange(len(order)), brk):
            ys = qo[seg, 1]
            # nodes a rounding apart (cell ends written ~1e-7 um apart) would make
            # hairline triangles with meaningless normals: keep one per height
            first = np.concatenate([[True], np.diff(ys) > 1])
            lines[(int(r), int(qo[seg[0], 0]), int(qo[seg[0], 2]))] = (ys[first], nodes[order[seg]][first])
    # merged y-intervals of each region per column (x0, x1, z0, z1)
    cols: Dict[Tuple[int, int, int, int], Dict[int, List[List[int]]]] = {}
    for k in np.lexsort((lo[:, 1], hi[:, 2], lo[:, 2], hi[:, 0], lo[:, 0])):
        key = (int(lo[k, 0]), int(hi[k, 0]), int(lo[k, 2]), int(hi[k, 2]))
        ivs = cols.setdefault(key, {}).setdefault(int(regs[k]), [])
        if ivs and lo[k, 1] - ivs[-1][1] <= 1:
            ivs[-1][1] = max(ivs[-1][1], int(hi[k, 1]))
        else:
            ivs.append([int(lo[k, 1]), int(hi[k, 1])])
    by_x0 = {(k[0], k[2], k[3]): k for k in cols}
    by_x1 = {(k[1], k[2], k[3]): k for k in cols}
    by_z0 = {(k[0], k[1], k[2]): k for k in cols}
    by_z1 = {(k[0], k[1], k[3]): k for k in cols}

    def uncovered(nb, r, y0, y1):
        out, cur = [], y0
        for a, b in (cols[nb].get(r, ()) if nb is not None else ()):
            if b <= cur + 1 or a >= y1 - 1:
                continue
            if a > cur + 1:
                out.append((cur, a))
            cur = max(cur, b)
            if cur >= y1 - 1:
                break
        if cur < y1 - 1:
            out.append((cur, y1))
        return out

    def chain(line, y0, y1):
        ys, ids = lines[line]
        i0, i1 = np.searchsorted(ys, y0 - 1), np.searchsorted(ys, y1 + 1, side="right")
        return ys[i0:i1], ids[i0:i1]

    def strip(la, lb, y0, y1, r):
        ya, ia = chain(la, y0, y1)
        yb, ib = chain(lb, y0, y1)
        if len(ia) < 1 or len(ib) < 1 or len(ia) + len(ib) < 3:
            return
        i = j = 0
        while i < len(ia) - 1 or j < len(ib) - 1:
            if j >= len(ib) - 1 or (i < len(ia) - 1 and ya[i + 1] <= yb[j + 1]):
                tris.append((ia[i], ib[j], ia[i + 1])); i += 1
            else:
                tris.append((ia[i], ib[j], ib[j + 1])); j += 1
            tri_regs.append(r)

    for k in range(len(hexes)):
        x0, y0, z0 = (int(v) for v in lo[k])
        x1, y1, z1 = (int(v) for v in hi[k])
        r = int(regs[k])
        for nb, la, lb in ((by_x1.get((x0, z0, z1)), (r, x0, z0), (r, x0, z1)),
                           (by_x0.get((x1, z0, z1)), (r, x1, z0), (r, x1, z1)),
                           (by_z1.get((x0, x1, z0)), (r, x0, z0), (r, x1, z0)),
                           (by_z0.get((x0, x1, z1)), (r, x0, z1), (r, x1, z1))):
            for a, b in uncovered(nb, r, y0, y1):
                strip(la, lb, a, b, r)
    return np.array(tris, dtype=np.int64).reshape(-1, 3), np.array(tri_regs, dtype=np.int64)


def _build_mesh_payload(s3d) -> Dict[str, Any]:
    """Extract exposed per-region triangle meshes + nodal fields into compact base64 Float32 arrays."""
    pts = s3d.points  # (N, 3) in (x, y, z) um
    prism_sides = [(0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)]
    tet_sides = [(0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)]

    # Count faces per region -> exposed faces of each region
    face_map: Dict[Tuple[int, Tuple[int, ...]], Tuple[int, ...] | None] = {}
    for i in range(len(s3d.prisms)):
        ns = s3d.prisms[i]
        r = int(s3d.prism_regions[i])
        for sd in prism_sides:
            verts = tuple(int(ns[k]) for k in sd)
            key = (r, tuple(sorted(verts)))
            face_map[key] = None if key in face_map else verts
    for i in range(len(s3d.tets)):
        ns = s3d.tets[i]
        r = int(s3d.tet_regions[i])
        for sd in tet_sides:
            verts = tuple(int(ns[k]) for k in sd)
            key = (r, tuple(sorted(verts)))
            face_map[key] = None if key in face_map else verts

    # Group triangles by region, storing flat vertex positions, normals, and original node IDs
    region_tris: Dict[int, List[Tuple[int, int, int]]] = {}
    for (r, _), verts in face_map.items():
        if verts is None:
            continue
        lst = region_tris.setdefault(r, [])
        if len(verts) == 3:
            lst.append((verts[0], verts[1], verts[2]))
        else:
            lst.append((verts[0], verts[1], verts[2]))
            lst.append((verts[0], verts[2], verts[3]))

    # Hexahedra (process3d structures): exposed quads per region, vectorised (VTK corner
    # order: 0-1-2-3 one face, 4-5-6-7 the opposite one)
    hexes = getattr(s3d, "hexes", None)
    if hexes is not None and len(hexes):
        surf = _box_column_surface(pts, hexes, s3d.hex_regions)
        if surf is None:                                  # general hex mesh: vertex matching
            quads = np.asarray(hexes, dtype=np.int64)[:, np.array(_HEX_SIDES)].reshape(-1, 4)
            regs = np.repeat(np.asarray(s3d.hex_regions, dtype=np.int64), len(_HEX_SIDES))
            keys = np.column_stack([regs, np.sort(quads, axis=1)])
            _, inv, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
            exposed = counts[inv.ravel()] == 1
            quads, regs = quads[exposed], regs[exposed]
            tris = np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])
            tri_regs = np.concatenate([regs, regs])
        else:
            tris, tri_regs = surf
        for r in np.unique(tri_regs):
            region_tris.setdefault(int(r), []).extend(map(tuple, tris[tri_regs == r].tolist()))

    # Transform to display coords (X, -Y, Z) so +Y depth points downward and Y-up is standard WebGL
    bx, by, bz = s3d.bounds
    cx = 0.5 * (bx[0] + bx[1])
    cy = 0.5 * (by[0] + by[1])
    cz = 0.5 * (bz[0] + bz[1])

    mat_defaults = {
        "silicon": [0.56, 0.58, 0.62, 1.0],
        "si": [0.56, 0.58, 0.62, 1.0],
        "oxide": [0.22, 0.52, 0.88, 0.28],
        "sio2": [0.22, 0.52, 0.88, 0.28],
        "ox": [0.22, 0.52, 0.88, 0.28],
        "nitride": [0.20, 0.70, 0.36, 0.70],
        "si3n4": [0.20, 0.70, 0.36, 0.70],
        "oxni": [0.20, 0.70, 0.36, 0.70],
        "poly": [0.85, 0.22, 0.20, 1.0],
        "polysi": [0.85, 0.22, 0.20, 1.0],
        "npolysi": [0.85, 0.22, 0.20, 1.0],
        "ppolysi": [0.85, 0.22, 0.20, 1.0],
        "aluminum": [0.78, 0.80, 0.84, 1.0],
        "elec": [0.78, 0.80, 0.84, 1.0],
    }

    regions_out = []
    field_names = list(s3d.point_fields.keys())
    n_hex = int(len(getattr(s3d, "hexes", ())))
    for rid in sorted(region_tris):
        tris = np.array(region_tris[rid], dtype=np.int32)  # (T, 3)
        flat_idx = tris.reshape(-1)  # (3T,)
        # Display coordinates: (x, -y, z)
        p_raw = pts[flat_idx]
        pos = np.column_stack([p_raw[:, 0], -p_raw[:, 1], p_raw[:, 2]]).astype(np.float32)

        # Flat per-triangle normals for crisp CAD shading
        p0 = pos[0::3]
        p1 = pos[1::3]
        p2 = pos[2::3]
        p64 = pts[flat_idx] * np.array([1.0, -1.0, 1.0])   # normals in float64: thin
        nrm = np.cross(p64[1::3] - p64[0::3], p64[2::3] - p64[0::3])  # slivers stay exact
        nlen = np.linalg.norm(nrm, axis=1, keepdims=True)
        nrm = np.where(nlen > 1e-12, nrm / np.maximum(nlen, 1e-12), np.array([[0.0, 1.0, 0.0]], dtype=np.float32))
        nrm_flat = np.repeat(nrm.astype(np.float32), 3, axis=0)

        # Flag triangles sitting on symmetry plane z=0 (so Mirror Z=0 hides internal seam)
        z_flat = p_raw[:, 2].reshape(-1, 3)
        on_z0 = np.all(np.abs(z_flat) < 1e-6, axis=1)
        z0_flag = np.repeat(on_z0.astype(np.float32), 3)

        reg_obj = s3d.regions.get(rid)
        mname = reg_obj.material if reg_obj else f"region_{rid}"
        rgba = mat_defaults.get(mname.lower(), [0.6, 0.6, 0.6, 1.0])

        fields_b64 = {}
        for fn in field_names:
            vals = s3d.point_fields[fn][flat_idx].astype(np.float32)
            fields_b64[fn] = base64.b64encode(vals.tobytes()).decode("ascii")

        regions_out.append(
            {
                "id": rid,
                "name": mname,
                "rgba": rgba,
                "n_verts": int(len(flat_idx)),
                "pos_b64": base64.b64encode(pos.tobytes()).decode("ascii"),
                "nrm_b64": base64.b64encode(nrm_flat.tobytes()).decode("ascii"),
                "z0_b64": base64.b64encode(z0_flag.tobytes()).decode("ascii"),
                "fields_b64": fields_b64,
            }
        )

    return {
        "name": s3d.path.name,
        "bounds": {"x": list(bx), "y": list(by), "z": list(bz)},
        "center": [cx, -cy, cz],
        "fields": ["Material"] + field_names,
        "n_points": int(len(pts)),
        "n_prisms": int(len(s3d.prisms)),
        "n_tets": int(len(s3d.tets)),
        "n_hexes": int(len(getattr(s3d, "hexes", ()))),
        # mirror only for 2.5D half-domain extrusions; process3d hex windows are not symmetric
        "default_mirror_z": bool(abs(bz[0]) < 1e-6 and bz[1] > 0.0 and not n_hex),
        # process structures carry a deep substrate: open on the top part
        "default_depth": float(by[0] + min(by[1] - by[0], max(1.0, 0.3 * max(bx[1] - bx[0], bz[1] - bz[0]))))
        if n_hex else float(by[1]),
        "regions": regions_out,
    }


def _render_slice_png(s3d, axis: str, pos: float, field: str, log10: bool, abs_first: bool, mesh: bool) -> bytes:
    """Render an exact 2D planar slice to PNG bytes using the existing 2D viewer routines."""
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.figure import Figure
    import matplotlib.tri as mtri

    try:
        from suprem_viewer import suprem_viewer as sv, viewer_3d as v3d
    except ImportError:
        import suprem_viewer as sv, viewer_3d as v3d

    s2d, labels = v3d.slice_plane(s3d, axis, pos, sv.SupremStructure)
    triang = mtri.Triangulation(s2d.points[:, 0], s2d.points[:, 1], s2d.triangles)
    fig = Figure(figsize=(7.6, 5.2), dpi=130, layout="constrained")
    ax = fig.add_subplot(111)

    values = sv.scalar_values(s2d, field)
    values, title_field = sv.field_display_values(s2d, values, field, log10, abs_first=abs_first)
    if field == "Material":
        cmap = matplotlib.colormaps["tab20"].resampled(max(len(sv.material_entries(s2d)), 1))
        ax.tripcolor(
            triang,
            facecolors=values,
            shading="flat",
            edgecolors="k" if mesh else "none",
            linewidth=0.15,
            cmap=cmap,
            vmin=-0.5,
            vmax=max(len(sv.material_entries(s2d)) - 0.5, 0.5),
        )
        sv.add_material_legend(ax, s2d, cmap)
    else:
        colours = sv.field_colour_map(values, field, log10, abs_first, None, None)
        artist = ax.tripcolor(
            triang,
            facecolors=colours.values,
            shading="flat",
            edgecolors="k" if mesh else "none",
            linewidth=0.12,
            cmap=colours.cmap,
            vmin=colours.vmin,
            vmax=colours.vmax,
        )
        sv.draw_smooth_field(ax, s2d, field, colours, log10, abs_first, limits=artist.get_clim())
        sv.add_field_colorbar(fig, ax, artist, colours, title_field)
        if mesh:
            ax.triplot(triang, color="k", linewidth=0.1, alpha=0.35)

    ax.set_xlabel(labels[0])
    ax.set_ylabel(labels[1])
    ax.set_title(f"{s3d.path.name} — {axis.upper()} = {pos:.4g} µm ({title_field})")
    ax.set_aspect("equal", adjustable="datalim")
    if axis.lower() != "y":
        ax.invert_yaxis()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130)
    return buf.getvalue()


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Open TCAD 2.5D Viewer</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
  body { display: flex; height: 100vh; overflow: hidden; background: #12161f; color: #e6ecf5; }
  #sidebar { width: 310px; min-width: 280px; background: #1a202c; border-right: 1px solid #2d3748; display: flex; flex-direction: column; overflow-y: auto; padding: 14px; gap: 12px; }
  h1 { font-size: 15px; font-weight: 600; color: #f7fafc; letter-spacing: 0.2px; }
  .meta { font-size: 11.5px; color: #94a3b8; margin-top: 2px; }
  .card { background: #222938; border: 1px solid #2f3a4f; border-radius: 8px; padding: 10px 11px; display: flex; flex-direction: column; gap: 8px; }
  .card h2 { font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.6px; color: #94a3b8; font-weight: 600; }
  .row { display: flex; align-items: center; gap: 8px; font-size: 12.5px; }
  .row label { white-space: nowrap; }
  select, input[type=number] { background: #151a24; color: #e6ecf5; border: 1px solid #39465e; border-radius: 5px; padding: 4px 7px; font-size: 12.5px; }
  select { flex: 1; }
  input[type=range] { flex: 1; accent-color: #38bdf8; cursor: pointer; }
  .val { width: 52px; text-align: right; font-variant-numeric: tabular-nums; font-size: 12px; color: #cbd5e1; }
  .btn-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px; }
  button { background: #2d3748; color: #e2e8f0; border: 1px solid #41506b; border-radius: 5px; padding: 5px 8px; font-size: 12px; cursor: pointer; transition: background 0.12s; }
  button:hover { background: #3b4963; }
  button.primary { background: #0284c7; border-color: #0ea5e9; color: #fff; font-weight: 600; }
  button.primary:hover { background: #0369a1; }
  .mat-row { display: flex; align-items: center; gap: 7px; font-size: 12px; }
  .swatch { width: 12px; height: 12px; border-radius: 3px; border: 1px solid rgba(255,255,255,0.25); flex-shrink: 0; }
  #main { flex: 1; position: relative; display: flex; flex-direction: column; }
  #glcanvas { width: 100%; height: 100%; display: block; cursor: grab; }
  #glcanvas:active { cursor: grabbing; }
  #hud { position: absolute; left: 14px; bottom: 12px; background: rgba(18,22,31,0.78); backdrop-filter: blur(6px); border: 1px solid #2d3748; border-radius: 6px; padding: 6px 10px; font-size: 11.5px; color: #cbd5e1; pointer-events: none; }
  #colorbar { position: absolute; right: 16px; top: 16px; background: rgba(18,22,31,0.82); border: 1px solid #2d3748; border-radius: 7px; padding: 8px 10px; display: none; flex-direction: column; align-items: center; gap: 4px; }
  #cb-title { font-size: 11px; color: #e2e8f0; font-weight: 600; }
  #cb-wrap { display: flex; gap: 6px; align-items: stretch; }
  #cb-grad { width: 16px; height: 160px; border-radius: 3px; border: 1px solid #475569; }
  #cb-labels { display: flex; flex-direction: column; justify-content: space-between; font-size: 10.5px; color: #cbd5e1; font-variant-numeric: tabular-nums; }
  #slice-modal { position: absolute; inset: 24px; background: #1a202c; border: 1px solid #475569; border-radius: 10px; display: none; flex-direction: column; z-index: 20; box-shadow: 0 20px 50px rgba(0,0,0,0.65); }
  #slice-hdr { display: flex; justify-content: space-between; align-items: center; padding: 10px 14px; border-bottom: 1px solid #2d3748; font-size: 13px; font-weight: 600; }
  #slice-body { flex: 1; display: flex; align-items: center; justify-content: center; padding: 12px; overflow: auto; background: #fff; border-radius: 0 0 10px 10px; }
  #slice-img { max-width: 100%; max-height: 100%; }
</style>
</head>
<body>
<div id="sidebar">
  <div>
    <h1 id="title">Open TCAD 2.5D Viewer</h1>
    <div class="meta" id="meta">Loading 2.5D mesh…</div>
  </div>

  <div class="card">
    <h2>Camera</h2>
    <div class="btn-grid">
      <button onclick="setView(26,-52)">Iso</button>
      <button onclick="setView(0,-90)">Front X-Y</button>
      <button onclick="setView(0,0)">Side Z-Y</button>
      <button onclick="setView(89,-90)">Top X-Z</button>
      <button onclick="setView(26,38)">Iso Back</button>
      <button onclick="resetCamera()">Reset</button>
    </div>
    <div class="row">
      <label><input type="checkbox" id="mirrorZ"> Mirror Z=0</label>
      <label><input type="checkbox" id="wireframe"> Mesh</label>
    </div>
  </div>

  <div class="card">
    <h2>Field &amp; Colormap</h2>
    <div class="row">
      <select id="fieldSel"></select>
    </div>
    <div class="row">
      <label><input type="checkbox" id="log10"> log10</label>
      <label><input type="checkbox" id="absVal"> abs</label>
      <label><input type="checkbox" id="fadeOx" checked> Fade Oxide</label>
    </div>
  </div>

  <div class="card">
    <h2>Live 2.5D Cutaway (GPU 60 FPS)</h2>
    <div class="row"><label style="width:28px">X ≤</label><input type="range" id="cutX" step="any"><span class="val" id="cutXVal"></span></div>
    <div class="row"><label style="width:28px">Y ≥</label><input type="range" id="cutY" step="any"><span class="val" id="cutYVal"></span></div>
    <div class="row"><label style="width:28px">Y ≤</label><input type="range" id="cutYb" step="any"><span class="val" id="cutYbVal"></span></div>
    <div class="row"><label style="width:28px">Z ≤</label><input type="range" id="cutZ" step="any"><span class="val" id="cutZVal"></span></div>
    <button onclick="resetCuts()">Reset 2.5D Cuts</button>
  </div>

  <div class="card">
    <h2>2D Planar Slice</h2>
    <div class="row">
      <select id="sliceAxis">
        <option value="x">X cut (Z-Y width)</option>
        <option value="z">Z cut (X-Y channel)</option>
        <option value="y">Y cut (X-Z top-down)</option>
      </select>
    </div>
    <div class="row">
      <input type="range" id="slicePos" step="any">
      <span class="val" id="slicePosVal"></span>
    </div>
    <div class="row">
      <label><input type="checkbox" id="showSlicePlane" checked> Show cut plane in 2.5D</label>
    </div>
    <button class="primary" onclick="open2DSlice()">Show 2D Slice</button>
  </div>

  <div class="card">
    <h2>Materials</h2>
    <div id="matList"></div>
  </div>
</div>

<div id="main">
  <canvas id="glcanvas"></canvas>
  <div id="colorbar">
    <div id="cb-title">Field</div>
    <div id="cb-wrap">
      <div id="cb-grad"></div>
      <div id="cb-labels"><span id="cb-max">1</span><span id="cb-mid">0.5</span><span id="cb-min">0</span></div>
    </div>
  </div>
  <div id="hud">Left-drag: Rotate &nbsp;|&nbsp; Right-drag / Shift+drag: Pan &nbsp;|&nbsp; Scroll: Zoom &nbsp;|&nbsp; Double-click: Reset</div>
  <div id="slice-modal">
    <div id="slice-hdr">
      <span id="slice-title">2D Planar Slice</span>
      <button onclick="document.getElementById('slice-modal').style.display='none'">Close ✕</button>
    </div>
    <div id="slice-body"><img id="slice-img" alt="2D Slice"></div>
  </div>
</div>

<script>
// Compact Viridis LUT (16 stops)
const VIRIDIS = [
  [0.267,0.005,0.329],[0.283,0.141,0.458],[0.254,0.265,0.530],[0.207,0.372,0.553],
  [0.164,0.471,0.558],[0.128,0.567,0.551],[0.135,0.659,0.518],[0.267,0.749,0.441],
  [0.478,0.821,0.318],[0.741,0.873,0.150],[0.993,0.906,0.144]
];
function viridisColor(t) {
  t = Math.max(0, Math.min(1, t));
  const x = t * (VIRIDIS.length - 1);
  const i = Math.min(VIRIDIS.length - 2, Math.floor(x));
  const f = x - i;
  const a = VIRIDIS[i], b = VIRIDIS[i+1];
  return [a[0]+f*(b[0]-a[0]), a[1]+f*(b[1]-a[1]), a[2]+f*(b[2]-a[2])];
}
document.getElementById("cb-grad").style.background =
  "linear-gradient(to top," + VIRIDIS.map(c => `rgb(${Math.round(c[0]*255)},${Math.round(c[1]*255)},${Math.round(c[2]*255)})`).join(",") + ")";

function b64ToF32(b64) {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Float32Array(bytes.buffer);
}

// Minimal mat4 math
function mat4Mul(a, b) {
  const o = new Float32Array(16);
  for (let c = 0; c < 4; c++)
    for (let r = 0; r < 4; r++)
      o[c*4+r] = a[r]*b[c*4] + a[4+r]*b[c*4+1] + a[8+r]*b[c*4+2] + a[12+r]*b[c*4+3];
  return o;
}
function mat4Persp(fovy, aspect, near, far) {
  const f = 1 / Math.tan(fovy / 2), nf = 1 / (near - far);
  const o = new Float32Array(16);
  o[0] = f / aspect; o[5] = f; o[10] = (far + near) * nf; o[11] = -1; o[14] = 2 * far * near * nf;
  return o;
}
function mat4LookAt(eye, target, up) {
  let zx = eye[0]-target[0], zy = eye[1]-target[1], zz = eye[2]-target[2];
  let rl = 1 / Math.hypot(zx, zy, zz); zx *= rl; zy *= rl; zz *= rl;
  let xx = up[1]*zz - up[2]*zy, xy = up[2]*zx - up[0]*zz, xz = up[0]*zy - up[1]*zx;
  rl = 1 / Math.hypot(xx, xy, xz); xx *= rl; xy *= rl; xz *= rl;
  let yx = zy*xz - zz*xy, yy = zz*xx - zx*xz, yz = zx*xy - zy*xx;
  return new Float32Array([
    xx, yx, zx, 0,
    xy, yy, zy, 0,
    xz, yz, zz, 0,
    -(xx*eye[0]+xy*eye[1]+xz*eye[2]),
    -(yx*eye[0]+yy*eye[1]+yz*eye[2]),
    -(zx*eye[0]+zy*eye[1]+zz*eye[2]),
    1
  ]);
}

const canvas = document.getElementById("glcanvas");
const gl = canvas.getContext("webgl2", { antialias: true, alpha: false });
if (!gl) { alert("WebGL2 is required for the interactive 3D viewer."); }

const VS = `#version 300 es
precision highp float;
layout(location=0) in vec3 aPos;
layout(location=1) in vec3 aNrm;
layout(location=2) in float aVal;
layout(location=3) in float aZ0;
uniform mat4 uMVP;
uniform float uMirrorSign;
out vec3 vWorld;
out vec3 vNrm;
out float vVal;
out float vZ0;
void main() {
  vec3 p = vec3(aPos.x, aPos.y, aPos.z * uMirrorSign);
  vec3 n = vec3(aNrm.x, aNrm.y, aNrm.z * uMirrorSign);
  vWorld = p;
  vNrm = normalize(n);
  vVal = aVal;
  vZ0 = aZ0;
  gl_Position = uMVP * vec4(p, 1.0);
}`;

const FS = `#version 300 es
precision highp float;
in vec3 vWorld;
in vec3 vNrm;
in float vVal;
in float vZ0;
uniform vec3 uClipMax;   // (xMax, -yMin, zMax)
uniform float uYBottom;  // -yMax
uniform float uClipTol;  // cuts resting on a domain face must not nibble it (float32)
uniform float uUseScalar;
uniform vec4 uMatColor;
uniform float uMinVal;
uniform float uMaxVal;
uniform float uHideZ0;
uniform float uWire;
uniform float uAlpha;
uniform float uSigned;
out vec4 fragColor;

// signed doping: blue (acceptor) - light grey (|N| small) - red (donor), as the 2D viewer
vec3 diverging(float t) {
  t = clamp(t, 0.0, 1.0);
  const vec3 b = vec3(0.12, 0.30, 0.78);
  const vec3 w = vec3(0.86, 0.86, 0.86);
  const vec3 r = vec3(0.78, 0.14, 0.12);
  return t < 0.5 ? mix(b, w, t * 2.0) : mix(w, r, (t - 0.5) * 2.0);
}

vec3 viridis(float t) {
  t = clamp(t, 0.0, 1.0);
  const vec3 c0 = vec3(0.267, 0.005, 0.329);
  const vec3 c1 = vec3(0.229, 0.322, 0.546);
  const vec3 c2 = vec3(0.128, 0.567, 0.551);
  const vec3 c3 = vec3(0.369, 0.789, 0.383);
  const vec3 c4 = vec3(0.993, 0.906, 0.144);
  if (t < 0.25) return mix(c0, c1, t * 4.0);
  if (t < 0.50) return mix(c1, c2, (t - 0.25) * 4.0);
  if (t < 0.75) return mix(c2, c3, (t - 0.50) * 4.0);
  return mix(c3, c4, (t - 0.75) * 4.0);
}

void main() {
  if (uHideZ0 > 0.5 && vZ0 > 0.5) discard;
  if (vWorld.x > uClipMax.x + uClipTol) discard;
  if (vWorld.y > uClipMax.y + uClipTol) discard;
  if (vWorld.y < uYBottom - uClipTol) discard;
  if (abs(vWorld.z) > uClipMax.z + uClipTol) discard;
  if (uWire > 0.5) {
    fragColor = vec4(0.08, 0.10, 0.14, 0.45);
    return;
  }
  float tt = (vVal - uMinVal) / max(uMaxVal - uMinVal, 1e-12);
  vec3 base = uUseScalar > 0.5
    ? (uSigned > 0.5 ? diverging(tt) : viridis(tt))
    : uMatColor.rgb;
  vec3 n = gl_FrontFacing ? vNrm : -vNrm;
  vec3 l1 = normalize(vec3(0.55, 0.80, 0.45));
  vec3 l2 = normalize(vec3(-0.6, 0.3, -0.7));
  float diff = 0.32 + 0.52 * max(dot(n, l1), 0.0) + 0.22 * max(dot(n, l2), 0.0);
  fragColor = vec4(base * diff, uAlpha);
}`;

function compile(type, src) {
  const s = gl.createShader(type);
  gl.shaderSource(s, src); gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
  return s;
}
const prog = gl.createProgram();
gl.attachShader(prog, compile(gl.VERTEX_SHADER, VS));
gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, FS));
gl.linkProgram(prog);
const U = {};
["uMVP","uMirrorSign","uClipMax","uUseScalar","uMatColor","uMinVal","uMaxVal","uHideZ0","uWire","uAlpha","uSigned","uYBottom","uClipTol"].forEach(k => U[k] = gl.getUniformLocation(prog, k));

// Simple unclipped overlay shader for the 3D cut-plane indicator + border
const PVS = `#version 300 es
precision highp float;
layout(location=0) in vec3 aPos;
uniform mat4 uMVP;
void main() { gl_Position = uMVP * vec4(aPos, 1.0); }`;
const PFS = `#version 300 es
precision highp float;
uniform vec4 uColor;
out vec4 fragColor;
void main() { fragColor = uColor; }`;
const planeProg = gl.createProgram();
gl.attachShader(planeProg, compile(gl.VERTEX_SHADER, PVS));
gl.attachShader(planeProg, compile(gl.FRAGMENT_SHADER, PFS));
gl.linkProgram(planeProg);
const uPlaneMVP = gl.getUniformLocation(planeProg, "uMVP");
const uPlaneCol = gl.getUniformLocation(planeProg, "uColor");
const planeVao = gl.createVertexArray();
const planeBuf = gl.createBuffer();
gl.bindVertexArray(planeVao);
gl.bindBuffer(gl.ARRAY_BUFFER, planeBuf);
gl.enableVertexAttribArray(0);
gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
gl.bindVertexArray(null);

let DATA = null;
let REGIONS = [];
let cam = { elev: 26, azim: -52, dist: 3.0, target: [0,0,0], defaultDist: 3.0, defaultTarget: [0,0,0] };
let scalarMin = 0, scalarMax = 1, scalarSigned = 0;
const VIRIDIS_CSS = "linear-gradient(to top," + VIRIDIS.map(c => `rgb(${Math.round(c[0]*255)},${Math.round(c[1]*255)},${Math.round(c[2]*255)})`).join(",") + ")";
const DIVERGING_CSS = "linear-gradient(to top, rgb(31,77,199), rgb(219,219,219), rgb(199,36,31))";
function isNetDoping(f) { return /^net ?doping/i.test(f); }
function isDopingLike(f) { return isNetDoping(f) || /\[cm-3\]|^(nd|na|donor|acceptor)\b/i.test(f); }

function resize() {
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.floor(canvas.clientWidth * dpr);
  canvas.height = Math.floor(canvas.clientHeight * dpr);
  gl.viewport(0, 0, canvas.width, canvas.height);
}
window.addEventListener("resize", () => { resize(); render(); });

function updateScalarBuffers() {
  const field = document.getElementById("fieldSel").value;
  const useLog = document.getElementById("log10").checked;
  const useAbs = document.getElementById("absVal").checked;
  const cb = document.getElementById("colorbar");
  if (field === "Material") {
    cb.style.display = "none";
    render();
    return;
  }
  // Net Doping in log10 without abs: signed decades sign(N) log10(max(|N|, 1)), as the 2D viewer
  const signed = isNetDoping(field) && useLog && !useAbs;
  let mn = Infinity, mx = -Infinity;
  for (const r of REGIONS) {
    const raw = r.rawFields[field];
    const out = new Float32Array(raw.length);
    for (let i = 0; i < raw.length; i++) {
      let v = raw[i];
      if (useAbs) v = Math.abs(v);
      if (signed) v = Math.sign(v) * Math.log10(Math.max(Math.abs(v), 1.0));
      else if (useLog) v = v > 0 ? Math.log10(v) : NaN;
      out[i] = v;
      if (Number.isFinite(v)) { if (v < mn) mn = v; if (v > mx) mx = v; }
    }
    r.dispVals = out;
  }
  if (!Number.isFinite(mn)) { mn = 0; mx = 1; }
  if (signed) { const m = Math.max(Math.abs(mn), Math.abs(mx), 1); mn = -m; mx = m; }
  if (mx <= mn) mx = mn + 1;
  scalarMin = mn; scalarMax = mx; scalarSigned = signed ? 1 : 0;
  document.getElementById("cb-grad").style.background = signed ? DIVERGING_CSS : VIRIDIS_CSS;
  for (const r of REGIONS) {
    const arr = new Float32Array(r.dispVals.length);
    for (let i = 0; i < arr.length; i++) arr[i] = Number.isFinite(r.dispVals[i]) ? r.dispVals[i] : mn;
    gl.bindBuffer(gl.ARRAY_BUFFER, r.valBuf);
    gl.bufferData(gl.ARRAY_BUFFER, arr, gl.STATIC_DRAW);
  }
  cb.style.display = "flex";
  document.getElementById("cb-title").textContent = signed
    ? `${field} (signed log10: + donor, − acceptor)` : (useLog ? `log10(${field})` : field);
  document.getElementById("cb-max").textContent = mx.toPrecision(4);
  document.getElementById("cb-mid").textContent = (0.5*(mn+mx)).toPrecision(4);
  document.getElementById("cb-min").textContent = mn.toPrecision(4);
  render();
}

function render() {
  if (!DATA) return;
  gl.clearColor(0.07, 0.09, 0.12, 1.0);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.enable(gl.DEPTH_TEST);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

  const el = cam.elev * Math.PI / 180;
  const az = cam.azim * Math.PI / 180;
  const eye = [
    cam.target[0] + cam.dist * Math.cos(el) * Math.cos(az),
    cam.target[1] + cam.dist * Math.sin(el),
    cam.target[2] + cam.dist * Math.cos(el) * Math.sin(az)
  ];
  const aspect = Math.max(canvas.width / Math.max(canvas.height, 1), 0.1);
  const proj = mat4Persp(38 * Math.PI / 180, aspect, cam.dist * 0.01, cam.dist * 100);
  const view = mat4LookAt(eye, cam.target, [0, 1, 0]);
  const mvp = mat4Mul(proj, view);

  const cutX = parseFloat(document.getElementById("cutX").value);
  const cutY = parseFloat(document.getElementById("cutY").value);
  const cutZ = parseFloat(document.getElementById("cutZ").value);
  const mirrorZ = document.getElementById("mirrorZ").checked;
  const wire = document.getElementById("wireframe").checked;
  const field = document.getElementById("fieldSel").value;
  const fadeOx = document.getElementById("fadeOx").checked;
  const useScalar = field !== "Material" ? 1.0 : 0.0;

  gl.useProgram(prog);
  gl.uniformMatrix4fv(U.uMVP, false, mvp);
  gl.uniform3f(U.uClipMax, cutX, -cutY, cutZ);
  gl.uniform1f(U.uYBottom, -parseFloat(document.getElementById("cutYb").value));
  { const b = DATA.bounds;
    gl.uniform1f(U.uClipTol, 1e-5 * Math.max(b.x[1]-b.x[0], b.y[1]-b.y[0], b.z[1]-b.z[0])); }
  gl.uniform1f(U.uUseScalar, useScalar);
  gl.uniform1f(U.uSigned, scalarSigned);
  gl.uniform1f(U.uMinVal, scalarMin);
  gl.uniform1f(U.uMaxVal, scalarMax);
  gl.uniform1f(U.uHideZ0, mirrorZ ? 1.0 : 0.0);

  // Draw opaque regions first, translucent oxide last
  const ordered = [...REGIONS].sort((a, b) => (a.isOxide ? 1 : 0) - (b.isOxide ? 1 : 0));
  const signs = mirrorZ ? [1.0, -1.0] : [1.0];

  for (const r of ordered) {
    if (!r.visible) continue;
    const alpha = (r.isOxide && fadeOx) ? 0.22 : r.alpha;
    gl.depthMask(alpha > 0.95);
    gl.bindVertexArray(r.vao);
    gl.uniform4f(U.uMatColor, r.rgba[0], r.rgba[1], r.rgba[2], alpha);
    gl.uniform1f(U.uAlpha, alpha);
    gl.uniform1f(U.uWire, 0.0);
    for (const sgn of signs) {
      gl.uniform1f(U.uMirrorSign, sgn);
      gl.drawArrays(gl.TRIANGLES, 0, r.nVerts);
    }
    if (wire) {
      gl.uniform1f(U.uWire, 1.0);
      for (const sgn of signs) {
        gl.uniform1f(U.uMirrorSign, sgn);
        gl.drawArrays(gl.LINES, 0, r.nVerts);
      }
    }
  }
  gl.depthMask(true);

  // Draw glowing 3D indicator plane for the selected 2D Planar Slice
  if (document.getElementById("showSlicePlane").checked) {
    const ax = document.getElementById("sliceAxis").value;
    const pos = parseFloat(document.getElementById("slicePos").value);
    const b = DATA.bounds;
    const padX = 0.04 * Math.max(b.x[1] - b.x[0], 0.1);
    const padY = 0.04 * Math.max(b.y[1] - b.y[0], 0.1);
    const zLo = mirrorZ ? -b.z[1] : b.z[0];
    const zHi = b.z[1];
    const padZ = 0.04 * Math.max(zHi - zLo, 0.1);
    const x0 = b.x[0] - padX, x1 = b.x[1] + padX;
    const y0 = -b.y[1] - padY, y1 = -b.y[0] + padY; // display Y = -tcadY
    const z0 = zLo - padZ, z1 = zHi + padZ;

    let c0, c1, c2, c3;
    if (ax === "x") {
      c0 = [pos, y0, z0]; c1 = [pos, y1, z0]; c2 = [pos, y1, z1]; c3 = [pos, y0, z1];
    } else if (ax === "y") {
      const py = -pos;
      c0 = [x0, py, z0]; c1 = [x1, py, z0]; c2 = [x1, py, z1]; c3 = [x0, py, z1];
    } else {
      c0 = [x0, y0, pos]; c1 = [x1, y0, pos]; c2 = [x1, y1, pos]; c3 = [x0, y1, pos];
    }
    const quad = new Float32Array([...c0, ...c1, ...c2, ...c0, ...c2, ...c3]);
    const border = new Float32Array([...c0, ...c1, ...c2, ...c3]);

    gl.useProgram(planeProg);
    gl.uniformMatrix4fv(uPlaneMVP, false, mvp);
    gl.bindVertexArray(planeVao);
    gl.bindBuffer(gl.ARRAY_BUFFER, planeBuf);

    // Translucent cyan fill
    gl.depthMask(false);
    gl.bufferData(gl.ARRAY_BUFFER, quad, gl.DYNAMIC_DRAW);
    gl.uniform4f(uPlaneCol, 0.15, 0.85, 1.0, 0.22);
    gl.drawArrays(gl.TRIANGLES, 0, 6);

    // Bright cyan border outline (drawn even through geometry so cut location is unmistakable)
    gl.disable(gl.DEPTH_TEST);
    gl.bufferData(gl.ARRAY_BUFFER, border, gl.DYNAMIC_DRAW);
    gl.uniform4f(uPlaneCol, 0.25, 0.95, 1.0, 0.95);
    gl.drawArrays(gl.LINE_LOOP, 0, 4);
    gl.enable(gl.DEPTH_TEST);
    gl.depthMask(true);
    gl.bindVertexArray(null);
  }
}

// Smooth Orbit + Pan + Zoom mouse interactions
let dragMode = null, lastX = 0, lastY = 0;
canvas.addEventListener("contextmenu", e => e.preventDefault());
canvas.addEventListener("mousedown", e => {
  dragMode = (e.button === 2 || e.shiftKey) ? "pan" : "orbit";
  lastX = e.clientX; lastY = e.clientY;
});
window.addEventListener("mouseup", () => dragMode = null);
window.addEventListener("mousemove", e => {
  if (!dragMode) return;
  const dx = e.clientX - lastX, dy = e.clientY - lastY;
  lastX = e.clientX; lastY = e.clientY;
  if (dragMode === "orbit") {
    cam.azim += dx * 0.45;
    cam.elev = Math.max(-89, Math.min(89, cam.elev + dy * 0.45));
  } else {
    const scale = cam.dist * 0.0018;
    const az = cam.azim * Math.PI / 180, el = cam.elev * Math.PI / 180;
    const rx = -Math.sin(az), rz = Math.cos(az);
    const ux = -Math.sin(el)*Math.cos(az), uy = Math.cos(el), uz = -Math.sin(el)*Math.sin(az);
    cam.target[0] += (-dx * rx + dy * ux) * scale;
    cam.target[1] += (dy * uy) * scale;
    cam.target[2] += (-dx * rz + dy * uz) * scale;
  }
  render();
});
canvas.addEventListener("wheel", e => {
  e.preventDefault();
  cam.dist *= Math.exp(e.deltaY * 0.0012);
  cam.dist = Math.max(0.05, Math.min(1000, cam.dist));
  render();
}, { passive: false });
canvas.addEventListener("dblclick", () => resetCamera());

function setView(elev, azim) { cam.elev = elev; cam.azim = azim; render(); }
function resetCamera() {
  cam.elev = 26; cam.azim = -52;
  cam.dist = cam.defaultDist;
  cam.target = [...cam.defaultTarget];
  render();
}
function resetCuts() {
  const b = DATA.bounds;
  setSlider("cutX", b.x[0], b.x[1], b.x[1]);
  setSlider("cutY", b.y[0], b.y[1], b.y[0]);
  setSlider("cutYb", b.y[0], b.y[1], DATA.default_depth);
  setSlider("cutZ", b.z[0], b.z[1], b.z[1]);
  render();
}
function setSlider(id, lo, hi, val) {
  const el = document.getElementById(id);
  el.min = lo; el.max = hi; el.value = val;
  document.getElementById(id + "Val").textContent = Number(val).toFixed(3);
}
function syncSliceSlider() {
  const ax = document.getElementById("sliceAxis").value;
  const [lo, hi] = DATA.bounds[ax];
  setSlider("slicePos", lo, hi, 0.5*(lo+hi));
}
async function open2DSlice() {
  const ax = document.getElementById("sliceAxis").value;
  const pos = document.getElementById("slicePos").value;
  const field = document.getElementById("fieldSel").value;
  const log10 = document.getElementById("log10").checked ? 1 : 0;
  const absVal = document.getElementById("absVal").checked ? 1 : 0;
  const mesh = document.getElementById("wireframe").checked ? 1 : 0;
  const url = `/api/slice?axis=${encodeURIComponent(ax)}&pos=${encodeURIComponent(pos)}&field=${encodeURIComponent(field)}&log10=${log10}&abs=${absVal}&mesh=${mesh}&t=${Date.now()}`;
  document.getElementById("slice-title").textContent = `2D Slice: ${ax.toUpperCase()} = ${Number(pos).toFixed(4)} µm (${field})`;
  document.getElementById("slice-img").src = url;
  document.getElementById("slice-modal").style.display = "flex";
}

async function init() {
  resize();
  const res = await fetch("/api/mesh");
  DATA = await res.json();
  document.getElementById("title").textContent = DATA.name;
  document.getElementById("meta").textContent = `${DATA.n_points.toLocaleString()} nodes · ${DATA.n_prisms.toLocaleString()} prisms · ${DATA.n_tets.toLocaleString()} tets` + (DATA.n_hexes ? ` · ${DATA.n_hexes.toLocaleString()} hexes` : ``);

  const sel = document.getElementById("fieldSel");
  DATA.fields.forEach(f => { const o = document.createElement("option"); o.value = f; o.textContent = f; sel.appendChild(o); });
  document.getElementById("mirrorZ").checked = DATA.default_mirror_z;

  const matList = document.getElementById("matList");
  for (const r of DATA.regions) {
    const pos = b64ToF32(r.pos_b64);
    const nrm = b64ToF32(r.nrm_b64);
    const z0 = b64ToF32(r.z0_b64);
    const rawFields = {};
    for (const [k, v] of Object.entries(r.fields_b64)) rawFields[k] = b64ToF32(v);

    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const posBuf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, posBuf); gl.bufferData(gl.ARRAY_BUFFER, pos, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
    const nrmBuf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, nrmBuf); gl.bufferData(gl.ARRAY_BUFFER, nrm, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 0, 0);
    const valBuf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, valBuf); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(r.n_verts), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(2); gl.vertexAttribPointer(2, 1, gl.FLOAT, false, 0, 0);
    const z0Buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, z0Buf); gl.bufferData(gl.ARRAY_BUFFER, z0, gl.STATIC_DRAW);
    gl.enableVertexAttribArray(3); gl.vertexAttribPointer(3, 1, gl.FLOAT, false, 0, 0);

    const mLow = r.name.toLowerCase();
    const isOxide = mLow.includes("oxide") || mLow === "sio2" || mLow === "ox";
    const rec = { id: r.id, name: r.name, rgba: r.rgba, alpha: isOxide ? 0.85 : 1.0, isOxide, visible: true, nVerts: r.n_verts, vao, valBuf, rawFields };
    REGIONS.push(rec);

    const row = document.createElement("div"); row.className = "mat-row";
    const cb = document.createElement("input"); cb.type = "checkbox"; cb.checked = true;
    cb.onchange = () => { rec.visible = cb.checked; render(); };
    const sw = document.createElement("span"); sw.className = "swatch";
    sw.style.background = `rgb(${Math.round(r.rgba[0]*255)},${Math.round(r.rgba[1]*255)},${Math.round(r.rgba[2]*255)})`;
    const lbl = document.createElement("span"); lbl.textContent = `${r.name} (r${r.id})`;
    row.append(cb, sw, lbl);
    matList.appendChild(row);
  }

  const b = DATA.bounds;
  const yb = DATA.default_depth;            // frame the part shown by default
  const span = Math.hypot(b.x[1]-b.x[0], yb-b.y[0], (DATA.default_mirror_z ? 2 : 1)*(b.z[1]-b.z[0]));
  cam.defaultDist = Math.max(span * 1.45, 0.5);
  cam.defaultTarget = [DATA.center[0], -0.5*(b.y[0]+yb), DATA.default_mirror_z ? 0.0 : DATA.center[2]];
  resetCamera();
  resetCuts();
  syncSliceSlider();

  ["cutX","cutY","cutYb","cutZ","slicePos"].forEach(id => {
    document.getElementById(id).addEventListener("input", e => {
      document.getElementById(id + "Val").textContent = Number(e.target.value).toFixed(3);
      render();
    });
  });
  document.getElementById("sliceAxis").addEventListener("change", () => { syncSliceSlider(); render(); });
  ["mirrorZ","wireframe","fadeOx","showSlicePlane"].forEach(id => document.getElementById(id).addEventListener("change", render));
  document.getElementById("fieldSel").addEventListener("change", () => {
    if (isDopingLike(document.getElementById("fieldSel").value)) document.getElementById("log10").checked = true;
  });
  ["fieldSel","log10","absVal"].forEach(id => document.getElementById(id).addEventListener("change", updateScalarBuffers));
}
init();
</script>
</body>
</html>
"""


def _json_safe(o):
    """NaN / inf -> None everywhere (json.dumps would write NaN, which browsers reject)."""
    if isinstance(o, dict):
        return {k: _json_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_json_safe(v) for v in o]
    if isinstance(o, np.ndarray):
        return _json_safe(o.tolist())
    if isinstance(o, (float, np.floating)):
        return float(o) if np.isfinite(o) else None
    if isinstance(o, np.integer):
        return int(o)
    return o


def _loopback_host_ok(host_header, bound, port) -> bool:
    """On a loopback bind the Host header must name a loopback host and our port (no DNS
    rebinding: a web page elsewhere cannot read this server through its own name)."""
    if bound not in ("127.0.0.1", "localhost", "::1"):
        return True
    if not host_header:
        return False
    u = urllib.parse.urlsplit("//" + host_header)
    try:
        return (u.netloc == host_header and u.username is None and not u.path and not u.query
                and not u.fragment and (u.hostname or "") in ("127.0.0.1", "localhost", "::1")
                and (u.port or 80) == port)
    except ValueError:
        return False


def launch_webgl_viewer(s3d, *, open_browser: bool = True, block: bool = False) -> Tuple[str, socketserver.TCPServer]:
    """Start a local WebGL2 server for `s3d` and open it in the default browser.

    In Docker containers, set `OPEN_TCAD_WEBGL_HOST=0.0.0.0` and
    `OPEN_TCAD_WEBGL_PORT=8765` (with `-p 8765:8765`) so the host browser on
    Windows/macOS/Linux can open `http://localhost:8765/` with native GPU WebGL2.
    """
    global _ACTIVE_SERVER
    payload_bytes = json.dumps(_json_safe(_build_mesh_payload(s3d)), allow_nan=False).encode("utf-8")
    html_bytes = _HTML_TEMPLATE.encode("utf-8")

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if not _loopback_host_ok(self.headers.get("Host"), *self.server.server_address[:2]):
                self.send_response(403)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if parsed.path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.end_headers()
                self.wfile.write(html_bytes)
            elif parsed.path == "/api/mesh":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload_bytes)))
                self.end_headers()
                self.wfile.write(payload_bytes)
            elif parsed.path == "/api/slice":
                try:
                    qs = urllib.parse.parse_qs(parsed.query)
                    axis = qs.get("axis", ["x"])[0]
                    pos = float(qs.get("pos", ["0"])[0])
                    field = qs.get("field", ["Material"])[0]
                    log10 = qs.get("log10", ["0"])[0] == "1"
                    abs_v = qs.get("abs", ["0"])[0] == "1"
                    mesh = qs.get("mesh", ["0"])[0] == "1"
                    png = _render_slice_png(s3d, axis, pos, field, log10, abs_v, mesh)
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(png)))
                    self.end_headers()
                    self.wfile.write(png)
                except Exception as exc:
                    msg = str(exc).encode("utf-8")
                    self.send_response(400)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(msg)))
                    self.end_headers()
                    self.wfile.write(msg)
            else:
                self.send_response(404)
                self.end_headers()

    class ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
        allow_reuse_address = True
        daemon_threads = True

    bind_host = os.environ.get("OPEN_TCAD_WEBGL_HOST", "127.0.0.1").strip() or "127.0.0.1"
    try:
        bind_port = int(os.environ.get("OPEN_TCAD_WEBGL_PORT", "0"))
    except ValueError:
        bind_port = 0

    with _ACTIVE_LOCK:
        if _ACTIVE_SERVER is not None and bind_port != 0:
            try:
                _ACTIVE_SERVER.shutdown()
                _ACTIVE_SERVER.server_close()
            except Exception:
                pass
            _ACTIVE_SERVER = None
        server = ThreadedTCPServer((bind_host, bind_port), Handler)
        _ACTIVE_SERVER = server

    port = server.server_address[1]
    url = f"http://localhost:{port}/" if bind_host == "0.0.0.0" else f"http://127.0.0.1:{port}/"

    if open_browser and bind_host != "0.0.0.0":
        webbrowser.open(url)

    if block:
        server.serve_forever()
    else:
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
    return url, server


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python3 webgl_3d.py <structure.tif3d|structure.vtu>")
        raise SystemExit(1)
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    import suprem_viewer as sv
    import viewer_3d as v3d

    p = Path(sys.argv[1])
    s3d = v3d.read_tif3d(p, sv.Region) if p.suffix.lower() == ".tif3d" else v3d.read_vtu_3d(
        p, sv._read_vtu_array, sv._vtu_region_map, sv.Region
    )
    url, _ = launch_webgl_viewer(s3d, open_browser=True, block=False)
    print(f"Open TCAD 2.5D WebGL Viewer running at {url} (Ctrl+C to stop)", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
