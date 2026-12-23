#!/usr/bin/env python3
"""Two old commands that crashed or read unset memory until 2026-12-22:

- `implant ... damage` has point-defect tables for boron, phosphorus, arsenic and antimony; any other ion (BF2) indexed
  the tables with an unset number. It must stop with an error now, and still work for phosphorus.
- `structure pisces= backside.y=` etches the wafer back to a line and writes a Pisces mesh. It crashed: it wrote into and
  freed string constants, and the position reached it garbled.
"""
import argparse
from pathlib import Path
import subprocess
import tempfile

from suprem_env import suprem_env

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--binary', type=Path, required=True)
binary = p.parse_args().binary.resolve()
HEAD = '''line x loc=0 spac=0.5 tag=left
line x loc=1 spac=0.5 tag=right
line y loc=0 spac=0.02 tag=top
line y loc=1 spac=0.05 tag=bottom
region silicon xlo=left xhi=right ylo=top yhi=bottom
initialize boron conc=1e15
'''


def run(folder, cards):
    result = subprocess.run([str(binary)], input=HEAD + cards + 'quit\n', cwd=folder, env=suprem_env(binary),
                            text=True, capture_output=True, timeout=60)
    return result.returncode, result.stdout + result.stderr


with tempfile.TemporaryDirectory(prefix='suprem_damage_pisces_') as tmp:
    code, log = run(tmp, 'implant bf2 dose=1e14 energy=50 damage\n')
    assert 'the damage parameter has data for boron, phosphorus, arsenic' in log, log[-2000:]
    code, log = run(tmp, 'implant phosphorus dose=1e14 energy=50 damage\nstructure pisces=out.pis backside.y=0.5\n'
                         'structure outfile=after.str\n')
    assert code == 0 and 'ERROR' not in log, (code, log[-2000:])
    mesh = (Path(tmp) / 'out.pis').read_text().split()
    assert len(mesh) > 500, 'the Pisces mesh is empty'

    def deepest(name):
        return max(float(line.split()[3]) for line in (Path(tmp) / name).read_text().splitlines() if line.startswith('c '))
    assert abs(deepest('etch.str') - 0.5) < 1e-3, deepest('etch.str')       # what was exported ends at the backside line
    assert abs(deepest('after.str') - 1.0) < 1e-3, deepest('after.str')     # the structure itself is restored
print('PASS damage= refuses ions without data; the Pisces export with backside.y works')
