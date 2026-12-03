"""Stray boron under the gate: max boron in Si (top 30 nm) and gate oxide away from the LDD edges (> 0.1 um in)."""
import sys, numpy as np
from pathlib import Path
sys.path.insert(0, '/home/chris/Open_TCAD/suprem_viewer'); import make_genius_contacts as mgc
for f in sys.argv[1:]:
    nodes, tris, regions, codes, rows = mgc.parse_suprem(Path(f), auto_name_electrodes=False)
    idx = mgc.solution_name_to_index(codes)
    px = [nodes[r.node_index_zero_based + 1].x for r in rows if r.material_id == 4]; gl, gr = min(px), max(px)
    sy = min(nodes[r.node_index_zero_based + 1].y for r in rows if r.material_id == 3 and gl < nodes[r.node_index_zero_based + 1].x < gr)
    out = []
    for mat, nm, lo, hi in ((3, 'Si', sy, sy + 0.03), (1, 'gox', sy - 0.012, sy + 1e-4)):
        best = (0, 0)
        for r in rows:
            n = nodes[r.node_index_zero_based + 1]
            if r.material_id == mat and gl + 0.1 < n.x < gr - 0.1 and lo <= n.y <= hi:
                b = r.values[idx['Boron']]
                if b > best[0]: best = (b, n.x)
        out.append(f'{nm} max B {best[0]:.1e} at x={best[1]:.3f}')
    print(f'{"/".join(Path(f).parts[-5:-2]):45s} {Path(f).stem:13s} gate {gl:.2f}-{gr:.2f}  ' + '  '.join(out))
