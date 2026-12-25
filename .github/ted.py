"""ted.py ID: the 100 nm deck with Athena's default models (thesis appendix) and the devices with Atlas' ones.
*t: interstitial traps off; *d: damage factor 0.05. n-*: no ramps around the re-oxidation (the thesis NMOS deck), p-*: with them; *45: extension and S/D from one side at rotation 45"""
import sys,re; from pathlib import Path
v=sys.argv[1]; D=Path('decks/rit_advcmos100'); p=D/'process.in'; s=p.read_text()
def one(a,b):
    global s; assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
ATH='''method full.cpl viscous oxide.rel=1e-2 grid.oxide=0.02 max.points=9000
# Athena's default coefficients (Athena User's Manual, Appendix B)
interst silicon D.0=600 D.E=2.44
interst silicon Cstar.0=5e22 Cstar.E=2.36
interst silicon Kr.0=3.16e-6 Kr.E=2.44
vacancy silicon D.0=0.1 D.E=2.0
vacancy silicon Cstar.0=2e23 Cstar.E=2.0
vacancy silicon Kr.0=3.16e-6 Kr.E=2.44
interst silicon /oxide Ksurf.0=1.76e-4 Ksurf.E=0.06 Krat.0=1000 Krat.E=0 Kpow.0=0.5 Kpow.E=0
interst silicon /nitride Ksurf.0=1e-5 Ksurf.E=0
interst silicon /oxynitride Ksurf.0=1e-2 Ksurf.E=0
interst silicon /gas Ksurf.0=1e-4 Ksurf.E=0 Krat.0=0 Krat.E=0
vacancy silicon /oxide Ksurf.0=7e8 Ksurf.E=4.08 Krat.0=0 Krat.E=0
boron silicon Dix.0=0.037 Dix.E=3.46 Dip.0=0.72 Dip.E=3.46
arsenic silicon Dix.0=8.0 Dix.E=4.05 Dim.0=12.8 Dim.E=4.05
arsenic silicon Ctn.0=5.19e-24 Ctn.E=0.60
arsenic poly Ctn.0=5.19e-24 Ctn.E=0.60
phosphorus silicon Dix.0=3.85 Dix.E=3.66 Dim.0=4.44 Dim.E=4.00 Dimm.0=44.2 Dimm.E=4.37 Dvm.0=0 Dvmm.0=0
boron silicon /oxide Seg.0=1126 Seg.E=0.91 Trn.0=1.55e-7 Trn.E=0.0
boron poly /oxide Seg.0=1126 Seg.E=0.91 Trn.0=1.55e-7 Trn.E=0.0
phosphorus silicon /oxide Seg.0=30 Seg.E=0 Trn.0=1.55e-7 Trn.E=0.0
phosphorus silicon /gas Trn.0=1.5 Trn.E=1.99
# boron solubility at 700 C, read from the thesis' Fig. 52 (the manual's table starts at 800 C)
boron ss.temp=700 ss.conc=1.4e19
# our activation kinetics and polysilicon limits, on in SUPREM's default file, off; no interstitial traps (Athena: only with ENABLE)
boron silicon act.tau.0=0
phosphorus silicon act.tau.0=0
boron poly act.poly=0
phosphorus poly act.poly=0
trap silicon enable=false
trap poly enable=false
'''
a=s.index('\nmethod two.dim')+1; b=s.index('mask name=NWELL'); print('--- replaced:\n'+s[a:b]); s=s[:a]+ATH+s[b:]
for c in ('interst silicon Cstar.0=5.45005e17','interst silicon /gas Ksurf.0=7.5836e-3','interst silicon /oxide Ksurf.0=7.5836e-3','boron silicon cl.ac=5e-9'):
    s,k=re.subn('^'+re.escape(c)+'.*\n','',s,flags=re.M); assert k==1,c
s,k=re.subn(r' plus\.n=\S+','',s); assert k==4,k
one('dose=7e+13 energy=100 dualpearson angle=7 rotation=30','dose=7e+13 energy=100 dualpearson angle=7 rotation=45 plus.n=0.05')
s=s.replace('dualpearson angle=7 rotation=30','dualpearson angle=7 rotation=45')
if v.endswith('45'): s=s.replace(' mult.rot=4','')
if (v[0]=='n')!=('X' in v):   # X: the other device's re-oxidation
    k=s.index('deposit oxide thick=0.025'); h,t=s[:k],s[k:]
    i=t.index('diffuse time=20 temp=800'); j=t.index('diffuse time=15'); t=t[:i]+t[j:].replace('diffuse time=15 temp=1000 nitrogen continue','diffuse time=15 temp=1000 nitrogen',1).replace('diffuse time=20 temp=1000 t.final=800 nitrogen continue\n','',1); s=h+t
if 'M' in v:   # RIT mirrors half a transistor: on both sides the beam (tilt 7, rotation 45) points at the gate
    # The left opening stops at the edge of the real select mask: the well tap under the source contact stays covered (its implant would cut the body tie)
    sel=dict(n='NSELECT',p='PSELECT')[v[0]]; lo=0.4   # both devices: '# mask xSELECT: 0.4-2.325' in the rendered deck, the tap is 0-0.4
    L=f'etch photoresist start x={lo:g} y=-5\netch continue x={lo:g} y=1\netch continue x=1.2625 y=1\netch done x=1.2625 y=-5'; O={'left':L,'right':'etch photoresist right p1.x=1.2625'}
    def two(m):
        half=lambda side,rot:'deposit photoresist thick=1.0 divisions=4\n%s\n%s\netch photoresist all\n'%(O[side],m.group(1).replace(' mult.rot=4','').replace('rotation=45','rotation=%d'%rot))
        return half('right',45)+half('left',225)
    s,k=re.subn(r'deposit photoresist thick=1\.0 divisions=4\netch photoresist mask='+sel+r'\n(implant [^\n]*mult\.rot=4[^\n]*)\netch photoresist all\n',two,s); assert k==2,k
if 'G' in v:   # the thesis' NMOS grid: 10 nm to 0.1 um, 0.1 um below 0.2 um, the wafer ends at 0.5 um; 10 nm sideways
    a=s.index('line y loc=0 spac=0.002 tag=top'); b=s.index('line y loc=4 spac=0.5 tag=bottom'); s=s[:a]+'line y loc=0 spac=0.01 tag=top\nline y loc=0.1 spac=0.01\nline y loc=0.2 spac=0.1\nline y loc=0.5 spac=0.1 tag=bottom\n'+s[b+len('line y loc=4 spac=0.5 tag=bottom\n'):]
    one('gds=4/0 edge.spac=0.005 ','gds=4/0 edge.spac=0.01 ')
if v.endswith('d'):   # the damage factor in the thesis' example statement (section 3.4.5), not in its appendix
    s,k=re.subn(r'^(implant (?:arsenic|bf2|phosphorus) dose=\S+ energy=(?:20|25|28) .*)$',r'\1 plus.n=0.05',s,flags=re.M); assert k==4,k
p.write_text(s)
CARDS='''
# Atlas' defaults (Atlas User's Manual, Appendix B; models cvt srh)
PMI Region=region_1 Type=Basic real<PERMITTI>=7.5
PMI Region=region_0 Type=Basic real<PERMITTI>=11.8
PMI Region=region_0 Type=Band real<EG300>=1.08 real<NC300>=2.8e19 real<NV300>=1.04e19 real<V0.BGN>=0 real<AUGN>=0 real<AUGP>=0
'''
for f,x in (('nmos','mobility=IALM qf=3e11'),('pmos','mobility=IALM qf=3e11 fermi=on')):
    q=D/'genius'/f'{f}.inp'; t=q.read_text(); assert t.count('physics '+x)==1; t=t.replace('physics '+x,'physics mobility=Lombardi qf=3e11').replace('WorkFunction=5.29','WorkFunction=5.25')
    k=t.index('\ntest transfer'); q.write_text(t[:k]+CARDS+t[k:])
