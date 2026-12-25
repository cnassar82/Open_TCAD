#!/usr/bin/env python3
"""An implant keeps its dose, and its share in every layer, whatever the grid.

SUPREM gives every node the average of the as-implanted profile over the node's volume. Taking the
profile's value at the node, as before, kept 0.44 of 40 keV As with X lines 0.25 um apart and put
seven times too much BF2 below a 20 nm oxide.

* bare silicon, a screen oxide, tilted and rotated beams, a resist edge, a gate stack: the doses in
  silicon, oxide and poly on the default grid (X lines 0.25 and 0.05 um apart, automatic regrid) are
  those of a fine kept grid, and add up to the implanted dose;
* on the fine grid the junction is where the analytic profile puts it;
* elements taller than two straggles give a warning, fine ones do not, nor does the suggested regrid;
* dechannel=false keeps the channeled ions of a dual Pearson implant behind a screen oxide: same dose, a deeper
  tail; it changes nothing in bare silicon;
* one.dim: the same, also with a tilted beam (it lost 1 - cos of the tilt) and through an oxide
  (a 1D deposit crashed in the 2D geometry core).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from math import erf, sqrt
from pathlib import Path
import subprocess
import shutil
import tempfile

from inventory_audit import inventories
from suprem_env import suprem_env

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--binary', type=Path, required=True)
p.add_argument('--jobs', type=int, default=2)
a = p.parse_args()
binary = a.binary.absolute()
env = suprem_env(binary)
env['OPENBLAS_NUM_THREADS'] = '1'
work = Path(tempfile.mkdtemp(prefix='suprem4_implant_dose_'))
SPECIES = {'boron': 5, 'bf2': 5, 'arsenic': 2, 'phosphorus': 3}
OX, SI, POLY = 1, 3, 4


def run(name, deck):
    d = work / name
    d.mkdir()
    (d / 'deck.in').write_text(deck)
    r = subprocess.run([str(binary)], input=deck, cwd=d, env=env, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=100)
    (d / 'log').write_text(r.stdout)
    assert r.returncode == 0 and (d / 'o.str').exists(), f'{name}: exit code {r.returncode}\n{r.stdout[-800:]}'
    return d


def deck(implant, dx, films='', keep='', dy='0.002', regrid=''):
    return f'''line x loc=0 spac={dx} tag=l
line x loc=1 spac={dx} tag=r
line y loc=0 spac={dy} tag=t
line y loc=0.3 spac={0.005 if keep else 0.02}
line y loc=0.8 spac=0.05 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
boundary exposed xlo=l xhi=r ylo=t yhi=t
boundary backside xlo=l xhi=r ylo=b yhi=b
{keep}initialize antimony conc=1e10
{films}{regrid}implant {implant}
structure outfile=o.str
quit
'''


def doses(d, species, dose):
    """share of the dose in silicon, oxide and poly (1 um wide wafer)"""
    v = inventories(d / 'o.str', [SPECIES[species]], box=True)
    return [v.get((m, SPECIES[species]), 0.0) * 1e-4 / dose for m in (SI, OX, POLY)]


SCREEN = 'deposit oxide thick=0.02 divis=8\n'
GATE = ('deposit oxide thick=0.01 divis=4\ndeposit poly thick=0.2 divis=10\n'
        'etch poly left p1.x=0.35\netch poly right p1.x=0.65\n')
MASK = 'deposit photoresist thick=0.8 divis=10\netch photoresist left p1.x=0.5\n'
CASES = {   # name: (implant, films, share of the dose that must be found, tolerance of each layer's share)
    'bare_as40': ('arsenic dose=1e14 energy=40 pearson', '', 1.0, .003),
    'bare_b10': ('boron dose=1e14 energy=10 pearson', '', 1.0, .003),
    'gauss': ('phosphorus dose=1e14 energy=50 gauss', '', 1.0, .003),
    'screen_bf2': ('bf2 dose=1e14 energy=10 pearson', SCREEN, 1.0, .003),
    'screen_as40': ('arsenic dose=1e14 energy=40 pearson', SCREEN, 1.0, .003),
    'dual_7': ('boron dose=1e13 energy=35 dualpearson angle=7 rotation=30', SCREEN, 1.0, .003),
    'tilt_45': ('boron dose=1e14 energy=20 pearson angle=45', '', 1.0, .003),
    'rotated': ('arsenic dose=1e14 energy=40 pearson angle=30 mult.rot=4', '', 1.0, .003),
    'mask': ('boron dose=1e14 energy=30 pearson', MASK, 0.5, .005),
    'gate_7': ('arsenic dose=1e14 energy=30 pearson angle=7', GATE, None, .01),
}
DUAL = 'boron dose=1e14 energy=45 dualpearson angle=7 rotation=45'
GRIDS = {'fine': dict(dx=0.0125, keep='method keep.grid\n'), 'wide': dict(dx=0.25), 'mid': dict(dx=0.05)}
jobs = {(c, g): deck(CASES[c][0], films=CASES[c][1], **k) for c in CASES for g, k in GRIDS.items()}
jobs['bare_as40', 'regrid'] = deck(CASES['bare_as40'][0], 0.25, regrid='regrid\n')
for name, films in (('bare', ''), ('oxide', 'deposit oxide thick=0.043 divis=8\n')):
    for g, extra in (('on', ''), ('off', ' dechannel=false')):
        jobs[f'dechannel_{name}', g] = deck(DUAL + extra, films=films, **GRIDS['fine'])
with ThreadPoolExecutor(a.jobs) as pool:
    done = dict(zip(jobs, pool.map(lambda k: run('_'.join(k), jobs[k]), jobs)))

for c, (implant, _, total, tol) in CASES.items():
    species, dose = implant.split()[0], float(implant.split('dose=')[1].split()[0])
    share = {g: doses(done[c, g], species, dose) for g in GRIDS}
    if total:
        for g in GRIDS:
            assert abs(sum(share[g]) - total) < tol, (c, g, share[g])
    for g in ('wide', 'mid'):
        assert all(abs(x - y) < tol for x, y in zip(share[g], share['fine'])), (c, g, share)
    print(f'PASS {c}: ' + ', '.join(f'{n} {x:.3f}' for n, x in zip(('silicon', 'oxide', 'poly'), share['wide']) if x))

# the silicon share below the oxide moved by 0.23 (as40) and 0.45 (bf2) of the dose with the nodes' values
warned = {k: 'the silicon elements are about' in (d / 'log').read_text() for k, d in done.items()}
for c in ('bare_as40', 'bare_b10', 'screen_bf2', 'screen_as40'):
    assert warned[c, 'wide'] and not warned[c, 'fine'], c
assert not warned['bare_as40', 'regrid']
print('PASS a mesh too coarse for the profile gives a warning')
# the total dose is checked against the wafer width, photoresist included
assert not any('implant retained' in (d / 'log').read_text() for d in done.values())
print('PASS no false dose warning')


def depth(d, species, level):
    """depth (nm) where the profile falls through level, between the nodes at x = 0.5"""
    xy, value, stream = {}, {}, []
    for line in (d / 'o.str').read_text().splitlines():
        w = line.split()
        if line[:2] == 'c ':
            xy[int(w[1])] = float(w[2]), float(w[3])
        elif line[:2] == 's ':
            stream = list(map(int, w[2:]))
        elif line[:2] == 'n ' and int(w[2]) == SI:
            value[int(w[1]) + 1] = float(w[3 + stream.index(SPECIES[species])])
    row = sorted((xy[i][1], v) for i, v in value.items() if abs(xy[i][0] - 0.5) < 1e-6)
    k = max(i for i, (_, v) in enumerate(row) if v > level)
    (y0, v0), (y1, v1) = row[k], row[k + 1]
    return 1e3 * (y0 + (y1 - y0) * (v0 - level) / (v0 - v1))


# range=0.05 std.dev=0.015 as a Gaussian: 1e17 at rp + sig sqrt(2 ln(peak / 1e17))
from math import log   # noqa: E402
d = run('analytic', deck('arsenic dose=1e14 energy=40 gauss range=0.05 std.dev=0.015', **GRIDS['fine']))
peak = 1e14 / (0.015e-4 * sqrt(3.14159265 / 2) * (1 + erf(0.05 / 0.015 / sqrt(2))))
want = 50 + 15 * sqrt(2 * log(peak / 1e17))
got = depth(d, 'arsenic', 1e17)
assert abs(got - want) < 1.0, (got, want)
print(f'PASS profile: 1e17 at {got:.1f} nm, analytic {want:.1f} nm')

tail = {(n, g): depth(done[f'dechannel_{n}', g], 'boron', 1e17) for n in ('bare', 'oxide') for g in ('on', 'off')}
for n in ('bare', 'oxide'):
    si = [doses(done[f'dechannel_{n}', g], 'boron', 1e14)[0] for g in ('on', 'off')]
    assert abs(si[0] - si[1]) < 0.01, (n, si)
assert abs(tail['bare', 'on'] - tail['bare', 'off']) < 0.1 and tail['oxide', 'off'] > tail['oxide', 'on'] + 30, tail
print('PASS dechannel=false: 1e17 behind 43 nm of oxide at {:.0f} nm instead of {:.0f} nm'.format(
    tail['oxide', 'off'], tail['oxide', 'on']))


def one_dim(implant, spacing, oxide=''):
    return f'''mode one.dim
line x loc=0 spac={spacing} tag=t
line x loc=0.4 spac={4 * spacing}
line x loc=1.5 spac=0.1 tag=b
region silicon xlo=t xhi=b
boundary exposed xlo=t xhi=t
boundary backside xlo=b xhi=b
initialize antimony conc=1e10
{oxide}implant {implant}
structure outfile=o.str
quit
'''


def dose_1d(d, species):
    x, region, value, segments, stream = {}, {}, {}, [], []
    for line in (d / 'o.str').read_text().splitlines():
        w = line.split()
        if line[:2] == 'c ':
            x[int(w[1])] = float(w[2])
        elif line[:2] == 'r ':
            region[int(w[1])] = int(w[2])
        elif line[:2] == 's ':
            stream = list(map(int, w[2:]))
        elif line[:2] == 'n ':
            value[int(w[1]) + 1, int(w[2])] = float(w[3 + stream.index(SPECIES[species])])
        elif line[:2] == 't ':
            segments.append((region[int(w[2])], int(w[3]), int(w[4])))
    total = {}
    for m, i, j in segments:
        total[m] = total.get(m, 0) + abs(x[i] - x[j]) / 2 * (value[i, m] + value[j, m]) * 1e-4
    return total


share = {}
for spacing in (0.001, 0.04):
    for name, implant, oxide in (('bare', 'arsenic dose=1e14 energy=40 pearson', ''),
                                 ('tilted', 'boron dose=1e14 energy=20 pearson angle=30', ''),
                                 ('oxide', 'bf2 dose=1e14 energy=10 pearson', SCREEN)):
        v = dose_1d(run(f'1d_{name}_{spacing}', one_dim(implant, spacing, oxide)), implant.split()[0])
        assert abs(sum(v.values()) / 1e14 - 1) < .003, (name, spacing, v)
        share.setdefault(name, []).append(v[SI] / 1e14)
assert all(abs(x - y) < .003 for x, y in share.values()), share
shutil.rmtree(work)   # kept only when a check fails
print('PASS one.dim')
