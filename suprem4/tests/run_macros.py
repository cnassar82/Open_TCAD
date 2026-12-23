#!/usr/bin/env python3
"""Shell features of a deck: macros with arguments, a zero grid.oxide, numbered output files.

* `define dep(m,t) ...` and `$dep(nitride,0.03)` give the same structure as the written-out card
  (a macro with arguments crashed SUPREM);
* a call with the wrong number of arguments, or without a closing parenthesis, stops a batch run;
* `method grid.oxide=0` oxidizes to about the default's thickness (its step limit read an
  undeclared float function);
* a structure that cannot be written completely stops the run (it was reported as written);
* `structure count` goes on past file 999 (a 4-byte buffer overflowed).
* `print.1d` works whatever the heap held before (it read past the end of the point list).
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
work = Path(tempfile.mkdtemp(prefix='suprem4_macros_'))
WAFER = '''line x loc=0 spac=0.1 tag=l
line x loc=0.4 spac=0.1 tag=r
line y loc=0 spac=0.05 tag=t
line y loc=0.5 spac=0.1 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
boundary exposed xlo=l xhi=r ylo=t yhi=t
boundary backside xlo=l xhi=r ylo=b yhi=b
initialize boron conc=1e15
'''


def run(name, deck):
    r = subprocess.run([str(binary)], input=deck + f'structure outfile={name}.str\nquit\n', cwd=work, env=env,
                       text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=100)
    return r.returncode, r.stdout


def mesh(name):
    return [line for line in (work / f'{name}.str').read_text().splitlines() if line[:2] in ('c ', 't ', 'n ')]


def oxide_nm(name):   # mean thickness on the 0.4 um wide wafer (material 1)
    points, area = {}, 0.0
    region = {}
    for line in (work / f'{name}.str').read_text().splitlines():
        s = line.split()
        if s and s[0] == 'c':
            points[s[1]] = float(s[2]), float(s[3])
        elif s and s[0] == 'r':
            region[s[1]] = s[2]
        elif s and s[0] == 't' and region.get(s[2]) == '1':
            (ax, ay), (bx, by), (cx, cy) = (points[k] for k in s[3:6])
            area += abs((bx - ax) * (cy - ay) - (cx - ax) * (by - ay)) / 2
    return area / 0.4 * 1000


code, out = run('plain', WAFER + 'deposit oxide thick=0.02 divis=2\ndeposit nitride thick=0.03 divis=2\n')
assert code == 0, out[-800:]
code, out = run('macro', 'define ox 0.02\ndefine dep(m,t) deposit m thick=t divis=2\n' + WAFER
                + 'deposit oxide thick=$ox divis=2\n$dep(nitride,0.03)\n')
assert code == 0 and mesh('macro') == mesh('plain'), (code, out[-800:])
print('PASS a macro with arguments gives the written-out card')

for name, call in (('few', '$dep(nitride)'), ('many', '$dep(nitride,0.03,2)'), ('open', '$dep(nitride,0.03')):
    code, out = run(name, 'define dep(m,t) deposit m thick=t divis=2\n' + WAFER + call + '\n')
    assert code == 1 and 'takes the arguments' in out and not (work / f'{name}.str').exists(), (call, code, out[-800:])
print('PASS a wrong argument list stops the run')

thick = {}
for name, method in (('default', ''), ('zero', 'method grid.oxide=0\n')):
    code, out = run(name, WAFER + method + 'diffuse time=20 temp=1000 weto2\n')
    assert code == 0, out[-800:]
    thick[name] = oxide_nm(name)
assert thick['default'] > 50 and abs(thick['zero'] / thick['default'] - 1) < .05, thick
print('PASS oxide with grid.oxide=0: %.1f nm, default %.1f nm' % (thick['zero'], thick['default']))

if Path('/dev/full').exists():
    code, out = run('full', WAFER + 'structure outfile=/dev/full\n')
    assert code == 1 and 'could not write' in out and not (work / 'full.str').exists(), (code, out[-800:])
    print('PASS a full disk stops the run')

code, out = run('last', WAFER + 'structure outfile=n count clear\n' + 'structure outfile=n count\n' * 1004)
assert code == 0 and (work / 'n999').is_file() and (work / 'n1004').is_file(), (code, out[-800:])
print(f'PASS numbered output files; {work}')

# print.1d asks for the wafer limits; their loop ran to a NULL entry that nothing ever wrote
reference = None
for fill in ('0', '165', '90'):
    r = subprocess.run([str(binary)], input=WAFER + 'select z=boron\nprint.1d x.val=0.2\nquit\n', cwd=work,
                       env={**env, 'MALLOC_PERTURB_': fill}, text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=100)
    assert r.returncode == 0, f'print.1d with heap fill {fill}: exit code {r.returncode}'
    rows = [line for line in r.stdout.splitlines() if line.split()[-1:] == ['silicon']]
    assert len(rows) > 3 and rows == (reference or rows), (fill, rows)
    reference = rows
print(f'PASS print.1d; {work}')
