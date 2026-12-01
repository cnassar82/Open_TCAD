#!/usr/bin/env python3
"""Sheet resistance of a doped layer in a SUPREM structure (1D cut at x): Rs = 1 / (q int (n mu_n + p mu_p) dy)
from the active doping, with Caughey-Thomas bulk mobility (Si, 300 K); for poly a lower bound (no grain
boundary scattering).  Integration stops at the first junction below the surface unless --no-junction.

    sheet_res.py STR --mat Si|Poly --type n|p [--x 0.5] [--depth um] [--no-junction] [--background cm-3]
"""
import argparse, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from profile1d import ROOT  # noqa: F401 (path setup)

Q = 1.602e-19
MU_N = lambda N: 65 + 1265 / (1 + (N / 8.5e16) ** 0.72)
MU_P = lambda N: 47.7 + 447.3 / (1 + (N / 6.3e16) ** 0.76)


def sheet_res(path, mat, ntype, x=0.5, depth=None, junction=True, background=0.0):
    from doping import load_structure
    from suprem_viewer import sample_line_profile
    s = load_structure(path); P, T = s.points, s.triangles
    ys = [P[t, 1] for t, r in zip(T, s.triangle_regions)
          if s.regions[int(r)].material == mat and P[t, 0].min() <= x <= P[t, 0].max()]
    y0 = min(v.min() for v in ys); y1 = max(v.max() for v in ys) if depth is None else y0 + depth
    y = np.linspace(y0 + 1e-5, y1 - 1e-5, 4000)
    g = lambda f: np.nan_to_num(sample_line_profile(s, f, False, x, y[0], x, y[-1], 4000)[1]) if f in s.fields else 0 * y
    D = g('PhosphorusActive') + g('ArsenicActive'); A = np.maximum(g('BoronActive') - (0 if ntype else background), 0)
    N = D + A; net = (D - A) if ntype else (A - D); mu = MU_N(N) if ntype else MU_P(N)
    m = net > 0
    if junction:
        k = np.where(~m)[0]
        if len(k):
            m[k[0]:] = False
    return 1 / np.trapezoid(np.where(m, Q * net * mu, 0), (y - y0) * 1e-4)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('str'); p.add_argument('--mat', default='Si'); p.add_argument('--type', choices='np', required=True)
    p.add_argument('--x', type=float, default=0.5); p.add_argument('--depth', type=float)
    p.add_argument('--no-junction', action='store_true'); p.add_argument('--background', type=float, default=0.0)
    a = p.parse_args()
    print('%.1f' % sheet_res(a.str, a.mat, a.type == 'n', a.x, a.depth, not a.no_junction, a.background))
