"""Fig. 10 measured C-V vs m58 simulations (classical, quasi-static), with and without acceptor Dit."""
import json
from pathlib import Path
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
A = Path(__file__).resolve().parent; ROOT = A.parents[2]
ref = json.loads((ROOT / 'decks/ucbcmos161/reference/cmos161_figures.json').read_text())['fig10_nmos_cv_100x100']
fig, ax = plt.subplots(figsize=(7, 4.5))
m = np.array(ref['measured']); ax.plot(m[:, 0], m[:, 1], 'o', ms=4, color='#c0392b', label='measured (Fig. 10)')
q = np.array(ref['qmcv_fit']); ax.plot(q[:, 0], q[:, 1], 's', ms=3, color='#999', label='UCB QMCV fit')
for tag, lab, col in (('cv_nmos', 'SUPREM + Genius, no Dit', '#1f4e79'), ('cv_nmos_acc5e11', 'acceptor Dit 5e11 (Ei..Ei+0.5)', '#2e8b57'),
                      ('cv_nmos_acc1e12', 'acceptor Dit 1e12', '#d4a017')):
    s = json.loads((A / 'cv' / tag / 'cv.json').read_text()); v = np.array(s['vg_V']); o = np.argsort(v)
    ax.plot(v[o], np.array(s['c_fF_per_um2'])[o], '-', color=col, label=lab)
ax.set_xlabel('Vg (V)'); ax.set_ylabel('C (fF/um$^2$)'); ax.set_ylim(0.8, 4.4); ax.grid(alpha=.3); ax.legend(fontsize=8, loc='lower left')
ax.set_title('CMOS161 NMOS 100x100 um C-V (quasi-static sim; Dit adds C_it near midgap in QS)', fontsize=9)
fig.tight_layout(); fig.savefig(A / 'cv_compare.png', dpi=130)
