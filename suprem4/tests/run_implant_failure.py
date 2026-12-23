#!/usr/bin/env python3
"""An implant without range data (boron at 9000 keV, above the range table).

A batch run stops there with exit code 1 (it went on without the implant). An interactive session
goes on, and the failed implant must leave geometry and dopant values as they were."""
import argparse
import os
import pty
from pathlib import Path
import subprocess
import tempfile

from suprem_env import suprem_env

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--binary',type=Path,required=True)
a=p.parse_args(); binary=a.binary.absolute()
work=Path(tempfile.mkdtemp(prefix='suprem4_implant_failure_'))
text='''option quiet
line x loc=0 spac=0.25 tag=left
line x loc=1 spac=0.25 tag=right
line y loc=0 spac=0.05 tag=top
line y loc=1 spac=0.2 tag=bottom
region silicon xlo=left xhi=right ylo=top yhi=bottom
initialize boron conc=1e15 orient=100
structure outfile=before.str
implant boron dose=1e13 energy=9000 pearson
structure outfile=after.str
quit
'''
env=suprem_env(binary)
r=subprocess.run([str(binary)],input=text,text=True,cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
(work/'suprem4.log').write_text(r.stdout)
assert 'ERROR: implant aborted' in r.stdout, r.stdout
assert r.returncode==1 and 'this implant command failed' in r.stdout and not (work/'after.str').exists(),r.stdout
print('PASS: a failed implant stops a batch run')
# etch physical never worked (a panic, or half the mesh gone with the surface unmoved): it refuses
r=subprocess.run([str(binary)],input=text.replace('implant boron dose=1e13 energy=9000 pearson','etch physical r.silicon=0.05 time=4'),
 text=True,cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
assert r.returncode==1 and 'etch physical does not work' in r.stdout and not (work/'after.str').exists(),r.stdout
print('PASS: etch physical refuses')
# the same deck typed at a terminal
master,slave=pty.openpty()
os.write(master,text.encode())
r=subprocess.run([str(binary)],stdin=slave,cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
os.close(master);os.close(slave);r.stdout=r.stdout.decode()
(work/'interactive.log').write_text(r.stdout)
assert 'ERROR: implant aborted' in r.stdout, r.stdout
assert 'panic' not in r.stdout.lower(),r.stdout
# imp_select may add an active species; compare the geometry and original B value.
def read(name):
 coords={};values={};species=[];tri=[]
 for l in (work/name).read_text().splitlines():
  s=l.split()
  if not s:continue
  if s[0]=='c':coords[s[1]]=s[2:]
  elif s[0]=='t':tri.append(s[1:])
  elif s[0]=='s':species=list(map(int,s[2:]))
  elif s[0]=='n':values[tuple(s[1:3])]=float(s[3+species.index(5)])
 return coords,tri,values
assert read('before.str')==read('after.str'),f'failed implant changed mesh or boron: {work}'
print(f'PASS: failed implant preserves coordinates, connectivity and boron; {work}')
