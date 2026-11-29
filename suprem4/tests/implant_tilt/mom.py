import importlib.util, math, sys
spec=importlib.util.spec_from_file_location('d',__import__('os').path.join(__import__('os').path.dirname(__file__),'dose.py')); d=importlib.util.module_from_spec(spec); spec.loader.exec_module(d)
for tag in sys.argv[1:]:
    c,reg,T,nodes=d.load(tag+'.str'); col=d.sols.index(2) if 2 in d.sols else d.sols.index(5)
    pts=sorted((c[i+1][1],v[col]) for (i,m),v in nodes.items() if abs(c[i+1][0]-0.5)<1e-6 and m==3)
    w=[(pts[k+1][0]-pts[k][0]) for k in range(len(pts)-1)]
    tot=sum(w[k]*(pts[k][1]+pts[k+1][1])/2 for k in range(len(w)))
    mean=sum(w[k]*(pts[k][1]*pts[k][0]+pts[k+1][1]*pts[k+1][0])/2 for k in range(len(w)))/tot
    var=sum(w[k]*(pts[k][1]*(pts[k][0]-mean)**2+pts[k+1][1]*(pts[k+1][0]-mean)**2)/2 for k in range(len(w)))/tot
    print('%-9s dose %.4e  mean %.5f  sigma %.5f'%(tag, tot*1e-4, mean, math.sqrt(var)))
