#!/usr/bin/env python3
"""Time-averaged interstitial supersaturation vs depth (Stolk et al., JAP 81, 6031 (1997), Fig. 12) for the
{311} / trap TED model (prototype: ../ted_eaglesham1994/proto311b.py), 790 C and 670 C.

    python3 decks/validation/ted_stolk1997/case.py [--traps 1e18] [--deff 1.3e-12] [--plot]

Metric: rms log10(<I>/I*) error over all 25 points; per series.
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'ted_eaglesham1994'))
import proto311b  # noqa: E402


def evaluate(traps=1e18, deff=1.3e-12, k311_scale=1.0, plot=False, out=None, quiet=False, aT=None, irreversible=False):
    ref = json.loads((HERE / 'reference.json').read_text())['fig12']['series']
    eref = json.loads((HERE.parent / 'ted_eaglesham1994' / 'reference.json').read_text())
    errs, rows = [], {}
    for T in (790, 670):
        ser = {k: v for k, v in ref.items() if v['T_C'] == T}
        times = sorted(v['t_s'] for v in ser.values())
        res, par = proto311b.run(T_C=T, times=tuple(times), traps=traps, deff_790=deff, cluster=False, ref=eref,
                                 k311_scale=k311_scale, aT=aT, irreversible=irreversible)
        for k, v in ser.items():
            xum, B, S, Sav = res[v['t_s']]
            m = np.interp(np.array(v['depth_A']) / 1e4, xum, Sav)
            e = np.log10(m) - np.log10(v['S']); errs += list(e)
            rows[k] = (v['depth_A'], v['S'], m)
            if not quiet:
                print(f"{k:12} model {np.round(m, 1).tolist()}  data {v['S']}  rms {np.sqrt(np.mean(e ** 2)):.2f} dec")
    rms = float(np.sqrt(np.mean(np.square(errs))))
    if plot:
        import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(7, 5))
        for i, (k, (d, s, m)) in enumerate(rows.items()):
            ax.semilogy(d, s, 'o', color=f'C{i}', label=f'{k} Stolk'); ax.semilogy(d, m, '-', color=f'C{i}', label=f'{k} model')
        ax.set_xlabel('depth (A)'); ax.set_ylabel('<I>/I*'); ax.legend(fontsize=7, ncol=2)
        ax.set_title(f'Stolk 1997 Fig. 12 vs {{311}}/trap prototype (traps {traps:.1e}, D_eff {deff:.1e}): rms {rms:.2f} dec', fontsize=9)
        out = out or HERE / 'out'; out.mkdir(exist_ok=True); fig.tight_layout(); fig.savefig(out / 'stolk_fig12.png', dpi=100)
    return rms


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--traps', type=float, default=1e18); p.add_argument('--deff', type=float, default=1.3e-12)
    p.add_argument('--plot', action='store_true'); a = p.parse_args()
    print('rms log10 error, all points: %.2f decades' % evaluate(a.traps, a.deff, plot=a.plot))
