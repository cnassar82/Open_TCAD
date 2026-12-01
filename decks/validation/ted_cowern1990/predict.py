#!/usr/bin/env python3
"""Prediction of Cowern et al. 1990 Fig. 4(a) (25 keV B, 2e13 and 3e14, 900 C 15 min) with the FZ TED prototype
(../ted_stolk1997_fz/proto.py) and parameters from other experiments: D_I C_I* from Packan & Plummer
(../ted_packan1990/fit.json), {311} release (Stolk, Eaglesham), cluster level C_enh = 8e18 (this paper's Fig. 6).
Nothing is fitted here.  Metric: rms log10 error of the annealed SIMS points; depth at 1e17."""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'ted_stolk1997_fz'))
import proto as P  # noqa: E402

ref = json.loads((HERE / 'reference.json').read_text())
fit = json.loads((HERE.parent / 'ted_packan1990' / 'fit.json').read_text())
a = ref['asimplanted_2e13']; d = np.array(a['depth_um']); c = np.array(a['conc'])
norm = np.trapezoid(c, d * 1e-4)
d17 = lambda xum, B: float(np.interp(-17, -np.log10(np.maximum(B, 1)), xum))
out = {}
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(8, 5.5))
for i, (dose, key) in enumerate(((2e13, '2e13'), (3e14, '3e14'))):
    shape = {'depth_um': list(d), 'asimplanted': list(c / norm * dose)}
    obs = ref['annealed'][key]; od = np.array(obs['depth_um']); oc = np.array(obs['conc'])
    ax.semilogy(d, c / norm * dose, '-', color=f'C{i}', lw=.7, label=f'{key} as-implanted')
    ax.semilogy(od, oc, 'o', color=f'C{i}', ms=4, label=f'{key} 900 C 15 min (SIMS)')
    for lab, kw, ls in (('SUPREM D_I C_I*', {}, ':'), ('Packan D_I C_I*', dict(dici_scale=fit['DICI_scale_1000C'], dici_dE=fit['DICI_dE_eV']), '-')):
        xum, Bt, Ba, par = P.run(shape, T_C=900.0, t_end=900.0, dose=dose, B_eq=ref['C_enh_900C'], **kw)
        e = np.log10(np.interp(od, xum, Bt)) - np.log10(oc)
        out[f'{key} {lab}'] = dict(rms=round(float(np.sqrt(np.mean(e ** 2))), 3), d17=round(d17(xum, Bt), 3))
        ax.semilogy(xum, Bt, ls, color=f'C{i}', label=f'{key} model, {lab}')
    j = lambda B, D: float(np.interp(-17, -np.log10(np.maximum(B, 1)), D))
    print(f'{key}: as-implanted 1e17 depth {j(c / norm * dose, d):.3f} um, SIMS {float(np.interp(-17, -np.log10(oc), od)):.3f} um | '
          + ' | '.join(f'{k.split(" ", 1)[1]}: {v["d17"]:.3f} um, rms {v["rms"]:.2f} dec' for k, v in out.items() if k.startswith(key)))
ax.set_xlim(0, 0.6); ax.set_ylim(1e16, 1e20); ax.legend(fontsize=7); ax.set_xlabel('depth (um)')
ax.set_title('Cowern 1990 Fig. 4(a), 900 C 15 min: prediction (no fit)', fontsize=9)
(HERE / 'out').mkdir(exist_ok=True); fig.tight_layout(); fig.savefig(HERE / 'out/prediction.png', dpi=100)
(HERE / 'out' / 'result.json').write_text(json.dumps(out, indent=1))
