#!/usr/bin/env python3
"""Convert a SUPREM structure to a Genius TIF with named contacts.

The Genius SUPREM importer reads the mesh and doping, but it does not create
boundary records.  This script keeps the SUPREM mesh and solution data and adds
boundary/interface edges.  The default CLI behavior keeps the original PMOS
convenience naming: three aluminum regions become Source/Gate/Drain and the
silicon backside becomes Body.
"""

from __future__ import annotations

import argparse
import math
import warnings
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path


SUPREM_MATERIAL_TO_TIF = {
    1: "Ox",
    2: "Nit",
    3: "Si",
    4: "Elec",
    5: "Ox",      # OxNi (oxynitride): exported as Ox; contact_export sets its permittivity PMI
    6: "Elec",
    9: "Elec",    # Ti (normally stripped before export)
    10: "Elec",   # TiSi2: merged into the Al / poly electrode it touches (workbench/contact_export.py)
    11: "Elec",   # Mo gate metal
}

# Match suprem4/src/include/impurity.h: 7/8 are holes/X velocity,
# 24/25 are grain size/tracer, not aluminum/nitrogen dopants.
# Genius materials on either side of an InsulatorInterface boundary (2026-12-02, audit G5)
SEMICONDUCTOR_TIF = ("Si", "PolySi")
INSULATOR_TIF = ("Ox", "Nit")

DOPING_CODE_TO_NAME = {
    2: "Arsenic",
    3: "Phosphorus",
    4: "Antimony",
    5: "Boron",
    20: "ArsenicActive",
    21: "PhosphorusActive",
    22: "AntimonyActive",
    23: "BoronActive",
}


@dataclass
class Node:
    idx: int
    x: float
    y: float
    h: float


@dataclass
class Tri:
    idx: int
    region: int
    nodes: tuple[int, int, int]
    neigh: tuple[int, int, int]


@dataclass
class Region:
    idx: int
    mat_id: int
    name: str

    @property
    def tif_material(self) -> str:
        return SUPREM_MATERIAL_TO_TIF.get(self.mat_id, "Vacuum")


@dataclass
class SolutionRow:
    node_index_zero_based: int
    material_id: int
    values: list[float]


@dataclass
class ContactSpec:
    name: str
    kind: str
    target: str
    region: int | None = None
    edges: list[int] | None = None
    work_function: float = 5.25
    tied: list[int] | None = None   # further conductor regions wired to this electrode (Kelvin pairs)

    @property
    def genius_type(self) -> str:
        return "GateContact" if self.kind == "gate" else "OhmicContact"


def parse_suprem(path: Path, auto_name_electrodes: bool = True):
    nodes: dict[int, Node] = {}
    tris: list[Tri] = []
    regions: dict[int, Region] = {}
    sol_codes: list[int] = []
    sol_rows: list[SolutionRow] = []

    for raw in path.read_text().splitlines():
        parts = raw.split()
        if not parts:
            continue
        flag = parts[0]
        if flag == "c":
            idx = int(parts[1])
            nodes[idx] = Node(idx, float(parts[2]), float(parts[3]), float(parts[4]))
        elif flag == "t":
            idx = int(parts[1])
            region = int(parts[2])
            tri_nodes = (int(parts[3]), int(parts[4]), int(parts[5]))
            neigh = (int(parts[6]), int(parts[7]), int(parts[8]))
            tris.append(Tri(idx, region, tri_nodes, neigh))
        elif flag == "r":
            idx = int(parts[1])
            mat_id = int(parts[2])
            regions[idx] = Region(idx, mat_id, f"region_{idx - 1}")
        elif flag == "s":
            sol_codes = [int(v) for v in parts[2 : 2 + int(parts[1])]]
        elif flag == "n":
            node_index_zero_based = int(parts[1])
            material_id = int(parts[2])
            values = [float(v) for v in parts[3:]]
            sol_rows.append(SolutionRow(node_index_zero_based, material_id, values))

    if not nodes or not tris or not regions:
        raise RuntimeError(f"{path} does not look like a complete SUPREM structure")

    if auto_name_electrodes:
        name_electrodes(nodes, tris, regions)
    return nodes, tris, regions, sol_codes, sol_rows


def region_extents(
    nodes: dict[int, Node], tris: list[Tri]
) -> dict[int, tuple[float, float, float, float]]:
    extents: dict[int, list[float]] = {}
    for tri in tris:
        box = extents.setdefault(
            tri.region, [float("inf"), -float("inf"), float("inf"), -float("inf")]
        )
        for node_id in tri.nodes:
            node = nodes[node_id]
            box[0] = min(box[0], node.x)
            box[1] = max(box[1], node.x)
            box[2] = min(box[2], node.y)
            box[3] = max(box[3], node.y)
    return {idx: tuple(box) for idx, box in extents.items()}


def name_electrodes(nodes: dict[int, Node], tris: list[Tri], regions: dict[int, Region]) -> None:
    extents = region_extents(nodes, tris)
    aluminum = [r for r in regions.values() if r.mat_id == 6]
    aluminum.sort(key=lambda r: 0.5 * (extents[r.idx][0] + extents[r.idx][1]))
    labels = ["Source", "Gate", "Drain"]
    for region, label in zip(aluminum, labels):
        region.name = label


def suggested_contacts(
    nodes: dict[int, Node],
    tris: list[Tri],
    regions: dict[int, Region],
    body_tol: float = 1e-6,
) -> list[ContactSpec]:
    extents = region_extents(nodes, tris)
    aluminum = [r for r in regions.values() if r.mat_id == 6]
    aluminum.sort(key=lambda r: 0.5 * (extents[r.idx][0] + extents[r.idx][1]))
    labels = ["Source", "Gate", "Drain"]
    contacts = [
        ContactSpec(
            name=label,
            kind="gate" if label == "Gate" else "ohmic",
            target="region",
            region=region.idx,
        )
        for region, label in zip(aluminum, labels)
    ]

    _boundary_edges, edge_number, edge_regions = build_edges(tris)
    body_edges = find_body_edges(nodes, regions, edge_regions, edge_number, body_tol)
    if body_edges:
        contacts.append(
            ContactSpec(name="Body", kind="ohmic", target="boundary", edges=body_edges)
        )
    return contacts


def tri_edges(tri: Tri) -> tuple[tuple[int, int], tuple[int, int], tuple[int, int]]:
    a, b, c = tri.nodes
    return ((a, b), (b, c), (c, a))


def normalized_edge(edge: tuple[int, int]) -> tuple[int, int]:
    a, b = edge
    return (a, b) if a < b else (b, a)


def build_edges(tris: list[Tri]):
    edge_to_tris: dict[tuple[int, int], list[tuple[Tri, int]]] = defaultdict(list)
    for tri in tris:
        for side, edge in enumerate(tri_edges(tri)):
            edge_to_tris[normalized_edge(edge)].append((tri, side))

    boundary_edges: list[tuple[int, int]] = []
    edge_regions: dict[tuple[int, int], set[int]] = {}
    for edge, owners in edge_to_tris.items():
        regions = {tri.region for tri, _side in owners}
        if len(owners) == 1 or len(regions) > 1:
            edge_regions[edge] = regions
            boundary_edges.append(edge)

    boundary_edges.sort()
    edge_number = {edge: i + 1 for i, edge in enumerate(boundary_edges)}
    return boundary_edges, edge_number, edge_regions


def find_body_edges(
    nodes: dict[int, Node],
    regions: dict[int, Region],
    edge_regions: dict[tuple[int, int], set[int]],
    edge_number: dict[tuple[int, int], int],
    tol: float,
) -> list[int]:
    silicon_regions = {idx for idx, region in regions.items() if region.tif_material == "Si"}
    # backside of the silicon, not of the whole structure (a deeper non-Si region would leave no
    # Body edges) (2026-12-02, audit G5); a region's lowest point lies on its boundary edges
    si_nodes = {n for edge, owners in edge_regions.items() if owners & silicon_regions for n in edge}
    if not si_nodes:
        return []
    ymax = max(nodes[n].y for n in si_nodes)
    body = []
    for edge, owners in edge_regions.items():
        if not (owners & silicon_regions):
            continue
        n1, n2 = nodes[edge[0]], nodes[edge[1]]
        if abs(n1.y - ymax) <= tol and abs(n2.y - ymax) <= tol:
            body.append(edge_number[edge])
    body.sort()
    return body


def region_boundary_map(
    edge_regions: dict[tuple[int, int], set[int]],
    edge_number: dict[tuple[int, int], int],
) -> dict[int, list[int]]:
    by_region: dict[int, list[int]] = defaultdict(list)
    for edge, owners in edge_regions.items():
        for region in owners:
            by_region[region].append(edge_number[edge])
    for edges in by_region.values():
        edges.sort()
    return by_region


def solution_name_to_index(sol_codes: list[int]) -> dict[str, int]:
    names = [DOPING_CODE_TO_NAME.get(code, f"Code{code}") for code in sol_codes]
    return {name: idx for idx, name in enumerate(names)}


def pick(row: SolutionRow, name_to_index: dict[str, int], *names: str) -> float:
    for name in names:
        idx = name_to_index.get(name)
        if idx is not None and idx < len(row.values):
            # negative SUPREM undershoots are not doping (2026-12-02, audit G5)
            return max(0.0, row.values[idx])
    return 0.0


def acceptor_donor(row: SolutionRow, name_to_index: dict[str, int]) -> tuple[float, float]:
    accept = (
        pick(row, name_to_index, "BoronActive", "Boron")
        + pick(row, name_to_index, "AluminumActive", "Aluminum")
    )
    donor = (
        pick(row, name_to_index, "PhosphorusActive", "Phosphorus")
        + pick(row, name_to_index, "ArsenicActive", "Arsenic")
        + pick(row, name_to_index, "AntimonyActive", "Antimony")
        + pick(row, name_to_index, "NitrogenActive", "Nitrogen")
    )
    return accept, donor


class MeshQualityError(ValueError):
    """the mesh would give Genius degenerate control volumes (2026-12-02, audit G4)"""


def check_mesh_quality(
    nodes: dict[int, Node], tris: list[Tri], max_angle_warn: float = 175.0
) -> dict[str, float]:
    """Mesh gate before a TIF export (2026-12-02, audit G4).

    Raises MeshQualityError for zero-area or inverted triangles (sign opposite to the mesh's
    orientation; Genius divides by the circumcircle determinant) and for distinct nodes at identical
    coordinates.  Warns for triangles with an angle above max_angle_warn: their negative Voronoi
    couplings are clamped to zero by Genius, i.e. the edge carries no flux.
    """
    used = sorted({n for tri in tris for n in tri.nodes})
    missing = [n for n in used if n not in nodes]
    if missing:
        raise MeshQualityError(f"{len(missing)} triangle node(s) are not in the node list, e.g. {missing[:5]}")
    seen: dict[tuple[float, float], int] = {}
    duplicates = []
    for n in used:
        key = (nodes[n].x, nodes[n].y)
        if key in seen:
            duplicates.append((seen[key], n, key))
        else:
            seen[key] = n
    if duplicates:
        a, b, (x, y) = duplicates[0]
        raise MeshQualityError(
            f"{len(duplicates)} duplicate vertex pair(s), e.g. nodes {a} and {b} at ({x:g}, {y:g}) um")

    areas = []
    for tri in tris:
        p0, p1, p2 = (nodes[n] for n in tri.nodes)
        areas.append(0.5 * ((p1.x - p0.x) * (p2.y - p0.y) - (p1.y - p0.y) * (p2.x - p0.x)))
    orientation = 1.0 if sum(areas) >= 0 else -1.0
    bad = []
    max_angle = 0.0
    obtuse = []
    for tri, area in zip(tris, areas):
        p = [nodes[n] for n in tri.nodes]
        lengths = [math.hypot(p[(i + 1) % 3].x - p[i].x, p[(i + 1) % 3].y - p[i].y) for i in range(3)]
        lmax = max(lengths)
        if orientation * area <= 1e-12 * lmax * lmax or lmax == 0.0:
            bad.append((tri.idx, area))
            continue
        worst = 0.0
        for i in range(3):   # angle at p[i] between the edges to p[i+1] and p[i+2]
            ax, ay = p[(i + 1) % 3].x - p[i].x, p[(i + 1) % 3].y - p[i].y
            bx, by = p[(i + 2) % 3].x - p[i].x, p[(i + 2) % 3].y - p[i].y
            worst = max(worst, math.degrees(math.atan2(abs(ax * by - ay * bx), ax * bx + ay * by)))
        max_angle = max(max_angle, worst)
        if worst > max_angle_warn:
            obtuse.append((worst, tri.idx))
    if bad:
        idx, area = bad[0]
        kind = "inverted" if orientation * area < 0 else "zero-area"
        raise MeshQualityError(
            f"{len(bad)} zero-area or inverted triangle(s) (e.g. triangle {idx}, {kind}, area {area:.3g} um^2); "
            "the Genius control volumes would be undefined")
    if obtuse:
        obtuse.sort(reverse=True)
        warnings.warn(
            f"{len(obtuse)} triangle(s) with an angle above {max_angle_warn:g} deg (worst {obtuse[0][0]:.2f} deg, "
            f"triangle {obtuse[0][1]}); Genius drops their negative Voronoi couplings", stacklevel=2)
    return {"max_angle_deg": max_angle, "angles_above_warn": len(obtuse)}


def tif_region_labels(
    regions: dict[int, Region],
    contacts: list[ContactSpec] | None = None,
    material_map: dict[int, str] | None = None,
) -> dict[int, tuple[str, str]]:
    """region index -> (TIF material, region label) exactly as write_tif writes them (2026-12-02, audit G5)"""
    mm = SUPREM_MATERIAL_TO_TIF if material_map is None else material_map
    contact_names = {
        c.region: c.name for c in (contacts or []) if c.target == "region" and c.region is not None
    }
    return {
        idx: (mm.get(region.mat_id, "Vacuum"), contact_names.get(idx, region.name))
        for idx, region in regions.items()
    }


def insulator_interfaces(
    tris: list[Tri], labels: dict[int, tuple[str, str]]
) -> list[str]:
    """Genius IDs (alphabetical RegionA_to_RegionB) of every semiconductor (Si, PolySi) / insulator
    (Ox, Nit) interface.  Genius gives each of them QF = +1e10 cm^-2 unless a BOUNDARY card sets it,
    so the exporters write a card for every one (2026-12-02, audit G5)."""
    _, _, owners = build_edges(tris)
    ids = set()
    for shared in owners.values():
        if len(shared) != 2:
            continue
        a, b = sorted(shared)
        mats = {labels[a][0], labels[b][0]}
        if mats & set(SEMICONDUCTOR_TIF) and mats & set(INSULATOR_TIF) and len(mats) == 2:
            ids.add("_to_".join(sorted((labels[a][1], labels[b][1]))))
    return sorted(ids)


def write_tif(
    out_path: Path,
    nodes: dict[int, Node],
    tris: list[Tri],
    regions: dict[int, Region],
    sol_codes: list[int],
    sol_rows: list[SolutionRow],
    body_tol: float,
    contacts: list[ContactSpec] | None = None,
    material_map: dict[int, str] | None = None,
    doping_cap: dict[int, float] | None = None,
) -> dict[str, int]:
    """material_map: SUPREM material id -> TIF material for this export (default SUPREM_MATERIAL_TO_TIF;
    pass a copy instead of changing the module map).  doping_cap: SUPREM material id -> cap (cm^-3) on
    the exported Accept + Donor of its nodes, both scaled (e.g. inactive poly dopant).
    (2026-12-02, audits G4/G5)"""
    mm = dict(SUPREM_MATERIAL_TO_TIF if material_map is None else material_map)
    quality = check_mesh_quality(nodes, tris)

    # dense 1-based ids (the TIF reader indexes by them) (2026-12-02, audit G5); identity for the
    # usual SUPREM output.  Edge numbers below are already dense.
    node_id = {old: new for new, old in enumerate(sorted(nodes), start=1)}
    tri_id = {tri.idx: new for new, tri in enumerate(sorted(tris, key=lambda t: t.idx), start=1)}
    if len(tri_id) != len(tris):
        raise MeshQualityError("duplicate triangle ids in the structure")
    region_id = {old: new for new, old in enumerate(sorted(regions), start=1)}
    if any(node_id[k] != k for k in node_id) or any(tri_id[k] != k for k in tri_id) \
            or any(region_id[k] != k for k in region_id):
        nodes = {node_id[k]: Node(node_id[k], n.x, n.y, n.h) for k, n in nodes.items()}
        tris = [Tri(tri_id[t.idx], region_id[t.region], tuple(node_id[n] for n in t.nodes),
                    tuple(tri_id.get(m, -1024) if m > 0 else m for m in t.neigh)) for t in tris]
        regions = {region_id[k]: Region(region_id[k], r.mat_id, r.name) for k, r in regions.items()}
        if contacts is not None:
            contacts = [ContactSpec(c.name, c.kind, c.target,
                                    region_id[c.region] if c.region is not None else None,
                                    c.edges, c.work_function) for c in contacts]
        # edge numbers of boundary contacts refer to the caller's build_edges; renumbering keeps the
        # node order, so the sorted edge list and its numbers are unchanged
    sol_rows = list(sol_rows)
    for row in sol_rows:
        if row.node_index_zero_based + 1 not in node_id:
            raise MeshQualityError(f"doping row for node {row.node_index_zero_based + 1}, which is not in the mesh")

    boundary_edges, edge_number, edge_regions = build_edges(tris)
    by_region = region_boundary_map(edge_regions, edge_number)
    if contacts is None:
        body_edges = find_body_edges(nodes, regions, edge_regions, edge_number, body_tol)
        if not body_edges:
            raise RuntimeError("No backside Body edges found. Try increasing --body-tol.")
        contacts = [
            ContactSpec(name=region.name, kind="ohmic", target="region", region=region.idx)
            for region in regions.values()
            if region.name in {"Source", "Drain"}
        ]
        contacts.extend(
            ContactSpec(name=region.name, kind="gate", target="region", region=region.idx)
            for region in regions.values()
            if region.name == "Gate"
        )
        contacts.append(
            ContactSpec(name="Body", kind="ohmic", target="boundary", edges=body_edges)
        )
    body_edge_count = sum(
        len(contact.edges or [])
        for contact in contacts
        if contact.target == "boundary" and contact.name == "Body"
    )
    region_contact_names = {
        contact.region: contact.name
        for contact in contacts
        if contact.target == "region" and contact.region is not None
    }

    name_to_index = solution_name_to_index(sol_codes)
    # node doping rows carry the same material names as their regions (SUPREM_MATERIAL_TO_TIF;
    # e.g. poly kept as the PolySi semiconductor for gate-depletion C-V)
    material_name = {0: "Vacuum", **mm}
    # (2026-12-02, audit G5) the cap acts on the resolved Accept/Donor (works with or without *Active
    # columns; without them it caps SUPREM's chemical totals)
    caps = {m: c for m, c in (doping_cap or {}).items() if c and c > 0}
    if caps and not any(name.endswith("Active") for name in name_to_index):
        warnings.warn("doping cap requested but the structure has no *Active columns: "
                      "capping the chemical (total) doping", stacklevel=2)

    with out_path.open("w") as fout:
        fout.write("h TIF V1.2.1 MEDICI generated_by_make_genius_contacts.py\n")
        fout.write("cd GEN blnk blnk blnk cart2D 1.0 0.0\n")
        fout.write("cg 300\n")

        for idx in sorted(nodes):
            node = nodes[idx]
            fout.write(f"c {idx:8d} {node.x: .12e} {node.y: .12e} {node.h: .12e}\n")

        for edge in boundary_edges:
            eidx = edge_number[edge]
            fout.write(f"e {eidx:8d} {edge[0]:8d} {edge[1]:8d} 0\n")

        for idx in sorted(regions):
            region = regions[idx]
            name = region_contact_names.get(idx, region.name)
            fout.write(f"r {idx:4d} {mm.get(region.mat_id, 'Vacuum'):<14s} {name}\n")
            for eidx in by_region.get(idx, []):
                fout.write(f"b {eidx:8d}\n")

        interface_index = max(regions) + 1
        for contact in contacts:
            if contact.target != "boundary":
                continue
            edges = sorted(set(contact.edges or []))
            if not edges:
                continue
            fout.write(f"i {interface_index:4d} Vacuum         {contact.name} 0\n")
            for eidx in edges:
                fout.write(f"j {eidx:8d}\n")
            interface_index += 1

        for tri in tris:
            fout.write(
                f"t {tri.idx:8d} {tri.region:8d}"
                f" {tri.nodes[0]:8d} {tri.nodes[1]:8d} {tri.nodes[2]:8d}"
                f" {tri.neigh[0]:8d} {tri.neigh[1]:8d} {tri.neigh[2]:8d}\n"
            )

        if sol_rows:
            btrp_idx = sol_codes.index(49) if 49 in sol_codes else None
            if btrp_idx is not None:
                fout.write("s 3 Accept Donor InterfaceCharge\n")
            else:
                fout.write("s 2 Accept Donor\n")
            for row in sol_rows:
                accept, donor = acceptor_donor(row, name_to_index)
                cap = caps.get(row.material_id)
                if cap is not None and accept + donor > cap:
                    accept, donor = accept * cap / (accept + donor), donor * cap / (accept + donor)
                medici_node_index = node_id[row.node_index_zero_based + 1]
                mat = material_name.get(row.material_id, "Vacuum")
                if btrp_idx is not None:
                    btrp = max(0.0, row.values[btrp_idx]) if (row.material_id == 3 and btrp_idx < len(row.values)) else 0.0
                    ic = -btrp
                    fout.write(
                        f"n {medici_node_index:8d} {mat:<14s}"
                        f" {accept: .12e} {donor: .12e} {ic: .12e}\n"
                    )
                else:
                    fout.write(
                        f"n {medici_node_index:8d} {mat:<14s}"
                        f" {accept: .12e} {donor: .12e}\n"
                    )

    counts = {
        "nodes": len(nodes),
        "triangles": len(tris),
        "edges": len(boundary_edges),
        "body_edges": body_edge_count,
        "max_angle_deg": round(quality["max_angle_deg"], 3),
        "angles_above_175": quality["angles_above_warn"],
    }
    return counts


def write_deck(out_path: Path, tif_path: Path, contacts: list[ContactSpec] | None = None) -> None:
    if contacts is None:
        contacts = [
            ContactSpec("Source", "ohmic", "region"),
            ContactSpec("Gate", "gate", "region"),
            ContactSpec("Drain", "ohmic", "region"),
            ContactSpec("Body", "ohmic", "boundary"),
        ]
    fout = out_path.open("w")
    with fout:
        fout.write("GLOBAL TExternal=300 DopingScale=1e18 Z.Width=1.0\n\n")
        fout.write(f'IMPORT TIFFile="{tif_path.name}"\n\n')
        for contact in contacts:
            if contact.target == "region":
                if contact.kind == "gate":
                    fout.write(
                        f"CONTACT  Type=GateContact  ID={contact.name} "
                        f"WorkFunction={contact.work_function:g} Res=0 Cap=0 Ind=0\n"
                    )
                else:
                    fout.write(
                        f"CONTACT  Type=OhmicContact ID={contact.name} Res=0 Cap=0 Ind=0\n"
                    )
        for contact in contacts:
            if contact.target == "boundary":
                fout.write(
                    f"BOUNDARY Type={contact.genius_type} ID={contact.name} "
                    "Res=0 Cap=0 Ind=0\n"
                )
        fout.write("\n")
        fout.write("METHOD Type=DDML1 NS=Basic LS=MUMPS MaxIt=30\n")
        fout.write("SOLVE Type=EQUILIBRIUM\n\n")
        fout.write(f"EXPORT VTKFile={tif_path.stem}_equilibrium.vtu\n\n")
        fout.write("END\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="pmos.str", type=Path)
    parser.add_argument("--tif", default="pmos_contacts.tif", type=Path)
    parser.add_argument("--deck", default="rit_pmos_contacts.in", type=Path)
    parser.add_argument("--body-tol", default=1e-6, type=float)
    args = parser.parse_args()

    nodes, tris, regions, sol_codes, sol_rows = parse_suprem(args.input)
    counts = write_tif(args.tif, nodes, tris, regions, sol_codes, sol_rows, args.body_tol)
    write_deck(args.deck, args.tif)

    print(f"wrote {args.tif}")
    print(f"wrote {args.deck}")
    print(
        "mesh: "
        f"{counts['nodes']} nodes, {counts['triangles']} triangles, "
        f"{counts['edges']} boundary/interface edges, {counts['body_edges']} Body edges"
    )
    print("contacts: Source, Gate, Drain, Body")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
