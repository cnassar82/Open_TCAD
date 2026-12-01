#!/usr/bin/env python3
"""Lim, Rafferty & Klemens 1995 Fig. 2 in SUPREM-IV (1D columns): TED of a deep B marker vs the distance of the
(bare) surface from the 180 keV Si damage.  The etch-back is applied by shifting the as-implanted profiles up by
the etch depth and dropping what lies above the new surface (the etch removes Si only).  Interstitial parameters
from a TED result file (ted_joint/fit*.json, incl. its Frenkel floor), optional Ksurf override for the bare
surface.  Observable: Dt = d sigma^2 / 2 of the marker.

    python3 suprem_case.py --params ../ted_joint/fit_split_pkox.json [--ksurf 1e-3,1e-2] [--out DIR]
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; V = HERE.parent
sys.path[:0] = [str(V), str(V / 'ted_joint')]
import common  # noqa: E402
import fit as F  # noqa: E402
REF = json.loads((HERE / 'reference.json').read_text())
BG = 9e14


def deck(etch, cards, N_F, wd, T=800, minutes=120):
    wd.mkdir(parents=True, exist_ok=True)
    m, s = REF['boron_marker_assumed']['Rp_um'] - etch, REF['boron_marker_assumed']['dRp_um']
    ri, si = REF['si_implant_assumed']['Rp_um'] - etch, REF['si_implant_assumed']['dRp_um']
    y = np.arange(0, 3.0001, 0.002)
    np.savetxt(wd / 'boron.dat', np.c_[y, np.maximum(1e13 * np.exp(-0.5 * ((y - m) / s) ** 2) / (np.sqrt(2 * np.pi) * s * 1e-4), 1.0)], fmt='%.5e')
    g = np.exp(-0.5 * ((y - ri) / si) ** 2) / (np.sqrt(2 * np.pi) * si * 1e-4)   # per unit dose, cm-3; the etched part is gone
    np.savetxt(wd / 'plus1.dat', np.c_[y, np.maximum(2.7e13 * g, 1.0)], fmt='%.5e')
    np.savetxt(wd / 'frenkel.dat', np.c_[y, np.maximum(N_F * g, 1.0)], fmt='%.5e')
    lines = [common.column(init=f'boron conc={BG:g}', surface=0.002, depth=20.0, bulk=1.0,
                           extra_lines=['line y loc=1.0 spac=0.005', 'line y loc=3.0 spac=0.05']),
             common.model_cards('calibrated'), *cards, 'method two.dim',
             'profile boron infile=boron.dat', 'structure outfile=t0.str',
             'profile i311 infile=plus1.dat', *(['profile interst infile=frenkel.dat'] if N_F > 0 else []),
             f'diffuse time={minutes} temp={T} nitrogen', 'structure outfile=t1.str']
    return '\n'.join(lines) + '\n'


def sigma2(path, centre):
    d, b = common.profile(path, 'Boron', depth=1.2)
    b = np.maximum(b - BG, 0); w = (d > centre - 0.4) & (d < centre + 0.45)
    m0 = np.trapezoid(b[w], d[w]); mu = np.trapezoid(b[w] * d[w], d[w]) / m0
    return np.trapezoid(b[w] * (d[w] - mu) ** 2, d[w]) / m0          # um2


def run(params, ksurfs, out):
    P = json.loads(Path(params).read_text()); N_F = P.get('N_F_Si180_fit', F.N_F_SI180)
    ref = REF['fig2']; jobs = {}
    for ks in ksurfs:
        cards = F.icards(P['DICI_scale_1000C'], -P['DICI_dE_eV'], ks if ks else P['Ksurf_cm_s'], P.get('Ksurf_oxide_cm_s'))
        for e in ref['etch_um']:
            jobs[(ks, e)] = (deck(e, cards, N_F, out / f'ks{ks or "fit"}_e{e:.3f}'), out / f'ks{ks or "fit"}_e{e:.3f}')
    r = common.run_all(jobs, workers=8); res = {}
    for ks in ksurfs:
        Dt = []
        for e in ref['etch_um']:
            wd = jobs[(ks, e)][1]
            c = REF['boron_marker_assumed']['Rp_um'] - e
            Dt.append((sigma2(wd / 't1.str', c) - sigma2(wd / 't0.str', c)) / 2 * 1e6 if (wd / 't1.str').exists() else float('nan'))
        Dt = np.array(Dt); d = np.array(ref['Dt_nm2']); err = np.array(ref['Dt_err_nm2'])
        chi = float(np.sqrt(np.mean(((Dt - d) / err) ** 2)))
        shape = Dt / Dt[0] * d[0]                     # normalized to the unetched point, as the paper
        chi_s = float(np.sqrt(np.mean(((shape - d) / err) ** 2)))
        res[str(ks or P['Ksurf_cm_s'])] = dict(Dt_nm2=[None if np.isnan(v) else round(float(v)) for v in Dt], chi=round(chi, 2), chi_shape=round(chi_s, 2),
                                               failed=[e for e in ref['etch_um'] if r[(ks, e)][0]])
        print(f"Ksurf(gas) {ks or P['Ksurf_cm_s']:.3g}: Dt {[None if np.isnan(v) else round(float(v)) for v in Dt]}  chi {chi:.2f}  shape chi {chi_s:.2f}")
    print(f"data            {ref['Dt_nm2']}")
    return res


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--params', required=True); p.add_argument('--ksurf', default='')
    p.add_argument('--out', type=Path, default=HERE / 'out')
    a = p.parse_args()
    ks = [0.0] + [float(v) for v in a.ksurf.split(',') if v]
    res = run(a.params, ks, a.out / Path(a.params).stem)
    (a.out / f'result_{Path(a.params).stem}.json').write_text(json.dumps(res, indent=1))
