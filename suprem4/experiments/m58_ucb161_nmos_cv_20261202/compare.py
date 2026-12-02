"""Voltage offset sim - measured at equal C on the depletion and inversion branches of Fig. 10."""
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
ref = json.loads((ROOT / 'decks/ucbcmos161/reference/cmos161_figures.json').read_text())['fig10_nmos_cv_100x100']
m = np.array(ref['measured']); m = m[np.argsort(m[:, 0])]
s = json.loads((Path(sys.argv[1]) / (sys.argv[2] if len(sys.argv) > 2 else 'cv_nmos') / 'cv.json').read_text())
v, c = np.array(s['vg_V']), np.array(s['c_fF_per_um2']); o = np.argsort(v); v, c = v[o], c[o]

def cross(V, C, lvl, branch):
    i0 = np.argmin(C)
    VV, CC = (V[:i0 + 1], C[:i0 + 1]) if branch == 'dep' else (V[i0:], C[i0:])
    for i in range(len(VV) - 1):
        if (CC[i] - lvl) * (CC[i + 1] - lvl) <= 0 and CC[i] != CC[i + 1]:
            return VV[i] + (lvl - CC[i]) * (VV[i + 1] - VV[i]) / (CC[i + 1] - CC[i])
print(f'C(-4V) meas {m[0,1]:.3f} sim {c[0]:.3f};  Cmin meas {m[:,1].min():.3f} at {m[np.argmin(m[:,1]),0]:+.2f} V'
      f'  sim {c.min():.3f} at {v[np.argmin(c)]:+.2f} V;  C(+4V) meas {m[-1,1]:.3f} sim {c[-1]:.3f}')
for br, lv in (('dep', [3.8, 3.5, 3.0, 2.5, 2.0, 1.6, 1.4]), ('inv', [1.6, 2.0, 2.5, 3.0, 3.3, 3.5])):
    for l in lv:
        a, b = cross(m[:, 0], m[:, 1], l, br), cross(v, c, l, br)
        print(f'{br} C={l:.1f}  Vmeas {a:+.3f}  Vsim {b:+.3f}  sim-meas {b - a:+.3f}' if a is not None and b is not None
              else f'{br} C={l:.1f}  n/a')
