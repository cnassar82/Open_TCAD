import sys, numpy as np
from pathlib import Path
sys.path.insert(0, '/home/chris/Open_TCAD/suprem_viewer'); import make_genius_contacts as mgc
for f in sys.argv[1:]:
    nodes, tris, regions, codes, rows = mgc.parse_suprem(Path(f), auto_name_electrodes=False)
    idx = mgc.solution_name_to_index(codes)
    d = {}
    for r in rows:
        n = nodes[r.node_index_zero_based + 1]
        if abs(n.x - 0.05) < 0.026: d.setdefault((r.material_id, round(n.y, 5)), []).append(r.values[idx['Boron']])
    ox = sorted((y, max(v)) for (m, y), v in d.items() if m == 1)
    si = sorted((y, max(v)) for (m, y), v in d.items() if m == 3)
    po = sorted((y, max(v)) for (m, y), v in d.items() if m == 4)
    print(f'== {f}: poly bottom {po[-1][1]:.2e}; oxide rows {len(ox)}:', ' '.join(f'{(y-ox[0][0])*1e3:.1f}nm:{b:.1e}' for y, b in ox), f'| Si surface {si[0][1]:.2e}, Si 5nm {next(b for y,b in si if y>=si[0][0]+0.005):.2e}')
