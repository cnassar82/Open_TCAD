"""1D S/D column: junction depth from total (as implanted) or active doping, boron tail depths, Rs."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, '/home/chris/Open_TCAD/suprem_viewer')
import make_genius_contacts as mgc
exec(Path('/home/chris/Open_TCAD/suprem4/experiments/m58_ucb161_nmos_cv_20261202/wellrs.py').read_text().split('ntype = kind')[0].split('path, xc, kind')[0])
def masetti_p(N):
    mmin1, mmin2, m1, mmax, Cr, Cs, a, b, Pc = 44.9, 0, 29.0, 470.5, 2.23e17, 6.1e20, 0.719, 2.0, 9.23e16
    return mmin1 * np.exp(-Pc / N) + (mmax - mmin2) / (1 + (N / Cr) ** a) - m1 / (1 + (Cs / N) ** b)
for f in sys.argv[1:]:
    path = Path(f)
    nodes, tris, regions, codes, rows = mgc.parse_suprem(path, auto_name_electrodes=False)
    idx = mgc.solution_name_to_index(codes); g = lambda r, k: r.values[idx[k]] if k in idx else 0.0
    rs = [r for r in rows if r.material_id == 3]
    xs = np.array([nodes[r.node_index_zero_based + 1].x for r in rs]); xc = 0.5 * (xs.min() + xs.max())
    rs = [r for r in rs if abs(nodes[r.node_index_zero_based + 1].x - xc) < 0.13]
    d = {}
    for r in rs:
        y = round(nodes[r.node_index_zero_based + 1].y, 6)
        d[y] = (g(r, 'Boron'), g(r, 'BoronActive'), g(r, 'Phosphorus') + g(r, 'Arsenic'), g(r, 'PhosphorusActive') + g(r, 'ArsenicActive'))
    y = np.array(sorted(d)); v = np.array([d[k] for k in y]); y = y - y[0]
    out = []
    for name, net in (('total', v[:, 0] - v[:, 2]), ('active', v[:, 1] - v[:, 3])):
        i = np.argmax(net < 0)
        xj = y[i - 1] + (y[i] - y[i - 1]) * net[i - 1] / (net[i - 1] - net[i]) if i > 0 else np.nan
        out.append(f'xj({name}) {xj:.3f}')
        if name == 'active' and i > 0:
            p = np.maximum(net[:i], 1e14); sig = np.trapezoid(1.602e-19 * masetti_p(p) * p, y[:i] * 1e-4); out.append(f'Rs {1 / sig:.0f}')
    for lvl in (1e19, 1e18, 1e17):
        out.append(f'B={lvl:.0e} @{y[np.argmax(v[:, 0] < lvl)]:.3f}')
    out.append(f'B peak {v[:, 0].max():.2e} dose {np.trapezoid(v[:, 0], y) * 1e-4:.2e}')
    print(f'{path.parent.parent.name}/{path.stem:14s}', '  '.join(out))
