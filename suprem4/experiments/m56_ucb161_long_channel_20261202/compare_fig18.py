#!/usr/bin/env python3
"""Long-channel comparison (L = 2 um) against Fig. 18 (measured Vt vs Vbs, linear extrapolation), same gamma extraction."""
import json, math
from pathlib import Path
HERE = Path(__file__).resolve().parent
ref = json.loads(Path('/home/chris/Open_TCAD/decks/ucbcmos161/reference/cmos161_figures.json').read_text())
PHIB = {'nmos': 0.357, 'pmos': 0.375}          # as electrical_analyze (kT/q ln(Nsub/ni), Table 8 Nsub)
def meas(dev, L=2.0):
    d = ref['fig18a_nmos_vt_vs_l' if dev == 'nmos' else 'fig18b_pmos_vt_vs_l']
    return {v: min(d[f'vbs{v}'], key=lambda p: abs(p[0] - L))[1] for v in (0, 1, 2, 3)}
def gam(vt, phib):
    s = lambda v: math.sqrt(2 * phib + v)
    return abs(vt[1] - vt[0]) / (s(1) - s(0)), abs(vt[3] - vt[1]) / (s(3) - s(1))
rows = []
for name, dev in (('nmos_L2', 'nmos'), ('pmos_L2_base_noact', 'pmos'), ('pmos_L2_trap_noact', 'pmos')):
    f = HERE / name / 'elec/metrics.json'
    m = meas(dev); gm = gam(m, PHIB[dev])
    line = f'{name:20s} measured Vt(0,1,2,3) ' + ' '.join(f'{m[v]:+.3f}' for v in range(4)) + f'  gamma {gm[0]:.2f}/{gm[1]:.2f}'
    if f.exists():
        s = json.loads(f.read_text())[dev]['Vt_vs_Vbs_V']; s = {int(float(k)): v for k, v in s.items()}
        if all(v in s for v in (0, 1, 3)):
            gs = gam(s, PHIB[dev])
            line += '\n' + ' ' * 21 + 'simulated Vt         ' + ' '.join(f'{s[v]:+.3f}' if v in s else '   -  ' for v in range(4)) + f'  gamma {gs[0]:.2f}/{gs[1]:.2f}  dVt(0) {s[0]-m[0]:+.3f}'
    else:
        line += '   (simulation pending)'
    print(line)
