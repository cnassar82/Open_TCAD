#!/usr/bin/env python3
"""Build the workbench report of a CMOS180 NMOS run from the deck's '#|' notes.

    python3 decks/ucbcmos180/report.py CASE_DIR ELEC_DIR [--split locos|sti]

CASE_DIR holds the process checkpoints (e.g. <run>/locos_nmos/nmos), ELEC_DIR the Genius sweeps
and metrics.json of electrical_run.py / electrical_analyze.py (e.g. <run>/elec_locos_nmos).
Writes CASE_DIR/report/ (I-V plots, SRA overlay, metrics, junction depth) and renders
CASE_DIR/workbench-report.html with workbench/deck_report.py, the renderer behind the workbench
Report menu.  The notes themselves are in report_notes.py (written into the deck by build_decks.py).
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / 'workbench'), str(ROOT / 'suprem_viewer')]

import matplotlib  # noqa: E402
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

# EECS-2008-168 Fig. 3, p-well SRA: points read by eye from the plot (depth um, carriers cm-3)
SRA_PWELL = [(0.0, 3.2e16), (0.25, 2.3e16), (0.5, 1.8e16), (0.75, 1.3e16), (1.0, 1.1e16), (1.25, 8e15),
             (1.5, 5.5e15), (1.75, 3.8e15), (2.0, 2.4e15), (2.25, 1.5e15), (2.5, 1.05e15), (2.75, 7e14),
             (3.0, 6e14), (3.5, 5.7e14), (4.0, 5.7e14), (4.75, 5.6e14)]
CHANNEL_X, SD_X = 5.65, 2.75


def transfer(path, bias='Gate'):
    """(|V(bias)|, |Id|) columns of a Genius transfer.dat"""
    cols, rows = {}, []
    for line in path.read_text().splitlines():
        if m := re.match(r'#\s+(\d+)\s+(.+)\s+\[([^]]+)\]', line):
            cols[m[2].strip()] = int(m[1]) - 1
        elif line and not line.startswith('#'):
            rows.append([float(v) for v in line.split()])
    r = np.array(rows)
    col = lambda prefix: next(j for k, j in cols.items() if k.startswith(prefix))
    return r[:, col(f'Vapp({bias}[')], np.abs(r[:, col('I(Drain[')])


def silicon_cut(structure, x, depth, n=800):
    """depth below the silicon top at x and the signed net doping there"""
    from suprem_viewer import sample_line_profile
    pts, tri = structure.points, structure.triangles
    si = np.array([structure.regions[int(r)].material == 'Si' for r in structure.triangle_regions])
    ytop = min(pts[t, 1].min() for t in tri[si] if pts[t, 0].min() <= x <= pts[t, 0].max())
    nets = []
    for name in ('PhosphorusActive', 'ArsenicActive', 'BoronActive'):
        if name in structure.fields:
            nets.append(sample_line_profile(structure, name, False, x, ytop + 1e-5, x, ytop + depth, n)[1]
                        * (-1 if name.startswith('Boron') else 1))
    d = np.linspace(0, depth, n)
    return d, np.nansum(nets, axis=0), ytop


def figures(case, elec, out):
    from doping import load_structure
    final = load_structure(case / 'metal1.str')

    # junction depth under the S/D contact
    d, net, ytop = silicon_cut(final, SD_X, 0.8)
    k = np.where(np.diff(np.sign(net)) != 0)[0]
    xj = float(d[k[0]]) if len(k) else None
    (out / 'xj.json').write_text(json.dumps({'nmos': {'xj_um': round(xj, 3) if xj else None, 'x_um': SD_X,
                                                      'silicon_top_um': round(float(ytop), 4)}}, indent=1) + '\n')

    # p-well vs SRA
    d, net, _ = silicon_cut(final, CHANNEL_X, 5.0)
    fig, ax = plt.subplots(figsize=(7.5, 4.2), layout='constrained')
    ax.semilogy(d, np.abs(net), color='#2356a8', lw=1.8, label='simulated |net doping|, channel (x = 5.65 um)')
    ax.semilogy(*zip(*SRA_PWELL), 'o', mfc='none', color='#c0392b', label='SRA, Fig. 3 (read by eye)')
    ax.set(xlabel='Depth below the silicon surface (um)', ylabel='Concentration (cm$^{-3}$)', ylim=(1e14, 1e18), xlim=(0, 5))
    ax.grid(alpha=.3, which='both'); ax.legend()
    fig.savefig(out / 'pwell_vs_sra.png', dpi=150); plt.close(fig)

    # I-V
    sweeps = elec / 'nmos'
    fig, ax = plt.subplots(figsize=(7.5, 4.2), layout='constrained')
    for vbs, c in ((0, '#2356a8'), (1, '#27ae60'), (3, '#c0392b')):
        f = sweeps / f'lin_vbs{vbs}' / 'transfer.dat'
        if f.exists():
            v, i = transfer(f); ax.plot(v, i * 1e6, color=c, lw=1.8, label=f'Vbs = {-vbs} V')
    ax.set(xlabel='Vg (V)', ylabel='Id (uA/um)', title='Vd = 50 mV'); ax.grid(alpha=.3); ax.legend()
    fig.savefig(out / 'idvg_lin.png', dpi=150); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.5, 4.2), layout='constrained')
    for case_name, label, c in (('lin_vbs0', 'Vd = 50 mV', '#2356a8'), ('sat', 'Vd = 3.3 V', '#c0392b')):
        f = sweeps / case_name / 'transfer.dat'
        if f.exists():
            v, i = transfer(f); ax.semilogy(v, np.maximum(i, 1e-16), color=c, lw=1.8, label=label)
    ax.set(xlabel='Vg (V)', ylabel='Id (A/um)', ylim=(1e-15, 1e-2)); ax.grid(alpha=.3, which='both'); ax.legend()
    fig.savefig(out / 'idvg_log.png', dpi=150); plt.close(fig)

    metrics = json.loads((elec / 'metrics.json').read_text())
    shutil.copy(elec / 'metrics.json', out / 'metrics.json')
    vt = metrics['nmos'].get('Vt_vs_Vbs_V', {})
    if vt:
        vsb = sorted(float(k) for k in vt)
        fig, ax = plt.subplots(figsize=(6, 3.8), layout='constrained')
        ax.plot(vsb, [vt[f'{v:g}'] for v in vsb], 'o-', color='#2356a8', label='simulated')
        ax.set(xlabel='Vsb (V)', ylabel='Vt (V)'); ax.grid(alpha=.3); ax.legend()
        fig.savefig(out / 'vt_body.png', dpi=150); plt.close(fig)
    return metrics


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('case', type=Path)
    p.add_argument('elec', type=Path)
    p.add_argument('--split', choices=('locos', 'sti'), default='locos')
    a = p.parse_args()
    case, elec = a.case.resolve(), a.elec.resolve()
    out = case / 'report'
    out.mkdir(exist_ok=True)
    figures(case, elec, out)

    from build_decks import Deck
    from deck_report import FILENAME, write_report
    deck = Deck('nmos', a.split).build()
    target = case / FILENAME
    warnings = write_report(target, deck, case_dir=case, deck_dir=HERE,
                            title=f'UCB CMOS180 NMOS ({a.split.upper()}) · Workbench report',
                            metadata=(f'{a.split.upper()} split', str(case)))
    for w in warnings:
        print('warning:', w)
    print('wrote', target)


if __name__ == '__main__':
    main()
