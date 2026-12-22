"""TIF3D writer for unstructured 3D meshes: tetrahedra, prisms or both (Genius).

Records (coordinates in um):
  c id x y z                      node
  r idx material name             region
  i idx name idx                  boundary label (contacts)
  f id a b c label                triangle boundary face (tet sides, prism ends)
  q id a b c d label              quad boundary face (prism sides)
  t id region a b c d             tetrahedron (libMesh TET4 order)
  p id region a b c d e f         prism (libMesh PRISM6 order: 0-1-2 bottom, 3-4-5 top)
  s 2 Donor Acceptor / u 2 cm^-3 cm^-3 / n node region donor acceptor
     with stress: s 8 Donor Acceptor stress_xx .. stress_xz (Pa, tension positive, mesh axes)
Interfaces and outer boundaries are discovered by Genius; only contacts are listed.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

TIF_MATERIAL = {"silicon": "Si", "oxide": "SiO2", "poly": "PolySi", "nitride": "Si3N4",
                "hfo2": "HfO2"}

STRESS = ("stress_xx", "stress_yy", "stress_zz", "stress_xy", "stress_yz", "stress_xz")


def solution_header(stress):
    """The s and u records: the node columns are the doping, then the stress if there is any."""
    names, units = ["Donor", "Acceptor"], ["cm^-3", "cm^-3"]
    if stress:
        names, units = names + list(STRESS), units + ["Pa"] * 6
    return [f"s {len(names)} " + " ".join(names), f"u {len(units)} " + " ".join(units)]


def orient_tets(points, tets):
    """Tets with positive orientation ((b-a) x (c-a)) . (d-a) > 0, libMesh's convention."""
    tets = np.array(tets, dtype=np.int64, copy=True)
    a, b, c, d = (points[tets[:, k]] for k in range(4))
    neg = np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a) < 0
    tets[neg, 1], tets[neg, 2] = tets[neg, 2], tets[neg, 1].copy()
    return tets


def orient_prisms(points, prisms):
    """Prisms with positive orientation ((p1-p0) x (p2-p0)) . (p3-p0) > 0 (libMesh PRISM6:
    the end triangle 0-1-2 wound toward the other end 3-4-5)."""
    prisms = np.array(prisms, dtype=np.int64, copy=True)
    if not len(prisms):
        return prisms.reshape(0, 6)
    p0, p1, p2, p3 = (points[prisms[:, k]] for k in range(4))
    neg = np.einsum("ij,ij->i", np.cross(p1 - p0, p2 - p0), p3 - p0) < 0
    prisms[neg, 1], prisms[neg, 2] = prisms[neg, 2], prisms[neg, 1].copy()
    prisms[neg, 4], prisms[neg, 5] = prisms[neg, 5], prisms[neg, 4].copy()
    return prisms


def write_tif3d(path, points, regions, *, tets=None, tet_region=None, prisms=None,
                prism_region=None, contacts=None, doping=None, stress=None):
    """points (N, 3) um; regions: list of material names (region index = position);
    tets (M, 4) / prisms (P, 6) node ids with per-element region indices;
    contacts: name -> list of node-id tuples (3 = triangle face, 4 = quad face);
    doping: region index -> (donor (N,), acceptor (N,)) node values (cm^-3).
    stress: region index of `doping` -> {STRESS name: (N,) node values, Pa}, tension positive, mesh axes."""
    points = np.asarray(points, float)
    tets = np.zeros((0, 4), np.int64) if tets is None else orient_tets(points, tets)
    prisms = np.zeros((0, 6), np.int64) if prisms is None else orient_prisms(points, prisms)
    tet_region = np.zeros(0, np.int64) if tet_region is None else np.asarray(tet_region)
    prism_region = np.zeros(0, np.int64) if prism_region is None else np.asarray(prism_region)
    # zip() below would silently drop the elements without a region
    if len(tets) != len(tet_region):
        raise ValueError(f"{len(tets)} tets but {len(tet_region)} tet regions")
    if len(prisms) != len(prism_region):
        raise ValueError(f"{len(prisms)} prisms but {len(prism_region)} prism regions")
    contacts = contacts or {}
    lines = ["h TIF3D V1.1"]
    lines += [f"c {i} {x:.12g} {y:.12g} {z:.12g}" for i, (x, y, z) in enumerate(points)]
    for r, m in enumerate(regions):
        lines.append(f"r {r} {TIF_MATERIAL.get(m, m)} {m}")
    names = list(contacts)
    for b, name in enumerate(names):
        lines.append(f"i {b} {name} {b}")
    nf = nq = 0
    for b, name in enumerate(names):
        for face in contacts[name]:
            if len(face) == 3:
                lines.append(f"f {nf} {face[0]} {face[1]} {face[2]} {b}")
                nf += 1
            else:
                lines.append(f"q {nq} {face[0]} {face[1]} {face[2]} {face[3]} {b}")
                nq += 1
    for i, (t, r) in enumerate(zip(tets, tet_region)):
        lines.append(f"t {i} {r} {t[0]} {t[1]} {t[2]} {t[3]}")
    for i, (p, r) in enumerate(zip(prisms, prism_region)):
        lines.append(f"p {i} {r} {p[0]} {p[1]} {p[2]} {p[3]} {p[4]} {p[5]}")
    if doping:
        lines += solution_header(stress)
        none = np.zeros(len(points))
        for r, (nd, na) in doping.items():
            used = np.unique(np.concatenate([tets[tet_region == r].ravel(),
                                             prisms[prism_region == r].ravel()]))
            more = [stress.get(r, {}).get(name, none) for name in STRESS] if stress else []
            for n in used:
                lines.append(f"n {n} {r} {nd[n]:.6e} {na[n]:.6e}" + "".join(f" {v[n]:.6e}" for v in more))
    Path(path).write_text("\n".join(lines) + "\n")
    return {"nodes": len(points), "tets": len(tets), "prisms": len(prisms),
            "tri_faces": nf, "quad_faces": nq}


# ----------------------------------------------------------------- tensor helpers
KUHN = ((0, 1, 3, 7), (0, 1, 5, 7), (0, 2, 3, 7), (0, 2, 6, 7), (0, 4, 5, 7), (0, 4, 6, 7))


def tensor_nodes(xs, ys, zs):
    X, Y, Z = np.meshgrid(xs, ys, zs, indexing="ij")
    return np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)


def _nid(shape):
    return np.arange(np.prod(shape)).reshape(shape)


def box_corners(shape_nodes, i, j, k, nid=None):
    """The 8 corners of box (i, j, k), bit b0 = +x, b1 = +y, b2 = +z. nid: _nid(shape_nodes)
    when called in a loop (building it is O(nodes))."""
    if nid is None:
        nid = _nid(shape_nodes)
    return [nid[i + (c & 1), j + ((c >> 1) & 1), k + ((c >> 2) & 1)] for c in range(8)]


def kuhn_tets(nx, ny, nz):
    """Six tets per box of an (nx, ny, nz)-box tensor grid; every tet shares the box's
    main diagonal, so all tets of a box share its circumsphere (box-method duals)."""
    shape = (nx + 1, ny + 1, nz + 1)
    nid = _nid(shape)
    out = []
    for i in range(nx):
        for j in range(ny):
            for k in range(nz):
                c = box_corners(shape, i, j, k, nid)
                out += [[c[a] for a in t] for t in KUHN]
    return np.array(out, np.int64)


def box_prisms(nx, ny, nz):
    """Two prisms per box (triangles in x-y extruded along z), as process3d.device."""
    shape = (nx + 1, ny + 1, nz + 1)
    nid = _nid(shape)
    out = []
    for i in range(nx):
        for j in range(ny):
            for k in range(nz):
                c = box_corners(shape, i, j, k, nid)
                a, b, cc, d = c[0], c[1], c[3], c[2]          # (x0,y0) (x1,y0) (x1,y1) (x0,y1) at z0
                a1, b1, cc1, d1 = c[4], c[5], c[7], c[6]
                out += [[a, b, cc, a1, b1, cc1], [a, cc, d, a1, cc1, d1]]
    return np.array(out, np.int64)
