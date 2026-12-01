"""Diagnosis: Cowern 900 C 15 min (2e13, 3e14) vs the {311} release rate at 900 C (cl.n 0, joint-fit D_I C_I*, Ksurf).
k311 = k311.0 exp(-3.8 eV / kT); factor f scales k311.0 (f = 1: Stolk's 0.024/s at 815 C, extrapolated).
    python3 k311_scan.py out/k311_scan
"""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import fit as F, common
P = json.loads((HERE / 'fit.json').read_text()); cards = F.icards(P['DICI_scale_1000C'], -P['DICI_dE_eV'], P['Ksurf_cm_s'])
OUT = Path(sys.argv[1]); jobs = {}
for f in (1.17, 1.0, 0.85, 0.3, 0.1, 0.03, 0.01):
    for dose, key in ((2e13, '2e13'), (3e14, '3e14')):
        wd = OUT / f'f{f:g}_{key}'
        c = cards + [f'interst silicon k311.0={9.6e15 * f:.5g} k311.E=3.8']
        jobs[(f, key)] = (F.cowern_deck(wd, dose, c, 0.0), wd)
r = common.run_all(jobs)
for f in sorted({k[0] for k in jobs}, reverse=True):
    row = []
    for key in ('2e13', '3e14'):
        wd = jobs[(f, key)][1]
        x, B = common.profile(wd / 't1.str', 'Boron', depth=0.8)
        o = F.CW_REF['annealed'][key]; e = np.log10(np.interp(o['depth_um'], x, B) / np.array(o['conc']))
        row.append(f"{key} d17 {np.interp(-17, -np.log10(np.maximum(B, 1)), x):.3f} rms {np.sqrt(np.mean(e**2)):.2f} rc {r[(f, key)][0]}")
    print(f'f {f:5g}  k311(900C) {9.6e15 * f * np.exp(-3.8 / (8.617e-5 * 1173.15)):.3g}/s  ' + '  |  '.join(row))
print('data: 2e13 0.299, 3e14 0.424')
