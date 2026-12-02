#!/usr/bin/env python3
"""PMOS process metrics for the m50 variants: S/D junction (from the silicide top, as the benchmark), channel |net|
at 0.1 um, n-well depth, and the metallurgical channel length along the surface under the 0.4 um gate (4.05-4.45 um)."""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / 'decks/ucbcmos161'), str(ROOT / 'suprem_viewer')]
import compare as C  # noqa: E402
from suprem_viewer import sample_line_profile  # noqa: E402


def lateral(s, depth=0.005):
    si = C.column_top(s, 4.25, {'Si'})
    x = np.linspace(3.2, 5.3, 2101); y = si + depth; net = np.zeros_like(x)
    for name, sign in (('PhosphorusActive', 1), ('ArsenicActive', 1), ('BoronActive', -1)):
        if name in s.fields:
            net += sign * np.nan_to_num(sample_line_profile(s, name, False, x[0], y, x[-1], y, len(x))[1])
    k = np.where(np.diff(np.sign(net)) != 0)[0]
    left = [x[i] for i in k if x[i] < 4.25]; right = [x[i] for i in k if x[i] > 4.25]
    return (float(right[0] - left[-1]) if left and right else None), float(np.max(net[(x > 4.2) & (x < 4.3)]))


rows = {}
for v in ('A', 'D', 'C', 'B'):
    f = HERE / v / 'silicide.str'
    if not f.exists(): rows[v] = 'missing'; continue
    s = C.load(f)
    top = C.column_top(s, C.SD_X, {'TiSi2', 'Si'}); si_top = C.column_top(s, C.SD_X, {'Si'})
    y, net = C.net_cut(s, C.SD_X, top, top + 1.5); d = y - top
    xj = C.junction(d, np.where(d < si_top - top, 0, net) + 0, start=si_top - top + 0.01)
    si = C.column_top(s, C.CH_X, {'Si'}); y, net = C.net_cut(s, C.CH_X, si + 1e-4, si + 2.8)
    well = C.junction(y - si, net, 0.3); ch = float(np.abs(net[np.argmin(np.abs((y - si) - 0.1))]))
    ch_s = float(np.abs(net[np.argmin(np.abs((y - si) - 0.01))]))
    lmet, mid = lateral(s)
    rows[v] = dict(xj_sd_um=round(xj, 4) if xj else None, channel_0p1um=float(f'{ch:.3g}'), channel_10nm=float(f'{ch_s:.3g}'),
                   nwell_um=round(well, 3) if well else None, L_met_um=round(lmet, 4) if lmet else None, net_mid_gate_5nm=float(f'{mid:.3g}'))
print(json.dumps(rows, indent=1)); (HERE / 'metrics.json').write_text(json.dumps(rows, indent=1))
print('measured: xj 0.265 (SRP), channel @0.1 um 6.8e16 (SRP; UCB C-V ~1.8e17 TSUPREM4); PMOS |Vt| 0.55 / 0.63 V, gamma 0.40 / 0.34')
