"""an.py PROJECT: doping of a finished 100 nm run against the thesis figures (chemical and active; active after the 700 C steps)"""
import sys,json; from pathlib import Path; import numpy as np
R=Path(__file__).resolve().parent.parent; sys.path[:0]=[str(R/'workbench'),str(R/'suprem_viewer')]; from doping import load_structure
I={i['id']:i for i in json.load(open(Path(__file__).parent/'thesis.json'))['items']}
def S(k): a=np.array(I[k]['series'],float); return a[np.argsort(a[:,0])]
C=1.2625; D=(.003,.01,.02,.03,.04,.05,.06,.08,.1,.15,.2,.3,.4)
class F:
    def __init__(s,f):
        s.s=load_structure(f); s.P=np.asarray(s.s.points)[:,:2]; T=np.asarray(s.s.triangles); G=np.asarray(s.s.triangle_regions); s.t=[]; s.N=s.s.solution_names
        for i,r in s.s.regions.items():
            if r.material=='Si': t=T[G==i]; s.t.append((t,r.material_id))
        q=np.concatenate([s.P[np.unique(t)] for t,_ in s.t]); s.y0=q[np.abs(q[:,0]-C)<.02][:,1].min()
    def cut(s,v,sp,ax=0):   # ax 0: depth cut at x=v; 1: lateral cut at y=v
        out={}
        for t,m in s.t:
            q=s.P[t]; h=(q[:,:,ax].min(1)<=v)&(q[:,:,ax].max(1)>=v)
            for a in t[h]:
                val=[sum(w*s.s.solutions.get((int(n),m),[0]*len(s.N))[s.N.index(k)] for k,w in sp.items() if k in s.N) for n in a]; p=s.P[a]
                for j in range(3):
                    k=(j+1)%3
                    if (p[j,ax]-v)*(p[k,ax]-v)<=0 and p[j,ax]!=p[k,ax]: u=(v-p[j,ax])/(p[k,ax]-p[j,ax]); out[round(p[j,1-ax]+u*(p[k,1-ax]-p[j,1-ax]),6)]=val[j]+u*(val[k]-val[j])
        y=np.array(sorted(out)); return y-(s.y0 if ax==0 else 0),np.array([out[k] for k in y])
def net(a): return {f'{k}{a}':w for k,w in(('Arsenic',1),('Phosphorus',1),('Boron',-1))}
def xj(y,n):
    s=np.sign(n[np.argmax(np.abs(n)*(y<.03))]); k=np.where((n*s<0)&(y>.005))[0]
    if not len(k): return float('nan')
    i=k[0]; return 1e3*(y[i-1]+(y[i]-y[i-1])*n[i-1]/(n[i-1]-n[i]))
def row(l,v): print(f'{l:42s}',' '.join(f'{x:8.1e}' for x in v))
root=Path(sys.argv[1]); ALL={}
for f in sorted(root.rglob('*.str')):
    if f.stem in('reox','anneal','silicide'):
        o=F(f); yy,nn=o.cut(C,net('')); ALL.setdefault(('n' if nn[2]<0 else 'p',f.stem),o)
def report(t):
    get=lambda n:ALL[t,n]; re=get('reox'); y,n=re.cut(C,net('')); W={'n':'Arsenic','p':'Boron'}[t]
    print(t.upper()+'MOS'); print(f"{'depth um':42s}",' '.join(f'{d:8g}' for d in D)); g=lambda k:np.interp(D,*S(f'thesis_{t}mos_{k}_net').T)
    row('channel after reox: thesis',g('channel')); row('   ours',np.interp(D,y,abs(n)))
    an,fi=get('anneal'),get('silicide')
    for k,d in(('ext',.13),('sd',.70)):
        row(f'{k}: thesis net active',g(k)); y,n=fi.cut(C-d,net('Active')); row('   ours net active, after 700 C',np.interp(D,y,abs(n))); y,c=fi.cut(C-d,net('')); row('   ours net chemical',np.interp(D,y,abs(c))); y,a=an.cut(C-d,net('Active')); print(f'   junction nm: chemical {xj(*fi.cut(C-d,net("")))!s:.5}, active {xj(*fi.cut(C-d,net("Active")))!s:.5}, active at the anneal snapshot {xj(y,a)!s:.5}')
    X=np.r_[-100:-29:5]/1e3; print(f"{'along the surface, nm from the gate centre':42s}",' '.join(f'{1e3*x:8.0f}' for x in X))
    def edge(x,n,lv=5e18):
        m=x<=0; x,n=x[m],n[m]; i=np.where(n>lv)[0][-1]; return 1e3*(x[i]+(x[i+1]-x[i])*np.log(n[i]/lv)/np.log(n[i]/max(n[i+1],1e10)))
    r=S('thesis_nmos_surface_arsenic' if t=='n' else 'thesis_pmos_surface_boron'); r[:,0]-=1; q=np.c_[-r[::-1,0],r[::-1,1]]
    for l,a in(('left',r),('right',q)): row(f'{W}: thesis {l}',np.interp(X,*a.T)); print(f'   edge at 5e18: {edge(*a.T):.1f} nm')
    A='Active' if t=='n' else ''
    for dy in(.003,.010,.020):
        x,n=fi.cut(fi.y0+dy,{W+A:1},1)
        for l,x1,n1 in(('left',x-C,n),('right',(C-x)[::-1],n[::-1])): row(f'   ours {dy*1e3:.0f} nm deep, {l}',np.interp(X,x1,n1)); print(f'   edge at 5e18: {edge(x1,n1):.1f} nm')

for t in 'np':
    ALL.setdefault((t,'silicide'),ALL.get((t,'anneal')))
    if ALL[t,'silicide']: report(t)
