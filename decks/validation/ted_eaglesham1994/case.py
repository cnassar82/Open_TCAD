#!/usr/bin/env python3
"""Transient enhanced diffusion of B marker spikes after a 40 keV, 5e13 Si implant, 815 C, against
Eaglesham, Stolk, Gossmann & Poate, APL 65, 2305 (1994), Fig. 1.

1D column: the digitized as-deposited B superlattice (profile card), a '+1' interstitial excess equal to
the Si dose at the Si range (profile interstitial; Eaglesham's Fig. 4b: 5.0e13 cm-2 in {311} defects),
anneal at 815 C in N2 for 10 and 30 min; B against the annealed SIMS band.  Without an interstitial
cluster ({311}) model the excess is free at t = 0; the {311} model stores it and releases it with the
measured k = 0.024 / s (Fig. 4b).

    python3 decks/validation/ted_eaglesham1994/case.py [--models default|calibrated|FILE] [--method two.dim]

Metric: rms log10 error of B over 300-6900 A (inside the measured 10 / 30 min band counts as 0), and
per-spike peak ratios.  Reported, no pass bar yet (no {311} model to test).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402


def asdep(ref, depth_A):
    out = np.zeros_like(depth_A, float)
    for lc, x0, l1, l2 in ref['fig1']['asdep_spikes']['rows']:
        z = depth_A - x0
        out += 10 ** lc * np.where(z < 0, np.exp(np.clip(z / l1, -700, 0)), np.exp(-np.clip(z / l2, 0, 700)))
    return out


def deck(ref, workdir, models, method, plus_one=True):
    workdir.mkdir(parents=True, exist_ok=True)
    y = np.arange(0, 1.0001, 0.0005)                       # um, 5 A
    np.savetxt(workdir / 'boron.dat', np.c_[y, np.maximum(asdep(ref, y * 1e4), 1.0)], fmt='%.5e')
    si = ref['si_implant_assumed']
    gauss = 5e13 / (np.sqrt(2 * np.pi) * si['dRp_um'] * 1e-4) * np.exp(-0.5 * ((y - si['Rp_um']) / si['dRp_um']) ** 2)
    np.savetxt(workdir / 'inter.dat', np.c_[y, np.maximum(gauss, 1.0)], fmt='%.5e')
    lines = [common.column(init='boron conc=1e15', surface=0.001, depth=5.0, bulk=0.2,
                           extra_lines=['line y loc=0.75 spac=0.0012', 'line y loc=1.5 spac=0.02']),
             common.model_cards(models), f'method {method}',
             'profile boron infile=boron.dat',
             *(['profile interst infile=inter.dat'] if plus_one else []),
             'structure outfile=t0.str',
             'diffuse time=10 temp=815 nitrogen', 'structure outfile=t10.str',
             'diffuse time=20 temp=815 nitrogen', 'structure outfile=t30.str']
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--models', default='default')
    p.add_argument('--method', default='two.dim')
    p.add_argument('--out', type=Path, default=HERE / 'out')
    a = p.parse_args()
    ref = json.loads((HERE / 'reference.json').read_text())
    cases = {'+1 interstitials': (a.method, True), 'no implant (inert)': ('fermi', False)}
    jobs = {name: (deck(ref, a.out / tag, a.models, m, po), a.out / tag)
            for (name, (m, po)), tag in zip(cases.items(), ('plus1', 'inert'))}
    res = common.run_all(jobs)
    ann = ref['fig1']['annealed']; dA = np.array(ann['depth_A']); lo, hi, mid = (np.array(ann[k]) for k in ('lo', 'hi', 'mid'))
    win = (dA > 300) & (dA < 6900)
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.fill_between(dA, lo, hi, color='0.75', label='SIMS 10 / 30 min (band)')
    yy = np.linspace(0, 7000, 1400); ax.semilogy(yy, asdep(ref, yy), 'k:', lw=.8, label='as-deposited (digitized fit)')
    out = {}
    for (name, _), tag, c in zip(cases.items(), ('plus1', 'inert'), ('C3', 'C0')):
        rc, _ = res[name]
        for t, ls in (('t10', '-'), ('t30', '--')):
            f = a.out / tag / f'{t}.str'
            if not f.exists():
                print(f'{name}: {t} missing (rc {rc})'); continue
            d, b = common.profile(f, 'Boron', depth=0.75)
            sim = np.interp(dA, d * 1e4, b)
            e = np.log10(np.maximum(sim, 1e10)) - np.log10(np.clip(sim, lo, hi))   # 0 inside the band
            rms = float(np.sqrt(np.mean(e[win] ** 2)))
            # per-spike peak, simulated / measured (band midpoint), spikes at the as-deposited depths
            ratios = []
            for lc, x0, *_ in ref['fig1']['asdep_spikes']['rows']:
                w = np.abs(dA - x0) < 250
                ratios.append(round(float(np.interp(dA[w], d * 1e4, b).max() / mid[w].max()), 2))
            out[f'{name} {t}'] = {'rc': rc, 'rms_log10_outside_band': round(rms, 3), 'spike_peak_ratio': ratios}
            print(f'    spike peaks sim / SIMS: {ratios}')
            ax.semilogy(d * 1e4, b, ls, color=c, lw=1, label=f'{name}, {t[1:]} min (rms {rms:.2f} dec)')
            print(f'{name:20} {t[1:]:>2} min: rms log10 error outside the SIMS band {rms:.2f} decades')
    ax.set_xlim(0, 7000); ax.set_ylim(1e16, 3e19); ax.set_xlabel('depth (A)'); ax.set_ylabel('B (cm-3)')
    ax.axvline(1000, color='0.5', ls=':', lw=.8)
    ax.set_title(f'TED of B spikes, 40 keV Si 5e13, 815 C: Eaglesham 1994 Fig. 1 vs SUPREM ({a.method}, {Path(a.models).name})', fontsize=9)
    ax.legend(fontsize=7, loc='lower right'); fig.tight_layout(); fig.savefig(a.out / 'eaglesham1994.png', dpi=110)
    (a.out / 'result.json').write_text(json.dumps({'case': 'ted_eaglesham1994', 'models': a.models, 'method': a.method,
                                                   'results': out}, indent=1))
    print(a.out / 'eaglesham1994.png')


if __name__ == '__main__':
    main()
