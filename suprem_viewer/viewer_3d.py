"""3D structure loader, 2D planar slicer, and 3D cutaway surface builder for Open TCAD.

Supports:
- 3D Genius VTU files (`VTK_WEDGE=13` prisms, `VTK_TETRA=10` tets, `VTK_HEXAHEDRON=12` hexes)
- 3D ASCII TIF3D files (`p` prisms, `t` tets, `Donor`/`Acceptor` nodal doping)

Provides:
- `slice_plane(struct3d, axis, value)` -> 2D `SupremStructure` (exact linear interpolation
  across intersected 3D elements, compatible with all 2D viewer features including 1D line cuts).
- `extract_3d_cutaway_faces(...)` -> exposed outer + cutaway boundary polygons with per-face
  scalar values or material IDs for interactive 3D Matplotlib rendering.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple
import xml.etree.ElementTree as ET

import numpy as np


@dataclass
class Structure3D:
    path: Path
    points: np.ndarray  # (N, 3) float64 in um
    tets: np.ndarray  # (M_tet, 4) int32
    tet_regions: np.ndarray  # (M_tet,) int32
    prisms: np.ndarray  # (M_prism, 6) int32
    prism_regions: np.ndarray  # (M_prism,) int32
    hexes: np.ndarray  # (M_hex, 8) int32
    hex_regions: np.ndarray  # (M_hex,) int32
    regions: dict  # reg_id -> Region(index, material_id, material)
    point_fields: Dict[str, np.ndarray]
    cell_fields: Dict[str, np.ndarray]
    # file cell index of each tet / prism / hex (cell_fields are in file order, which may
    # interleave cell types and hold boundary faces); None: cell_fields are [tets, prisms, hexes]
    cell_index: Optional[Dict[str, np.ndarray]] = None
    vector_point_fields: Optional[Dict[str, np.ndarray]] = None
    vector_cell_fields: Optional[Dict[str, np.ndarray]] = None

    @property
    def fields(self) -> List[str]:
        names = ["Material"]
        for k in self.point_fields:
            if k not in names:
                names.append(k)
        return names

    @property
    def bounds(self) -> Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]:
        lo = np.nanmin(self.points, axis=0)
        hi = np.nanmax(self.points, axis=0)
        return (float(lo[0]), float(hi[0])), (float(lo[1]), float(hi[1])), (float(lo[2]), float(hi[2]))

    def all_tets(self) -> Tuple[np.ndarray, np.ndarray]:
        """Return all 3D cells decomposed into tetrahedra (M, 4) and their region IDs."""
        tet_chunks = []
        reg_chunks = []
        if len(self.tets):
            tet_chunks.append(self.tets)
            reg_chunks.append(self.tet_regions)
        if len(self.prisms):
            p = self.prisms
            # 3-tet decomposition of each right triangular prism (0,1,2)-(3,4,5)
            t1 = p[:, [0, 1, 2, 3]]
            t2 = p[:, [1, 2, 3, 4]]
            t3 = p[:, [2, 3, 4, 5]]
            tet_chunks.extend([t1, t2, t3])
            reg_chunks.extend([self.prism_regions, self.prism_regions, self.prism_regions])
        if len(self.hexes):
            h = self.hexes
            # 5-tet decomposition of hex (0..7)
            for idx in (
                [0, 1, 3, 4],
                [1, 2, 3, 6],
                [1, 4, 5, 6],
                [3, 4, 6, 7],
                [1, 3, 4, 6],
            ):
                tet_chunks.append(h[:, idx])
                reg_chunks.append(self.hex_regions)
        if not tet_chunks:
            return np.zeros((0, 4), dtype=np.int32), np.zeros((0,), dtype=np.int32)
        return np.vstack(tet_chunks).astype(np.int32), np.concatenate(reg_chunks).astype(np.int32)


def _strip_ns(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def is_3d_structure(path: str | Path) -> bool:
    """Return True if `path` is a `.tif3d` file or a 3D `.vtu` file."""
    p = Path(path)
    suf = p.suffix.lower()
    if suf == ".tif3d":
        return True
    if suf != ".vtu":
        return False
    try:
        from suprem_viewer import suprem_viewer as sv  # type: ignore
    except Exception:
        import suprem_viewer as sv  # type: ignore
    try:
        raw = p.read_bytes()
        root = ET.fromstring(raw)
        compressed = "compressor" in root.attrib
        appended = ""
        for el in root.iter():
            if _strip_ns(el.tag) == "AppendedData":
                txt = "".join((el.text or "").split())
                if txt.startswith("_"):
                    appended = txt[1:]
                break
        in_cells = False
        for el in root.iter():
            tag = _strip_ns(el.tag)
            if tag in {"PointData", "CellData", "Points", "Cells"}:
                in_cells = tag == "Cells"
                continue
            if in_cells and tag == "DataArray" and el.attrib.get("Name") == "types":
                types = sv._read_vtu_array(el, appended, compressed).astype(int)
                return bool(np.any(np.isin(types, [10, 12, 13, 14])))
    except Exception:
        return False
    return False


def _materialize_region(idx: int, mat_name: str, region_cls):
    mat_low = mat_name.strip().lower()
    if mat_low in ("silicon", "si"):
        return region_cls(idx, 3, "Silicon")
    if mat_low in ("sio2", "ox", "oxide"):
        return region_cls(idx, 1, "Oxide")
    if mat_low in ("polysi", "poly", "polysilicon", "npolysi", "ppolysi"):
        return region_cls(idx, 4, "Poly")
    if mat_low in ("nitride", "si3n4", "oxni"):
        return region_cls(idx, 2, "Nitride")
    if mat_low in ("elec", "al", "cu", "w", "metal"):
        return region_cls(idx, 7, "Aluminum")
    return region_cls(idx, idx, mat_name)


def read_tif3d(path: str | Path, region_cls) -> Structure3D:
    """Read an ASCII TIF3D file (with `p` prisms and/or `t` tets)."""
    p = Path(path)
    coords: List[Tuple[float, float, float]] = []
    regions: dict = {}
    tets: List[Tuple[int, int, int, int]] = []
    tet_regs: List[int] = []
    prisms: List[Tuple[int, int, int, int, int, int]] = []
    prism_regs: List[int] = []
    sol_names: List[str] = []
    nodal_vals: Dict[str, Dict[int, float]] = {}

    with open(p, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            toks = line.split()
            if not toks:
                continue
            tag = toks[0].lower()
            if tag == "c":
                coords.append((float(toks[2]), float(toks[3]), float(toks[4])))
            elif tag == "r":
                rid = int(toks[1])
                mat = toks[2]
                regions[rid] = _materialize_region(rid, mat, region_cls)
            elif tag == "t":
                tet_regs.append(int(toks[2]))
                tets.append((int(toks[3]), int(toks[4]), int(toks[5]), int(toks[6])))
            elif tag == "p":
                prism_regs.append(int(toks[2]))
                prisms.append(
                    (
                        int(toks[3]),
                        int(toks[4]),
                        int(toks[5]),
                        int(toks[6]),
                        int(toks[7]),
                        int(toks[8]),
                    )
                )
            elif tag == "s":
                sol_names = toks[2:]
                for sn in sol_names:
                    nodal_vals.setdefault(sn, {})
            elif tag == "n" and sol_names:
                nid = int(toks[1])
                for i, sn in enumerate(sol_names):
                    if 3 + i < len(toks):
                        v = float(toks[3 + i])
                        # Prefer semiconductor value if node appears in multiple regions
                        if nid not in nodal_vals[sn] or abs(v) > abs(nodal_vals[sn][nid]):
                            nodal_vals[sn][nid] = v

    pts = np.array(coords, dtype=np.float64)
    n_pts = len(pts)
    point_fields: Dict[str, np.ndarray] = {}
    for sn, mp in nodal_vals.items():
        arr = np.zeros(n_pts, dtype=np.float64)
        for nid, val in mp.items():
            if 0 <= nid < n_pts:
                arr[nid] = val
        point_fields[sn] = arr
    if "Donor" in point_fields and "Acceptor" in point_fields:
        point_fields["Net Doping"] = point_fields["Donor"] - point_fields["Acceptor"]

    return Structure3D(
        path=p,
        points=pts,
        tets=np.array(tets, dtype=np.int32).reshape(-1, 4),
        tet_regions=np.array(tet_regs, dtype=np.int32),
        prisms=np.array(prisms, dtype=np.int32).reshape(-1, 6),
        prism_regions=np.array(prism_regs, dtype=np.int32),
        hexes=np.zeros((0, 8), dtype=np.int32),
        hex_regions=np.zeros((0,), dtype=np.int32),
        regions=regions,
        point_fields=point_fields,
        cell_fields={},
    )


def read_vtu_3d(path: str | Path, read_vtu_array_fn, vtu_region_map_fn, region_cls) -> Structure3D:
    """Read a 3D Genius VTU file (tets, prisms/wedges, hexes)."""
    p = Path(path)
    raw = p.read_bytes()
    root = ET.fromstring(raw)
    compressed = "compressor" in root.attrib

    appended = ""
    for el in root.iter():
        if _strip_ns(el.tag) == "AppendedData":
            txt = "".join((el.text or "").split())
            if txt.startswith("_"):
                appended = txt[1:]
            break

    point_data: Dict[str, np.ndarray] = {}
    cell_data: Dict[str, np.ndarray] = {}
    vector_point_data: Dict[str, np.ndarray] = {}
    vector_cell_data: Dict[str, np.ndarray] = {}
    points = None
    connectivity = None
    offsets = None
    cell_types = None

    sec = ""
    for el in root.iter():
        tag = _strip_ns(el.tag)
        if tag in {"PointData", "CellData", "Points", "Cells"}:
            sec = tag
            continue
        if tag != "DataArray":
            continue
        name = el.attrib.get("Name", "")
        comp = int(el.attrib.get("NumberOfComponents", "1"))
        if sec in {"PointData", "CellData"} and comp not in {1, 3}:
            continue
        arr = read_vtu_array_fn(el, appended, compressed)
        if sec == "Points":
            points = arr[:, :3].astype(np.float64)
        elif sec == "Cells":
            if name == "connectivity":
                connectivity = arr.astype(np.int32)
            elif name == "offsets":
                offsets = arr.astype(np.int32)
            elif name == "types":
                cell_types = arr.astype(np.int32)
        elif sec == "PointData" and name:
            if comp == 1:
                point_data[name] = arr.astype(np.float64)
            elif comp == 3:
                vector_point_data[name] = arr[:, :3].astype(np.float64)
        elif sec == "CellData" and name:
            if comp == 1:
                cell_data[name] = arr.astype(np.float64)
            elif comp == 3:
                vector_cell_data[name] = arr[:, :3].astype(np.float64)

    if points is None or connectivity is None or offsets is None or cell_types is None:
        raise ValueError(f"{p}: incomplete 3D VTU file")

    regions = vtu_region_map_fn(root)
    reg_arr = cell_data.get("region")
    if reg_arr is None:
        reg_arr = np.zeros(len(offsets), dtype=np.int32)
        if not regions:
            regions[0] = region_cls(0, 3, "Silicon")
    else:
        reg_arr = reg_arr.astype(np.int32)

    starts = np.empty_like(offsets)
    starts[0] = 0
    starts[1:] = offsets[:-1]

    tet_mask = cell_types == 10
    hex_mask = cell_types == 12
    prism_mask = cell_types == 13

    def _gather(mask, k):
        idxs = np.where(mask)[0]
        if not len(idxs):
            return np.zeros((0, k), dtype=np.int32), np.zeros((0,), dtype=np.int32)
        base = starts[idxs][:, None] + np.arange(k, dtype=np.int32)[None, :]
        return connectivity[base].astype(np.int32), reg_arr[idxs].astype(np.int32)

    tets, tet_regs = _gather(tet_mask, 4)
    prisms, prism_regs = _gather(prism_mask, 6)
    hexes, hex_regs = _gather(hex_mask, 8)
    cell_index = {"tets": np.where(tet_mask)[0], "prisms": np.where(prism_mask)[0],
                  "hexes": np.where(hex_mask)[0]}

    # Synthesize Net Doping if Na and Nd are present
    nd_key = next((k for k in point_data if k.lower().startswith("nd[") or k.lower() == "nd"), None)
    na_key = next((k for k in point_data if k.lower().startswith("na[") or k.lower() == "na"), None)
    if nd_key and na_key and "Net Doping" not in point_data:
        point_data["Net Doping"] = point_data[nd_key] - point_data[na_key]

    return Structure3D(
        path=p,
        points=points,
        tets=tets,
        tet_regions=tet_regs,
        prisms=prisms,
        prism_regions=prism_regs,
        hexes=hexes,
        hex_regions=hex_regs,
        regions=regions,
        point_fields=point_data,
        cell_fields=cell_data,
        cell_index=cell_index,
        vector_point_fields=vector_point_data or None,
        vector_cell_fields=vector_cell_data or None,
    )


def slice_plane(
    s3d: Structure3D,
    axis: str,
    value: float,
    suprem_struct_cls,
) -> Tuple[object, Tuple[str, str]]:
    """Slice a 3D structure by plane `axis = value` ('z', 'x', or 'y').

    Returns `(SupremStructure, (xlabel, ylabel))` where:
    - axis='z' -> 2D (X, Y) cross-section (channel view, +Y down)
    - axis='x' -> 2D (Z, Y) cross-section (width / STI view, +Y down)
    - axis='y' -> 2D (X, Z) plan view (top-down channel sheet)
    """
    ax_idx = {"x": 0, "y": 1, "z": 2}[axis.lower()]
    if ax_idx == 2:
        u_idx, v_idx = 0, 1
        labels = ("X (µm)", "Y (µm)")
    elif ax_idx == 0:
        u_idx, v_idx = 2, 1
        labels = ("Z (µm)", "Y (µm)")
    else:
        u_idx, v_idx = 0, 2
        labels = ("X (µm)", "Z (µm)")

    tets, tet_regs = s3d.all_tets()
    if not len(tets):
        raise ValueError("3D structure has no volume elements to slice.")

    # Map each decomposed tetrahedron back to its original 3D cell index (for cell vector fields)
    tet_cell_idx: Optional[np.ndarray] = None
    if s3d.vector_cell_fields:
        chunks = []
        offset = 0
        if len(s3d.tets):
            cidx = s3d.cell_index["tets"] if s3d.cell_index else np.arange(offset, offset + len(s3d.tets), dtype=np.int32)
            chunks.append(cidx)
            offset += len(s3d.tets)
        if len(s3d.prisms):
            cidx = s3d.cell_index["prisms"] if s3d.cell_index else np.arange(offset, offset + len(s3d.prisms), dtype=np.int32)
            chunks.extend([cidx, cidx, cidx])
            offset += len(s3d.prisms)
        if len(s3d.hexes):
            cidx = s3d.cell_index["hexes"] if s3d.cell_index else np.arange(offset, offset + len(s3d.hexes), dtype=np.int32)
            chunks.extend([cidx] * 5)
        if chunks:
            tet_cell_idx = np.concatenate(chunks).astype(np.int32)

    # Signed distance to plane; nudge exact-zero vertices slightly to avoid degenerate cuts
    d = s3d.points[:, ax_idx] - float(value)
    eps = 1e-9 * max(1.0, float(np.ptp(s3d.points[:, ax_idx])))
    d = np.where(np.abs(d) < eps, eps, d)

    td = d[tets]  # (M, 4)
    pos = td > 0.0
    n_pos = pos.sum(axis=1)
    hit = (n_pos > 0) & (n_pos < 4)
    hit_idx = np.where(hit)[0]
    if not len(hit_idx):
        raise ValueError(f"Plane {axis.upper()} = {value:g} µm does not intersect the 3D mesh.")

    # Build intersected triangles with deduplicated edge-intersection vertices
    edge_cache: Dict[Tuple[int, int], int] = {}
    out_uv: List[Tuple[float, float]] = []
    edge_pairs: List[Tuple[int, int, float]] = []  # (a, b, t) for field interpolation
    out_tris: List[Tuple[int, int, int]] = []
    out_regs: List[int] = []
    out_cells: List[int] = []

    pts = s3d.points
    for ti in hit_idx:
        verts = tets[ti]
        vd = td[ti]
        reg = int(tet_regs[ti])
        cid = int(tet_cell_idx[ti]) if tet_cell_idx is not None else -1
        p_verts = [int(verts[k]) for k in range(4) if vd[k] > 0.0]
        n_verts = [int(verts[k]) for k in range(4) if vd[k] <= 0.0]

        def _interp_vert(a: int, b: int) -> int:
            key = (a, b) if a < b else (b, a)
            cached = edge_cache.get(key)
            if cached is not None:
                return cached
            da = float(d[a])
            db = float(d[b])
            t = da / (da - db)
            u = float(pts[a, u_idx] + t * (pts[b, u_idx] - pts[a, u_idx]))
            v = float(pts[a, v_idx] + t * (pts[b, v_idx] - pts[a, v_idx]))
            idx = len(out_uv)
            out_uv.append((u, v))
            edge_pairs.append((a, b, t))
            edge_cache[key] = idx
            return idx

        if len(p_verts) == 1:
            a = p_verts[0]
            i0 = _interp_vert(a, n_verts[0])
            i1 = _interp_vert(a, n_verts[1])
            i2 = _interp_vert(a, n_verts[2])
            out_tris.append((i0, i1, i2))
            out_regs.append(reg)
            out_cells.append(cid)
        elif len(n_verts) == 1:
            a = n_verts[0]
            i0 = _interp_vert(a, p_verts[0])
            i1 = _interp_vert(a, p_verts[1])
            i2 = _interp_vert(a, p_verts[2])
            out_tris.append((i0, i1, i2))
            out_regs.append(reg)
            out_cells.append(cid)
        else:
            # 2 positive, 2 negative -> convex quad split into 2 triangles
            p0, p1 = p_verts
            n0, n1 = n_verts
            i00 = _interp_vert(p0, n0)
            i01 = _interp_vert(p0, n1)
            i11 = _interp_vert(p1, n1)
            i10 = _interp_vert(p1, n0)
            out_tris.append((i00, i01, i11))
            out_regs.append(reg)
            out_cells.append(cid)
            out_tris.append((i00, i11, i10))
            out_regs.append(reg)
            out_cells.append(cid)

    # Vectorized interpolation of all point fields onto slice vertices
    a_arr = np.array([e[0] for e in edge_pairs], dtype=np.int32)
    b_arr = np.array([e[1] for e in edge_pairs], dtype=np.int32)
    t_arr = np.array([e[2] for e in edge_pairs], dtype=np.float64)
    slice_point_fields: Dict[str, np.ndarray] = {}
    for fname, vals in s3d.point_fields.items():
        slice_point_fields[fname] = vals[a_arr] + t_arr * (vals[b_arr] - vals[a_arr])

    tri_arr = np.array(out_tris, dtype=np.int32)
    slice_vectors: Dict[str, np.ndarray] = {}
    if s3d.vector_cell_fields and out_cells:
        cids = np.array(out_cells, dtype=np.int32)
        for vname, vals in s3d.vector_cell_fields.items():
            if len(vals) > int(cids.max()):
                slice_vectors[vname] = vals[cids][:, [u_idx, v_idx]].astype(np.float64)
    if s3d.vector_point_fields:
        for vname, vals in s3d.vector_point_fields.items():
            if vname not in slice_vectors and len(vals) >= len(s3d.points):
                v_uv = vals[:, [u_idx, v_idx]]
                interp = v_uv[a_arr] + t_arr[:, None] * (v_uv[b_arr] - v_uv[a_arr])
                slice_vectors[vname] = interp[tri_arr].mean(axis=1).astype(np.float64)

    struct2d = suprem_struct_cls(
        path=s3d.path,
        points=np.array(out_uv, dtype=np.float64),
        triangles=tri_arr,
        triangle_regions=np.array(out_regs, dtype=np.int32),
        regions=s3d.regions,
        solution_ids=[],
        solution_names=[],
        solutions={},
        point_fields=slice_point_fields,
        cell_fields={},
        vector_fields=slice_vectors or None,
    )
    return struct2d, labels


def extract_3d_cutaway_faces(
    s3d: Structure3D,
    *,
    clip_x: Optional[Tuple[float, float]] = None,
    clip_y: Optional[Tuple[float, float]] = None,
    clip_z: Optional[Tuple[float, float]] = None,
    mirror_z: bool = False,
    field: str = "Material",
) -> Tuple[List[np.ndarray], np.ndarray, np.ndarray]:
    """Extract exposed outer + cutaway boundary faces of the clipped 3D mesh.

    Returns `(polys_xyz, face_regions, face_values)` where each polygon in `polys_xyz`
    is an `(k, 3)` array in `(X, Z, -Y)` display coordinates (so silicon surface is on top).
    """
    pts = s3d.points
    # Collect exposed faces per region (so material interfaces stay visible when oxide is faded)
    # Also track global face counts for interior cutaway faces.
    kept_prisms = s3d.prisms
    kept_prism_regs = s3d.prism_regions
    kept_tets = s3d.tets
    kept_tet_regs = s3d.tet_regions

    def _clip_cells(cells: np.ndarray, regs: np.ndarray):
        if not len(cells):
            return cells, regs
        c = pts[cells].mean(axis=1)  # centroids (M, 3)
        mask = np.ones(len(cells), dtype=bool)
        if clip_x is not None:
            mask &= (c[:, 0] >= clip_x[0]) & (c[:, 0] <= clip_x[1])
        if clip_y is not None:
            mask &= (c[:, 1] >= clip_y[0]) & (c[:, 1] <= clip_y[1])
        if clip_z is not None:
            mask &= (c[:, 2] >= clip_z[0]) & (c[:, 2] <= clip_z[1])
        return cells[mask], regs[mask]

    kept_prisms, kept_prism_regs = _clip_cells(kept_prisms, kept_prism_regs)
    kept_tets, kept_tet_regs = _clip_cells(kept_tets, kept_tet_regs)

    # For each region, count occurrences of each face; count==1 => exposed surface of that region!
    prism_sides = [(0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (1, 2, 5, 4), (2, 0, 3, 5)]
    tet_sides = [(0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)]

    face_map: Dict[Tuple[int, Tuple[int, ...]], Optional[Tuple[int, ...]]] = {}

    for i in range(len(kept_prisms)):
        ns = kept_prisms[i]
        r = int(kept_prism_regs[i])
        for sd in prism_sides:
            verts = tuple(int(ns[k]) for k in sd)
            key = (r, tuple(sorted(verts)))
            if key in face_map:
                face_map[key] = None
            else:
                face_map[key] = verts

    for i in range(len(kept_tets)):
        ns = kept_tets[i]
        r = int(kept_tet_regs[i])
        for sd in tet_sides:
            verts = tuple(int(ns[k]) for k in sd)
            key = (r, tuple(sorted(verts)))
            if key in face_map:
                face_map[key] = None
            else:
                face_map[key] = verts

    field_arr = None if field == "Material" else s3d.point_fields.get(field)

    polys: List[np.ndarray] = []
    f_regs: List[int] = []
    f_vals: List[float] = []

    for (r, _), verts in face_map.items():
        if verts is None:
            continue
        vpts = pts[list(verts)]
        if mirror_z and np.allclose(vpts[:, 2], 0.0, atol=1e-6):
            continue
        val = float(np.mean(field_arr[list(verts)])) if field_arr is not None else float(r)
        # Display coordinates: (X, Z, -Y) so +Y depth points downward!
        p_pos = np.column_stack([vpts[:, 0], vpts[:, 2], -vpts[:, 1]])
        polys.append(p_pos)
        f_regs.append(r)
        f_vals.append(val)
        if mirror_z:
            p_neg = np.column_stack([vpts[:, 0], -vpts[:, 2], -vpts[:, 1]])
            polys.append(p_neg)
            f_regs.append(r)
            f_vals.append(val)

    return polys, np.array(f_regs, dtype=np.int32), np.array(f_vals, dtype=np.float64)
