"""Device mesh of a process3d structure for Genius (module 4).

The open Genius tree has 3D PRISM6 finite volumes but no hexahedra, so the structure is
meshed on a structured grid (the process columns in x and z, y levels) and each box is
split into two triangular prisms (triangles in x-y, extruded along z). On flat levels
the triangles are right triangles (zero coupling across the hypotenuse, positive on the
legs: the finite-volume system of the box grid); where the levels slope with the silicon
surface the prisms are skewed by that slope.

Geometry: the mesh levels follow the silicon surface (DeviceSpec.follow). Each column's
stack is placed in a level frame u where its silicon top sits at the reference surface
y_ref; physical y = u + s * w(u) with s the column's surface offset, rigid within
`follow_band` of the surface and blended back to flat over `follow_blend`. A node takes
the mean offset of its columns, so the Si/SiO2 interface (and the gate oxide on it) is a
continuous sloped surface, not a staircase: no step walls, no sharp silicon corners, true
column oxide thicknesses. Every box takes the material of its column at the box centre in
that frame (interfaces other than the silicon surface, such as the poly sidewall or the
field-oxide top, stay staircases at the line resolution); follow=False gives the plain
tensor staircase. Dielectric above the poly and over source/drain contact openings is
removed (the electrodes sit there).
Doping: every node takes, per region, the mean over its (up to four) columns that have
that region next to the node of the column profile at the node's level, in the column's
own frame (log-linear between cell centres), chemical
concentrations (the solid-solubility clamp of SUPREM's `active` is inactive at these
levels and is applied when given a temperature).

Contacts come from the layout labels: a label on the CONTACT mask names the contact
opening under it; a label on another mask (the gate label on POLY) names the contact
openings that lie on that mask's polygon. `body` is the bottom of the silicon.
Metal gates (METALS): the metal under a label becomes one Genius electrode region of that
name, so the gate acts on every dielectric face it touches (fin top and side walls, spacer
side walls). Only the metal next to a dielectric is meshed.

Fins and other vertical walls: follow=False (the levels are flat; the walls are column
edges, so fin, films and gate keep their exact shape), with field_depth= to keep the fine
levels down to a fixed depth instead of the deepest trench floor.
"""
from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import masks as mk
from .stack import like
from .tif3d import STRESS, solution_header

DONORS = ("phosphorus", "arsenic", "antimony")
ACCEPTORS = ("boron",)
TIF_MATERIAL = {"silicon": "Si", "oxide": "SiO2", "poly": "PolySi", "nitride": "Si3N4",
                "hfo2": "HfO2"}
SEMI = ("silicon", "poly")
REGION_ORDER = ("silicon", "oxide", "nitride", "hfo2", "poly")
METALS = ("tungsten",)            # kept in the device mesh as electrode regions (metal gates)
REMOVABLE = ("oxide", "nitride", "photoresist", "titanium", "oxynitride")


@dataclass
class DeviceSpec:
    depth: float = 2.5               # silicon kept below the highest active Si surface (um): include raised S/D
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
    follow: bool = True              # mesh levels follow the silicon surface (no staircase)
    follow_band: float = 0.05        # rigid shift within this distance of the surface (um)
    follow_blend: float = 0.3        # then blended back to flat over at least this (um)
    top_cap: float | None = None     # remove everything higher than this above the active Si
                                     # surface (um); the cut poly top is the gate electrode.
                                     # None keeps the full stack
    field_depth: float | None = None  # h_field spacing down to this depth below the active Si
                                     # surface (um); None: to the deepest silicon surface + 0.05
    half_z: bool = False             # keep the lower half of the z window (a symmetry plane
                                     # at its centre); terminal currents are then half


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
    electrodes: tuple = ()           # materials of `material` that are metal electrode regions
    yn: np.ndarray | None = None     # (nx+1, ny+1, nz+1) node y when the levels follow the
                                     # silicon surface; None = flat levels ye
    stress: dict = field(default_factory=dict)   # region material -> {STRESS name: node values, Pa}
    channel: int | None = None       # crystal direction of x (110 or 100) if there is stress

    def node_y(self):
        if self.yn is not None:
            return self.yn
        return np.broadcast_to(self.ye[None, :, None],
                               (len(self.xe), len(self.ye), len(self.ze)))


# ------------------------------------------------------------- surface following
class _Follow:
    """Vertical map from the level frame u to physical y in one column:
    y = u + s * w(u), with s the column's silicon-top offset from the reference surface
    y_ref and w = 1 within `band` of y_ref, falling linearly to 0 over `blend`. Every
    column's silicon surface is then the level u = y_ref; neighbouring node columns take
    the mean offset of their columns, so the surface is continuous (sloped, no walls)."""

    def __init__(self, y_ref, band, blend):
        self.y_ref, self.band, self.blend = y_ref, band, blend

    def w(self, u):
        d = np.abs(np.asarray(u, float) - self.y_ref)
        return np.clip(1.0 - (d - self.band) / self.blend, 0.0, 1.0)

    def fwd(self, u, s):
        return u + s * self.w(u)

    def inv(self, y, s):
        """u with fwd(u, s) = y (a contraction: |s| / blend < 1)."""
        y = np.asarray(y, float)
        u = y - s
        for _ in range(200):
            u_new = y - s * self.w(u)
            if np.max(np.abs(u_new - u)) < 1e-12:
                return u_new
            u = u_new
        return u


# --------------------------------------------------------------------- columns
def _columns(state):
    """Per column (ix, iz): list of (y0, y1, material) layers, top first, and the cell
    profiles (yc, fields) of every material run."""
    xe, ze = state["xe"], state["ze"]
    nz = len(ze) - 1
    T = state["layer_T"]                              # (nl, nx, nz)
    mats = [like(m) for m in state["layer_material"]]   # SiGe and Si:C are silicon here, TEOS oxide
    y_if = state["y_bottom"] - np.concatenate([np.zeros((1,) + T.shape[1:]), np.cumsum(T, axis=0)])
    return xe, ze, nz, T, mats, y_if


def _y_lines(T, mats, y_if, spec: DeviceSpec, active, keep_top, extra=()):
    nl = len(mats)
    is_si = np.array([m == "silicon" for m in mats])
    # silicon surface per column: top of the topmost silicon layer present
    si_top = np.full(T.shape[1:], np.nan)
    for k in range(nl):
        if is_si[k]:
            si_top = np.where(T[k] > 1e-9, y_if[k + 1], si_top)
    act_top = np.where(active, si_top, np.nan)
    if not np.isfinite(act_top).any():
        act_top = si_top                         # no ACTIVE in the window: all silicon
    y_si_act = float(np.nanmin(act_top))
    y_si_max = float(np.nanmax(si_top))
    # never below the wafer bottom (else no bottom silicon faces: no body contact)
    y_bot = min(y_si_act + spec.depth, float(np.min(y_if[0])))
    y_top = float(np.min(keep_top))

    anchors = []
    # every interface of the active columns (gate stack, S/D surface), finely resolved
    # k = 0 is the wafer bottom, not an interface: anchoring it at h_surface undid the bulk
    # spacing at the body contact (audit M0.1)
    for k in range(1, nl + 1):
        real = np.zeros(T.shape[1:], bool)
        if k < nl:
            real |= T[k] > 1e-9
        if k > 0:
            real |= T[k - 1] > 1e-9
        # flat levels: the fields' heights (a recessed oxide beside a fin, its films) count too
        ys = y_if[k][(active & real) if spec.follow else real]
        # only heights shared by many active columns (the flat gate stack, the S/D
        # surface); the beak and spacer slopes are followed by the h_field spacing
        vals, counts = np.unique(np.round(ys, 4), return_counts=True)
        need = max(3, int(0.05 * max(int(active.sum()), 1)))
        for y in vals[counts >= need]:
            if y_top - 1e-9 <= y <= y_bot:
                anchors.append((float(y), spec.h_surface))
    anchors += [(float(y), spec.h_surface) for y in extra]
    from .grid import graded_lines
    # field / spacer height range: bounded spacing so the staircase follows the shapes
    y_fine = y_si_max + 0.05 if spec.field_depth is None else y_si_act + spec.field_depth
    cap_field = (lambda y: spec.h_field if y < y_fine else spec.h_bulk)
    # the bottom (body contact, uniform substrate) needs no refinement: bulk spacing there
    lines = graded_lines(y_top, y_bot, anchors, spac=spec.h_bulk, ratio=spec.ratio,
                         end_spac=spec.h_field, end_spac_hi=spec.h_bulk, cap=cap_field)
    # merge near-duplicates (keep anchors)
    keep = [lines[0]]
    anc = np.array(sorted(a for a, _ in anchors)) if anchors else np.zeros(0)
    for y in lines[1:]:
        if y - keep[-1] < spec.min_y_gap:
            # an anchor or the bottom line (body contact) replaces the line before it
            if (y == lines[-1] or (anc.size and np.min(np.abs(anc - y)) < 1e-7)) and len(keep) > 1:
                keep[-1] = y
            continue
        keep.append(y)
    return np.array(keep), y_si_act


def _profiles(state, names=DONORS + ACCEPTORS):
    """Per column: dict material -> (y, y top, y bottom, {species: values}) of its cells (top first). Where
    the material is interrupted (a sheet above a sheet, epi over an oxide) each side keeps its own values up to
    the middle of the gap: nothing is interpolated from one body to the other."""
    y0, y1, layer = state["y0"], state["y1"], state["layer"]
    mats = np.array([like(m) for m in state["layer_material"]], dtype=object)[layer]
    start = state["start"]
    fields = state["fields"]
    species = [s for s in fields if s in names]
    out = []
    for c in range(len(start) - 1):
        a, b = start[c], start[c + 1]
        d = {}
        for m in SEMI:
            sel = np.nonzero(mats[a:b] == m)[0] + a
            if sel.size:
                yc, take = 0.5 * (y0[sel] + y1[sel]), np.arange(sel.size)
                o = np.argsort(yc)
                g = np.nonzero(y0[sel[o[1:]]] - y1[sel[o[:-1]]] > 1e-7)[0]
                if g.size:
                    mid = 0.5 * (y1[sel[o[g]]] + y0[sel[o[g + 1]]])
                    yc = np.concatenate([yc, mid - 2e-8, mid + 2e-8])
                    take = np.concatenate([take, o[g], o[g + 1]])
                d[m] = (yc, y0[sel].min(), y1[sel].max(), {s: fields[s][sel][take] for s in species})
        out.append(d)
    return out, species


def _sample(prof, y, ext, log=True):
    """Column profile (yc, ytop, ybot, values) at depths y: log-linear (or linear) between
    cell centres, clamped beyond; NaN farther than `ext` outside the material."""
    yc, ytop, ybot, vals = prof
    order = np.argsort(yc)
    yc = yc[order]
    ok = (y >= ytop - ext) & (y <= ybot + ext)
    res = {}
    for s, v in vals.items():
        if not log:
            res[s] = np.where(ok, np.interp(y, yc, v[order]), np.nan)
            continue
        lv = np.log(np.maximum(v[order], 1.0))
        r = np.exp(np.interp(y, yc, lv))
        r[r <= 1.0 + 1e-12] = 0.0
        r[~ok] = np.nan
        res[s] = r
    return res


def _check_mirror(state, T, xc, zc_all, nz_all, ix_sel, iz_low, z_sym, tol_dex=0.1, tol_t=0.002):
    """A half device is valid only if the structure is mirror symmetric about z_sym:
    compare every kept column with its mirror image (linear in z between the two nearest
    columns) for the layer thicknesses and the silicon surface donor and acceptor
    concentrations, each on its own (log, top three cells: an n column and its p mirror of
    the same magnitude differ, audit MF3). Tilted implants, for one, break the symmetry.
    Raises ValueError."""
    prof, species = _profiles(state)

    def surf(c):
        p = prof[c].get("silicon")
        if p is None:
            return np.full(2, np.nan)
        yc, _, _, v = p
        o = np.argsort(yc)[:3]
        d = sum((v[s][o] for s in species if s in DONORS), np.zeros(len(o)))
        a = sum((v[s][o] for s in species if s in ACCEPTORS), np.zeros(len(o)))
        return np.log10(np.array([np.mean(d), np.mean(a)]) + 1e13)      # below that: rounding, no doping

    worst_d, worst_t, where_d, where_t = 0.0, 0.0, None, None
    for k in iz_low:
        zm = 2.0 * z_sym - zc_all[k]
        j = int(np.clip(np.searchsorted(zc_all, zm) - 1, 0, len(zc_all) - 2))
        w = float(np.clip((zm - zc_all[j]) / (zc_all[j + 1] - zc_all[j]), 0.0, 1.0))
        for ii, i in enumerate(ix_sel):
            tm = (1 - w) * T[:, i, j] + w * T[:, i, j + 1]
            dt = float(np.max(np.abs(T[:, i, k] - tm)))
            if dt > worst_t:
                worst_t, where_t = dt, (xc[ii], zc_all[k])
            a, b0, b1 = surf(i * nz_all + k), surf(i * nz_all + j), surf(i * nz_all + j + 1)
            if np.isfinite(a).all() and np.isfinite(b0).all() and np.isfinite(b1).all():
                dd = float(np.max(np.abs(a - ((1 - w) * b0 + w * b1))))
                if dd > worst_d:
                    worst_d, where_d = dd, (xc[ii], zc_all[k])
    if worst_d > tol_dex or worst_t > tol_t:
        raise ValueError(
            f"half_z: the structure is not mirror symmetric about z = {z_sym:.4f} um (surface donor or acceptor doping "
            f"differs by up to {worst_d:.2f} dex at x, z = {where_d}, layer thickness by up to "
            f"{1e3 * worst_t:.1f} nm at {where_t}); mesh the whole device")


def _check_contacts_mirror(layout, spec, xc, ze, z_sym, tol=0.01):
    """A half device needs every contact on both halves, mirror images of each other: a
    contact only on the cut-away half would vanish from the deck (audit MF4). Compares,
    per x row, the contact's width on each side of z_sym. Raises ValueError."""
    zc = 0.5 * (ze[1:] + ze[:-1])
    dz = np.diff(ze)
    low = zc < z_sym
    for name, cols in _contact_columns(layout, spec, xc, zc).items():
        wl = (cols[:, low] * dz[low]).sum(1)
        wu = (cols[:, ~low] * dz[~low]).sum(1)
        if not wl.any():
            raise ValueError(f"half_z: contact {name} lies only on the cut-away half (z > {z_sym:.4f} um); "
                             "mesh the whole device")
        bad = np.abs(wl - wu) > tol * np.maximum(np.maximum(wl, wu), 1e-12)
        if bad.any():
            i = int(np.argmax(np.abs(wl - wu)))
            raise ValueError(f"half_z: contact {name} is not mirror symmetric about z = {z_sym:.4f} um "
                             f"(at x = {xc[i]:.4f} um: {wl[i]:.4f} um below, {wu[i]:.4f} um above); "
                             "mesh the whole device")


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
    z_sym = None
    if spec.half_z:
        # the window's centre must be a column edge: the cut is the symmetry plane (audit MF2)
        if len(iz_sel) < 2:
            raise ValueError("half_z: the z window has fewer than two columns; mesh the whole device")
        z0, z1 = ze_all[iz_sel[0]], ze_all[iz_sel[-1] + 1]
        zmid = 0.5 * (z0 + z1)
        k = int(np.argmin(np.abs(ze_all - zmid)))
        z_sym = float(ze_all[k])
        if abs(z_sym - zmid) > 1e-6 * max(1.0, z1 - z0):
            raise ValueError(f"half_z: the window centre z = {zmid:.6f} um is not a column edge (nearest "
                             f"{z_sym:.6f} um); mesh the whole device or crop z symmetrically")
        _check_mirror(state, T, xc_all[ix_sel], zc_all, nz_all, ix_sel, iz_sel[iz_sel < k], z_sym)
        _check_contacts_mirror(layout, spec, xc_all[ix_sel], ze_all[iz_sel[0]: iz_sel[-1] + 2], z_sym)
        iz_sel = iz_sel[iz_sel < k]
    xe = xe_all[ix_sel[0]: ix_sel[-1] + 2]
    ze = ze_all[iz_sel[0]: iz_sel[-1] + 2]
    sub = np.ix_(ix_sel, iz_sel)
    xc, zc = 0.5 * (xe[1:] + xe[:-1]), 0.5 * (ze[1:] + ze[:-1])
    nx, nz = len(xc), len(zc)

    active = mk.coverage(layout.polygons.get(spec.active_mask, []), xc, zc)
    owner_cols = {}
    contacts_cols = _contact_columns(layout, spec, xc, zc, owners_out=owner_cols)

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
    metal = np.zeros((nx, nz), bool)
    for k in range(nl):
        metal |= (mats[k] in METALS) & (Tl[k] > 1e-9)
    for name, cols in contacts_cols.items():
        # a label on a metal gate names the metal itself: nothing is opened down to the silicon
        opened |= cols & ~metal if name in owner_cols else cols
    keep_top = np.where(opened, np.take_along_axis(yi, (top_semi + 1)[None], 0)[0],
                        yi[-1])
    # silicon surface per column and the surface-following map (level frame u)
    si_top = np.full((nx, nz), np.nan)
    for k in range(nl):
        if mats[k] == "silicon":
            si_top = np.where(Tl[k] > 1e-9, yi[k + 1], si_top)
    follow = None
    s_col = np.zeros((nx, nz))
    if spec.follow and np.isfinite(si_top).all():
        vals, counts = np.unique(np.round(si_top[active] if active.any() else si_top, 4),
                                 return_counts=True)
        y_ref = float(vals[np.argmax(counts)])            # the flat channel / S-D surface
        s_col = si_top - y_ref
        follow = _Follow(y_ref, spec.follow_band,
                         max(spec.follow_blend, 2.5 * float(np.max(np.abs(s_col)))))
        yi = follow.inv(yi, s_col[None])
        keep_top = follow.inv(keep_top, s_col)
        # snap the surface onto y_ref exactly: the top of the topmost silicon layer only
        # (an SOI substrate under its buried oxide keeps its own height)
        top_si = np.full((nx, nz), -1)
        for k in range(nl):
            if mats[k] == "silicon":
                top_si = np.where(Tl[k] > 1e-9, k, top_si)
        for k in range(nl):
            if mats[k] == "silicon":
                yi[k + 1] = np.where((Tl[k] > 1e-9) & (top_si == k), y_ref, yi[k + 1])
    y_cap = None
    if spec.top_cap is not None:
        if not spec.top_cap > 0:
            # at or below the silicon surface the gate contact would sit on the channel (MF5)
            raise ValueError(f"top_cap must be > 0 um above the silicon surface, not {spec.top_cap}")
        if follow:
            si_ref = follow.y_ref
        else:
            act = np.where(active, si_top, np.nan)
            # no active area in the window: the highest silicon surface (MF6)
            si_ref = float(np.nanmin(act)) if np.isfinite(act).any() else float(np.nanmin(si_top))
        if not np.isfinite(si_ref):
            raise ValueError("top_cap: no silicon surface in the window")
        y_cap = si_ref - spec.top_cap
        keep_top = np.maximum(keep_top, y_cap)
    ye, y_si_act = _y_lines(Tl, mats, yi, spec, active, keep_top,
                            extra=(follow.y_ref,) if follow else ())
    ym = 0.5 * (ye[1:] + ye[:-1])
    ny = len(ym)

    # box materials
    material = np.full((nx, ny, nz), "", dtype=object)
    for k in range(nl):
        inside = (ym[None, :, None] <= yi[k][:, None, :]) & (ym[None, :, None] > yi[k + 1][:, None, :])
        material[inside & (Tl[k][:, None, :] > 1e-9)] = mats[k]
    removed = (ym[None, :, None] < keep_top[:, None, :]) & opened[:, None, :]
    material[removed] = ""
    if y_cap is not None:
        material[:, ym < y_cap, :] = ""
        had_poly = any(m == "poly" and bool((Tl[k] > 1e-9).any()) for k, m in enumerate(mats))
        if had_poly and not np.any(material == "poly") and not np.isin(material, METALS).any():
            raise ValueError(f"top_cap {spec.top_cap:g} um removes all the poly (it lies higher than the "
                             "cut, e.g. top_cap not above the gate oxide); raise top_cap")
    notes = []
    electrodes = _metal_electrodes(material, owner_cols, notes)
    for m in np.unique(material):
        if m and m not in TIF_MATERIAL and m not in electrodes:
            material[material == m] = ""        # resist / metals left over: not in the device
    if y_cap is not None:
        notes.append(f"stack cut {spec.top_cap:g} um above the active silicon surface")
    if z_sym is not None:
        notes.append(f"half device: symmetry plane z = {z_sym:.4f} um; terminal currents are "
                     "half the full device's (contact resistances doubled in the deck)")

    n_fix = _separate(material, "poly", "silicon", "oxide")
    if n_fix:
        notes.append(f"{n_fix} poly boxes touching silicon made oxide (gate oxide thinner than the y lines)")
    for m in electrodes:
        n_fix = _separate(material, m, "silicon", "oxide")
        if n_fix:
            notes.append(f"{n_fix} {m} metal boxes touching silicon made oxide (gate dielectric thinner "
                         "than the mesh lines)")
    n_clr = _gate_clearance(material, ye, "poly", "silicon", "oxide")
    if n_clr:
        notes.append(f"{n_clr} poly boxes closer to a neighbour column's silicon than the gate "
                     "oxide made oxide (staircase steps)")

    # doping at nodes
    profiles, species = _profiles(state)
    nza = len(zc_all)
    ext = 0.5 * max(np.max(np.diff(ye)), 0.01)
    donor, acceptor, stress = {}, {}, {}
    stresses, strained = _profiles(state, STRESS)
    for m in SEMI:
        if not np.any(material == m):
            continue
        acc_s = {s: np.zeros((nx + 1, ny + 1, nz + 1)) for s in strained}
        acc_d = np.zeros((nx + 1, ny + 1, nz + 1))
        acc_a = np.zeros_like(acc_d)
        cnt = np.zeros_like(acc_d)
        for i in range(nx):
            for j in range(nz):
                c = ix_sel[i] * nza + iz_sel[j]
                prof = profiles[c].get(m)
                if prof is None:
                    continue
                yq = follow.fwd(ye, s_col[i, j]) if follow else ye
                v = _sample(prof, yq, ext)
                d = sum((v[s] for s in species if s in DONORS), np.zeros(len(ye)))
                a = sum((v[s] for s in species if s in ACCEPTORS), np.zeros(len(ye)))
                # outside the material: NaN in any species (acceptor-only columns too)
                okv = ~(np.isnan(d) | np.isnan(a)) if species else np.ones(len(ye), bool)
                # a column speaks only for the nodes of its own region-m boxes: where the
                # silicon surface steps, a neighbour column has no silicon at that height,
                # and its profile extrapolated there (lightly doped beak silicon 34 nm lower)
                # diluted the channel edge to half its boron (a low-Vt edge strip)
                own = material[i, :, j] == m
                adj = np.zeros(len(ye), bool)
                adj[:-1] |= own
                adj[1:] |= own
                okv &= adj
                d, a = np.nan_to_num(d), np.nan_to_num(a)
                t = _sample(stresses[c][m], yq, ext, log=False) if strained else {}
                for di in (0, 1):
                    for dj in (0, 1):
                        acc_d[i + di, okv, j + dj] += d[okv]
                        acc_a[i + di, okv, j + dj] += a[okv]
                        cnt[i + di, okv, j + dj] += 1
                        for s, v in t.items():
                            acc_s[s][i + di, okv, j + dj] += v[okv]
        donor[m] = acc_d / np.maximum(cnt, 1)
        acceptor[m] = acc_a / np.maximum(cnt, 1)
        if strained:
            stress[m] = {s: v / np.maximum(cnt, 1) for s, v in acc_s.items()}
        # nodes of region m no column reached (staircase corners): nearest in y
        used = _region_nodes(material, m)
        miss = used & (cnt == 0)
        if miss.any():
            for arr in (donor[m], acceptor[m], *stress.get(m, {}).values()):
                _fill_nearest_y(arr, cnt > 0, ye)
            notes.append(f"{int(miss.sum())} {m} nodes took the nearest sampled depth")

    yn = None
    if follow is not None:
        # node offset: mean of the (up to four) columns around the node column
        acc = np.zeros((nx + 1, nz + 1))
        cnt = np.zeros((nx + 1, nz + 1))
        for di in (0, 1):
            for dk in (0, 1):
                acc[di:di + nx, dk:dk + nz] += s_col
                cnt[di:di + nx, dk:dk + nz] += 1
        s_node = acc / cnt
        yn = ye[None, :, None] + s_node[:, None, :] * follow.w(ye)[None, :, None]
        if np.any(np.diff(yn, axis=1) <= 0):
            raise RuntimeError("surface-following levels cross (blend too short)")
        notes.append(f"levels follow the silicon surface (y_ref {follow.y_ref:.4f} um, offsets "
                     f"{s_col.min():+.3f}..{s_col.max():+.3f} um, blend {follow.blend:.2f} um)")
        # Genius PRISM6_FVM (2026-12-16) splits the end triangle projected across the
        # side edges, so volumes are exact on tilted levels; the tilted end faces are not
        # orthogonal to their edges, which leaves an O(sin theta) error in the conduction
        # tensor (fields normal to the surface: cos^2 theta)
        slope = 0.0
        if nx > 1:
            slope = max(slope, float(np.max(np.abs(np.diff(yn, axis=0)) / np.diff(xe)[:, None, None])))
        if nz > 1:
            slope = max(slope, float(np.max(np.abs(np.diff(yn, axis=2)) / np.diff(ze)[None, None, :])))
        theta = math.degrees(math.atan(slope))
        if theta > 15.0:
            notes.append(f"levels tilt up to {theta:.0f} deg: prism conduction there is off by "
                         f"up to {100 * (1 - math.cos(math.radians(theta)) ** 2):.0f} % "
                         "(non-orthogonal tilted faces; --elements kuhn avoids it)")
    dev = DeviceMesh(xe, ye, ze, material, donor, acceptor, notes=notes, yn=yn, electrodes=electrodes,
                     stress=stress, channel=state.get("run", {}).get("channel") if stress else None)
    _contacts(dev, {k: v for k, v in contacts_cols.items() if k not in electrodes}, spec, owner_cols)
    _check_body(dev, state, spec)
    return dev


def _contact_columns(layout, spec, xc, zc, owners_out=None):
    """contact name -> (nx, nz) columns under it, from the layout labels. owners_out (a dict)
    receives, for contacts labelled on a conductor mask, that conductor's own columns."""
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
        if not hits and mask == spec.contact_mask:
            continue
        claimed.update(hits)
        cols = mk.coverage([openings[i] for i in hits], xc, zc)
        if owners_out is not None and mask != spec.contact_mask:
            own = mk.coverage(owners, xc, zc)
            if own.any():
                owners_out[name] = own
        if not cols.any() and mask != spec.contact_mask:
            # no opening on it in the window (the opening lies outside a cropped device, a
            # slice of the channel): contact the labelled conductor itself on its exposed
            # top inside the crop
            cols = mk.coverage(owners, xc, zc)
        if cols.any():
            out[name] = cols
    return out


def _metal_electrodes(material, owners, notes):
    """Rename the metal boxes under each labelled conductor to the label (an electrode region) and
    keep only the metal that shares a face with a dielectric or semiconductor box; metal without a
    label is removed. Changes `material`; returns the electrode names."""
    metal = np.isin(material, METALS)
    if not metal.any():
        return ()
    solid = (material != "") & ~metal
    beside = np.zeros(material.shape, bool)
    for ax in range(3):
        a, b = np.moveaxis(solid, ax, 0), np.moveaxis(beside, ax, 0)
        b[1:] |= a[:-1]
        b[:-1] |= a[1:]
    names = []
    kept = np.zeros(material.shape, bool)
    for name, cols in owners.items():
        own = metal & beside & cols[:, None, :] & ~kept
        if own.any():
            if name in TIF_MATERIAL:
                raise ValueError(f"the gate label {name!r} is a material name; rename the label")
            material[own] = name
            kept |= own
            names.append(name)
    lost = metal & beside & ~kept
    if lost.any():
        notes.append(f"{int(lost.sum())} metal boxes under no label removed (the metal floats)")
    material[metal & ~kept] = ""
    return tuple(names)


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


def _region_nodes(material, m):
    box = material == m
    nx, ny, nz = box.shape
    nodes = np.zeros((nx + 1, ny + 1, nz + 1), bool)
    for di in (0, 1):
        for dj in (0, 1):
            for dk in (0, 1):
                nodes[di:di + nx, dj:dj + ny, dk:dk + nz] |= box
    return nodes


def _fill_nearest_y(arr, ok, ye=None):
    """Nodes without a sample take the value of the nearest sampled node of their node
    column, nearest by depth (ye; the y lines are graded, so not by index)."""
    nx1, ny1, nz1 = arr.shape
    y = np.arange(ny1, dtype=float) if ye is None else np.asarray(ye, float)
    for i in range(nx1):
        for k in range(nz1):
            o = ok[i, :, k]
            if o.all() or not o.any():
                continue
            idx = np.nonzero(o)[0]
            pos = np.searchsorted(idx, np.arange(ny1))
            near = idx[np.clip(pos, 0, len(idx) - 1)]
            prev = idx[np.clip(pos - 1, 0, len(idx) - 1)]
            pick = np.where(np.abs(y[near] - y) <= np.abs(y[prev] - y), near, prev)
            arr[i, ~o, k] = arr[i, pick[~o], k]


def _contacts(dev: DeviceMesh, contacts_cols, spec, owner_cols=None):
    """Contact faces: the top of the topmost box of each opening column, if semiconductor. An
    opening with no semiconductor left under it (a gate pad over thick field oxide cut away by
    top_cap) contacts its labelled conductor where that is exposed instead (audit MF5)."""
    owner_cols = owner_cols or {}
    mat = dev.material
    nx, ny, nz = mat.shape
    filled = mat != ""
    # topmost box of every column
    top_j = np.argmax(filled, axis=1)
    has = filled.any(axis=1)
    owned = np.zeros((nx, nz), bool)
    for name, cols in contacts_cols.items():
        faces = []
        # a face belongs to one contact only (Genius keeps the first label of a face):
        # the first contact keeps an overlap, the next one is told
        overlap = cols & has & owned
        if overlap.any():
            dev.notes.append(f"contact {name}: {int(overlap.sum())} columns already belong to "
                             "another contact (left to it)")
        cols = cols & ~owned

        def top_faces(c):
            return [(i, top_j[i, k], k, "top") for i, k in zip(*np.nonzero(c & has))
                    if mat[i, top_j[i, k], k] in SEMI]
        faces = top_faces(cols)
        if not faces and name in owner_cols:
            faces = top_faces(owner_cols[name] & ~owned)
            if faces:
                dev.notes.append(f"contact {name}: no semiconductor under its opening; contacted on "
                                 f"the exposed top of its conductor ({len(faces)} columns)")
        for i, _, k, _ in faces:
            owned[i, k] = True
        if faces:
            dev.contacts[name] = faces
        else:
            dev.notes.append(f"contact {name}: no semiconductor surface under its opening")
    # body: bottom silicon boxes
    faces = [(i, ny - 1, k, "bottom") for i in range(nx) for k in range(nz) if mat[i, ny - 1, k] == "silicon"]
    if faces:
        dev.contacts[spec.body] = faces
    else:
        dev.notes.append(f"contact {spec.body}: no silicon at the bottom of the device")


# ------------------------------------------------------------------------ write
def _check_body(dev, state, spec):
    """Note a mesh that ends inside a source/drain: the body contact would short that junction to the substrate."""
    faces = dev.contacts.get(spec.body, [])
    if not faces or "silicon" not in dev.donor:
        return
    i, k = np.array([(f[0] + a, f[2] + b) for f in faces for a in (0, 1) for b in (0, 1)]).T
    net = np.abs(dev.donor["silicon"][i, -1, k] - dev.acceptor["silicon"][i, -1, k]).max()
    low = np.asarray(state["start"][1:]) - 1          # the lowest cell of every column of the wafer
    f = state["fields"]
    wafer = np.abs(sum(np.asarray(f[s])[low] for s in DONORS if s in f)
                   - sum(np.asarray(f[s])[low] for s in ACCEPTORS if s in f))
    if net > 1e19 and net > 10 * np.max(wafer):
        dev.notes.append(f"WARNING contact {spec.body}: the mesh ends in heavily doped silicon ({net:.1e} cm^-3), such as a "
                         "source/drain, which shorts it to the substrate contact; increase the mesh depth (it counts "
                         "from the top of the active silicon)")


def write_tif3d(dev: DeviceMesh, path, elements="prism"):
    """TIF3D V1.1, coordinates in um, y down. elements: "prism" (two PRISM6 per box) or
    "kuhn" (six TET4 per box sharing the box diagonal 0-7: on a box grid the tets share
    the box circumsphere, so the tet duals are the box method's; a validation path for the
    tet element)."""
    if elements not in ("prism", "kuhn"):
        raise ValueError(f"elements: prism or kuhn, not {elements!r}")
    mat = dev.material
    nx, ny, nz = mat.shape
    regions = [m for m in REGION_ORDER if np.any(mat == m)] + list(dev.electrodes)
    reg_of = {m: r for r, m in enumerate(regions)}
    used = np.zeros((nx + 1, ny + 1, nz + 1), bool)
    for m in regions:
        used |= _region_nodes(mat, m)
    nid = -np.ones(used.shape, np.int64)
    nid[used] = np.arange(int(used.sum()))
    I, J, K = np.nonzero(used)
    Y = dev.node_y()
    lines = ["h TIF3D V1.1"]
    lines += [f"c {n} {dev.xe[i]:.9g} {Y[i, j, k]:.9g} {dev.ze[k]:.9g}"
              for n, i, j, k in zip(nid[used], I, J, K)]
    for r, m in enumerate(regions):
        lines.append(f"r {r} {'Elec' if m in dev.electrodes else TIF_MATERIAL[m]} {m}")
    names = list(dev.contacts)
    for b, name in enumerate(names):
        lines.append(f"i {b} {name} {b}")
    q = 0
    for b, name in enumerate(names):
        for i, j, k, side in dev.contacts[name]:
            jj = j if side == "top" else j + 1
            a0, a1 = nid[i, jj, k], nid[i + 1, jj, k]
            b0, b1 = nid[i, jj, k + 1], nid[i + 1, jj, k + 1]
            if elements == "prism":
                lines.append(f"q {q} {a0} {a1} {b1} {b0} {b}")
            elif side == "top":     # Kuhn diagonal of the y0 face: corners 0-5 = a0-b1
                lines.append(f"f {q} {a0} {a1} {b1} {b}")
                q += 1
                lines.append(f"f {q} {a0} {b0} {b1} {b}")
            else:                   # y1 face: corners 2-7 = a0-b1 as well
                lines.append(f"f {q} {a0} {a1} {b1} {b}")
                q += 1
                lines.append(f"f {q} {a0} {b0} {b1} {b}")
            q += 1
    # prisms: box (x0,x1)x(y0,y1) -> triangles (a,b,c), (a,c,d) with a=(x0,y0) b=(x1,y0)
    # c=(x1,y1) d=(x0,y1), counter-clockwise in (x, y) with y down = clockwise on paper:
    # keep the orientation of workbench.extrude_3d (positive signed area in x-y)
    p = 0
    Ib, Jb, Kb = np.nonzero(mat != "")
    if elements == "kuhn":
        from .tif3d import KUHN
        for i, j, k in zip(Ib, Jb, Kb):
            r = reg_of[mat[i, j, k]]
            corner = [(i + (c & 1), j + ((c >> 1) & 1), k + ((c >> 2) & 1)) for c in range(8)]
            for tet in KUHN:
                ids = [nid[corner[c]] for c in tet]
                P = np.array([(dev.xe[corner[c][0]], Y[corner[c]], dev.ze[corner[c][2]]) for c in tet])
                if np.dot(np.cross(P[1] - P[0], P[2] - P[0]), P[3] - P[0]) < 0:
                    ids[1], ids[2] = ids[2], ids[1]
                lines.append(f"t {p} {r} {ids[0]} {ids[1]} {ids[2]} {ids[3]}")
                p += 1
        Ib = []                                  # no prisms
    for i, j, k in zip(Ib, Jb, Kb):
        r = reg_of[mat[i, j, k]]
        a = (i, j); b = (i + 1, j); c = (i + 1, j + 1); d = (i, j + 1)
        for tri in ((a, b, c), (a, c, d)):
            (x0, y0), (x1, y1), (x2, y2) = [(dev.xe[u], Y[u, v, k]) for u, v in tri]
            area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
            if area < 0:
                tri = (tri[0], tri[2], tri[1])
            n0 = [nid[u, v, k] for u, v in tri]
            n1 = [nid[u, v, k + 1] for u, v in tri]
            lines.append(f"p {p} {r} {n0[0]} {n0[1]} {n0[2]} {n1[0]} {n1[1]} {n1[2]}")
            p += 1
    lines += solution_header(dev.stress)
    for m in regions:
        if m not in dev.donor and m not in SEMI:
            continue
        # every semiconductor region needs node records (Genius asserts on a missing one):
        # an undoped one gets zeros
        rn = _region_nodes(mat, m)
        zero = np.zeros(rn.shape)
        nd, na = dev.donor.get(m, zero), dev.acceptor.get(m, zero)
        more = [dev.stress.get(m, {}).get(s, zero) for s in STRESS] if dev.stress else []
        for i, j, k in zip(*np.nonzero(rn)):
            lines.append(f"n {nid[i, j, k]} {reg_of[m]} {nd[i, j, k]:.6e} {na[i, j, k]:.6e}"
                         + "".join(f" {v[i, j, k]:.6e}" for v in more))
    Path(path).write_text("\n".join(lines) + "\n")
    kind = "tets" if elements == "kuhn" else "prisms"
    return {"nodes": int(used.sum()), kind: p, "elements": p, "element_kind": kind,
            "contact_faces": q, "regions": [m for m in regions if m not in dev.electrodes],
            "electrodes": list(dev.electrodes), "interfaces": interfaces(mat, dev.electrodes)}


def interfaces(material, electrodes=()):
    """Sorted (semiconductor, insulator) region pairs whose boxes share a face."""
    out = set()
    for ax in range(3):
        a = np.moveaxis(material, ax, 0)
        p, q = a[:-1], a[1:]
        diff = (p != q) & (p != "") & (q != "")
        for u, v in set(zip(p[diff].tolist(), q[diff].tolist())):
            for s_, i_ in ((u, v), (v, u)):
                if s_ in SEMI and i_ not in SEMI and i_ not in electrodes:
                    out.add((s_, i_))
    return sorted(out)


def write_genius_deck(path, tif_name, regions, contacts, *, contact_res=0.0, qf=1e10,
                      mobility="IALM", vandort=True, vds=0.05, vg_stop=3.3, vg_step=0.1,
                      gate="gate", drain="drain", out_prefix="idvg", esurface=True,
                      truncation=None, body="body", interfaces=None, comments=(),
                      electrodes=(), work_function=4.6, quantum=False, bbt="off", channel=None,
                      nint=None):
    """Linear-region transfer curve deck. contact_res: ohm per source/drain contact.
    esurface: Genius' interface-normal field split; True for surface-following meshes
    (as in 2D), False for staircase meshes (see below). truncation: Genius' Voronoi
    truncation (default "always" clips negative couplings); "no" for tet meshes, whose
    signed duals are consistent only unclipped (1 % on a Delaunay resistor).
    electrodes: metal gate regions, at work_function (eV). quantum: density-gradient electrons
    (True) or holes ("holes") in silicon (Type=QDDM) instead of the van Dort correction. bbt: band-to-band tunneling,
    "local" (the field alone) or "hurkx" (with the carrier factor).
    channel: the crystal direction of x (110 or 100) on a (100) wafer, for a mesh with stress.
    nint: the interface charge that scatters the channel carriers in IALM, cm^-2 (None: Genius' default).
    interfaces: the (semiconductor, insulator) pairs that share faces (write_tif3d's
    info["interfaces"]); default every pair of the regions."""
    semis = [r for r in regions if r in SEMI]
    ins = [r for r in regions if r not in SEMI]
    lines = ["# @env GENIUS_VANDORT=1"] if vandort and not quantum else []
    lines += [f"# {c}" for c in comments]
    axes = {None: "", 110: " axis.x=[1, 1, 0] axis.y=[0, 0, 1] axis.z=[1, -1, 0]",
            100: " axis.x=[1, 0, 0] axis.y=[0, 0, 1] axis.z=[0, 1, 0]"}[channel]
    lines += ["GLOBAL TExternal=300 DopingScale=1e18" + axes, "", f'IMPORT TIF3DFile="{tif_name}"', ""]
    for c in contacts:
        res = contact_res if c not in (gate, body) else 0.0
        lines.append(f"BOUNDARY Type=OhmicContact ID={c} Res={res:g} Cap=0 Ind=0")
    for c in electrodes:
        lines.append(f"CONTACT Type=GateContact ID={c} WorkFunction={work_function:g} Res=0 Cap=0 Ind=0")
    pairs = interfaces if interfaces is not None else [(s, i) for s in semis for i in ins]
    for s, i in pairs:
        lines.append(f"BOUNDARY Type=InsulatorInterface ID={'_to_'.join(sorted((s, i)))} QF={qf:g}")
    if nint is not None and mobility != "IALM":
        raise ValueError("nint is a parameter of the IALM mobility")
    if "silicon" in semis and mobility:
        charge = "" if nint is None else f" real<NINT>={nint:g}"
        lines.append(f"PMI Region=silicon Type=Mobility Model={mobility}{charge}")
    # Staircase meshes need ESurface=false: Genius' surface-field treatment takes the
    # normal of the first insulator side of an interface element; on the column staircase
    # the step walls give sideways normals, the vertical field then counts as a driving
    # field and velocity saturation cuts the mobility (a 2 nm step slice: 3.5x less
    # current). The edge-based split (field along / across each edge) needs no normals; on
    # a flat channel slice it matches the 2D ESurface result within 2-6 %. Surface-
    # following meshes keep ESurface on (2D physics; on and off agree there).
    for s in semis:
        lines.append(f"MODEL Region={s} Fermi=false" + ("" if esurface else " ESurface=false")
                     + (f" DG.{'Hole' if quantum == 'holes' else 'Elec'}=true" if quantum and s == "silicon" else "")
                     + (f" BBT={bbt}" if bbt != "off" and s == "silicon" else ""))
    if quantum:      # start from the classical solution (as workbench/electrical.quantum_start)
        lines += ["", "METHOD Type=Poisson NS=Basic LS=GMRES PC=ASMILU2 MaxIteration=100", "SOLVE Type=EQUILIBRIUM",
                  "METHOD Type=DDML1 NS=Basic LS=GMRES PC=ASMILU2 MaxIteration=30 Damping=Potential "
                  "elec.continuity.tol=1e-14 hole.continuity.tol=1e-14", "SOLVE Type=EQUILIBRIUM",
                  "METHOD Type=QDDM NS=Basic LS=GMRES PC=ASMILU2 MaxIteration=30 Damping=Potential "
                  "elec.continuity.tol=1e-14 hole.continuity.tol=1e-14"]
        model = next(line for line in lines if line.startswith("MODEL Region=silicon"))
        for share in (0.03, 0.07, 0.12, 0.2, 0.35, 0.5, 0.7, 0.85):      # as QUANTUM_STAGES
            lines += [f"{model} QNFactor={share} QPFactor={share}", "SOLVE Type=EQUILIBRIUM"]
        lines.append(model)
    lines += ["", f"METHOD Type={'QDDM' if quantum else 'DDML1'} NS=Basic LS=GMRES PC=ASMILU2 MaxIteration=30 Damping=Potential "
              "elec.continuity.tol=1e-14 hole.continuity.tol=1e-14"
              + (f" Truncation={truncation}" if truncation else ""),
              "SOLVE Type=EQUILIBRIUM"]
    if vds:
        lines.append(f"SOLVE Type=DCSWEEP VScan={drain} VStart=0 VStep={vds:g} VStop={vds:g} "
                     "out.prefix=prebias")
    lines += [
              f"SOLVE Type=DCSWEEP VScan={gate} VStart=0 VStep={vg_step:g} VStop={vg_stop:g} out.prefix={out_prefix}",
              f"EXPORT VTKFile={Path(tif_name).stem}_final.vtu", "END"]
    Path(path).write_text("\n".join(lines) + "\n")


def _truncation(choice, elements):
    if choice != "auto":
        return choice
    return "no" if elements == "kuhn" else None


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
    ap.add_argument("--h-field", type=float, default=DeviceSpec.h_field,
                    help="largest y spacing above the silicon surface (poly, LOCOS, spacers), um")
    ap.add_argument("--ratio", type=float, default=DeviceSpec.ratio,
                    help="y spacing growth per level away from the interfaces")
    ap.add_argument("--contact-res", type=float, default=0.0, help="ohm per S/D contact")
    ap.add_argument("--qf", type=float, default=1e10, help="fixed charge on every Si/insulator interface, cm^-2")
    ap.add_argument("--mobility", default="IALM", help="Genius mobility model of the silicon (empty: Genius default)")
    ap.add_argument("--nint", type=float, help="interface charge that scatters the channel carriers in IALM, cm^-2 "
                    "(default: Genius' own value)")
    ap.add_argument("--no-vandort", action="store_true", help="leave out the van Dort quantum correction")
    ap.add_argument("--top-cap", type=float, default=None,
                    help="cut the stack this far above the active silicon surface (um); the "
                         "cut poly top is the gate electrode")
    ap.add_argument("--h-surface", type=float, default=DeviceSpec.h_surface,
                    help="y spacing at the silicon surface and the gate dielectric, um")
    ap.add_argument("--h-bulk", type=float, default=DeviceSpec.h_bulk, help="largest y spacing in the silicon, um")
    ap.add_argument("--field-depth", type=float, default=None,
                    help="keep the --h-field spacing down to this depth below the active silicon surface (um; "
                         "default: the deepest silicon surface + 0.05)")
    ap.add_argument("--no-follow", action="store_true",
                    help="flat mesh levels: for fins and other vertical silicon walls")
    ap.add_argument("--active-mask", default=DeviceSpec.active_mask,
                    help="the mask drawn over the active silicon (a fin mask)")
    ap.add_argument("--work-function", type=float, default=4.6, help="metal gate work function, eV")
    ap.add_argument("--quantum", nargs="?", const="electrons", choices=("electrons", "holes"), default=None,
                    help="density-gradient electrons (default) or holes (Genius QDDM) in silicon")
    ap.add_argument("--bbt", choices=("off", "local", "hurkx"), default="off",
                    help="band-to-band tunneling in silicon: the field alone, or with the Hurkx carrier factor")
    ap.add_argument("--half-z", action="store_true",
                    help="mesh the lower half of the z window (symmetry plane at its centre); "
                         "currents are half the device's, contact resistances are doubled")
    ap.add_argument("--tol-log", type=float, default=None, help="hybrid plane: doping tolerance (dex)")
    ap.add_argument("--tol-y", type=float, default=None, help="hybrid plane: level height tolerance (um)")
    ap.add_argument("--dop-floor", type=float, default=None, help="hybrid plane: doping floor (cm^-3)")
    ap.add_argument("--elements", choices=("prism", "kuhn", "hybrid"), default="prism",
                    help="prism boxes (default), kuhn tets (tet-element validation) or hybrid "
                         "(plane re-triangulated to the data, prisms along y)")
    ap.add_argument("--truncation", choices=("auto", "no", "always"), default="auto",
                    help="Genius Voronoi truncation. auto: no for kuhn tets (their signed "
                         "duals are exact only unclipped), Genius' default otherwise (box "
                         "and hybrid prisms: same result as no since the projected-Voronoi "
                         "PRISM6 of 2026-12-16)")
    a = ap.parse_args(argv)
    layers = maskdeck.parse_layers(Path(a.deck).read_text())
    layout = mk.load_layout3d(a.devices, a.device, {n: l.gds for n, l in layers.items()})
    state = load_state(a.state)
    spec = DeviceSpec(depth=a.depth, h_field=a.h_field, ratio=a.ratio, top_cap=a.top_cap,
                      half_z=a.half_z, h_surface=a.h_surface, h_bulk=a.h_bulk, field_depth=a.field_depth,
                      follow=not a.no_follow, active_mask=a.active_mask,
                      crop_x=tuple(a.crop_x) if a.crop_x else None,
                      crop_z=tuple(a.crop_z) if a.crop_z else None)
    dev = build(state, layout, spec)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if a.elements == "hybrid" and dev.electrodes:
        raise ValueError("hybrid elements do not support metal gates; use prism")
    if a.elements == "hybrid":
        from . import hybrid
        ps = hybrid.PlaneSpec()
        kw = {k: v for k, v in (("tol_log", a.tol_log), ("tol_y", a.tol_y), ("floor", a.dop_floor))
              if v is not None}
        plane = hybrid.coarsen(dev, hybrid.PlaneSpec(**{**ps.__dict__, **kw}))
        info = hybrid.write_tif3d(dev, plane, out / "device.tif3d")
    else:
        info = write_tif3d(dev, out / "device.tif3d", elements=a.elements)
    write_genius_deck(out / "device.inp", "device.tif3d", info["regions"], list(dev.contacts),
                      contact_res=a.contact_res * (2 if spec.half_z else 1), qf=a.qf,
                      mobility=a.mobility, vandort=not a.no_vandort,
                      esurface=dev.yn is not None,
                      truncation=_truncation(a.truncation, a.elements), body=spec.body,
                      interfaces=info.get("interfaces"), electrodes=dev.electrodes,
                      work_function=a.work_function, quantum=a.quantum, bbt=a.bbt, channel=dev.channel,
                      nint=a.nint,
                      comments=[n for n in dev.notes if n.startswith("half device")])
    print(f"device mesh: {len(dev.xe)-1} x {len(dev.ye)-1} x {len(dev.ze)-1} boxes, "
          f"{info['nodes']} nodes, {info['elements']} {info['element_kind']}, regions {info['regions']}, "
          f"contacts " + ", ".join(f"{k} ({len(v)} faces)" for k, v in dev.contacts.items())
          + "".join(f", {name} (metal electrode)" for name in dev.electrodes))
    for n in dev.notes:
        print("  note:", n)


if __name__ == "__main__":
    main()
