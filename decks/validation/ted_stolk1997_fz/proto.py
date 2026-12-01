#!/usr/bin/env python3
"""TED of an implanted B profile in float-zone Si: Stolk et al., JAP 81, 6031 (1997), Fig. 1 (30 keV B,
1.5e14 cm-2, 800 C, 35 min; SIMS and carrier profiles).  1D prototype of the model to port to SUPREM.

Species: mobile substitutional B_s, clustered B_c (immobile, inactive), free I, I stored in {311} C.
    C(t=0)  = n_plus x (as-implanted B profile shape) x dose      (+1 model; Stolk Fig. 7: +1 ... +1.4)
    dC/dt   = -K311 C,  K311 = 0.024/s at 815 C, Ea 3.8 eV          (Stolk Figs. 5-6, Eaglesham Fig. 4b)
    dI/dt   = D_I d2I/dx2 + K311 C - n_cl dB_c/dt                    (FZ: no traps; I = I* at the surface)
    dB_c/dt = 4 pi a_c D_B B_s^2  (B_s > B_th)                        (Stolk eq. 6b, a_c = 0.5 A)
    D_B     = (Dix + Dip p/ni) [(1 - Fi) + Fi I/I*]
D_I, I*, Dix, Dip, Fi: SUPREM-IV defaults.  Electrically active = B_s.

    python3 decks/validation/ted_stolk1997_fz/proto.py [--nplus 1] [--ac 0.5] [--no-cluster] [--plot]
"""
import argparse, json
from pathlib import Path
import numpy as np
from scipy.sparse import diags
from scipy.sparse.linalg import spsolve

HERE = Path(__file__).resolve().parent
KB = 8.617e-5


def grid():
    fine = np.arange(0, 1.0, 0.001)
    coarse = 1.0 + np.cumsum(0.001 * 1.08 ** np.arange(1, 200))
    return np.r_[fine, coarse[coarse < 100.0]] * 1e-4                     # cm, to 100 um


def lap(x, D, dt):
    n = len(x); h = np.diff(x); Dm = 0.5 * (D[1:] + D[:-1])
    w = np.zeros(n); w[1:-1] = 0.5 * (h[1:] + h[:-1])
    lo = np.zeros(n); up = np.zeros(n); dg = np.ones(n)
    lo[1:-1] = -dt * Dm[:-1] / h[:-1] / w[1:-1]; up[1:-1] = -dt * Dm[1:] / h[1:] / w[1:-1]
    dg[1:-1] = 1 - lo[1:-1] - up[1:-1]
    return diags([lo[1:], dg, up[:-1]], [-1, 0, 1], format='lil')


def run(ref, T_C=800.0, t_end=2100.0, nplus=1.0, a_c=0.5e-8, cluster=True, dose=1.5e14, n_cl=0.0, k311_scale=1.0, B_eq=0.0, dici_scale=1.0, dici_dE=0.0, N_F=0.0):
    kT = KB * (T_C + 273.15)
    DI = dici_scale * np.exp(-dici_dE / kT + dici_dE / (KB * 1273.15)) * 1.03e6 * np.exp(-3.22 / kT)
    Istar = 3.11e19 * np.exp(-1.58 / kT)
    K311 = k311_scale * 0.024 * np.exp(-3.8 / KB * (1 / (T_C + 273.15) - 1 / 1088.15))
    Dix = 0.037 * np.exp(-3.46 / kT); Dip = 0.76 * np.exp(-3.46 / kT); Fi = 0.94
    ni = 3.87e16 * (T_C + 273.15) ** 1.5 * np.exp(-0.605 / kT)            # SUPREM-IV n_i
    x = grid(); xum = x * 1e4
    d = np.array(ref['depth_um']); b0 = np.array(ref['asimplanted'])
    B0 = np.interp(xum, np.r_[0, d], np.r_[b0[0], b0], right=0) + 1e15
    shape = np.maximum(B0 - 1e15, 0); shape /= np.trapezoid(shape, x)
    C = nplus * dose * shape
    Bs = B0.copy(); Bc = 0 * B0; I = np.full_like(x, Istar) + N_F * shape
    t, dt, Sint = 0.0, 1e-3, np.zeros_like(x)
    while t < t_end - 1e-9:
        h = min(dt, t_end - t)
        Cn = C * np.exp(-K311 * h); I = I + (C - Cn); C = Cn
        A = lap(x, np.full_like(x, DI), h); rhs = I.copy()
        A[0, :] = 0; A[0, 0] = 1; rhs[0] = Istar; A[-1, :] = 0; A[-1, -1] = 1; rhs[-1] = Istar
        I = spsolve(A.tocsc(), rhs); S = np.maximum(I / Istar, 0)
        p = 0.5 * Bs + np.sqrt(0.25 * Bs * Bs + ni * ni)
        DB = (Dix + Dip * p / ni) * ((1 - Fi) + Fi * S)
        if cluster:
            # dBc/dt = 4 pi a_c D_B (B_s^2 - B_eq^2) where B_s > B_eq (formation only); exact for fixed D_B:
            # B_s(t) relaxes towards B_eq: (B_s - B_eq)/(B_s + B_eq) decays as exp(-2 k B_eq t)
            k = 4 * np.pi * a_c * DB; hi = Bs > B_eq
            if B_eq > 0:
                q = (Bs - B_eq) / (Bs + B_eq) * np.exp(-2 * k * B_eq * h)
                Bn = np.where(hi, B_eq * (1 + q) / (1 - q), Bs)
            else:
                Bn = Bs / (1 + k * h * Bs)
            dBc = Bs - Bn; Bc += dBc; Bs = Bn
            if n_cl:   # interstitials bound in clusters: from the free pool, then from the {311} store
                need = n_cl * dBc; take = np.minimum(need, np.maximum(I - Istar, 0)); I = I - take
                C = np.maximum(C - (need - take), 0)
        A = lap(x, DB, h); A[0, 0] = 1; A[0, 1] = -1; rb = Bs.copy(); rb[0] = 0
        A[-1, :] = 0; A[-1, -1] = 1; rb[-1] = Bs[-1]
        Bs = spsolve(A.tocsc(), rb)
        Sint += S * h; t += h; dt = min(dt * 1.15, max(0.5, 0.01 * t))
    return xum, Bs + Bc, Bs, dict(DI=DI, Istar=Istar, K311=K311, Sav=Sint / t)


def score(ref, xum, Btot, Bact):
    d = np.array(ref['depth_um']); U = np.array(ref['annealed'])
    w = (d > 0.03) & (U > 5e16)
    e_sims = np.log10(np.interp(d[w], xum, Btot)) - np.log10(U[w])
    cd = np.array(ref['carrier']['depth_um']); cc = np.array(ref['carrier']['conc'])
    e_car = np.log10(np.interp(cd, xum, Bact)) - np.log10(cc)
    j = lambda B: np.interp(-17, -np.log10(B[::-1]), xum[::-1])            # depth at 1e17
    return float(np.sqrt(np.mean(e_sims ** 2))), float(np.sqrt(np.mean(e_car ** 2)))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--nplus', type=float, default=1.0); p.add_argument('--ac', type=float, default=0.5)
    p.add_argument('--no-cluster', action='store_true'); p.add_argument('--plot', action='store_true')
    p.add_argument('--beq', type=float, default=0.0, help='cluster equilibrium (active) level, cm-3')
    a = p.parse_args(); ref = json.loads((HERE / 'reference.json').read_text())
    xum, Bt, Ba, par = run(ref, nplus=a.nplus, a_c=a.ac * 1e-8, cluster=not a.no_cluster, B_eq=a.beq)
    es, ec = score(ref, xum, Bt, Ba)
    d17 = lambda B: float(np.interp(-17, -np.log10(np.maximum(B, 1)), xum))
    print(f'+{a.nplus} a_c {a.ac} A B_eq {a.beq:.1e} cluster {not a.no_cluster}: SIMS rms {es:.2f} dec, carriers rms {ec:.2f} dec; '
          f'1e17 depth {d17(Bt):.3f} um (SIMS 0.433, as-implanted 0.335); <I/I*> at 0.1 um {np.interp(0.1, xum, par["Sav"]):.0f}')
    if a.plot:
        import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(8, 5.5)); d = ref['depth_um']
        ax.semilogy(d, ref['asimplanted'], 'k-', lw=.8, label='as-implanted (SIMS)')
        ax.semilogy(d, ref['annealed'], 'k--', lw=.8, label='800 C 35 min (SIMS)')
        ax.semilogy(ref['carrier']['depth_um'], ref['carrier']['conc'], 'ko', ms=4, label='carriers (SRP)')
        ax.semilogy(xum, Bt, 'C3-', label='model total B'); ax.semilogy(xum, Ba, 'C0-', label='model active B')
        ax.set_xlim(0, 0.7); ax.set_ylim(1e16, 1e20); ax.legend(fontsize=8); ax.set_xlabel('depth (um)')
        ax.set_title(f'Stolk 1997 Fig. 1 (FZ): +{a.nplus}, a_c {a.ac} A; SIMS {es:.2f} dec, carriers {ec:.2f} dec', fontsize=9)
        (HERE / 'out').mkdir(exist_ok=True); fig.tight_layout(); fig.savefig(HERE / 'out/stolk_fig1.png', dpi=100)
