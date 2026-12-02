"""Total-boron lateral edge vs the gate edges at given depths (as-implanted structures have no active field)."""
import sys
import numpy as np, matplotlib.tri as mtri
sys.path.insert(0, '/home/chris/Open_TCAD/suprem_viewer')
import make_genius_contacts as mgc
nodes, tris, regions, codes, rows = mgc.parse_suprem(__import__("pathlib").Path(sys.argv[1]), auto_name_electrodes=False)
idx = mgc.solution_name_to_index(codes); lvl = float(sys.argv[2]) if len(sys.argv) > 2 else 2e17
si = [r for r in rows if r.material_id == 3]
xy = np.array([[nodes[r.node_index_zero_based + 1].x, nodes[r.node_index_zero_based + 1].y] for r in si])
b = np.array([r.values[idx['Boron']] for r in si])
f = mtri.LinearTriInterpolator(mtri.Triangulation(xy[:, 0], xy[:, 1]), np.log10(b + 1))
px = [nodes[r.node_index_zero_based + 1].x for r in rows if r.material_id == 4]; gl, gr = min(px), max(px); xc = (gl + gr) / 2
y0 = xy[np.abs(xy[:, 0] - xc) < 0.01, 1].min()
for d in (0.002, 0.005, 0.01, 0.02):
    xs = np.linspace(gl - 0.2, xc, 4001); v = np.array(f(xs, np.full_like(xs, y0 + d)))
    i = np.where(v < np.log10(lvl))[0]
    xs2 = np.linspace(gr + 0.2, xc, 4001); v2 = np.array(f(xs2, np.full_like(xs2, y0 + d))); i2 = np.where(v2 < np.log10(lvl))[0]
    print(f'depth {d*1000:3.0f} nm: B={lvl:.0e} at {xs[i[0]] - gl:+.4f} (left, + = under gate) / {gr - xs2[i2[0]]:+.4f} (right); peak outside {10**np.nanmax(v):.2e}')
