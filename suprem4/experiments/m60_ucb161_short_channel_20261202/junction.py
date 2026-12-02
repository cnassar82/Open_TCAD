"""PMOS S/D junction geometry from a SUPREM structure: gate edges, metallurgical Leff at several depths,
vertical xj at the S/D centre, and the net-doping lateral profile at the surface."""
import sys
from pathlib import Path
import numpy as np
import matplotlib.tri as mtri
sys.path.insert(0, '/home/chris/Open_TCAD/suprem_viewer')
import make_genius_contacts as mgc
path = Path(sys.argv[1])
nodes, tris, regions, codes, rows = mgc.parse_suprem(path, auto_name_electrodes=False)
idx = mgc.solution_name_to_index(codes)
act = lambda r, k: r.values[idx[k]] if k in idx else 0.0
si = [r for r in rows if r.material_id == 3]
P = {}
for r in si:
    n = nodes[r.node_index_zero_based + 1]
    P[r.node_index_zero_based] = (n.x, n.y, act(r, 'PhosphorusActive') + act(r, 'ArsenicActive') - act(r, 'BoronActive'))
poly = [nodes[r.node_index_zero_based + 1] for r in rows if r.material_id == 4]
keys = sorted(P); pos = {k: i for i, k in enumerate(keys)}
xy = np.array([P[k][:2] for k in keys]); net = np.array([P[k][2] for k in keys])
tl = [[pos[a] for a in t] for t in (tt.nodes if hasattr(tt, 'nodes') else tt for tt in tris) if all(a in pos for a in t)] if False else None
tri = mtri.Triangulation(xy[:, 0], xy[:, 1])
f = mtri.LinearTriInterpolator(tri, np.sign(net) * np.log10(np.abs(net) + 1))
ysurf = lambda x: xy[np.abs(xy[:, 0] - x) < 0.01, 1].min()
px = np.array([n.x for n in poly]); py = np.array([n.y for n in poly])
gl, gr = px.min(), px.max(); xc = 0.5 * (gl + gr)
print(f'poly x {gl:.4f}..{gr:.4f}  drawn L {gr - gl:.4f} um; Si surface at centre y={ysurf(xc):.4f}')
y0 = ysurf(xc)
for d in (0.002, 0.01, 0.02, 0.05):
    xs = np.linspace(xy[:, 0].min(), xy[:, 0].max(), 20001); v = np.array(f(xs, np.full_like(xs, y0 + d)))
    s = np.sign(v); ch = np.where((s[:-1] * s[1:] < 0))[0]
    jx = [xs[i] for i in ch]
    left = max([x for x in jx if x < xc], default=np.nan); right = min([x for x in jx if x > xc], default=np.nan)
    print(f'depth {d*1000:4.0f} nm: junctions x {left:.4f} / {right:.4f}  Lmet {right - left:.4f}  overlap L {gl - left:+.4f} R {right - gr:+.4f}')
for xsd in (xy[:, 0].min() + 0.05, xy[:, 0].max() - 0.05):
    ys = np.linspace(ysurf(xsd), ysurf(xsd) + 1.0, 5001); v = np.array(f(np.full_like(ys, xsd), ys))
    s = np.sign(v); i = np.where(s[:-1] * s[1:] < 0)[0]
    print(f'S/D x={xsd:.3f}: surface net {10**abs(v[0]):.2e}  xj {(ys[i[0]] - ys[0]) if len(i) else np.nan:.4f} um')
print('channel centre net (cm-3) vs depth:', ' '.join(f'{d*1000:.0f}nm:{np.sign(v)*10**abs(v):.2e}' for d in (0.002, 0.02, 0.05, 0.1) for v in [float(f(xc, y0 + d))]))
for xsd in [float(a) for a in sys.argv[2:]]:
    ys = np.linspace(ysurf(xsd), ysurf(xsd) + 1.0, 5001); v = np.array(f(np.full_like(ys, xsd), ys))
    s = np.sign(v); i = np.where(s[:-1] * s[1:] < 0)[0]
    print(f'x={xsd:.3f}: surface net {np.sign(v[0])*10**abs(v[0]):.2e}  xj {(ys[i[0]] - ys[0]) if len(i) else np.nan:.4f} um')
