"""Vt / K / SS from (possibly partial) transfer.dat files, all truncated to the same Vg range for a fair comparison."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, '/home/chris/Open_TCAD/decks/ucbcmos180')
import importlib.util
spec = importlib.util.spec_from_file_location('ea', '/home/chris/Open_TCAD/decks/ucbcmos180/electrical_analyze.py')
src = Path(spec.origin).read_text().split('\nout = {}')[0]
import os; os.environ.setdefault('TARGETS', '/home/chris/Open_TCAD/decks/ucbcmos161/targets.json')
ns = {'__file__': spec.origin}; exec(compile(src, 'ea', 'exec'), ns)
M56 = Path('/home/chris/Open_TCAD/suprem4/experiments/m56_ucb161_long_channel_20261202/nmos_L2/elec/nmos')
M58 = Path('/home/chris/Open_TCAD/suprem4/experiments/m58_ucb161_nmos_cv_20261202')
vmax = float(sys.argv[1]) if len(sys.argv) > 1 else 1.25
for name, base in (('no Dit (m56)', M56), ('Dit 5e11', M58 / 'tr_dit5e11/nmos'), ('Dit 1e12', M58 / 'tr_dit1e12/nmos')):
    row = []
    for v in (0, 1, 3):
        f = base / f'lin_vbs{v}' / 'transfer.dat'
        if not f.exists(): row.append('   -  '); continue
        x, i = ns['parse'](f)
        k = x <= vmax + 1e-9; x, i = x[k], i[k]
        vt, K = ns['vt_k'](x, i, L=2.0)
        s = ns['ss'](x, i) if v == 0 else None
        row.append(f'Vt{v} {vt:+.3f}' + (f' K {K:.0f} SS {s:.1f}' if v == 0 else '') + f' (to {x.max():.2f} V)')
    print(f'{name:14s}', ' | '.join(row))
