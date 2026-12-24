#!/usr/bin/env python3
"""A wet etch never moves the interface between two materials it does not etch across.

The etch front crosses the oxide / nitride interface under a lifted mask edge (a small bird's
beak).  When a corner of the front lay within 1 A of that crossing, the two points merged into the
corner (2026-12-24): the interface moved by up to 1 A, the nitride changed its area and the run
stopped with "polygon etch changed the area of an unetched material", as the 1 um PMOS of
ucbcmos161 did on one processor.  200 depths on one structure; the engine
stopped at several of them then.
"""
import argparse
from pathlib import Path
import subprocess
import tempfile

from suprem_env import suprem_env

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--binary', type=Path, required=True)
a = p.parse_args()
binary = a.binary.resolve()
env = suprem_env(binary)

BEAK = '''option quiet
line x loc=0 spacing=0.05 tag=l
line x loc=1 spacing=0.05 tag=r
line y loc=0 spacing=0.02 tag=t
line y loc=1 spacing=0.2 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
bound exposed xlo=l xhi=r ylo=t yhi=t
bound backside xlo=l xhi=r ylo=b yhi=b
initialize boron conc=1e15
deposit oxide thick=0.025 divisions=2
deposit nitride thick=0.1 divisions=2
etch nitride right p1.x=0.5
method compress
diffuse time=12 temp=1000 weto2
structure outfile=beak.str
quit
'''
SILICON, OXIDE, NITRIDE = 3, 1, 2


def areas(path):
    pts, mat, out = {}, {}, {}
    for line in path.read_text().splitlines():
        w = line.split()
        if not w:
            continue
        if w[0] == 'c':
            pts[int(w[1])] = (float(w[2]), float(w[3]))
        elif w[0] == 'r':
            mat[int(w[1])] = int(w[2])
        elif w[0] == 't':
            (x0, y0), (x1, y1), (x2, y2) = (pts[int(i)] for i in w[3:6])
            k = mat[int(w[2])]
            out[k] = out.get(k, 0.0) + 0.5 * abs((x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0))
    return out


with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)

    def run(name, deck):
        (d / name).write_text(deck)
        return subprocess.run([str(binary), name], cwd=d, env=env, capture_output=True, text=True, timeout=300)

    r = run('beak.in', BEAK)
    assert r.returncode == 0 and (d / 'beak.str').exists(), r.stdout[-1500:] + r.stderr[-1500:]
    before = areas(d / 'beak.str')
    # one run per block of depths: a failed etch stops its run
    depths, bad, worst = [0.012 + 5e-5 * k for k in range(2, 600, 3)], [], 0.0
    for b in range(0, len(depths), 50):
        part = depths[b:b + 50]
        r = run('etch.in', 'option quiet\n' + ''.join(
            f'initialize infile=beak.str\netch oxide isotropic thick={t:.5f}\nstructure outfile=e{i}.str\n'
            for i, t in enumerate(part)) + 'quit\n')
        done = [i for i in range(len(part)) if (d / f'e{i}.str').exists()]
        if len(done) < len(part):
            bad.append((part[len(done)], (r.stdout + r.stderr).strip().splitlines()[-1][:160]))
        for i in done:
            after = areas(d / f'e{i}.str')
            assert after[OXIDE] < before[OXIDE], (part[i], after, before)
            worst = max(worst, *(abs(after[k] - before[k]) for k in (SILICON, NITRIDE)))
            (d / f'e{i}.str').unlink()
    # the structure file keeps 1e-9 um2 or so of rounding; a moved crossing shows as 1e-7 to 3e-6 um2
    print(f'{len(depths)} wet etches: {len(bad)} stopped, unetched area changed by at most {worst:.1e} um2')
    for t, why in bad:
        print(f'  thick={t:.5f}: {why}')
    assert not bad and worst < 1e-8, 'an etch moved the interface of an unetched material'
print('PASS')
