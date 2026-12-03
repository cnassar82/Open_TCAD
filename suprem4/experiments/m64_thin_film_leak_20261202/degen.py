"""Degenerate dielectric elements: zero/near-zero area triangles (max angle > 179 deg) and duplicate points."""
import sys, math
from pathlib import Path
sys.path.insert(0, '/home/chris/Open_TCAD/suprem_viewer'); import make_genius_contacts as mgc
for f in sys.argv[1:]:
    nodes, tris, regions, codes, rows = mgc.parse_suprem(Path(f), auto_name_electrodes=False)
    rm = {r.idx: r.mat_id for r in regions.values()}
    deg = {}; xs = []
    for t in tris:
        p = [(nodes[n].x, nodes[n].y) for n in t.nodes]
        a = max(math.degrees(math.atan2(abs((p[(i+1)%3][0]-p[i][0])*(p[(i+2)%3][1]-p[i][1])-(p[(i+1)%3][1]-p[i][1])*(p[(i+2)%3][0]-p[i][0])),
                 (p[(i+1)%3][0]-p[i][0])*(p[(i+2)%3][0]-p[i][0])+(p[(i+1)%3][1]-p[i][1])*(p[(i+2)%3][1]-p[i][1]))) for i in range(3))
        if a > 179: m = rm.get(t.region); deg[m] = deg.get(m, 0) + 1; xs.append(round(sum(q[0] for q in p) / 3, 3))
    pos = {}
    for n, v in nodes.items(): pos.setdefault((round(v.x, 7), round(v.y, 7)), []).append(n)
    dup = [k for k, v in pos.items() if len(v) > 1]
    print(f'{f:28s} degenerate (>179 deg) triangles by material {deg}  duplicate points {len(dup)} {dup[:3]}  x {sorted(set(xs))[:8]}')
