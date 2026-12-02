"""C-V column channel profiles (net active, column centre) vs SRP / TSUPREM4 (Figs. 8-9, Si surface at the SRP
minimum) and well junction depth after the drive-in vs SRA (Table 8)."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, '/home/chris/Open_TCAD/suprem_viewer'); import make_genius_contacts as mgc
A = Path(__file__).resolve().parent; ROOT = A.parents[2]
ref = json.loads((ROOT / 'decks/ucbcmos161/reference/cmos161_figures.json').read_text())
tg = json.loads((ROOT / 'decks/ucbcmos161/targets.json').read_text())
def prof(path):
    nodes, tris, regions, codes, rows = mgc.parse_suprem(path, auto_name_electrodes=False); idx = mgc.solution_name_to_index(codes)
    g = lambda r, k: r.values[idx[k]] if k in idx else 0.0
    xs = [nodes[r.node_index_zero_based + 1].x for r in rows if r.material_id == 3]; xc = 0.5 * (min(xs) + max(xs))
    best = {}
    for r in rows:
        if r.material_id != 3: continue
        n = nodes[r.node_index_zero_based + 1]
        if abs(n.x - xc) > 0.3: continue
        key = round(n.y, 4)
        best[key] = g(r, 'PhosphorusActive') + g(r, 'ArsenicActive') - g(r, 'BoronActive')
    y = np.array(sorted(best)); net = np.array([best[k] for k in y]); return y - y[0], net
methods = ['two.dim', 'fermi', 'full.cpl']
for dev, fig, x0, sgn in (('nmos', 'fig9_nmos_channel', 0.160, -1), ('pmos', 'fig8_pmos_channel', 0.157, 1)):
    s = np.array(ref[fig]['srp']); t = np.array(ref[fig]['tsuprem4']); t = t[np.argsort(t[:, 0])]
    depths = (0.05, 0.1, 0.2, 0.3, 0.5, 0.8, 1.0, 1.5, 2.0)
    print(f'{dev}: net doping vs Si depth (um); SRP/TSUPREM4 shifted by {x0} um')
    print('  depth   ' + ' '.join(f'{z:8.2f}' for z in depths))
    print('  SRP     ' + ' '.join(f'{np.interp(z + x0, s[:, 0], s[:, 1]):8.1e}' for z in depths))
    print('  TSUPREM4' + ' '.join(f'{np.interp(z + x0, t[:, 0], t[:, 1]):8.1e}' for z in depths))
    for m in methods:
        y, net = prof(A / m / f'{dev}_cv' / 'silicide.str'); v = sgn * net
        yw, nw = prof(A / m / f'{dev}_cv' / 'wells.str'); vw = sgn * nw
        j = np.argmax(vw < 0) if dev == 'pmos' else None
        jd = f'well junction after drive {yw[j]:.2f} um (SRA {tg[dev]["well_depth_um"]})' if j else ''
        print(f'  {m:8s}' + ' '.join(f'{np.interp(z, y, v):8.1e}' for z in depths) + '   ' + jd)
