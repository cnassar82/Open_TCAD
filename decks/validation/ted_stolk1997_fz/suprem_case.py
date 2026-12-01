#!/usr/bin/env python3
"""Stolk et al. 1997 Fig. 1 (30 keV B 1.5e14 into FZ Si, 800 C 35 min) in SUPREM-IV, 1D column: the TED model
with parameters calibrated elsewhere (nothing fitted here):
  - {311} store: +1 per implanted ion (profile i311, the as-implanted shape x 1.5e14), release k311 (3.8 eV);
  - interstitials: D_I C_I* and surface recombination from the in-SUPREM Packan fit (../ted_packan1990/fit_suprem.json);
  - boron: activation kinetics of the calibrated set + TED clustering (cl.ac 0.5 A, Stolk eq. 6b; C_enh =
    cl.fac x n_i with cl.fac = 1.9, which gives Cowern 1990's measured 3.5e18 at 800 C and 8e18 at 900 C).

    python3 decks/validation/ted_stolk1997_fz/suprem_case.py [--no-cluster] [--default-interstitials]
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / 'ted_packan1990')]
import common  # noqa: E402
KB = 8.617e-5


def interstitial_cards():
    f = json.loads((HERE.parent / 'ted_packan1990' / 'fit_suprem.json').read_text())
    E = 1.58 + f['DICI_dE_eV']
    C0 = f['DICI_scale_1000C'] * 3.11e19 * np.exp(-1.58 / (KB * 1273.15)) / np.exp(-E / (KB * 1273.15))
    ks = f['Ksurf_cm_s']
    return [f'interst silicon Cstar.0={C0:.4e} Cstar.E={E:.4f}',
            f'interst silicon /gas Ksurf.0={ks:g} Ksurf.E=0 Krat.0=0 Krat.E=0',
            f'interst silicon /oxide Ksurf.0={ks:g} Ksurf.E=0 Krat.0=0 Krat.E=0']


def deck(ref, workdir, cluster=True, calibrated_I=True, T=800, minutes=35, dose=1.5e14, cl_fac=1.9, cl_ac=0.5e-8):
    workdir.mkdir(parents=True, exist_ok=True)
    d = np.array(ref['depth_um']); b = np.array(ref['asimplanted'])
    d = np.r_[0.0, d]; b = np.r_[b[0], b]
    np.savetxt(workdir / 'boron.dat', np.c_[d, b], fmt='%.5e')
    shape = b / np.trapezoid(b, d * 1e-4)
    np.savetxt(workdir / 'i311.dat', np.c_[d, np.maximum(dose * shape, 1.0)], fmt='%.5e')
    lines = [common.column(init='phosphorus conc=1e14', surface=0.002, depth=20.0, bulk=1.0,
                           extra_lines=['line y loc=0.8 spac=0.004', 'line y loc=3.0 spac=0.05']),
             common.model_cards('calibrated'),
             *(interstitial_cards() if calibrated_I else []),
             *([f'boron silicon cl.ac={cl_ac:g} cl.fac={cl_fac:g}'] if cluster else []),
             'method two.dim',
             'profile boron infile=boron.dat', 'structure outfile=t0.str',
             'profile i311 infile=i311.dat',
             f'diffuse time={minutes} temp={T} nitrogen', 'structure outfile=t1.str']
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--out', type=Path, default=HERE / 'out_suprem'); a = p.parse_args()
    ref = json.loads((HERE / 'reference.json').read_text())
    variants = {'calibrated (I + clustering)': dict(), 'no clustering': dict(cluster=False),
                'SUPREM default interstitials': dict(calibrated_I=False)}
    jobs = {k: (deck(ref, a.out / f'v{i}', **kw), a.out / f'v{i}') for i, (k, kw) in enumerate(variants.items())}
    res = common.run_all(jobs)
    od = np.array(ref['depth_um']); U = np.array(ref['annealed']); w = (od > 0.03) & (U > 5e16)
    cd = np.array(ref['carrier']['depth_um']); cc = np.array(ref['carrier']['conc']); wc = cd < 0.36
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 5.5))
    ax.semilogy(od, ref['asimplanted'], 'k-', lw=.8, label='as-implanted (SIMS)'); ax.semilogy(od, U, 'k--', lw=.8, label='800 C 35 min (SIMS)')
    ax.semilogy(cd, cc, 'ko', ms=4, label='carriers (SRP)')
    out = {}
    for i, (k, (rc, _)) in enumerate(res.items()):
        f = jobs[k][1] / 't1.str'
        if not f.exists():
            print(f'{k}: FAILED rc {rc}'); continue
        x, Bt = common.profile(f, 'Boron', depth=0.8); _, Ba = common.profile(f, 'BoronActive', depth=0.8)
        es = float(np.sqrt(np.mean((np.log10(np.interp(od[w], x, Bt)) - np.log10(U[w])) ** 2)))
        ec = float(np.sqrt(np.mean((np.log10(np.interp(cd[wc], x, np.maximum(Ba, 1))) - np.log10(cc[wc])) ** 2)))
        d17 = float(np.interp(-17, -np.log10(np.maximum(Bt, 1)), x))
        out[k] = dict(sims_rms=round(es, 3), carriers_rms=round(ec, 3), d17_um=round(d17, 3), active_peak=float('%.3g' % Ba[x < 0.2].max()))
        print(f'{k:32}: 1e17 depth {d17:.3f} um (SIMS 0.433, as-implanted 0.335), SIMS {es:.2f} dec, active peak {Ba[x < 0.2].max():.2e} (SRP ~2.7e18), carriers {ec:.2f} dec')
        ax.semilogy(x, Bt, '-', color=f'C{i}', label=f'SUPREM {k}: total'); ax.semilogy(x, Ba, ':', color=f'C{i}', label=f'SUPREM {k}: active')
    ax.set_xlim(0, 0.7); ax.set_ylim(1e16, 1e20); ax.legend(fontsize=7); ax.set_xlabel('depth (um)')
    ax.set_title('Stolk 1997 Fig. 1 in SUPREM-IV: TED model, parameters calibrated elsewhere', fontsize=9)
    fig.tight_layout(); fig.savefig(a.out / 'stolk_fig1_suprem.png', dpi=100)
    (a.out / 'result.json').write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
