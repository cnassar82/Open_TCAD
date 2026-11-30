#!/usr/bin/env python3
"""Compare a CMOS161 run with the measurements and the TSUPREM4 / MEDICI results of UCB/ERL M05/15.

    python3 decks/ucbcmos161/compare.py RUN_DIR [--report]

RUN_DIR holds <device>/<checkpoint>.str (run.py) and elec_<device>/ (Genius sweeps, metrics.json).
Writes RUN_DIR/compare/: profiles.png (Figs. 6-9), idvg.png (Figs. 11-12), body.png (Fig. 15),
idvd.png (Fig. 17), comparison.json (Table 8: ours, measured, their MEDICI; the measured and
MEDICI curves go through the same extraction as ours).  --report also copies the figures into
RUN_DIR/nmos/report/ and renders the NMOS deck notes (workbench report) there.
"""
import argparse
import json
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

REF = json.loads((HERE / 'reference/cmos161_figures.json').read_text())
TARGETS = json.loads((HERE / 'targets.json').read_text())
W_DRAWN, L_DRAWN = 2.5, 0.4
SD_X, CH_X = 2.75, 4.25          # mid source contact, mid gate (cut coordinates)
ICC = 1e-7 * W_DRAWN / L_DRAWN   # constant-current Vt criterion (A, W = 2.5 um device), |Vd| = 50 mV
OURS, MEAS, THEIRS = '#2356a8', '#c0392b', '#555555'


def load(path):
    from doping import load_structure
    return load_structure(path)


def column_top(s, x, materials):
    pts, tri = s.points, s.triangles
    sel = np.array([s.regions[int(r)].material in materials for r in s.triangle_regions])
    return min(pts[t, 1].min() for t in tri[sel] if pts[t, 0].min() <= x <= pts[t, 0].max())


def net_cut(s, x, y0, y1, n=1500):
    """net doping (donor - acceptor, active) on x from y0 to y1, NaN outside silicon"""
    from suprem_viewer import sample_line_profile
    y = np.linspace(y0, y1, n)
    net = np.zeros(n)
    for name, sign in (('PhosphorusActive', 1), ('ArsenicActive', 1), ('BoronActive', -1)):
        if name in s.fields:
            net += sign * np.nan_to_num(sample_line_profile(s, name, False, x, y0, x, y1, n)[1])
    return y, net


def junction(depth, net, start=0.0):
    k = np.where((np.diff(np.sign(net)) != 0) & (depth[:-1] > start))[0]
    return float(depth[k[0]]) if len(k) else None


def srp_dip(series, lo=0.05, hi=0.35):
    """depth of the SRP minimum (silicide/junction drop, or the gate oxide in Figs. 8-9)"""
    x, y = np.array(series).T
    m = (x > lo) & (x < hi)
    return float(x[m][np.argmin(y[m])])


def profiles(run, out):
    fig, axs = plt.subplots(2, 2, figsize=(11, 7.5), layout='constrained')
    summary = {}
    for col, dev in enumerate(('nmos', 'pmos')):
        s = load(run / dev / 'silicide.str')
        # S/D: depth from the top of the silicide (their "depth from the surface")
        top = column_top(s, SD_X, {'TiSi2', 'Si'})
        si_top = column_top(s, SD_X, {'Si'})
        y, net = net_cut(s, SD_X, top, top + 1.5)
        d = y - top
        xj = junction(d, np.where(d < si_top - top, 0, net) + 0, start=si_top - top + 0.01)
        fig_sd = REF['fig7_nmos_sd' if dev == 'nmos' else 'fig6_pmos_sd']
        ax = axs[0, col]
        ax.semilogy(d, np.where(np.abs(net) > 1, np.abs(net), np.nan), color=OURS, lw=1.8, label='this work')
        for key, c, lab in (('srp', MEAS, 'SRP (measured)'), ('tsuprem4', THEIRS, 'TSUPREM4 (UCB)')):
            xx, yy = np.array(fig_sd[key]).T
            ax.semilogy(xx, yy, 'o' if key == 'srp' else '^-', ms=3, color=c, lw=.8, label=lab)
        ax.set(title=f'{dev.upper()} source/drain (Fig. {7 if dev == "nmos" else 6})', xlim=(0, 1.5), ylim=(1e14, 1e21),
               xlabel='Depth from the surface (um)', ylabel='|net| / carriers (cm$^{-3}$)')
        ax.grid(alpha=.3, which='both'); ax.legend(fontsize=8)
        srp_xj = srp_dip(fig_sd['srp'], 0.15, 0.6)
        tsup_xj = srp_dip(fig_sd['tsuprem4'], 0.15, 0.6)
        summary[dev] = {'xj_um_from_surface': {'ours': round(xj, 3) if xj else None, 'srp': round(srp_xj, 3),
                                               'tsuprem4': round(tsup_xj, 3), 'table8': TARGETS[dev]['xj_um']},
                        'silicide_um': round(si_top - top, 4)}
        # channel: their x = 0 at the poly top; align our silicon surface with the SRP gate-oxide dip
        fig_ch = REF['fig9_nmos_channel' if dev == 'nmos' else 'fig8_pmos_channel']
        x_ox = srp_dip(fig_ch['srp'], 0.05, 0.3)
        si = column_top(s, CH_X, {'Si'})
        y, net = net_cut(s, CH_X, si + 1e-4, si + 2.8)
        ax = axs[1, col]
        ax.semilogy(x_ox + (y - si), np.where(np.abs(net) > 1, np.abs(net), np.nan), color=OURS, lw=1.8, label='this work')
        for key, c, lab in (('srp', MEAS, 'SRP (measured)'), ('tsuprem4', THEIRS, 'TSUPREM4 (UCB)')):
            xx, yy = np.array(fig_ch[key]).T
            ax.semilogy(xx, yy, 'o' if key == 'srp' else '^-', ms=3, color=c, lw=.8, label=lab)
        ax.set(title=f'{dev.upper()} channel (Fig. {9 if dev == "nmos" else 8}); silicon from x = {x_ox:.2f}',
               xlim=(0, 2.7), ylim=(1e13, 1e20), xlabel='Distance from the poly top (um)', ylabel='|net| / carriers (cm$^{-3}$)')
        ax.grid(alpha=.3, which='both'); ax.legend(fontsize=8)
        # well depth: PMOS the n-well / p-substrate junction; NMOS (p-well in p-substrate) where the
        # doping falls to twice the substrate level
        if dev == 'pmos':
            well = junction(y - si, net, 0.3)
        else:
            from build_decks import SUBSTRATE_BORON
            deep = np.where((y - si > 0.3) & (np.abs(net) < 2 * SUBSTRATE_BORON))[0]
            well = float((y - si)[deep[0]]) if len(deep) else None
        summary[dev]['well_depth_um'] = {'ours': round(well, 2) if well else None, 'table8': TARGETS[dev]['well_depth_um'],
                                         'definition': 'n-well junction' if dev == 'pmos' else '|net| = 2 x substrate'}
        ns = float(np.abs(net[np.argmin(np.abs((y - si) - 0.1))]))
        summary[dev]['channel_at_0.1um_cm3'] = {'ours': float('%.3g' % ns),
                                                'srp': float('%.3g' % np.interp(x_ox + 0.1, *np.array(fig_ch['srp']).T)),
                                                'tsuprem4': float('%.3g' % np.interp(x_ox + 0.1, *np.array(fig_ch['tsuprem4']).T))}
    fig.savefig(out / 'profiles.png', dpi=140); plt.close(fig)
    return summary


def transfer(path, bias='Gate'):
    import re
    cols, rows = {}, []
    for line in path.read_text().splitlines():
        if m := re.match(r'#\s+(\d+)\s+(.+)\s+\[([^]]+)\]', line):
            cols[m[2].strip()] = int(m[1]) - 1
        elif line and not line.startswith('#'):
            rows.append([float(v) for v in line.split()])
    r = np.array(rows)
    col = lambda prefix: next(j for k, j in cols.items() if k.startswith(prefix))
    return np.abs(r[:, col(f'Vapp({bias}[')]), np.abs(r[:, col('I(Drain[')])


def resample(v, i, step=0.05):
    """digitized curve -> uniform grid (log-interpolated), so gm and SS are not driven by point spacing"""
    o = np.argsort(v); v, i = v[o], np.maximum(i[o], 1e-30)
    v, k = np.unique(np.round(v, 4), return_index=True); i = i[k]
    g = np.arange(v[0], v[-1] + 1e-9, step)
    return g, 10 ** np.interp(g, v, np.log10(i))


def vt_k(v, i, vd=0.05, L=L_DRAWN, W=W_DRAWN):
    """Table 8 method: linear extrapolation at max gm, minus Vd/2; K = gm_max L / (W Vd); A and um"""
    o = np.argsort(v); v, i = v[o], i[o]
    gm = np.gradient(i, v); j = int(np.argmax(gm))
    return v[j] - i[j] / gm[j] - vd / 2, gm[j] * L / (W * vd)


def ss(v, i):
    o = np.argsort(v); v, i = v[o], np.maximum(i[o], 1e-30)
    best = None
    for k in range(len(v) - 3):
        if 1e-13 <= i[k] and i[k + 3] <= 1e-7 and v[k + 3] > v[k]:
            sl = (np.log10(i[k + 3]) - np.log10(i[k])) / (v[k + 3] - v[k])
            if sl > 0:
                best = min(best or 1e9, 1000 / sl)
    return round(best, 1) if best else None


def electricals(run, out):
    res = {}
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.6), layout='constrained')
    for ax, dev, fig_name in ((axs[0], 'nmos', 'fig12_nmos_idvg'), (axs[1], 'pmos', 'fig11_pmos_idvg')):
        e = run / f'elec_{dev}' / dev
        r = {}
        ref = REF[fig_name]
        for vd, case in (('0.05', 'lin_vbs0'), ('3.3', 'sat')):
            f = e / case / 'transfer.dat'
            if f.exists():
                v, i = transfer(f)
                ax.semilogy(v, i * W_DRAWN, color=OURS, lw=1.8, ls='-' if vd == '0.05' else '--', label=f'this work, |Vd| = {vd}')
            m = np.array(ref[f'measured_vd{vd}']); t = np.array(ref[f'medici_vd{vd}'])
            ax.semilogy(np.abs(m[:, 0]), m[:, 1], 'o', ms=2, color=MEAS, label=f'measured, |Vd| = {vd}')
            ax.semilogy(np.abs(t[:, 0]), t[:, 1], '^-' if vd == '0.05' else 'x--', ms=3, lw=.8, color=THEIRS, label=f'MEDICI, |Vd| = {vd}')
        ax.set(title=f'{dev.upper()} W/L = 2.5/0.4 um (Fig. {12 if dev == "nmos" else 11})', xlabel='|Vg| (V)',
               ylabel='|Id| (A), W = 2.5 um', ylim=(1e-14, 1e-2), xlim=(0, 3.5))
        ax.grid(alpha=.3, which='both'); ax.legend(fontsize=7, ncol=2)
        # one method for all three.  Log charts (Figs. 11-12: measured, MEDICI) resolve ~0.08 decade
        # per chart point, enough for constant-current Vt, SS, Ion and leakage but not for gm:
        # the linear-extrapolation Vt / K / gamma of Table 8 come from Fig. 15 (linear axis)
        def log_metrics(vl, il, vs, is_):
            vl, il = resample(vl, il, 0.01)
            m = (il >= 1e-9) & (il <= 1e-7)   # above every curve's leakage floor
            ssv = 1000 / np.polyfit(vl[m], np.log10(il[m]), 1)[0] if m.sum() > 3 else None
            vs_, is2 = resample(vs, is_, 0.01)
            return {'Vt_cc_V': round(float(np.interp(np.log10(ICC), np.log10(il), vl)), 3),
                    'SS_mV_dec': round(float(ssv), 1) if ssv else None,
                    'leak_A_per_um': float('%.3g' % (np.interp(0, vs_, is2) / W_DRAWN)),
                    'Ion_A_per_um': float('%.3g' % (np.interp(3.3, vs_, is2) / W_DRAWN))}
        for who in ('measured', 'medici'):
            lin = np.abs(np.array(ref[f'{who}_vd0.05'])).T
            sat = np.abs(np.array(ref[f'{who}_vd3.3'])).T
            r[who] = log_metrics(lin[0], lin[1], sat[0], sat[1])
        f15 = REF['fig15_idvg_lin']
        vts = {}
        for b in range(4):
            m = np.array(f15[f'vbs{b}']); m = m[(m[:, 0] > 0) if dev == 'nmos' else (m[:, 0] < 0)]
            v, i = resample(np.abs(m[:, 0]), np.maximum(np.abs(m[:, 1]), 1e-12), 0.05)
            i = np.interp(v, np.sort(np.abs(m[:, 0])), np.abs(m[:, 1])[np.argsort(np.abs(m[:, 0]))])  # linear data
            vts[b], k = vt_k(v, i)
            if b == 0:
                r['measured'].update(Vt_V=round(float(vts[0]), 3), K_uA_V2=round(float(k) * 1e6, 1))
        phib = 0.02585 * np.log(TARGETS[dev]['nsub_cm3'] / 1e10)
        g = lambda b: round(float((vts[b] - vts[0]) / (np.sqrt(2 * phib + b) - np.sqrt(2 * phib))), 3)
        r['measured'].update(gamma1=g(1), gamma2=g(3))
        ours = {}
        e = run / f'elec_{dev}' / dev
        if (e / 'lin_vbs0' / 'transfer.dat').exists() and (e / 'sat' / 'transfer.dat').exists():
            v0, i0 = transfer(e / 'lin_vbs0' / 'transfer.dat'); vs, is_ = transfer(e / 'sat' / 'transfer.dat')
            ours = log_metrics(v0, i0 * W_DRAWN, vs, is_ * W_DRAWN)
        mf = run / f'elec_{dev}' / 'metrics.json'
        if mf.exists():
            m = json.loads(mf.read_text())[dev]
            r['ours'] = {k: m.get(k) for k in ('Vt_V', 'K_uA_V2', 'gamma1', 'gamma2')}
            r['ours']['Vt_V'] = abs(r['ours']['Vt_V']) if r['ours']['Vt_V'] is not None else None
            r['ours']['gamma1'] = abs(r['ours']['gamma1']) if r['ours']['gamma1'] is not None else None
            r['ours']['gamma2'] = abs(r['ours']['gamma2']) if r['ours']['gamma2'] is not None else None
            r['ours'].update(ours)
        t = TARGETS[dev]
        r['table8'] = {'Vt_V': abs(t['vt_V']), 'K_uA_V2': t['k_uA_V2'], 'SS_mV_dec': t['ss_mV_dec'], 'gamma1': t['gamma1'],
                       'gamma2': t['gamma2'], 'leak_A_per_um': t['leak_A_per_um']}
        res[dev] = r
    fig.savefig(out / 'idvg.png', dpi=140); plt.close(fig)

    # Fig. 15: linear Id-Vg at |Vbs| = 0-3 V; Fig. 17: Id-Vd
    for name, key, cases, xlab, ylab, scale in (
            ('body', 'fig15_idvg_lin', [(f'lin_vbs{b}', f'vbs{b}') for b in range(4)], 'Vg (V)', 'Id (uA), W = 2.5 um', 1e6),
            ('idvd', 'fig17_idvd', [(f'idvd_vg{g}', f'vg{g}') for g in range(1, 5)], 'Vd (V)', 'Id (mA), W = 2.5 um', 1e3)):
        fig, ax = plt.subplots(figsize=(9, 4.6), layout='constrained')
        colors = ['#2356a8', '#c2185b', '#2e7d32', '#000000']
        for (case, ser), c in zip(cases, colors):
            m = np.array(REF[key][ser])
            ax.plot(m[:, 0], m[:, 1] * scale, '.', ms=3, color=c, alpha=.6)
            for dev, sign in (('nmos', 1), ('pmos', -1)):
                f = run / f'elec_{dev}' / dev / case / ('output.dat' if name == 'idvd' else 'transfer.dat')
                if f.exists():
                    v, i = transfer(f, 'Drain' if name == 'idvd' else 'Gate')
                    ax.plot(sign * v, i * W_DRAWN * scale, '-', color=c, lw=1.5, label=f'{ser} this work' if dev == 'nmos' else None)
        ax.set(xlabel=xlab, ylabel=ylab, title=f'{"Fig. 15, |Vd| = 50 mV" if name == "body" else "Fig. 17"}: '
                                                'measured (dots) vs this work (lines); PMOS at negative bias')
        ax.grid(alpha=.3); ax.legend(fontsize=7)
        fig.savefig(out / f'{name}.png', dpi=140); plt.close(fig)
    return res


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('run', type=Path)
    p.add_argument('--report', action='store_true')
    p.add_argument('--cv', type=Path, help='cv.py run folder: its C-V figure goes into the report')
    a = p.parse_args()
    run = a.run.resolve()
    out = run / 'compare'
    out.mkdir(exist_ok=True)
    result = {'process': profiles(run, out), 'electrical': electricals(run, out)}
    (out / 'comparison.json').write_text(json.dumps(result, indent=1) + '\n')
    print(json.dumps(result, indent=1))
    if a.report:
        case = run / 'nmos'
        rep = case / 'report'
        rep.mkdir(exist_ok=True)
        for f in out.iterdir():
            shutil.copy(f, rep / f.name)
        if a.cv and (a.cv / 'cv_poly_sensitivity.png').exists():
            shutil.copy(a.cv / 'cv_poly_sensitivity.png', rep / 'cv.png')
        sys.path.insert(0, str(HERE))
        from build_decks import Deck
        from deck_report import FILENAME, write_report
        warnings = write_report(case / FILENAME, Deck('nmos').build(), case_dir=case, deck_dir=HERE,
                                title='UCB CMOS161 NMOS · Workbench report', metadata=('CMOS161', str(run)))
        for w in warnings:
            print('warning:', w)
        print('wrote', case / FILENAME)


if __name__ == '__main__':
    main()
