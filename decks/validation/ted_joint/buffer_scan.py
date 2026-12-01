"""Diagnosis: interstitial buffer in boron clusters (BCLI: cl.mmax, cl.sh) on the FIT-side time series:
Cowern 1990 900 C / 3e14 (10 s, 20 s RTA: Fig. 3; 15 min: Fig. 4) and 800 C / 2e14 (15 min, 4 h: Fig. 1a).
Reference parameters fit_lim.json.   python3 buffer_scan.py out/buffer_scan [S_h list]
"""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import fit as F, common
P = json.loads((HERE / 'fit_lim.json').read_text()); cards = F.pcards(P)
OUT = Path(sys.argv[1]); SH = [float(v) for v in (sys.argv[2] if len(sys.argv) > 2 else '0,1000,100,30,10').split(',')]
H = F.CW_REF['heldout_800C']; a = H['asimplanted']; d = np.array(a['depth_um']); c = np.array(a['conc'])
sl = np.polyfit(d[-4:], np.log(c[-4:]), 1); dx = np.arange(d[-1] + 0.005, 0.6, 0.005)
d8 = np.r_[0.0, d, dx]; c8 = np.r_[c[0], c, np.exp(np.polyval(sl, dx))]; c8 = c8 / np.trapezoid(c8, d8 * 1e-4) * H['dose']
CASES = [('900C_10s', 900, 3e14, 10 / 60, 0.389), ('900C_20s', 900, 3e14, 20 / 60, 0.372), ('900C_15min', 900, 3e14, 15, 0.424),
         ('800C_15min', 800, 2e14, 15, 0.411), ('800C_4h', 800, 2e14, 240, 0.438)]
jobs = {}
for sh in SH:
    for name, T, dose, mins, _ in CASES:
        wd = OUT / f'sh{sh:g}' / name
        t = F.cowern_deck(wd, dose, cards, 0.0, T=T, minutes=mins)
        if sh > 0: t = t.replace('cl.n=0\n', f'cl.n=0 cl.mmax=1 cl.sh={sh:g}\n')
        if T == 800:
            np.savetxt(wd / 'boron.dat', np.c_[d8, c8], fmt='%.5e'); np.savetxt(wd / 'i311.dat', np.c_[d8, np.maximum(c8, 1.0)], fmt='%.5e')
        jobs[(sh, name)] = (t, wd)
r = common.run_all(jobs, workers=8)
print('S_h      ' + '  '.join(f'{n:>10s}' for n, *_ in CASES)); print('data     ' + '  '.join(f'{v:10.3f}' for *_, v in CASES))
for sh in SH:
    row = []
    for name, *_ in CASES:
        f = jobs[(sh, name)][1] / 't1.str'
        if not f.exists(): row.append('      fail'); continue
        x, B = common.profile(f, 'Boron', depth=0.8); row.append(f'{np.interp(-17, -np.log10(np.maximum(B, 1)), x):10.3f}')
    print(f'{"off" if sh == 0 else f"{sh:g}":8s} ' + '  '.join(row))
