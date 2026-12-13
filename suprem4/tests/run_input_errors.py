#!/usr/bin/env python3
"""A deck run in batch stops at the first command SUPREM-IV rejects.

Before 2026-12-12 SUPREM printed "errors detected on command input", skipped the card and went
on, exiting 0: an inline "# comment" on an implant line removed a p-well implant from a run that
otherwise completed. Now, when the input is not a terminal:
- a rejected card (unknown parameter, bad value) stops the run with exit 1 and quotes the card;
- an unknown command name (passed to the shell, "command not found") stops it the same way;
- a clean deck still runs to the end with exit 0.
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
GRID = '''line x loc=0 spac=0.5 tag=left
line x loc=1 spac=0.5 tag=right
line y loc=0 spac=0.01 tag=top
line y loc=1 spac=0.1 tag=bottom
region silicon xlo=left xhi=right ylo=top yhi=bottom
boundary exposed xlo=left xhi=right ylo=top yhi=top
initialize boron conc=1e15
'''
TAIL = 'implant phosphorus dose=1e13 energy=50\nstructure outfile=out.str\nquit\n'


def run(name, card):
    work = Path(tempfile.mkdtemp(prefix=f'suprem4_input_{name}_'))
    r = subprocess.run([str(binary)], input=GRID + card + '\n' + TAIL, text=True, cwd=work, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
    (work / 'suprem4.log').write_text(r.stdout)
    return r.returncode, r.stdout, (work / 'out.str').is_file(), work


code, log, wrote, work = run('clean', 'implant boron dose=2e13 energy=35')
assert code == 0 and wrote, f'clean deck: exit {code}, structure written {wrote}: {work}'

code, log, wrote, work = run('comment', 'implant boron dose=2e13 energy=35   # p-well')
assert code == 1 and not wrote, f'inline comment: exit {code}, structure written {wrote}: {work}'
assert 'suprem4: stopped: this implant command was rejected' in log and '# p-well' in log, work

code, log, wrote, work = run('typo', 'implnt boron dose=2e13 energy=35')
assert code == 1 and not wrote, f'misspelt command: exit {code}, structure written {wrote}: {work}'
assert 'suprem4: stopped: "implnt" is not a SUPREM-IV command' in log, work

print('PASS: a rejected card or unknown command stops a batch run (exit 1, card quoted); '
      'a clean deck exits 0')
