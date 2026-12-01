"""Net doping down a vertical cut of a SUPREM structure, on a grid graded from the silicon surface."""
import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem_viewer')]


def net_profile(path, x, depth=4.0, n=600):
    from doping import load_structure
    from suprem_viewer import sample_line_profile
    s = load_structure(path); P, T = s.points, s.triangles
    si = min(P[t, 1].min() for t, r in zip(T, s.triangle_regions)
             if s.regions[int(r)].material == 'Si' and P[t, 0].min() <= x <= P[t, 0].max())
    d = np.concatenate([[0], np.geomspace(2e-4, depth, n - 1)])
    net = np.zeros(n)
    for f, sg in (('PhosphorusActive', 1), ('ArsenicActive', 1), ('BoronActive', -1)):
        if f in s.fields:
            net += sg * np.nan_to_num(sample_line_profile(s, f, False, x, si + 1e-5, x, si + depth, 4000)[1][
                np.clip(np.searchsorted(np.linspace(0, depth, 4000), d), 0, 3999)])
    return d, net
