"""Channel (Si) and gate-oxide doping under the gate centre, vs depth below the Si surface."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, '/home/chris/Open_TCAD/suprem_viewer')
import make_genius_contacts as mgc
path = Path(sys.argv[1]); xc = float(sys.argv[2])
nodes, tris, regions, codes, rows = mgc.parse_suprem(path, auto_name_electrodes=False)
idx = mgc.solution_name_to_index(codes)
keys = [k for k in ('Boron', 'BoronActive', 'Phosphorus', 'PhosphorusActive', 'Arsenic', 'Fluorine') if k in idx]
for mat, name in ((3, 'silicon'), (1, 'oxide')):
    rs = [r for r in rows if r.material_id == mat and abs(nodes[r.node_index_zero_based + 1].x - xc) < 0.02]
    ys = np.array([nodes[r.node_index_zero_based + 1].y for r in rs])
    if mat == 3:
        y0 = ys.min(); print(f'{name}: surface y = {y0:.4f} um')
    else:
        rs = [r for r, y in zip(rs, ys) if y0 - 0.012 < y <= y0 + 1e-4]; ys = np.array([nodes[r.node_index_zero_based + 1].y for r in rs]); print(name)
    print('   d(nm) ' + ' '.join(f'{k:>16s}' for k in keys))
    for r, y in sorted(zip(rs, ys), key=lambda t: t[1]):
        d = (y - y0) * 1000
        if mat == 1 or d < 1 or d in () or any(abs(d - t) < 0.6 for t in (2, 5, 10, 20, 30, 50, 80, 120, 200)):
            print(f'   {d:6.1f} ' + ' '.join(f'{r.values[idx[k]]:16.3e}' for k in keys))
