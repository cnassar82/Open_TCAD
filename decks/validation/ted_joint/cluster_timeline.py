"""Diagnosis: time line of the {311} store, clustered boron, bound interstitials and the 1e17 depth for
Cowern 900 C / 3e14 (fit set) and 800 C / 2e14 (held-out), joint-fit parameters (fit.json), cl.n as fitted and 0.
    python3 cluster_timeline.py out/timeline
"""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import fit as F, common
P = json.loads((HERE / 'fit.json').read_text()); cards = F.icards(P['DICI_scale_1000C'], -P['DICI_dE_eV'], P['Ksurf_cm_s'])
OUT = Path(sys.argv[1]); KB = 8.617e-5
CASES = {'900C_3e14': (900, 3e14, None, [2, 5, 15, 60, 300, 900]), '800C_2e14': (800, 2e14, 'heldout_800C', [10, 30, 100, 300, 900])}
jobs = {}
for name, (T, dose, held, ts) in CASES.items():
    for cln in (P['cl_n'], 0.0):
        wd = OUT / f'{name}_cln{cln:.2f}'
        txt = F.cowern_deck(wd, dose, cards, cln, T=T, minutes=1)
        if held:
            a = F.CW_REF[held]['asimplanted']; d = np.array(a['depth_um']); c = np.array(a['conc'])
            sl = np.polyfit(d[-4:], np.log(c[-4:]), 1); dx = np.arange(d[-1] + 0.005, 0.6, 0.005)
            d = np.r_[0.0, d, dx]; c = np.r_[c[0], c, np.exp(np.polyval(sl, dx))]; c = c / np.trapezoid(c, d * 1e-4) * dose
            np.savetxt(wd / 'boron.dat', np.c_[d, c], fmt='%.5e'); np.savetxt(wd / 'i311.dat', np.c_[d, np.maximum(c, 1.0)], fmt='%.5e')
        seg, prev = [], 0
        for k, t in enumerate(ts):
            seg.append(f'diffuse time={(t - prev) / 60:.6g} temp={T} nitrogen{" continue" if k else ""}'); seg.append(f'structure outfile=s{t}.str'); prev = t
        txt = txt.replace(f'diffuse time=1 temp={T} nitrogen\nstructure outfile=t1.str', '\n'.join(seg))
        jobs[(name, cln)] = (txt, wd)
r = common.run_all(jobs)
for (name, cln), (txt, wd) in jobs.items():
    print(f'== {name} cl.n {cln:.2f} rc {r[(name, cln)][0]}')
    for t in CASES[name][3]:
        f = wd / f's{t}.str'
        if not f.exists(): print(f'  {t}s missing'); continue
        x, B = common.profile(f, 'Boron', depth=0.8); _, C = common.profile(f, 'BoronClustered', depth=0.8)
        _, I3 = common.profile(f, 'I311', depth=0.8); _, I = common.profile(f, 'Interstitial', depth=0.8)
        ig = lambda v: np.trapezoid(v, x * 1e-4)
        d17 = np.interp(-17, -np.log10(np.maximum(B, 1)), x)
        print(f'  t {t:4d}s  d17 {d17:.3f}  I311 {ig(I3):.2e}  BCL {ig(C):.2e}  bound I {cln * ig(C):.2e}  free I {ig(I):.2e}  I(0.3um) {np.interp(0.3, x, I):.2e}')
