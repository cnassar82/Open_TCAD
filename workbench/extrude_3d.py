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
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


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

    # Ensure we have an oxide region to assign STI prisms to
    sti_ox_reg_idx: Optional[int] = None
    if z_sti is not None:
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
    contact_edges_2d: List[Tuple[int, int, str, bool]] = []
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
                    contact_edges_2d.append((u, v, cname, active_only))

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
                    contact_edges_2d.append((u, v, body_contact_name, False))

    contact_to_bc = {name: idx for idx, name in enumerate(contact_names_set)}

    # Pre-resolve 2D nodal (Donor, Acceptor) per original material
    donor_idx = next((i for i, s in enumerate(m2.sol_names) if s.lower().startswith("don")), None)
    accept_idx = next((i for i, s in enumerate(m2.sol_names) if s.lower().startswith("acc")), None)
    if donor_idx is None or accept_idx is None:
        raise ValueError(f"Could not find Donor/Accept in 2D TIF solution header: {m2.sol_names}")

    # Extrude into 3D PRISM6!
    nz = len(z_planes)
    n_slabs = nz - 1
    n3d = n2d * nz

    # Track semiconductor (node3d, reg3d) pairs that need doping records
    semicon_regs = {i for i, (m3, _, _) in enumerate(reg_list) if m3 in ("Silicon", "PolySi")}
    semicon_node_reg: Dict[Tuple[int, int], Tuple[int, str]] = {}

    prisms: List[Tuple[int, int, int, int, int, int, int]] = []
    qfaces: List[Tuple[int, int, int, int, int]] = []

    for k in range(n_slabs):
        z0, z1 = z_planes[k], z_planes[k + 1]
        z_mid = 0.5 * (z0 + z1)
        in_sti = (z_sti is not None) and (z_mid > z_sti)
        off0 = k * n2d
        off1 = (k + 1) * n2d

        for nr, na, nb, nc in tris_2d:
            reg_3d = nr
            if in_sti and nr in si_reg_indices:
                cy = (coords_2d[na][1] + coords_2d[nb][1] + coords_2d[nc][1]) / 3.0
                if cy < y_sti_bot:
                    reg_3d = sti_ox_reg_idx

            p0, p1, p2 = off0 + na, off0 + nb, off0 + nc
            p3, p4, p5 = off1 + na, off1 + nb, off1 + nc
            prisms.append((reg_3d, p0, p1, p2, p3, p4, p5))

            if reg_3d in semicon_regs:
                orig_mat = reg_list[reg_3d][2]
                for n2_idx, n3_idx in ((na, p0), (nb, p1), (nc, p2), (na, p3), (nb, p4), (nc, p5)):
                    semicon_node_reg[(n3_idx, reg_3d)] = (used_old_nodes[n2_idx], orig_mat)

        # Contact quad faces on this slab
        for u, v, cname, active_only in contact_edges_2d:
            if active_only and in_sti:
                continue
            bc_id = contact_to_bc[cname]
            qfaces.append((off0 + u, off0 + v, off1 + v, off1 + u, bc_id))

    # Write TIF3D file
    tif3d_path = Path(tif3d_path)
    tif3d_path.parent.mkdir(parents=True, exist_ok=True)
    with open(tif3d_path, "w", encoding="utf-8") as out:
        out.write("h TIF3D V1.1\n")
        for k, z in enumerate(z_planes):
            off = k * n2d
            for i, (x, y) in enumerate(coords_2d):
                out.write(f"c {off + i} {x:.8g} {y:.8g} {z:.8g}\n")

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
        for (n3_idx, reg_3d), (old_nid, orig_mat) in sorted(semicon_node_reg.items()):
            vals = m2.nodal_sol.get((old_nid, orig_mat))
            if vals is None:
                # Fallback to Si doping if material key differs
                vals = m2.nodal_sol.get((old_nid, "Si"), [0.0, 0.0])
            donor = max(0.0, vals[donor_idx])
            accept = max(0.0, vals[accept_idx])
            out.write(f"n {n3_idx} {reg_3d} {donor:.8e} {accept:.8e}\n")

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
