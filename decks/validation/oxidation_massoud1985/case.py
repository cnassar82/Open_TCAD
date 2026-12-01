#!/usr/bin/env python3
"""Dry oxidation of (100) silicon, 800-1000 C, against Massoud, Plummer & Irene, JECS 132, 1745 (1985).

One 1D column per temperature, a starting oxide (--x0, default 15 A: the paper's 7 A native oxide plus the
fast first stage that one thin-regime term cannot resolve; fitted 15.1 +- 0.3 A), dry O2 in steps to the digitized readings of Fig. 2 (from ~20 A to ~600 A); the oxide thickness after
each step against the data.  Tests SUPREM's dry (100) rate constants and its thin-regime term
(oxide ... thinox.0 / thinox.e / thinox.l, Massoud's model).

    python3 decks/validation/oxidation_massoud1985/case.py [--models default|calibrated|FILE] [--out DIR]

Pass: rms log error <= 5 % over each isotherm (the paper's reproducibility is 2 %), and the thin part
(< 100 A) within 15 %.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402



def deck(T, times, models, x0_A):
    lines = [common.column(surface=0.001, depth=0.5),
             common.model_cards(models),
             'method vertical',
             f'deposit oxide thick={x0_A * 1e-4:g} divisions=1']
    prev = 0.0
    for k, t in enumerate(times):
        lines += [f'diffuse time={t - prev:.6g} temp={T} dry', f'structure outfile=t{k:03d}.str']
        prev = t
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--models', default='default')
    p.add_argument('--out', type=Path, default=HERE / 'out')
    p.add_argument('--x0', type=float, default=15.0, help='starting oxide (A)')
    a = p.parse_args()
    ref = json.loads((HERE / 'reference.json').read_text())['fig2']['isotherms']
    jobs = {}
    for T, d in ref.items():
        t = np.array(d['t_min']); keep = np.r_[True, np.diff(t) > 0.02 * t[1:]]  # skip near-duplicate times
        jobs[T] = (deck(T, t[keep], a.models, a.x0), a.out / f'T{T}')
        ref[T]['t_run'] = t[keep]; ref[T]['x_run'] = np.array(d['x_A'])[keep]
    res = common.run_all(jobs)
    out, ok_all = {}, True
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 5.5))
    for i, (T, d) in enumerate(ref.items()):
        rc, _ = res[T]
        sim = np.array([common.layer_thickness_um(a.out / f'T{T}' / f't{k:03d}.str') * 1e4
                        if (a.out / f'T{T}' / f't{k:03d}.str').exists() else np.nan for k in range(len(d['t_run']))])
        err = np.log(sim / d['x_run']); err[d['x_run'] <= a.x0] = np.nan
        thin = (d['x_run'] < 100) & (d['x_run'] > a.x0)   # readings below the start oxide: not modelled
        rms, thin_max = float(np.sqrt(np.nanmean(err ** 2))), float(np.nanmax(np.abs(err[thin]))) if thin.any() else 0.0
        ok = rc == 0 and rms <= 0.05 and thin_max <= 0.15
        ok_all &= ok
        out[T] = {'rc': rc, 'rms_log_err': round(rms, 4), 'thin_max_log_err': round(thin_max, 4), 'pass': bool(ok),
                  'sim_A': [round(v, 1) for v in sim], 'data_A': list(d['x_run']), 't_min': list(d['t_run'])}
        c = f'C{i}'
        ax.loglog(d['t_run'], d['x_run'], 'o', ms=3, color=c, mfc='none', label=f'{T} C data')
        ax.loglog(d['t_run'], sim, '-', color=c, label=f'{T} C SUPREM ({100 * rms:.0f} % rms)')
        print(f'{T} C: rms {100 * rms:5.1f} %, thin (<100 A) max {100 * thin_max:5.1f} %  {"PASS" if ok else "FAIL"}')
    ax.set_xlabel('oxidation time (min)'); ax.set_ylabel('oxide thickness (A)'); ax.set_ylim(10, 1000)
    ax.set_title(f'Dry O2, (100): Massoud 1985 Fig. 2 vs SUPREM ({Path(a.models).name} models, start {a.x0:g} A)', fontsize=9)
    ax.legend(fontsize=7, ncol=2); ax.grid(which='both', alpha=.3); fig.tight_layout()
    fig.savefig(a.out / 'massoud1985.png', dpi=110)
    (a.out / 'result.json').write_text(json.dumps({'case': 'oxidation_massoud1985', 'models': a.models,
                                                   'pass': ok_all, 'isotherms': out}, indent=1))
    print('PASS' if ok_all else 'FAIL', a.out / 'massoud1985.png')
    return 0 if ok_all else 1


if __name__ == '__main__':
    sys.exit(main())
