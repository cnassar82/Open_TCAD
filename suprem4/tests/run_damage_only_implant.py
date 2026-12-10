#!/usr/bin/env python3
"""A damage-only implant (fluorine) as the first implant of a run must give a finite
damage profile that amorphizes silicon.

Regression (2026-12-09): the damage path never set imp_model, which only the dopant
implant path sets, so a fluorine pre-amorphization before any dopant implant read an
unset model: NaN damage, 0 amorphous nodes, and no SPER activation after it.
"""
import argparse
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--binary', type=Path, required=True)
a = p.parse_args()
binary = a.binary.resolve()
data = binary.parent.parent / 'data'
work = Path(tempfile.mkdtemp(prefix='suprem4_damage_only_'))
text = '''
line x loc=0 spac=0.5 tag=left
line x loc=1 spac=0.5 tag=right
line y loc=0 spac=0.005 tag=top
line y loc=0.4 spac=0.01
line y loc=1 spac=0.1 tag=bottom
region silicon xlo=left xhi=right ylo=top yhi=bottom
initialize boron conc=2e15
implant fluorine dose=3e15 energy=70
select z=damage
print.1d x.val=0.5
quit
'''
env = os.environ.copy()
for key, name in [('KEYFILE', 'suprem.uk'), ('SUP4KEYFILE', 'suprem.uk'), ('SUP4MODELRC', 'modelrc'),
                  ('IMPFILE', 'sup4gs.imp'), ('DAMFILE', 'sup4gs.dam')]:
    env[key] = str(data / name)
env['SUPREM4_GEOMETRY_CORE'] = '1'   # as tools/launch_suprem4.sh; the core-off path crashes in find_surf (separate bug)
for key in ():
    env[key] = str(data / name)
r = subprocess.run([str(binary)], input=text, text=True, cwd=work, env=env,
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
(work / 'suprem4.log').write_text(r.stdout)
m = re.search(r'Implant damage: .*; (\d+) silicon nodes amorphous', r.stdout)
assert m, f'no damage summary: {work}'
rows = [(float(d), float(v)) for d, v in re.findall(r'^\s*(-?[\d.]+)\t(\S+)\s*\tsilicon', r.stdout, re.M)]
assert rows, f'no damage profile printed: {work}'
assert all(math.isfinite(v) for _, v in rows), f'non-finite damage: {work}'
peak = max(v for _, v in rows)
assert int(m.group(1)) > 0 and peak > 1e21, f'no amorphization ({m.group(1)} nodes, peak {peak:.3g}): {work}'
print(f'PASS: damage-only fluorine implant amorphizes {m.group(1)} nodes, peak {peak:.3g} cm-3; {work}')
