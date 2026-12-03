#!/usr/bin/env python3
"""C-V of the CMOS161 gate stack (Fig. 10 of UCB/ERL M05/15: NMOS W/L = 100/100 um).

    python3 decks/ucbcmos161/cv.py CV_RUN_DIR [--devices nmos] [--step 0.1] [--fermi]

CV_RUN_DIR is a run.py --layout cv folder (<device>_cv/silicide.str: the middle of a large gate).
The poly stays a doped semiconductor (Genius PolySi, SUPREM's poly doping), so gate depletion is
in the model; the gate electrode is the TiSi2 on top of the poly (ohmic to the poly), the body
the backside.  QF = 1e10 cm^-2 on the Si/SiO2 interface (UCB's MEDICI).  At each gate bias a DC
sweep writes the solution (VTK hook); the gate charge comes from Gauss's law in the gate oxide and
C = dQ/dVg is the quasi-static (low-frequency) curve, which the measured curve resembles (the
inversion layer follows).  Genius's AC solver fails in this build (even its MOSCAP example).
Writes CV_RUN_DIR/cv_<device>/ (decks, TIF, VTK series, cv.json, cv.png).
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'suprem_viewer'))
import make_genius_contacts as mgc  # noqa: E402
from make_genius_contacts import (ContactSpec, build_edges, find_body_edges, parse_suprem,  # noqa: E402
                                  write_tif)

GENIUS = ROOT / 'suprem4/experiments/rit_electrical_20261116/genius_runtime'
POLY, TISI2 = 4, 10


def export(src, out, device, a):
    mgc.SUPREM_MATERIAL_TO_TIF[POLY] = 'PolySi'      # semiconductor gate
    mgc.SUPREM_MATERIAL_TO_TIF.setdefault(TISI2, 'Elec')
    nodes, tris, regions, codes, rows = parse_suprem(src, auto_name_electrodes=False)
    if a.poly_active_max:   # sensitivity: cap the electrically active dopants in the poly
        idx = mgc.solution_name_to_index(codes)
        act = [idx[n] for n in idx if n.endswith('Active')]
        for row in rows:
            total = sum(row.values[k] for k in act) if row.material_id == POLY else 0
            if total > a.poly_active_max:   # the total active doping stays at the cap
                for k in act:
                    row.values[k] *= a.poly_active_max / total
    _, edge_number, owners = build_edges(tris)
    poly = [r.idx for r in regions.values() if r.mat_id == POLY]
    sil = [r.idx for r in regions.values() if r.mat_id == TISI2
           and any(o == {r.idx, poly[0]} for o in owners.values())]
    assert len(poly) == 1 and sil, (poly, sil)
    for t in tris:                                    # one gate conductor
        if t.region in sil[1:]:
            t.region = sil[0]
    for s in sil[1:]:
        del regions[s]
    others = [r.idx for r in regions.values() if r.mat_id == TISI2 and r.idx != sil[0]]
    assert not others, f'unexpected silicide islands {others}'
    _, edge_number, owners = build_edges(tris)
    body = find_body_edges(nodes, regions, owners, edge_number, 1e-6)
    contacts = [ContactSpec('Gate', 'ohmic', 'region', region=sil[0]),
                ContactSpec('Body', 'ohmic', 'boundary', edges=body)]
    renumber = {old: i + 1 for i, old in enumerate(sorted(regions))}
    for t in tris:
        t.region = renumber[t.region]
    for r in regions.values():
        r.idx = renumber[r.idx]
    regions = {r.idx: r for r in regions.values()}
    for c in contacts:
        if c.region is not None:
            c.region = renumber[c.region]
    out.mkdir(parents=True, exist_ok=True)
    write_tif(out / 'device.tif', nodes, tris, regions, codes, rows, 1e-6, contacts)
    _, _, own2 = build_edges(tris)
    si = [r.name for r in regions.values() if r.mat_id == 3]
    pl = [r.name for r in regions.values() if r.mat_id == POLY]
    pairs = {tuple(sorted(regions[r].name for r in o)) for o in own2.values()
             if len(o) == 2 and {regions[r].mat_id for r in o} == {1, 3}}
    deck = ['GLOBAL TExternal=300 DopingScale=1e18 Z.Width=1.0', 'IMPORT TIFFile=device.tif',
            'CONTACT Type=OhmicContact ID=Gate Res=0 Cap=0 Ind=0',
            'BOUNDARY Type=OhmicContact ID=Body Res=0 Cap=0 Ind=0']
    # QF on every Si/PolySi - Ox/Nit interface (PolySi/Ox got Genius' +1e10 default whatever --qf was);
    # the traps below stay on the Si/SiO2 pairs (2026-12-02, audit G5)
    deck += [f'BOUNDARY Type=InsulatorInterface ID={name} QF={a.qf:g}'
             for name in mgc.insulator_interfaces(tris, mgc.tif_region_labels(regions, contacts))]
    traps = []   # interface traps: a uniform Dit (cm-2 eV-1) as discrete levels 0.1 eV apart
    specs = [('Acceptor', *a.dit_acceptor)] if a.dit_acceptor else []
    specs += [('Donor', *a.dit_donor)] if a.dit_donor else []
    for kind, dit, lo, hi in specs:
        n = max(1, round((hi - lo) / 0.1))
        for k in range(n):
            e = lo + (k + 0.5) * (hi - lo) / n
            traps += [f'PMI region={r} type=Trap string<Type>=Interface string<interface>={x}_to_{y} '
                      f'string<chargetype>={kind} double<IF.Density>={dit * (hi - lo) / n:.4g} double<energy>={e:.3f}'
                      for x, y in sorted(pairs) for r in (x, y) if r in si]
    deck += traps
    for r in si + pl:
        deck.append(f'MODEL Region={r} Fermi={"true" if a.fermi else "false"}' + (' Trap=true' if traps and r in si else ''))
    deck += ['METHOD Type=DDML1 NS=Basic LS=MUMPS MaxIteration=80 Damping=Potential', 'SOLVE Type=EQUILIBRIUM',
             'HOOK Load=vtk']
    # two sweeps from 0 V (separate Genius jobs); every bias point is written as VTK
    for leg, sign in (('pos', 1), ('neg', -1)):
        (out / f'cv_{leg}.in').write_text('\n'.join(deck + [
            f'SOLVE Type=DCSWEEP VScan=Gate VStart=0 VStep={sign * a.step:g} VStop={sign * a.vmax:g} out.prefix={leg}',
            'END']) + '\n')
    return int(2 * a.vmax / a.step) + 1


def run(out):
    """both sweeps in parallel (Genius's AC solver fails in this build, so the C-V is quasi-static)"""
    from concurrent.futures import ThreadPoolExecutor
    env = {k: v for k, v in os.environ.items() if k != 'DISPLAY'}
    env.update(GENIUS_DIR=str(GENIUS), OMP_NUM_THREADS='1', HWLOC_COMPONENTS='-gl')

    def one(leg):
        with (out / f'genius_{leg}.log').open('w') as log:
            return subprocess.run([str(GENIUS / 'bin/genius.LINUX'), '-i', f'cv_{leg}.in'], cwd=out, env=env,
                                  stdout=log, stderr=subprocess.STDOUT, timeout=7200).returncode
    with ThreadPoolExecutor(2) as ex:
        return list(ex.map(one, ('pos', 'neg')))


EPS_OX = 3.9 * 8.854e-14   # F/cm


def gate_charge(path, xc, half=0.2):
    """gate charge per area (C/cm2) from Gauss's law in the gate oxide: Q = eps_ox E_y (y down,
    poly above the oxide), E_y = -dpsi/dy averaged over the oxide triangles within xc +- half um"""
    sys.path.insert(0, str(HERE))
    import vtu
    r = vtu.read(path)
    P = r['points']; psi = r['point']['potential[V]']
    conn, offs = r['cells']['connectivity'], r['cells']['offsets']
    start = np.concatenate([[0], offs[:-1]])
    ox = [rid for rid, (nm, mat) in r['regions'].items() if mat == 'SiO2']
    sel = np.where(np.isin(r['cell']['region'], ox) & (offs - start == 3))[0]
    q, wsum = 0.0, 0.0
    for c in sel:
        tri = conn[start[c]:offs[c]]
        x, y = P[tri, 0], P[tri, 1]
        if abs(x.mean() - xc) > half:
            continue
        A = np.array([[x[1] - x[0], y[1] - y[0]], [x[2] - x[0], y[2] - y[0]]])
        det = np.linalg.det(A)
        if abs(det) < 1e-14:
            continue
        g = np.linalg.solve(A, [psi[tri[1]] - psi[tri[0]], psi[tri[2]] - psi[tri[0]]])   # V/um
        area = abs(det) / 2
        q += -EPS_OX * g[1] * 1e4 * area
        wsum += area
    return q / wsum


def collect(out, xc):
    """[(Vg, Q)] from the VTK series of both legs, sorted by Vg"""
    pts = {}
    for leg in ('pos', 'neg'):
        pvd = out / f'{leg}.pvd'
        if not pvd.exists():
            continue
        for v, f in re.findall(r'timestep="([^"]+)"[^>]*file="([^"]+)"', pvd.read_text()):
            pts[round(float(v), 6)] = gate_charge(out / f, xc)
    vg = np.array(sorted(pts)); q = np.array([pts[v] for v in vg])
    return vg, q


def plot(out, dev, vg, q):
    import json
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    c = np.gradient(q, vg) * 1e7          # F/cm2 -> fF/um2
    ref = json.loads((HERE / 'reference/cmos161_figures.json').read_text())['fig10_nmos_cv_100x100']
    tox = 8e-7
    fig, ax = plt.subplots(figsize=(8, 4.6), layout='constrained')
    ax.plot(vg, c, '-', color='#2356a8', lw=2, label='this work (quasi-static, PolySi gate)')
    for k, mk, col in (('measured', 'o', '#c0392b'), ('qmcv_fit', 's', '#888888')):
        m = np.array(ref[k]); ax.plot(m[:, 0], m[:, 1], mk, ms=3.5, color=col, label={'measured': 'measured (Fig. 10)', 'qmcv_fit': 'UCB QMCV fit (Npoly 2e19)'}[k])
    ax.axhline(EPS_OX / tox * 1e7, color='k', lw=.8, ls=':', label='Cox, 8.0 nm')
    ax.set(xlabel='Vg (V)', ylabel='C (fF/um$^2$)', title=f'{dev.upper()} gate C-V, 100 x 100 um (Fig. 10)', ylim=(0, 4.8))
    ax.grid(alpha=.3); ax.legend(fontsize=8)
    fig.savefig(out / 'cv.png', dpi=140); plt.close(fig)
    (out / 'cv.json').write_text(json.dumps({'vg_V': vg.round(4).tolist(), 'q_C_per_cm2': q.tolist(),
                                             'c_fF_per_um2': c.round(4).tolist()}, indent=0) + '\n')
    return c


def summary(run):
    """all cv_nmos* results of a run on one plot (cv_poly_sensitivity.png)"""
    import json
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    ref = json.loads((HERE / 'reference/cmos161_figures.json').read_text())['fig10_nmos_cv_100x100']
    fig, ax = plt.subplots(figsize=(8, 4.6), layout='constrained')
    for d, c in zip(sorted(run.glob('cv_nmos*/cv.json')), ('#2356a8', '#2e7d32', '#8e44ad', '#e67e22', '#16a085')):
        tag = d.parent.name.replace('cv_nmos', '').strip('_')
        lab = f'active poly capped {tag[4:]}' if tag.startswith('poly') else "SUPREM poly doping (all active)"
        j = json.loads(d.read_text())
        ax.plot(j['vg_V'], j['c_fF_per_um2'], lw=1.8, color=c, label=lab)
    m = np.array(ref['measured']); ax.plot(m[:, 0], m[:, 1], 'o', ms=3.5, color='#c0392b', label='measured (Fig. 10)')
    q = np.array(ref['qmcv_fit']); ax.plot(q[:, 0], q[:, 1], 's', ms=3, color='#888', label='UCB QMCV fit (Npoly 2e19)')
    ax.axhline(EPS_OX / 8e-7 * 1e7, color='k', lw=.8, ls=':', label='Cox, 8.0 nm')
    ax.set(xlabel='Vg (V)', ylabel='C (fF/um$^2$)', ylim=(0, 4.6), title='CMOS161 NMOS gate C-V (100 x 100 um): poly depletion')
    ax.grid(alpha=.3); ax.legend(fontsize=8)
    fig.savefig(run / 'cv_poly_sensitivity.png', dpi=140); plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('run', type=Path)
    p.add_argument('--devices', nargs='+', default=['nmos'])
    p.add_argument('--step', type=float, default=0.1)
    p.add_argument('--vmax', type=float, default=4.0)
    p.add_argument('--qf', type=float, default=1e10)
    p.add_argument('--fermi', action='store_true')
    p.add_argument('--poly-active-max', type=float, default=0, help='cap the total active poly doping (cm-3)')
    p.add_argument('--tag', default='', help='output folder suffix')
    p.add_argument('--dit-acceptor', nargs=3, type=float, metavar=('DIT', 'E_LO', 'E_HI'),
                   help='acceptor interface traps: DIT cm-2 eV-1 uniform from E_LO to E_HI eV (Genius energy, from Ei)')
    p.add_argument('--dit-donor', nargs=3, type=float, metavar=('DIT', 'E_LO', 'E_HI'), help='donor interface traps')
    p.add_argument('--export-only', action='store_true')
    p.add_argument('--collect-only', action='store_true', help='recompute C-V from an earlier run')
    p.add_argument('--summary', action='store_true', help='only plot all cv_nmos* results of the run together')
    a = p.parse_args()
    if a.summary:
        return summary(a.run.resolve())
    for dev in a.devices:
        out = a.run.resolve() / (f'cv_{dev}' + (f'_{a.tag}' if a.tag else ''))
        if not a.collect_only:
            n = export(a.run.resolve() / f'{dev}_cv' / 'silicide.str', out, dev, a)
            print(dev, 'points', n, out)
        if not a.export_only:
            if not a.collect_only:
                print(dev, 'genius rc', run(out))
            vg, q = collect(out, 0.5)
            c = plot(out, dev, vg, q)
            # (2026-12-02) label the ends +-vmax only if the sweep reached them (a diverged sweep ends early)
            lo, hi = float(np.min(vg)), float(np.max(vg))
            lab = lambda v, ok: f'C({v:+g} V)' if ok else f'C({v:+.2f} V, sweep incomplete)'
            print(dev, '%s %.3f  C(min) %.3f at %.2f V  %s %.3f fF/um2' % (
                lab(lo if lo > -a.vmax + 1e-6 else -a.vmax, lo <= -a.vmax + 1e-6), c[0], c.min(), vg[np.argmin(c)],
                lab(hi if hi < a.vmax - 1e-6 else a.vmax, hi >= a.vmax - 1e-6), c[-1]))


if __name__ == '__main__':
    main()
