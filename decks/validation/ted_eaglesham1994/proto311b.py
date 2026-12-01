#!/usr/bin/env python3
"""{311} TED prototype, version b: trap-limited interstitial transport and B clustering (Stolk et al.,
JAP 81, 6031 (1997)), against Eaglesham et al. APL 65, 2305 (1994) Fig. 1 (= Stolk Fig. 11a: 40 keV Si
5e13, 10 min, calibrated sample temperature 790 C).

Species: B_s (mobile substitutional), B_c (clustered, immobile), free I, trapped I_t, I in {311} C.
    dC/dt   = -K311 C,                   K311 = 0.024/s at 815 C, Ea 3.8 eV (Stolk Figs. 5-6)
    dI_t/dt = 4 pi a_T D_I [I (T - I_t) - K I_t]    (saturable traps, T total; K from D_eff = D_I/(1+T/K))
    dI/dt   = d/dx(D_I dI/dx) + K311 C - dI_t/dt
    dB_s/dt = d/dx(D_B dB_s/dx) - dB_c/dt,  dB_c/dt = 4 pi a_c D_B B_s^2  (Stolk eq. 6b, a_c = 0.5 A)
    D_B = (Dix + Dip p/ni) [(1-Fi) + Fi I/I*]
D_I, I*: SUPREM-IV defaults.  Traps: T, and D_eff (Stolk: 1.3e-12 cm2/s at 790 C in MBE Si).  Operator
splitting (reactions exact / implicit, diffusion implicit Euler).
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
from scipy.sparse import diags
from scipy.sparse.linalg import spsolve
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from case import asdep  # noqa: E402
from proto311 import grid, lap_matrix  # noqa: E402
KB = 8.617e-5


def run(T_C=790.0, times=(600, 1800), traps=1e18, deff_790=1.3e-12, a_T=2.35e-8, a_c=0.5e-8,
        cluster=True, dose=5e13, ref=None, k311_scale=1.0, aT=None, irreversible=False):
    kT = KB * (T_C + 273.15)
    DI = 1.03e6 * np.exp(-3.22 / kT); Istar = 3.11e19 * np.exp(-1.58 / kT)
    Deff = deff_790 * np.exp(-3.8 / KB * (1 / (T_C + 273.15) - 1 / 1063.15))   # Stolk: Ea ~3.8 eV
    K = 0.0 if irreversible else traps / (DI / Deff - 1)                         # trap dissociation constant (0: sink)
    K311 = k311_scale * 0.024 * np.exp(-3.8 / KB * (1 / (T_C + 273.15) - 1 / 1088.15))
    Dix = 0.037 * np.exp(-3.46 / kT); Dip = 0.76 * np.exp(-3.46 / kT); Fi = 0.94
    Eg = 1.17 - 4.73e-4 * (T_C + 273.15) ** 2 / (T_C + 273.15 + 636)
    ni = 3.87e16 * (T_C + 273.15) ** 1.5 * np.exp(-Eg / (2 * kT))
    x = grid(); xum = x * 1e4
    Bs = asdep(ref, xum * 1e4) + 1e15; Bc = 0 * Bs
    si = ref['si_implant_assumed']
    C = dose / (np.sqrt(2 * np.pi) * si['dRp_um'] * 1e-4) * np.exp(-0.5 * ((xum - si['Rp_um']) / si['dRp_um']) ** 2)
    I = np.full_like(x, Istar)
    It = (0.0 if irreversible else traps * Istar / (Istar + K)) * np.ones_like(x)   # empty sink / equilibrium occupancy
    kc = 4 * np.pi * (aT if aT else a_T) * DI
    out, t, dt = {}, 0.0, 1e-4
    Sint = np.zeros_like(x)
    for tend in times:
        while t < tend - 1e-9:
            h = min(dt, tend - t)
            Cn = C * np.exp(-K311 * h); I = I + (C - Cn); C = Cn
            # trap reaction, implicit in It at fixed total I + It (local, exact enough for small h)
            if irreversible:   # sink for the excess only: dIt/dt = kc (I - I*)+ (T - It)
                ex = np.maximum(I - Istar, 0.0); a = kc * h
                dIt = ex * (1 - np.exp(-a * (traps - It)))                      # exact for fixed (T - It)
                dIt = np.minimum(dIt, traps - It); It = It + dIt; I = I - dIt
            else:
                tot = I + It
                a = kc * h; It_new = (It + a * tot * traps) / (1 + a * (tot + traps + K - It))
                It_new = np.clip(It_new, 0, np.minimum(traps, tot)); I = tot - It_new; It = It_new
            rhs = I.copy(); rhs[0] = Istar; rhs[-1] = Istar
            I = spsolve(lap_matrix(x, np.full_like(x, DI), h), rhs)
            S = np.maximum(I / Istar, 0.0)
            p = 0.5 * (Bs + Bc) + np.sqrt(0.25 * (Bs + Bc) ** 2 + ni * ni)
            DB = (Dix + Dip * p / ni) * ((1 - Fi) + Fi * S)
            if cluster:
                r = 4 * np.pi * a_c * DB * h
                Bs_new = Bs / (1 + r * Bs); Bc = Bc + (Bs - Bs_new); Bs = Bs_new
            A = lap_matrix(x, DB, h).tolil(); A[0, 0] = 1; A[0, 1] = -1; rb = Bs.copy(); rb[0] = 0
            Bs = spsolve(A.tocsc(), rb)
            Sint += S * h
            t += h; dt = min(dt * 1.15, max(1.0, 0.02 * t))
        out[int(tend)] = (xum.copy(), Bs + Bc, S.copy(), Sint / t)
    return out, dict(DI=DI, Deff=Deff, K=K, K311=K311, Istar=Istar)


def peaks(ref, xum, B):
    ann = ref['fig1']['annealed']; dA = np.array(ann['depth_A']); mid = np.array(ann['mid'])
    return [round(float(np.interp(dA[np.abs(dA - x0) < 250], xum * 1e4, B).max() / mid[np.abs(dA - x0) < 250].max()), 2)
            for lc, x0, *_ in ref['fig1']['asdep_spikes']['rows']]


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--T', type=float, default=790.0); p.add_argument('--traps', type=float, default=1e18)
    p.add_argument('--deff', type=float, default=1.3e-12); p.add_argument('--no-cluster', action='store_true')
    p.add_argument('--plot', action='store_true')
    a = p.parse_args(); ref = json.loads((HERE / 'reference.json').read_text())
    res, par = run(T_C=a.T, traps=a.traps, deff_790=a.deff, cluster=not a.no_cluster, ref=ref)
    print('T %.0f C: D_I %.2e, D_eff %.2e cm2/s, K %.2e, K311 %.3g /s' % (a.T, par['DI'], par['Deff'], par['K'], par['K311']))
    for t, (xum, B, S, Sav) in res.items():
        print(f'  {t // 60:3d} min: peaks / SIMS {peaks(ref, xum, B)}  I/I* at 0.1 / 0.3 / 0.6 um: '
              + ' / '.join('%.0f' % np.interp(q, xum, S) for q in (0.1, 0.3, 0.6)))
    if a.plot:
        import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
        ann = ref['fig1']['annealed']; fig, ax = plt.subplots(figsize=(9, 5))
        ax.fill_between(ann['depth_A'], ann['lo'], ann['hi'], color='0.75', label='SIMS 10 / 30 min')
        yy = np.linspace(0, 7000, 1400); ax.semilogy(yy, asdep(ref, yy), 'k:', lw=.8, label='as-deposited')
        for (t, (xum, B, S, Sav)), ls in zip(res.items(), ('-', '--')):
            ax.semilogy(xum * 1e4, B, ls, color='C3', label=f'model {t // 60} min')
        ax.set_xlim(0, 7000); ax.set_ylim(1e16, 3e19); ax.legend(fontsize=8)
        ax.set_title(f'{a.T:.0f} C, traps {a.traps:.0e}, D_eff(790) {a.deff:.1e}, clustering {not a.no_cluster}', fontsize=9)
        (HERE / 'out').mkdir(exist_ok=True); fig.savefig(HERE / 'out/proto311b.png', dpi=100)
