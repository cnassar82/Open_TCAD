#!/usr/bin/env python3
"""
View SUPREM-IV.GS .str, alternate c/f3/r/n .str, and VTK .vtu structure files directly.

The parser handles the Stanford/SUPREM convention where c/t/r records are
one-based, while n solution records are zero-based. VTU support covers
GENIUS-style compressed and uncompressed appended-data unstructured grids with
scalar point and cell fields. Alternate c/f3/r/n .str support handles c/f3/r/n
records, converts centimeters to microns, and swaps the first two coordinates
so lateral position is horizontal and depth is vertical.
"""

from __future__ import annotations

import argparse
import base64
import csv
import math
import os
import struct
import sys
import xml.etree.ElementTree as ET
import zlib
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

import numpy as np


MATERIALS = {
    0: "Vacuum",
    1: "SiO2",
    2: "Si3N4",
    3: "Si",
    4: "Poly",
    5: "OxNi",
    6: "Al",
    7: "Photoresist",
    8: "GaAs",
    9: "Ti",
    10: "TiSi2",
    11: "Mo",
}

DOPANTS = {
    0: "Vacancy",
    1: "Interstitial",
    2: "Arsenic",
    3: "Phosphorus",
    4: "Antimony",
    5: "Boron",
    6: "BF2",
    7: "Aluminum",
    8: "Nitrogen",
    10: "O2",
    11: "H2O",
    12: "Trap",
    13: "Gold",
    14: "Potential",
    15: "Sxx",
    16: "Syy",
    17: "Sxy",
    18: "Cs",
    19: "DELA",
    20: "ArsenicActive",
    21: "PhosphorusActive",
    22: "AntimonyActive",
    23: "BoronActive",
    24: "AluminumActive",
    25: "NitrogenActive",
    27: "I311",
    28: "BoronClustered",
    29: "BoronClusterInterstitials",
    30: "PhosphorusTrapped",
    31: "Beryllium",
    32: "BerylliumActive",
    33: "Magnesium",
    34: "MagnesiumActive",
    35: "Selenium",
    36: "SeleniumActive",
    37: "Silicon",
    38: "SiliconActive",
    39: "Tin",
    40: "TinActive",
    41: "Germanium",
    42: "GermaniumActive",
    43: "Zinc",
    44: "ZincActive",
    45: "Carbon",
    46: "CarbonActive",
    47: "Generic",
    48: "GenericActive",
    49: "BoronTrapped",
    50: "Damage",   # implant damage (amorphous Si above amorph.thr; SUPREM DAM, 2026-12-09)
    51: "Ga",
    60: "Psi",
    61: "Electron",
    62: "Hole",
    70: "XVEL",
    71: "YVEL",
}


@dataclass
class Region:
    index: int
    material_id: int
    material: str


@dataclass
class SupremStructure:
    path: Path
    points: np.ndarray
    triangles: np.ndarray
    triangle_regions: np.ndarray
    regions: dict[int, Region]
    solution_ids: list[int]
    solution_names: list[str]
    solutions: dict[tuple[int, int], np.ndarray]
    point_fields: dict[str, np.ndarray] | None = None
    cell_fields: dict[str, np.ndarray] | None = None
    vector_fields: dict[str, np.ndarray] | None = None

    @property
    def fields(self) -> list[str]:
        names = ["Material"]
        names.extend(self.solution_names)
        for field_names in (self.point_fields, self.cell_fields):
            if field_names:
                for name in field_names:
                    if name not in names:
                        names.append(name)
        derived = ["Donor", "Acceptor", "NetDoping"] + (["NetActive"] if has_active_species(self) else [])
        for name in derived:
            if name not in names:
                names.append(name)
        return names


def read_suprem(path: str | Path) -> SupremStructure:
    path = Path(path)
    points: dict[int, tuple[float, float]] = {}
    triangles: list[tuple[int, int, int]] = []
    triangle_regions: list[int] = []
    regions: dict[int, Region] = {}
    solution_ids: list[int] = []
    solution_names: list[str] = []
    solutions: dict[tuple[int, int], np.ndarray] = {}

    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            if not raw.strip():
                continue
            parts = raw.split()
            tag = parts[0]
            if tag == "c":
                idx = int(parts[1]) - 1
                points[idx] = (float(parts[2]), float(parts[3]))
            elif tag == "t":
                region = int(parts[2]) - 1
                c1 = int(parts[3]) - 1
                c2 = int(parts[4]) - 1
                c3 = int(parts[5]) - 1
                triangles.append((c1, c2, c3))
                triangle_regions.append(region)
            elif tag == "r":
                idx = int(parts[1]) - 1
                material_id = int(parts[2])
                material = MATERIALS.get(material_id, f"material_{material_id}")
                regions[idx] = Region(idx, material_id, material)
            elif tag == "s":
                count = int(parts[1])
                solution_ids = [int(value) for value in parts[2 : 2 + count]]
                solution_names = [
                    DOPANTS.get(value, f"species_{value}") for value in solution_ids
                ]
            elif tag == "n":
                if not solution_ids:
                    continue
                node = int(parts[1])
                material_id = int(parts[2])
                values = np.array(
                    [float(value) for value in parts[3 : 3 + len(solution_ids)]],
                    dtype=float,
                )
                solutions[(node, material_id)] = values

    if not points:
        raise ValueError(f"{path} has no SUPREM coordinate records")
    if not triangles:
        raise ValueError(f"{path} has no SUPREM triangle records")

    point_array = np.full((max(points) + 1, 2), np.nan, dtype=float)
    for idx, point in points.items():
        point_array[idx] = point

    return SupremStructure(
        path=path,
        points=point_array,
        triangles=np.array(triangles, dtype=int),
        triangle_regions=np.array(triangle_regions, dtype=int),
        regions=regions,
        solution_ids=solution_ids,
        solution_names=solution_names,
        solutions=solutions,
    )


def _looks_like_alt_str(path: Path) -> bool:
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            parts = raw.split()
            if not parts:
                continue
            if parts[0] in {"f3", "se", "sf", "sv"}:
                return True
            if parts[0] == "c" and len(parts) >= 4:
                try:
                    int(parts[1])
                except ValueError:
                    return True
            if parts[0] == "s" and len(parts) >= 2:
                try:
                    int(parts[1])
                except ValueError:
                    return True
    return False


# Medici/Genius TIF material names -> MATERIALS ids (others get ids from 100 up).
_TIF_MATERIAL_IDS = {
    "vacuum": 0, "sio2": 1, "ox": 1, "oxide": 1, "si3n4": 2, "nitride": 2,
    "si": 3, "silicon": 3, "poly": 4, "polysi": 4, "al": 6, "aluminum": 6,
    "gaas": 8, "ti": 9, "tisi2": 10, "mo": 11, "molybdenum": 11,
}
# TIF solution names -> viewer field names.
_TIF_SOLUTION_NAMES = {"Accept": "Acceptor", "Net": "NetDoping"}


def _looks_like_medici_tif(path: Path) -> bool:
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            if raw.strip():
                return raw.split()[0] == "h" and "TIF" in raw
    return False


def read_medici_tif(path: str | Path) -> SupremStructure:
    """Read a Medici-style TIF file (Genius TIFFile export, make_genius_contacts).

    Records: c idx x y [h]; t idx region c1 c2 c3 ...; q idx region c1..c4 ...;
    r idx material name; s count names...; n idx material values... (values
    are kept per node and material, like SUPREM solutions). Genius writes
    Net = Nd - Na and Total = Nd + Na; Donor/Acceptor are derived from them.
    """
    path = Path(path)
    points: dict[int, tuple[float, float]] = {}
    triangles: list[tuple[int, int, int]] = []
    triangle_regions: list[int] = []
    regions: dict[int, Region] = {}
    solution_names: list[str] = []
    solutions: dict[tuple[int, int], np.ndarray] = {}
    extra_ids: dict[str, int] = {}

    def material_id(name: str) -> int:
        key = name.casefold()
        if key in _TIF_MATERIAL_IDS:
            return _TIF_MATERIAL_IDS[key]
        return extra_ids.setdefault(key, 100 + len(extra_ids))

    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            parts = raw.split()
            if not parts:
                continue
            tag = parts[0]
            if tag == "c" and len(parts) >= 4:
                points[int(parts[1]) - 1] = (float(parts[2]), float(parts[3]))
            elif tag == "t" and len(parts) >= 6:
                region = int(parts[2]) - 1
                triangles.append(tuple(int(v) - 1 for v in parts[3:6]))
                triangle_regions.append(region)
            elif tag == "q" and len(parts) >= 7:
                region = int(parts[2]) - 1
                c1, c2, c3, c4 = (int(v) - 1 for v in parts[3:7])
                triangles.extend([(c1, c2, c3), (c1, c3, c4)])
                triangle_regions.extend([region, region])
            elif tag == "r" and len(parts) >= 3:
                idx = int(parts[1]) - 1
                mid = material_id(parts[2])
                regions[idx] = Region(idx, mid, MATERIALS.get(mid, parts[2]))
            elif tag == "s" and len(parts) >= 2:
                count = int(parts[1])
                solution_names = [_TIF_SOLUTION_NAMES.get(n, n) for n in parts[2 : 2 + count]]
            elif tag == "n" and solution_names and len(parts) >= 3 + len(solution_names):
                node = int(parts[1]) - 1
                values = np.array(parts[3 : 3 + len(solution_names)], dtype=float)
                solutions[(node, material_id(parts[2]))] = values

    if not points:
        raise ValueError(f"{path} has no TIF coordinate records")
    if not triangles:
        raise ValueError(f"{path} has no TIF triangle records")

    if (
        "NetDoping" in solution_names and "Total" in solution_names
        and "Donor" not in solution_names and "Acceptor" not in solution_names
    ):
        net_i = solution_names.index("NetDoping")
        tot_i = solution_names.index("Total")
        for key, row in solutions.items():
            donor = 0.5 * (row[tot_i] + row[net_i])
            acceptor = 0.5 * (row[tot_i] - row[net_i])
            solutions[key] = np.append(row, [donor, acceptor])
        solution_names = solution_names + ["Donor", "Acceptor"]

    point_array = np.full((max(points) + 1, 2), np.nan, dtype=float)
    for idx, point in points.items():
        point_array[idx] = point

    return SupremStructure(
        path=path,
        points=point_array,
        triangles=np.array(triangles, dtype=int),
        triangle_regions=np.array(triangle_regions, dtype=int),
        regions=regions,
        solution_ids=list(range(len(solution_names))),
        solution_names=solution_names,
        solutions=solutions,
    )


def read_alt_str(path: str | Path) -> SupremStructure:
    path = Path(path)
    points: list[tuple[float, float]] = []
    triangles: list[tuple[int, int, int]] = []
    triangle_regions: list[int] = []
    regions: dict[int, Region] = {}
    solution_names: list[str] = []
    field_values: dict[str, np.ndarray] = {}
    current_region: int | None = None

    pending_values: dict[int, list[float]] = {}

    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            parts = raw.split()
            if not parts:
                continue
            tag = parts[0]
            if tag == "c":
                if len(parts) < 3:
                    continue
                # This .str variant writes x=depth, y=lateral in cm. Display as
                # horizontal lateral y and vertical depth x, both in microns.
                depth_um = float(parts[1]) * 1.0e4
                lateral_um = float(parts[2]) * 1.0e4
                points.append((lateral_um, depth_um))
            elif tag == "s":
                solution_names = parts[1:]
            elif tag == "r":
                if len(parts) < 3:
                    continue
                current_region = int(parts[1])
                material = parts[2]
                regions[current_region] = Region(
                    current_region, current_region, material
                )
            elif tag == "n" and solution_names:
                node = int(parts[1])
                values = [float(value) for value in parts[2 : 2 + len(solution_names)]]
                if len(values) == len(solution_names):
                    pending_values[node] = values
            elif tag == "f3":
                if current_region is None:
                    continue
                tri = tuple(int(value) for value in parts[1:4])
                if len(tri) == 3:
                    triangles.append(tri)
                    triangle_regions.append(current_region)

    if not points:
        raise ValueError(f"{path} has no coordinate records")
    if not triangles:
        raise ValueError(f"{path} has no f3 triangle records")

    point_array = np.array(points, dtype=float)
    triangle_array = np.array(triangles, dtype=int)
    max_node = int(np.max(triangle_array))
    if max_node >= len(point_array):
        raise ValueError(
            f"{path} references point {max_node}, but only {len(point_array)} points exist"
        )

    if solution_names:
        for field_i, name in enumerate(solution_names):
            values = np.full(len(point_array), np.nan, dtype=float)
            for node, row in pending_values.items():
                if 0 <= node < len(values):
                    values[node] = row[field_i]
            field_values[name] = values

    return SupremStructure(
        path=path,
        points=point_array,
        triangles=triangle_array,
        triangle_regions=np.array(triangle_regions, dtype=int),
        regions=regions,
        solution_ids=list(range(len(solution_names))),
        solution_names=solution_names,
        solutions={},
        point_fields=field_values,
    )


VTK_DTYPES = {
    "Float32": np.dtype("<f4"),
    "Float64": np.dtype("<f8"),
    "Int8": np.dtype("i1"),
    "UInt8": np.dtype("u1"),
    "Int16": np.dtype("<i2"),
    "UInt16": np.dtype("<u2"),
    "Int32": np.dtype("<i4"),
    "UInt32": np.dtype("<u4"),
    "Int64": np.dtype("<i8"),
    "UInt64": np.dtype("<u8"),
}


def _strip_namespace(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _decode_vtu_appended_array(text: str, offset: int, compressed: bool) -> bytes:
    if compressed:
        # The header (3 + nblocks UInt32) and the compressed blocks are base64
        # encoded separately. Their lengths are known from the header, so cut
        # by length; splitting at '=' padding fails whenever a segment's byte
        # count is a multiple of 3 and so carries no padding.
        block_count = struct.unpack_from("<I", base64.b64decode(text[offset : offset + 8]), 0)[0]
        header_chars = 4 * ((4 * (3 + block_count) + 2) // 3)
        header = base64.b64decode(text[offset : offset + header_chars])
        _, block_size, last_block_size = struct.unpack_from("<III", header, 0)
        sizes = struct.unpack_from("<" + "I" * block_count, header, 12)
        total_size = sum(sizes)
        pos = offset + header_chars
        compressed_payload = base64.b64decode(text[pos : pos + 4 * ((total_size + 2) // 3)])
        if len(compressed_payload) < total_size:
            raise ValueError("VTU appended data is truncated")
        chunks = []
        payload_pos = 0
        for size in sizes:
            block = compressed_payload[payload_pos : payload_pos + size]
            payload_pos += size
            chunks.append(zlib.decompress(block))
        payload = b"".join(chunks)
        expected = block_size * max(block_count - 1, 0) + last_block_size
        return payload[:expected]
    seg = text[offset:]
    byte_count = struct.unpack("<I", base64.b64decode(seg[:8])[:4])[0]
    if byte_count == 0:
        return b""
    if seg[6:8] == "==":
        nchars = 4 * ((byte_count + 2) // 3)
        return base64.b64decode(seg[8 : 8 + nchars])[:byte_count]
    nchars = 4 * ((4 + byte_count + 2) // 3)
    return base64.b64decode(seg[:nchars])[4 : 4 + byte_count]


def _read_vtu_array(
    element: ET.Element, appended: str, compressed: bool
) -> np.ndarray:
    dtype_name = element.attrib["type"]
    dtype = VTK_DTYPES.get(dtype_name)
    if dtype is None:
        raise ValueError(f"unsupported VTU array type {dtype_name!r}")

    fmt = element.attrib.get("format", "ascii")
    components = int(element.attrib.get("NumberOfComponents", "1"))
    if fmt == "appended":
        payload = _decode_vtu_appended_array(appended, int(element.attrib["offset"]), compressed)
        values = np.frombuffer(payload, dtype=dtype).copy()
    elif fmt == "ascii":
        text = element.text or ""
        values = np.fromstring(text, sep=" ", dtype=dtype)
    else:
        raise ValueError(f"unsupported VTU array format {fmt!r}")

    if components > 1:
        values = values.reshape((-1, components))
    return values


def _vtu_region_map(root: ET.Element) -> dict[int, Region]:
    regions: dict[int, Region] = {}
    for element in root.iter():
        if _strip_namespace(element.tag) != "region":
            continue
        if "id" not in element.attrib:
            continue
        idx = int(element.attrib["id"])
        material = element.attrib.get("material") or element.attrib.get("name") or "region"
        material_id = next(
            (mid for mid, name in MATERIALS.items() if name == material),
            idx,
        )
        regions[idx] = Region(idx, material_id, material)
    return regions


def read_vtu(path: str | Path) -> SupremStructure:
    path = Path(path)
    raw = path.read_bytes()
    root = ET.fromstring(raw)
    compressed = "compressor" in root.attrib

    appended_text = ""
    for element in root.iter():
        if _strip_namespace(element.tag) == "AppendedData":
            appended_text = element.text or ""
            break
    appended_text = "".join(appended_text.split())
    appended = ""
    if appended_text:
        if not appended_text.startswith("_"):
            raise ValueError("VTU appended data is missing the '_' marker")
        appended = appended_text[1:]

    point_data: dict[str, np.ndarray] = {}
    cell_data: dict[str, np.ndarray] = {}
    point_vectors: dict[str, np.ndarray] = {}
    cell_vectors: dict[str, np.ndarray] = {}
    points = None
    connectivity = None
    offsets = None
    cell_types = None

    current_section = ""
    for element in root.iter():
        tag = _strip_namespace(element.tag)
        if tag in {"PointData", "CellData", "Points", "Cells"}:
            current_section = tag
            continue
        if tag != "DataArray":
            continue

        name = element.attrib.get("Name", "")
        components = int(element.attrib.get("NumberOfComponents", "1"))
        if current_section in {"PointData", "CellData"} and components not in {1, 2, 3}:
            continue
        array = _read_vtu_array(element, appended, compressed)

        if current_section == "Points":
            points = array[:, :2]
        elif current_section == "Cells":
            if name == "connectivity":
                connectivity = array.astype(int)
            elif name == "offsets":
                offsets = array.astype(int)
            elif name == "types":
                cell_types = array.astype(int)
        elif current_section == "PointData" and name:
            if components == 1:
                point_data[name] = array.astype(float)
            elif components in {2, 3}:
                point_vectors[name] = array[:, :2].astype(float)
        elif current_section == "CellData" and name:
            if components == 1:
                cell_data[name] = array.astype(float)
            elif components in {2, 3}:
                cell_vectors[name] = array[:, :2].astype(float)

    if points is None or connectivity is None or offsets is None:
        raise ValueError(f"{path} is missing VTU points or cells")

    triangles: list[tuple[int, int, int]] = []
    source_cell_indices: list[int] = []
    start = 0
    for cell_i, stop in enumerate(offsets):
        cell = connectivity[start:stop]
        start = int(stop)
        vtk_type = int(cell_types[cell_i]) if cell_types is not None else 5
        if vtk_type == 5 and len(cell) == 3:
            triangles.append((int(cell[0]), int(cell[1]), int(cell[2])))
            source_cell_indices.append(cell_i)
        elif vtk_type in {7, 9} and len(cell) >= 4:
            first = int(cell[0])
            for i in range(1, len(cell) - 1):
                triangles.append((first, int(cell[i]), int(cell[i + 1])))
                source_cell_indices.append(cell_i)

    if not triangles:
        raise ValueError(f"{path} has no plottable triangle cells")

    regions = _vtu_region_map(root)
    region_field = cell_data.get("region")
    if region_field is None:
        triangle_regions = np.zeros(len(triangles), dtype=int)
        if not regions:
            regions[0] = Region(0, 0, "region_0")
    else:
        triangle_regions = region_field[source_cell_indices].astype(int)
        if not regions:
            for region_id in sorted(set(int(value) for value in triangle_regions)):
                regions[region_id] = Region(region_id, region_id, f"region_{region_id}")

    expanded_cell_data = {
        name: values[source_cell_indices].astype(float)
        for name, values in cell_data.items()
        if len(values) >= max(source_cell_indices) + 1
    }
    tri_arr = np.array(triangles, dtype=int)
    expanded_vectors: dict[str, np.ndarray] = {
        name: values[source_cell_indices].astype(float)
        for name, values in cell_vectors.items()
        if len(values) >= max(source_cell_indices) + 1
    }
    for name, values in point_vectors.items():
        if name not in expanded_vectors and len(values) >= len(points):
            expanded_vectors[name] = values[tri_arr].mean(axis=1).astype(float)

    return SupremStructure(
        path=path,
        points=points.astype(float),
        triangles=tri_arr,
        triangle_regions=triangle_regions,
        regions=regions,
        solution_ids=[],
        solution_names=[],
        solutions={},
        point_fields=point_data,
        cell_fields=expanded_cell_data,
        vector_fields=expanded_vectors or None,
    )


def read_structure(path: str | Path) -> SupremStructure:
    suffix = Path(path).suffix.lower()
    if suffix == ".vtu":
        return read_vtu(path)
    if _looks_like_medici_tif(Path(path)):
        return read_medici_tif(path)
    if _looks_like_alt_str(Path(path)):
        return read_alt_str(path)
    return read_suprem(path)


def _solution_index(structure: SupremStructure, names: list[str]) -> int | None:
    for name in names:
        if name in structure.solution_names:
            return structure.solution_names.index(name)
    return None


# Net doping fields. NetDoping is the net chemical doping (total donors - total acceptors): an
# implant shows as soon as it is done. NetActive counts only the active (electrically effective)
# part, which in a SUPREM-IV structure appears after an anneal activates the dopant. Files that
# store a net doping themselves (Genius .tif/.vtu) keep theirs as NetDoping.
NET_FIELDS = ("NetDoping", "NetActive")
NET_LABELS = {"NetDoping": "Net doping", "NetActive": "Net active doping"}
DONOR_SPECIES = ("Arsenic", "Phosphorus", "Antimony")
ACCEPTOR_SPECIES = ("Boron", "Aluminum")


def is_net_field(field: str | None) -> bool:
    return field in NET_FIELDS


def has_active_species(structure: SupremStructure) -> bool:
    return any(f"{n}Active" in structure.solution_names for n in DONOR_SPECIES + ACCEPTOR_SPECIES)


def doping_terms(structure: SupremStructure, field: str) -> list[tuple[int, float]] | None:
    """(solution index, sign) summed for Donor, Acceptor, NetDoping (chemical: total
    concentrations) and NetActive (active ones) of a SUPREM structure; None for other fields."""
    if field not in ("Donor", "Acceptor", "NetDoping", "NetActive"):
        return None
    active = field == "NetActive"

    def index(name):
        order = [f"{name}Active", name] if active else [name, f"{name}Active"]
        return _solution_index(structure, order)

    donors = [(index(n), 1.0) for n in DONOR_SPECIES] if field != "Acceptor" else []
    acceptors = [(index(n), 1.0 if field == "Acceptor" else -1.0) for n in ACCEPTOR_SPECIES] if field != "Donor" else []
    return [(i, sign) for i, sign in donors + acceptors if i is not None]


def material_entries(structure: SupremStructure) -> list[tuple[int, str]]:
    entries = {}
    for region in structure.regions.values():
        entries[region.material_id] = region.material
    return sorted(entries.items())


def material_values(structure: SupremStructure) -> np.ndarray:
    values = np.full(len(structure.triangles), np.nan, dtype=float)
    material_to_value = {
        material_id: i for i, (material_id, _) in enumerate(material_entries(structure))
    }
    for i, region_id in enumerate(structure.triangle_regions):
        region = structure.regions.get(int(region_id))
        if region is not None:
            values[i] = material_to_value[region.material_id]
    return values


def add_material_legend(ax, structure: SupremStructure, cmap) -> None:
    from matplotlib.patches import Patch

    handles = []
    for i, (material_id, material) in enumerate(material_entries(structure)):
        handles.append(
            Patch(
                facecolor=cmap(i),
                edgecolor="black",
                linewidth=0.5,
                label=f"{material}  id {material_id}",
            )
        )
    ax.legend(
        handles=handles,
        title="Materials",
        loc="upper left",
        bbox_to_anchor=(1.02, 1.0),
        borderaxespad=0.0,
        frameon=True,
    )


def apply_gui_layout(fig, field: str) -> None:
    if fig.get_layout_engine() is not None:  # constrained layout places the legend itself
        return
    if field == "Material":
        fig.subplots_adjust(left=0.08, right=0.78, bottom=0.1, top=0.9)
    else:
        fig.subplots_adjust(left=0.08, right=0.88, bottom=0.1, top=0.9)


def scalar_values(structure: SupremStructure, field: str) -> np.ndarray:
    if field == "Material":
        return material_values(structure)

    point_fields = structure.point_fields or {}
    cell_fields = structure.cell_fields or {}
    if field == "Donor":
        for name in ("Nd[cm-3]", "Donor", "donor"):
            if name in point_fields or name in cell_fields:
                return scalar_values(structure, name)
    elif field == "Acceptor":
        for name in ("Na[cm-3]", "Acceptor", "acceptor"):
            if name in point_fields or name in cell_fields:
                return scalar_values(structure, name)
    elif field == "NetDoping":
        for name in ("net_doping[cm-3]", "NetDoping", "net_doping", "Net Doping"):
            if name in point_fields or name in cell_fields:
                return scalar_values(structure, name)

    if field in cell_fields:
        return cell_fields[field].astype(float)
    if field in point_fields:
        values = np.full(len(structure.triangles), np.nan, dtype=float)
        point_values = point_fields[field]
        for tri_i, tri in enumerate(structure.triangles):
            samples = point_values[tri]
            finite = np.isfinite(samples)
            if np.any(finite):
                values[tri_i] = float(np.mean(samples[finite]))
        return values

    if field in structure.solution_names:
        terms = [(structure.solution_names.index(field), 1.0)]
    else:
        terms = doping_terms(structure, field)
        if terms is None:
            raise ValueError(f"unknown field {field!r}")

    values = np.full(len(structure.triangles), np.nan, dtype=float)
    for tri_i, region_id in enumerate(structure.triangle_regions):
        region = structure.regions.get(int(region_id))
        if region is None:
            continue
        material_id = region.material_id
        tri = structure.triangles[tri_i]
        samples = []
        for node in tri:
            data = structure.solutions.get((int(node), material_id))
            if data is None:
                continue
            samples.append(sum(sign * data[idx] for idx, sign in terms))
        if samples:
            values[tri_i] = float(np.mean(samples))
    return values


def transform_values(
    values: np.ndarray, field: str, log10: bool, abs_first: bool = False
) -> tuple[np.ndarray, str]:
    """Apply optional abs() and log10() to a scalar field.

    NetDoping (and abs_first) are always treated as unsigned magnitudes under
    log10 — log10 of NetDoping is `log10(max(|x|, 1))` regardless of abs.
    """
    title_field = field
    if field == "Material":
        return values, title_field
    if abs_first:
        values = np.abs(values)
        title_field = f"abs({field})"
    if log10:
        # For NetDoping (and anything where the user already asked for abs),
        # take the magnitude before log10 so the result is always non-negative.
        use_abs = abs_first or is_net_field(field)
        if use_abs:
            values = np.log10(np.maximum(np.abs(values), 1.0))
            title_field = f"log10(abs({field}))" if not abs_first else f"log10({title_field})"
        else:
            values = np.log10(np.maximum(values, 1.0))
            title_field = f"log10({field})"
    return values, title_field


# --- Signed-log net doping map (Sentaurus-style: p-type blue, n-type red) ----
#
# Each value is shown in "signed decades" d = sign(N) * log10(|N|), so
# -18 means 1e18 cm-3 acceptors and +20 means 1e20 cm-3 donors. The decades
# below DOPING_LOG_FLOOR (1e12 cm-3) carry no information and would leave an
# empty band in the middle of the colour bar, so the colour axis squeezes them
# to a thin green band at the metallurgical junction.
DOPING_LOG_FLOOR = 12.0
_DOPING_FLOOR_SLOPE = 0.05   # colour width of the squeezed sub-floor band

_DOPING_COLOURS = (
    (0.00, "#00008c"),   # heavily p-type: deep blue
    (0.18, "#0032ff"),
    (0.36, "#00b4ff"),   # lightly p-type: cyan
    (0.50, "#00d250"),   # junction: green
    (0.62, "#e6e600"),   # lightly n-type: yellow
    (0.80, "#ff8200"),   # orange
    (1.00, "#b40000"),   # heavily n-type: dark red
)


def signed_doping_map(field: str, log10: bool, abs_first: bool = False) -> bool:
    """True when a 2D map of `field` uses the signed-log doping palette."""
    return is_net_field(field) and log10 and not abs_first


def signed_log_decades(values: np.ndarray) -> np.ndarray:
    """sign(N) * log10(max(|N|, 1)): the user-facing scale (min/max, status)."""
    values = np.asarray(values, dtype=float)
    return np.sign(values) * np.log10(np.maximum(np.abs(values), 1.0))


def _doping_colour_axis(decades) -> np.ndarray:
    """Map signed decades onto the colour axis, squeezing |d| < floor."""
    floor = DOPING_LOG_FLOOR
    squeeze = floor * (1.0 - _DOPING_FLOOR_SLOPE)
    big = 1.0e3
    return np.interp(
        np.asarray(decades, dtype=float),
        [-big, -floor, floor, big],
        [-big + squeeze, -floor * _DOPING_FLOOR_SLOPE, floor * _DOPING_FLOOR_SLOPE, big - squeeze],
    )


def doping_colormap():
    from matplotlib.colors import LinearSegmentedColormap

    cmap = LinearSegmentedColormap.from_list("signed_doping", list(_DOPING_COLOURS))
    return cmap.with_extremes(bad="#b4b4b4")   # metals: plain gray, as in Sentaurus


@dataclass
class ColourMap:
    """What tripcolor/colorbar need for a scalar (non-Material) field map."""

    values: np.ndarray            # plotted face values
    cmap: object
    vmin: float | None
    vmax: float | None
    ticks: list[float] | None = None
    ticklabels: list[str] | None = None


def field_colour_map(
    display_values: np.ndarray,
    field: str,
    log10: bool,
    abs_first: bool = False,
    vmin: float | None = None,
    vmax: float | None = None,
) -> ColourMap:
    """Colour mapping for a scalar field already passed through the display transform.

    For the signed doping map `display_values` are signed decades (see
    `signed_log_decades`) and `vmin`/`vmax` are in the same units; with no
    limits the scale is symmetric about the junction so green always means
    |N| < 1e12 and the two dopant types keep their colours.
    """
    if not signed_doping_map(field, log10, abs_first):
        return ColourMap(display_values, "viridis", vmin, vmax)

    finite = display_values[np.isfinite(display_values)]
    top = float(np.max(np.abs(finite))) if finite.size else 20.0
    top = max(top, DOPING_LOG_FLOOR + 1.0)
    lo = -top if vmin is None else float(vmin)
    hi = top if vmax is None else float(vmax)

    ticks: list[float] = []
    labels: list[str] = []
    first = int(math.ceil(DOPING_LOG_FLOOR))
    last = int(math.floor(max(abs(lo), abs(hi))))
    step = 2 if last - first > 6 else 1
    for decade in range(first + step, last + 1, step):
        for sign in (-1, 1):
            if lo <= sign * decade <= hi:
                ticks.append(sign * decade)
                labels.append(f"{'-' if sign < 0 else ''}1e{decade}")
    if lo <= 0.0 <= hi:
        ticks.append(0.0)
        labels.append("0")
    order = np.argsort(ticks)
    return ColourMap(
        values=_doping_colour_axis(display_values),
        cmap=doping_colormap(),
        vmin=float(_doping_colour_axis(lo)),
        vmax=float(_doping_colour_axis(hi)),
        ticks=[float(_doping_colour_axis(ticks[i])) for i in order],
        ticklabels=[labels[i] for i in order],
    )


# Conductors, where doping has no meaning. Matched by material name: VTU and
# TIF files number their regions independently of the SUPREM MATERIALS ids.
_METAL_NAMES = {"al", "aluminum", "ti", "tisi2", "mo", "molybdenum", "elec", "electrode", "metal", "cu",
                "copper", "w", "tungsten", "tin", "cosi2", "nisi", "wsi2", "pt", "au"}


def field_display_values(
    structure: SupremStructure,
    values: np.ndarray,
    field: str,
    log10: bool,
    abs_first: bool = False,
) -> tuple[np.ndarray, str]:
    """2D-map counterpart of `transform_values`: signed decades for NetDoping.

    In the signed doping map metal triangles are blanked (drawn gray) rather
    than shown in the junction colour.
    """
    if not signed_doping_map(field, log10, abs_first):
        return transform_values(values, field, log10, abs_first)
    decades = signed_log_decades(values)
    for tri_i, region_id in enumerate(structure.triangle_regions):
        region = structure.regions.get(int(region_id))
        if region is not None and region.material.casefold() in _METAL_NAMES:
            decades[tri_i] = np.nan
    return decades, f"{field} [cm-3] (signed log10: + donor, - acceptor)"


def node_field_values(
    structure: SupremStructure,
    field: str | None,
    material_id: int,
    terms: list[tuple[str, float]] | None = None,
) -> np.ndarray | None:
    """`field` at every mesh point as material `material_id` sees it (NaN elsewhere); None when the
    structure has no point data for it (a cell-only field).

    A SUPREM structure keeps one solution per (node, material), so at an interface each material
    has its own value. VTU and TIF files have one value per point. terms=[(solution, sign), ...]
    sums SUPREM solutions instead of `field` (the net chemical doping of a process step)."""
    point_fields = structure.point_fields or {}
    aliases = {"NetDoping": ("net_doping[cm-3]", "NetDoping", "net_doping", "Net Doping"),
               "Donor": ("Nd[cm-3]", "Donor", "donor"), "Acceptor": ("Na[cm-3]", "Acceptor", "acceptor")}
    if terms is None:
        for name in (field, *aliases.get(field, ())):
            if name in point_fields:
                return np.asarray(point_fields[name], dtype=float)
        if field in structure.solution_names:
            indices = [(structure.solution_names.index(field), 1.0)]
        else:
            indices = doping_terms(structure, field)
            if indices is None:
                return None
    else:
        indices = [(_solution_index(structure, [name]), sign) for name, sign in terms]
    indices = [(index, sign) for index, sign in indices if index is not None]
    if not indices or not structure.solutions:
        return None
    values = np.full(len(structure.points), np.nan, dtype=float)
    for (node, owner), data in structure.solutions.items():
        if owner == material_id and 0 <= node < len(values):
            values[node] = sum(sign * data[index] for index, sign in indices)
    return values


def node_colour_values(values: np.ndarray, field: str, log10: bool, abs_first: bool = False) -> np.ndarray:
    """Point values on the colour axis of `field_colour_map` (what its face values would be)."""
    if signed_doping_map(field, log10, abs_first):
        return _doping_colour_axis(signed_log_decades(values))
    return transform_values(values, field, log10, abs_first)[0]


def draw_smooth_field(ax, structure: SupremStructure, field: str | None, colours: ColourMap, log10: bool,
                      abs_first: bool = False, keep: np.ndarray | None = None,
                      terms: list[tuple[str, float]] | None = None, subdivisions: int = 2,
                      limits: tuple[float, float] | None = None):
    """Interpolated (Gouraud) shading of a scalar field, one material at a time, over the flat map.

    The flat map gives each triangle one colour, so a junction follows the mesh in steps; shading
    between the nodes draws it as a surface. Each triangle is split 4**subdivisions times and filled from
    a C1 cubic through the node values (matplotlib's CubicTriInterpolator), so a junction between two
    nodes curves smoothly instead of zig-zagging along element edges. Every node keeps its value: the
    junction is not moved, only drawn without the element-sized steps. A material's nodes never blend
    with another's (an interface keeps both sides). Triangles with an undefined node,
    metals, and cell-only fields keep their flat colour. keep: the triangles to shade (default all).
    limits: the flat map's colour limits (artist.get_clim()), needed when `colours` leaves them to
    autoscaling: each material would otherwise scale to its own range.
    Returns the last artist drawn, or None."""
    import matplotlib.tri as mtri

    if field == "Material":
        return None
    triangles = np.asarray(structure.triangles)
    regions = np.asarray(structure.triangle_regions)
    owners: dict[int, list[int]] = {}
    for region_id in np.unique(regions):
        region = structure.regions.get(int(region_id))
        if region is not None and region.material.casefold() not in _METAL_NAMES:
            owners.setdefault(region.material_id, []).append(int(region_id))
    coords = np.nan_to_num(structure.points, nan=0.0, posinf=0.0, neginf=0.0)
    vmin, vmax = limits if limits is not None else (colours.vmin, colours.vmax)
    artist = None
    for material_id, region_ids in owners.items():
        chosen = np.isin(regions, region_ids)
        if keep is not None:
            chosen &= keep
        if not chosen.any():
            continue
        values = node_field_values(structure, field, material_id, terms)
        if values is None:
            return artist
        plotted = node_colour_values(values, field or "NetDoping", log10, abs_first)
        chosen &= np.all(np.isfinite(plotted[triangles]), axis=1)
        if not chosen.any():
            continue
        mesh = mtri.Triangulation(coords[:, 0], coords[:, 1], triangles[chosen])
        used = np.unique(triangles[chosen])
        low, high = float(np.min(plotted[used])), float(np.max(plotted[used]))
        plotted = np.nan_to_num(plotted)
        if subdivisions > 0:
            try:
                interpolator = mtri.CubicTriInterpolator(mesh, plotted, kind="geom")
                mesh, plotted = mtri.UniformTriRefiner(mesh).refine_field(
                    plotted, triinterpolator=interpolator, subdiv=subdivisions)
                # a cubic overshoots next to a jump: keep it inside the range of the node values
                plotted = np.clip(np.nan_to_num(plotted), low, high)
            except (ValueError, RuntimeError):   # a degenerate patch: linear shading
                mesh = mtri.Triangulation(coords[:, 0], coords[:, 1], triangles[chosen])
                plotted = np.nan_to_num(node_colour_values(values, field or "NetDoping", log10, abs_first))
        artist = ax.tripcolor(mesh, plotted, shading="gouraud", cmap=colours.cmap,
                              vmin=vmin, vmax=vmax, rasterized=True)
    return artist


def add_field_colorbar(fig, ax, artist, colours: ColourMap, label: str):
    cbar = fig.colorbar(artist, ax=ax)
    cbar.set_label(label)
    if colours.ticks:
        cbar.set_ticks(colours.ticks)
        cbar.set_ticklabels(colours.ticklabels)
    return cbar


def _solution_eval_spec(structure: SupremStructure, field: str) -> tuple[list[int], list[int]] | None:
    """Return (pos_indices, neg_indices) into structure.solutions for a SUPREM field, or None."""
    if not structure.solutions:
        return None
    cell_fields = structure.cell_fields or {}
    if field in cell_fields:
        return None
    if field in structure.solution_names:
        return ([structure.solution_names.index(field)], [])
    terms = doping_terms(structure, field)
    if terms is not None:
        return ([i for i, sign in terms if sign > 0], [i for i, sign in terms if sign < 0])
    if field in structure.solution_names:
        return ([structure.solution_names.index(field)], [])
    raise ValueError(f"unknown field {field!r}")


def sample_line_profile(
    structure: SupremStructure,
    field: str,
    log10: bool,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    samples: int,
    abs_first: bool = False,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, str]:
    if field == "Material":
        raise ValueError("line profiles are for scalar fields, not Material")
    if samples < 2:
        raise ValueError("line profile needs at least 2 samples")

    xs = np.linspace(x0, x1, samples)
    ys = np.linspace(y0, y1, samples)
    point_fields = structure.point_fields or {}
    if field in point_fields:
        point_values, title_field = transform_values(
            point_fields[field].astype(float), field, log10, abs_first
        )
        values = interpolate_line_values(structure, point_values, xs, ys)
    else:
        spec = _solution_eval_spec(structure, field)
        if spec is not None:
            raw_values = interpolate_line_solutions(structure, spec[0], spec[1], xs, ys)
            values, title_field = transform_values(raw_values, field, log10, abs_first)
        else:
            face_values = scalar_values(structure, field)
            face_values, title_field = transform_values(face_values, field, log10, abs_first)
            point_values = face_to_point_values(structure, face_values)
            values = interpolate_line_values(structure, point_values, xs, ys)

    distances = np.hypot(xs - x0, ys - y0)
    return distances, values, xs, ys, title_field


def interpolate_line_solutions(
    structure: SupremStructure,
    pos_indices: list[int],
    neg_indices: list[int],
    xs: np.ndarray,
    ys: np.ndarray,
) -> np.ndarray:
    """Material-isolated P1 interpolation from structure.solutions[(node, mat_id)].

    Avoids cross-material bleeding at shared interface vertices (e.g. SiO2 boron
    bleeding onto the silicon side of a gate oxide).
    """
    coords = structure.points[structure.triangles]
    mins = np.nanmin(coords, axis=1)
    maxs = np.nanmax(coords, axis=1)
    a = coords[:, 0, :]
    b = coords[:, 1, :]
    c = coords[:, 2, :]
    v0 = b - a
    v1 = c - a
    denom = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    values = np.full(len(xs), np.nan, dtype=float)
    sols = structure.solutions
    regs = structure.regions
    tri_regs = structure.triangle_regions
    tris = structure.triangles

    for i, (x, y) in enumerate(zip(xs, ys)):
        candidates = (
            (x >= mins[:, 0] - 1e-12)
            & (x <= maxs[:, 0] + 1e-12)
            & (y >= mins[:, 1] - 1e-12)
            & (y <= maxs[:, 1] + 1e-12)
            & (np.abs(denom) > 1e-30)
        )
        candidate_indices = np.flatnonzero(candidates)
        if not len(candidate_indices):
            continue
        v2 = np.array([x, y], dtype=float) - a[candidate_indices]
        candidate_v0 = v0[candidate_indices]
        candidate_v1 = v1[candidate_indices]
        candidate_denom = denom[candidate_indices]
        u = (v2[:, 0] * candidate_v1[:, 1] - candidate_v1[:, 0] * v2[:, 1]) / candidate_denom
        v = (candidate_v0[:, 0] * v2[:, 1] - v2[:, 0] * candidate_v0[:, 1]) / candidate_denom
        w = 1.0 - u - v
        inside = np.flatnonzero((u >= -1e-10) & (v >= -1e-10) & (w >= -1e-10))
        if not len(inside):
            continue
        k = int(inside[0])
        tri_index = int(candidate_indices[k])
        reg = regs.get(int(tri_regs[tri_index]))
        if reg is None:
            continue
        mat_id = reg.material_id
        tri = tris[tri_index]
        tri_vals = []
        ok = True
        for node in tri:
            data = sols.get((int(node), mat_id))
            if data is None:
                ok = False
                break
            val = 0.0
            for idx in pos_indices:
                val += float(data[idx])
            for idx in neg_indices:
                val -= float(data[idx])
            tri_vals.append(val)
        if ok:
            values[i] = w[k] * tri_vals[0] + u[k] * tri_vals[1] + v[k] * tri_vals[2]
    return values


def interpolate_line_values(
    structure: SupremStructure, point_values: np.ndarray, xs: np.ndarray, ys: np.ndarray
) -> np.ndarray:
    coords = structure.points[structure.triangles]
    mins = np.nanmin(coords, axis=1)
    maxs = np.nanmax(coords, axis=1)
    a = coords[:, 0, :]
    b = coords[:, 1, :]
    c = coords[:, 2, :]
    v0 = b - a
    v1 = c - a
    denom = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    values = np.full(len(xs), np.nan, dtype=float)

    for i, (x, y) in enumerate(zip(xs, ys)):
        candidates = (
            (x >= mins[:, 0] - 1e-12)
            & (x <= maxs[:, 0] + 1e-12)
            & (y >= mins[:, 1] - 1e-12)
            & (y <= maxs[:, 1] + 1e-12)
            & (np.abs(denom) > 1e-30)
        )
        candidate_indices = np.flatnonzero(candidates)
        if not len(candidate_indices):
            continue
        v2 = np.array([x, y], dtype=float) - a[candidate_indices]
        candidate_v0 = v0[candidate_indices]
        candidate_v1 = v1[candidate_indices]
        candidate_denom = denom[candidate_indices]
        u = (v2[:, 0] * candidate_v1[:, 1] - candidate_v1[:, 0] * v2[:, 1]) / candidate_denom
        v = (candidate_v0[:, 0] * v2[:, 1] - v2[:, 0] * candidate_v0[:, 1]) / candidate_denom
        w = 1.0 - u - v
        inside = np.flatnonzero((u >= -1e-10) & (v >= -1e-10) & (w >= -1e-10))
        if not len(inside):
            continue
        tri_index = candidate_indices[int(inside[0])]
        tri_values = point_values[structure.triangles[tri_index]]
        if np.all(np.isfinite(tri_values)):
            values[i] = (
                w[inside[0]] * tri_values[0]
                + u[inside[0]] * tri_values[1]
                + v[inside[0]] * tri_values[2]
            )
    return values


def plot_line_profile(
    structure: SupremStructure,
    field: str,
    log10: bool,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    samples: int,
    output: str | None = None,
    show: bool = True,
    abs_first: bool = False,
):
    import matplotlib.pyplot as plt

    distances, values, _, _, title_field = sample_line_profile(
        structure, field, log10, x0, y0, x1, y1, samples, abs_first=abs_first
    )
    finite = np.isfinite(values)
    if not np.any(finite):
        raise ValueError("line does not intersect plottable scalar data")

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.scatter(distances[finite], values[finite], s=18)
    ax.plot(distances[finite], values[finite], linewidth=0.8, alpha=0.6)
    ax.set_title(f"{structure.path.name}: {title_field} line profile")
    ax.set_xlabel("distance along line [um]")
    ax.set_ylabel(title_field)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    if output:
        fig.savefig(output, dpi=180)
    if show:
        plt.show()
    else:
        plt.close(fig)


def save_line_profile_csv(
    path: str | Path,
    distances: np.ndarray,
    xs: np.ndarray,
    ys: np.ndarray,
    values: np.ndarray,
    value_name: str,
) -> None:
    with Path(path).open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["distance_um", "x_um", "y_um", value_name])
        for distance, x, y, value in zip(distances, xs, ys, values):
            writer.writerow([distance, x, y, value])


# --- Electrical results and CSV overlays -------------------------------------
#
# The viewer also plots electrical results: a Genius gnuplot table (.dat), a CSV
# or TSV table, or a workbench test (*.measurement.json, all of its curves). Any
# CSV (a measured curve or doping profile, e.g. decks/<flow>/reference/csv) can
# be overlaid on those plots and on a line profile: its first column is x, each
# other column one overlaid series.

CURVE_SUFFIXES = {".dat", ".csv", ".tsv"}
OVERLAY_COLOURS = ("#111111", "#b43a62", "#2f7d32", "#7a4fb5", "#c77700", "#00838f")


def is_curve_file(path: str | Path) -> bool:
    path = Path(path)
    return path.suffix.lower() in CURVE_SUFFIXES or path.name.endswith(".measurement.json")


def _workbench_module(name: str):
    """A module of the workbench (curves, electrical): the one table reader for both programs."""
    import importlib

    workbench = Path(__file__).resolve().parent.parent / "workbench"
    if str(workbench) not in sys.path:
        sys.path.append(str(workbench))
    return importlib.import_module(name)


def terminal_column(name: str) -> str:
    """I(drain[drain_to_region_1]) [A] -> I(drain) [A]: one column per terminal."""
    import re

    return re.sub(r"\(([^()\[\]]+)\[[^\]]*\]\)", r"(\1)", name)


@dataclass
class CurveSource:
    label: str
    columns: list[str]
    data: list
    y: str | None = None          # the test's own Y column for this curve (a Gummel plot: IC, IB)
    traced: bool = False          # from Genius's curve tracer, which drives the contact through a load resistor


def load_curve_sources(path: str | Path) -> tuple[list[CurveSource], tuple[str, str] | None]:
    """The curves of a table or a workbench test, and the test's (X, Y) columns."""
    path = Path(path)
    read_table = _workbench_module("curves").read_table
    if path.name.endswith(".measurement.json"):
        import json

        meta = json.loads(path.read_text(encoding="utf-8"))
        sources = []
        for curve in meta.get("curves", []):
            table = path.parent / curve["file"]
            if table.is_file():
                columns, data = read_table(table)
                sources.append(CurveSource(curve.get("name", table.stem), columns, data, curve.get("y")))
        if not sources:
            raise ValueError(f"{path.name}: none of its curve files exist yet (has the test run?).")
        return sources, (meta.get("x"), meta.get("y"))
    columns, data = read_table(path)
    with path.open(encoding="utf-8-sig", errors="replace") as stream:
        traced = any(line.startswith("# Plotname: DC curve trace") for line in islice(stream, 10))
    return [CurveSource(curve_name(path) or path.stem, columns, data, traced=traced)], None


def curve_column_names(sources: list[CurveSource]) -> list[str]:
    """Terminal-level column names present in any of the sources, in table order."""
    names: list[str] = []
    for source in sources:
        for column in source.columns:
            name = terminal_column(column)
            if name not in names:
                names.append(name)
    return names


def swept_voltage(source: CurveSource, names: list[str]) -> str | None:
    """The voltage to plot a curve against when no test names one: the swept terminal's applied voltage Vapp.

    For a traced curve it is the contact's own voltage P: Vapp there includes the drop across the tracer's load
    resistor, thousands of volts near breakdown. A contact resistance of the device's own is no reason to leave Vapp:
    it is part of what a measurement sees."""
    for name in names:
        values = curve_values(source, name) if name.startswith("Vapp(") else None
        if values is None or len(np.unique(values[np.isfinite(values)])) < 2:
            continue
        own = "P(" + name.removeprefix("Vapp(")
        return own if source.traced and own in names else name
    return None


def curve_values(source: CurveSource, name: str) -> np.ndarray | None:
    """A terminal column of one curve (summed over its boundaries); None if the table lacks it."""
    electrical = _workbench_module("electrical")
    try:
        return np.asarray(electrical.table_column(source.columns, source.data, name), dtype=float)
    except ValueError:
        return None


def is_terminal_table(columns: list[str]) -> bool:
    """A Genius table (or its CSV copy): terminal columns such as Vapp(gate) [V] and I(drain) [A]."""
    return any(terminal_column(column).startswith(("Vapp(", "I(")) for column in columns)


def device_width_um(path: str | Path) -> float | None:
    """The drawn width ("width_um" in devices.json) of the device an electrical result belongs to.

    A workbench result lies in <study batch>/<case>/...: the study's batch.json names the case's
    device and the layout's devices.json (an electrical test's own batch.json, further down, names
    neither). None outside a mask-deck run or when the device has no width."""
    import json

    path = Path(path).resolve()
    for folder in path.parents:
        batch_file = folder / "batch.json"
        if not batch_file.is_file():
            continue
        try:
            batch = json.loads(batch_file.read_text(encoding="utf-8"))
            case_name = path.relative_to(folder).parts[0]
            case = next(case for case in batch.get("cases", []) if case.get("name") == case_name)
            device = case["values"]["device"]
            layout = batch["layout"]
        except (OSError, ValueError, KeyError, TypeError, IndexError, StopIteration):
            continue
        try:
            devices = json.loads(Path(layout).read_text(encoding="utf-8"))["devices"]
            width = float(devices[device]["width_um"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return width if math.isfinite(width) and width > 0 else None
    return None


def measurement_summary(measurement: dict | None) -> str:
    """ ' • VT = 0.68 V at |ID| = 1e-07 A' for a workbench test's window title; '' without a result."""
    if not measurement:
        return ""
    summary = ""
    if result := measurement.get("result"):
        key = "BVDSS_V" if measurement.get("kind") == "BVDSS" else "VT_V"
        summary = " • " + str(result.get("status", "")).replace("_", " ")
        if key in result and "criterion_A" in result:
            summary = f" • {key.removesuffix('_V')} = {result[key]:.6g} V at |ID| = {result['criterion_A']:.5g} A"
    if measurement.get("simulator_status") == "Failed" or (
            len(measurement.get("curves", [])) < measurement.get("expected_curves", 0)):
        summary += " • partial simulation"
    return summary


def curve_name(path: str | Path) -> str | None:
    """'output · VGS = -1 V' for a table of a workbench test, whose file name only counts the curves."""
    path = Path(path)
    return _workbench_module("electrical").curve_names(path.parent).get(path.name) if path.suffix == ".dat" else None


def result_label(path: str | Path) -> str:
    """Short legend name of a result file: '<case> · <test>' inside a workbench case."""
    path = Path(path)
    stem = (path.name.removesuffix(".measurement.json") if path.name.endswith(".measurement.json")
            else curve_name(path) or path.stem)
    parts = path.resolve().parts
    if "electrical" in parts[:-1]:
        index = len(parts) - 1 - parts[::-1].index("electrical")
        if index > 0:
            return f"{parts[index - 1]} · {stem}"
    return stem


def read_overlay_csv(path: str | Path) -> list[tuple[str, str, str, np.ndarray, np.ndarray]]:
    """(label, x name, y name, x, y) per series: the first column against each other column.

    A line profile saved by the viewer (distance_um, x_um, y_um, value) gives one series, value
    against distance."""
    path = Path(path)
    columns, data = _workbench_module("curves").read_table(path)
    x = np.asarray(data[0], dtype=float)
    if columns[:3] == ["distance_um", "x_um", "y_um"] and len(columns) == 4:
        return [(path.stem, columns[0], columns[3], x, np.asarray(data[3], dtype=float))]
    series = []
    for index in range(1, len(columns)):
        label = path.stem if len(columns) == 2 else f"{path.stem} · {columns[index]}"
        series.append((label, columns[0], columns[index], x, np.asarray(data[index], dtype=float)))
    return series


def reference_csv_dir(path: str | Path) -> Path | None:
    """The nearest reference/csv folder above a result (a deck's measured data)."""
    for folder in Path(path).resolve().parents:
        if (folder / "reference" / "csv").is_dir():
            return folder / "reference" / "csv"
    return None


def overlay_profile_values(values: np.ndarray, log10: bool, abs_first: bool) -> np.ndarray:
    """An overlaid profile on the line profile's scale (transform_values for measured data)."""
    values = np.asarray(values, dtype=float)
    if log10:
        return np.log10(np.maximum(np.abs(values), 1.0))
    return np.abs(values) if abs_first else values


def silicon_start_distance(
    structure: SupremStructure, x0: float, y0: float, x1: float, y1: float
) -> float | None:
    """Distance along a vertical cut to the silicon surface: depth 0 of a measured profile."""
    if abs(x1 - x0) > 1e-9 or y1 <= y0:
        return None
    tops = [row["top_y_um"] for row in material_thickness_rows(structure, [x0])
            if row["material_id"] == 3 or str(row["material"]).casefold() == "silicon"]
    tops = [top for top in tops if y0 - 1e-9 <= top <= y1]
    return min(tops) - y0 if tops else None


def _merged_intervals(
    intervals: list[tuple[float, float]], tolerance: float = 1e-9
) -> list[tuple[float, float]]:
    if not intervals:
        return []
    ordered = sorted((min(a, b), max(a, b)) for a, b in intervals)
    merged = [ordered[0]]
    for start, end in ordered[1:]:
        last_start, last_end = merged[-1]
        if start <= last_end + tolerance:
            merged[-1] = (last_start, max(last_end, end))
        else:
            merged.append((start, end))
    return merged


def material_thickness_rows(
    structure: SupremStructure, x_values: np.ndarray
) -> list[dict[str, float | int | str]]:
    rows: list[dict[str, float | int | str]] = []
    triangle_points = structure.points[structure.triangles]

    for x in x_values:
        intervals_by_region: dict[int, list[tuple[float, float]]] = {}
        for tri_i, coords in enumerate(triangle_points):
            if not np.isfinite(coords).all():
                continue
            if x < float(np.min(coords[:, 0])) - 1e-12:
                continue
            if x > float(np.max(coords[:, 0])) + 1e-12:
                continue

            y_hits: list[float] = []
            for edge_i in range(3):
                p0 = coords[edge_i]
                p1 = coords[(edge_i + 1) % 3]
                x0, y0 = float(p0[0]), float(p0[1])
                x1, y1 = float(p1[0]), float(p1[1])
                if abs(x1 - x0) <= 1e-15:
                    if abs(x - x0) <= 1e-12:
                        y_hits.extend([y0, y1])
                    continue
                t = (x - x0) / (x1 - x0)
                if -1e-12 <= t <= 1.0 + 1e-12:
                    y_hits.append(y0 + t * (y1 - y0))

            if len(y_hits) < 2:
                continue
            y_hits = sorted(y_hits)
            low = y_hits[0]
            high = y_hits[-1]
            if high - low <= 1e-12:
                continue
            region_id = int(structure.triangle_regions[tri_i])
            intervals_by_region.setdefault(region_id, []).append((low, high))

        for region_id, intervals in sorted(intervals_by_region.items()):
            region = structure.regions.get(region_id)
            if region is None:
                continue
            for top, bottom in _merged_intervals(intervals):
                rows.append(
                    {
                        "x_um": float(x),
                        "region": region.index,
                        "material_id": region.material_id,
                        "material": region.material,
                        "top_y_um": top,
                        "bottom_y_um": bottom,
                        "thickness_um": bottom - top,
                    }
                )
    return rows


def save_material_thickness_csv(
    path: str | Path, rows: list[dict[str, float | int | str]]
) -> None:
    columns = [
        "x_um",
        "region",
        "material_id",
        "material",
        "top_y_um",
        "bottom_y_um",
        "thickness_um",
    ]
    with Path(path).open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def plot_structure(
    structure: SupremStructure,
    field: str = "Material",
    log10: bool = False,
    mesh: bool = False,
    contours: int = 0,
    vmin: float | None = None,
    vmax: float | None = None,
    y_stretch: float = 1.0,
    output: str | None = None,
    show: bool = True,
    junction: bool = False,
    abs_first: bool = False,
    depletion: bool = False,
    current_vectors: bool = False,
    efield_vectors: bool = False,
    vector_scale: float = 1.0,
):
    import matplotlib.pyplot as plt
    import matplotlib.tri as mtri

    triangulation = mtri.Triangulation(
        structure.points[:, 0], structure.points[:, 1], structure.triangles
    )
    values = scalar_values(structure, field)
    values, title_field = field_display_values(structure, values, field, log10, abs_first)

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.set_title(f"{structure.path.name}: {title_field}")
    ax.set_xlabel("x [um]")
    ax.set_ylabel("y [um]")
    ax.set_aspect(y_stretch, adjustable="box")
    ax.invert_yaxis()

    if field == "Material":
        cmap = plt.get_cmap("tab20", max(len(material_entries(structure)), 1))
        artist = ax.tripcolor(
            triangulation,
            facecolors=values,
            shading="flat",
            edgecolors="k" if mesh else "none",
            linewidth=0.15,
            cmap=cmap,
            vmin=-0.5,
            vmax=max(len(material_entries(structure)) - 0.5, 0.5),
        )
        add_material_legend(ax, structure, cmap)
    else:
        finite = np.isfinite(values)
        if not np.any(finite):
            raise ValueError(f"field {field!r} has no plottable values")
        colours = field_colour_map(values, field, log10, abs_first, vmin, vmax)
        artist = ax.tripcolor(
            triangulation,
            facecolors=colours.values,
            shading="flat",
            edgecolors="k" if mesh else "none",
            linewidth=0.12,
            cmap=colours.cmap,
            vmin=colours.vmin,
            vmax=colours.vmax,
        )
        if not mesh:   # interpolated between the nodes; with the mesh drawn, one value per triangle
            draw_smooth_field(ax, structure, field, colours, log10, abs_first, limits=artist.get_clim())
        add_field_colorbar(fig, ax, artist, colours, title_field)
        if contours > 0:
            point_values = face_to_point_values(structure, values)
            finite_points = np.isfinite(point_values)
            if np.count_nonzero(finite_points) >= 3:
                ax.tricontour(
                    triangulation,
                    point_values,
                    levels=contours,
                    colors="white",
                    linewidths=0.7,
                )

    if mesh and field != "Material":
        ax.triplot(triangulation, color="black", linewidth=0.1, alpha=0.4)

    if junction:
        overlay_junction(ax, structure, triangulation)
    if depletion and not overlay_depletion(ax, structure):
        print(f"{structure.path.name}: no depletion edges (needs electron and hole data)",
              file=sys.stderr)
    if current_vectors and not overlay_vectors(ax, structure, "Current", scale=vector_scale):
        print(f"{structure.path.name}: no current vector data", file=sys.stderr)
    if efield_vectors and not overlay_vectors(ax, structure, "E-field", scale=vector_scale):
        print(f"{structure.path.name}: no E-field vector data", file=sys.stderr)

    fig.tight_layout()
    if output:
        fig.savefig(output, dpi=180)
    if show:
        plt.show()
    else:
        plt.close(fig)


def overlay_junction(ax, structure: SupremStructure, triangulation) -> bool:
    """Overlay the NetDoping=0 metallurgical junction in silicon only.

    The junction is a silicon concept; mask out every non-silicon triangle so
    the contour doesn't trace the silicon-oxide interface or appear in oxide /
    aluminum where NetDoping has no physical meaning.

    Returns True if a contour was drawn (i.e. silicon NetDoping spans both signs).
    """
    import matplotlib.tri as mtri

    face_values = scalar_values(structure, "NetDoping")
    # Per-triangle silicon flag (material id 3 — see MATERIALS dict).
    is_silicon = np.zeros(len(structure.triangles), dtype=bool)
    for tri_i, region_id in enumerate(structure.triangle_regions):
        region = structure.regions.get(int(region_id))
        if region is not None and region.material_id == 3:
            is_silicon[tri_i] = True
    if not is_silicon.any():
        return False

    # Build point values from silicon triangles ONLY so interface nodes don't
    # inherit values from adjacent oxide/aluminum.
    sums = np.zeros(len(structure.points), dtype=float)
    counts = np.zeros(len(structure.points), dtype=float)
    for tri, value, silicon in zip(structure.triangles, face_values, is_silicon):
        if not silicon or not np.isfinite(value):
            continue
        for node in tri:
            sums[node] += value
            counts[node] += 1.0
    point_values = np.full(len(structure.points), np.nan, dtype=float)
    valid = counts > 0
    point_values[valid] = sums[valid] / counts[valid]

    finite = point_values[np.isfinite(point_values)]
    if finite.size == 0 or finite.min() >= 0 or finite.max() <= 0:
        return False

    nan_mask = np.any(np.isnan(point_values[structure.triangles]), axis=1)
    combined_mask = nan_mask | (~is_silicon)
    masked_tri = mtri.Triangulation(
        structure.points[:, 0], structure.points[:, 1], structure.triangles
    )
    masked_tri.set_mask(combined_mask)

    safe_values = np.where(np.isnan(point_values), 0.0, point_values)
    ax.tricontour(
        masked_tri,
        safe_values,
        levels=[0.0],
        colors="black",
        linewidths=1.8,
    )
    return True


# --- Depletion region edges (structures carrying an electrical solution) -----
#
# A semiconductor point counts as depleted when its majority carrier density
# (n where net doping > 0, p where < 0) is below DEPLETION_FRACTION * |N|.
# The edges are the contour of log10(majority / |N|) at log10(fraction),
# drawn in semiconductor triangles only. Inversion layers sit inside the
# depleted zone (their majority carriers are gone too), as in Sentaurus.
DEPLETION_FRACTION = 0.5
_SEMICONDUCTOR_NAMES = {"si", "silicon", "poly", "polysi", "polysilicon", "gaas", "sic3c",
                        "sic", "sige", "ge", "germanium"}
_CARRIER_ALIASES = {
    "Electron": ("elec_density[cm-3]", "Electron", "electron"),
    "Hole": ("hole_density[cm-3]", "Hole", "hole"),
    "NetDoping": ("net_doping[cm-3]", "NetDoping", "net_doping"),
}


def _stored_field(structure: SupremStructure, field: str) -> str | None:
    """Name under which `field` is stored (point, cell or solution data), if any."""
    for name in _CARRIER_ALIASES.get(field, (field,)):
        if name in (structure.point_fields or {}) or name in (structure.cell_fields or {}):
            return name
        if name in structure.solution_names:
            return name
    return None


def has_carrier_solution(structure: SupremStructure) -> bool:
    """True when the file holds electron and hole densities (an electrical solve)."""
    return all(_stored_field(structure, f) for f in ("Electron", "Hole"))


def semiconductor_triangles(structure: SupremStructure) -> np.ndarray:
    mask = np.zeros(len(structure.triangles), dtype=bool)
    for tri_i, region_id in enumerate(structure.triangle_regions):
        region = structure.regions.get(int(region_id))
        if region is not None and region.material.casefold() in _SEMICONDUCTOR_NAMES:
            mask[tri_i] = True
    return mask


def semiconductor_point_values(
    structure: SupremStructure, field: str, semi: np.ndarray
) -> np.ndarray:
    """Node values of `field` as seen from the semiconductor side.

    Uses the stored node data where it exists (no face averaging, which
    smears exponentially varying carrier densities); otherwise averages the
    semiconductor triangles' face values onto their nodes.
    """
    point_values = np.full(len(structure.points), np.nan, dtype=float)
    name = _stored_field(structure, field)
    if name is not None and name in (structure.point_fields or {}):
        values = structure.point_fields[name].astype(float)
        used = np.unique(structure.triangles[semi])
        point_values[used] = values[used]
        return point_values
    if structure.solutions:
        spec = _solution_eval_spec(structure, name or field)
        if spec is not None and (spec[0] or spec[1]):
            pos, neg = spec
            for tri, region_id in zip(structure.triangles[semi], structure.triangle_regions[semi]):
                region = structure.regions.get(int(region_id))
                if region is None:
                    continue
                for node in tri:
                    data = structure.solutions.get((int(node), region.material_id))
                    if data is not None:
                        point_values[node] = sum(data[i] for i in pos) - sum(data[i] for i in neg)
            return point_values
    face = scalar_values(structure, name or field)
    sums = np.zeros(len(structure.points), dtype=float)
    counts = np.zeros(len(structure.points), dtype=float)
    for tri, value in zip(structure.triangles[semi], face[semi]):
        if np.isfinite(value):
            sums[tri] += value
            counts[tri] += 1.0
    valid = counts > 0
    point_values[valid] = sums[valid] / counts[valid]
    return point_values


def overlay_depletion(
    ax, structure: SupremStructure, fraction: float = DEPLETION_FRACTION
) -> bool:
    """Draw the depletion region edges; False if the file has no carrier data."""
    import matplotlib.tri as mtri

    if not has_carrier_solution(structure):
        return False
    cached = getattr(structure, "_depletion_ratio", None)
    if cached is None:
        semi = semiconductor_triangles(structure)
        if not semi.any():
            return False
        n = semiconductor_point_values(structure, "Electron", semi)
        p = semiconductor_point_values(structure, "Hole", semi)
        net = semiconductor_point_values(structure, "NetDoping", semi)
        majority = np.where(net >= 0.0, n, p)
        with np.errstate(invalid="ignore"):
            ratio = np.log10(np.maximum(majority, 1.0) / np.maximum(np.abs(net), 1.0))
        cached = structure._depletion_ratio = (ratio, semi)
    ratio, semi = cached

    bad = ~np.isfinite(ratio)
    mask = ~semi | np.any(bad[structure.triangles], axis=1)
    level = math.log10(fraction)
    finite = ratio[~bad]
    if finite.size == 0 or finite.min() >= level or finite.max() <= level:
        return False
    tri = mtri.Triangulation(structure.points[:, 0], structure.points[:, 1], structure.triangles)
    tri.set_mask(mask)
    ax.tricontour(
        tri, np.where(bad, 0.0, ratio), levels=[level],
        colors="white", linewidths=1.3, linestyles="--",
    )
    return True


# --- Vector fields (current flow and electric field from electrical solves) ---
_VECTOR_ALIASES = {
    "E-field": ("electrical_field[V/cm]", "E_field", "efield", "E[V/cm]"),
    "Electron current": ("elec_current[A/cm^2]", "elec_current", "Jn"),
    "Hole current": ("hole_current[A/cm^2]", "hole_current", "Jp"),
    "Current": ("total_current[A/cm^2]", "total_current", "current"),
}


def _stored_vector_key(structure: SupremStructure, canonical: str) -> str | None:
    vf = structure.vector_fields or {}
    for alias in _VECTOR_ALIASES.get(canonical, (canonical,)):
        if alias in vf:
            return alias
    return None


def vector_field_info(structure: SupremStructure) -> list[dict]:
    """Canonical vector overlays available on `structure` (current flow, E-field, etc.)."""
    vf = structure.vector_fields or {}
    if not vf:
        return []
    out: list[dict] = []
    used: set[str] = set()
    jn_key = _stored_vector_key(structure, "Electron current")
    jp_key = _stored_vector_key(structure, "Hole current")
    jt_key = _stored_vector_key(structure, "Current")
    ef_key = _stored_vector_key(structure, "E-field")

    if jt_key or jn_key or jp_key:
        out.append({"name": "Current", "label": "Total current", "unit": "A/cm²", "kind": "current"})
        if jt_key:
            used.add(jt_key)
    if jn_key:
        out.append({"name": "Electron current", "label": "Electron current", "unit": "A/cm²", "kind": "current"})
        used.add(jn_key)
    if jp_key:
        out.append({"name": "Hole current", "label": "Hole current", "unit": "A/cm²", "kind": "current"})
        used.add(jp_key)
    if ef_key:
        out.append({"name": "E-field", "label": "E-field", "unit": "V/cm", "kind": "efield"})
        used.add(ef_key)
    for raw_name in vf:
        if raw_name not in used:
            out.append({"name": raw_name, "label": raw_name, "unit": "", "kind": "other"})
    return out


def vector_values(structure: SupremStructure, name: str) -> np.ndarray:
    """Per-triangle 2D vector array (M, 2) for `name`.

    Note on Genius sign convention: Genius writes `elem_data->Jn() = -reconstruct_vector(Jn_edge)`
    (electron particle flow direction, opposite to conventional current) while `Jp` is conventional
    hole current. Negating `elec_current` converts it to conventional electron current density so
    that total conventional current `J = Jp + Jn_conv = hole_current - elec_current` is continuous.
    """
    vf = structure.vector_fields or {}
    if name == "Current":
        jt_key = _stored_vector_key(structure, "Current")
        if jt_key:
            return np.asarray(vf[jt_key], dtype=float)
        jn_key = _stored_vector_key(structure, "Electron current")
        jp_key = _stored_vector_key(structure, "Hole current")
        if jp_key and jn_key:
            return np.asarray(vf[jp_key], dtype=float) - np.asarray(vf[jn_key], dtype=float)
        if jp_key:
            return np.asarray(vf[jp_key], dtype=float)
        if jn_key:
            return -np.asarray(vf[jn_key], dtype=float)
        raise KeyError("Current vector field is not available")
    if name == "Electron current":
        jn_key = _stored_vector_key(structure, "Electron current")
        if jn_key:
            return -np.asarray(vf[jn_key], dtype=float)
        raise KeyError("Electron current vector field is not available")
    if name == "Hole current":
        jp_key = _stored_vector_key(structure, "Hole current")
        if jp_key:
            return np.asarray(vf[jp_key], dtype=float)
        raise KeyError("Hole current vector field is not available")
    if name == "E-field":
        ef_key = _stored_vector_key(structure, "E-field")
        if ef_key:
            return np.asarray(vf[ef_key], dtype=float)
        raise KeyError("E-field vector field is not available")
    if name in vf:
        return np.asarray(vf[name], dtype=float)
    raise KeyError(f"Unknown vector field {name!r}")


def overlay_vectors(
    ax,
    structure: SupremStructure,
    name: str,
    *,
    scale: float = 1.0,
    mode: str = "log",
    color: str | None = None,
    grid_n: int = 24,
) -> bool:
    """Overlay a 2D vector field (current flow or E-field) on matplotlib axes `ax`."""
    try:
        vecs = vector_values(structure, name)
    except KeyError:
        return False
    if len(vecs) != len(structure.triangles) or len(vecs) == 0:
        return False
    mag = np.hypot(vecs[:, 0], vecs[:, 1])
    fin = np.isfinite(mag)
    if not fin.any():
        return False
    max_mag = float(mag[fin].max())
    if max_mag <= 0.0:
        return False

    pts = structure.points
    centroids = pts[structure.triangles].mean(axis=1)
    x0, y0 = np.nanmin(pts, axis=0)
    x1, y1 = np.nanmax(pts, axis=0)
    span_x = max(float(x1 - x0), 1e-12)
    span_y = max(float(y1 - y0), 1e-12)
    step = max(span_x, span_y) / max(int(grid_n), 4)
    # Bin triangle centroids onto a coarse spatial grid to avoid clutter in dense meshes
    ix = np.floor((centroids[:, 0] - x0) / step).astype(int)
    iy = np.floor((centroids[:, 1] - y0) / step).astype(int)
    buckets: dict[tuple[int, int], list[int]] = {}
    cutoff = max_mag * (1e-6 if mode != "linear" else 1e-3)
    for ti in range(len(vecs)):
        if fin[ti] and mag[ti] > cutoff:
            buckets.setdefault((int(ix[ti]), int(iy[ti])), []).append(ti)
    if not buckets:
        return False

    xs, ys, us, vs = [], [], [], []
    decades = 5.0
    for idxs in buckets.values():
        c = centroids[idxs].mean(axis=0)
        v = vecs[idxs].mean(axis=0)
        m = float(np.hypot(v[0], v[1]))
        if not np.isfinite(m) or m <= cutoff:
            continue
        if mode == "uniform":
            frac = 0.75
        elif mode == "linear":
            frac = min(1.0, m / max_mag)
        else:
            frac = min(1.0, max(0.15, (math.log10(m / max_mag) + decades) / decades))
        xs.append(float(c[0]))
        ys.append(float(c[1]))
        us.append(float(v[0] / m) * frac)
        vs.append(float(v[1] / m) * frac)

    if not xs:
        return False
    col = color or ("#f59e0b" if name != "E-field" else "#22d3ee")
    # quiver scale is inverse of arrow length in axes-width units
    q_scale = 26.0 / max(float(scale), 0.1)
    ax.quiver(
        xs, ys, us, vs,
        color=col,
        angles="xy",
        scale_units="width",
        scale=q_scale,
        width=0.0035 * max(0.6, min(float(scale), 2.0)),
        headwidth=3.8,
        headlength=4.5,
        pivot="mid",
        zorder=6,
    )
    return True


def face_to_point_values(structure: SupremStructure, face_values: np.ndarray) -> np.ndarray:
    sums = np.zeros(len(structure.points), dtype=float)
    counts = np.zeros(len(structure.points), dtype=float)
    for tri, value in zip(structure.triangles, face_values):
        if not np.isfinite(value):
            continue
        for node in tri:
            sums[node] += value
            counts[node] += 1.0
    point_values = np.full(len(structure.points), np.nan, dtype=float)
    valid = counts > 0
    point_values[valid] = sums[valid] / counts[valid]
    return point_values


def _desktop_dpi(root) -> float:
    """Logical desktop DPI (TCAD_UI_SCALE, then Xft.dpi); Tk assumes 96 on X11."""
    import os
    import re
    import subprocess

    try:
        return 96.0 * max(1.0, float(os.environ["TCAD_UI_SCALE"]))
    except (KeyError, ValueError):
        pass
    try:
        query = subprocess.run(["xrdb", "-query"], capture_output=True, text=True, timeout=2).stdout
        match = re.search(r"^Xft\.dpi:\s*([0-9.]+)", query, re.MULTILINE)
        if match:
            return max(96.0, float(match.group(1)))
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return max(96.0, root.winfo_fpixels("1i"))


def _apply_viewer_theme(root):
    """Use the shared desktop theme when it loads; otherwise only scale to the DPI.

    Returns px(), which scales 96 dpi pixel sizes, and fit_window()."""
    from tkinter import ttk

    folder = str(Path(__file__).resolve().parent)
    if folder not in sys.path:
        sys.path.append(folder)
    try:
        import ui_theme

        ui_theme.apply_theme(root)
        return ui_theme.px, ui_theme.fit_window
    except Exception:  # fall back to plain Tk widgets with DPI scaling
        pass
    scale = max(1.0, _desktop_dpi(root) / 96.0)
    root.tk.call("tk", "scaling", 96.0 * scale / 72.0)
    ttk.Style(root).configure("Primary.TButton")  # same look as TButton

    def px(*values):
        scaled = tuple(int(round(value * scale)) for value in values)
        return scaled[0] if len(scaled) == 1 else scaled

    def fit_window(window, width, height):
        window.geometry(f"{min(px(width), int(window.winfo_screenwidth() * 0.92))}x"
                        f"{min(px(height), int(window.winfo_screenheight() * 0.88))}")

    return px, fit_window


def _match_toolbar(toolbar, background):
    """Give the Matplotlib toolbar (plain Tk widgets) the window background."""
    import tkinter as tk

    for widget in (toolbar, *toolbar.winfo_children()):
        try:
            widget.configure(background=background)
        except tk.TclError:
            pass


def _tk_figure_canvas(figure, master):
    """FigureCanvasTkAgg with its HiDPI pixel ratio set before the widget maps.

    Matplotlib applies the ratio on <Map>, after the first resize, which leaves
    the figure 2x-3x larger than the widget when the window size is fixed."""
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

    canvas = FigureCanvasTkAgg(figure, master=master)
    if sys.platform.startswith("linux") and hasattr(canvas, "_set_device_pixel_ratio"):
        canvas._set_device_pixel_ratio(canvas.get_tk_widget().winfo_fpixels("1i") / 96)
    return canvas


def _add_overlay_controls(parent, window, px, start_dir, on_change, add_result=None, on_clear=None):
    """Overlay... / Clear overlays buttons; returns the list of overlaid series.

    With add_result (the I-V window), Genius tables and workbench tests are handed to it and
    drawn like the opened result; plain tables (measured data) become overlaid series."""
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    overlays: list[tuple[str, str, str, np.ndarray, np.ndarray]] = []
    last = {"dir": str(start_dir) if start_dir else str(Path.cwd())}

    def add():
        kinds = "*.csv *.tsv *.dat *.txt" + (" *.measurement.json" if add_result else "")
        chosen = filedialog.askopenfilenames(
            parent=window, title="Overlay files", initialdir=last["dir"],
            filetypes=[("Tables and results" if add_result else "Tables", kinds), ("All files", "*.*")])
        for name in chosen:
            try:
                if add_result and (name.endswith(".measurement.json")
                                   or is_terminal_table(_workbench_module("curves").read_table(Path(name))[0])):
                    add_result(Path(name))
                else:
                    overlays.extend(read_overlay_csv(name))
            except (OSError, ValueError, KeyError) as exc:
                messagebox.showerror("Overlay", f"{Path(name).name}: {exc}", parent=window)
            last["dir"] = str(Path(name).parent)
        if chosen:
            on_change()

    def clear():
        overlays.clear()
        if on_clear:
            on_clear()
        on_change()

    ttk.Button(parent, text="Overlay files…" if add_result else "Overlay CSV…",
               command=add).pack(side=tk.LEFT, padx=px(8, 0))
    ttk.Button(parent, text="Clear overlays", command=clear).pack(side=tk.LEFT, padx=px(4, 0))
    return overlays


def build_curve_window(window, path: str | Path, px, fit_window, background=None) -> None:
    """Plot an electrical result (Genius .dat, CSV/TSV, or a *.measurement.json test) in `window`."""
    import tkinter as tk
    from tkinter import filedialog, ttk

    import matplotlib
    from matplotlib.backends.backend_tkagg import NavigationToolbar2Tk
    from matplotlib.figure import Figure

    path = Path(path)
    sources, preferred = load_curve_sources(path)
    groups = [(result_label(path), sources)]     # the opened result, then any overlaid results
    preferred_y: dict[int, str] = {}              # a test's Y for curves without their own
    if preferred and preferred[1]:
        preferred_y.update((id(source), preferred[1]) for source in sources if not source.y)
    names = curve_column_names(sources)
    per_curve = any(source.y for source in sources)
    TEST_Y = "Each curve's own (from the test)"
    y_names = ([TEST_Y] if per_curve else []) + names
    measurement = None                         # a workbench test's spec: its result and VT criterion
    if path.name.endswith(".measurement.json"):
        import json

        measurement = json.loads(path.read_text(encoding="utf-8"))
    window.title(f"Electrical result - {path.name}" + measurement_summary(measurement))
    fit_window(window, 1000, 700)

    controls = ttk.Frame(window, padding=px(8, 8, 8, 4))
    controls.pack(side=tk.TOP, fill=tk.X)
    overlay_row = ttk.Frame(window, padding=px(8, 0, 8, 6))
    overlay_row.pack(side=tk.TOP, fill=tk.X)
    x_var, y_var = tk.StringVar(), tk.StringVar()
    log_var, abs_x_var = tk.BooleanVar(value=False), tk.BooleanVar(value=False)
    drawn_width = device_width_um(path)       # the device's W from devices.json; the user may change it
    width_var = tk.StringVar(value=f"{drawn_width:g}" if drawn_width else "1")
    status = tk.StringVar()

    def default_axes():
        x, y = (preferred or (None, None))
        if x not in names:
            # the swept terminal voltage, then its current
            x = swept_voltage(sources[0], names) or names[0]
        if per_curve:
            y = TEST_Y
        elif y not in names:
            # the terminal current that is largest over the sweep (the drain for a gate sweep)
            def size(name):
                values = curve_values(sources[0], name)
                return float(np.nanmax(np.abs(values))) if values is not None and len(values) else 0.0
            currents = [n for n in names if n.startswith("I(") and not n.startswith("I(region_")]
            y = max(currents, key=size) if currents else names[min(1, len(names) - 1)]
        return x, y

    x0, y0 = default_axes()
    x_var.set(x0)
    y_var.set(y0)
    ttk.Label(controls, text="X").pack(side=tk.LEFT)
    x_box = ttk.Combobox(controls, textvariable=x_var, values=names, state="readonly", width=28)
    x_box.pack(side=tk.LEFT, padx=px(4, 10))
    ttk.Label(controls, text="Y").pack(side=tk.LEFT)
    y_box = ttk.Combobox(controls, textvariable=y_var, values=y_names, state="readonly", width=30)
    y_box.pack(side=tk.LEFT, padx=px(4, 10))
    ttk.Checkbutton(controls, text="Log |Y|", variable=log_var).pack(side=tk.LEFT)
    ttk.Checkbutton(controls, text="|X|", variable=abs_x_var).pack(side=tk.LEFT, padx=px(6, 0))

    def extract():
        """The workbench's constant-current VT / BVDSS extraction on the opened result's curves."""
        from tkinter import messagebox

        electrical = _workbench_module("electrical")
        y_name = y_var.get()
        if y_name == TEST_Y:
            y_name = sources[0].y or preferred_y.get(id(sources[0]), "")
        try:
            if any(source.columns != sources[0].columns for source in sources):
                raise ValueError("The curves of this result have different columns: "
                                 "open one curve file to extract from it.")
            x_index = electrical.column_index(sources[0].columns, x_var.get())
            y_index = electrical.column_index(sources[0].columns, y_name)
        except (ValueError, IndexError):
            messagebox.showerror("Extract VT / BVDSS", "Choose a voltage for X and one terminal current "
                                 "for Y of the opened result.", parent=window)
            return
        _workbench_module("extraction_dialog").ExtractionDialog(
            window, [(source.label, source.columns, source.data) for source in sources],
            x_index, y_index, measurement)

    ttk.Button(controls, text="Extract VT / BVDSS", command=extract).pack(side=tk.RIGHT)
    ttk.Label(overlay_row, text="Device width (µm, scales simulated currents)").pack(side=tk.LEFT)
    width_entry = ttk.Entry(overlay_row, textvariable=width_var, width=8)
    width_entry.pack(side=tk.LEFT, padx=px(4, 0))

    fig = Figure(figsize=(8, 5), dpi=100, layout="constrained")
    ax = fig.add_subplot(111)
    canvas = _tk_figure_canvas(fig, window)
    toolbar = NavigationToolbar2Tk(canvas, window, pack_toolbar=False)
    toolbar.update()
    ttk.Label(window, textvariable=status, padding=px(8, 2)).pack(side=tk.BOTTOM, fill=tk.X)
    toolbar.pack(side=tk.BOTTOM, fill=tk.X)
    if background:
        _match_toolbar(toolbar, background)
    canvas.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)

    def render(*_):
        try:
            width = float(width_var.get())
        except ValueError:
            status.set("Device width must be a number.")
            return
        x_name, y_name = x_var.get(), y_var.get()
        ax.clear()
        drawn = 0
        styles = ("-", "--", "-.", ":")
        cycle = matplotlib.rcParams["axes.prop_cycle"].by_key()["color"]
        several = len(groups) > 1
        plotted = [(g, i, source, group_label) for g, (group_label, group) in enumerate(groups)
                   for i, source in enumerate(group)]
        for index, (g, i, source, group_label) in enumerate(plotted):
            column = (source.y or preferred_y.get(id(source))) if y_name == TEST_Y else y_name
            xs, ys = curve_values(source, x_name), curve_values(source, column) if column else None
            if xs is None or ys is None:
                continue
            if column.casefold().startswith(("i(", "ie(", "ih(")):
                ys = ys * width
            xs = np.abs(xs) if abs_x_var.get() else xs
            ys = np.abs(ys) if log_var.get() else ys
            label = source.label if y_name == TEST_Y or len(sources) > 1 else terminal_column(column)
            if several:
                # one colour per result file, one line style per curve in it
                label = f"{group_label} · {source.label}" if len(groups[g][1]) > 1 else group_label
                ax.plot(xs, ys, lw=1.6, color=cycle[g % len(cycle)], ls=styles[i % 4], label=label)
            else:
                ax.plot(xs, ys, lw=1.6, ls=styles[(index // 10) % 4], label=f"Simulated · {label}")
            drawn += 1
        for index, (label, _, _, xs, ys) in enumerate(overlays):
            xs = np.abs(xs) if abs_x_var.get() else xs
            ys = np.abs(ys) if log_var.get() else ys
            ax.plot(xs, ys, ls="none", marker="o", ms=4, mfc="none",
                    color=OVERLAY_COLOURS[index % len(OVERLAY_COLOURS)], label=label)
        if log_var.get():
            ax.set_yscale("log", nonpositive="mask")
        y_label = "Y (each curve's test column)" if y_name == TEST_Y else y_name
        ax.set_xlabel(f"|{x_name}|" if abs_x_var.get() else x_name)
        ax.set_ylabel(f"|{y_label}|" if log_var.get() else y_label)
        ax.set_title(path.name + (f" + {len(groups) - 1} more" if len(groups) > 1 else ""), loc="left")
        ax.grid(True, alpha=0.3, which="both")
        if drawn + len(overlays) > 1:
            ax.legend(fontsize=8)
        source = " (the device's W in devices.json)" if drawn_width and width == drawn_width else ""
        status.set(f"{drawn} simulated curve(s), {len(overlays)} overlaid series"
                   + (f"; currents × {width:g} µm{source}" if width != 1 else ""))
        canvas.draw_idle()
        toolbar.update()

    def add_result(extra: Path):
        nonlocal names, y_names
        added, extra_axes = load_curve_sources(extra)
        if extra_axes and extra_axes[1]:
            preferred_y.update((id(source), extra_axes[1]) for source in added if not source.y)
        groups.append((result_label(extra), added))
        names = curve_column_names([s for _, group in groups for s in group])
        y_names = ([TEST_Y] if any(s.y or id(s) in preferred_y for _, g in groups for s in g) else []) + names
        x_box.configure(values=names)
        y_box.configure(values=y_names)

    def drop_results():
        del groups[1:]

    overlays = _add_overlay_controls(overlay_row, window, px, reference_csv_dir(path) or path.parent, render,
                                     add_result=add_result, on_clear=drop_results)

    def save_png():
        filename = filedialog.asksaveasfilename(parent=window, defaultextension=".png",
                                                filetypes=[("PNG image", "*.png"), ("All files", "*.*")])
        if filename:
            fig.savefig(filename, dpi=180)

    ttk.Button(overlay_row, text="Save PNG", command=save_png).pack(side=tk.RIGHT)
    for widget in (x_box, y_box):
        widget.bind("<<ComboboxSelected>>", render)
    width_entry.bind("<Return>", render)
    width_entry.bind("<FocusOut>", render)
    log_var.trace_add("write", render)
    abs_x_var.trace_add("write", render)
    render()


def launch_curves(path: str | Path) -> None:
    """The viewer for an electrical result on its own (suprem_viewer.py result.dat)."""
    import tkinter as tk

    import matplotlib

    matplotlib.use("TkAgg")
    root = tk.Tk()
    px, fit_window = _apply_viewer_theme(root)
    try:
        build_curve_window(root, path, px, fit_window, root.cget("background"))
    except (OSError, ValueError, KeyError) as error:
        from tkinter import messagebox

        root.withdraw()
        messagebox.showerror("Electrical result", f"{Path(path).name}: {error}", parent=root)
        root.destroy()
        return
    root.mainloop()


def launch_gui(
    path: str | Path | None = None,
    initial_vmin: float | None = None,
    initial_vmax: float | None = None,
    initial_y_stretch: float = 1.0,
    initial_mesh: bool = False,
    initial_dir: str | Path | None = None,
):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    import matplotlib

    matplotlib.use("TkAgg")
    from matplotlib.backends.backend_tkagg import NavigationToolbar2Tk
    from matplotlib.figure import Figure
    import matplotlib.tri as mtri

    structure_filetypes = [
        ("Structures and electrical results", "*.str *.vtu *.tif *.tif3d *.dat *.csv *.tsv *.measurement.json"),
        ("TCAD structures (2D and 2.5D)", "*.str *.vtu *.tif *.tif3d"),
        ("Electrical results (Genius .dat, CSV, workbench test)", "*.dat *.csv *.tsv *.measurement.json"),
        ("SUPREM structure", "*.str"),
        ("VTK unstructured grid (2D/2.5D)", "*.vtu"),
        ("2.5D TIF3D mesh", "*.tif3d"),
        ("Medici/Genius TIF", "*.tif"),
        ("All files", "*.*"),
    ]

    if path is not None and is_curve_file(path):
        launch_curves(path)
        return
    root = tk.Tk()
    px, fit_window = _apply_viewer_theme(root)
    fit_window(root, 1280, 900)

    last_dir = str(Path(initial_dir)) if initial_dir else str(Path.cwd())
    if path is None:
        root.withdraw()
        chosen = filedialog.askopenfilename(
            parent=root,
            title="Open Structure File",
            initialdir=last_dir,
            filetypes=structure_filetypes,
        )
        if not chosen:
            root.destroy()
            return
        path = Path(chosen)
        if is_curve_file(path):
            build_curve_window(root, path, px, fit_window, root.cget("background"))
            root.deiconify()
            root.mainloop()
            return
        root.deiconify()

    try:
        from suprem_viewer import viewer_3d as v3d
    except ImportError:
        import viewer_3d as v3d

    def load_any_structure(fpath: str | Path):
        p = Path(fpath)
        if v3d.is_3d_structure(p):
            if p.suffix.lower() == ".tif3d":
                s3d = v3d.read_tif3d(p, Region)
            else:
                s3d = v3d.read_vtu_3d(p, _read_vtu_array, _vtu_region_map, Region)
            (_, _), (_, _), (z0, z1) = s3d.bounds
            zmid = 0.5 * (z0 + z1)
            s2d, labels = v3d.slice_plane(s3d, "z", zmid, SupremStructure)
            return s2d, s3d, labels
        return read_structure(p), None, ("x [um]", "y [um]")

    structure, structure_3d, slice_labels = load_any_structure(path)
    last_dir = str(structure.path.parent)
    root.title(f"SUPREM Structure Viewer - {structure.path.name}")

    field_controls = ttk.Frame(root, padding=px(8, 8, 8, 6))
    field_controls.pack(side=tk.TOP, fill=tk.X)
    controls = ttk.Frame(root, padding=px(8, 0, 8, 6))
    controls.pack(side=tk.TOP, fill=tk.X)
    line_controls = ttk.Frame(root, padding=px(8, 0, 8, 8))
    line_controls.pack(side=tk.TOP, fill=tk.X)
    thickness_controls = ttk.Frame(root, padding=px(8, 0, 8, 8))
    thickness_controls.pack(side=tk.TOP, fill=tk.X)
    controls_3d = ttk.Frame(root, padding=px(8, 0, 8, 8))
    # Packed dynamically only when a 3D structure is loaded

    view_mode_var = tk.StringVar(value="2D Slice")
    slice_axis_var = tk.StringVar(value="X cut (Z-Y)")
    slice_pos_var = tk.StringVar(value="0")
    clip_xmax_var = tk.StringVar(value="")
    clip_ymin_var = tk.StringVar(value="")
    clip_zmax_var = tk.StringVar(value="")
    mirror_z_var = tk.BooleanVar(value=False)
    fade_oxide_var = tk.BooleanVar(value=True)
    cam_angles = [24.0, -52.0]  # [elev, azim] preserved across 3D redraws

    field_var = tk.StringVar(value="Material")
    log_var = tk.BooleanVar(value=False)
    abs_var = tk.BooleanVar(value=False)
    mesh_var = tk.BooleanVar(value=initial_mesh)
    smooth_var = tk.BooleanVar(value=True)
    junction_var = tk.BooleanVar(value=False)
    depletion_var = tk.BooleanVar(value=False)
    auto_scale_var = tk.BooleanVar(
        value=initial_vmin is None and initial_vmax is None
    )
    min_var = tk.StringVar(
        value="" if initial_vmin is None else f"{initial_vmin:.6g}"
    )
    max_var = tk.StringVar(
        value="" if initial_vmax is None else f"{initial_vmax:.6g}"
    )
    y_stretch_var = tk.StringVar(value=f"{initial_y_stretch:.6g}")
    xmin = float(np.nanmin(structure.points[:, 0]))
    xmax = float(np.nanmax(structure.points[:, 0]))
    ymin = float(np.nanmin(structure.points[:, 1]))
    ymax = float(np.nanmax(structure.points[:, 1]))
    xmid = 0.5 * (xmin + xmax)
    line_x0_var = tk.StringVar(value=f"{xmid:.6g}")
    line_y0_var = tk.StringVar(value=f"{ymin:.6g}")
    line_x1_var = tk.StringVar(value=f"{xmid:.6g}")
    line_y1_var = tk.StringVar(value=f"{ymax:.6g}")
    line_samples_var = tk.StringVar(value="200")
    thickness_x0_var = tk.StringVar(value=f"{xmin:.6g}")
    thickness_x1_var = tk.StringVar(value=f"{xmax:.6g}")
    thickness_samples_var = tk.StringVar(value="1")

    ttk.Label(field_controls, text="Field").pack(side=tk.LEFT)
    field_box = ttk.Combobox(
        field_controls,
        textvariable=field_var,
        values=structure.fields,
        state="readonly",
        width=24,
    )
    field_box.pack(side=tk.LEFT, padx=px(4, 10))
    ttk.Checkbutton(field_controls, text="log10", variable=log_var).pack(side=tk.LEFT)
    ttk.Checkbutton(field_controls, text="abs", variable=abs_var).pack(side=tk.LEFT)
    ttk.Checkbutton(field_controls, text="mesh", variable=mesh_var).pack(side=tk.LEFT)
    # smooth: interpolated between the nodes; off shows one value per triangle, as the mesh holds it
    ttk.Checkbutton(field_controls, text="smooth", variable=smooth_var).pack(side=tk.LEFT)
    ttk.Checkbutton(field_controls, text="junction", variable=junction_var).pack(side=tk.LEFT)
    # Depletion edges need an electrical solution (electron + hole densities).
    depletion_check = ttk.Checkbutton(field_controls, text="depletion", variable=depletion_var)
    depletion_check.pack(side=tk.LEFT)
    vec_current_var = tk.BooleanVar(value=False)
    vec_efield_var = tk.BooleanVar(value=False)
    vec_scale_var = tk.StringVar(value="1.0")
    vec_current_check = ttk.Checkbutton(field_controls, text="current vec", variable=vec_current_var)
    vec_current_check.pack(side=tk.LEFT)
    vec_efield_check = ttk.Checkbutton(field_controls, text="E-field vec", variable=vec_efield_var)
    vec_efield_check.pack(side=tk.LEFT)
    ttk.Label(field_controls, text="arrow").pack(side=tk.LEFT, padx=px(4, 2))
    vec_scale_entry = ttk.Entry(field_controls, textvariable=vec_scale_var, width=5)
    vec_scale_entry.pack(side=tk.LEFT, padx=px(0, 6))

    def update_depletion_state():
        if has_carrier_solution(structure):
            depletion_check.state(["!disabled"])
        else:
            depletion_var.set(False)
            depletion_check.state(["disabled"])
        vinfo = vector_field_info(structure)
        if any(v["kind"] == "current" for v in vinfo):
            vec_current_check.state(["!disabled"])
        else:
            vec_current_var.set(False)
            vec_current_check.state(["disabled"])
        if any(v["name"] == "E-field" for v in vinfo):
            vec_efield_check.state(["!disabled"])
        else:
            vec_efield_var.set(False)
            vec_efield_check.state(["disabled"])

    update_depletion_state()
    ttk.Checkbutton(controls, text="auto scale", variable=auto_scale_var).pack(
        side=tk.LEFT, padx=px(0, 4)
    )
    ttk.Label(controls, text="min").pack(side=tk.LEFT)
    min_entry = ttk.Entry(controls, textvariable=min_var, width=10)
    min_entry.pack(side=tk.LEFT, padx=px(4, 8))
    ttk.Label(controls, text="max").pack(side=tk.LEFT)
    max_entry = ttk.Entry(controls, textvariable=max_var, width=10)
    max_entry.pack(side=tk.LEFT, padx=px(4, 8))
    ttk.Label(controls, text="Y stretch").pack(side=tk.LEFT)
    ttk.Entry(controls, textvariable=y_stretch_var, width=7).pack(
        side=tk.LEFT, padx=px(4, 8)
    )

    ttk.Label(line_controls, text="Line x0").pack(side=tk.LEFT)
    ttk.Entry(line_controls, textvariable=line_x0_var, width=9).pack(
        side=tk.LEFT, padx=px(4, 8)
    )
    ttk.Label(line_controls, text="y0").pack(side=tk.LEFT)
    ttk.Entry(line_controls, textvariable=line_y0_var, width=9).pack(
        side=tk.LEFT, padx=px(4, 8)
    )
    ttk.Label(line_controls, text="x1").pack(side=tk.LEFT)
    ttk.Entry(line_controls, textvariable=line_x1_var, width=9).pack(
        side=tk.LEFT, padx=px(4, 8)
    )
    ttk.Label(line_controls, text="y1").pack(side=tk.LEFT)
    ttk.Entry(line_controls, textvariable=line_y1_var, width=9).pack(
        side=tk.LEFT, padx=px(4, 8)
    )
    ttk.Label(line_controls, text="samples").pack(side=tk.LEFT)
    ttk.Entry(line_controls, textvariable=line_samples_var, width=7).pack(
        side=tk.LEFT, padx=px(4, 8)
    )

    ttk.Label(thickness_controls, text="Thickness x0").pack(side=tk.LEFT)
    ttk.Entry(thickness_controls, textvariable=thickness_x0_var, width=9).pack(
        side=tk.LEFT, padx=px(4, 8)
    )
    ttk.Label(thickness_controls, text="x1").pack(side=tk.LEFT)
    ttk.Entry(thickness_controls, textvariable=thickness_x1_var, width=9).pack(
        side=tk.LEFT, padx=px(4, 8)
    )
    ttk.Label(thickness_controls, text="samples").pack(side=tk.LEFT)
    ttk.Entry(thickness_controls, textvariable=thickness_samples_var, width=7).pack(
        side=tk.LEFT, padx=px(4, 8)
    )

    # --- 3D view & 2D/3D cut controls (shown only when a 3D mesh is loaded) ---
    ttk.Label(controls_3d, text="2.5D:").pack(side=tk.LEFT)
    webgl_btn = ttk.Button(controls_3d, text="Interactive 2.5D (WebGL 60 FPS)", style="Primary.TButton")
    webgl_btn.pack(side=tk.LEFT, padx=px(4, 10))
    ttk.Radiobutton(
        controls_3d, text="2D Slice", variable=view_mode_var, value="2D Slice"
    ).pack(side=tk.LEFT, padx=px(2, 4))
    ttk.Radiobutton(
        controls_3d, text="Inline 2.5D", variable=view_mode_var, value="3D View"
    ).pack(side=tk.LEFT, padx=px(2, 10))

    slice_frame = ttk.Frame(controls_3d)
    ttk.Label(slice_frame, text="Plane").pack(side=tk.LEFT)
    slice_axis_box = ttk.Combobox(
        slice_frame,
        textvariable=slice_axis_var,
        values=["Z cut (X-Y)", "X cut (Z-Y)", "Y cut (X-Z)"],
        state="readonly",
        width=12,
    )
    slice_axis_box.pack(side=tk.LEFT, padx=px(4, 6))
    slice_slider = ttk.Scale(slice_frame, from_=0.0, to=1.0, orient=tk.HORIZONTAL, length=150)
    slice_slider.pack(side=tk.LEFT, padx=px(2, 4))
    slice_pos_entry = ttk.Entry(slice_frame, textvariable=slice_pos_var, width=8)
    slice_pos_entry.pack(side=tk.LEFT, padx=px(2, 4))
    slice_apply_btn = ttk.Button(slice_frame, text="Slice")
    slice_apply_btn.pack(side=tk.LEFT, padx=px(2, 6))

    cut3d_frame = ttk.Frame(controls_3d)
    ttk.Label(cut3d_frame, text="2.5D Cut X≤").pack(side=tk.LEFT)
    clip_x_entry = ttk.Entry(cut3d_frame, textvariable=clip_xmax_var, width=7)
    clip_x_entry.pack(side=tk.LEFT, padx=px(2, 6))
    ttk.Label(cut3d_frame, text="Y≥").pack(side=tk.LEFT)
    clip_y_entry = ttk.Entry(cut3d_frame, textvariable=clip_ymin_var, width=7)
    clip_y_entry.pack(side=tk.LEFT, padx=px(2, 6))
    ttk.Label(cut3d_frame, text="Z≤").pack(side=tk.LEFT)
    clip_z_entry = ttk.Entry(cut3d_frame, textvariable=clip_zmax_var, width=7)
    clip_z_entry.pack(side=tk.LEFT, padx=px(2, 6))
    ttk.Checkbutton(cut3d_frame, text="Mirror Z=0", variable=mirror_z_var).pack(side=tk.LEFT, padx=px(4, 4))
    ttk.Checkbutton(cut3d_frame, text="Fade Oxide", variable=fade_oxide_var).pack(side=tk.LEFT, padx=px(2, 6))
    cut3d_apply_btn = ttk.Button(cut3d_frame, text="Cut")
    cut3d_apply_btn.pack(side=tk.LEFT, padx=px(2, 2))
    cut3d_reset_btn = ttk.Button(cut3d_frame, text="Reset")
    cut3d_reset_btn.pack(side=tk.LEFT, padx=px(2, 4))

    fig = Figure(figsize=(10, 6), dpi=100, layout="constrained")
    ax = fig.add_subplot(111)
    canvas = _tk_figure_canvas(fig, root)
    status = tk.StringVar(value="")
    ttk.Label(root, textvariable=status, anchor="w", padding=px(8, 4)).pack(side=tk.BOTTOM, fill=tk.X)
    toolbar = NavigationToolbar2Tk(canvas, root, pack_toolbar=False)
    toolbar.update()
    toolbar.pack(side=tk.BOTTOM, fill=tk.X)
    _match_toolbar(toolbar, root.cget("background"))
    canvas.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)

    triangulation = mtri.Triangulation(
        structure.points[:, 0], structure.points[:, 1], structure.triangles
    )

    def _slice_axis_code() -> str:
        s = slice_axis_var.get().strip().lower()
        if s.startswith("x"):
            return "x"
        if s.startswith("y"):
            return "y"
        return "z"

    def _update_slice_range(reset_pos: bool = True):
        if structure_3d is None:
            return
        bx, by, bz = structure_3d.bounds
        lo, hi = {"x": bx, "y": by, "z": bz}[_slice_axis_code()]
        slice_slider.configure(from_=lo, to=hi)
        if reset_pos:
            mid = 0.5 * (lo + hi)
            slice_slider.set(mid)
            slice_pos_var.set(f"{mid:.6g}")

    def _update_3d_mode_frames(*_):
        slice_frame.pack_forget()
        cut3d_frame.pack_forget()
        if structure_3d is None:
            return
        if view_mode_var.get() == "3D View":
            cut3d_frame.pack(side=tk.LEFT, padx=px(4, 0))
        else:
            slice_frame.pack(side=tk.LEFT, padx=px(4, 0))

    def sync_3d_controls():
        if structure_3d is not None:
            bx, by, bz = structure_3d.bounds
            clip_xmax_var.set(f"{bx[1]:.6g}")
            clip_ymin_var.set(f"{by[0]:.6g}")
            clip_zmax_var.set(f"{bz[1]:.6g}")
            mirror_z_var.set(abs(bz[0]) < 1e-6 and bz[1] > 0.0)
            _update_slice_range(reset_pos=True)
            view_mode_var.set("2D Slice")
            if not controls_3d.winfo_ismapped():
                controls_3d.pack(side=tk.TOP, fill=tk.X, before=canvas.get_tk_widget())
            _update_3d_mode_frames()
        else:
            if controls_3d.winfo_ismapped():
                controls_3d.pack_forget()
            view_mode_var.set("2D Slice")

    def apply_2d_slice(*_):
        nonlocal structure, triangulation, slice_labels
        if structure_3d is None:
            return
        try:
            pos = float(slice_pos_var.get())
        except ValueError:
            status.set("Slice position must be a number.")
            return
        ax_code = _slice_axis_code()
        try:
            new_s2d, new_labels = v3d.slice_plane(structure_3d, ax_code, pos, SupremStructure)
        except Exception as exc:
            status.set(f"Slice error: {exc}")
            return
        structure = new_s2d
        slice_labels = new_labels
        triangulation = mtri.Triangulation(
            structure.points[:, 0], structure.points[:, 1], structure.triangles
        )
        u0, u1 = float(np.nanmin(structure.points[:, 0])), float(np.nanmax(structure.points[:, 0]))
        v0, v1 = float(np.nanmin(structure.points[:, 1])), float(np.nanmax(structure.points[:, 1]))
        um = 0.5 * (u0 + u1)
        line_x0_var.set(f"{um:.6g}")
        line_y0_var.set(f"{v0:.6g}")
        line_x1_var.set(f"{um:.6g}")
        line_y1_var.set(f"{v1:.6g}")
        thickness_x0_var.set(f"{u0:.6g}")
        thickness_x1_var.set(f"{u1:.6g}")
        redraw()

    def reset_3d_cuts():
        if structure_3d is None:
            return
        bx, by, bz = structure_3d.bounds
        clip_xmax_var.set(f"{bx[1]:.6g}")
        clip_ymin_var.set(f"{by[0]:.6g}")
        clip_zmax_var.set(f"{bz[1]:.6g}")
        redraw()

    def _on_slice_slider_move(val):
        slice_pos_var.set(f"{float(val):.5g}")

    def _on_slice_axis_change(*_):
        _update_slice_range(reset_pos=True)
        apply_2d_slice()

    def _open_webgl_3d():
        if structure_3d is None:
            return
        try:
            try:
                from suprem_viewer import webgl_3d
            except ImportError:
                import webgl_3d
            url, _ = webgl_3d.launch_webgl_viewer(structure_3d, open_browser=True, block=False)
            status.set(f"Opened interactive 60 FPS WebGL 2.5D viewer at {url}")
            if os.environ.get("OPEN_TCAD_WEBGL_HOST") == "0.0.0.0":
                try:
                    root.clipboard_clear()
                    root.clipboard_append(url)
                except Exception:
                    pass
                messagebox.showinfo(
                    "Interactive 2.5D Viewer Running",
                    f"Open this URL in your host browser (Chrome / Edge / Firefox):\n\n{url}\n\n"
                    "(The URL has been copied to your clipboard.)",
                    parent=root,
                )
        except Exception as exc:
            messagebox.showerror("WebGL 2.5D Viewer Failed", str(exc), parent=root)

    webgl_btn.configure(command=_open_webgl_3d)
    slice_slider.configure(command=_on_slice_slider_move)
    slice_slider.bind("<ButtonRelease-1>", lambda *_: apply_2d_slice())
    slice_pos_entry.bind("<Return>", apply_2d_slice)
    slice_axis_box.bind("<<ComboboxSelected>>", _on_slice_axis_change)
    slice_apply_btn.configure(command=apply_2d_slice)
    cut3d_apply_btn.configure(command=lambda: redraw())
    cut3d_reset_btn.configure(command=reset_3d_cuts)
    for ent in (clip_x_entry, clip_y_entry, clip_z_entry):
        ent.bind("<Return>", lambda *_: redraw())

    def _draw_3d():
        nonlocal ax
        from mpl_toolkits.mplot3d.art3d import Poly3DCollection
        from matplotlib.patches import Patch

        if hasattr(ax, "elev") and hasattr(ax, "azim"):
            cam_angles[0] = float(ax.elev)
            cam_angles[1] = float(ax.azim)

        fig.clear()
        ax = fig.add_subplot(111, projection="3d")
        bx, by, bz = structure_3d.bounds
        try:
            cx_hi = float(clip_xmax_var.get()) if clip_xmax_var.get().strip() else bx[1]
            cy_lo = float(clip_ymin_var.get()) if clip_ymin_var.get().strip() else by[0]
            cz_hi = float(clip_zmax_var.get()) if clip_zmax_var.get().strip() else bz[1]
        except ValueError:
            status.set("3D cut limits must be numbers.")
            canvas.draw_idle()
            return

        clip_x = (bx[0], cx_hi) if cx_hi < bx[1] - 1e-9 else None
        clip_y = (cy_lo, by[1]) if cy_lo > by[0] + 1e-9 else None
        clip_z = (bz[0], cz_hi) if cz_hi < bz[1] - 1e-9 else None

        field = field_var.get()
        polys, f_regs, f_vals = v3d.extract_3d_cutaway_faces(
            structure_3d,
            clip_x=clip_x,
            clip_y=clip_y,
            clip_z=clip_z,
            mirror_z=mirror_z_var.get(),
            field=field,
        )
        if not polys:
            status.set("No 3D cells remain inside the current 3D cut bounds.")
            canvas.draw_idle()
            return

        edge_col = "#222222" if mesh_var.get() else "none"
        lw = 0.15 if mesh_var.get() else 0.0

        if field == "Material":
            mat_colors = {
                "silicon": (0.56, 0.58, 0.62, 0.92),
                "si": (0.56, 0.58, 0.62, 0.92),
                "oxide": (0.22, 0.52, 0.88, 0.25 if fade_oxide_var.get() else 0.85),
                "sio2": (0.22, 0.52, 0.88, 0.25 if fade_oxide_var.get() else 0.85),
                "ox": (0.22, 0.52, 0.88, 0.25 if fade_oxide_var.get() else 0.85),
                "nitride": (0.20, 0.70, 0.36, 0.70),
                "si3n4": (0.20, 0.70, 0.36, 0.70),
                "oxni": (0.20, 0.70, 0.36, 0.70),
                "poly": (0.85, 0.22, 0.20, 0.95),
                "polysi": (0.85, 0.22, 0.20, 0.95),
                "aluminum": (0.78, 0.80, 0.84, 0.95),
                "elec": (0.78, 0.80, 0.84, 0.95),
            }
            fallback_cmap = matplotlib.colormaps["tab10"]
            legend_seen = {}
            # Group polygons by region so translucent oxide renders cleanly
            for rid in sorted(set(int(r) for r in f_regs)):
                reg_obj = structure_3d.regions.get(rid)
                mname = reg_obj.material if reg_obj else f"region_{rid}"
                rgba = mat_colors.get(mname.lower(), (*fallback_cmap(rid % 10)[:3], 0.85))
                r_polys = [polys[i] for i in range(len(polys)) if f_regs[i] == rid]
                ax.add_collection3d(
                    Poly3DCollection(r_polys, facecolors=[rgba], edgecolors=edge_col, linewidths=lw)
                )
                if mname not in legend_seen:
                    legend_seen[mname] = Patch(facecolor=rgba[:3], alpha=min(1.0, rgba[3] + 0.2), label=mname)
            ax.legend(handles=list(legend_seen.values()), loc="upper left", fontsize=8.5)
            title_field = "Material"
            status.set(
                f"3D Material: {len(polys)} exposed faces, "
                f"points={len(structure_3d.points)}, prisms={len(structure_3d.prisms)}, tets={len(structure_3d.tets)}"
            )
        else:
            vals = f_vals.copy()
            if abs_var.get():
                vals = np.abs(vals)
            if log_var.get():
                pos = np.where(vals > 0, vals, np.nan)
                vals = np.log10(pos)
                title_field = f"log10({field})"
            else:
                title_field = field
            finite = vals[np.isfinite(vals)]
            vmin = float(finite.min()) if finite.size else 0.0
            vmax = float(finite.max()) if finite.size else 1.0
            if not auto_scale_var.get():
                try:
                    if min_var.get().strip():
                        vmin = float(min_var.get())
                    if max_var.get().strip():
                        vmax = float(max_var.get())
                except ValueError:
                    pass
            else:
                min_var.set(f"{vmin:.6g}")
                max_var.set(f"{vmax:.6g}")
            if vmax <= vmin:
                vmax = vmin + 1.0
            cmap = matplotlib.colormaps["viridis"]
            norm = matplotlib.colors.Normalize(vmin=vmin, vmax=vmax)
            fcolors = cmap(norm(np.nan_to_num(vals, nan=vmin)))
            if fade_oxide_var.get():
                for i, r in enumerate(f_regs):
                    reg_obj = structure_3d.regions.get(int(r))
                    if reg_obj and reg_obj.material.lower() == "oxide":
                        fcolors[i, 3] = 0.20
            ax.add_collection3d(
                Poly3DCollection(polys, facecolors=fcolors, edgecolors=edge_col, linewidths=lw)
            )
            sm = matplotlib.cm.ScalarMappable(cmap=cmap, norm=norm)
            sm.set_array([])
            fig.colorbar(sm, ax=ax, shrink=0.72, pad=0.08, label=title_field)
            status.set(
                f"3D {title_field}: min={vmin:.6g}, max={vmax:.6g}, {len(polys)} faces"
            )

        z_lo = -bz[1] if mirror_z_var.get() else bz[0]
        z_hi = bz[1]
        ax.set_xlim(bx[0], bx[1])
        ax.set_ylim(z_lo, z_hi)
        ax.set_zlim(-by[1], -by[0])
        dx = max(bx[1] - bx[0], 1e-3)
        dz = max(z_hi - z_lo, 1e-3)
        dy = max(by[1] - by[0], 1e-3)
        ax.set_box_aspect([dx, dz, dy])
        ax.view_init(elev=cam_angles[0], azim=cam_angles[1])
        ax.set_xlabel("X [um]")
        ax.set_ylabel("Z [um]")
        ax.set_zlabel("-Y [um]")
        ax.set_title(f"{structure_3d.path.name} (2.5D): {title_field}")
        canvas.draw_idle()

    def redraw(*_):
        nonlocal ax
        if structure_3d is not None and view_mode_var.get() == "3D View":
            _draw_3d()
            return
        fig.clear()
        ax = fig.add_subplot(111)
        field = field_var.get()
        values = scalar_values(structure, field)
        values, title_field = field_display_values(
            structure, values, field, log_var.get(), abs_first=abs_var.get()
        )

        vmin = None
        vmax = None
        if field != "Material" and not auto_scale_var.get():
            try:
                vmin = float(min_var.get()) if min_var.get().strip() else None
                vmax = float(max_var.get()) if max_var.get().strip() else None
            except ValueError:
                status.set("Scale min/max must be numbers, or enable auto scale.")
                canvas.draw_idle()
                return
            if vmin is not None and vmax is not None and vmin >= vmax:
                status.set("Scale min must be less than scale max.")
                canvas.draw_idle()
                return

        if structure_3d is not None:
            ax.set_title(f"{structure.path.name} ({slice_axis_var.get()} = {slice_pos_var.get()} um): {title_field}")
            ax.set_xlabel(slice_labels[0])
            ax.set_ylabel(slice_labels[1])
        else:
            ax.set_title(f"{structure.path.name}: {title_field}")
            ax.set_xlabel("x [um]")
            ax.set_ylabel("y [um]")
        try:
            y_stretch = float(y_stretch_var.get())
            if y_stretch <= 0.0:
                raise ValueError
        except ValueError:
            status.set("Y stretch must be a positive number.")
            canvas.draw_idle()
            return
        ax.set_aspect(y_stretch, adjustable="datalim", anchor="C")
        if structure_3d is None or _slice_axis_code() != "y":
            ax.invert_yaxis()

        if field == "Material":
            cmap = matplotlib.colormaps["tab20"].resampled(
                max(len(material_entries(structure)), 1)
            )
            artist = ax.tripcolor(
                triangulation,
                facecolors=values,
                shading="flat",
                edgecolors="k" if mesh_var.get() else "none",
                linewidth=0.15,
                cmap=cmap,
                vmin=-0.5,
                vmax=max(len(material_entries(structure)) - 0.5, 0.5),
            )
            add_material_legend(ax, structure, cmap)
        else:
            colours = field_colour_map(
                values, field, log_var.get(), abs_var.get(), vmin, vmax
            )
            artist = ax.tripcolor(
                triangulation,
                facecolors=colours.values,
                shading="flat",
                edgecolors="k" if mesh_var.get() else "none",
                linewidth=0.12,
                cmap=colours.cmap,
                vmin=colours.vmin,
                vmax=colours.vmax,
            )
            if smooth_var.get():
                draw_smooth_field(ax, structure, field, colours, log_var.get(), abs_var.get(),
                                  limits=artist.get_clim())
        if mesh_var.get() and field != "Material":
            ax.triplot(triangulation, color="black", linewidth=0.1, alpha=0.4)
        if junction_var.get():
            overlay_junction(ax, structure, triangulation)
        if depletion_var.get():
            overlay_depletion(ax, structure)
        try:
            v_scale = max(0.15, float(vec_scale_var.get()))
        except ValueError:
            v_scale = 1.0
        if vec_current_var.get():
            overlay_vectors(ax, structure, "Current", scale=v_scale)
        if vec_efield_var.get():
            overlay_vectors(ax, structure, "E-field", scale=v_scale)
        try:
            x0, y0, x1, y1, _ = read_line_inputs()
            ax.plot([x0, x1], [y0, y1], color="red", linewidth=1.4, linestyle="--")
        except ValueError:
            pass
        try:
            thickness_x_values = read_thickness_inputs()
            for x in thickness_x_values:
                ax.axvline(x, color="black", linewidth=0.6, alpha=0.35, linestyle=":")
        except ValueError:
            pass
        if field != "Material":
            add_field_colorbar(fig, ax, artist, colours, title_field)
        apply_gui_layout(fig, field)
        finite = values[np.isfinite(values)]
        if finite.size:
            if field != "Material" and auto_scale_var.get():
                if signed_doping_map(field, log_var.get(), abs_var.get()):
                    # symmetric about the junction, in signed decades
                    top = float(np.max(np.abs(finite)))
                    min_var.set(f"{-top:.6g}")
                    max_var.set(f"{top:.6g}")
                else:
                    min_var.set(f"{finite.min():.6g}")
                    max_var.set(f"{finite.max():.6g}")
            status.set(
                f"{field}: min={finite.min():.6g}, max={finite.max():.6g}, "
                f"triangles={len(structure.triangles)}, points={len(structure.points)}"
            )
        canvas.draw_idle()

    def save_png():
        filename = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG image", "*.png"), ("All files", "*.*")],
        )
        if filename:
            fig.savefig(filename, dpi=180)

    def open_file(*_):
        nonlocal structure, structure_3d, slice_labels, triangulation, last_dir
        chosen = filedialog.askopenfilename(
            parent=root,
            title="Open Structure File",
            initialdir=last_dir,
            filetypes=structure_filetypes,
        )
        if not chosen:
            return
        if is_curve_file(chosen):
            last_dir = str(Path(chosen).parent)
            window = tk.Toplevel(root)
            try:
                build_curve_window(window, chosen, px, fit_window, root.cget("background"))
            except Exception as exc:
                window.destroy()
                messagebox.showerror("Open Electrical Result Failed", str(exc), parent=root)
            return
        try:
            new_structure, new_s3d, new_labels = load_any_structure(chosen)
        except Exception as exc:
            messagebox.showerror("Open Structure Failed", str(exc), parent=root)
            return
        structure = new_structure
        structure_3d = new_s3d
        slice_labels = new_labels
        update_depletion_state()
        last_dir = str(structure.path.parent)
        root.title(f"SUPREM Structure Viewer - {structure.path.name}")
        triangulation = mtri.Triangulation(
            structure.points[:, 0], structure.points[:, 1], structure.triangles
        )
        field_box["values"] = structure.fields
        if field_var.get() not in structure.fields:
            field_var.set("Material" if "Material" in structure.fields else structure.fields[0])
        x0 = float(np.nanmin(structure.points[:, 0]))
        x1 = float(np.nanmax(structure.points[:, 0]))
        y0 = float(np.nanmin(structure.points[:, 1]))
        y1 = float(np.nanmax(structure.points[:, 1]))
        xm = 0.5 * (x0 + x1)
        line_x0_var.set(f"{xm:.6g}")
        line_y0_var.set(f"{y0:.6g}")
        line_x1_var.set(f"{xm:.6g}")
        line_y1_var.set(f"{y1:.6g}")
        thickness_x0_var.set(f"{x0:.6g}")
        thickness_x1_var.set(f"{x1:.6g}")
        sync_3d_controls()
        redraw()

    def read_line_inputs() -> tuple[float, float, float, float, int]:
        x0 = float(line_x0_var.get())
        y0 = float(line_y0_var.get())
        x1 = float(line_x1_var.get())
        y1 = float(line_y1_var.get())
        samples = int(line_samples_var.get())
        if samples < 2:
            raise ValueError("line profile needs at least 2 samples")
        if x0 == x1 and y0 == y1:
            raise ValueError("line endpoints must be different")
        return x0, y0, x1, y1, samples

    def read_thickness_inputs() -> np.ndarray:
        x0 = float(thickness_x0_var.get())
        x1 = float(thickness_x1_var.get())
        samples = int(thickness_samples_var.get())
        if samples < 1:
            raise ValueError("thickness samples must be at least 1")
        if samples == 1:
            return np.array([0.5 * (x0 + x1)], dtype=float)
        return np.linspace(x0, x1, samples)

    def open_line_profile():
        field = field_var.get()
        if field == "Material":
            status.set("Choose a scalar field before plotting a line profile.")
            return
        try:
            x0, y0, x1, y1, samples = read_line_inputs()
            distances, values, xs, ys, title_field = sample_line_profile(
                structure, field, log_var.get(), x0, y0, x1, y1, samples,
                abs_first=abs_var.get(),
            )
        except ValueError as exc:
            status.set(str(exc))
            return
        finite = np.isfinite(values)
        if not np.any(finite):
            status.set("Line does not intersect plottable scalar data.")
            return

        profile = tk.Toplevel(root)
        profile.title(f"Line Profile - {title_field}")
        fit_window(profile, 900, 640)
        profile_controls = ttk.Frame(profile, padding=px(6))
        profile_controls.pack(side=tk.TOP, fill=tk.X)
        profile_fig = Figure(figsize=(8, 5), dpi=100, layout="constrained")
        profile_ax = profile_fig.add_subplot(111)
        profile_canvas = _tk_figure_canvas(profile_fig, profile)
        overlay_log, overlay_abs = log_var.get(), abs_var.get()
        silicon = silicon_start_distance(structure, x0, y0, x1, y1)
        # measured profiles are depths below the silicon surface: shift them to where the cut enters silicon
        shift_var = tk.StringVar(value=f"{silicon:.6g}" if silicon is not None else "0")

        def draw_profile(*_):
            try:
                shift = float(shift_var.get())
            except ValueError:
                status.set("The overlay x shift must be a number.")
                return
            profile_ax.clear()
            profile_ax.scatter(distances[finite], values[finite], s=18)
            profile_ax.plot(distances[finite], values[finite], linewidth=0.8, alpha=0.6,
                            label=structure.path.name)
            for index, (label, _, _, ox, oy) in enumerate(overlays):
                profile_ax.plot(ox + shift, overlay_profile_values(oy, overlay_log, overlay_abs),
                                ls="none", marker="o", ms=4, mfc="none",
                                color=OVERLAY_COLOURS[index % len(OVERLAY_COLOURS)], label=label)
            profile_ax.set_title(f"{structure.path.name}: {title_field} line profile")
            profile_ax.set_xlabel("distance along line [um]")
            profile_ax.set_ylabel(title_field)
            profile_ax.grid(True, alpha=0.3)
            if overlays:
                profile_ax.legend(fontsize=8)
            profile_canvas.draw_idle()
        profile_toolbar = NavigationToolbar2Tk(profile_canvas, profile, pack_toolbar=False)
        profile_toolbar.update()
        profile_toolbar.pack(side=tk.BOTTOM, fill=tk.X)
        _match_toolbar(profile_toolbar, root.cget("background"))
        profile_canvas.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        def save_profile_png():
            filename = filedialog.asksaveasfilename(
                parent=profile,
                defaultextension=".png",
                filetypes=[("PNG image", "*.png"), ("All files", "*.*")],
            )
            if filename:
                profile_fig.savefig(filename, dpi=180)

        def save_profile_csv():
            filename = filedialog.asksaveasfilename(
                parent=profile,
                defaultextension=".csv",
                filetypes=[("CSV file", "*.csv"), ("All files", "*.*")],
            )
            if filename:
                save_line_profile_csv(filename, distances, xs, ys, values, title_field)

        ttk.Button(profile_controls, text="Save PNG", command=save_profile_png).pack(
            side=tk.LEFT
        )
        ttk.Button(profile_controls, text="Save CSV", command=save_profile_csv).pack(
            side=tk.LEFT, padx=px(8, 0)
        )
        overlays = _add_overlay_controls(profile_controls, profile, px,
                                         reference_csv_dir(structure.path) or structure.path.parent,
                                         draw_profile)
        ttk.Label(profile_controls, text="overlay x shift (µm)").pack(side=tk.LEFT, padx=px(10, 4))
        shift_entry = ttk.Entry(profile_controls, textvariable=shift_var, width=8)
        shift_entry.pack(side=tk.LEFT)
        shift_entry.bind("<Return>", draw_profile)
        shift_entry.bind("<FocusOut>", draw_profile)
        draw_profile()
        status.set(
            f"Line profile: {np.count_nonzero(finite)} finite samples of {samples}."
        )
        profile_canvas.draw_idle()

    def open_material_thicknesses():
        try:
            x_values = read_thickness_inputs()
        except ValueError as exc:
            status.set(str(exc))
            return
        rows = material_thickness_rows(structure, x_values)
        if not rows:
            status.set("No material thicknesses found for the selected x range.")
            return

        thickness = tk.Toplevel(root)
        thickness.title("Material Thicknesses")
        fit_window(thickness, 760, 560)
        thickness_controls_inner = ttk.Frame(thickness, padding=px(6))
        thickness_controls_inner.pack(side=tk.TOP, fill=tk.X)
        table_frame = ttk.Frame(thickness, padding=px(6, 0, 6, 6))
        table_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        columns = (
            "x_um",
            "region",
            "material_id",
            "material",
            "top_y_um",
            "bottom_y_um",
            "thickness_um",
        )
        tree = ttk.Treeview(
            table_frame, columns=columns, show="headings", height=18
        )
        yscroll = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=tree.yview)
        xscroll = ttk.Scrollbar(table_frame, orient=tk.HORIZONTAL, command=tree.xview)
        tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)

        headings = {
            "x_um": "x [um]",
            "region": "region",
            "material_id": "mat id",
            "material": "material",
            "top_y_um": "top y [um]",
            "bottom_y_um": "bottom y [um]",
            "thickness_um": "thickness [um]",
        }
        widths = {
            "x_um": 95,
            "region": 70,
            "material_id": 70,
            "material": 120,
            "top_y_um": 95,
            "bottom_y_um": 105,
            "thickness_um": 115,
        }
        for column in columns:
            tree.heading(column, text=headings[column])
            tree.column(column, width=px(widths[column]), anchor=tk.E)
        tree.column("material", anchor=tk.W)

        for row in rows:
            tree.insert(
                "",
                tk.END,
                values=(
                    f"{row['x_um']:.6g}",
                    row["region"],
                    row["material_id"],
                    row["material"],
                    f"{row['top_y_um']:.6g}",
                    f"{row['bottom_y_um']:.6g}",
                    f"{row['thickness_um']:.6g}",
                ),
            )

        def save_thickness_csv():
            filename = filedialog.asksaveasfilename(
                parent=thickness,
                defaultextension=".csv",
                filetypes=[("CSV file", "*.csv"), ("All files", "*.*")],
            )
            if filename:
                save_material_thickness_csv(filename, rows)
                messagebox.showinfo(
                    "Material Thicknesses",
                    f"Saved {len(rows)} thickness rows.",
                    parent=thickness,
                )

        ttk.Button(
            thickness_controls_inner, text="Save CSV", command=save_thickness_csv
        ).pack(side=tk.LEFT)
        status.set(
            f"Material thicknesses: {len(rows)} segments across {len(x_values)} x sample(s)."
        )

    ttk.Button(controls, text="Apply Scale", command=redraw).pack(side=tk.LEFT, padx=px(8, 0))
    ttk.Button(field_controls, text="Open…", command=open_file).pack(side=tk.RIGHT, padx=px(6, 0))
    ttk.Button(field_controls, text="Save PNG", command=save_png).pack(side=tk.RIGHT)
    ttk.Button(field_controls, text="Redraw", style="Primary.TButton", command=redraw).pack(
        side=tk.RIGHT, padx=px(0, 6)
    )
    root.bind("<Control-o>", open_file)
    ttk.Button(line_controls, text="Plot Line", command=open_line_profile).pack(
        side=tk.LEFT, padx=px(8, 0)
    )
    ttk.Button(
        thickness_controls,
        text="Extract Thicknesses",
        command=open_material_thicknesses,
    ).pack(side=tk.LEFT, padx=px(8, 0))

    field_box.bind("<<ComboboxSelected>>", redraw)
    log_var.trace_add("write", redraw)
    abs_var.trace_add("write", redraw)
    mesh_var.trace_add("write", redraw)
    smooth_var.trace_add("write", redraw)
    junction_var.trace_add("write", redraw)
    depletion_var.trace_add("write", redraw)
    vec_current_var.trace_add("write", redraw)
    vec_efield_var.trace_add("write", redraw)
    vec_scale_entry.bind("<Return>", redraw)
    vec_scale_entry.bind("<FocusOut>", redraw)
    auto_scale_var.trace_add("write", redraw)

    def _on_view_mode_change(*_):
        _update_3d_mode_frames()
        redraw()

    view_mode_var.trace_add("write", _on_view_mode_change)
    mirror_z_var.trace_add("write", redraw)
    fade_oxide_var.trace_add("write", redraw)
    sync_3d_controls()
    redraw()
    root.mainloop()


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "structure",
        nargs="?",
        default=None,
        help="SUPREM .str, TIF .tif, or VTK .vtu structure file, or an electrical result "
             "(Genius .dat, CSV/TSV, *.measurement.json); opens a file dialog if omitted",
    )
    parser.add_argument(
        "--initial-dir",
        default=None,
        help="initial directory for the Open File dialog when no structure is passed",
    )
    parser.add_argument("--field", default="Material", help="field to plot")
    parser.add_argument("--log10", action="store_true", help="plot log10(field)")
    parser.add_argument("--abs", action="store_true", dest="abs_first",
                        help="take absolute value of the field before log10; useful for "
                             "NetDoping where you want magnitude only, not the sign flip "
                             "across the junction")
    parser.add_argument("--mesh", action="store_true", help="overlay mesh edges")
    parser.add_argument("--junction", action="store_true",
                        help="overlay the metallurgical junction (NetDoping=0 contour) as a black line")
    parser.add_argument("--depletion", action="store_true",
                        help="overlay depletion region edges (majority carriers = 0.5 |NetDoping|) "
                             "as white dashed lines; needs a file with electron and hole densities")
    parser.add_argument("--current-vectors", action="store_true",
                        help="overlay conventional current density vectors (A/cm^2) from VTU data")
    parser.add_argument("--efield-vectors", action="store_true",
                        help="overlay electric field vectors (V/cm) from VTU data")
    parser.add_argument("--vector-scale", type=float, default=1.0,
                        help="arrow size multiplier for vector overlays (default: 1.0)")
    parser.add_argument("--contours", type=int, default=0, help="number of contour levels")
    parser.add_argument("--vmin", type=float, help="minimum scalar color scale value")
    parser.add_argument("--vmax", type=float, help="maximum scalar color scale value")
    parser.add_argument(
        "--y-stretch",
        type=float,
        default=1.0,
        help="display-only vertical stretch factor for structure plots",
    )
    parser.add_argument("--save", help="save PNG instead of opening a window")
    parser.add_argument(
        "--line",
        nargs=4,
        type=float,
        metavar=("X0", "Y0", "X1", "Y1"),
        help="plot a 1-D scalar profile along this line",
    )
    parser.add_argument(
        "--line-samples",
        type=int,
        default=200,
        help="number of samples for --line",
    )
    parser.add_argument("--line-save", help="save the 1-D line profile PNG")
    parser.add_argument("--line-csv", help="save the 1-D line profile CSV")
    parser.add_argument("--list", action="store_true", help="list available fields and exit")
    parser.add_argument("--gui", action="store_true", help="open the viewer (default with no batch option)")
    parser.add_argument("--tk", action="store_true",
                        help="the previous Tk viewer instead of the browser viewer (webapp/)")
    parser.add_argument("--no-browser", action="store_true",
                        help="browser viewer: print its address instead of opening a browser")
    parser.add_argument(
        "--plot",
        action="store_true",
        help="open a one-shot matplotlib plot instead of the Tk viewer",
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    if args.vmin is not None and args.vmax is not None and args.vmin >= args.vmax:
        raise ValueError("--vmin must be less than --vmax")
    if args.y_stretch <= 0.0:
        raise ValueError("--y-stretch must be positive")

    if (
        not args.save
        and not args.list
        and not args.plot
        and not args.line
        and not args.line_save
        and not args.line_csv
    ):
        if not args.tk:
            sys.path.insert(0, str(Path(__file__).resolve().parent / "webapp"))
            import server as web_server

            view = {k: v for k, v in {
                "field": args.field if args.field != "Material" else None, "log": args.log10 or None,
                "abs": args.abs_first or None, "mesh": args.mesh or None, "junction": args.junction or None,
                "depletion": args.depletion or None,
                "current": args.current_vectors or None, "efield": args.efield_vectors or None,
                "vector_scale": args.vector_scale if args.vector_scale != 1.0 else None,
                "contours": args.contours or None, "vmin": args.vmin,
                "vmax": args.vmax, "y_stretch": args.y_stretch if args.y_stretch != 1.0 else None}.items()
                if v is not None}
            return web_server.launch(args.structure, args.initial_dir, open_browser=not args.no_browser,
                                     view=view or None)
        launch_gui(
            args.structure,
            initial_vmin=args.vmin,
            initial_vmax=args.vmax,
            initial_y_stretch=args.y_stretch,
            initial_mesh=args.mesh,
            initial_dir=args.initial_dir,
        )
        return 0

    if args.structure is None:
        raise ValueError("A structure file argument is required for non-GUI mode.")
    structure = read_structure(args.structure)
    if args.list:
        print("Fields:")
        for field in structure.fields:
            print(f"  {field}")
        print("\nRegions:")
        for region in sorted(structure.regions.values(), key=lambda item: item.index):
            print(f"  {region.index}: {region.material} (material id {region.material_id})")
        print(f"\nPoints: {len(structure.points)}")
        print(f"Triangles: {len(structure.triangles)}")
        print(f"Solution records: {len(structure.solutions)}")
        return 0

    if args.line or args.line_save or args.line_csv:
        if args.line is None:
            raise ValueError("--line is required with --line-save or --line-csv")
        x0, y0, x1, y1 = args.line
        if args.line_csv:
            distances, values, xs, ys, title_field = sample_line_profile(
                structure,
                args.field,
                args.log10,
                x0,
                y0,
                x1,
                y1,
                args.line_samples,
                abs_first=args.abs_first,
            )
            save_line_profile_csv(args.line_csv, distances, xs, ys, values, title_field)
        if args.line_save or not args.line_csv:
            plot_line_profile(
                structure,
                args.field,
                args.log10,
                x0,
                y0,
                x1,
                y1,
                args.line_samples,
                output=args.line_save,
                show=args.line_save is None,
                abs_first=args.abs_first,
            )
        return 0

    plot_structure(
        structure,
        field=args.field,
        log10=args.log10,
        mesh=args.mesh,
        contours=args.contours,
        vmin=args.vmin,
        vmax=args.vmax,
        y_stretch=args.y_stretch,
        output=args.save,
        show=args.save is None,
        junction=args.junction,
        depletion=args.depletion,
        abs_first=args.abs_first,
        current_vectors=args.current_vectors,
        efield_vectors=args.efield_vectors,
        vector_scale=args.vector_scale,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
