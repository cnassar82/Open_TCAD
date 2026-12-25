"""dev.py VARIANT ROOT OUT: the finished v0.45 100 nm devices with the Atlas device physics added step by step (Genius only)"""
import sys,re,shutil,subprocess,time; from pathlib import Path; from concurrent.futures import ThreadPoolExecutor
v,root,out=sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3])
STEPS={'base':0,'eps':1,'band':2,'stat':3,'mob':4}; n=STEPS.get(v.split('-')[0],4)
EPS=v.split('-')[1] if '-' in v else '7.5'
BAND='PMI Region=region_0 Type=Band real<EG300>=1.08 real<NC300>=2.8e19 real<NV300>=1.04e19 real<V0.BGN>=0 real<AUGN>=0 real<AUGP>=0\nPMI Region=region_0 Type=Basic real<PERMITTI>=11.8\n'
def deck(s,p):
    if n>=1: s=s.replace('real<PERMITTI>=6.5',f'real<PERMITTI>={EPS}')
    if n>=2: s=s.replace('PMI Region=region_0 Type=Mobility',BAND+'PMI Region=region_0 Type=Mobility'); s=s.replace('WorkFunction=5.29','WorkFunction=5.25')
    if n>=3: s=s.replace('MODEL Region=region_0 Fermi=true','MODEL Region=region_0 Fermi=false')
    if n>=4: s=s.replace('Model=IALM','Model=Lombardi')
    return re.sub(r'^EXPORT.*\n','',s,flags=re.M)
jobs=[]
for f in sorted(root.rglob('device.inp')):
    if f.parent.parent.name not in('transfer','output'): continue
    s=f.read_text(); p='WorkFunction=5.29' in s; d=out/f"{'pmos' if p else 'nmos'}-{f.parent.parent.name}"; d.mkdir(parents=True)
    (d/'device.inp').write_text(deck(s,p)); shutil.copy(f.parent/'device.tif',d); jobs.append(d)
def run(d):
    t=time.time()
    with open(d/'run.log','w') as l: r=subprocess.run(['/opt/open-tcad/lib/genius/bin/genius.LINUX','-i','device.inp'],cwd=d,stdout=l,stderr=subprocess.STDOUT,timeout=3000)
    print(d.name,'exit',r.returncode,round(time.time()-t),'s',flush=True); [x.unlink() for x in d.glob('*.tif')]; [x.unlink() for x in d.glob('*.sol')]
print(len(jobs),'runs'); 
with ThreadPoolExecutor(4) as p: list(p.map(run,jobs))
