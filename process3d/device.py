"""Device mesh of a process3d structure for Genius (module 4).

The open Genius tree has 3D PRISM6 finite volumes but no hexahedra, so the structure is
meshed on a tensor grid (the process columns in x and z, global y lines) and each box is
split into two right-triangle prisms (triangles in x-y, extruded along z). A right
triangle has zero coupling across its hypotenuse and positive couplings on its legs, so
the finite-volume system is that of the box grid.

Geometry: every box takes the material of its column at the box centre (so LOCOS and
spacers become staircases at the y-line resolution). Dielectric above the poly and the
dielectric over source/drain contact openings are removed (the electrodes sit there).
Doping: every node takes, per region, the mean over its (up to four) columns of the
column profile at the node's depth (log-linear between cell centres), chemical
concentrations (the solid-solubility clamp of SUPREM's `active` is inactive at these
levels and is applied when given a temperature).

Contacts come from the layout labels: a label on the CONTACT mask names the contact
opening under it; a label on another mask (the gate label on POLY) names the contact
openings that lie on that mask's polygon. `body` is the bottom of the silicon.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import masks as mk

DONORS = ("phosphorus", "arsenic", "antimony")
ACCEPTORS = ("boron",)
TIF_MATERIAL = {"silicon": "Si", "oxide": "SiO2", "poly": "PolySi", "nitride": "Si3N4"}
SEMI = ("silicon", "poly")
REMOVABLE = ("oxide", "nitride", "photoresist", "titanium", "oxynitride")


@dataclass
class DeviceSpec:
    depth: float = 2.5               # silicon kept below the highest active Si surface (um)
    crop_x: tuple | None = None      # (x0, x1) window crop (um); None = whole window
    crop_z: tuple | None = None
    h_surface: float = 0.001         # y spacing at the active Si surface and gate oxide (um)
    h_bulk: float = 0.2              # largest y spacing in the silicon
    h_field: float = 0.02            # largest y spacing over the LOCOS / spacer height range
    ratio: float = 1.25
    contact_mask: str = "CONTACT"
    active_mask: str = "ACTIVE"
    body: str = "body"
    min_y_gap: float = 0.0004        # y lines closer than this are merged


@dataclass
class DeviceMesh:
    xe: np.ndarray
    ye: np.ndarray
    ze: np.ndarray
    material: np.ndarray             # (nx, ny, nz) material name per box, "" = void
    donor: dict = field(default_factory=dict)      # region material -> (nx+1, ny+1, nz+1)
    acceptor: dict = field(default_factory=dict)
    contacts: dict = field(default_factory=dict)   # name -> list of (ix, jy, iz, side)
    notes: list = field(default_factory=list)


# --------------------------------------------------------------------- columns
def _columns(state):
    """Per column (ix, iz): list of (y0, y1, material) layers, top first, and the cell
    profiles (yc, fields) of every material run."""
    xe, ze = state["xe"], state["ze"]
    nz = len(ze) - 1
    T = state["layer_T"]                              # (nl, nx, nz)
    mats = state["layer_material"]
    y_if = state["y_bottom"] - np.concatenate([np.zeros((1,) + T.shape[1:]), np.cumsum(T, axis=0)])
    return xe, ze, nz, T, mats, y_if


def _y_lines(state, spec: DeviceSpec, active, keep_top):
    xe, ze, nz, T, mats, y_if = _columns(state)
    nl = len(mats)
    is_si = np.array([m == "silicon" for m in mats])
    # silicon surface per column: top of the topmost silicon layer present
    si_top = np.full(T.shape[1:], np.nan)
    for k in range(nl):
        if is_si[k]:
            si_top = np.where(T[k] > 1e-9, y_if[k + 1], si_top)
    y_si_act = float(np.nanmin(np.where(active, si_top, np.nan)))
    y_si_max = float(np.nanmax(si_top))
    y_bot = y_si_act + spec.depth
    y_top = float(np.min(keep_top))

    anchors = []
    # every interface of the active columns (gate stack, S/D surface), finely resolved
    for k in range(nl + 1):
        real = np.zeros(T.shape[1:], bool)
        if k < nl:
            real |= T[k] > 1e-9
        if k > 0:
            real |= T[k - 1] > 1e-9
        ys = y_if[k][active & real]
        # only heights shared by many active columns (the flat gate stack, the S/D
        # surface); the beak and spacer slopes are followed by the h_field spacing
        vals, counts = np.unique(np.round(ys, 4), return_counts=True)
        need = max(3, int(0.05 * max(int(active.sum()), 1)))
        for y in vals[counts >= need]:
            if y_top - 1e-9 <= y <= y_bot:
                anchors.append((float(y), spec.h_surface))
    from .grid import graded_lines
    # field / spacer height range: bounded spacing so the staircase follows the shapes
    cap_field = (lambda y: spec.h_field if y < y_si_max + 0.05 else spec.h_bulk)
    lines = graded_lines(y_top, y_bot, anchors, spac=spec.h_bulk, ratio=spec.ratio,
                         end_spac=spec.h_field, cap=cap_field)
    # merge near-duplicates (keep anchors)
    keep = [lines[0]]
    anc = np.array(sorted(a for a, _ in anchors)) if anchors else np.zeros(0)
    for y in lines[1:]:
        if y - keep[-1] < spec.min_y_gap:
            if anc.size and np.min(np.abs(anc - y)) < 1e-7 and len(keep) > 1:
                keep[-1] = y
            continue
        keep.append(y)
    return np.array(keep), y_si_act


def _profiles(state):
    """Per column: dict material -> (yc, {species: values}) of its cells (top first)."""
    col, y0, y1, layer = state["col"], state["y0"], state["y1"], state["layer"]
    mats = np.array(state["layer_material"], dtype=object)[layer]
    start = state["start"]
    fields = state["fields"]
    species = [s for s in fields if s in DONORS + ACCEPTORS]
    out = []
    for c in range(len(start) - 1):
        a, b = start[c], start[c + 1]
        d = {}
        for m in SEMI:
            sel = np.nonzero(mats[a:b] == m)[0] + a
            if sel.size:
                d[m] = (0.5 * (y0[sel] + y1[sel]), y0[sel].min(), y1[sel].max(),
                        {s: fields[s][sel] for s in species})
        out.append(d)
    return out, species


def _sample(prof, y, ext):
    """Column profile (yc, ytop, ybot, values) at depths y: log-linear between cell
    centres, clamped beyond; NaN farther than `ext` outside the material."""
    yc, ytop, ybot, vals = prof
    order = np.argsort(yc)
    yc = yc[order]
    ok = (y >= ytop - ext) & (y <= ybot + ext)
    res = {}
    for s, v in vals.items():
        lv = np.log(np.maximum(v[order], 1.0))
        r = np.exp(np.interp(y, yc, lv))
        r[r <= 1.0 + 1e-12] = 0.0
        r[~ok] = np.nan
        res[s] = r
    return res


# ------------------------------------------------------------------------ build
def build(state, layout: mk.Layout3D, spec: DeviceSpec = DeviceSpec(), log=print) -> DeviceMesh:
    xe_all, ze_all, nz_all, T, mats, y_if = _columns(state)
    nl = len(mats)
    xc_all, zc_all = 0.5 * (xe_all[1:] + xe_all[:-1]), 0.5 * (ze_all[1:] + ze_all[:-1])
    ix_sel = np.arange(len(xc_all))
    iz_sel = np.arange(len(zc_all))
    if spec.crop_x:
        ix_sel = ix_sel[(xc_all >= spec.crop_x[0]) & (xc_all <= spec.crop_x[1])]
    if spec.crop_z:
        iz_sel = iz_sel[(zc_all >= spec.crop_z[0]) & (zc_all <= spec.crop_z[1])]
    xe = xe_all[ix_sel[0]: ix_sel[-1] + 2]
    ze = ze_all[iz_sel[0]: iz_sel[-1] + 2]
    sub = np.ix_(ix_sel, iz_sel)
    xc, zc = 0.5 * (xe[1:] + xe[:-1]), 0.5 * (ze[1:] + ze[:-1])
    nx, nz = len(xc), len(zc)

    active = mk.coverage(layout.polygons.get(spec.active_mask, []), xc, zc)
    contacts_cols = _contact_columns(layout, spec, xc, zc)

    # what each column keeps: layers from the bottom up to the topmost semiconductor;
    # dielectric above it is removed where it is poly (electrode on the gate) or where a
    # contact opening is
    Tl = T[(slice(None),) + sub]
    yi = y_if[(slice(None),) + sub]
    is_semi = np.array([m in SEMI for m in mats])
    top_semi = np.full((nx, nz), -1)
    for k in range(nl):
        top_semi = np.where(is_semi[k] & (Tl[k] > 1e-9), k, top_semi)
    poly_top = np.zeros((nx, nz), bool)
    for k in range(nl):
        poly_top |= (mats[k] == "poly") & (Tl[k] > 1e-9) & (top_semi == k)
    opened = poly_top.copy()
    for cols in contacts_cols.values():
        opened |= cols
    keep_top = np.where(opened, np.take_along_axis(yi, (top_semi + 1)[None], 0)[0],
                        yi[-1])
    ye, y_si_act = _y_lines({**state, "layer_T": Tl, "xe": xe, "ze": ze}, spec, active, keep_top)
    ym = 0.5 * (ye[1:] + ye[:-1])
    ny = len(ym)

    # box materials
    material = np.full((nx, ny, nz), "", dtype=object)
    for k in range(nl):
        inside = (ym[None, :, None] <= yi[k][:, None, :]) & (ym[None, :, None] > yi[k + 1][:, None, :])
        material[inside & (Tl[k][:, None, :] > 1e-9)] = mats[k]
    removed = (ym[None, :, None] < keep_top[:, None, :]) & opened[:, None, :]
    material[removed] = ""
    for m in np.unique(material):
        if m and m not in TIF_MATERIAL:
            material[material == m] = ""        # resist / metals left over: not in the device
    notes = []
    # a thin dielectric between poly and silicon must keep at least one box
    n_fix = _separate(material, "poly", "silicon", "oxide")
    if n_fix:
        notes.append(f"{n_fix} poly boxes touching silicon made oxide (gate oxide thinner than the y lines)")
    n_clr = _gate_clearance(material, ye, "poly", "silicon", "oxide")
    if n_clr:
        notes.append(f"{n_clr} poly boxes closer to a neighbour column's silicon than the gate "
                     "oxide made oxide (staircase steps)")

    # doping at nodes
    profiles, species = _profiles(state)
    nxa, nza = len(xc_all), len(zc_all)
    ext = 0.5 * max(np.max(np.diff(ye)), 0.01)
    donor, acceptor = {}, {}
    for m in SEMI:
        if not np.any(material == m):
            continue
        acc_d = np.zeros((nx + 1, ny + 1, nz + 1))
        acc_a = np.zeros_like(acc_d)
        cnt = np.zeros_like(acc_d)
        for i in range(nx):
            for j in range(nz):
                c = ix_sel[i] * nza + iz_sel[j]
                prof = profiles[c].get(m)
                if prof is None:
                    continue
                v = _sample(prof, ye, ext)
                d = sum((v[s] for s in species if s in DONORS), np.zeros(len(ye)))
                a = sum((v[s] for s in species if s in ACCEPTORS), np.zeros(len(ye)))
                okv = ~np.isnan(d) if species else np.ones(len(ye), bool)
                d, a = np.nan_to_num(d), np.nan_to_num(a)
                for di in (0, 1):
                    for dj in (0, 1):
                        acc_d[i + di, okv, j + dj] += d[okv]
                        acc_a[i + di, okv, j + dj] += a[okv]
                        cnt[i + di, okv, j + dj] += 1
        donor[m] = acc_d / np.maximum(cnt, 1)
        acceptor[m] = acc_a / np.maximum(cnt, 1)
        # nodes of region m no column reached (staircase corners): nearest in y
        used = _region_nodes(material, m)
        miss = used & (cnt == 0)
        if miss.any():
            for arr in (donor[m], acceptor[m]):
                _fill_nearest_y(arr, cnt > 0)
            notes.append(f"{int(miss.sum())} {m} nodes took the nearest sampled depth")

    dev = DeviceMesh(xe, ye, ze, material, donor, acceptor, notes=notes)
    _contacts(dev, contacts_cols, poly_top, spec)
    return dev


def _contact_columns(layout, spec, xc, zc):
    """contact name -> (nx, nz) columns under it, from the layout labels."""
    openings = layout.polygons.get(spec.contact_mask, [])
    out = {}
    claimed = set()
    for name, (mask, (lx, lz)) in sorted(layout.labels.items(), key=lambda t: t[1][0] != spec.contact_mask):
        if mask == spec.contact_mask:
            hits = [i for i, p in enumerate(openings) if _inside(p, lx, lz)]
        else:
            owners = [p for p in layout.polygons.get(mask, []) if _inside(p, lx, lz)]
            hits = [i for i, p in enumerate(openings) if i not in claimed
                    and any(_overlap(p, q) for q in owners)]
        if not hits:
            continue
        claimed.update(hits)
        cols = mk.coverage([openings[i] for i in hits], xc, zc)
        if not cols.any() and mask != spec.contact_mask:
            # the opening lies outside a cropped device (a slice of the channel): contact
            # the labelled conductor itself on its exposed top inside the crop
            cols = mk.coverage(owners, xc, zc)
        out[name] = cols
    return out


def _inside(poly, x, z):
    return bool(mk.coverage([poly], np.array([x]), np.array([z]))[0, 0])


def _overlap(p, q):
    a0, a1 = np.min(p, 0), np.max(p, 0)
    b0, b1 = np.min(q, 0), np.max(q, 0)
    if np.any(a1 <= b0) or np.any(b1 <= a0):
        return False
    c = np.mean(p, 0)
    return _inside(q, c[0], c[1])


def _separate(material, a, b, filler):
    """Boxes of `a` sharing any node with a `b` box become `filler` (two semiconductor
    regions may not meet, not even at an edge or corner: Genius' insulator interface
    needs the semiconductor first at every node). Returns how many changed."""
    nb = _region_nodes(material, b)
    nx, ny, nz = material.shape
    hit = np.zeros(material.shape, bool)
    for di in (0, 1):
        for dj in (0, 1):
            for dk in (0, 1):
                hit |= nb[di:di + nx, dj:dj + ny, dk:dk + nz]
    touch = hit & (material == a)
    material[touch] = filler
    return int(touch.sum())


def _gate_clearance(material, ye, a, b, filler):
    """Keep the gate dielectric thick across staircase steps.

    Each column has the right dielectric between its own silicon and poly, but where the
    silicon surface steps between neighbouring columns, the poly of one column can sit
    much closer to the silicon of the next than the oxide thickness (a parasitic edge
    device with a ~1 nm oxide). A box of `a` (poly) in column c becomes `filler` if its
    lower face lies less than t_req above the silicon top of c or of any of its eight
    neighbour columns, with t_req the thinner of the two columns' own dielectric
    thickness (silicon top minus the lowest poly face). Uses the dielectric of the
    columns as built, so a step never thins the oxide below the thinner side.
    Returns how many boxes changed."""
    nx, ny, nz = material.shape
    is_a, is_b = material == a, material == b
    has_b, has_a = is_b.any(axis=1), is_a.any(axis=1)
    si_top = np.where(has_b, ye[np.argmax(is_b, axis=1)], np.nan)
    # lowest poly face above the silicon of the column
    low_a = np.full((nx, nz), np.nan)
    for i in range(nx):
        for k in range(nz):
            if has_a[i, k] and has_b[i, k]:
                ja = np.nonzero(is_a[i, :, k] & (ye[1:] <= si_top[i, k] + 1e-12))[0]
                if len(ja):
                    low_a[i, k] = ye[ja[-1] + 1]
    tox = si_top - low_a                     # nan where the column has no gate stack
    ylow = ye[1:]                            # lower face of each box (y grows downward)
    change = np.zeros(material.shape, bool)
    for i in range(nx):
        for k in range(nz):
            if not has_a[i, k] or np.isnan(tox[i, k]):
                continue
            for di in (-1, 0, 1):
                for dk in (-1, 0, 1):
                    n, m = i + di, k + dk
                    if not (0 <= n < nx and 0 <= m < nz) or not has_b[n, m]:
                        continue
                    t = tox[i, k] if np.isnan(tox[n, m]) else min(tox[i, k], tox[n, m])
                    change[i, :, k] |= is_a[i, :, k] & (ylow > si_top[n, m] - t + 1e-9) \
                        & (ylow <= si_top[i, k] + 1e-12)
    material[change] = filler
    return int(change.sum())


def _not_wrapped(shape, ax, sh):
    m = np.ones(shape, bool)
    idx = [slice(None)] * 3
    idx[ax] = 0 if sh == 1 else -1
    m[tuple(idx)] = False
    return m


def _region_nodes(material, m):
    box = material == m
    nx, ny, nz = box.shape
    nodes = np.zeros((nx + 1, ny + 1, nz + 1), bool)
    for di in (0, 1):
        for dj in (0, 1):
            for dk in (0, 1):
                nodes[di:di + nx, dj:dj + ny, dk:dk + nz] |= box
    return nodes


def _fill_nearest_y(arr, ok):
    nx1, ny1, nz1 = arr.shape
    for i in range(nx1):
        for k in range(nz1):
            o = ok[i, :, k]
            if o.all() or not o.any():
                continue
            idx = np.nonzero(o)[0]
            near = idx[np.clip(np.searchsorted(idx, np.arange(ny1)), 0, len(idx) - 1)]
            prev = idx[np.clip(np.searchsorted(idx, np.arange(ny1)) - 1, 0, len(idx) - 1)]
            pick = np.where(np.abs(near - np.arange(ny1)) <= np.abs(prev - np.arange(ny1)), near, prev)
            arr[i, ~o, k] = arr[i, pick[~o], k]


def _contacts(dev: DeviceMesh, contacts_cols, poly_top, spec):
    mat = dev.material
    nx, ny, nz = mat.shape
    filled = mat != ""
    # topmost box of every column
    top_j = np.argmax(filled, axis=1)
    has = filled.any(axis=1)
    for name, cols in contacts_cols.items():
        faces = []
        for i, k in zip(*np.nonzero(cols & has)):
            j = top_j[i, k]
            if mat[i, j, k] in SEMI:
                faces.append((i, j, k, "top"))
        if faces:
            dev.contacts[name] = faces
        else:
            dev.notes.append(f"contact {name}: no semiconductor surface under its opening")
    # body: bottom silicon boxes
    faces = [(i, ny - 1, k, "bottom") for i in range(nx) for k in range(nz) if mat[i, ny - 1, k] == "silicon"]
    dev.contacts[spec.body] = faces


# ------------------------------------------------------------------------ write
def write_tif3d(dev: DeviceMesh, path):
    """TIF3D V1.1 with prisms (Genius PRISM6 + PRISM6_FVM); coordinates in um, y down."""
    mat = dev.material
    nx, ny, nz = mat.shape
    regions = [m for m in ("silicon", "oxide", "nitride", "poly") if np.any(mat == m)]
    reg_of = {m: r for r, m in enumerate(regions)}
    used = np.zeros((nx + 1, ny + 1, nz + 1), bool)
    for m in regions:
        used |= _region_nodes(mat, m)
    nid = -np.ones(used.shape, np.int64)
    nid[used] = np.arange(int(used.sum()))
    I, J, K = np.nonzero(used)
    lines = ["h TIF3D V1.1"]
    lines += [f"c {n} {dev.xe[i]:.9g} {dev.ye[j]:.9g} {dev.ze[k]:.9g}"
              for n, i, j, k in zip(nid[used], I, J, K)]
    for r, m in enumerate(regions):
        lines.append(f"r {r} {TIF_MATERIAL[m]} {m}")
    names = list(dev.contacts)
    for b, name in enumerate(names):
        lines.append(f"i {b} {name} {b}")
    q = 0
    for b, name in enumerate(names):
        for i, j, k, side in dev.contacts[name]:
            jj = j if side == "top" else j + 1
            a0, a1 = nid[i, jj, k], nid[i + 1, jj, k]
            b0, b1 = nid[i, jj, k + 1], nid[i + 1, jj, k + 1]
            lines.append(f"q {q} {a0} {a1} {b1} {b0} {b}")
            q += 1
    # prisms: box (x0,x1)x(y0,y1) -> triangles (a,b,c), (a,c,d) with a=(x0,y0) b=(x1,y0)
    # c=(x1,y1) d=(x0,y1), counter-clockwise in (x, y) with y down = clockwise on paper:
    # keep the orientation of workbench.extrude_3d (positive signed area in x-y)
    p = 0
    Ib, Jb, Kb = np.nonzero(mat != "")
    for i, j, k in zip(Ib, Jb, Kb):
        r = reg_of[mat[i, j, k]]
        a = (i, j); b = (i + 1, j); c = (i + 1, j + 1); d = (i, j + 1)
        for tri in ((a, b, c), (a, c, d)):
            (x0, y0), (x1, y1), (x2, y2) = [(dev.xe[u], dev.ye[v]) for u, v in tri]
            area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
            if area < 0:
                tri = (tri[0], tri[2], tri[1])
            n0 = [nid[u, v, k] for u, v in tri]
            n1 = [nid[u, v, k + 1] for u, v in tri]
            lines.append(f"p {p} {r} {n0[0]} {n0[1]} {n0[2]} {n1[0]} {n1[1]} {n1[2]}")
            p += 1
    lines.append("s 2 Donor Acceptor")
    lines.append("u 2 cm^-3 cm^-3")
    for m in regions:
        if m not in dev.donor:
            continue
        rn = _region_nodes(mat, m)
        for i, j, k in zip(*np.nonzero(rn)):
            lines.append(f"n {nid[i, j, k]} {reg_of[m]} {dev.donor[m][i, j, k]:.6e} "
                         f"{dev.acceptor[m][i, j, k]:.6e}")
    Path(path).write_text("\n".join(lines) + "\n")
    return {"nodes": int(used.sum()), "prisms": p, "contact_faces": q, "regions": regions}


def write_genius_deck(path, tif_name, regions, contacts, *, contact_res=0.0, qf=1e10,
                      mobility="IALM", vandort=True, vds=0.05, vg_stop=3.3, vg_step=0.1,
                      gate="gate", drain="drain", out_prefix="idvg"):
    """Linear-region transfer curve deck. contact_res: ohm per source/drain contact."""
    semis = [r for r in regions if r in SEMI]
    ins = [r for r in regions if r not in SEMI]
    lines = ["# @env GENIUS_VANDORT=1"] if vandort else []
    lines += ["GLOBAL TExternal=300 DopingScale=1e18", "", f'IMPORT TIF3DFile="{tif_name}"', ""]
    for c in contacts:
        res = contact_res if c not in (gate, "body") else 0.0
        lines.append(f"BOUNDARY Type=OhmicContact ID={c} Res={res:g} Cap=0 Ind=0")
    for s in semis:
        for i in ins:
            lines.append(f"BOUNDARY Type=InsulatorInterface ID={'_to_'.join(sorted((s, i)))} QF={qf:g}")
    if "silicon" in semis and mobility:
        lines.append(f"PMI Region=silicon Type=Mobility Model={mobility}")
    # ESurface=false: Genius' surface-field treatment takes the normal of the first
    # insulator side of an interface element; on the column staircase the step walls give
    # sideways normals, the vertical field then counts as a driving field and velocity
    # saturation cuts the mobility (a 2 nm step slice: 3.5x less current). The edge-based
    # split (field along / across each edge) needs no normals; on a flat channel slice it
    # matches the 2D ESurface result within 2-6 %.
    for s in semis:
        lines.append(f"MODEL Region={s} Fermi=false ESurface=false")
    lines += ["", "METHOD Type=DDML1 NS=Basic LS=GMRES PC=ASMILU2 MaxIteration=80 Damping=Potential "
              "elec.continuity.tol=1e-15 hole.continuity.tol=1e-15",
              "SOLVE Type=EQUILIBRIUM",
              f"SOLVE Type=DCSWEEP VScan={drain} VStart=0 VStep={vds:g} VStop={vds:g} out.prefix=prebias",
              f"SOLVE Type=DCSWEEP VScan={gate} VStart=0 VStep={vg_step:g} VStop={vg_stop:g} out.prefix={out_prefix}",
              f"EXPORT VTKFile={Path(tif_name).stem}_final.vtu", "END"]
    Path(path).write_text("\n".join(lines) + "\n")


def main(argv=None):
    from .deck import load_state
    from suprem4.tools import maskdeck
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("state", help="NAME.p3d.npz written by a process3d `structure` card")
    ap.add_argument("deck", help="the process deck (mask definitions)")
    ap.add_argument("devices")
    ap.add_argument("device")
    ap.add_argument("--out", required=True)
    ap.add_argument("--crop-x", type=float, nargs=2)
    ap.add_argument("--crop-z", type=float, nargs=2)
    ap.add_argument("--depth", type=float, default=2.5)
    ap.add_argument("--contact-res", type=float, default=0.0, help="ohm per S/D contact")
    a = ap.parse_args(argv)
    layers = maskdeck.parse_layers(Path(a.deck).read_text())
    layout = mk.load_layout3d(a.devices, a.device, {n: l.gds for n, l in layers.items()})
    state = load_state(a.state)
    spec = DeviceSpec(depth=a.depth, crop_x=tuple(a.crop_x) if a.crop_x else None,
                      crop_z=tuple(a.crop_z) if a.crop_z else None)
    dev = build(state, layout, spec)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    info = write_tif3d(dev, out / "device.tif3d")
    write_genius_deck(out / "device.inp", "device.tif3d", info["regions"], list(dev.contacts),
                      contact_res=a.contact_res)
    print(f"device mesh: {len(dev.xe)-1} x {len(dev.ye)-1} x {len(dev.ze)-1} boxes, "
          f"{info['nodes']} nodes, {info['prisms']} prisms, regions {info['regions']}, "
          f"contacts " + ", ".join(f"{k} ({len(v)} faces)" for k, v in dev.contacts.items()))
    for n in dev.notes:
        print("  note:", n)


if __name__ == "__main__":
    main()
