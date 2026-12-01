#!/usr/bin/env python3
"""Compare MDRANGE depth distributions (range.out: depth in A, counts) with SUPREM as-implanted
profiles (chemical concentration down a 1D column), both normalised to the dose.

    mdrange_compare.py OUT.png 'label:mdrange_dir:dose' ... -- 'label:suprem.str:Species' ...
"""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt


def mdrange(d, dose):
    """range.out of a run folder, or the sum over its seed sub-folders (identical bins)"""
    files = sorted(Path(d).glob('s*/range.out')) or [Path(d) / 'range.out']
    tabs = [np.atleast_2d(np.loadtxt(f)) for f in files]
    w = tabs[0][1, 0] - tabs[0][0, 0]          # bin width (A), same for all seeds
    n = int(round(max(t[:, 0].max() for t in tabs) / w)) + 1
    c = np.zeros(n)                            # counts on the union of the bins (seeds end at
    for t in tabs:                             # different depths: no truncation to the shortest)
        for z0, c0 in t:
            c[int(round(z0 / w))] += c0
    z = np.arange(n) * w * 1e-4                # um
    w = np.gradient(z)
    conc = c / (c.sum() * w * 1e-4) * dose     # cm-3
    return z, conc


def suprem(path, species):
    from profile1d import ROOT  # noqa: path setup
    from doping import load_structure
    from suprem_viewer import sample_line_profile
    s = load_structure(path)
    P, T = s.points, s.triangles
    si = min(P[t, 1].min() for t, r in zip(T, s.triangle_regions) if s.regions[int(r)].material == 'Si')
    d = np.linspace(0, 0.8, 1600)
    return d, np.nan_to_num(sample_line_profile(s, species, False, 0.5, si + 1e-6, 0.5, si + 0.8, 1600)[1])


def depth_at(z, c, frac):
    k = int(np.argmax(c)); pk = c[k]
    tail = np.where(c[k:] < frac * pk)[0]
    return z[k + tail[0]] if len(tail) else np.nan


if __name__ == '__main__':
    out = sys.argv[1]
    i = sys.argv.index('--')
    fig, ax = plt.subplots(figsize=(8, 5), layout='constrained')
    for item in sys.argv[2:i]:
        lab, d, dose = item.split(':')
        z, c = mdrange(d, float(dose)); ax.semilogy(z, c, lw=1.8, label=lab)
        print('%-36s peak %.2e  depth at 1e-2 / 1e-3 of peak: %.3f / %.3f um' % (lab, c.max(), depth_at(z, c, 1e-2), depth_at(z, c, 1e-3)))
    for item in sys.argv[i + 1:]:
        lab, f, sp = item.split(':')
        z, c = suprem(f, sp); ax.semilogy(z, c, '--', lw=1.5, label=lab)
        print('%-36s peak %.2e  depth at 1e-2 / 1e-3 of peak: %.3f / %.3f um' % (lab, c.max(), depth_at(z, c, 1e-2), depth_at(z, c, 1e-3)))
    ax.set(xlabel='depth (um)', ylabel='concentration (cm$^{-3}$)', xlim=(0, 0.6)); ax.grid(alpha=.3, which='both'); ax.legend(fontsize=8)
    ax.set_ylim(bottom=ax.get_ylim()[1] * 1e-5)
    fig.savefig(out, dpi=130)
