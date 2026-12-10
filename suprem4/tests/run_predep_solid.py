#!/usr/bin/env python3
"""Solid-source predeposition and oxidation continued from an inert step.

- `diffuse ... boron gas.conc=C` holds the silicon surface at C (Seg = 1 against the gas);
  `boron solid.sol` holds it at boron's solid solubility at the step temperature (9.08e19 cm-3 at
  950 C in modelrc). Before 2026-12-10 solid.sol set the gas concentration to -1.
- The step after a solid-source step deposits no more dopant (the source flag was left set when a
  later oxidation returned early from predep()).
- `diffuse ... dryo2 continue` after a nitrogen step grows oxide: before 2026-12-10 `continue`
  skipped the starting oxide, so nothing grew.
"""
import argparse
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
GRID = '''line x loc=0 spac=1 tag=left
line x loc=1 spac=1 tag=right
line y loc=0 spac=0.002 tag=top
line y loc=0.3 spac=0.01
line y loc=2 spac=0.2 tag=bottom
region silicon xlo=left xhi=right ylo=top yhi=bottom
boundary exposed xlo=left xhi=right ylo=top yhi=top
boundary backside xlo=left xhi=right ylo=bottom yhi=bottom
initialize phosphorus conc=1e15 orient=100
'''
env = os.environ.copy()
for key, name in [('KEYFILE', 'suprem.uk'), ('SUP4KEYFILE', 'suprem.uk'), ('SUP4MODELRC', 'modelrc'),
                  ('IMPFILE', 'sup4gs.imp'), ('DAMFILE', 'sup4gs.dam')]:
    env[key] = str(data / name)


def run(name, body):
    work = Path(tempfile.mkdtemp(prefix=f'suprem4_predep_{name}_'))
    r = subprocess.run([str(binary)], input=GRID + body + 'quit\n', text=True, cwd=work, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
    (work / 'suprem4.log').write_text(r.stdout)
    assert r.returncode == 0, f'{name}: exit {r.returncode}: {work}'
    return r.stdout, work


def surface(out):
    """The first silicon value of a print.1d x.val profile."""
    rows = [(float(d), float(v)) for d, v in re.findall(r'^\s*(-?[\d.]+)\t(\S+)\s*\tsilicon', out, re.M)]
    assert rows, 'no profile printed'
    return min(rows)[1]


def layers(out):
    """Per print.1d layers table: [(material, thickness um, integrated)] (each table after its header)."""
    tables = []
    for block in out.split('layer  material')[1:]:
        rows = re.findall(r'^\s*\d+\s+(\w+)\s+(-?[\d.]+)\s+(\S+)\s*$', block.split('\n', 2)[2], re.M)
        tables.append([(m, float(t), float(q)) for m, t, q in rows])
    return tables


out, work = run('conc', 'diffuse time=10 temp=950 boron gas.conc=2e20\nselect z=boron\nprint.1d x.val=0.5\n')
cs = surface(out)
assert abs(cs / 2e20 - 1) < 0.05, f'gas.conc surface {cs:.3g}, want 2e20: {work}'
out, work = run('ss', 'diffuse time=10 temp=950 boron solid.sol\nselect z=boron\nprint.1d x.val=0.5\n')
ss = surface(out)
assert abs(ss / 9.0832e19 - 1) < 0.05, f'solid.sol surface {ss:.3g}, want 9.08e19: {work}'
# no deposition after the source step: a short dry oxidation keeps the boron dose (oxide + silicon)
out, work = run('after', 'diffuse time=10 temp=950 boron gas.conc=2e20\nselect z=boron\nprint.1d layers x.val=0.5\n'
                         'diffuse time=5 temp=1000 dryo2\nselect z=boron\nprint.1d layers x.val=0.5\n')
doses = [sum(q for _, _, q in table) for table in layers(out)]
assert len(doses) == 2 and doses[0] > 0 and doses[1] < 1.02 * doses[0], \
    f'boron added after the source step {doses}: {work}'
# dry O2 continued from N2 grows oxide
out, work = run('cont', 'diffuse time=10 temp=1000 nitrogen\ndiffuse time=60 temp=1000 dryo2 continue\n'
                        'select z=1\nprint.1d layers x.val=0.5\n')
ox = [t for m, t, _ in layers(out)[-1] if m == 'oxide']
assert ox and max(ox) > 0.02, f'no oxide grown by dryo2 continue after N2 ({ox}): {work}'
print(f'PASS: predeposition surface gas.conc {cs:.3g}, solid.sol {ss:.3g} cm-3 at 950 C; '
      f'boron {doses[0]:.3g} -> {doses[1]:.3g} cm-2 through dry O2; oxide {max(ox) * 1e4:.0f} A from dryo2 continue')
