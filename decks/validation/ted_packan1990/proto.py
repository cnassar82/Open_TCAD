#!/usr/bin/env python3
"""Packan & Plummer, APL 56, 1787 (1990), Fig. 4: B profile motion sqrt(Dt) after 180 keV 29Si damage
(1e12-1e14) at 800 / 900 / 1000 C, low-concentration (intrinsic) B in FZ Si: the time-integrated interstitial
supersaturation without clustering.  Model: +n_plus interstitials per Si ion at the Si range, stored in {311}
(release K311, 3.8 eV) above the {311} threshold (Stolk: 5e12), free I (SUPREM D_I, I*), I = I* at the
surface.  Output sqrt(int D_B dt) at the B depth, D_B = D_B*((1-Fi) + Fi I/I*) (intrinsic).

    python3 decks/validation/ted_packan1990/proto.py [--nplus 1] [--dici-scale 1] [--k311-scale 1]
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
from scipy.sparse.linalg import spsolve
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from ted1d import grid, lap  # noqa: E402
KB = 8.617e-5


def motion(T_C, t_end, dose, ref, nplus=1.0, dici_scale=1.0, k311_scale=1.0, thresh=5e12, istar_scale=1.0,
           dici_dE=0.0, N_F=0.0):
    kT = KB * (T_C + 273.15)
    # D_I C_I* = SUPREM x dici_scale x exp(-dici_dE / kT) relative to 1000 C (only the product matters here)
    DI = dici_scale * np.exp(-dici_dE / kT + dici_dE / (KB * 1273.15)) / istar_scale * 1.03e6 * np.exp(-3.22 / kT); Istar = istar_scale * 3.11e19 * np.exp(-1.58 / kT)
    K311 = k311_scale * 0.024 * np.exp(-3.8 / KB * (1 / (T_C + 273.15) - 1 / 1088.15))
    DBs = (0.037 + 0.76) * np.exp(-3.46 / kT); Fi = 0.94
    x = grid(); xum = x * 1e4; si = ref['si_implant_assumed']
    prof = np.exp(-0.5 * ((xum - si['Rp_um']) / si['dRp_um']) ** 2); prof /= np.trapezoid(prof, x)
    exc = nplus * dose * prof
    C = exc if dose >= thresh else 0 * exc
    I = np.full_like(x, Istar) + (0 * exc if dose >= thresh else exc) + N_F * prof   # + free Frenkel survivors
    t, dt, Sint = 0.0, 1e-3, np.zeros_like(x)
    while t < t_end - 1e-9:
        h = min(dt, t_end - t)
        Cn = C * np.exp(-K311 * h); I = I + (C - Cn); C = Cn
        A = lap(x, np.full_like(x, DI), h); rhs = I.copy()
        A[0, :] = 0; A[0, 0] = 1; rhs[0] = Istar; A[-1, :] = 0; A[-1, -1] = 1; rhs[-1] = Istar
        I = spsolve(A.tocsc(), rhs)
        Sint += np.maximum(I / Istar, 0) * h; t += h; dt = min(dt * 1.15, max(0.5, 0.01 * t))
    w = (xum > 0.35) & (xum < 0.55)
    DBt = DBs * ((1 - Fi) * t_end + Fi * Sint[w].mean())
    return np.sqrt(DBt) * 1e7, np.sqrt(DBs * t_end) * 1e7          # nm: TED total, inert only


def evaluate(ref, quiet=False, **kw):
    f = ref['fig4']; errs = []
    for T in ('800', '900', '1000'):
        m = [motion(int(T), f['anneal_s'][T], d, ref, **kw)[0] for d in f['dose_cm2']]
        e = np.log(np.array(m) / np.array(f['sqrtDt_nm'][T])); errs += list(e)
        if not quiet:
            print(f'{T:>4} C model {np.round(m, 1).tolist()}  data {f["sqrtDt_nm"][T]}')
    return float(np.sqrt(np.mean(np.square(errs))))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--nplus', type=float, default=1.0); p.add_argument('--dici-scale', type=float, default=1.0)
    p.add_argument('--k311-scale', type=float, default=1.0)
    a = p.parse_args(); ref = json.loads((HERE / 'reference.json').read_text())
    for T in (800, 900, 1000):
        print(f'inert sqrt(Dt) at {T} C: {motion(T, ref["fig4"]["anneal_s"][str(T)], 1e9, ref)[1]:.1f} nm')
    print('rms log error %.2f' % evaluate(ref, nplus=a.nplus, dici_scale=a.dici_scale, k311_scale=a.k311_scale))
