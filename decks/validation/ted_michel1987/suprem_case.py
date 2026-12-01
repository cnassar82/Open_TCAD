#!/usr/bin/env python3
"""BLIND test: Michel et al. 1987, 60 keV B 2e14, bare surface, 800 C furnace / 900-1000 C RTA, alone and as
RTA pre-anneal + 800 C 35 min.  Interstitial parameters from a TED result file (ted_joint/fit*.json); nothing is
fitted here.  Observables: depths of 1e17 and 3e16.
    python3 suprem_case.py --params ../ted_joint/fit_lim.json
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; V = HERE.parent
sys.path[:0] = [str(V), str(V / 'ted_joint')]
import common  # noqa: E402
import fit as F  # noqa: E402
REF = json.loads((HERE / 'reference.json').read_text())
DOSE = 2e14


def asimplanted():
    """measured peak + tail; Gaussian rising side (sigma 0.075 um) below the peak; exponential beyond the data"""
    a = REF['asimplanted']; d = np.array(a['depth_um']); c = np.array(a['conc'])
    y = np.arange(0, 1.2001, 0.002)
    front = c[0] * np.exp(-0.5 * ((y - d[0]) / 0.075) ** 2)
    sl = np.polyfit(d[-4:], np.log(c[-4:]), 1)
    tail = np.where(y <= d[-1], np.exp(np.interp(y, d, np.log(c))), np.exp(np.polyval(sl, y)))
    prof = np.where(y < d[0], front, tail)
    return y, prof / np.trapezoid(prof, y * 1e-4) * DOSE


def deck(case, cards, cl_n, wd, bl=''):
    wd.mkdir(parents=True, exist_ok=True)
    y, c = asimplanted()
    np.savetxt(wd / 'boron.dat', np.c_[y, np.maximum(c, 1.0)], fmt='%.5e'); np.savetxt(wd / 'i311.dat', np.c_[y, np.maximum(c, 1.0)], fmt='%.5e')
    lines = [common.column(init='phosphorus conc=5e14', orient=100, surface=0.002, depth=20.0, bulk=1.0,
                           extra_lines=['line y loc=1.0 spac=0.004', 'line y loc=3.0 spac=0.05']),
             common.model_cards('calibrated'), *cards, f'boron silicon cl.ac=5e-9 cl.fac=1.9 cl.n={cl_n:g}{bl}',
             'method two.dim', 'profile boron infile=boron.dat', 'profile i311 infile=i311.dat']
    for k, (T, s) in enumerate(case['anneals']):
        lines.append(f'diffuse time={s / 60:.6g} temp={T} nitrogen{" continue" if k else ""}')
    lines.append('structure outfile=t1.str')
    return '\n'.join(lines) + '\n'


def run(params, out):
    P = json.loads(Path(params).read_text()); cards = F.pcards(P); cl_n = P['cl_n']
    cases = [c for c in REF['crossings_um']['cases'] if c['anneals']]
    bl = f" cl.mmax={P['cl_mmax']:g} cl.sh={P['cl_sh']:.5g}" if P.get('cl_mmax') else ''   # cluster interstitial buffer
    jobs = {c['name']: (deck(c, cards, cl_n, out / c['name'], bl), out / c['name']) for c in cases}
    r = common.run_all(jobs, workers=8); rows = []; e17 = []; e3 = []
    for c in cases:
        f = jobs[c['name']][1] / 't1.str'
        if not f.exists():
            rows.append(dict(name=c['name'], failed=True, rc=r[c['name']][0])); continue
        x, B = common.profile(f, 'Boron', depth=1.0)
        m17 = float(np.interp(-17, -np.log10(np.maximum(B, 1)), x)); m3 = float(np.interp(-np.log10(3e16), -np.log10(np.maximum(B, 1)), x))
        e17.append(m17 - c['d1e17']); e3.append(m3 - c['d3e16'])
        rows.append(dict(name=c['name'], d1e17=round(m17, 3), data1e17=c['d1e17'], d3e16=round(m3, 3), data3e16=c['d3e16']))
        print(f"{c['name']:22s} 1e17 {m17:.3f} ({c['d1e17']:.3f})   3e16 {m3:.3f} ({c['d3e16']:.3f})")
    rms = lambda v: round(float(np.sqrt(np.mean(np.square(v)))) * 1e3, 1)
    summ = dict(rms_nm_1e17=rms(e17), rms_nm_3e16=rms(e3), mean_nm_1e17=round(float(np.mean(e17)) * 1e3, 1), failed=[x['name'] for x in rows if x.get('failed')])
    print(json.dumps(summ))
    return dict(params=str(params), cases=rows, summary=summ)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--params', required=True); p.add_argument('--out', type=Path, default=HERE / 'out')
    a = p.parse_args(); st = Path(a.params).stem
    res = run(a.params, a.out / st)
    (HERE / f'result_{st}.json').write_text(json.dumps(res, indent=1))
