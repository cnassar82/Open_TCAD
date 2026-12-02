"""Well sheet resistance from a vertical cut (net active doping, Masetti mobility, majority carriers)."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, '/home/chris/Open_TCAD/suprem_viewer')
import make_genius_contacts as mgc
path, xc, kind = Path(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
nodes, tris, regions, codes, rows = mgc.parse_suprem(path, auto_name_electrodes=False)
idx = mgc.solution_name_to_index(codes)
g = lambda r, k: r.values[idx[k]] if k in idx else 0.0
rs = [r for r in rows if r.material_id == 3 and abs(nodes[r.node_index_zero_based + 1].x - xc) < 0.05]
pts = sorted((nodes[r.node_index_zero_based + 1].y, g(r, 'PhosphorusActive') + g(r, 'ArsenicActive') - g(r, 'BoronActive')) for r in rs)
y = np.array([p[0] for p in pts]); net = np.array([p[1] for p in pts])
y, u = np.unique(y, return_index=True); net = net[u]
def masetti(N, n_type):
    if n_type: mmin1, mmin2, m1, mmax, Cr, Cs, a, b, Pc = 52.2, 52.2, 43.4, 1417, 9.68e16, 3.43e20, 0.68, 2.0, 0
    else:      mmin1, mmin2, m1, mmax, Cr, Cs, a, b, Pc = 44.9, 0, 29.0, 470.5, 2.23e17, 6.1e20, 0.719, 2.0, 9.23e16
    return mmin1 * np.exp(-Pc / N) + (mmax - mmin2) / (1 + (N / Cr) ** a) - m1 / (1 + (Cs / N) ** b)
ntype = kind == 'n'
sgn = 1 if ntype else -1
m = sgn * net > 0
j = np.argmax(~m[np.argmax(m):]) + np.argmax(m)   # first junction below the surface region
yy, nn = y[:j], np.abs(net[:j])
sigma = np.trapezoid(1.602e-19 * masetti(np.maximum(nn, 1e14), ntype) * nn, yy * 1e-4)
print(f'{path.parent.name} x={xc}: junction {y[j] - y[0]:.2f} um below surface, peak {nn.max():.2e}, surface {nn[0]:.2e}, Rs = {1 / sigma:.0f} ohm/sq')
