#!/usr/bin/env python3
"""Phase 2 acceptance for the jointly calibrated TED parameters (fit.json):
  1. held-out prediction: Cowern et al. 1990 Fig. 1(a), 25 keV B 2e14, 800 C 15 min and 4 h (not used in the fit);
  2. restart robustness: the Stolk FZ anneal in 10 'continue' segments must run and match the single anneal;
  3. conservation: boron inventory per step from the solver's control volumes (SUPREM4_INVENTORY_DIAG);
  4. time-step refinement: rel.error 1e-3 vs 1e-4 (boron, interstitials).
Writes accept.json and heldout.png.
"""
import json, re, sys, os
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fit as F  # noqa: E402
import common  # noqa: E402

PARAMS = Path(os.environ.get('TED_PARAMS', HERE / 'fit.json'))  # parameter file (diagnosis: TED_PARAMS=fit_no3e14.json)
P = json.loads(PARAMS.read_text())
cards = F.pcards(P); cl_n = P['cl_n']
BL = f" cl.mmax={P['cl_mmax']:g} cl.sh={P['cl_sh']:.5g}" if P.get('cl_mmax') else ''   # cluster interstitial buffer
OUT = HERE / 'out' / ('accept' if PARAMS.name == 'fit.json' else 'accept_' + PARAMS.stem); res = {}
SUFFIX = '' if PARAMS.name == 'fit.json' else '_' + PARAMS.stem

# 1. held-out Cowern 800 C
H = F.CW_REF['heldout_800C']; a = H['asimplanted']; d = np.array(a['depth_um']); c = np.array(a['conc'])
sl = np.polyfit(d[-4:], np.log(c[-4:]), 1); dx = np.arange(d[-1] + 0.005, 0.6, 0.005)
d = np.r_[0.0, d, dx]; c = np.r_[c[0], c, np.exp(np.polyval(sl, dx))]; c = c / np.trapezoid(c, d * 1e-4) * H['dose']
jobs = {}
for key, minutes in (('15min', 15), ('4h', 240)):
    wd = OUT / f'heldout_{key}'; txt = F.cowern_deck(wd, H['dose'], cards, cl_n, T=800, minutes=minutes).replace(f'cl.n={cl_n:g}\n', f'cl.n={cl_n:g}{BL}\n')
    np.savetxt(wd / 'boron.dat', np.c_[d, c], fmt='%.5e'); np.savetxt(wd / 'i311.dat', np.c_[d, np.maximum(c, 1.0)], fmt='%.5e')
    jobs[key] = (txt, wd)
r = common.run_all(jobs)
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(8, 5.5)); ax.semilogy(d, c, 'k-', lw=.8, label='as-implanted (SIMS)')
for i, key in enumerate(('15min', '4h')):
    o = H['annealed'][key]; od = np.array(o['depth_um']); oc = np.array(o['conc'])
    x, Bt = common.profile(jobs[key][1] / 't1.str', 'Boron', depth=0.8)
    e = np.log10(np.interp(od, x, Bt) / oc)
    d17m = float(np.interp(-17, -np.log10(np.maximum(Bt, 1)), x)); d17d = float(np.interp(-17, -np.log10(oc), od))
    res[f'heldout_{key}'] = dict(rms_dec=round(float(np.sqrt(np.mean(e ** 2))), 3), d17_model=round(d17m, 3), d17_data=round(d17d, 3), rc=r[key][0])
    ax.semilogy(od, oc, 'o', color=f'C{i}', ms=4, label=f'{key} (SIMS)'); ax.semilogy(x, Bt, '-', color=f'C{i}', label=f'{key} SUPREM (prediction)')
ax.set_xlim(0, 0.6); ax.set_ylim(1e16, 1e20); ax.legend(fontsize=8); ax.set_xlabel('depth (um)')
ax.set_title('Held out: Cowern 1990 Fig. 1(a), 25 keV B 2e14, 800 C', fontsize=9); fig.tight_layout(); fig.savefig(HERE / f'heldout{SUFFIX}.png', dpi=100)

# 2-4. Stolk FZ: segmented restart, conservation, refinement
base = F.with_cards(F.SK.deck(F.SK_REF, OUT / 'stolk_single').replace('cl.fac=1.9', f'cl.fac=1.9 cl.n={cl_n:g}{BL}'), cards)
seg = base.replace('diffuse time=35 temp=800 nitrogen\n', ''.join(f'diffuse time=3.5 temp=800 nitrogen{" continue" if k else ""}\n' for k in range(10)))
tight = base.replace('method two.dim', 'method two.dim\nmethod boron rel.error=1e-4\nmethod interst rel.error=1e-4')
jobs = {'single': (base, OUT / 'stolk_single'), 'segmented': (seg, OUT / 'stolk_seg'), 'tight': (tight, OUT / 'stolk_tight')}
for k, (t, wd) in jobs.items():
    wd.mkdir(parents=True, exist_ok=True)
    for f in ('boron.dat', 'i311.dat'):
        if wd != OUT / 'stolk_single': (wd / f).write_bytes((OUT / 'stolk_single' / f).read_bytes())
os.environ['SUPREM4_INVENTORY_DIAG'] = '1'
r = common.run_all(jobs)
prof = {}
for k, (t, wd) in jobs.items():
    log = (wd / 'suprem4.log').read_text(errors='replace')
    steps = [float(v) for v in re.findall(r'\[inventory\][^\n]*\(([+-][\d.]+e[+-]\d+)\)', log)]
    ok = (wd / 't1.str').exists()
    res[f'stolk_{k}'] = dict(rc=r[k][0], completed=ok, steps=len(steps), max_step_inventory_change=float(max(map(abs, steps))) if steps else None)
    if ok:
        prof[k] = common.profile(wd / 't1.str', 'Boron', depth=0.8)
for k in ('segmented', 'tight'):
    if k in prof and 'single' in prof:
        (x, a1), (_, b1) = prof['single'], prof[k]; w = a1 > 1e16
        res[f'stolk_{k}']['vs_single_max_dec'] = round(float(np.max(np.abs(np.log10(b1[w] / a1[w])))), 4)
        res[f'stolk_{k}']['vs_single_rms_dec'] = round(float(np.sqrt(np.mean(np.log10(b1[w] / a1[w]) ** 2))), 4)
(HERE / f'accept{SUFFIX}.json').write_text(json.dumps(res, indent=1)); print(json.dumps(res, indent=1))
