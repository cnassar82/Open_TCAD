import os
from pathlib import Path
os.environ.setdefault('TARGETS', '/home/chris/Open_TCAD/decks/ucbcmos161/targets.json')
spec = '/home/chris/Open_TCAD/decks/ucbcmos180/electrical_analyze.py'
ns = {'__file__': spec}; exec(compile(Path(spec).read_text().split('\nout = {}')[0], 'ea', 'exec'), ns)
M59 = '/home/chris/Open_TCAD/suprem4/experiments/m59_ucb161_well_1d_20261202'
M58 = '/home/chris/Open_TCAD/suprem4/experiments/m58_ucb161_nmos_cv_20261202'
for name, base, L in [('PMOS QM (m58)', f'{M58}/qm_pmos_L2/pmos', 2.0), ('trap1e14 L2', f'{M59}/pmos_trap1e14_L2.0/elec/pmos', 2.0), ('trap1e14 L0.4', f'{M59}/pmos_trap1e14_L0.4/elec/pmos', 0.4)]:
    row = []
    for v in (0, 1, 3):
        f = Path(base) / f'lin_vbs{v}' / 'transfer.dat'
        if not f.exists() or f.stat().st_size == 0: row.append('   -  '); continue
        try:
            x, i = ns['parse'](f); vt, K = ns['vt_k'](x, i, L=L); row.append(f'{-vt:+.3f}({abs(x).max():.1f})')
        except Exception as e: row.append(f'err')
    print(f'{name:16s}', ' '.join(row))
