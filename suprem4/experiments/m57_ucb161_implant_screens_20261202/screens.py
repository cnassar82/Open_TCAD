#!/usr/bin/env python3
"""Layers above silicon right before every implant (CMOS161_SAVE_PRE_IMPLANT structures) vs the run sheet / UCB.
Column per implant: where the implant matters (well / field / channel / S/D)."""
import sys, json
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path[:0] = ['/home/chris/Open_TCAD/decks/ucbcmos161', '/home/chris/Open_TCAD/suprem_viewer']
import compare as C
import matplotlib.tri as mt
# (device, n): (implant, column x, reference)
REF = {('pmos', 1): ('n-well P 150 keV', 4.25, 'pad oxide: target 250 A, UCB deck 280 A'),
       ('pmos', 2): ('p-well B 60 keV (masked in PMOS)', 4.25, 'resist + nitride + pad oxide (blocking)'),
       ('pmos', 3): ('Vt P 30 keV', 4.25, 'screen oxide: target 250 A, measured 200 A'),
       ('pmos', 4): ('LDD BF2 10 keV', 2.75, 'gate oxide 80 A (UCB: poly etch stops on it)'),
       ('pmos', 5): ('LDD BF2 10 keV (180 deg)', 2.75, 'gate oxide 80 A'),
       ('pmos', 6): ('S/D B 20 keV', 2.75, 'spacer etch to endpoint: ~bare Si (UCB deck ~80 A)'),
       ('nmos', 1): ('n-well P 150 keV (masked in NMOS)', 4.25, 'resist + nitride + pad oxide (blocking)'),
       ('nmos', 2): ('p-well B 60 keV', 4.25, 'pad oxide: target 250 A, UCB deck 280 A'),
       ('nmos', 3): ('field B 80 keV', 0.75, 'pad oxide (nitride opened): UCB measured 300 A'),
       ('nmos', 4): ('Vt BF2 50 keV', 4.25, 'screen oxide: target 250 A, measured 200 A'),
       ('nmos', 5): ('LDD As 30 keV', 2.75, 'gate oxide 80 A'),
       ('nmos', 6): ('LDD As 30 keV (180 deg)', 2.75, 'gate oxide 80 A'),
       ('nmos', 7): ('S/D P 40 keV', 2.75, 'spacer etch to endpoint: ~bare Si (UCB deck ~80 A)')}
rows = []
for dev in ('pmos', 'nmos'):
    for f in sorted((HERE / 'tr' / dev).glob('pre_implant_*.str'), key=lambda p: int(p.name.split('_')[2])):
        n = int(f.name.split('_')[2]); name, x, ref = REF[(dev, n)]
        s = C.load(f); P = np.asarray(s.points); T = np.asarray(s.triangles); R = np.asarray(s.triangle_regions)
        tri = mt.Triangulation(P[:, 0], P[:, 1], T); finder = tri.get_trifinder()
        y = np.linspace(P[:, 1].min() - 0.01, P[:, 1].max(), 60000)
        idx = finder(np.full_like(y, x), y)
        mats = np.array([s.regions[int(R[i])].material if i >= 0 else 'gas' for i in idx])
        si = np.where(mats == 'Si')[0]
        stack, dy = [], y[1] - y[0]
        if len(si):
            above = mats[:si[0]]
            cur, cnt = None, 0
            for m in above:
                if m != cur:
                    if cur not in (None, 'gas'): stack.append((cur, cnt * dy))
                    cur, cnt = m, 0
                cnt += 1
            if cur not in (None, 'gas'): stack.append((cur, cnt * dy))
        txt = ' + '.join(f'{m} {t * 1e4:.0f} A' for m, t in stack) or 'bare Si'
        rows.append(dict(device=dev, n=n, implant=name, x=x, deck=txt, reference=ref))
        print(f'{dev} {n} {name:34s} x={x:4.2f}  deck: {txt:40s}  ref: {ref}')
(HERE / 'screens.json').write_text(json.dumps(rows, indent=1))
