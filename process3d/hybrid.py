"""Adaptive device mesh: the box mesh of `device.build`, re-triangulated in the x-z plane.

The box mesh resolves every process column and every level, but its x-z lattice is a
tensor product: a line needed by one feature (a gate edge, the bird's beak) runs across
the whole window. Here the plane keeps only the lattice nodes the data need:

* mandatory: the corners of every box whose column (material stack in the level frame
  plus contact faces) differs from a neighbour's, so material and contact edges stay
  exact, and the window corners;
* greedy refinement: a node is added while linear interpolation on the current Delaunay
  triangulation misses its data (node y at every level, log doping of every region)
  by more than the tolerances, the worst node per triangle each pass;
* straddle check: a triangle whose interior reaches a box of another column gets the
  lattice nodes inside it.

The triangles are Delaunay (non-negative summed 2D Voronoi couplings away from the
outer boundary) and each one is extruded through the levels as prisms whose side edges
are exactly vertical (Genius PRISM6: 2D Voronoi of the triangle projected across the
side edges, times the mean height). Node values are the box mesh's own values at the kept
nodes: nothing is re-sampled. Genius' default truncation gives each edge its signed
summed coupling, so with non-negative sums it equals `Truncation=no`. Before the
projected Voronoi (2026-12-16) tilted levels made tiny negative element couplings, and
`Truncation=no` then diverged GMRES; it now converges and gives the same currents (a
surface-following MOSFET slice: identical to 4 digits). `python -m process3d.device
--elements hybrid` keeps Genius' default.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial import Delaunay

from .device import DeviceMesh
from . import tif3d as T


@dataclass
class PlaneSpec:
    tol_log: float = 0.1       # dex: doping reproduced by linear interpolation on the plane
    tol_y: float = 0.0005      # um: node y reproduced at every level
    floor: float = 1e14        # doping below this compares as this (cm^-3)
    max_iter: int = 200


@dataclass
class Plane:
    ik: np.ndarray             # (nv, 2) lattice indices (i, k) of the kept nodes
    tri: np.ndarray            # (nt, 3) vertex indices into ik, n_y > 0 orientation
    box: np.ndarray            # (nt, 2) box (i, k) holding each triangle's centroid
    lattice: tuple             # (nx + 1, nz + 1)
    iterations: int = 0


def _column_signature(dev: DeviceMesh):
    mat = dev.material
    nx, ny, nz = mat.shape
    names = sorted(set(mat.ravel().tolist()))
    code = np.searchsorted(np.array(names), mat)
    rows = code.transpose(0, 2, 1).reshape(nx * nz, ny)
    extra = np.zeros((nx, nz, max(len(dev.contacts), 1)), np.int64)
    for c, faces in enumerate(dev.contacts.values()):
        for i, j, k, side in faces:
            extra[i, k, c] = 1 + 2 * j + (side == "bottom")
    rows = np.concatenate([rows, extra.reshape(nx * nz, -1)], 1)
    _, sig = np.unique(rows, axis=0, return_inverse=True)
    return sig.reshape(nx, nz)


def _node_data(dev: DeviceMesh, spec: PlaneSpec):
    """(nx+1)*(nz+1) rows: node y at every level, then log10 doping per region (NaN off it)."""
    Y = dev.node_y()
    nx1, ny1, nz1 = Y.shape
    ycols = Y.transpose(0, 2, 1).reshape(nx1 * nz1, ny1)
    from .device import _region_nodes
    logs = []
    for m in dev.donor:
        rn = _region_nodes(dev.material, m)
        for arr in (dev.donor[m], dev.acceptor[m]):
            v = np.log10(np.maximum(arr, spec.floor))
            v = np.where(rn, v, np.nan)
            logs.append(v.transpose(0, 2, 1).reshape(nx1 * nz1, ny1))
    dop = np.concatenate(logs, 1) if logs else np.zeros((nx1 * nz1, 0))
    return ycols, dop


def _orient(P, tri):
    a, b, c = P[tri[:, 0]], P[tri[:, 1]], P[tri[:, 2]]
    # n_y of (b - a) x (c - a) with coordinates (x, z): dz1 dx2 - dx1 dz2
    ny = (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]) - (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1])
    tri = tri.copy()
    neg = ny < 0
    tri[neg, 1], tri[neg, 2] = tri[neg, 2], tri[neg, 1].copy()
    return tri


def _encroached_splits(dl, kid, keep, Pall, sig, xe, ze):
    """Lattice nodes that split encroached constrained edges.

    Inside one region a Delaunay triangulation has non-negative Voronoi couplings, but an
    edge on the window boundary or between triangles of different column signature (a
    material boundary in some level) gets its dual from one side only: an angle > 90°
    opposite it puts the circumcentre past the edge and the coupling turns negative.
    Such an edge is split at the free lattice node on it nearest its midpoint (Ruppert's
    rule); an edge with no free lattice node inside is left as it is."""
    nx, nz = len(xe) - 1, len(ze) - 1
    nz1 = nz + 1
    P = Pall[kid]
    simp, nb = dl.simplices, dl.neighbors
    cen = P[simp].mean(1)
    csig = sig[np.clip(np.searchsorted(xe, cen[:, 0]) - 1, 0, nx - 1),
               np.clip(np.searchsorted(ze, cen[:, 1]) - 1, 0, nz - 1)]
    add = set()
    for j in range(3):
        a, b = simp[:, (j + 1) % 3], simp[:, (j + 2) % 3]
        c = simp[:, j]
        n = nb[:, j]
        constrained = (n < 0) | (csig != csig[np.maximum(n, 0)])
        dot = np.einsum("ij,ij->i", P[a] - P[c], P[b] - P[c])
        for t in np.nonzero(constrained & (dot < 0))[0]:
            pa, pb = P[a[t]], P[b[t]]
            ia, ib = sorted((np.searchsorted(xe, pa[0]), np.searchsorted(xe, pb[0])))
            ka, kb = sorted((np.searchsorted(ze, pa[1]), np.searchsorted(ze, pb[1])))
            I, K = np.meshgrid(np.arange(ia, ib + 1), np.arange(ka, kb + 1), indexing="ij")
            cand = (I * nz1 + K).ravel()
            cand = cand[~keep[cand]]
            if not len(cand):
                continue
            d = pb - pa
            q = Pall[cand] - pa
            on = np.abs(q[:, 0] * d[1] - q[:, 1] * d[0]) <= 1e-9 * (d @ d)
            if not on.any():
                continue
            cand = cand[on]
            mid = 0.5 * (pa + pb)
            add.add(int(cand[np.argmin(((Pall[cand] - mid) ** 2).sum(1))]))
    return add


def coarsen(dev: DeviceMesh, spec: PlaneSpec = PlaneSpec(), log=print) -> Plane:
    xe, ze = dev.xe, dev.ze
    nx, nz = len(xe) - 1, len(ze) - 1
    nx1, nz1 = nx + 1, nz + 1
    lid = lambda i, k: i * nz1 + k
    Pall = np.stack(np.meshgrid(xe, ze, indexing="ij"), -1).reshape(-1, 2)
    sig = _column_signature(dev)

    # mandatory nodes: corners of boxes whose column differs from a neighbour's
    diff = np.zeros((nx, nz), bool)
    d = sig[1:, :] != sig[:-1, :]
    diff[1:, :] |= d
    diff[:-1, :] |= d
    d = sig[:, 1:] != sig[:, :-1]
    diff[:, 1:] |= d
    diff[:, :-1] |= d
    keep = np.zeros((nx1, nz1), bool)
    for di in (0, 1):
        for dk in (0, 1):
            keep[di:di + nx, dk:dk + nz] |= diff
    keep[0, 0] = keep[-1, 0] = keep[0, -1] = keep[-1, -1] = True
    keep = keep.ravel()
    n_mand = int(keep.sum())

    ycols, dop = _node_data(dev, spec)
    hx, hz = np.diff(xe), np.diff(ze)

    for it in range(spec.max_iter):
        kid = np.nonzero(keep)[0]
        dl = Delaunay(Pall[kid])
        if len(dl.coplanar):
            # co-circular lattice points can make qhull drop a node: joggled input keeps
            # every node (audit M0.1)
            dl = Delaunay(Pall[kid], qhull_options="QJ")
        if len(dl.coplanar):
            raise RuntimeError(f"Delaunay dropped {len(dl.coplanar)} plane nodes")
        add = set()
        # interpolation error at the nodes not kept
        free = np.nonzero(~keep)[0]
        if len(free):
            s = dl.find_simplex(Pall[free])
            Tm = dl.transform[s]
            b2 = np.einsum("nij,nj->ni", Tm[:, :2], Pall[free] - Tm[:, 2])
            w = np.c_[b2, 1 - b2.sum(1)]
            verts = kid[dl.simplices[s]]
            yi = np.einsum("nv,nvl->nl", w, ycols[verts])
            ey = np.max(np.abs(yi - ycols[free]), 1) / spec.tol_y
            if dop.shape[1]:
                di = np.einsum("nv,nvl->nl", w, dop[verts])
                with np.errstate(invalid="ignore"):
                    ed = np.nanmax(np.abs(di - dop[free]), 1) / spec.tol_log
                ed = np.nan_to_num(ed, nan=0.0)
                # a node whose region membership differs from its triangle's vertices
                # (it holds a region value some vertex lacks: the interpolation there is
                # NaN and nanmax above skipped it)
                miss = (~np.isnan(dop[free]) & np.isnan(dop[verts]).any(1)).any(1)
                ed[miss] = np.inf
            else:
                ed = 0.0
            err = np.maximum(ey, ed)
            bad = err > 1.0
            if bad.any():
                order = np.lexsort((-err[bad], s[bad]))
                sb, fb = s[bad][order], free[bad][order]
                first = np.r_[True, sb[1:] != sb[:-1]]
                add.update(fb[first].tolist())
        # straddle check: every triangle must lie in boxes of one column
        simp = dl.simplices
        for t in range(len(simp)):
            v = Pall[kid[simp[t]]]
            lo, hi = v.min(0), v.max(0)
            i0, i1 = np.searchsorted(xe, lo[0], "right") - 1, np.searchsorted(xe, hi[0], "left")
            k0, k1 = np.searchsorted(ze, lo[1], "right") - 1, np.searchsorted(ze, hi[1], "left")
            i0, k0 = max(i0, 0), max(k0, 0)
            sub = sig[i0:i1, k0:k1]
            if sub.size <= 1 or (sub == sub.flat[0]).all():
                continue
            hmin = min(hx[i0:i1].min(), hz[k0:k1].min())
            m = int(np.clip(np.ceil(max(hi - lo) / (0.5 * hmin)), 4, 400))
            a, b = np.meshgrid(np.arange(1, m), np.arange(1, m), indexing="ij")
            ok = a + b < m
            wa, wb = a[ok] / m, b[ok] / m
            pts = v[0] + np.outer(wa, v[1] - v[0]) + np.outer(wb, v[2] - v[0])
            ii = np.clip(np.searchsorted(xe, pts[:, 0]) - 1, 0, nx - 1)
            kk = np.clip(np.searchsorted(ze, pts[:, 1]) - 1, 0, nz - 1)
            ss = sig[ii, kk]
            if (ss == ss[0]).all():
                continue
            # add the free lattice nodes inside (or, failing that, on the bbox of) it
            I, K = np.meshgrid(np.arange(i0, i1 + 1), np.arange(k0, k1 + 1), indexing="ij")
            cand = lid(I.ravel(), K.ravel())
            cand = cand[~keep[cand]]
            Tm = dl.transform[t]
            b2 = (Pall[cand] - Tm[2]) @ Tm[:2].T
            inside = (b2 > -1e-12).all(1) & (b2.sum(1) < 1 + 1e-12)
            if inside.any():
                add.update(cand[inside].tolist())
            elif cand.size:
                # none inside: only the free node nearest the triangle's centroid (was every free
                # node of the bounding box) (audit M0.1)
                c = v.mean(0)
                add.add(int(cand[np.argmin(((Pall[cand] - c) ** 2).sum(1))]))
        add.update(_encroached_splits(dl, kid, keep, Pall, sig, xe, ze))
        if not add:
            break
        keep[np.fromiter(add, np.int64)] = True
    else:
        raise RuntimeError(f"plane refinement did not converge in {spec.max_iter} passes")

    # the loop left on a pass that added nothing: kid and dl are the final triangulation
    P = Pall[kid]
    tri = _orient(P, dl.simplices)
    cen = P[tri].mean(1)
    bi = np.clip(np.searchsorted(xe, cen[:, 0]) - 1, 0, nx - 1)
    bk = np.clip(np.searchsorted(ze, cen[:, 1]) - 1, 0, nz - 1)
    ik = np.stack([kid // nz1, kid % nz1], 1)
    log(f"hybrid plane: {len(kid)} of {nx1 * nz1} lattice nodes ({n_mand} mandatory), "
        f"{len(tri)} triangles vs {2 * nx * nz} box halves, {it + 1} passes")
    return Plane(ik=ik, tri=tri, box=np.stack([bi, bk], 1), lattice=(nx1, nz1), iterations=it + 1)


def write_tif3d(dev: DeviceMesh, plane: Plane, path):
    """Prisms: each plane triangle extruded through the levels (bottom = level j)."""
    mat = dev.material
    ny = mat.shape[1]
    Y = dev.node_y()
    nv = len(plane.ik)
    I, K = plane.ik[:, 0], plane.ik[:, 1]
    regions = [m for m in ("silicon", "oxide", "nitride", "poly") if (mat == m).any()]
    regions += sorted(set(mat[mat != ""].tolist()) - set(regions))
    reg_of = {m: r for r, m in enumerate(regions)}
    # prisms
    tmat = mat[plane.box[:, 0], :, plane.box[:, 1]]          # (nt, ny)
    T_, J_ = np.nonzero(tmat != "")
    nid = lambda v, j: j * nv + v                               # provisional ids
    tri = plane.tri[T_]
    prisms = np.stack([nid(tri[:, 0], J_), nid(tri[:, 1], J_), nid(tri[:, 2], J_),
                       nid(tri[:, 0], J_ + 1), nid(tri[:, 1], J_ + 1), nid(tri[:, 2], J_ + 1)], 1)
    preg = np.array([reg_of[m] for m in tmat[T_, J_]], np.int64)
    used = np.unique(prisms)
    remap = -np.ones((ny + 1) * nv, np.int64)
    remap[used] = np.arange(len(used))
    prisms = remap[prisms]
    uv, uj = used % nv, used // nv
    pts = np.stack([dev.xe[I[uv]], Y[I[uv], uj, K[uv]], dev.ze[K[uv]]], 1)
    # contacts: faces of the triangles whose centroid box carries the contact
    contacts = {}
    for name, faces in dev.contacts.items():
        fmap = {(i, k): (j, side) for i, j, k, side in faces}
        out = []
        for t, (bi, bk) in enumerate(plane.box):
            f = fmap.get((int(bi), int(bk)))
            if f is None:
                continue
            j, side = f
            jj = j if side == "top" else j + 1
            out.append(tuple(int(remap[nid(v, jj)]) for v in plane.tri[t]))
        if out:
            contacts[name] = out
    doping = {}
    for m in dev.donor:
        if m in reg_of:
            doping[reg_of[m]] = (dev.donor[m][I[uv], uj, K[uv]], dev.acceptor[m][I[uv], uj, K[uv]])
    for m in ("silicon", "poly"):
        if m in reg_of and reg_of[m] not in doping:   # Genius needs node records: zeros
            doping[reg_of[m]] = (np.zeros(len(uv)), np.zeros(len(uv)))
    info = T.write_tif3d(path, pts, regions, prisms=prisms, prism_region=preg,
                         contacts=contacts, doping=doping)
    info["regions"] = regions
    info["elements"], info["element_kind"] = info["prisms"], "prisms"
    from .device import interfaces
    info["interfaces"] = interfaces(mat)
    return info
