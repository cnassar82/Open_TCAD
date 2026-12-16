"""3D dopant diffusion on the column mesh (SUPREM-IV Fermi model).

Finite volumes on the column cells: vertical faces between consecutive cells of a column,
lateral faces between overlapping cells of neighbouring columns (overlap x side length).
Within silicon and poly the flux is Scharfetter-Gummel with the charge-neutral potential
ln(n/ni) (electric-field enhancement); D(n/ni) is SUPREM's sum of Dx + Dm n/ni + Dmm (n/ni)^2
+ Dp ni/n (interstitial + vacancy parts). Between materials the SUPREM segregation flux
h (C_a - C_b / m) acts in series with the two half cells; a free surface has the /gas
transport of the cards. TR-BDF2 time steps (as SUPREM); the field and D are updated by Picard
iterations;
linear systems by BiCGSTAB with a line (column-tridiagonal) preconditioner.

Units inside: um, s; concentrations cm^-3.
"""
from __future__ import annotations

import math

import numpy as np
import scipy.sparse as sp
from scipy.linalg import solve_banded
from scipy.sparse.linalg import LinearOperator, bicgstab

from .columns import KEY, ColumnMesh
from .models import Models

CM2_UM2 = 1e8
DONORS = {"phosphorus": 1, "arsenic": 1, "antimony": 1}
ACCEPTORS = {"boron": -1, "indium": -1}
SEMI = ("silicon", "poly")


# ------------------------------------------------------------------ geometry
class Connectivity:
    """Faces of a column mesh: (i, j, area um^2, di, dj) with di, dj the distances from the
    cell centres to the face (um)."""

    def __init__(self, mesh: ColumnMesh):
        st = mesh.stack
        nx, nz = st.shape
        dxs, dzs = np.diff(st.xe), np.diff(st.ze)
        ix, iz = mesh.column_xz()
        I, J, A, DI, DJ = [], [], [], [], []
        # vertical: consecutive cells of a column
        same = mesh.col[1:] == mesh.col[:-1]
        i = np.nonzero(same)[0]
        I.append(i)
        J.append(i + 1)
        A.append(dxs[ix[i]] * dzs[iz[i]])
        DI.append(0.5 * mesh.h[i])
        DJ.append(0.5 * mesh.h[i + 1])
        # lateral
        for axis in (0, 1):
            step = nz if axis == 0 else 1
            ok_left = (ix < nx - 1) if axis == 0 else (iz < nz - 1)
            ok_right = (ix > 0) if axis == 0 else (iz > 0)
            L = np.nonzero(ok_left)[0]
            R = np.nonzero(ok_right)[0]
            pl = mesh.col[L].astype(float)
            pr = (mesh.col[R] - step).astype(float)
            l0, l1 = pl * KEY + mesh.y0[L], pl * KEY + mesh.y1[L]
            r0, r1 = pr * KEY + mesh.y0[R], pr * KEY + mesh.y1[R]
            b = np.unique(np.concatenate([l0, l1, r0, r1]))
            mid = 0.5 * (b[1:] + b[:-1])
            seg = b[1:] - b[:-1]
            li = np.searchsorted(l0, mid, side="right") - 1
            ri = np.searchsorted(r0, mid, side="right") - 1
            okm = (li >= 0) & (ri >= 0)
            li, ri, mid, seg = li[okm], ri[okm], mid[okm], seg[okm]
            okm = (mid < l1[li]) & (mid < r1[ri])
            li, ri, seg = L[li[okm]], R[ri[okm]], seg[okm]
            if axis == 0:
                side = dzs[iz[li]]
                di = 0.5 * dxs[ix[li]]
                dj = 0.5 * dxs[ix[ri]]
            else:
                side = dxs[ix[li]]
                di = 0.5 * dzs[iz[li]]
                dj = 0.5 * dzs[iz[ri]]
            I.append(li)
            J.append(ri)
            A.append(seg * side)
            DI.append(di)
            DJ.append(dj)
        self.i = np.concatenate(I)
        self.j = np.concatenate(J)
        self.area = np.concatenate(A)
        self.di = np.concatenate(DI)
        self.dj = np.concatenate(DJ)
        self.vertical = np.zeros(len(self.i), bool)
        self.vertical[:len(I[0])] = True
        # free top surface of each column: first cell, if not covered (it always is the top)
        self.top = mesh.start[:-1]
        self.top_area = dxs[ix[self.top]] * dzs[iz[self.top]]


def _bern(x):
    x = np.asarray(x, float)
    out = np.ones_like(x)
    big = np.abs(x) > 1e-8
    xb = x[big]
    out[big] = xb / np.expm1(xb)
    return out


# --------------------------------------------------------------- activation
def active(models: Models, species, C, T, mat):
    """Electrically active concentration (SUPREM's solid-solubility clamp for B and P)."""
    if species not in DONORS and species not in ACCEPTORS:
        return np.zeros_like(C)
    ss = models.solid_solubility(species, T)
    a = C.copy()
    if ss:
        b = 0.90
        p = ss * (1.0 - b)
        aa = ss - p * math.log(p)
        hi = C > ss
        a[hi] = aa + p * np.log(C[hi] - b * ss)
    a[~np.isin(mat, SEMI)] = 0.0
    return a


def electrons(models, fields, mesh, T):
    """n/ni (charge neutrality) in silicon and poly; 1 elsewhere."""
    net = np.zeros(mesh.n)
    for s, C in fields.items():
        z = DONORS.get(s, 0) or ACCEPTORS.get(s, 0)
        if z:
            net += z * active(models, s, C, T, mesh.mat)
    ni = np.where(mesh.mat == "poly", models.ni("poly", T), models.ni("silicon", T))
    half = 0.5 * net
    n = half + np.sqrt(half * half + ni * ni)
    eta = np.where(np.isin(mesh.mat, SEMI), n / ni, 1.0)
    return eta


# ---------------------------------------------------------------- the solver
class Diffuser:
    def __init__(self, mesh: ColumnMesh, models: Models, *, log=print):
        self.mesh = mesh
        self.models = models
        self.log = log
        self.conn = Connectivity(mesh)
        self.vol = mesh.volume()
        # line preconditioner: vertical neighbours inside a column
        self.vert_i = self.conn.i[self.conn.vertical]
        # material bookkeeping, fixed for this mesh
        self.mats = list(np.unique(mesh.mat))
        self.mat_sel = {mt: np.nonzero(mesh.mat == mt)[0] for mt in self.mats}
        code = np.searchsorted(self.mats, mesh.mat)
        ci, cj = code[self.conn.i], code[self.conn.j]
        self.same = ci == cj
        self.semi_face = self.same & np.isin(mesh.mat[self.conn.i], SEMI)
        self.pair_sel = {}
        for a_, b_ in set(zip(ci[~self.same].tolist(), cj[~self.same].tolist())):
            self.pair_sel[(self.mats[a_], self.mats[b_])] = np.nonzero((ci == a_) & (cj == b_))[0]
        self.last_dt = None
        # species (None: every species) -> [(from cells, to cells, g um^3/s)]: one-way
        # couplings, used by the oxidation emulation (lattice advection, interface uptake)
        self.sinks: dict = {}
        self.blocked_faces = None   # face indices whose segregation flux is switched off
        self.watch = slice(None)    # cells whose change sets the time step
        self._patterns = {}

    def diffusivity(self, species, T, eta, enhance=None):
        """Cell diffusivity (um^2/s)."""
        D = np.zeros(self.mesh.n)
        for mat, sel in self.mat_sel.items():
            terms, _ = self.models.diff_terms(species, mat, T)
            if not terms:
                continue
            e = eta[sel]
            d = sum(v * e ** p for p, v in terms.items())
            D[sel] = d * CM2_UM2
        if enhance is not None:
            D *= enhance
        return D

    def matrix(self, species, T, eta, dt, enhance=None):
        """Backward-Euler matrix A (C_new) = V/dt C_old for one species."""
        m, c = self.mesh, self.conn
        D = self.diffusivity(species, T, eta, enhance)
        z = DONORS.get(species, 0) or ACCEPTORS.get(species, 0)
        same = self.same
        # within one material: harmonic D over the two half cells, SG drift in semiconductors
        Dface = np.where((D[c.i] > 0) & (D[c.j] > 0),
                         (c.di + c.dj) / (c.di / np.maximum(D[c.i], 1e-300) + c.dj / np.maximum(D[c.j], 1e-300)), 0.0)
        g = Dface * c.area / (c.di + c.dj)
        du = np.where(self.semi_face & (z != 0), z * (np.log(eta[c.j]) - np.log(eta[c.i])), 0.0)
        # flux i->j = g [B(du) C_i - B(-du) C_j]
        a_ii = np.where(same, g * _bern(du), 0.0)
        a_ij = np.where(same, -g * _bern(-du), 0.0)
        a_jj = np.where(same, g * _bern(-du), 0.0)
        a_ji = np.where(same, -g * _bern(du), 0.0)
        # between materials: h (C_i - C_j / m) in series with the half cells
        diff = ~same
        if diff.any():
            mm = np.ones(len(c.i))
            hh = np.zeros(len(c.i))
            for (a_, b_), sel in self.pair_sel.items():
                mseg, h = self.models.segregation(species, a_, b_, T)
                if mseg is not None and h > 0:
                    mm[sel], hh[sel] = mseg, h * 1e4      # cm/s -> um/s
            Di = np.maximum(D[c.i], 1e-300)
            Dj = np.maximum(D[c.j], 1e-300)
            res = 1.0 / np.maximum(hh, 1e-300) + c.di / Di + c.dj / (Dj * mm)
            gs = np.where(diff & (hh > 0) & (D[c.i] > 0) & (D[c.j] > 0), c.area / res, 0.0)
            if self.blocked_faces is not None:
                gs[self.blocked_faces] = 0.0   # replaced by the moving-interface uptake
            a_ii += np.where(diff, gs, 0.0)
            a_ij += np.where(diff, -gs / mm, 0.0)
            a_jj += np.where(diff, gs / mm, 0.0)
            a_ji += np.where(diff, -gs, 0.0)
        n = m.n
        rows = np.concatenate([c.i, c.i, c.j, c.j])
        cols = np.concatenate([c.i, c.j, c.j, c.i])
        vals = np.concatenate([a_ii, a_ij, a_jj, a_ji])
        diag = self.vol / dt
        # free surface: out-diffusion to the gas (gas concentration 0)
        top = c.top
        gas = np.zeros(n)
        for mat in np.unique(m.mat[top]):
            mseg, h = self.models.segregation(species, mat, "gas", T)
            if mseg is None or h <= 0:
                continue
            sel = top[m.mat[top] == mat]
            Dt = np.maximum(D[sel], 1e-300)
            res = 1.0 / (h * 1e4) + 0.5 * m.h[sel] / Dt
            gas[sel] = np.where(D[sel] > 0, c.top_area[np.searchsorted(top, sel)] / res, 0.0)
        for key in (None, species):
            # one-way couplings (moving oxidising interface): cell i loses g C_i to cell j
            # (j < 0: to nowhere; g < 0 with j < 0: inflow from outside)
            for entry in self.sinks.get(key, ()):
                si, sj, sg = entry[:3]
                if len(entry) > 3:
                    # uptake at the cell face, in series with the half cell: g = A u, and
                    # 1/g_eff = 1/g + h/(2 D A)
                    area = entry[3]
                    Ds = np.maximum(D[si], 1e-300)
                    sg = 1.0 / (1.0 / np.maximum(sg, 1e-300) + 0.5 * m.h[si] / (Ds * area))
                to = sj >= 0
                rows = np.concatenate([rows, si, sj[to]])
                cols = np.concatenate([cols, si, si[to]])
                vals = np.concatenate([vals, sg, -sg[to]])
        rows = np.concatenate([rows, np.arange(n)])
        cols = np.concatenate([cols, np.arange(n)])
        vals = np.concatenate([vals, np.broadcast_to(diag + gas, (n,))])
        return self._assemble(rows, cols, vals), D

    def _assemble(self, rows, cols, vals):
        """CSR from triplets; the sparsity pattern is fixed for this mesh, so the sorted
        structure and the scatter map are computed once per triplet layout."""
        n = self.mesh.n
        key = len(rows)
        pat = self._patterns.get(key)
        if pat is None:
            flat = rows.astype(np.int64) * n + cols
            uniq, inv = np.unique(flat, return_inverse=True)
            indptr = np.searchsorted(uniq // n, np.arange(n + 1)).astype(np.int64)
            pat = (inv, (uniq % n).astype(np.int64), indptr, len(uniq))
            self._patterns[key] = pat
        inv, indices, indptr, nnz = pat
        data = np.bincount(inv, weights=vals, minlength=nnz)
        return sp.csr_matrix((data, indices, indptr), shape=(n, n))

    def face_index(self, a, b):
        """Indices of the faces between cells a[k] and b[k] (either orientation)."""
        c = self.conn
        n = self.mesh.n
        key = np.minimum(c.i, c.j).astype(np.int64) * n + np.maximum(c.i, c.j)
        order = np.argsort(key)
        want = np.minimum(a, b).astype(np.int64) * n + np.maximum(a, b)
        pos = np.searchsorted(key[order], want)
        pos = np.minimum(pos, len(order) - 1)
        hit = key[order][pos] == want
        return order[pos[hit]]

    def _precond(self, A):
        """Exact solve of each column's tridiagonal part (all columns in one banded solve)."""
        n = A.shape[0]
        d = A.diagonal()
        i = self.vert_i
        up = np.zeros(n)
        lo = np.zeros(n)
        up[i + 1] = np.asarray(A[i, i + 1]).ravel()
        lo[i] = np.asarray(A[i + 1, i]).ravel()
        ab = np.vstack([up, d, lo])

        def apply(r):
            return solve_banded((1, 1), ab, r)
        return LinearOperator((n, n), matvec=apply)

    def _solve_stage(self, species, T, old_vec, dt_eff, rhs_fn, enhance, picard, guess):
        """Solve (V/dt_eff + K(C)) C = V/dt_eff * rhs_fn(s) for all species (Picard in n/ni)."""
        m = self.mesh
        new = {s: guess[s].copy() for s in species}
        eta = electrons(self.models, new, m, T)
        for it in range(picard):
            change = 0.0
            for s in species:
                A, _ = self.matrix(s, T, eta, dt_eff, enhance.get(s) if enhance else None)
                b = self.vol / dt_eff * rhs_fn(s)
                x, info = bicgstab(A, b, x0=new[s], M=self._precond(A), rtol=1e-10, maxiter=400)
                if info != 0:
                    raise RuntimeError(f"diffusion solve of {s} did not converge (info {info})")
                x = np.maximum(x, 0.0)
                change = max(change, float(np.abs(x - new[s]).max() / max(new[s].max(), 1.0)))
                new[s] = x
            eta_new = electrons(self.models, new, m, T)
            # converged when the field and D (functions of n/ni) no longer move
            if change < 1e-5 or float(np.abs(np.log(eta_new / eta)).max()) < 1e-4:
                break
            eta = eta_new
        return new

    def step(self, T, dt, enhance=None, picard=4):
        """One TR-BDF2 step (SUPREM-IV's scheme: trapezoid to t + g dt, then BDF2),
        g = 2 - sqrt(2). Returns the largest relative change."""
        m = self.mesh
        species = [s for s in m.fields if s in DONORS or s in ACCEPTORS]
        if not species:
            return 0.0
        old = {s: m.fields[s].copy() for s in species}
        g = 2.0 - math.sqrt(2.0)
        # trapezoid: (V/(g dt/2) + K*) C* = V/(g dt/2) C0 - K0 C0
        h1 = 0.5 * g * dt
        eta0 = electrons(self.models, old, m, T)
        k0 = {}
        for s in species:
            A, _ = self.matrix(s, T, eta0, h1, enhance.get(s) if enhance else None)
            k0[s] = A @ old[s] - self.vol / h1 * old[s]            # K0 C0
        mid = self._solve_stage(species, T, old, h1,
                                lambda s: old[s] - h1 / self.vol * k0[s], enhance, picard, old)
        # BDF2: (V + h2 K) C1 = V [C*/(g(2-g)) - (1-g)^2/(g(2-g)) C0], h2 = (1-g)/(2-g) dt
        h2 = (1.0 - g) / (2.0 - g) * dt
        c1, c0 = 1.0 / (g * (2.0 - g)), (1.0 - g) ** 2 / (g * (2.0 - g))
        new = self._solve_stage(species, T, old, h2, lambda s: c1 * mid[s] - c0 * old[s],
                                enhance, picard, mid)
        for s in species:
            m.fields[s] = new[s]
        w = self.watch
        return max(float(np.abs(new[s] - old[s])[w].max() / max(old[s][w].max(), 1.0)) for s in species)

    def anneal(self, T_of_t, duration, *, dt0=1e-2, max_change=0.05, enhance_fn=None):
        """Integrate over `duration` s; T_of_t(t) gives the temperature (K)."""
        t, dt, steps = 0.0, (self.last_dt or dt0), 0
        while t < duration - 1e-12:
            dt = min(dt, duration - t)
            T = T_of_t(t + dt)
            snapshot = {s: v.copy() for s, v in self.mesh.fields.items()}
            enh = enhance_fn(t, dt, T) if enhance_fn else None
            ch = self.step(T, dt, enh)
            if ch > 2 * max_change and dt > 1e-4:
                self.mesh.fields = snapshot
                dt *= 0.5
                continue
            t += dt
            steps += 1
            dt *= min(2.0, max(0.5, max_change / max(ch, 1e-12)))
            self.last_dt = dt
        return steps
