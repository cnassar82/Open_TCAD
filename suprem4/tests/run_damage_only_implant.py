#!/usr/bin/env python3
"""A damage-only implant (fluorine) as the first implant of a run must give a finite
damage profile that amorphizes silicon.

Regression (2026-12-09): the damage path never set imp_model, which only the dopant
implant path sets, so a fluorine pre-amorphization before any dopant implant read an
unset model: NaN damage, 0 amorphous nodes, and no SPER activation after it.

The deck gives no `boundary exposed`: the top line is the exposed surface. Regression
(2026-12-11): only the automatic regrid tagged it, so with the regrid off (SUPREM4_AUTO_REGRID=0,
method keep.grid) the structure had no surface and the implant crashed in find_surf (SIGSEGV).
The test runs the deck with the automatic regrid on and off.
"""
import argparse
import math
from pathlib import Path
import re
import subprocess
import tempfile

from suprem_env import suprem_env

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--binary', type=Path, required=True)
a = p.parse_args()
binary = a.binary.resolve()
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
for auto_regrid in ('1', '0'):
    work = Path(tempfile.mkdtemp(prefix=f'suprem4_damage_only_regrid{auto_regrid}_'))
    env = suprem_env(binary)
    env['SUPREM4_AUTO_REGRID'] = auto_regrid
    r = subprocess.run([str(binary)], input=text, text=True, cwd=work, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    (work / 'suprem4.log').write_text(r.stdout)
    assert r.returncode == 0, f'SUPREM exit {r.returncode} (auto regrid {auto_regrid}): {work}'
    m = re.search(r'Implant damage: .*; (\d+) silicon nodes amorphous', r.stdout)
    assert m, f'no damage summary: {work}'
    rows = [(float(d), float(v)) for d, v in re.findall(r'^\s*(-?[\d.]+)\t(\S+)\s*\tsilicon', r.stdout, re.M)]
    assert rows, f'no damage profile printed: {work}'
    assert all(math.isfinite(v) for _, v in rows), f'non-finite damage: {work}'
    peak = max(v for _, v in rows)
    assert int(m.group(1)) > 0 and peak > 1e21, f'no amorphization ({m.group(1)} nodes, peak {peak:.3g}): {work}'
    print(f'PASS: damage-only fluorine implant (auto regrid {auto_regrid}) amorphizes {m.group(1)} nodes, '
          f'peak {peak:.3g} cm-3; {work}')
