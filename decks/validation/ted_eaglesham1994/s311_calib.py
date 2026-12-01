#!/usr/bin/env python3
"""Calibration of the reversible {311} model (s311.0; Stolk 1997 Eq. 15, E_311 1.38 eV) on TEM data only:
Eaglesham 1994 Fig. 4b / Stolk 1997 Fig. 5: 40 keV Si 5e13 (+1 store), 815 C, interstitials in {311} = 5e13 exp(-0.024 t).
Interstitial parameters from a TED result file (D_I C_I*, Ksurf).  Bare surface (vacuum anneal).
    python3 s311_calib.py --params ../ted_joint/fit_lim.json --s0 3e-4,1e-3,3e-3 [--temps 815]
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; V = HERE.parent
sys.path[:0] = [str(V), str(V / 'ted_joint')]
import common, fit as F  # noqa: E402
TIMES = [10, 30, 60, 120, 240]   # s (scaled by --tscale)
REF = json.loads((HERE / 'reference.json').read_text())


def deck(wd, cards, s0, T, times=None):
    wd.mkdir(parents=True, exist_ok=True)
    y = np.arange(0, 3.0001, 0.002); si = REF['si_implant_assumed']
    g = np.exp(-0.5 * ((y - si['Rp_um']) / si['dRp_um']) ** 2) / (np.sqrt(2 * np.pi) * si['dRp_um'] * 1e-4)
    np.savetxt(wd / 'i311.dat', np.c_[y, np.maximum(5e13 * g, 1.0)], fmt='%.5e')
    lines = [common.column(init='boron conc=1e15', surface=0.002, depth=20.0, bulk=1.0, extra_lines=['line y loc=1.0 spac=0.005']),
             common.model_cards('calibrated'), *cards, *([f'interst silicon s311.0={s0:g}'] if s0 > 0 else []),
             'method two.dim', 'profile i311 infile=i311.dat']
    prev = 0
    for k, t in enumerate(times or TIMES):
        lines += [f'diffuse time={(t - prev) / 60:.6g} temp={T} nitrogen{" continue" if k else ""}', f'structure outfile=s{t}.str']; prev = t
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--params', required=True); p.add_argument('--s0', default='0,3e-4,1e-3,3e-3,1e-2'); p.add_argument('--temps', default='815')
    p.add_argument('--out', type=Path, default=HERE / 'out_s311'); p.add_argument('--tscale', type=float, default=1.0)
    a = p.parse_args(); P = json.loads(Path(a.params).read_text()); cards = F.pcards(P)
    global TIMES; TIMES = [round(t * a.tscale, 3) for t in TIMES]
    jobs = {}
    for T in map(int, a.temps.split(',')):
        for s0 in map(float, a.s0.split(',')):
            wd = a.out / f'T{T}_s{s0:g}'; jobs[(T, s0)] = (deck(wd, cards, s0, T), wd)
    r = common.run_all(jobs, workers=8)
    for (T, s0), (_, wd) in jobs.items():
        row = []
        for t in TIMES:
            f = wd / f's{t}.str'
            if not f.exists(): row.append('   fail'); continue
            x, c = common.profile(f, 'I311', depth=1.0); row.append(f'{np.trapezoid(c, x * 1e-4):.2e}')
        k = 0.024 * np.exp(-3.8 / 8.617e-5 * (1 / (T + 273.15) - 1 / 1088.15))
        print(f'T {T} s311.0 {s0:<7g} I311(t) ' + ' '.join(row) + f'   | TEM fit 5e13 exp(-{k:.3g} t): ' + ' '.join(f'{5e13 * np.exp(-k * t):.2e}' for t in TIMES))


if __name__ == '__main__':
    main()
