"""Vt (linear extrapolation, L = 2 um) from whatever part of each transfer sweep exists."""
import os, sys
from pathlib import Path
os.environ.setdefault('TARGETS', '/home/chris/Open_TCAD/decks/ucbcmos161/targets.json')
spec = '/home/chris/Open_TCAD/decks/ucbcmos180/electrical_analyze.py'
ns = {'__file__': spec}; exec(compile(Path(spec).read_text().split('\nout = {}')[0], 'ea', 'exec'), ns)
M56 = '/home/chris/Open_TCAD/suprem4/experiments/m56_ucb161_long_channel_20261202'
cases = [('measured NMOS', None, 1), ('NMOS m56 no QM', f'{M56}/nmos_L2/elec/nmos', 1), ('NMOS QM', 'qm_nmos_L2/nmos', 1),
         ('NMOS QM + P 9e18', 'final_nmos_L2/elec/nmos', 1),
         ('measured PMOS', None, -1), ('PMOS m56 no QM', f'{M56}/pmos_L2_base_noact/elec/pmos', -1), ('PMOS QM', 'qm_pmos_L2/pmos', -1)]
meas = {1: '+0.671 +0.932 +1.173', -1: '-0.602 -0.856 -1.158'}
for name, base, s in cases:
    if base is None: print(f'{name:18s} {meas[s]}'); continue
    row = []
    for v in (0, 1, 3):
        f = Path(base) / f'lin_vbs{v}' / 'transfer.dat'
        if not f.exists(): row.append('   -  '); continue
        x, i = ns['parse'](f)
        if x.max() < abs(meas[s].split()[[0, 1, 3].index(v)].__float__() if False else 0) : pass
        vt, K = ns['vt_k'](x, i, L=2.0); row.append(f'{s * vt:+.3f}' + ('' if x.max() > 3.2 else f'({x.max():.1f})'))
    print(f'{name:18s}', ' '.join(row))
