#!/usr/bin/env python3
"""Packan & Plummer 1990 Fig. 4 in SUPREM-IV (1D columns): the {311} store (I311) and the fitted interstitial
constants, against the data and the 1D prototype (proto.py, fit.json).

Column: 15 ohm-cm p-type FZ (9e14 B), the B marker (Gaussian, peak 4e16 at 0.45 um, as the paper's Fig. 1),
the 180 keV 29Si damage as '+1' interstitials (profile i311 above 5e12 cm-2, free below) plus the Frenkel
floor N_F (free interstitials, profile interst), method two.dim, the furnace anneal.  Motion
sqrt(Dt) = sqrt(d sigma^2 / 2) of the marker (background removed).

    python3 decks/validation/ted_packan1990/suprem_case.py [--models default|packan] [--doses 1e12,1e14] [--temps 800,1000]
"""
import argparse, json, os, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402

KB = 8.617e-5


def packan_cards(par=None):
    """D_I C_I* = SUPREM x scale at 1000 C, activation lowered by dE (fit.json, or par): C_I* re-activated,
    D_I kept; par = dict(scale, dE, N_F, ksurf) overrides"""
    f = json.loads((HERE / 'fit.json').read_text())
    dE = -f['DICI_dE_eV']; scale = f['DICI_scale_1000C']
    if par:
        dE = par.get('dE', dE); scale = par.get('scale', scale)
    E = 1.58 - dE
    C0 = scale * 3.11e19 * np.exp(-1.58 / (KB * 1273.15)) / np.exp(-E / (KB * 1273.15))
    return [f'interst silicon Cstar.0={C0:.4e} Cstar.E={E:.4f}'], (par or {}).get('N_F', f['N_F_cm2'])


def deck(T, t_s, dose, models, N_F, workdir, ksurf=None, par=None):
    workdir.mkdir(parents=True, exist_ok=True)
    y = np.arange(0, 3.0001, 0.002)
    np.savetxt(workdir / 'boron.dat', np.c_[y, np.maximum(4e16 * np.exp(-0.5 * ((y - 0.45) / 0.10) ** 2), 1.0)], fmt='%.5e')
    prof = np.exp(-0.5 * ((y - 0.25) / 0.08) ** 2); prof /= np.trapezoid(prof, y * 1e-4)
    np.savetxt(workdir / 'plus1.dat', np.c_[y, np.maximum(dose * prof, 1.0)], fmt='%.5e')
    np.savetxt(workdir / 'frenkel.dat', np.c_[y, np.maximum(N_F * prof, 1.0)], fmt='%.5e')
    cards, _ = packan_cards(par) if models == 'packan' else ([], 0)
    lines = [common.column(init='boron conc=9e14', surface=0.002, depth=20.0, bulk=1.0,
                           extra_lines=['line y loc=1.0 spac=0.005', 'line y loc=3.0 spac=0.05']),
             *cards, *([f'interst silicon /gas Ksurf.0={ksurf:g} Ksurf.E=0 Krat.0=0 Krat.E=0'] if ksurf else []), 'method two.dim',
             'profile boron infile=boron.dat', 'structure outfile=t0.str',
             ('profile i311 infile=plus1.dat' if dose >= 5e12 else 'profile interst infile=plus1.dat'),
             *(['profile interst infile=frenkel.dat'] if N_F > 0 else []),
             f'diffuse time={t_s / 60:.6g} temp={T} nitrogen', 'structure outfile=t1.str']
    return '\n'.join(lines) + '\n'


def sigma2(path):
    d, b = common.profile(path, 'Boron', depth=1.2)
    b = np.maximum(b - 9e14, 0); w = (d > 0.15) & (d < 1.0)
    m0 = np.trapezoid(b[w], d[w]); mu = np.trapezoid(b[w] * d[w], d[w]) / m0
    return np.trapezoid(b[w] * (d[w] - mu) ** 2, d[w]) / m0          # um2


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--models', default='packan'); p.add_argument('--doses', default='1e12,1e13,4e13,1e14')
    p.add_argument('--ksurf', type=float, help='interstitial surface recombination velocity (cm/s), default SUPREM')
    p.add_argument('--temps', default='800,900,1000'); p.add_argument('--out', type=Path, default=HERE / 'out_suprem')
    a = p.parse_args()
    ref = json.loads((HERE / 'reference.json').read_text())['fig4']
    _, N_F = packan_cards() if a.models == 'packan' else (None, 0.0)
    jobs = {}
    for T in a.temps.split(','):
        for ds in a.doses.split(','):
            dose = float(ds); wd = a.out / f'T{T}_d{ds}'
            jobs[(T, ds)] = (deck(int(T), ref['anneal_s'][T], dose, a.models, N_F, wd, a.ksurf), wd)
    res = common.run_all({k: v for k, v in jobs.items()})
    out = {}
    for (T, ds), (rc, log) in res.items():
        wd = jobs[(T, ds)][1]
        if not (wd / 't1.str').exists():
            print(f'{T} C {ds}: FAILED rc {rc}'); continue
        m = np.sqrt(max(sigma2(wd / 't1.str') - sigma2(wd / 't0.str'), 0) / 2) * 1e3    # nm
        k = ref['dose_cm2'].index(float(ds)) if float(ds) in ref['dose_cm2'] else None
        dat = ref['sqrtDt_nm'][T][k] if k is not None else None
        out[f'{T}_{ds}'] = dict(model_nm=round(m, 1), data_nm=dat)
        print(f'{T} C, {float(ds):.0e}: SUPREM sqrt(Dt) {m:5.1f} nm   data {dat}')
    (a.out / 'result.json').write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
