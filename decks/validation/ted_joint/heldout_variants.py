"""Diagnosis: held-out Cowern 800 C (15 min) under single-factor variants of fit_no3e14.json.
    python3 heldout_variants.py out/heldout_variants
"""
import json, sys
from pathlib import Path
import numpy as np
J = Path('/home/chris/Open_TCAD/decks/validation/ted_joint'); sys.path.insert(0, str(J))
import fit as F, common
P = json.loads((J / 'fit_no3e14.json').read_text())
H = F.CW_REF['heldout_800C']; a = H['asimplanted']; d = np.array(a['depth_um']); c = np.array(a['conc'])
sl = np.polyfit(d[-4:], np.log(c[-4:]), 1); dx = np.arange(d[-1] + 0.005, 0.6, 0.005)
d = np.r_[0.0, d, dx]; c = np.r_[c[0], c, np.exp(np.polyval(sl, dx))]; c = c / np.trapezoid(c, d * 1e-4) * H['dose']
cards = F.icards(P['DICI_scale_1000C'], -P['DICI_dE_eV'], P['Ksurf_cm_s'])
V = {'base': dict(cl_n=P['cl_n']), 'cl.n=0': dict(cl_n=0.0), 'no cap': dict(cl_n=P['cl_n'], nocap=True),
     'no clusters': dict(cl_n=0.0, noclus=True), 'no cap, cl.n=0': dict(cl_n=0.0, nocap=True)}
jobs = {}
OUT = Path(sys.argv[1])
for name, v in V.items():
    wd = OUT / name.replace(' ', '').replace(',', '_').replace('=', '')
    t = F.cowern_deck(wd, H['dose'], cards, v['cl_n'], T=800, minutes=15)
    if v.get('nocap'): t = t.replace('deposit oxide thick=0.3 divisions=6\n', '')
    if v.get('noclus'): t = '\n'.join(l for l in t.splitlines() if not l.startswith('boron silicon cl.ac')) + '\n'
    np.savetxt(wd / 'boron.dat', np.c_[d, c], fmt='%.5e'); np.savetxt(wd / 'i311.dat', np.c_[d, np.maximum(c, 1.0)], fmt='%.5e')
    jobs[name] = (t, wd)
r = common.run_all(jobs)
o = H['annealed']['15min']
for name, (t, wd) in jobs.items():
    try:
        x, Bt = common.profile(wd / 't1.str', 'Boron', depth=0.8)
        try: _, Bc = common.profile(wd / 't1.str', 'BCL', depth=0.8); ncl = np.trapezoid(Bc, x * 1e-4)
        except Exception: ncl = float('nan')
        e = np.log10(np.interp(o['depth_um'], x, Bt) / np.array(o['conc']))
        print(f"{name:16s} rc {r[name][0]} d17 {np.interp(-17, -np.log10(np.maximum(Bt,1)), x):.3f} (0.411)  rms {np.sqrt(np.mean(e**2)):.2f} dec  clustered {ncl:.2e}")
    except Exception as ex:
        print(name, 'failed', r[name][0], ex)
