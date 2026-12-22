"""VTU output of 3D process structures (hexahedra), readable by the Open TCAD 3D viewer."""
from __future__ import annotations

import base64
import struct
import zlib
from pathlib import Path

import numpy as np

VIEWER_NAMES = {"silicon": "Si", "oxide": "SiO2", "nitride": "Si3N4", "poly": "Poly",
                "hfo2": "HfO2", "tungsten": "W",
                "photoresist": "Photoresist", "aluminum": "Al", "titanium": "Ti", "sige": "SiGe", "sic": "SiC", "teos": "TEOS", "psg": "PSG", "sicn": "SiCN",
                "tisi2": "TiSi2", "molybdenum": "Mo", "oxynitride": "OxNi", "gaas": "GaAs"}

# VTK hexahedron corner order: face 0-1-2-3 at y0, wound so that its right-hand normal
# points to face 4-5-6-7 at y1 (positive Jacobian): (x0,z0),(x0,z1),(x1,z1),(x1,z0).
_CORNERS = np.array([[0, 0, 0], [0, 0, 1], [1, 0, 1], [1, 0, 0],
                     [0, 1, 0], [0, 1, 1], [1, 1, 1], [1, 1, 0]])


def _zblock(arr: np.ndarray):
    """One zlib block (vtkZLibDataCompressor, UInt32 header): (header, compressed bytes,
    length of their base64 text)."""
    data = np.ascontiguousarray(arr)
    comp = zlib.compress(memoryview(data).cast("B"), 6)
    header = struct.pack("<4I", 1, data.nbytes, data.nbytes, len(comp))
    return header, comp, 4 * ((len(header) + 2) // 3) + 4 * ((len(comp) + 2) // 3)


def _b64(arr: np.ndarray) -> str:
    header, comp, _ = _zblock(arr)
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
    # one int64 key per node: the coordinates ranked per axis (1e-6 um: same value). The
    # ranks come from each box's two planes per axis, so no (n, 8, 3) corner array is built
    key = np.zeros((n, 8), np.int64)
    coord = []
    for a in range(3):
        two = boxes[:, 2 * a:2 * a + 2]                        # lo, hi
        q = np.round(two * 1e6).astype(np.int64)
        vals, first_a, rank = np.unique(q, return_index=True, return_inverse=True)
        rank = rank.reshape(n, 2)
        coord.append(two.reshape(-1)[first_a])                  # a coordinate per rank
        key = key * (len(vals) + 1) + rank[:, _CORNERS[:, a]]
        del q, rank
    uniq, inverse = np.unique(key.reshape(-1), return_inverse=True)
    del key
    conn = inverse.reshape(-1).astype(np.int32)
    del inverse
    # decode each node's ranks back to coordinates
    sizes = [len(c) + 1 for c in coord]
    rz = uniq % sizes[2]
    ry = (uniq // sizes[2]) % sizes[1]
    rx = uniq // (sizes[2] * sizes[1])
    points = np.stack([coord[0][rx], coord[1][ry], coord[2][rz]], 1)
    del uniq, rx, ry, rz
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
            acc = np.bincount(conn, np.repeat(np.asarray(v, float), 8), len(points))
            cnt = np.bincount(conn, minlength=len(points)).astype(float)
            pf[name] = acc / np.maximum(cnt, 1)
    for name, v in pf.items():
        arrays.append(("PointData", name, "Float32", np.asarray(v, np.float32)))
    arrays.append(("CellData", "region", "Int32", region))
    for name, v in (cell_fields or {}).items():
        arrays.append(("CellData", name, "Float32", np.asarray(v, np.float32)))
    arrays.append(("Points", "Points", "Float64", points.astype(np.float64)))
    arrays.append(("Cells", "connectivity", "Int32", conn))
    arrays.append(("Cells", "offsets", "Int32", np.arange(8, 8 * n + 1, 8, dtype=np.int32)))
    arrays.append(("Cells", "types", "UInt8", np.full(n, 12, np.uint8)))

    # compressed blocks are kept (small); their base64 text is streamed to the file
    blobs, offset, sections = [], 0, {}
    for sec, name, dtype, data in arrays:
        header, comp, nb = _zblock(data)
        comps = ' NumberOfComponents="3"' if sec == "Points" else ""
        sections.setdefault(sec, []).append(
            f'        <DataArray type="{dtype}" Name="{name}"{comps} format="appended" offset="{offset}"/>')
        blobs.append((header, comp))
        offset += nb
    del arrays, pf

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
   _"""
    tail = """
  </AppendedData>
</VTKFile>
"""
    chunk = 3 * (1 << 20)                       # base64 of whole 3-byte groups per chunk
    with open(path, "w", encoding="ascii", newline="\n") as fh:
        fh.write(xml)
        for header, comp in blobs:
            fh.write(base64.b64encode(header).decode("ascii"))
            mv = memoryview(comp)
            for i in range(0, len(comp), chunk):
                fh.write(base64.b64encode(mv[i:i + chunk]).decode("ascii"))
        fh.write(tail)


def stack_boxes(stack):
    """One box per (column, layer) with material: the bare geometry of a Stack."""
    y_if = stack.interfaces()
    nx, nz = stack.shape
    ix, iz = np.meshgrid(np.arange(nx), np.arange(nz), indexing="ij")
    boxes, mats = [], []
    for k, layer in enumerate(stack.layers):
        sel = layer.T > 1e-6
        if not sel.any() or layer.material == "gas":
            continue
        a, b = ix[sel], iz[sel]
        boxes.append(np.column_stack([stack.xe[a], stack.xe[a + 1],
                                      y_if[k + 1][sel], y_if[k][sel],
                                      stack.ze[b], stack.ze[b + 1]]))
        mats += [layer.material] * int(sel.sum())
    return np.concatenate(boxes), mats
