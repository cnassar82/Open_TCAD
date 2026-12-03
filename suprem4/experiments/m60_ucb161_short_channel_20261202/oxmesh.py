"""Gate-oxide mesh quality under the gate: obtuse triangles and non-Delaunay edges (opposite angles > pi),
which give negative FE coupling and oscillating (non-monotone) diffusion."""
import sys, math
from pathlib import Path
sys.path.insert(0, '/home/chris/Open_TCAD/suprem_viewer'); import make_genius_contacts as mgc
for f in sys.argv[1:]:
    nodes, tris, regions, codes, rows = mgc.parse_suprem(Path(f), auto_name_electrodes=False)
    mat_of_region = {}
    for r in rows: pass
    # region -> material from rows: a triangle's region material = material of rows at its nodes common to all 3
    nm = {}
    for r in rows: nm.setdefault(r.node_index_zero_based + 1, set()).add(r.material_id)
    px = [nodes[r.node_index_zero_based + 1].x for r in rows if r.material_id == 4]; gl, gr = min(px), max(px)
    sy = min(nodes[r.node_index_zero_based + 1].y for r in rows if r.material_id == 3 and gl < nodes[r.node_index_zero_based + 1].x < gr)
    reg_mat = {}
    for t in tris:
        s = set.intersection(*(nm.get(n, set()) for n in t.nodes))
        if len(s) == 1: reg_mat.setdefault(t.region, s.pop())
    ang = {}
    ox = []
    for t in tris:
        if reg_mat.get(t.region) != 1: continue
        P = [(nodes[n].x, nodes[n].y) for n in t.nodes]
        cx = sum(p[0] for p in P) / 3; cy = sum(p[1] for p in P) / 3
        if not (gl + 0.05 < cx < gr - 0.05 and sy - 0.01 < cy < sy): continue
        a = []
        for i in range(3):
            A, B, C = P[i], P[(i + 1) % 3], P[(i + 2) % 3]
            v1 = (B[0] - A[0], B[1] - A[1]); v2 = (C[0] - A[0], C[1] - A[1])
            c = (v1[0] * v2[0] + v1[1] * v2[1]) / (math.hypot(*v1) * math.hypot(*v2) + 1e-30)
            a.append(math.acos(max(-1, min(1, c))))
        ox.append(t)
        for i in range(3):
            e = tuple(sorted((t.nodes[(i + 1) % 3], t.nodes[(i + 2) % 3])))
            ang.setdefault(e, []).append(a[i])
    obt = sum(1 for t in ox for _ in [0] if max(0, 0) == 0) if False else None
    nobt = 0
    for t in ox:
        P = [(nodes[n].x, nodes[n].y) for n in t.nodes]
        L = sorted(math.dist(P[i], P[(i + 1) % 3]) ** 2 for i in range(3))
        if L[2] > L[0] + L[1] * 1.0001: nobt += 1
    bad = sum(1 for e, v in ang.items() if len(v) == 2 and v[0] + v[1] > math.pi * 1.0001)
    bad1 = sum(1 for e, v in ang.items() if len(v) == 1 and v[0] > math.pi / 2 * 1.0001)
    print(f'{"/".join(Path(f).parts[-5:-2]):45s} {Path(f).stem:9s} oxide tris under gate {len(ox)}, obtuse {nobt}, non-Delaunay interior edges {bad}, boundary edges opposite >90deg {bad1}')
