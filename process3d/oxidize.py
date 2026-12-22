"""Emulated thermal oxidation in 3D (see suprem4/doc/process3d_design.md).

Per substep: (1) a linear 2D oxidant problem on the column grid gives the growth rate of
every column (Deal-Grove where the surface is open, oxidant fed laterally through the pad
oxide under nitride: LOCOS bird's beak); (2) the stack consumes 0.44 dx of silicon/poly
and gains dx of oxide (the expansion lifts everything above); dopant of consumed silicon
moves into the new oxide (SUPREM's moving-boundary term); (3) a linear quasi-steady
interstitial supersaturation gives OED; (4) dopants diffuse with segregation.
"""
from __future__ import annotations


import numpy as np
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve

from .columns import ColumnMesh
from .diffuse import Diffuser, DONORS, ACCEPTORS
from .models import Models
from .stack import EPS, Layer, Stack, like

SEMI = ("silicon", "poly")
SI_RATIO = 0.44           # silicon consumed per unit oxide grown


# --------------------------------------------------------------- per column
def oxidizing_interface(stack: Stack):
    """Per column: index of the topmost silicon/poly layer (-1 none), oxide thickness x
    directly above it, the y of that oxide (top, bottom), and whether the oxide (or the
    semiconductor) is open to the ambient."""
    nl = len(stack.layers)
    y_if = stack.interfaces()
    shape = stack.shape
    ks = np.full(shape, -1)
    for k, l in enumerate(stack.layers):
        if like(l.material) in SEMI:
            ks[l.T > EPS] = k
    x = np.zeros(shape)
    opened = ks >= 0
    blocked = np.zeros(shape, bool)
    in_ox = ks >= 0
    for k in range(nl):
        l = stack.layers[k]
        above = k > ks
        present = l.T > EPS
        if like(l.material) == "oxide":
            x += np.where(above & in_ox & present, l.T, 0.0)
        else:
            stop = above & present & in_ox
            blocked |= stop
            in_ox &= ~stop
    opened &= ~blocked
    ii, jj = np.meshgrid(np.arange(shape[0]), np.arange(shape[1]), indexing="ij")
    semi_top = np.where(ks >= 0, y_if[np.maximum(ks, 0) + 1, ii, jj], np.nan)
    return ks, x, semi_top, opened


def oxidant(stack: Stack, ks, x, semi_top, opened, B, BA_of, stiff=1.0):
    """Normalised oxidant u at each column's oxidising interface: a linear 2D problem on
    a two-node film per column (film top t, film bottom u).

    Vertical conduction G = B / 2x (growth units, B = 2 D C*/N1) between t and u;
    reaction k u at the bottom (k = B/A, times `stiff` under a mask); t = 1 (C*) on open
    columns, free (no flux through the mask) under a mask; lateral diffusion between
    touching neighbours through half the film for each node, (B/2)(x_face/2) side/dist.
    Flat open regions reduce exactly to Deal-Grove; no node exceeds C*."""
    nx, nz = stack.shape
    n = nx * nz
    dxs, dzs = np.diff(stack.xe), np.diff(stack.ze)
    area = (dxs[:, None] * dzs[None, :]).ravel()
    mat = np.array([[like(stack.layers[k].material) if k >= 0 else "" for k in row] for row in ks])
    k_lin = np.zeros((nx, nz))
    for m in SEMI:
        k_lin[mat == m] = BA_of(m)
    k_lin = np.where(opened, k_lin, k_lin * stiff)
    valid = (ks >= 0).ravel()
    op = opened.ravel() & valid
    G = np.where(valid, B / (2.0 * np.maximum(x.ravel(), 1e-5)), 0.0) * area
    K = k_lin.ravel() * area
    T, U = np.arange(n), n + np.arange(n)          # unknown numbering: tops, then bottoms
    rows, cols, vals = [T, T, U, U, U], [T, U, U, T, U], [G, -G, G, -G, K]
    idx = np.arange(n).reshape(nx, nz)
    for axis in (0, 1):
        a = (slice(None, -1), slice(None)) if axis == 0 else (slice(None), slice(None, -1))
        b = (slice(1, None), slice(None)) if axis == 0 else (slice(None), slice(1, None))
        if axis == 0:
            side = np.broadcast_to(dzs[None, :], (nx - 1, nz))
            dist = 0.5 * (dxs[:-1] + dxs[1:])[:, None]
        else:
            side = np.broadcast_to(dxs[:, None], (nx, nz - 1))
            dist = 0.5 * (dzs[:-1] + dzs[1:])[None, :]
        same = (mat[a] == mat[b]) & (ks[a] >= 0) & (ks[b] >= 0)
        # the two oxide films must touch: their y ranges overlap
        t_a, t_b = semi_top[a] - x[a], semi_top[b] - x[b]
        overlap = (np.minimum(semi_top[a], semi_top[b]) - np.maximum(t_a, t_b)) > -1e-4
        xf = 0.5 * (x[a] + x[b])
        g = np.where(same & overlap, 0.5 * B * 0.5 * xf * side / dist, 0.0).ravel()
        ia, ib = idx[a].ravel(), idx[b].ravel()
        for off in (0, n):
            rows += [ia + off, ia + off, ib + off, ib + off]
            cols += [ia + off, ib + off, ia + off, ib + off]
            vals += [g, -g, -g, g]
    A = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                      shape=(2 * n, 2 * n))
    rhs = np.zeros(2 * n)
    # Dirichlet t = 1 on open columns; t = u = 0 where there is nothing to oxidise
    fixed = np.concatenate([op | ~valid, ~valid])
    value = np.concatenate([op.astype(float), np.zeros(n)])
    rhs -= A @ np.where(fixed, value, 0.0)
    free = ~fixed
    Af = A[free][:, free].tocsc()
    # a free node without any coupling (isolated, k = 0): pin it to 0
    dead = np.asarray(Af.diagonal()) <= 0
    if dead.any():
        Af = Af + sp.diags(dead.astype(float))
    sol = value.copy()
    sol[free] = spsolve(Af, np.where(dead, 0.0, rhs[free]))
    u = np.clip(sol[n:], 0.0, 1.0)
    return u.reshape(nx, nz), k_lin


# --------------------------------------------------------------- the stack
def grow(stack: Stack, dx: np.ndarray, ks: np.ndarray):
    """Consume SI_RATIO dx of each column's top semiconductor, add dx of oxide above it.
    A layer used up (thin poly or SOI) stops the growth there. Returns (oxide grown, ks in
    the grown stack): a new oxide layer inserted above layer k moves every layer above k
    up by one, so a higher oxidising layer of another column changes its index."""
    grown = np.zeros(np.shape(dx))
    ks_new = np.array(ks, copy=True)
    for k in sorted(set(ks[ks >= 0].ravel().tolist()), reverse=True):
        sel = (ks == k) & (dx > 0)
        if not sel.any():
            continue
        semi = stack.layers[k]
        eat = np.where(sel, np.minimum(SI_RATIO * dx, semi.T), 0.0)
        semi.T = semi.T - eat
        add = np.where(sel, eat / SI_RATIO, 0.0)
        grown = grown + add
        if k + 1 < len(stack.layers) and stack.layers[k + 1].material == "oxide":
            stack.layers[k + 1].T = stack.layers[k + 1].T + add
        else:
            stack.layers.insert(k + 1, Layer("oxide", add))
            ks_new[ks_new > k] += 1
    return grown, ks_new


def slab_keeper(follow):
    """transfer(old, new) for the moving-interface remap: a following semiconductor layer
    that is not the substrate drops a slab at its bottom; put its dose back into the
    layer's bottom cell (the substrate instead takes bulk inflow during the substep). In a
    column where the layer is used up (a thin poly gate or SOI film oxidised through), the
    dose goes to the bottom cell of the oxide that replaced it (the layer above)."""
    def transfer(old: ColumnMesh, new: ColumnMesh):
        ncol = new.stack.shape[0] * new.stack.shape[1]
        for L, layer in enumerate(new.stack.layers):
            if L == 0 or not (layer.uids & follow):
                continue
            olds = [k for k, ol in enumerate(old.stack.layers) if ol.uids & layer.uids]
            osel = np.isin(old.layer, olds)
            if not osel.any():
                continue
            nsel = new.layer == L
            # receiving cell per column: the layer's bottom cell, else (layer gone) the
            # lowest cell above it
            target = np.full(ncol, -1)
            idx = np.nonzero(nsel)[0]
            if idx.size:
                last = np.r_[new.col[idx][1:] != new.col[idx][:-1], True]
                target[new.col[idx[last]]] = idx[last]
            above = np.nonzero(new.layer > L)[0]
            if above.size:
                # cells are top first in a column: the last cell above L is the lowest
                last = np.r_[new.col[above][1:] != new.col[above][:-1], True]
                cols = new.col[above[last]]
                free = target[cols] < 0
                target[cols[free]] = above[last][free]
            for name, f in new.fields.items():
                if name not in DONORS and name not in ACCEPTORS:
                    continue      # e.g. the stored active state: not a dose to keep
                lost = (np.bincount(old.col[osel], (old.fields[name] * old.h)[osel], ncol)
                        - np.bincount(new.col[nsel], (f * new.h)[nsel], ncol))
                ok = (target >= 0) & (lost > 0)
                t = target[ok]
                np.add.at(f, t, lost[ok] / new.h[t])
    return transfer


def moving_interface(mesh: ColumnMesh, v_ox, seg, species, ks=None):
    """One-way couplings for the moving oxidising interface in its own frame:
    the lattice of the top semiconductor layer flows up at v_si = SI_RATIO v_ox (implicit
    upwind; substrate bottom: bulk inflow), and the top semiconductor cell loses
    m_eff v_ox C_s to the oxide cell above, m_eff = (v_si + h) / (v_ox + h / m) (interface
    segregation with transport h; no data: m_eff = v_si / v_ox, the consumed content).
    ks: the layer that oxidised in each column (from before the growth: a layer used up in
    the substep must not hand its growth to the one below)."""
    v = v_ox.ravel()
    st = mesh.stack
    area = (np.diff(st.xe)[:, None] * np.diff(st.ze)[None, :]).ravel()
    if ks is None:
        ks, *_ = oxidizing_interface(st)
    ks = np.asarray(ks).ravel()
    grow_col = (v > 0) & (ks >= 0)
    in_layer = grow_col[mesh.col] & (mesh.layer == ks[mesh.col])
    i = np.arange(mesh.n - 1)
    pair = in_layer[i] & in_layer[i + 1] & (mesh.col[i] == mesh.col[i + 1])
    up_from, up_to = i[pair] + 1, i[pair]
    g_up = SI_RATIO * v[mesh.col[up_to]] * area[mesh.col[up_to]]
    flows = [(up_from, up_to, g_up)]
    idx = np.nonzero(in_layer)[0]
    if idx.size:
        first = idx[np.r_[True, mesh.col[idx][1:] != mesh.col[idx][:-1]]]
        last = idx[np.r_[mesh.col[idx][1:] != mesh.col[idx][:-1], True]]
    else:                                   # every oxidising layer used up in this substep
        first = last = idx
    sub = ks[mesh.col[last]] == 0
    b = last[sub]
    flows.append((b, np.full(len(b), -1), -SI_RATIO * v[mesh.col[b]] * area[mesh.col[b]]))
    out = {None: flows}
    top = first[(first > 0) & (mesh.mat[np.maximum(first - 1, 0)] == "oxide")]
    vo = v[mesh.col[top]]
    vs = SI_RATIO * vo
    for name in species:
        meff = vs / vo
        for mat in SEMI:
            sel = mesh.mat[top] == mat
            if not sel.any():
                continue
            m, h = seg(name, mat)
            if m is not None:
                meff = np.where(sel, (vs + h) / (vo + h / m), meff)
        out[name] = [(top, top - 1, meff * vo * area[mesh.col[top]], area[mesh.col[top]], vs)]
    return out


def spread_grown(mesh: ColumnMesh, top_n, grown, species, before):
    """Spread the dose that entered each column's new oxide slice during the substep
    uniformly over the slice: it formed there progressively and D_ox ~ 0. Conservative."""
    ncol = grown.size
    top_n, grown = top_n.ravel(), grown.ravel()
    lo = np.maximum(mesh.y0, top_n[mesh.col] - grown[mesh.col])
    hi = np.minimum(mesh.y1, top_n[mesh.col])
    w = np.where((mesh.mat == "oxide") & (hi > lo), hi - lo, 0.0)
    ok = w > 0
    wsum = np.bincount(mesh.col[ok], w[ok], ncol)
    for name in species:
        f = mesh.fields[name]
        gain = np.bincount(mesh.col[ok], (f[ok] - before[name][ok]) * mesh.h[ok], ncol)
        new = before[name][ok] + gain[mesh.col[ok]] * w[ok] / wsum[mesh.col[ok]] / mesh.h[ok]
        if (new < 0).any():
            # a net loss larger than a cell's old content: take it from the slice in
            # proportion to the content instead (stays >= 0 and conservative)
            old_c = np.bincount(mesh.col[ok], before[name][ok] * mesh.h[ok], ncol)
            scale = np.where(old_c > 0, np.maximum(old_c + gain, 0.0) / np.maximum(old_c, 1e-300), 0.0)
            bad = np.bincount(mesh.col[ok], new < 0, ncol) > 0
            new = np.where(bad[mesh.col[ok]], before[name][ok] * scale[mesh.col[ok]], new)
        f[ok] = new


# ---------------------------------------------------------------- OED
def supersaturation(mesh: ColumnMesh, models: Models, T, v_ox, v_max, *, block=0.2,
                    h_top=0.01, ratio=1.3):
    """s = C_I/C_I* - 1 in silicon: linear steady problem D_I lap s - k_r s = 0 with
    injection theta vmole v_Si and recombination K = Ksurf (1 + Krat (v/v_max)^Kpow) at the
    oxidising Si/SiO2 surface (SUPREM's `interst` cards); other surfaces reflect.

    s is smooth (lengths: D_I/K ~ 0.1 um at the surface, sqrt(D_I/k_r) ~ microns in the
    bulk), so it is solved on its own coarse grid: lateral blocks of about `block` um and
    geometric depth bins (first `h_top`) below the local silicon surface, then
    interpolated onto the dopant cells. v_ox: (nx, nz) oxide growth rate, um/s."""
    si = mesh.mat == "silicon"
    if not si.any():
        return np.zeros(mesh.n)
    st = mesh.stack
    nx, nz = st.shape
    ncol = nx * nz
    DI = models.bulk_value("interst", "silicon", "d", T) * 1e8            # um^2/s
    Cs = models.bulk_value("interst", "silicon", "cstar", T)
    kr = models.bulk_value("interst", "silicon", "kr", T) * models.bulk_value("vacancy", "silicon", "cstar", T)
    theta = models.pair_value("interst", "silicon", "oxide", "theta", T)
    vmole = models.pair_value("interst", "silicon", "oxide", "vmole", T, 5e22)
    ks_ox = models.pair_value("interst", "silicon", "oxide", "ksurf", T) * 1e4   # um/s
    krat = models.pair_value("interst", "silicon", "oxide", "krat", T)
    kpow = models.pair_value("interst", "silicon", "oxide", "kpow", T, 1.0)
    if DI <= 0 or Cs <= 0:
        return np.zeros(mesh.n)
    # silicon top/bottom per column (first / last silicon cell) and what lies on top
    col = mesh.col
    idx = np.nonzero(si)[0]
    first = idx[np.r_[True, col[idx][1:] != col[idx][:-1]]]
    last = idx[np.r_[col[idx][1:] != col[idx][:-1], True]]
    has = np.zeros(ncol, bool)
    has[col[first]] = True
    top = np.zeros(ncol)
    bot = np.zeros(ncol)
    top[col[first]] = mesh.y0[first]
    bot[col[last]] = mesh.y1[last]
    under_ox = np.zeros(ncol, bool)
    above = first - 1
    ok = (above >= 0) & (col[np.maximum(above, 0)] == col[first])
    under_ox[col[first[ok]]] = mesh.mat[above[ok]] == "oxide"
    # coarse grid: lateral blocks of whole columns, at least `block` wide (every block
    # holds a column: no empty block cuts the lateral conduction on a coarse grid), depth
    # bins
    def blocks(e):
        w = np.diff(e)
        ids = np.zeros(len(w), np.int64)
        b, acc = 0, 0.0
        for i, wi in enumerate(w):
            if acc >= block - 1e-12:
                b, acc = b + 1, 0.0
            ids[i] = b
            acc += wi
        if b > 0 and acc < 0.5 * block:          # a narrow last block joins its neighbour
            ids[ids == b] = b - 1
            b -= 1
        nb = b + 1
        return ids, np.bincount(ids, w, nb), nb
    bxi, wx, nbx = blocks(st.xe)
    bzi, wz, nbz = blocks(st.ze)
    bcol = (bxi[:, None] * nbz + bzi[None, :]).ravel()                  # column -> block
    nb = nbx * nbz
    depth = float((bot - top)[has].max())
    d = [0.0]
    h = h_top
    while d[-1] < depth - 1e-9:
        d.append(min(depth, d[-1] + h))
        h *= ratio
    d = np.array(d)
    hd = np.diff(d)
    nd = len(hd)
    area_c = (np.diff(st.xe)[:, None] * np.diff(st.ze)[None, :]).ravel()
    # block silicon area (blocks without silicon are switched off)
    barea = np.bincount(bcol, np.where(has, area_c, 0.0), nb)
    live = barea > 0
    bx, bz = np.divmod(np.arange(nb), nbz)
    N = nb * nd
    def node(b_, k):
        return b_ * nd + k
    rows, cols, vals = [], [], []
    diag = np.zeros(N)
    rhs = np.zeros(N)
    # bulk recombination
    for k in range(nd):
        diag[node(np.arange(nb), k)] += kr * barea * hd[k]
    # vertical conduction
    for k in range(nd - 1):
        g = DI * barea / (0.5 * (hd[k] + hd[k + 1]))
        i, j = node(np.arange(nb), k), node(np.arange(nb), k + 1)
        rows += [i, j, i, j]; cols += [i, j, j, i]; vals += [g, g, -g, -g]
    # lateral conduction between live neighbouring blocks
    for axis in (0, 1):
        if axis == 0:
            a_ = np.arange(nb)[bx < nbx - 1]; b_ = a_ + nbz
            side = wz[bz[a_]]; dist = 0.5 * (wx[bx[a_]] + wx[bx[b_]])
        else:
            a_ = np.arange(nb)[bz < nbz - 1]; b_ = a_ + 1
            side = wx[bx[a_]]; dist = 0.5 * (wz[bz[a_]] + wz[bz[b_]])
        both = live[a_] & live[b_]
        a_, b_, side, dist = a_[both], b_[both], side[both], dist[both]
        for k in range(nd):
            g = DI * side * hd[k] / dist
            i, j = node(a_, k), node(b_, k)
            rows += [i, j, i, j]; cols += [i, j, j, i]; vals += [g, g, -g, -g]
    # oxidising surface: recombination K (in series with half the top bin), injection
    v = v_ox.ravel()
    vmax = max(v_max, 1e-30)
    surf = has & under_ox
    K = ks_ox * (krat * np.clip(v / vmax, 0.0, None) ** kpow + 1.0)
    gK = np.where(surf, area_c / (1.0 / np.maximum(K, 1e-30) + 0.5 * hd[0] / DI), 0.0)
    gK = np.where(surf & (K > 0), gK, 0.0)
    J = theta * vmole * SI_RATIO * v * 1e-4                     # cm^-2 s^-1 (v um/s -> cm/s)
    inj = np.where(surf, J * 1e-8 / (Cs * 1e-12) * area_c, 0.0)  # um^3/s in units of C_I*
    diag[node(np.arange(nb), 0)] += np.bincount(bcol, gK, nb)
    rhs[node(np.arange(nb), 0)] += np.bincount(bcol, inj, nb)
    dead = np.repeat(~live, nd)
    diag[dead] = 1.0
    rhs[dead] = 0.0
    if vals:
        A = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                          shape=(N, N)) + sp.diags(diag)
    else:                                   # one block, one bin: no conduction terms
        A = sp.diags(diag)
    sc = spsolve(A.tocsc(), rhs).reshape(nb, nd)
    # back to the dopant cells: linear in depth within the cell's block
    out = np.zeros(mesh.n)
    cells = np.nonzero(si)[0]
    dep = np.clip(0.5 * (mesh.y0[cells] + mesh.y1[cells]) - top[col[cells]], 0.0, depth)
    dc = 0.5 * (d[1:] + d[:-1])
    k = np.clip(np.searchsorted(dc, dep) - 1, 0, max(nd - 2, 0))
    k1 = np.minimum(k + 1, nd - 1)
    w = np.where(dc[k1] > dc[k], np.clip((dep - dc[k]) / np.maximum(dc[k1] - dc[k], 1e-30), 0.0, 1.0), 0.0)
    b_ = bcol[col[cells]]
    out[cells] = (1 - w) * sc[b_, k] + w * sc[b_, k1]
    return np.maximum(out, 0.0)


# ------------------------------------------------------------------ driver
def oxidize(state, ambient: str, T_of_t, duration: float, *, orient=100, stiff=1.0, max_growth=1.0,
            log=print, oed=True):
    """Run an oxidising anneal on state.stack / state.mesh (mutated). Returns substeps."""
    models: Models = state.models
    t, steps, last_dt = 0.0, 0, None
    while t < duration - 1e-9:
        T = T_of_t(t)
        stack = state.stack
        ks, x, semi_top, opened = oxidizing_interface(stack)
        B, BA, C, L = models.oxide_rates(ambient, orient, T)
        _, BA_poly, C_poly, L_poly = models.oxide_rates(ambient, orient, T, material="poly")
        u, k_lin = oxidant(stack, ks, x, semi_top, opened, B,
                           lambda m: BA if m == "silicon" else BA_poly, stiff)
        dg = np.where(ks >= 0, k_lin * u, 0.0)                    # oxide growth rate, um/s
        # thin-oxide regime (Massoud): a surface reaction too, so it needs oxidant at the
        # interface; u ~ 1 on open thin oxide, u ~ 0 under a mask (no growth there)
        # each column with its oxidising layer's thin-oxide terms (poly: the <111> ones)
        poly = np.array([[k >= 0 and stack.layers[k].material == "poly" for k in row] for row in ks])
        C_col, L_col = np.where(poly, C_poly, C), np.where(poly, L_poly, L)
        thin = np.where(ks >= 0, u * C_col * np.exp(-x / L_col), 0.0)
        rate = dg + thin
        # substep: no column's growth rate may change by much (x doubles at most)
        rmax = float(rate.max())
        if rmax <= 0:
            dt = duration - t
        else:
            lim = np.where(rate > 0.01 * rmax, max_growth * np.maximum(x, 0.002) / np.maximum(rate, 1e-30), np.inf)
            dt = min(duration - t, float(lim.min()), duration / 4)
        # exact Deal-Grove over the substep with each column's effective A (from the
        # oxidant solve: rate = B / (2x + A_eff)), plus the exact thin-oxide integral
        # (x + d)^2 + A_eff (x + d) = x^2 + A_eff x + B dt with 2x + A_eff = B / dg, in the
        # cancellation-free form (dg -> 0 gives d -> dg dt)
        if B > 0:
            d_dg = 2.0 * dg * dt / (1.0 + np.sqrt(1.0 + 4.0 * dg * dg * dt / B))
        else:
            d_dg = dg * dt                   # no parabolic limit (B = 0: reaction only)
        dx = d_dg + np.where(thin > 0, L_col * np.log1p(thin * dt / L_col), 0.0)
        rate = dx / dt
        new = stack.copy()
        # what really grew (a used-up poly or SOI layer stops it), at the top of the layer
        # that oxidised (ks_g: its index in the grown stack)
        dx, ks_g = grow(new, dx, ks)
        rate = dx / dt
        y_if = new.interfaces()
        ii, jj = np.meshgrid(np.arange(ks.shape[0]), np.arange(ks.shape[1]), indexing="ij")
        semi_top_new = np.where(ks_g >= 0, y_if[np.maximum(ks_g, 0) + 1, ii, jj], np.nan)
        Tm = T_of_t(t + 0.5 * dt)

        def seg(name, mat, Tm=Tm):
            m, h = models.segregation(name, mat, "oxide", Tm)
            return m, h * 1e4
        follow = set()
        for k in set(ks[ks >= 0].ravel().tolist()):
            follow |= stack.layers[k].uids
        state.mesh = state.mesh.remapped(new, transfer=slab_keeper(follow), follow_top=follow)
        state.stack = new
        species = [n_ for n_ in state.mesh.fields if n_ in DONORS or n_ in ACCEPTORS]
        before = {n_: state.mesh.fields[n_].copy() for n_ in species}
        s = None
        if oed:
            # interstitials are injected only where the silicon itself oxidises: a column
            # whose oxidising layer is poly (gate re-oxidation) injects into the poly, not
            # into the channel under the gate oxide (that interface only recombines)
            ks_si = np.array([[like(stack.layers[k].material) == "silicon" if k >= 0 else False
                               for k in row] for row in ks])
            s = supersaturation(state.mesh, models, Tm, np.where(ks_si, rate, 0.0), BA + C)
        diffuser = Diffuser(state.mesh, models, log=log)
        diffuser.supersat = s           # OED: I and V parts of D per charge state
        diffuser.last_dt = last_dt
        diffuser.sinks = moving_interface(state.mesh, dx / dt, seg, species, ks=ks_g)
        up = next(iter(diffuser.sinks.get(species[0], [])), None) if species else None
        if up is not None:
            diffuser.blocked_faces = diffuser.face_index(up[0], up[1])
            # the uptake cells only accumulate (laid over the grown slice afterwards): they
            # do not limit the time step
            watch = np.ones(state.mesh.n, bool)
            watch[up[1]] = False
            diffuser.watch = watch
        diffuser.anneal(lambda tt: T_of_t(t + tt), dt)
        spread_grown(state.mesh, semi_top_new, dx, species, before)
        last_dt = diffuser.last_dt
        t += dt
        steps += 1
    return steps
