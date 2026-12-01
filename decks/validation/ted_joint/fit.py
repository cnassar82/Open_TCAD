#!/usr/bin/env python3
"""Phase 2: joint calibration of the TED model in SUPREM-IV (1D columns) on
  Packan & Plummer 1990 Fig. 4 (15 sqrt(Dt) points), Stolk et al. 1997 Fig. 1 (FZ: SIMS + carriers),
  Cowern et al. 1990 Fig. 4(a) (900 C 15 min, 2e13 and 3e14 SIMS points).
Free: D_I C_I* (scale at 1000 C, activation shift), interstitial surface recombination Ksurf (<= 1e-2 cm/s: above
it a diffusion restart can fail, decks/validation/README.md), cl.n.  Fixed from direct measurements: k311 (Stolk),
a_c = 0.5 A (Stolk), C_enh = 1.9 n_i (Cowern 1990 at 800 and 900 C), Frenkel floor 4.6e13 for 180 keV Si (Packan);
0 for the B implants (nuclear energy loss of 25-30 keV B ~0.07x that of 180 keV Si: ~3e12, small next to +1).
Each dataset weighs equally (residuals / sqrt(n)).  Writes fit.json, fit.log.

    python3 decks/validation/ted_joint/fit.py [--eval P0,P1,P2,P3]   (one evaluation, prints per-dataset errors)
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
HERE = Path(__file__).resolve().parent; V = HERE.parent
sys.path[:0] = [str(V), str(V / 'ted_packan1990'), str(V / 'ted_stolk1997_fz')]
import common  # noqa: E402
import suprem_case as PK  # noqa: E402  (Packan)
import importlib.util
_s = importlib.util.spec_from_file_location('stolk_sc', V / 'ted_stolk1997_fz' / 'suprem_case.py'); SK = importlib.util.module_from_spec(_s); _s.loader.exec_module(SK)
KB = 8.617e-5
PK_REF = json.loads((V / 'ted_packan1990' / 'reference.json').read_text())['fig4']
SK_REF = json.loads((V / 'ted_stolk1997_fz' / 'reference.json').read_text())
CW_REF = json.loads((V / 'ted_cowern1990' / 'reference.json').read_text())
OUT = HERE / 'out'
N_F_SI180 = 4.6e13


def icards(scale, dE, ks):
    E = 1.58 - dE
    C0 = scale * 3.11e19 * np.exp(-1.58 / (KB * 1273.15)) / np.exp(-E / (KB * 1273.15))
    return [f'interst silicon Cstar.0={C0:.5e} Cstar.E={E:.5f}',
            f'interst silicon /gas Ksurf.0={ks:.5g} Ksurf.E=0 Krat.0=0 Krat.E=0',
            f'interst silicon /oxide Ksurf.0={ks:.5g} Ksurf.E=0 Krat.0=0 Krat.E=0']


def with_cards(txt, cards, extra_boron=''):
    """replace every interstitial card of a deck by `cards`, append boron cluster settings"""
    lines = [l for l in txt.splitlines() if not l.startswith('interst silicon')]
    k = [i for i, l in enumerate(lines) if l.startswith('method two.dim')][0]
    lines[k:k] = cards + ([extra_boron] if extra_boron else [])
    return '\n'.join(lines) + '\n'


def cowern_deck(wd, dose, cards, cl_n, T=900, minutes=15):
    wd.mkdir(parents=True, exist_ok=True)
    a = CW_REF['asimplanted_2e13']; d = np.array(a['depth_um']); c = np.array(a['conc'])
    sl = np.polyfit(d[-4:], np.log(c[-4:]), 1); dx = np.arange(d[-1] + 0.005, 0.6, 0.005)
    d = np.r_[0.0, d, dx]; c = np.r_[c[0], c, np.exp(np.polyval(sl, dx))]
    c = c / np.trapezoid(c, d * 1e-4) * dose
    np.savetxt(wd / 'boron.dat', np.c_[d, c], fmt='%.5e'); np.savetxt(wd / 'i311.dat', np.c_[d, np.maximum(c, 1.0)], fmt='%.5e')
    lines = [common.column(init='phosphorus conc=5e13', orient=111, surface=0.002, depth=20.0, bulk=1.0,
                           extra_lines=['line y loc=0.8 spac=0.004', 'line y loc=3.0 spac=0.05']),
             common.model_cards('calibrated'), *cards, f'boron silicon cl.ac=5e-9 cl.fac=1.9 cl.n={cl_n:g}',
             'method two.dim', 'profile boron infile=boron.dat', 'profile i311 infile=i311.dat',
             '# 300 nm CVD oxide cap (400 C)', 'deposit oxide thick=0.3 divisions=6',
             f'diffuse time={minutes} temp={T} nitrogen', 'structure outfile=t1.str']
    return '\n'.join(lines) + '\n'


def evaluate(q, tag='e', verbose=False):
    scale, dE, ks, cl_n = float(np.exp(q[0])), float(q[1]), float(np.exp(q[2])), float(q[3])
    cards = icards(scale, dE, ks); jobs = {}
    for T in ('800', '900', '1000'):
        for dose in PK_REF['dose_cm2']:
            wd = OUT / tag / f'pk_T{T}_{dose:.0e}'
            txt = PK.deck(int(T), PK_REF['anneal_s'][T], dose, 'default', N_F_SI180, wd)
            jobs[('pk', T, dose)] = (with_cards(txt, cards), wd)
    wd = OUT / tag / 'stolk'
    txt = SK.deck(SK_REF, wd).replace('cl.fac=1.9', f'cl.fac=1.9 cl.n={cl_n:g}')
    jobs[('sk',)] = (with_cards(txt, cards), wd)
    for dose, key in ((2e13, '2e13'), (3e14, '3e14')):
        wd = OUT / tag / f'cw_{key}'; jobs[('cw', key)] = (cowern_deck(wd, dose, cards, cl_n), wd)
    res = common.run_all(jobs, workers=8)
    r_pk, r_sk, r_cw, info = [], [], [], {}
    for T in ('800', '900', '1000'):
        for k, dose in enumerate(PK_REF['dose_cm2']):
            wd = jobs[('pk', T, dose)][1]
            try:
                m = np.sqrt(max(PK.sigma2(wd / 't1.str') - PK.sigma2(wd / 't0.str'), 1e-12) / 2) * 1e3
            except Exception:
                m = 1.0
            r_pk.append(np.log(m / PK_REF['sqrtDt_nm'][T][k]))
    try:
        f = jobs[('sk',)][1] / 't1.str'
        x, Bt = common.profile(f, 'Boron', depth=0.8); _, Ba = common.profile(f, 'BoronActive', depth=0.8)
        od = np.array(SK_REF['depth_um']); U = np.array(SK_REF['annealed']); w = (od > 0.03) & (U > 5e16)
        r_sk += list(np.log(np.interp(od[w], x, Bt) / U[w]))
        cd = np.array(SK_REF['carrier']['depth_um']); cc = np.array(SK_REF['carrier']['conc']); wc = cd < 0.36
        r_sk += list(np.log(np.maximum(np.interp(cd[wc], x, Ba), 1) / cc[wc]))
        info['stolk_d17'] = float(np.interp(-17, -np.log10(np.maximum(Bt, 1)), x)); info['stolk_surface'] = float(Bt[0])
    except Exception:
        r_sk += [5.0] * 20
    for key in ('2e13', '3e14'):
        try:
            f = jobs[('cw', key)][1] / 't1.str'
            x, Bt = common.profile(f, 'Boron', depth=0.8)
            o = CW_REF['annealed'][key]; od = np.array(o['depth_um']); oc = np.array(o['conc'])
            r_cw += list(np.log(np.interp(od, x, Bt) / oc))
            info[f'cowern_{key}_d17'] = float(np.interp(-17, -np.log10(np.maximum(Bt, 1)), x))
        except Exception:
            r_cw += [5.0] * 10
    rms = lambda r: float(np.sqrt(np.mean(np.square(r))))
    info.update(pk=rms(r_pk), sk=rms(r_sk), cw=rms(r_cw), failed=[str(k) for k, (rc, _) in res.items() if rc != 0])
    out = np.r_[np.array(r_pk) / np.sqrt(len(r_pk)), np.array(r_sk) / np.sqrt(len(r_sk)), np.array(r_cw) / np.sqrt(len(r_cw))]
    with open(HERE / 'fit.log', 'a') as lg:
        print(f'scale {scale:.4g} dE {dE:.4f} Ksurf {ks:.4g} cl.n {cl_n:.3f} -> Packan {info["pk"]:.3f} Stolk {info["sk"]:.3f} '
              f'Cowern {info["cw"]:.3f} (ln rms) {json.dumps({k: v for k, v in info.items() if k not in ("pk", "sk", "cw")})}', file=lg, flush=True)
    if verbose:
        print(json.dumps(info, indent=1))
    return out, info


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--eval'); a = p.parse_args()
    if a.eval:
        sc, dE, ks, cn = map(float, a.eval.split(','))
        evaluate([np.log(sc), dE, np.log(ks), cn], tag='single', verbose=True); return
    f0 = json.loads((V / 'ted_packan1990' / 'fit_suprem.json').read_text())
    x0 = [np.log(f0['DICI_scale_1000C']), -f0['DICI_dE_eV'], np.log(3e-3), 1.0]
    lo = [np.log(0.02), 0.0, np.log(1e-5), 0.0]; hi = [np.log(10.0), 2.0, np.log(1e-2), 2.0]
    fit = least_squares(lambda q: evaluate(q)[0], x0, bounds=(lo, hi), diff_step=[0.05, 0.02, 0.05, 0.05], max_nfev=80, x_scale=[1, 0.3, 1, 0.5])
    J = fit.jac; cov = np.linalg.pinv(J.T @ J) * (2 * fit.cost / max(1, len(fit.fun) - 4))
    _, info = evaluate(fit.x, tag='final')
    res = dict(DICI_scale_1000C=float(np.exp(fit.x[0])), DICI_dE_eV=float(-fit.x[1]), Ksurf_cm_s=float(np.exp(fit.x[2])), cl_n=float(fit.x[3]),
               sd=dict(ln_scale=float(np.sqrt(cov[0, 0])), dE=float(np.sqrt(cov[1, 1])), ln_Ksurf=float(np.sqrt(cov[2, 2])), cl_n=float(np.sqrt(cov[3, 3]))),
               corr=np.round(cov / np.sqrt(np.outer(np.diag(cov), np.diag(cov))), 2).tolist(), at_bounds=[bool(abs(fit.x[i] - lo[i]) < 1e-6 or abs(fit.x[i] - hi[i]) < 1e-6) for i in range(4)],
               errors=info, nfev=int(fit.nfev),
               fixed=dict(k311='0.024/s at 815 C, 3.8 eV', cl_ac='5e-9 cm', cl_fac=1.9, N_F_Si180=N_F_SI180, N_F_B=0))
    (HERE / 'fit.json').write_text(json.dumps(res, indent=1)); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
