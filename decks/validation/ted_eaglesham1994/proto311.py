#!/usr/bin/env python3
"""1D prototype of a {311} interstitial-store model for TED, against Eaglesham et al. 1994 (Fig. 1 / 4b).

Species: B (cm-3), free interstitials I (cm-3), interstitials stored in {311} defects C (cm-3).
    dC/dt = -k_r C                                  (release; Fig. 4b: k_r = 0.024 / s at 815 C)
    dI/dt = d/dx(D_I dI/dx) + k_r C                 (I = I* at the surface and deep in the bulk)
    dB/dt = d/dx(D_B dB/dx),  D_B = (Dix + Dip p/ni) [(1 - Fi) + Fi I/I*]
Parameters are SUPREM-IV's defaults (data/modelrc: interstitial D, Cstar; boron Dix, Dip, Fi), the
+1 store (5e13 at the Si range) and k_r from Fig. 4b: no fitted parameter.  Implicit Euler, graded grid.
Fast (seconds); the model to be ported into SUPREM's Newton system once it reproduces Fig. 1.

    python3 decks/validation/ted_eaglesham1994/proto311.py [--kr 0.024] [--free]   (--free: no store)
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.sparse import diags
from scipy.sparse.linalg import spsolve

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from case import asdep  # noqa: E402

KB = 8.617e-5


def grid():
    fine = np.arange(0, 0.80, 0.0005)                          # 5 A to 0.8 um
    coarse = 0.80 + np.cumsum(0.0005 * 1.08 ** np.arange(1, 200))
    return np.r_[fine, coarse[coarse < 60.0]] * 1e-4            # cm, to 60 um


def lap_matrix(x, D, dt):
    """implicit operator (1 - dt d/dx D d/dx) on interior nodes, Dirichlet ends (rows left as identity)"""
    n = len(x); h = np.diff(x); Dm = 0.5 * (D[1:] + D[:-1])      # face diffusivities
    w = np.zeros(n); w[1:-1] = 0.5 * (h[1:] + h[:-1])
    lo = np.zeros(n); up = np.zeros(n); dg = np.ones(n)
    lo[1:-1] = -dt * Dm[:-1] / h[:-1] / w[1:-1]
    up[1:-1] = -dt * Dm[1:] / h[1:] / w[1:-1]
    dg[1:-1] = 1 - lo[1:-1] - up[1:-1]
    return diags([lo[1:], dg, up[:-1]], [-1, 0, 1], format='csc')


def run(T_C=815.0, times=(600, 1800), kr=0.024, free=False, dose=5e13, Lb_um=None):
    ref = json.loads((HERE / 'reference.json').read_text())
    kT = KB * (T_C + 273.15)
    DI = 1.03e6 * np.exp(-3.22 / kT); Istar = 3.11e19 * np.exp(-1.58 / kT)
    Dix = 0.037 * np.exp(-3.46 / kT); Dip = 0.76 * np.exp(-3.46 / kT); Fi = 0.94
    Eg = 1.17 - 4.73e-4 * (T_C + 273.15) ** 2 / (T_C + 273.15 + 636)
    ni = 3.87e16 * (T_C + 273.15) ** 1.5 * np.exp(-Eg / (2 * kT))
    x = grid(); xum = x * 1e4
    B = asdep(ref, xum * 1e4) + 1e15
    si = ref['si_implant_assumed']
    store = dose / (np.sqrt(2 * np.pi) * si['dRp_um'] * 1e-4) * np.exp(-0.5 * ((xum - si['Rp_um']) / si['dRp_um']) ** 2)
    I = np.full_like(x, Istar); C = store.copy()
    if free:
        I = I + C; C = 0 * C
    out, t, dt = {}, 0.0, 1e-4
    for tend in times:
        while t < tend - 1e-9:
            h = min(dt, tend - t)
            Cn = C * np.exp(-kr * h)                                 # exact release over the step
            rel = C - Cn
            rhs = I + rel
            A = lap_matrix(x, np.full_like(x, DI), h)
            if Lb_um:   # bulk trapping: first-order sink of the excess, diffusion length Lb = sqrt(D_I tau)
                g = h * DI / (Lb_um * 1e-4) ** 2
                A = A + diags(np.r_[0, np.full(len(x) - 2, g), 0]); rhs = rhs + np.r_[0, np.full(len(x) - 2, g * Istar), 0]
            rhs[0] = Istar; rhs[-1] = Istar
            I = spsolve(A.tocsc(), rhs)
            S = np.maximum(I / Istar, 0.0)
            p = 0.5 * B + np.sqrt(0.25 * B * B + ni * ni)
            DB = (Dix + Dip * p / ni) * ((1 - Fi) + Fi * S)
            rb = B.copy()
            A = lap_matrix(x, DB, h).tolil(); A[0, 0] = 1; A[0, 1] = -1; rb[0] = 0     # no B flux at the surface
            B = spsolve(A.tocsc(), rb)
            C, t = Cn, t + h
            dt = min(dt * 1.15, 2.0)
        out[int(tend)] = (xum.copy(), B.copy(), (I / Istar).copy())
    return out, {'DI': DI, 'Istar': Istar, 'DICI': DI * Istar, 'ni': ni}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--kr', type=float, default=0.024)
    p.add_argument('--free', action='store_true')
    p.add_argument('--lb', type=float, help='bulk-trap diffusion length (um)')
    a = p.parse_args()
    ref = json.loads((HERE / 'reference.json').read_text())
    ann = ref['fig1']['annealed']; dA = np.array(ann['depth_A']); mid = np.array(ann['mid'])
    res, par = run(kr=a.kr, free=a.free, Lb_um=a.lb)
    print('D_I %.2e cm2/s, I* %.2e cm-3, D_I I* %.2e /cm/s, ni %.2e' % (par['DI'], par['Istar'], par['DICI'], par['ni']))
    for t, (xum, B, S) in res.items():
        ratios = []
        for lc, x0, *_ in ref['fig1']['asdep_spikes']['rows']:
            w = np.abs(dA - x0) < 250
            ratios.append(round(float(np.interp(dA[w], xum * 1e4, B).max() / mid[w].max()), 2))
        print(f'{t // 60:3d} min: spike peaks model / SIMS {ratios}; max I/I* now {S.max():.3g}')
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.fill_between(dA, ann['lo'], ann['hi'], color='0.75', label='SIMS 10 / 30 min')
    for (t, (xum, B, S)), ls in zip(res.items(), ('-', '--')):
        ax.semilogy(xum * 1e4, B, ls, color='C3', label=f'{{311}} store, k_r {a.kr} /s, {t // 60} min' if not a.free else f'free +1, {t // 60} min')
    ax.set_xlim(0, 7000); ax.set_ylim(1e16, 3e19); ax.legend(fontsize=8); ax.set_xlabel('depth (A)')
    out = HERE / 'out'; out.mkdir(exist_ok=True); fig.savefig(out / f'proto311{"_free" if a.free else ""}.png', dpi=100)
    print(out / f'proto311{"_free" if a.free else ""}.png')


if __name__ == '__main__':
    main()
