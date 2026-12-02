"""Doping in the gate poly of the C-V column, vs distance above the gate oxide (column centre)."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, '/home/chris/Open_TCAD/suprem_viewer')
import make_genius_contacts as mgc
for path in sys.argv[1:]:
    nodes, tris, regions, codes, rows = mgc.parse_suprem(Path(path), auto_name_electrodes=False)
    idx = mgc.solution_name_to_index(codes)
    keys = [k for k in idx if k.lower().startswith(('phos', 'boron', 'arsen')) or 'Active' in k]
    pr = [r for r in rows if r.material_id == 4]
    x = np.array([nodes[r.node_index_zero_based + 1].x for r in pr]); y = np.array([nodes[r.node_index_zero_based + 1].y for r in pr])
    xc = 0.5 * (x.min() + x.max()); sel = np.abs(x - xc) < 0.3 * (x.max() - x.min())
    ybot = y[sel].max()          # SUPREM y down: poly bottom = gate-oxide interface
    print(Path(path).parent.parent.name, Path(path).parent.name, f'poly {y[sel].min():.4f}..{ybot:.4f} um')
    order = np.argsort(-y[sel]); rs = [pr[i] for i in np.where(sel)[0][order]]
    print('   d(nm) ' + ' '.join(f'{k:>16s}' for k in keys))
    seen = set()
    for r in rs:
        d = round((ybot - nodes[r.node_index_zero_based + 1].y) * 1000, 0)
        if d in seen or d > 200: continue
        seen.add(d)
        if d in (0, 1, 2, 3, 5, 8, 10, 15, 20, 30, 50, 100, 150, 200) or len(seen) < 3:
            print(f'   {d:5.0f} ' + ' '.join(f'{r.values[idx[k]]:16.3e}' for k in keys))
