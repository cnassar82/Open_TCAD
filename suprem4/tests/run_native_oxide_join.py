#!/usr/bin/env python3
"""Seed oxide on bare Si, beside an oxide wedge, and across a one-edge gap."""
import argparse
from collections import defaultdict
import os
from pathlib import Path
import subprocess
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from mesh_audit import audit,intervals,read
from partition_audit import audit_partition
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from str_compare import parse_str
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--binary',type=Path,required=True)
a=p.parse_args();binary=a.binary.resolve();data=binary.parent.parent/'data'
work=Path(tempfile.mkdtemp(prefix='suprem4_native_join_'));env={k:v for k,v in os.environ.items() if k!='SUPREM4_NATIVE_MIN_UM'}
for key,name in [('SUP4KEYFILE','suprem.uk'),('SUP4MODELRC','modelrc')]:env[key]=str(data/name)
NATIVE=.002
coords=[(0,0),(1,0),(2,0),(3,0),(0,1),(1,1),(2,1),(3,1),
        (0,-.05),(.99,-.0005),(2.01,-.0005),(3,-.05)]
for case in ('bare','wedge','gap'):
 folder=work/case;folder.mkdir()
 triangles=[(1,(1,2,6)),(1,(1,6,5)),(1,(2,3,7)),(1,(2,7,6)),
            (1,(3,4,8)),(1,(3,8,7))]
 if case!='bare':triangles.extend([(2,(9,10,1)),(2,(10,2,1))])
 if case=='gap':triangles.extend([(3,(3,11,4)),(3,(11,12,4))])
 points=8 if case=='bare' else 10 if case=='wedge' else 12
 text='v SUPREM-IV.GS B.9305\nD 2 3 3\n'
 for i,(x,y) in enumerate(coords[:points],1):text+=f'c {i} {x:.17g} {y:.17g} 0\n'
 regions={1:3,2:1,3:1}
 for r in sorted({r for r,_ in triangles}):text+=f'r {r} {regions[r]}\n'
 owners=defaultdict(list)
 for i,(_,vs) in enumerate(triangles,1):
  for j in range(3):owners[tuple(sorted((vs[(j+1)%3],vs[(j+2)%3])))].append(i)
 nodes=set()
 for i,(r,vs) in enumerate(triangles,1):
  neighbors=[]
  for j in range(3):
   edge=tuple(sorted((vs[(j+1)%3],vs[(j+2)%3])));adj=owners[edge]
   if len(adj)==2:neighbor=next(t for t in adj if t!=i)
   elif all(coords[v-1][1]==1 for v in edge):neighbor=-1023
   elif all(coords[v-1][0]==0 for v in edge) or all(coords[v-1][0]==3 for v in edge):neighbor=-1024
   else:neighbor=-1022
   neighbors.append(neighbor)
  text+=f't {i} {r} '+ ' '.join(map(str,(*vs,*neighbors)))+'\n'
  nodes.update((v-1,regions[r]) for v in vs)
 text+='s 1 5\n'
 for point,material in sorted(nodes):text+=f'n {point} {material} '+('1e15' if material==3 else '1')+'\n'
 for i in (4,5,6,7):text+=f'n {i} 0 1e5\n'
 text+='M 100 1173\n';(folder/'input.str').write_text(text);audit(folder/'input.str')
 commands='option quiet\nmethod fermi vertical\nstructure infile=input.str\ndiffuse time=1e-9 temp=800 dryo2\nstructure outfile=seed.str\nquit\n'
 r=subprocess.run([str(binary)],input=commands,text=True,cwd=folder,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=30)
 (folder/'suprem4.log').write_text(r.stdout)
 assert r.returncode==0 and 'panic' not in r.stdout.lower() and 'errors detected' not in r.stdout,f'{folder}: {r.stdout}'
 audit(folder/'seed.str');audit_partition(folder/'seed.str');result=parse_str(folder/'seed.str')
 # The native film is NATIVE um thick (SUPREM4_NATIVE_MIN_UM); an oxide already thicker keeps its surface.
 mesh=read(folder/'seed.str')
 for k in range(1,60):
  x=3*k/60;old=0.
  if case!='bare' and x<.99:old=.05+(x/.99)*(.0005-.05)
  if case=='gap' and x>2.01:old=.0005+((x-2.01)/.99)*(.05-.0005)
  spans=intervals(mesh,x,1);want=max(old,NATIVE)
  assert len(spans)==1 and abs(spans[0][1])<1e-6 and abs(-spans[0][0]-want)<2e-5,(case,x,spans,want,folder)
 print(f'PASS native oxide {case}: {len(result["triangles"])} positive triangles',flush=True)
print(f'workdir: {work}')
