"""VTU output of 3D process structures (hexahedra), readable by the Open TCAD 3D viewer."""
from __future__ import annotations

import base64
import struct
import zlib
from pathlib import Path

import numpy as np

VIEWER_NAMES = {"silicon": "Si", "oxide": "SiO2", "nitride": "Si3N4", "poly": "Poly",
                "photoresist": "Photoresist", "aluminum": "Al", "titanium": "Ti",
                "tisi2": "TiSi2", "molybdenum": "Mo", "oxynitride": "OxNi", "gaas": "GaAs"}

# VTK hexahedron corner order: bottom face (y0) then top face (y1)? VTK only needs a
# consistent right-handed ordering: (x0,z0),(x1,z0),(x1,z1),(x0,z1) at y0, then at y1.
_CORNERS = np.array([[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1],
                     [0, 1, 0], [1, 1, 0], [1, 1, 1], [0, 1, 1]])


def _b64(arr: np.ndarray) -> str:
    """One zlib block (vtkZLibDataCompressor, UInt32 header) as base64."""
    data = np.ascontiguousarray(arr).tobytes()
    comp = zlib.compress(data, 6)
    header = struct.pack("<4I", 1, len(data), len(data), len(comp))
    return base64.b64encode(header).decode("ascii") + base64.b64encode(comp).decode("ascii")


def write_hex_vtu(path, boxes: np.ndarray, material: list, cell_fields: dict | None = None,
                  point_fields: dict | None = None):
    """Write axis-aligned boxes as VTK hexahedra.

    boxes: (n, 6) = x0, x1, y0, y1, z0, z1 (um). material: material name per box.
    cell_fields: name -> (n,) values. point_fields: name -> (n,) values given per box and
    written to the box's corners (the viewer colours by point fields).
    """
    boxes = np.asarray(boxes, float)
    n = len(boxes)
    lo = boxes[:, [0, 2, 4]]
    hi = boxes[:, [1, 3, 5]]
    corners = lo[:, None, :] + _CORNERS[None, :, :] * (hi - lo)[:, None, :]  # (n, 8, 3)
    pts = corners.reshape(-1, 3)
    # one int64 key per node: the coordinates ranked per axis (1e-6 um: same value)
    q = np.round(pts * 1e6).astype(np.int64)
    key = np.zeros(len(q), np.int64)
    for a in range(3):
        vals, rank = np.unique(q[:, a], return_inverse=True)
        key = key * (len(vals) + 1) + rank.reshape(-1)
    uniq, first, inverse = np.unique(key, return_index=True, return_inverse=True)
    points = pts[first]
    conn = inverse.reshape(-1).astype(np.int64)
    names = sorted(set(material), key=lambda m: list(VIEWER_NAMES).index(m)
                   if m in VIEWER_NAMES else 99)
    region_of = {m: i for i, m in enumerate(names)}
    region = np.array([region_of[m] for m in material], np.int32)

    arrays = []  # (section, name, dtype, data)
    pf = {}
    if point_fields:
        # corner value = mean of the boxes sharing the node (cells of one material differ
        # little; doping is continuous)
        for name, v in point_fields.items():
            acc = np.zeros(len(points))
            cnt = np.zeros(len(points))
            np.add.at(acc, conn, np.repeat(np.asarray(v, float), 8))
            np.add.at(cnt, conn, 1.0)
            pf[name] = acc / np.maximum(cnt, 1)
    for name, v in pf.items():
        arrays.append(("PointData", name, "Float32", np.asarray(v, np.float32)))
    arrays.append(("CellData", "region", "Int32", region))
    for name, v in (cell_fields or {}).items():
        arrays.append(("CellData", name, "Float32", np.asarray(v, np.float32)))
    arrays.append(("Points", "Points", "Float64", points.astype(np.float64)))
    arrays.append(("Cells", "connectivity", "Int32", conn.astype(np.int32)))
    arrays.append(("Cells", "offsets", "Int32", np.arange(8, 8 * n + 1, 8, dtype=np.int32)))
    arrays.append(("Cells", "types", "UInt8", np.full(n, 12, np.uint8)))

    blobs, offset, sections = [], 0, {}
    for sec, name, dtype, data in arrays:
        b = _b64(data)
        comps = ' NumberOfComponents="3"' if sec == "Points" else ""
        sections.setdefault(sec, []).append(
            f'        <DataArray type="{dtype}" Name="{name}"{comps} format="appended" offset="{offset}"/>')
        blobs.append(b)
        offset += len(b)

    def block(sec):
        return "\n".join([f"      <{sec}>", *sections.get(sec, []), f"      </{sec}>"])

    regions = "\n".join(f'    <region id="{i}" name="{m}" material="{VIEWER_NAMES.get(m, m)}" />'
                        for i, m in enumerate(names))
    xml = f"""<?xml version="1.0"?>
<VTKFile type="UnstructuredGrid" version="0.1" byte_order="LittleEndian" header_type="UInt32" compressor="vtkZLibDataCompressor">
<Process3D>
  <regions>
{regions}
  </regions>
</Process3D>
  <UnstructuredGrid>
    <Piece NumberOfPoints="{len(points)}" NumberOfCells="{n}">
{block("PointData")}
{block("CellData")}
{block("Points")}
{block("Cells")}
    </Piece>
  </UnstructuredGrid>
  <AppendedData encoding="base64">
   _{"".join(blobs)}
  </AppendedData>
</VTKFile>
"""
    Path(path).write_text(xml)


def stack_boxes(stack):
    """One box per (column, layer) with material: the bare geometry of a Stack."""
    y_if = stack.interfaces()
    nx, nz = stack.shape
    ix, iz = np.meshgrid(np.arange(nx), np.arange(nz), indexing="ij")
    boxes, mats = [], []
    for k, layer in enumerate(stack.layers):
        sel = layer.T > 1e-6
        if not sel.any():
            continue
        a, b = ix[sel], iz[sel]
        boxes.append(np.column_stack([stack.xe[a], stack.xe[a + 1],
                                      y_if[k + 1][sel], y_if[k][sel],
                                      stack.ze[b], stack.ze[b + 1]]))
        mats += [layer.material] * int(sel.sum())
    return np.concatenate(boxes), mats
