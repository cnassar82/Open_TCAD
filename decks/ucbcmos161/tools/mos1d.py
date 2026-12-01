"""1D MOS electrostatics on a SUPREM channel profile: threshold shift with source-body bias.

Poisson in the silicon (Boltzmann; holes at the body Fermi level, electrons at the source level
Vsb above it), solved for a given surface potential; Vg = Vfb + psi_s + Q_s / Cox (the offset Vfb
does not enter shifts).  Vt(Vsb) is the gate voltage at a fixed inversion charge.  Used for fast
1D screening of process variants against the measured body effect (decks/ucbcmos161).
"""
import numpy as np

Q, KT, NI = 1.602e-19, 0.025852, 1.0e10
EPS_SI, EPS_OX = 11.7 * 8.854e-14, 3.9 * 8.854e-14


def solve(y_cm, N, psi_s, vsb):
    """psi(y) (V, relative to the neutral bulk) with psi(0) = psi_s; N = Nd - Na (cm-3)"""
    n_y = len(y_cm)
    psi_b = KT * np.arcsinh(N[-1] / (2 * NI))              # bulk neutrality
    psi = psi_b + (psi_s - psi_b) * np.exp(-y_cm / 2e-5)
    h = np.diff(y_cm)
    for _ in range(200):
        n = NI * np.exp((psi - vsb) / KT); p = NI * np.exp(-psi / KT)
        rho = Q * (p - n + N); drho = -Q * (n + p) / KT
        F = np.zeros(n_y); J = np.zeros((3, n_y))
        hl, hr = h[:-1], h[1:]; hm = 0.5 * (hl + hr)
        F[1:-1] = EPS_SI * ((psi[2:] - psi[1:-1]) / hr - (psi[1:-1] - psi[:-2]) / hl) + rho[1:-1] * hm
        J[1, 1:-1] = -EPS_SI * (1 / hr + 1 / hl) + drho[1:-1] * hm
        J[0, 2:] = EPS_SI / hr; J[2, :-2] = EPS_SI / hl
        J[1, 0] = J[1, -1] = 1.0
        F[0] = psi[0] - psi_s; F[-1] = psi[-1] - psi_b
        from scipy.linalg import solve_banded
        d = solve_banded((1, 1), J, -F)
        step = np.clip(d, -0.2, 0.2); psi += step
        if np.abs(step).max() < 1e-9:
            break
    return psi


def surface(y_cm, N, psi_s, vsb):
    psi = solve(y_cm, N, psi_s, vsb)
    n = NI * np.exp((psi - vsb) / KT)
    p = NI * np.exp(-psi / KT)
    qs = -Q * np.trapezoid(p - n + N, y_cm)                   # gate charge = - silicon charge (C/cm2)
    ninv = np.trapezoid(n, y_cm)
    return qs, ninv


def vt(y_um, N, vsb, tox_cm=8.2e-7, ninv=3e11):
    """gate voltage relative to the source (minus Vfb) at an inversion charge ninv (cm-2), body at -vsb"""
    y = np.asarray(y_um) * 1e-4
    cox = EPS_OX / tox_cm
    lo, hi = 0.0, 3.0 + vsb
    for _ in range(60):
        ps = 0.5 * (lo + hi)
        qs, ni = surface(y, N, ps, vsb)
        if ni < ninv: lo = ps
        else: hi = ps
    qs, _ = surface(y, N, ps, vsb)
    return ps + qs / cox - vsb     # body-referenced Vg = Vfb + psi_s + Qg / Cox; minus vsb: source-referenced


def body_shifts(y_um, N, vsbs=(0, 1, 2, 3), **kw):
    v = [vt(y_um, N, s, **kw) for s in vsbs]
    return [x - v[0] for x in v]


def cv(y_um, N, vfb, tox_cm=8.2e-7, psi_range=(-0.6, 1.4), n_pts=161):
    """quasi-static C-V (no poly depletion): Vg(psi_s), Qg(psi_s) -> C = dQg/dVg in fF/um2"""
    y = np.asarray(y_um) * 1e-4
    cox = EPS_OX / tox_cm
    psi_b = KT * np.arcsinh(N[-1] / (2 * NI))
    ps = psi_b + np.linspace(*psi_range, n_pts)
    qg = np.array([surface(y, N, p, 0.0)[0] for p in ps])
    vg = vfb + ps + qg / cox
    c = np.gradient(qg, vg) * 1e7
    return vg, c
