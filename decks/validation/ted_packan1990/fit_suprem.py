#!/usr/bin/env python3
"""Calibrate the TED interstitial parameters in SUPREM-IV itself on Packan & Plummer Fig. 4 (15 points):
D_I C_I* scale (1000 C) and activation shift dE, Frenkel floor N_F, interstitial surface recombination Ksurf.
Writes fit_suprem.json."""
import json, sys, os
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import suprem_case as SC, common  # noqa: E402
ref = json.loads((HERE / 'reference.json').read_text())['fig4']
OUT = HERE / 'out_fit'; log = open(HERE / 'fit_suprem.log', 'w')


def model(q):
    scale, dE, N_F, ks = np.exp(q[0]), q[1], np.exp(q[2]), np.exp(q[3])
    par = dict(scale=scale, dE=dE, N_F=N_F); jobs = {}
    for T in ('800', '900', '1000'):
        for d in ref['dose_cm2']:
            wd = OUT / f'T{T}_d{d:.0e}'
            jobs[(T, d)] = (SC.deck(int(T), ref['anneal_s'][T], d, 'packan', N_F, wd, ks, par), wd)
    common.run_all(jobs, workers=8)
    r = []
    for T in ('800', '900', '1000'):
        for k, d in enumerate(ref['dose_cm2']):
            wd = jobs[(T, d)][1]
            try:
                m = np.sqrt(max(SC.sigma2(wd / 't1.str') - SC.sigma2(wd / 't0.str'), 1e-12) / 2) * 1e3
            except Exception:
                m = 1.0
            r.append(np.log(m / ref['sqrtDt_nm'][T][k]))
    r = np.array(r)
    print('scale %.3g dE %.3f N_F %.3g Ksurf %.3g -> rms %.3f' % (scale, dE, N_F, ks, np.sqrt(np.mean(r ** 2))), file=log, flush=True)
    return r


fit = least_squares(model, [np.log(0.42), 1.02, np.log(3.8e13), np.log(1e-3)],
                    bounds=([np.log(0.01), -0.5, np.log(1e11), np.log(1e-6)], [np.log(30), 2.5, np.log(3e14), np.log(3e-2)]),
                    diff_step=0.05, max_nfev=60)
q = fit.x; r = fit.fun
res = dict(DICI_scale_1000C=float(np.exp(q[0])), DICI_dE_eV=float(-q[1]), N_F_cm2=float(np.exp(q[2])), Ksurf_cm_s=float(np.exp(q[3])),
           rms=float(np.sqrt(np.mean(r ** 2))), residuals=[round(float(x), 3) for x in r],
           note='fitted in SUPREM-IV (1D columns, method two.dim) to Packan & Plummer Fig. 4; C_I* re-activated, D_I kept')
(HERE / 'fit_suprem.json').write_text(json.dumps(res, indent=1)); print(json.dumps(res, indent=1))
