#!/usr/bin/env python3
"""Does TED (the fit_lim calibration) change the UCB CMOS161 PMOS?  Process-only variants of the transistor cut:
  A  baseline (calibrated_2026 set, no TED)                     -- full run (decks/ucbcmos161/run.py)
  D  fit_lim interstitial cards from the Vt implant on, no '+1'  -- point-defect parameters alone (OED at gate ox)
  C  D + plus.n=1 on the boron implants (BF2 LDD, B S/D)         -- TED of the calibrated species
  B  D + plus.n=1 on all post-screen-oxide implants (incl. P Vt) -- + uncalibrated phosphorus store
D, C, B restart from A's screen_oxide checkpoint (wells, LOCOS identical).
    python3 run_variants.py [--only A,D,C,B]
"""
import argparse, json, os, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / 'decks/ucbcmos161'), str(ROOT / 'decks/validation'), str(ROOT / 'decks/validation/ted_joint')]
from build_decks import Deck  # noqa: E402
import fit as F  # noqa: E402
BIN = ROOT / 'suprem4/build/latest/src/suprem4'; DATA = BIN.parent.parent / 'data'
P = json.loads((ROOT / 'decks/validation/ted_joint/fit_lim.json').read_text())
TED_CARDS = ['# TED (decks/validation/ted_joint/fit_lim.json)', *F.pcards(P), 'boron silicon cl.ac=5e-9 cl.fac=1.9 cl.n=0']


def env():
    e = dict(os.environ)
    for k, n in [('SUP4KEYFILE', 'suprem.uk'), ('KEYFILE', 'suprem.uk'), ('SUP4MODELRC', 'modelrc'), ('SUP4IMPDATA', 'sup4gs.imp'), ('IMPFILE', 'sup4gs.imp')]:
        e[k] = str(DATA / n)
    e.setdefault('SUPREM4_GEOMETRY_CORE', '1'); e.setdefault('SUPREM4_MIN_DIFFUSION_TEMP', '700')
    tmp = Path('/dev/shm') / f'm50_{os.getpid()}'; tmp.mkdir(exist_ok=True); e['SUPREM4_CORE_TMP'] = str(tmp)
    return e


def variant_text(full, name):
    mark = 'structure outfile=screen_oxide.str\n'
    before, rest = full[:full.index(mark)], full[full.index(mark) + len(mark):]
    settings = [l for l in before.splitlines() if l.startswith(('method ', 'oxide ', 'option ', 'boron ', 'phosphorus ', 'arsenic ', 'interst ', 'vacancy '))]
    out = []
    for l in rest.splitlines():
        if l.startswith('implant '):
            boron = ' boron ' in f' {l} ' or ' bf2 ' in f' {l} '
            if name == 'B' or (name == 'C' and boron):
                l += ' plus.n=1'
        out.append(l)
    return '\n'.join(settings + ['structure infile=screen_oxide.str'] + TED_CARDS + out) + '\n'


def run(name, text, d):
    d.mkdir(parents=True, exist_ok=True); (d / 'pmos.in').write_text(text); t0 = time.time()
    with open(d / 'suprem4.log', 'w') as log:
        rc = subprocess.run([str(BIN), 'pmos.in'], cwd=d, env=env(), stdout=log, stderr=subprocess.STDOUT).returncode
    errs = [l for l in (d / 'suprem4.log').read_text(errors='replace').splitlines() if l.startswith('ERROR')][:5]
    return dict(variant=name, rc=rc, seconds=round(time.time() - t0), silicide=(d / 'silicide.str').exists(), errors=errs)


def main():
    a = argparse.ArgumentParser(); a.add_argument('--only', default='A,D,C,B'); a.add_argument('--layout', default='transistor'); o = a.parse_args()
    global HERE
    base = HERE; HERE = base if o.layout == 'transistor' else base / o.layout
    full = Deck('pmos', o.layout).build(); res = []
    names = o.only.split(',')
    if 'A' in names:
        res.append(run('A', full, HERE / 'A')); print(res[-1], flush=True)
    import concurrent.futures as cf
    with cf.ThreadPoolExecutor(3) as ex:
        futs = []
        for n in [x for x in names if x != 'A']:
            d = HERE / n; d.mkdir(parents=True, exist_ok=True); (d / 'screen_oxide.str').write_bytes((HERE / 'A' / 'screen_oxide.str').read_bytes())
            futs.append(ex.submit(run, n, variant_text(full, n), d))
        for f in futs:
            res.append(f.result()); print(res[-1], flush=True)
    (HERE / 'results.json').write_text(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
