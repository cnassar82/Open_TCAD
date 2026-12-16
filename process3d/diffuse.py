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

from .columns import ColumnMesh, column_keys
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
        KEY, y_ref = column_keys(mesh)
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
            l0, l1 = pl * KEY + (mesh.y0[L] - y_ref), pl * KEY + (mesh.y1[L] - y_ref)
            r0, r1 = pr * KEY + (mesh.y0[R] - y_ref), pr * KEY + (mesh.y1[R] - y_ref)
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


_SEMI_MEMO = [None, None]


def _semi(mat):
    """isin(mat, SEMI), memoised for the last material array (one per mesh)."""
    if _SEMI_MEMO[0] is not mat:
        _SEMI_MEMO[0], _SEMI_MEMO[1] = mat, np.isin(mat, SEMI)
    return _SEMI_MEMO[1]


def _bern_pair(du):
    """(B(du), B(-du)), B(x) = x / (e^x - 1), from one evaluation: B(-|x|) = B(|x|) + |x|
    adds positive numbers (no cancellation in the small one)."""
    a = np.abs(du)
    bp = _bern(a)
    bn = bp + a
    pos = du > 0
    return np.where(pos, bp, bn), np.where(pos, bn, bp)


def _bern(x):
    x = np.asarray(x, float)
    out = np.ones_like(x)
    big = np.abs(x) > 1e-8
    xb = x[big]
    out[big] = xb / np.expm1(xb)
    return out


# --------------------------------------------------------------- activation
ACTIVE_FLUX = ("boron", "arsenic")   # SUPREM BAsblock_set: these diffuse as their active part
KB_EV = 8.617e-5


def _clamp(models, species, a, T):
    """SUPREM's solid-solubility clamp (smooth above 0.9 Css)."""
    ss = models.solid_solubility(species, T)
    if ss:
        b = 0.90
        p = ss * (1.0 - b)
        aa = ss - p * math.log(p)
        hi = a > ss
        a = a.copy()
        a[hi] = aa + p * np.log(a[hi] - b * ss)
    return a


def _cluster_k(models, mat, T):
    """Arsenic clustering K = Ctn.0 exp(Ctn.E / kT) (cm^3): active = C / (1 + (K n)^2)."""
    q = models.bulk.get(("arsenic", mat), {})
    if q.get("ctn.0", 0.0) <= 0:
        return 0.0
    return q["ctn.0"] * math.exp(q.get("ctn.e", 0.0) / (KB_EV * T))


def active(models: Models, species, C, T, mat, n=None, kin=None):
    """Electrically active concentration: SUPREM's solid-solubility clamp for B and P;
    arsenic first loses its clusters, C / (1 + (Ctn n)^2) (n: electrons, cm^-3; needed
    for arsenic with Ctn cards, else clusters are ignored). kin: species -> function
    (a_eq, C) -> a of the activation kinetics in the current time-step stage."""
    if species not in DONORS and species not in ACCEPTORS:
        return np.zeros_like(C)
    a = np.asarray(C, float).copy()
    if species == "arsenic" and n is not None:
        for m in SEMI:
            K = _cluster_k(models, m, T)
            if K > 0:
                sel = mat == m
                a[sel] = a[sel] / (1.0 + (K * n[sel]) ** 2)
    a = _clamp(models, species, a, T)
    if kin and species in kin:
        a = kin[species](a, np.asarray(C, float))
    a[~_semi(mat)] = 0.0
    return a


# ------------------------------------------------------- activation kinetics
STATE = "active_{}"     # mesh field: the stored active concentration of a species


def act_kinetics(models, species):
    """(tau.0 s, tau.E eV, threshold cm^-3) of the activation kinetics of a species in
    silicon (SUPREM act.tau.0 / act.tau.E / act.thresh), or None when off."""
    q = models.bulk.get((species, "silicon"), {})
    t0 = q.get("act.tau.0", 0.0)
    if not t0 > 0:
        return None
    return t0, q.get("act.tau.e", 0.0), q.get("act.thresh", 0.0)


class Activation:
    """SUPREM-IV's activation kinetics (diffuse/active.c transient_activation), for the
    species with act.tau.0 > 0 in silicon. Each species keeps its active concentration
    from the end of the previous step in a mesh field (STATE); an implant does not raise
    it, so freshly implanted dopant above act.thresh starts inactive. In a step from the
    stored state, with s = max(active - thresh, 0) and g = 1 - exp(-elapsed / tau),
    tau = act.tau.0 exp(act.tau.E / kT):
        cap = thresh + s(elapsed),  ds/dt = (s_eq - s) / tau, s_eq linear in time from
              the stored state to the current iterate, integrated exactly (SUPREM
              freezes s_eq at the stored state: first order in dt)
        activating cells: a = smooth-min(a_eq(C), cap)   (softplus, width 1 % of cap)
        deactivating cells (s_prev > s_eq_old): a = min(cap / C_old, 1) C with SUPREM's
              frozen cap thresh + s_prev + (s_eq_old - s_prev) g, g = 1 - exp(-elapsed/tau).
    elapsed is 0 at the old state, the stage length in the trapezoid stage and the full
    step in the BDF2 stage, as in SUPREM."""

    def __init__(self, models, mesh, species, T0):
        self.si = mesh.mat == "silicon"
        self.data = {}
        for s in species:
            k = act_kinetics(models, s)
            if k is None:
                continue
            key = STATE.format(s)
            if key not in mesh.fields:
                mesh.fields[key] = np.zeros(mesh.n)      # SUPREM: a new field starts at 1
            C_old = mesh.fields[s].copy()
            th = k[2]
            a_eq = active(models, s, C_old, T0, mesh.mat)
            s_prev = np.maximum(mesh.fields[key] - th, 0.0)
            s_old = np.maximum(a_eq - th, 0.0)
            self.data[s] = (k, th, s_prev, s_old, s_prev > s_old, C_old)

    def __bool__(self):
        return bool(self.data)

    def at(self, elapsed, T):
        """species -> (a_eq, C) -> a at `elapsed` s into the step, temperature T."""
        out = {}
        for s, (k, th, s_prev, s_old, deact, C_old) in self.data.items():
            tau = k[0] * math.exp(k[1] / (KB_EV * T))
            x = elapsed / tau
            E = math.exp(-x)
            phi = -math.expm1(-x) / x if x > 1e-12 else 1.0
            g = 1.0 - E
            cap_de = th + s_prev + (s_old - s_prev) * g
            f_de = np.divide(np.minimum(cap_de, C_old), C_old, out=np.zeros_like(C_old), where=C_old > 0)
            si, de = self.si, deact

            def fn(a_eq, C, f_de=f_de, si=si, de=de, E=E, phi=phi, th=th, s_prev=s_prev,
                   s_old=s_old):
                # ds/dt = (s_eq - s)/tau with s_eq linear in time from the stored state to
                # the current iterate, integrated exactly (second order in the step;
                # SUPREM's frozen cap, s_eq = s_eq_old over the step, is first order)
                s_new = np.maximum(a_eq - th, 0.0)
                s_t = np.maximum(s_new + (s_prev - s_old) * E - (s_new - s_old) * phi, 0.0)
                cap = th + s_t
                w = 0.01 * cap + 1.0
                a = cap - w * np.logaddexp(0.0, (cap - a_eq) / w)
                a = np.where(de, f_de * C, a)
                a = np.clip(a, 0.0, C)
                return np.where(si, a, a_eq)
            out[s] = fn
        return out

    def store(self, models, mesh, T, elapsed):
        kin = self.at(elapsed, T)
        for s in self.data:
            mesh.fields[STATE.format(s)] = active(models, s, mesh.fields[s], T, mesh.mat, kin=kin)


def _neutral(net, ni):
    # n/ni = h + sqrt(h^2 + 1), h = net / 2ni, without cancellation for p-type (h << -1)
    h = 0.5 * net / ni
    a = np.abs(h) + np.hypot(h, 1.0)          # n/ni for n-type, p/ni for p-type
    return np.where(h >= 0.0, a, 1.0 / a)


def electrons(models, fields, mesh, T, kin=None):
    """n/ni (charge neutrality) in silicon and poly; 1 elsewhere. Arsenic clusters depend
    on n: the neutral n is then the root of n = n_cn(net(n)), found by bisection in log n
    (the right side decreases with n, so the root is unique)."""
    ni = np.where(mesh.mat == "poly", models.ni("poly", T), models.ni("silicon", T))
    semi = _semi(mesh.mat)
    clusters = "arsenic" in fields and any(_cluster_k(models, m, T) > 0 for m in SEMI)

    def eta_of(n):
        net = np.zeros(mesh.n)
        for s, C in fields.items():
            z = DONORS.get(s, 0) or ACCEPTORS.get(s, 0)
            if z:
                net += z * active(models, s, C, T, mesh.mat, n, kin)
        return _neutral(net, ni)

    if not clusters:
        return np.where(semi, eta_of(None), 1.0)
    # bracket in x = ln n: all arsenic clustered (active 0) .. none clustered; f(x) =
    # ln n_cn(net(e^x)) - x decreases, f(lo) >= 0 >= f(hi). Illinois regula falsi.
    def f_of(x):
        return np.log(eta_of(np.exp(x)) * ni) - x
    lo = np.log(_neutral_without(models, fields, mesh, T, ni, kin) * ni)
    hi = np.log(eta_of(None) * ni)
    lo, hi = np.minimum(lo, hi), np.maximum(lo, hi)
    flo, fhi = f_of(lo), f_of(hi)
    x = 0.5 * (lo + hi)
    side = np.zeros(mesh.n)
    for _ in range(100):
        width = hi - lo
        if float(width.max()) < 1e-10:
            break
        den = flo - fhi
        x = np.where(den > 1e-300, (lo * (-fhi) + hi * flo) / np.where(den > 1e-300, den, 1.0),
                     0.5 * (lo + hi))
        x = np.clip(x, lo, hi)
        fx = f_of(x)
        if float(np.abs(fx).max()) < 1e-12:
            break
        up = fx > 0                                   # root above x
        # Illinois: halve the stale end's value when the same end is kept twice
        fhi = np.where(up & (side > 0), 0.5 * fhi, fhi)
        flo = np.where(~up & (side < 0), 0.5 * flo, flo)
        lo, flo = np.where(up, x, lo), np.where(up, fx, flo)
        hi, fhi = np.where(up, hi, x), np.where(up, fhi, fx)
        side = np.where(up, 1.0, -1.0)
    return np.where(semi, np.exp(x) / ni, 1.0)


def _neutral_without(models, fields, mesh, T, ni, kin=None):
    """n/ni with the arsenic taken as fully clustered (no active arsenic)."""
    net = np.zeros(mesh.n)
    for s, C in fields.items():
        z = DONORS.get(s, 0) or ACCEPTORS.get(s, 0)
        if z and s != "arsenic":
            net += z * active(models, s, C, T, mesh.mat, kin=kin)
    return _neutral(net, ni)


def active_ratio(models, species, C, T, mesh, eta, kin=None):
    """active / chemical per cell (1 where C ~ 0: the limit of a dilute profile)."""
    ni = np.where(mesh.mat == "poly", models.ni("poly", T), models.ni("silicon", T))
    Cf = np.maximum(C, 1.0)
    a = active(models, species, Cf, T, mesh.mat, eta * ni, kin)
    r = np.where(_semi(mesh.mat), a / Cf, 1.0)
    return np.clip(r, 0.0, 1.0)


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
        # fixed face data per subset: same-material faces (harmonic D, SG drift) and
        # material-interface faces (segregation)
        c = self.conn
        fs, fd = np.nonzero(self.same)[0], np.nonzero(~self.same)[0]
        self._fs, self._fd = fs, fd
        self._s = (c.i[fs], c.j[fs], c.di[fs], c.dj[fs], c.area[fs], self.semi_face[fs])
        self._d = (c.i[fd], c.j[fd], c.di[fd], c.dj[fd], c.area[fd])
        self._pair_d = {k: np.searchsorted(fd, v) for k, v in self.pair_sel.items()}
        n = mesh.n
        i_s, j_s, i_d, j_d = self._s[0], self._s[1], self._d[0], self._d[1]
        ar = np.arange(n)
        self._base_rows = np.concatenate([i_s, i_s, j_s, j_s, i_d, i_d, j_d, j_d, ar]).astype(np.int64)
        self._base_cols = np.concatenate([i_s, j_s, j_s, i_s, i_d, j_d, j_d, i_d, ar]).astype(np.int64)
        self.last_dt = None
        # species (None: every species) -> [(from cells, to cells, g um^3/s)]: one-way
        # couplings, used by the oxidation emulation (lattice advection, interface uptake)
        self.sinks: dict = {}
        self.blocked_faces = None   # face indices whose segregation flux is switched off
        self.watch = slice(None)    # cells whose change sets the time step
        self.supersat = None        # OED: C_I/C_I* - 1 per cell (silicon), or None
        self._patterns = {}
        self._kin = None            # activation kinetics of the current stage (Activation.at)

    def diffusivity(self, species, T, eta, enhance=None):
        """Cell diffusivity (um^2/s). With self.supersat (OED, silicon): the interstitial
        part of every charge state scales with C_I/C_I* = 1 + s and the vacancy part with
        C_V/C_V* = 1/(1 + s) (I-V recombination equilibrium), so vacancy-dominated n+
        phosphorus (Dvm, Dvmm) is retarded; a card Fi= overrides the split (SUPREM)."""
        D = np.zeros(self.mesh.n)
        for mat, sel in self.mat_sel.items():
            terms, fi = self.models.diff_terms(species, mat, T)
            if not terms:
                continue
            e = eta[sel]
            if self.supersat is not None and mat == "silicon":
                s = self.supersat[sel]
                fI, fV = 1.0 + s, 1.0 / (1.0 + s)
                if fi is not None:
                    d = sum(v * e ** p for p, v in terms.items()) * (fi * fI + (1 - fi) * fV)
                else:
                    di, dv = self.models.diff_terms_iv(species, mat, T)
                    d = sum(v * fI * e ** p for p, v in di.items()) \
                        + sum(v * fV * e ** p for p, v in dv.items())
            else:
                d = sum(v * e ** p for p, v in terms.items())
            D[sel] = d * CM2_UM2
        if enhance is not None:
            D *= enhance
        return D

    def matrix(self, species, T, eta, dt, enhance=None, conc=None):
        """Backward-Euler matrix A (C_new) = V/dt C_old for one species. conc: the current
        iterate of this species; boron and arsenic then diffuse as their active part
        (SUPREM BAsblock_set: precipitated / clustered dopant does not move), linearised
        as active = r C with r from conc."""
        m, c = self.mesh, self.conn
        D = self.diffusivity(species, T, eta, enhance)
        r = None
        if conc is not None and species in ACTIVE_FLUX:
            r = active_ratio(self.models, species, conc, T, m, eta, self._kin)
            if r.min() >= 1.0 - 1e-12:
                r = None
        z = DONORS.get(species, 0) or ACCEPTORS.get(species, 0)
        tiny = 1e-300
        # within one material: harmonic D over the two half cells, SG drift in semiconductors
        i_s, j_s, di_s, dj_s, ar_s, semi_s = self._s
        Di, Dj = D[i_s], D[j_s]
        g = np.where((Di > 0) & (Dj > 0),
                     ar_s / (di_s / np.maximum(Di, tiny) + dj_s / np.maximum(Dj, tiny)), 0.0)
        if z != 0:
            le = np.log(eta)
            du = np.where(semi_s, z * (le[j_s] - le[i_s]), 0.0)
            Bp, Bm = _bern_pair(du)
        else:
            Bp = Bm = np.ones(len(i_s))
        # flux i->j = g [B(du) a_i - B(-du) a_j], a = r C (active part)
        gi, gj = g * Bp, g * Bm
        if r is not None:
            gi, gj = gi * r[i_s], gj * r[j_s]
        # between materials: h (C_i - C_j / m) in series with the half cells
        i_d, j_d, di_d, dj_d, ar_d = self._d
        nd = len(i_d)
        if nd:
            mm = np.ones(nd)
            hh = np.zeros(nd)
            for pair, sel in self._pair_d.items():
                mseg, h = self.models.segregation(species, *pair, T)
                if mseg is not None and h > 0:
                    mm[sel], hh[sel] = mseg, h * 1e4      # cm/s -> um/s
            Dd_i, Dd_j = D[i_d], D[j_d]
            res = (1.0 / np.maximum(hh, tiny) + di_d / np.maximum(Dd_i, tiny)
                   + dj_d / (np.maximum(Dd_j, tiny) * mm))
            gs = np.where((hh > 0) & (Dd_i > 0) & (Dd_j > 0), ar_d / res, 0.0)
            if self.blocked_faces is not None and len(self.blocked_faces):
                # replaced by the moving-interface uptake
                bf = np.asarray(self.blocked_faces)
                pos = np.minimum(np.searchsorted(self._fd, bf), nd - 1)
                gs[pos[self._fd[pos] == bf]] = 0.0
            gm = gs / mm
        else:
            gs = gm = np.zeros(0)
        n = m.n
        diag = self.vol / dt
        # free surface: out-diffusion to the gas (gas concentration 0)
        top = c.top
        gas = np.zeros(n)
        for mat in np.unique(m.mat[top]):
            mseg, h = self.models.segregation(species, mat, "gas", T)
            if mseg is None or h <= 0:
                continue
            sel = top[m.mat[top] == mat]
            Dt = np.maximum(D[sel], tiny)
            res = 1.0 / (h * 1e4) + 0.5 * m.h[sel] / Dt
            gas[sel] = np.where(D[sel] > 0, c.top_area[np.searchsorted(top, sel)] / res, 0.0)
        vals = [gi, -gj, gj, -gi, gs, -gm, gm, -gs, np.broadcast_to(diag + gas, (n,))]
        srows, scols = [], []
        for key in (None, species):
            # one-way couplings (moving oxidising interface): cell i loses g C_i to cell j
            # (j < 0: to nowhere; g < 0 with j < 0: inflow from outside)
            for entry in self.sinks.get(key, ()):
                si, sj, sg = entry[:3]
                if len(entry) > 3:
                    # uptake at the cell face g = A u, fed through the half cell (length
                    # d = h/2) by diffusion and the lattice flow w toward the interface.
                    # Exact steady advection-diffusion over the half cell, P = w d / D:
                    #   A / g_eff = (1 - e^-P) / w + e^-P A / g
                    # P -> 0: d/D + A/g (pure diffusion in series); D -> 0: g_eff = A w
                    area = entry[3]
                    w = entry[4] if len(entry) > 4 else np.zeros(len(si))
                    Ds = np.maximum(D[si], tiny)
                    dh = 0.5 * m.h[si]
                    P = w * dh / Ds
                    eP = np.exp(-np.minimum(P, 700.0))
                    lead = np.where(w > 0, -np.expm1(-np.minimum(P, 700.0)) / np.maximum(w, tiny),
                                    dh / Ds)
                    # no uptake stays none (e^-P underflows for P > ~690: eP A / tiny is then
                    # finite and would make a sink of A w)
                    sg = np.where(sg > 0, area / (lead + eP * area / np.maximum(sg, tiny)), 0.0)
                to = sj >= 0
                srows += [si, sj[to]]
                scols += [si, si[to]]
                vals += [sg, -sg[to]]
        return self._assemble(srows, scols, np.concatenate(vals)), D


    def _assemble(self, srows, scols, vals):
        """CSR from the fixed base triplets (faces, diagonal) followed by the one-way
        couplings (srows, scols). The sorted structure and the scatter map are computed
        once per coupling layout; the layout is compared exactly (the couplings are a
        small part)."""
        n = self.mesh.n
        sr = np.concatenate(srows).astype(np.int64) if srows else np.zeros(0, np.int64)
        sc = np.concatenate(scols).astype(np.int64) if scols else np.zeros(0, np.int64)
        sflat = sr * n + sc
        pat = self._patterns.get(len(sflat))
        if pat is None or not np.array_equal(pat[4], sflat):
            flat = np.concatenate([self._base_rows * n + self._base_cols, sflat])
            uniq, inv = np.unique(flat, return_inverse=True)
            indptr = np.searchsorted(uniq // n, np.arange(n + 1)).astype(np.int64)
            pat = (inv, (uniq % n).astype(np.int64), indptr, len(uniq), sflat)
            self._patterns[len(sflat)] = pat
        inv, indices, indptr, nnz, _ = pat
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

    DT_MIN = 1e-4        # s: below this a step is accepted as is
    REL_ERR = 1e-2       # TR-BDF2 local error bound, relative ...
    ABS_ERR = 1e10       # ... and absolute (cm^-3), RMS over the watched cells (SUPREM)
    lte = 0.0
    UNDERSHOOT = 1e-3
    PICARD_LOOSE = 1e-3    # negative values beyond this fraction of the maximum: step too long

    def _solve_stage(self, species, T, old_vec, dt_eff, rhs_fn, enhance, picard, guess):
        """Solve (V/dt_eff + K(C)) C = V/dt_eff * rhs_fn(s) for all species (Picard in n/ni).
        Returns (C, ok): ok is False if the last Picard update still moved C by more than
        PICARD_LOOSE (relative) or a solution undershot below zero by more than UNDERSHOOT
        (the caller then shortens the step; small negatives are round-off and clipped).
        A stage between the strict and the loose Picard tolerance is accepted: it changed
        the SUPREM comparisons by < 0.1 % while rejecting it doubled the steps."""
        m = self.mesh
        new = {s: guess[s].copy() for s in species}
        eta = electrons(self.models, new, m, T, self._kin)
        ok = False
        under = False
        for it in range(picard):
            change = 0.0
            under = False            # judged on the last iterate: an early undershoot may settle
            for s in species:
                A, _ = self.matrix(s, T, eta, dt_eff, enhance.get(s) if enhance else None,
                                   conc=new[s])
                b = self.vol / dt_eff * rhs_fn(s)
                x, info = bicgstab(A, b, x0=new[s], M=self._precond(A), rtol=1e-10, maxiter=400)
                if info != 0:
                    raise RuntimeError(f"diffusion solve of {s} did not converge (info {info})")
                under |= bool(-x.min() > self.UNDERSHOOT * max(float(x.max()), 1.0))
                x = np.maximum(x, 0.0)
                change = max(change, float(np.abs(x - new[s]).max() / max(new[s].max(), 1.0)))
                new[s] = x
            eta_new = electrons(self.models, new, m, T, self._kin)
            # converged when the field and D (functions of n/ni) no longer move
            if change < 1e-5 or float(np.abs(np.log(eta_new / eta)).max()) < 1e-4:
                ok = True
                break
            eta = eta_new
        ok = ok or change < self.PICARD_LOOSE
        return new, ok and not under

    def step(self, T, dt, enhance=None, picard=4, T_stages=None):
        """One TR-BDF2 step (SUPREM-IV's scheme: trapezoid to t + g dt, then BDF2),
        g = 2 - sqrt(2). T_stages: (T(t), T(t + g dt), T(t + dt)) on a ramp (default T at
        every stage). Returns (largest relative change, ok); ok False asks the caller to
        retry a shorter step (Picard not converged, or an undershoot below zero)."""
        m = self.mesh
        species = [s for s in m.fields if s in DONORS or s in ACCEPTORS]
        if not species:
            return 0.0, True
        T0, Tg, T1 = T_stages or (T, T, T)
        old = {s: m.fields[s].copy() for s in species}
        g = 2.0 - math.sqrt(2.0)
        # trapezoid: (V/(g dt/2) + K*) C* = V/(g dt/2) C0 - K0 C0
        h1 = 0.5 * g * dt
        act = Activation(self.models, m, species, T0)
        self._kin = act.at(0.0, T0) if act else None
        eta0 = electrons(self.models, old, m, T0, self._kin)
        k0 = {}
        for s in species:
            A, _ = self.matrix(s, T0, eta0, h1, enhance.get(s) if enhance else None, conc=old[s])
            k0[s] = A @ old[s] - self.vol / h1 * old[s]            # K0 C0
        if act:
            self._kin = act.at(g * dt, Tg)
        mid, ok1 = self._solve_stage(species, Tg, old, h1,
                                     lambda s: old[s] - h1 / self.vol * k0[s], enhance, picard, old)
        # BDF2: (V + h2 K) C1 = V [C*/(g(2-g)) - (1-g)^2/(g(2-g)) C0], h2 = (1-g)/(2-g) dt
        h2 = (1.0 - g) / (2.0 - g) * dt
        c1, c0 = 1.0 / (g * (2.0 - g)), (1.0 - g) ** 2 / (g * (2.0 - g))
        if act:
            self._kin = act.at(dt, T1)
        new, ok2 = self._solve_stage(species, T1, old, h2, lambda s: c1 * mid[s] - c0 * old[s],
                                     enhance, picard, mid)
        for s in species:
            m.fields[s] = new[s]
        w = self.watch
        ch = max(float(np.abs(new[s] - old[s])[w].max() / max(old[s][w].max(), 1.0)) for s in species)
        # embedded TR-BDF2 error estimate (Hosea & Shampine 1996), the stage slopes from
        # the stage equations themselves: f0 = -K0 C0 / V, f* = (C* - C0)/h1 - f0,
        # f1 = (C1 - c1 C* + c0 C0)/h2;  LTE = 2 k dt (f0/g - f*/(g(1-g)) + f1/(1-g))
        kk = (-3 * g * g + 4 * g - 2) / (12 * (2 - g))
        nm2, cnt = 0.0, 0
        for s in species:
            f0 = -k0[s] / self.vol
            fs = (mid[s] - old[s]) / h1 - f0
            f1 = (new[s] - c1 * mid[s] + c0 * old[s]) / h2
            lte = 2 * kk * dt * (f0 / g - fs / (g * (1 - g)) + f1 / (1 - g))
            scale = self.REL_ERR * np.maximum(np.abs(new[s]), np.abs(old[s])) + self.ABS_ERR
            e = (lte / scale)[w]
            nm2 += float(e @ e)
            cnt += e.size
        self.lte = math.sqrt(nm2 / max(cnt, 1))
        if act:
            # the activation change counts toward the step size (4x looser than the
            # concentrations': its integration is second order; measured 2026-12-16, B 5e15
            # 900 C: profile within 3 % of the dt -> 0 limit at the default max_change)
            prev = {s_: m.fields[STATE.format(s_)].copy() for s_ in act.data}
            act.store(self.models, m, T1, dt)
            for s_, a0 in prev.items():
                a1 = m.fields[STATE.format(s_)]
                # local scale: the activation front sits near the threshold, far below
                # the profile maximum
                scale = np.maximum(np.maximum(a0, a1), max(act.data[s_][1], 1.0))
                ch = max(ch, 0.25 * float((np.abs(a1 - a0) / scale)[w].max()))
        self._kin = None
        return ch, ok1 and ok2

    def anneal(self, T_of_t, duration, *, dt0=1e-2, max_change=0.05, enhance_fn=None):
        """Integrate over `duration` s; T_of_t(t) gives the temperature (K)."""
        t, dt, steps = 0.0, (self.last_dt or dt0), 0
        g = 2.0 - math.sqrt(2.0)
        while t < duration - 1e-12:
            dt = min(dt, duration - t)
            T = T_of_t(t + dt)
            stages = (T_of_t(t), T_of_t(t + g * dt), T)
            snapshot = {s: v.copy() for s, v in self.mesh.fields.items()}
            enh = enhance_fn(t, dt, T) if enhance_fn else None
            try:
                ch, ok = self.step(T, dt, enh, T_stages=stages)
            except RuntimeError:
                if dt <= self.DT_MIN:
                    raise
                ch, ok = np.inf, False
            k_lte = (0.9 / self.lte) ** (1.0 / 3.0) if self.lte > 0 else 2.0
            if (ch > 2 * max_change or not ok or k_lte < 0.5) and dt > self.DT_MIN:
                self.mesh.fields = snapshot
                dt *= 0.5 if k_lte >= 0.5 else max(0.2, k_lte)
                continue
            t += dt
            steps += 1
            dt *= min(2.0, max(0.5, min(max_change / max(ch, 1e-12), k_lte)))
            self.last_dt = dt
        return steps
