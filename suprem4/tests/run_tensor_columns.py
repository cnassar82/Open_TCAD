#!/usr/bin/env python3
"""A coarse tensor silicon grid survives a bipolar-style window sequence.

Silicon on 2 um columns (a mask-grid deck: rows of 20 nm, columns of 2 um) keeps exactly
those columns, with right triangles only, away from mask edges, through the steps that broke
it on 2026-12-10 (NPN deck, rit_npn1991):

- an etch that leaves a 14 nm oxide film in a window (the n-well etch) and an oxidation: the
  film's top vertices were offset from the silicon vertices, the conforming pass split the
  interface thousands of times and each split fanned ~1 um into the silicon (fixed: the
  update aligns thin films to the interface, align_films);
- a window cleared through a field oxide, a predeposition, a wet oxidation, a 13 A etch and
  a further oxidation: fresh oxide on the bare window has 0.2 um cells, and the update sized
  the interface by the finer side, splitting every 2 um silicon edge (fixed: a semiconductor
  sizes its own interfaces);
- a deposited oxide: the film mesher put extra column feet into long surface edges every
  3 layer steps (fixed: never into a semiconductor surface).

A new vertex on a 2 um interface edge makes a fan of obtuse triangles (120-170 deg).
`method keep.grid` keeps the line grid (the automatic regrids would replace it with an isotropic mesh).
"""
import argparse
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--binary', type=Path, required=True)
p.add_argument('--keep', type=Path, help='run in this (new) directory and keep it')
a = p.parse_args()
binary = a.binary.resolve()
data = binary.parent.parent / 'data'
env = os.environ.copy()
for key, name in [('KEYFILE', 'suprem.uk'), ('SUP4KEYFILE', 'suprem.uk'), ('SUP4MODELRC', 'modelrc'),
                  ('IMPFILE', 'sup4gs.imp'), ('DAMFILE', 'sup4gs.dam')]:
    env[key] = str(data / name)

WIDTH, COLUMN = 24.0, 2.0
DECK = f'''option quiet
method fermi viscous max.points=20000 keep.grid
line x loc=0 spac={COLUMN} tag=left
line x loc={WIDTH} spac={COLUMN} tag=right
line y loc=0 spac=0.02 tag=top
line y loc=0.6 spac=0.05
line y loc=3 spac=0.5 tag=bottom
region silicon xlo=left xhi=right ylo=top yhi=bottom
boundary exposed xlo=left xhi=right ylo=top yhi=top
boundary backside xlo=left xhi=right ylo=bottom yhi=bottom
initialize boron conc=1e15 orient=111
deposit oxide thick=0.414 divisions=4
structure outfile=s0.str
deposit photoresist thick=1.5 divisions=4
etch photoresist left p1.x=16
etch oxide dry thick=0.4
implant phosphorus dose=8e12 energy=110
etch photoresist all
structure outfile=s1.str
diffuse time=60 temp=1150 dryo2
structure outfile=s2.str
deposit photoresist thick=1.5 divisions=4
etch photoresist left p1.x=8
etch oxide dry thick=0.85
etch photoresist all
diffuse time=10 temp=950 boron gas.conc=2.5e20
diffuse time=25 temp=750 weto2
etch oxide dry thick=0.013
structure outfile=s3.str
diffuse time=30 temp=1100 weto2
structure outfile=s4.str
quit
'''
# silicon away from the mask edges (x = 8, 16) and the sides
BANDS = [(0.0, 6.0), (10.0, 14.0), (18.0, 22.0)]
SILICON = 3
# An oxidation moves the interface along its normal, which tilts near a mask edge: a surface
# vertex then drifts by a few A from its column and its triangle opens to 91-95 deg.  A fan
# (a new interface vertex on a 2 um edge) puts vertices 0.1-1 um off the columns and opens
# triangles to 120-170 deg.
COLUMN_TOL = 0.005   # um
MAX_ANGLE = 100.0    # deg


def max_angle(p):
    out = 0.0
    for i in range(3):
        u, v, w = p[i], p[(i + 1) % 3], p[(i + 2) % 3]
        e1, e2 = (v[0] - u[0], v[1] - u[1]), (w[0] - u[0], w[1] - u[1])
        c = (e1[0] * e2[0] + e1[1] * e2[1]) / (math.hypot(*e1) * math.hypot(*e2))
        out = max(out, math.degrees(math.acos(max(-1.0, min(1.0, c)))))
    return out


def silicon_triangles(path):
    """Corner coordinates of the silicon triangles (`t id region c1 c2 c3 ...` names `c` ids)."""
    coords, region_mat, tris = {}, {}, []
    for line in path.read_text().splitlines():
        w = line.split()
        if not w:
            continue
        if w[0] == 'c':
            coords[int(w[1])] = (float(w[2]), float(w[3]))
        elif w[0] == 'r':
            region_mat[int(w[1])] = int(w[2])
        elif w[0] == 't':
            tris.append((int(w[2]), [int(x) for x in w[3:6]]))
    return [[coords[c] for c in cs] for reg, cs in tris if region_mat.get(reg) == SILICON]


def check(path):
    si = silicon_triangles(path)
    top = min(y for q in si for _, y in q)
    bad = []
    for lo, hi in BANDS:
        sel = si
        sel = [q for q in sel if lo <= sum(x for x, _ in q) / 3 <= hi and sum(y for _, y in q) / 3 < top + 1.0]
        assert sel, f'{path.name}: no silicon in x {lo}-{hi}'
        off = sorted({round(x, 4) for q in sel for x, _ in q if abs(x - COLUMN * round(x / COLUMN)) > COLUMN_TOL})
        obtuse = sum(max_angle(q) > MAX_ANGLE for q in sel)
        if off or obtuse:
            bad.append(f'x {lo:g}-{hi:g}: {len(off)} off-column x positions {off[:6]}, '
                       f'{obtuse}/{len(sel)} triangles above {MAX_ANGLE:g} deg')
    return bad


work = a.keep.resolve() if a.keep else Path(tempfile.mkdtemp(prefix='suprem4_tensor_columns_'))
work.mkdir(parents=True, exist_ok=True)
(work / 'deck.in').write_text(DECK)
r = subprocess.run([str(binary)], input=DECK, text=True, cwd=work, env=env,
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1800)
(work / 'suprem4.log').write_text(r.stdout)
assert r.returncode == 0, f'suprem4 exit {r.returncode}: {work}'
failed = False
for stage in ('s0', 's1', 's2', 's3', 's4'):
    bad = check(work / f'{stage}.str')
    for b in bad:
        print(f'  FAIL  {stage}: {b}')
    failed |= bool(bad)
    if not bad:
        print(f'  ok    {stage}: silicon keeps its {COLUMN:g} um columns (within {COLUMN_TOL * 1e4:g} A), no angle above {MAX_ANGLE:g} deg')
assert not failed, f'tensor silicon columns broken: {work}'
print('PASS tensor columns: thin film over a window, field-oxide window edge, 13 A etch')
