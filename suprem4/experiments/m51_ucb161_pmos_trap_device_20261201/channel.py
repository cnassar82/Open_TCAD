#!/usr/bin/env python3
"""Channel net doping (mid-gate column) and S/D junction, base vs trap silicide.str."""
import sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / 'decks/ucbcmos161'), str(ROOT / 'suprem_viewer')]
import compare as C  # noqa: E402
for v in ('base', 'trap'):
    s = C.load(HERE / v / 'tr/pmos/silicide.str')
    si = C.column_top(s, C.CH_X, {'Si'}); y, net = C.net_cut(s, C.CH_X, si + 1e-4, si + 2.8); d = y - si
    at = [float(f'{abs(net[np.argmin(np.abs(d - z))]):.3g}') for z in (0.01, 0.05, 0.1, 0.2, 0.4)]
    top = C.column_top(s, C.SD_X, {'TiSi2', 'Si'}); si_top = C.column_top(s, C.SD_X, {'Si'})
    y2, n2 = C.net_cut(s, C.SD_X, top, top + 1.5); d2 = y2 - top
    xj = C.junction(d2, np.where(d2 < si_top - top, 0, n2), start=si_top - top + 0.01)
    print(v, 'channel |net| at 10/50/100/200/400 nm:', at, 'S/D xj', round(xj, 4) if xj else None,
          'n-well xj', round(C.junction(d, net, 0.3) or 0, 3))
