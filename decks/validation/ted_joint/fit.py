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
_H = CW_REF['heldout_800C']; _d = np.array(_H['asimplanted']['depth_um']); _c = np.array(_H['asimplanted']['conc'])
_sl = np.polyfit(_d[-4:], np.log(_c[-4:]), 1); _dx = np.arange(_d[-1] + 0.005, 0.6, 0.005)
D8 = np.r_[0.0, _d, _dx]; C8 = np.r_[_c[0], _c, np.exp(np.polyval(_sl, _dx))]; C8 = C8 / np.trapezoid(C8, D8 * 1e-4) * _H['dose']
N_F_SI180 = 4.6e13
PK_OXIDE = False  # --packan-oxide
WITH_LIM = False  # --with-lim
WITH_TIMING = False  # --with-timing
_t = importlib.util.spec_from_file_location('tem_cal', V / 'ted_eaglesham1994' / 's311_calib.py'); TEM = importlib.util.module_from_spec(_t); _t.loader.exec_module(TEM)
TEM_SETS = [(815, [10, 30, 60, 120]), (737, [140, 420, 840, 1680])]   # s; TEM decay points used (store > ~1e12)
TIMING = [('900C_10s', 900, 3e14, 10 / 60, 0.389), ('900C_20s', 900, 3e14, 20 / 60, 0.372),
          ('800C_15min', 800, 2e14, 15, 0.411), ('800C_4h', 800, 2e14, 240, 0.438)]   # 1e17 depths (um)
_l = importlib.util.spec_from_file_location('lim_sc', V / 'ted_lim1995' / 'suprem_case.py'); LIM = importlib.util.module_from_spec(_l); _l.loader.exec_module(LIM)
LIM_REF = LIM.REF['fig2']
DROP = set()  # Cowern doses left out of the fit (--drop), diagnosis only
LOG = HERE / 'fit.log'


def icards(scale, dE, ks, ks_ox=None, ksE=0.0):
    """interstitial cards; ks_ox: separate recombination at a Si/SiO2 interface (default: ks, one value for both);
    ksE > 0: Ksurf thermally activated, ks (and ks_ox) are then the values at 800 C (a recombination length
    lambda = D_I / Ksurf that is constant in T gives ksE = D_I's activation, Lim et al. 1995)"""
    E = 1.58 - dE
    C0 = scale * 3.11e19 * np.exp(-1.58 / (KB * 1273.15)) / np.exp(-E / (KB * 1273.15))
    ko = ks if ks_ox is None else ks_ox
    f = np.exp(ksE / (KB * 1073.15))
    return [f'interst silicon Cstar.0={C0:.5e} Cstar.E={E:.5f}',
            f'interst silicon /gas Ksurf.0={ks * f:.5g} Ksurf.E={ksE:.4f} Krat.0=0 Krat.E=0',
            f'interst silicon /oxide Ksurf.0={ko * f:.5g} Ksurf.E={ksE:.4f} Krat.0=0 Krat.E=0']


def pcards(P):
    """cards from a result file (fit.json format; Ksurf_oxide_cm_s optional)"""
    c = icards(P['DICI_scale_1000C'], -P['DICI_dE_eV'], P['Ksurf_cm_s'], P.get('Ksurf_oxide_cm_s'), P.get('Ksurf_E_eV', 0.0))
    if P.get('s311_0'):   # reversible {311} clusters (Stolk 1997 Eq. 15)
        c.append(f"interst silicon s311.0={P['s311_0']:.5g}")
    return c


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
    ks_ox = float(np.exp(q[4])) if len(q) > 4 else None   # q[4]: ln Ksurf at Si/SiO2 (--split-ksurf)
    n_f = N_F_SI180 * float(np.exp(q[5])) if len(q) > 5 else N_F_SI180  # q[5]: ln(N_F / 4.6e13) (--fit-nf; near 0, so scipy's relative finite-difference step stays small)
    ksE = float(q[6]) if len(q) > 6 else 0.0   # q[6]: Ksurf activation (eV), ks then at 800 C (--ksurf-act)
    sh = float(np.exp(q[7])) if len(q) > 7 else 0.0   # q[7]: ln S_h of the cluster interstitial buffer (--buffer; cl.mmax 1)
    bl = f' cl.mmax=1 cl.sh={sh:.5g}' if sh > 0 else ''
    s0 = float(np.exp(q[8])) if len(q) > 8 else 0.0   # q[8]: ln s311.0, reversible {311} clusters (--s311)
    cards = icards(scale, dE, ks, ks_ox, ksE); jobs = {}
    if s0 > 0:
        cards = cards + [f'interst silicon s311.0={s0:.5g}']
        for T, ts in TEM_SETS:   # TEM {311} decay (Stolk 1997 Figs. 5-6): 40 keV Si 5e13, store vs time
            wd = OUT / tag / f'tem_{T}'; jobs[('tem', T)] = (TEM.deck(wd, cards, 0.0, T, ts), wd)
    for T in ('800', '900', '1000'):
        for dose in PK_REF['dose_cm2']:
            wd = OUT / tag / f'pk_T{T}_{dose:.0e}'
            txt = with_cards(PK.deck(int(T), PK_REF['anneal_s'][T], dose, 'default', n_f, wd), cards)
            if PK_OXIDE:   # the 30 nm thermal oxide grown before the B implant stays on (C-V profiling)
                k = txt.index('diffuse time'); txt = txt[:k] + 'deposit oxide thick=0.03 divisions=4\n' + txt[k:]
            jobs[('pk', T, dose)] = (txt, wd)
    if WITH_LIM:   # Lim, Rafferty & Klemens 1995: TED of a deep marker vs etch-back of the bare surface
        for e in LIM_REF['etch_um']:
            wd = OUT / tag / f'lim_e{e:.3f}'; jobs[('lim', e)] = (LIM.deck(e, cards, n_f, wd), wd)
    wd = OUT / tag / 'stolk'
    txt = SK.deck(SK_REF, wd).replace('cl.fac=1.9', f'cl.fac=1.9 cl.n={cl_n:g}{bl}')
    jobs[('sk',)] = (with_cards(txt, cards), wd)
    for dose, key in ((2e13, '2e13'), (3e14, '3e14')):
        if key in DROP:
            continue
        wd = OUT / tag / f'cw_{key}'; jobs[('cw', key)] = (cowern_deck(wd, dose, cards, cl_n).replace(f'cl.n={cl_n:g}\n', f'cl.n={cl_n:g}{bl}\n'), wd)
    if WITH_TIMING:   # Cowern 1990 time series: 900 C / 3e14 10 s, 20 s RTA (Fig. 3) and 800 C / 2e14 15 min, 4 h (Fig. 1a)
        for name, T, dose, mins, dd in TIMING:
            wd = OUT / tag / f'tm_{name}'
            t = cowern_deck(wd, dose, cards, cl_n, T=T, minutes=mins).replace(f'cl.n={cl_n:g}\n', f'cl.n={cl_n:g}{bl}\n')
            if T == 800:
                np.savetxt(wd / 'boron.dat', np.c_[D8, C8], fmt='%.5e'); np.savetxt(wd / 'i311.dat', np.c_[D8, np.maximum(C8, 1.0)], fmt='%.5e')
            jobs[('tm', name)] = (t, wd)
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
        if key in DROP:
            continue
        try:
            f = jobs[('cw', key)][1] / 't1.str'
            x, Bt = common.profile(f, 'Boron', depth=0.8)
            o = CW_REF['annealed'][key]; od = np.array(o['depth_um']); oc = np.array(o['conc'])
            r_cw += list(np.log(np.interp(od, x, Bt) / oc))
            info[f'cowern_{key}_d17'] = float(np.interp(-17, -np.log10(np.maximum(Bt, 1)), x))
        except Exception:
            r_cw += [5.0] * 10
    rms = lambda r: float(np.sqrt(np.mean(np.square(r))))
    r_tm = []
    if WITH_TIMING:   # 1e17 depth: residual (model - data) / 15 nm x 0.1 (one reading error weighs like a 10 % miss)
        dd17 = {}
        for name, T, dose, mins, dd in TIMING:
            try:
                x, Bt = common.profile(jobs[('tm', name)][1] / 't1.str', 'Boron', depth=0.8)
                v = float(np.interp(-17, -np.log10(np.maximum(Bt, 1)), x))
            except Exception:
                v = dd + 0.3
            dd17[name] = round(v, 4); r_tm.append(0.1 * (v - dd) / 0.015)
        info['timing_d17'] = dd17
    r_tem = []
    if s0 > 0:   # ln(store / TEM fit 5e13 exp(-k t)), k = 0.024 / s at 815 C with Stolk's 3.8 eV; model floor 1e10
        for T, ts in TEM_SETS:
            k = 0.024 * np.exp(-3.8 / KB * (1 / (T + 273.15) - 1 / 1088.15)); vals = []
            for t in ts:
                try:
                    x, c = common.profile(jobs[('tem', T)][1] / f's{t}.str', 'I311', depth=1.0); v = np.trapezoid(c, x * 1e-4)
                except Exception:
                    v = 1e10
                vals.append(float(f'{v:.3g}')); r_tem.append(np.log(max(v, 1e10) / (5e13 * np.exp(-k * t))))
            info[f'tem_{T}'] = vals
        info['tem'] = rms(r_tem)
    r_lim = []
    if WITH_LIM:   # residual (model - data) / error x 0.1: one error bar weighs like a 10 % miss elsewhere
        Dt = []
        for e, d, er in zip(LIM_REF['etch_um'], LIM_REF['Dt_nm2'], LIM_REF['Dt_err_nm2']):
            wd = jobs[('lim', e)][1]; c = LIM.REF['boron_marker_assumed']['Rp_um'] - e
            try:
                v = (LIM.sigma2(wd / 't1.str', c) - LIM.sigma2(wd / 't0.str', c)) / 2 * 1e6
            except Exception:
                v = 1e5
            Dt.append(round(v)); r_lim.append(0.1 * (v - d) / er)
        info['lim_Dt'] = Dt
    info.update(pk=rms(r_pk), sk=rms(r_sk), cw=rms(r_cw), failed=[str(k) for k, (rc, _) in res.items() if rc != 0])
    if WITH_LIM:
        info['lim'] = rms(r_lim)
    if WITH_TIMING:
        info['tm'] = rms(r_tm)
    out = np.r_[np.array(r_pk) / np.sqrt(len(r_pk)), np.array(r_sk) / np.sqrt(len(r_sk)), np.array(r_cw) / np.sqrt(len(r_cw)),
                np.array(r_lim) / np.sqrt(max(1, len(r_lim))), np.array(r_tm) / np.sqrt(max(1, len(r_tm))),
                np.array(r_tem) / np.sqrt(max(1, len(r_tem)))]
    with open(LOG, 'a') as lg:
        print(f'scale {scale:.4g} dE {dE:.4f} Ksurf {ks:.4g}{"" if ks_ox is None else f" Ksurf_ox {ks_ox:.4g}"} cl.n {cl_n:.3f} -> Packan {info["pk"]:.3f} Stolk {info["sk"]:.3f} '
              f'Cowern {info["cw"]:.3f}{f" Lim {info['lim']:.3f}" if WITH_LIM else ""}{f" timing {info['tm']:.3f}" if WITH_TIMING else ""}{f" S_h {sh:.4g}" if sh else ""}{f" TEM {info['tem']:.3f} s311.0 {s0:.4g}" if s0 else ""} (ln rms) {json.dumps({k: v for k, v in info.items() if k not in ("pk", "sk", "cw", "lim", "tm", "tem")})}', file=lg, flush=True)
    if verbose:
        print(json.dumps(info, indent=1))
    return out, info


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--eval')
    p.add_argument('--drop', default='', help='comma list of Cowern doses to leave out (2e13,3e14); diagnosis only')
    p.add_argument('--out', default='fit.json', help='result file (in this folder)')
    p.add_argument('--cln', type=float, help='fix cl.n at this value (3 free parameters)')
    p.add_argument('--start', help='result file to start from (in this folder)')
    p.add_argument('--start-cln', type=float, default=1.0, help='starting cl.n with --start (Mannino 2000: ~1)')
    p.add_argument('--with-timing', action='store_true', help='add the Cowern 1990 time series (900 C 10/20 s RTA, 800 C 15 min / 4 h)')
    p.add_argument('--s311', action='store_true', help='reversible {311} clusters (s311.0 free, TEM decay added); needs --cln')
    p.add_argument('--buffer', action='store_true', help='cluster interstitial buffer (cl.mmax 1, S_h free); needs --cln')
    p.add_argument('--with-lim', action='store_true', help='add Lim et al. 1995 (surface etch-back) to the fit set')
    p.add_argument('--packan-oxide', action='store_true', help='Packan anneals keep the 30 nm oxide (/oxide surface)')
    p.add_argument('--fit-nf', action='store_true', help='also fit the Frenkel floor of the 180 keV Si implants (with --split-ksurf)')
    p.add_argument('--ksurf-act', action='store_true', help='Ksurf thermally activated (free E_K; Ksurf fitted at 800 C); needs --cln --fit-nf')
    p.add_argument('--split-ksurf', action='store_true', help='separate Ksurf for bare (/gas) and oxide-capped (/oxide) surfaces; needs --cln')
    a = p.parse_args()
    global LOG, PK_OXIDE, WITH_LIM, WITH_TIMING
    PK_OXIDE = a.packan_oxide; WITH_LIM = a.with_lim; WITH_TIMING = a.with_timing
    DROP.update(k for k in a.drop.split(',') if k)
    if a.out != 'fit.json':
        LOG = HERE / (Path(a.out).stem + '.log')
    if a.eval:
        sc, dE, ks, cn = map(float, a.eval.split(','))
        evaluate([np.log(sc), dE, np.log(ks), cn], tag='single', verbose=True); return
    f0 = json.loads((V / 'ted_packan1990' / 'fit_suprem.json').read_text())
    x0 = [np.log(f0['DICI_scale_1000C']), -f0['DICI_dE_eV'], np.log(3e-3), 1.0]
    if a.start:   # start from a previous result (its D_I C_I* and Ksurf; cl.n from --start-cln)
        P0 = json.loads((HERE / a.start).read_text())
        x0 = [np.log(P0['DICI_scale_1000C']), -P0['DICI_dE_eV'], np.log(P0['Ksurf_cm_s']), a.start_cln]
    lo = [np.log(0.02), 0.0, np.log(1e-5), 0.0]; hi = [np.log(10.0), 2.0, np.log(1e-2), 2.0]
    if a.split_ksurf and a.cln is None:
        p.error('--split-ksurf needs --cln')
    if a.cln is not None:   # cl.n fixed: fit the others, pad the covariance
        if a.split_ksurf:   # free: ln scale, dE, ln Ksurf(/gas), ln Ksurf(/oxide) (<= 1e-1: Si/SiO2 may be sink-like)
            full = lambda q: np.r_[q[:3], a.cln, q[3:]]
            x0f, lof, hif = x0[:3] + [np.log(3e-3)], lo[:3] + [np.log(1e-5)], hi[:3] + [np.log(1e-1)]
            ds, xs = [0.05, 0.02, 0.05, 0.05], [1, 0.3, 1, 1]
            if a.fit_nf:
                x0f, lof, hif = x0f + [0.0], lof + [np.log(3e12 / N_F_SI180)], hif + [np.log(5e14 / N_F_SI180)]
                ds, xs = ds + [0.05], xs + [1]
        elif a.s311:   # q = ln s, dE, ln Ksurf, ln s311.0 (one Ksurf, N_F fixed, no buffer)
            full = lambda q: np.r_[q[:3], a.cln, q[2], 0.0, 0.0, -np.inf, q[3]]
            x0f, lof, hif = x0[:3] + [np.log(2.2e-4)], lo[:3] + [np.log(1e-6)], hi[:3] + [np.log(1e-1)]
            lof[1] = -1.0   # D_I C_I* activation up to 5.8 eV (TEM decay + E_311 imply ~5.2)
            ds, xs = [0.05, 0.02, 0.05, 0.005], [1, 0.3, 1, 1]   # ln s311.0 ~ -8.4: 0.005 relative = 0.04 absolute
        elif a.buffer:   # q = ln s, dE, ln Ksurf, ln S_h (cl.mmax 1, one Ksurf, N_F fixed)
            full = lambda q: np.r_[q[:3], a.cln, q[2], 0.0, 0.0, q[3]]
            x0f, lof, hif = x0[:3] + [np.log(100.0)], lo[:3] + [np.log(1.0)], hi[:3] + [np.log(1e5)]
            ds, xs = [0.05, 0.02, 0.05, 0.02], [1, 0.3, 1, 1]
        elif a.fit_nf and a.ksurf_act:   # one Ksurf (at 800 C) with activation E_K, N_F free: q = ln s, dE, ln Ks800, ln N_F/N_F0, E_K
            full = lambda q: np.r_[q[:3], a.cln, q[2], q[3], q[4]]
            x0f, lof, hif = x0[:3] + [0.0, 1.5], lo[:3] + [np.log(3e12 / N_F_SI180), 0.0], hi[:3] + [np.log(5e14 / N_F_SI180), 4.0]
            lof[2], hif[2] = np.log(1e-6), np.log(1e-2)    # Ksurf at 800 C
            x0f[2] = np.log(1e-4)
            ds, xs = [0.05, 0.02, 0.005, 0.05, 0.05], [1, 0.3, 1, 1, 0.5]   # ln Ks800 ~ -9: 0.005 relative = 0.05 absolute
        elif a.fit_nf:   # one Ksurf for both surfaces, Frenkel floor free: q = ln s, dE, ln Ksurf, ln N_F
            full = lambda q: np.r_[q[:3], a.cln, q[2], q[3]]
            x0f, lof, hif = x0[:3] + [0.0], lo[:3] + [np.log(3e12 / N_F_SI180)], hi[:3] + [np.log(5e14 / N_F_SI180)]
            ds, xs = [0.05, 0.02, 0.05, 0.05], [1, 0.3, 1, 1]
        else:
            full = lambda q: np.r_[q, a.cln]
            x0f, lof, hif, ds, xs = x0[:3], lo[:3], hi[:3], [0.05, 0.02, 0.05], [1, 0.3, 1]
        n = len(x0f)
        fit = least_squares(lambda q: evaluate(full(q))[0], x0f, bounds=(lof, hif), diff_step=ds, max_nfev=80, x_scale=xs)
        J = fit.jac; cn = np.linalg.pinv(J.T @ J) * (2 * fit.cost / max(1, len(fit.fun) - n))
        at_b = [bool(abs(fit.x[i] - lof[i]) < 1e-6 or abs(fit.x[i] - hif[i]) < 1e-6) for i in range(n)]
        cov = np.full((4, 4), np.nan); cov[:3, :3] = cn[:3, :3]; cov[3, 3] = 0.0; xf = fit.x; fit.x = full(xf); lo[3] = hi[3] = np.nan
    else:
        a.split_ksurf = False
        fit = least_squares(lambda q: evaluate(q)[0], x0, bounds=(lo, hi), diff_step=[0.05, 0.02, 0.05, 0.05], max_nfev=80, x_scale=[1, 0.3, 1, 0.5])
        J = fit.jac; cov = np.linalg.pinv(J.T @ J) * (2 * fit.cost / max(1, len(fit.fun) - 4))
    _, info = evaluate(fit.x, tag='final' if a.out == 'fit.json' else Path(a.out).stem)
    extra = dict(with_lim=a.with_lim, packan_oxide=a.packan_oxide, with_timing=a.with_timing)
    if a.s311:
        extra.update(s311_0=float(np.exp(xf[3])), sd_ln_s311_0=float(np.sqrt(cn[3, 3])),
                     corr_free=np.round(cn / np.sqrt(np.outer(np.diag(cn), np.diag(cn))), 2).tolist())
    if a.buffer:
        extra.update(cl_mmax=1.0, cl_sh=float(np.exp(xf[3])), sd_ln_cl_sh=float(np.sqrt(cn[3, 3])),
                     corr_free=np.round(cn / np.sqrt(np.outer(np.diag(cn), np.diag(cn))), 2).tolist())
    if a.ksurf_act:
        extra.update(Ksurf_E_eV=float(xf[4]), sd_Ksurf_E=float(np.sqrt(cn[4, 4])), Ksurf_note='Ksurf_cm_s is the value at 800 C')
    if a.fit_nf and not a.split_ksurf:
        extra.update(N_F_Si180_fit=N_F_SI180 * float(np.exp(xf[3])), sd_ln_N_F=float(np.sqrt(cn[3, 3])),
                     corr_free=np.round(cn / np.sqrt(np.outer(np.diag(cn), np.diag(cn))), 2).tolist())
    if a.split_ksurf:
        extra.update(Ksurf_oxide_cm_s=float(np.exp(xf[3])), sd_ln_Ksurf_oxide=float(np.sqrt(cn[3, 3])),
                     **({'N_F_Si180_fit': N_F_SI180 * float(np.exp(xf[4])), 'sd_ln_N_F': float(np.sqrt(cn[4, 4]))} if a.fit_nf else {}),
                     corr_split=np.round(cn / np.sqrt(np.outer(np.diag(cn), np.diag(cn))), 2).tolist(), at_bounds_split=at_b)
    res = dict(**extra, DICI_scale_1000C=float(np.exp(fit.x[0])), DICI_dE_eV=float(-fit.x[1]), Ksurf_cm_s=float(np.exp(fit.x[2])), cl_n=float(fit.x[3]),
               sd=dict(ln_scale=float(np.sqrt(cov[0, 0])), dE=float(np.sqrt(cov[1, 1])), ln_Ksurf=float(np.sqrt(cov[2, 2])), cl_n=float(np.sqrt(cov[3, 3]))),
               corr=np.round(cov[:3, :3] / np.sqrt(np.outer(np.diag(cov)[:3], np.diag(cov)[:3])), 2).tolist(), at_bounds=[bool(abs(fit.x[i] - lo[i]) < 1e-6 or abs(fit.x[i] - hi[i]) < 1e-6) for i in range(4)],
               errors=info, nfev=int(fit.nfev),
               fixed=dict(k311='0.024/s at 815 C, 3.8 eV', cl_ac='5e-9 cm', cl_fac=1.9, N_F_Si180=N_F_SI180, N_F_B=0), dropped=sorted(DROP), cl_n_fixed=a.cln is not None)
    (HERE / a.out).write_text(json.dumps(res, indent=1)); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
