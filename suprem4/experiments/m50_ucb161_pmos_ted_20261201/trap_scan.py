#!/usr/bin/env python3
"""Phosphorus interface trapping (phosphorus silicon trap.max / trap.ch.0) on the CMOS161 PMOS C-V column, from the
screen oxide on (the baseline's checkpoint).  Profile and analytic gamma vs SRP.
    SUPREM4_BUILD=... python3 trap_scan.py NAME 'trap.max=1e14 trap.ch.0=1e18' [NAME 'cards' ...]
"""
import sys, os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
sys.argv, args = sys.argv[:1], sys.argv[1:]
import run_variants as R
sys.path[:0] = [str(R.ROOT / 'decks/ucbcmos161'), str(R.ROOT / 'suprem_viewer')]
import compare as C
if os.environ.get('SUPREM4_BUILD'): R.BIN = Path(os.environ['SUPREM4_BUILD']) / 'src/suprem4'; R.DATA = R.BIN.parent.parent / 'data'
full = R.Deck('pmos', 'cv').build(); mark = 'structure outfile=screen_oxide.str\n'
before, rest = full[:full.index(mark)], full[full.index(mark) + len(mark):]
settings = [l for l in before.splitlines() if l.startswith(('method ', 'oxide ', 'option ', 'boron ', 'phosphorus ', 'arsenic ', 'interst ', 'vacancy '))]
q = 1.602e-19; eps = 11.7 * 8.854e-14; Cox = 3.9 * 8.854e-14 / 8.1e-7; kT = 0.02585


def gamma(x_um, N):
    x = x_um * 1e-4; N = np.abs(N)
    Q = np.concatenate([[0], np.cumsum(0.5 * (N[1:] + N[:-1]) * np.diff(x))]) * q
    M = np.concatenate([[0], np.cumsum(0.5 * (N[1:] * x[1:] + N[:-1] * x[:-1]) * np.diff(x))]) * q / eps
    phi2 = 2 * kT * np.log(np.interp(0.05e-4, x, N) / 1e10); Qd = lambda p: np.interp(p, M, Q)
    return [round(float((Qd(phi2 + v) - Qd(phi2)) / Cox / (np.sqrt(phi2 + v) - np.sqrt(phi2))), 2) for v in (1., 3.)]


def go(name, cards):
    d = HERE / 'cv' / name; d.mkdir(parents=True, exist_ok=True)
    (d / 'screen_oxide.str').write_bytes((HERE / 'cv/A/screen_oxide.str').read_bytes())
    ted = cards.startswith('TED ')   # 'TED <trap cards>': fit_lim interstitial cards + plus.n=1 on the P Vt implant
    if ted: cards = cards[4:]
    r = rest.replace('implant phosphorus dose=2e+12 energy=30 dualpearson angle=7 rotation=30',
                     'implant phosphorus dose=2e+12 energy=30 dualpearson angle=7 rotation=30 plus.n=1') if ted else rest
    text = '\n'.join(settings + ['structure infile=screen_oxide.str'] + (R.TED_CARDS if ted else []) + ([f'phosphorus silicon {cards}'] if cards.strip() else [])) + '\n' + r
    return R.run(name, text, d)


jobs = list(zip(args[0::2], args[1::2]))
with ThreadPoolExecutor(6) as ex:
    for r in ex.map(lambda j: go(*j), jobs):
        if r['rc'] or not r['silicide']: print('FAILED', r)
D = [0.01, 0.02, 0.05, 0.1, 0.2, 0.3]
print('variant          ' + '  '.join(f'{d:>8}' for d in D) + '   gamma 1V/3V   trapped (cm-2)')
for name, _ in [("A", "")] + jobs:
    s = C.load(HERE / 'cv' / name / 'silicide.str'); P = s.points[:, 0]; xm = float((P.min() + P.max()) / 2)
    si = C.column_top(s, xm, {'Si'}); y, net = C.net_cut(s, xm, si + 1e-4, si + 2.8)
    tr = ''
    if 'PhosphorusTrapped' in s.solution_names:
        k = s.solution_names.index('PhosphorusTrapped'); tr = f"{max(np.nanmax(np.asarray(v, float)) for (i, r), v in s.solutions.items() if i == k):.2e}"
    print(f'{name:16s} ' + '  '.join(f'{np.interp(d, y - si, np.abs(net)):8.2e}' for d in D) + f'   {gamma(y - si, net)}   {tr}')
REF = C.REF['fig8_pmos_channel']; x_ox = C.srp_dip(REF['srp'], 0.05, 0.3); xx, yy = np.array(REF['srp']).T; m = xx > x_ox + 0.005
print(f'{"SRP":16s} ' + '  '.join(f'{np.interp(x_ox + d, xx, yy):8.2e}' for d in D) + f'   {gamma(xx[m] - x_ox, yy[m])}')
print('measured gamma 0.33 / 0.31 (Table 8), 0.40 / 0.34 (transfer curves)')
