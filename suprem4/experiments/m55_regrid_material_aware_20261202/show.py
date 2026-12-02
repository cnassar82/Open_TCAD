import sys
from pathlib import Path
import numpy as np
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
sys.path[:0]=['/home/chris/Open_TCAD/decks/ucbcmos161','/home/chris/Open_TCAD/suprem_viewer']
import compare as C
col={'Si':'#f4b6c2','SiO2':'#4f8aa0','Poly':'#8b0000','Si3N4':'#cc66cc','TiSi2':'#999933'}
files=sys.argv[2:]; fig,axs=plt.subplots(len(files),2,figsize=(16,5*len(files)),squeeze=False)
for row,f in zip(axs,files):
    s=C.load(Path(f)); P=np.asarray(s.points); T=np.asarray(s.triangles); R=np.asarray(s.triangle_regions)
    cnt={}
    for r in np.unique(R): cnt[s.regions[int(r)].material]=cnt.get(s.regions[int(r)].material,0)+len(np.unique(T[R==r]))
    for ax,(x0,x1,y0,y1) in zip(row,((0,7.05,-0.8,2.5),(3.6,4.9,-0.35,0.35))):
        for r in np.unique(R):
            m=s.regions[int(r)].material; tt=T[R==r]
            ax.tripcolor(P[:,0],P[:,1],tt,facecolors=np.zeros(len(tt)),cmap=matplotlib.colors.ListedColormap([col.get(m,'#dddddd')]),edgecolors='k',linewidth=0.15)
        ax.set_xlim(x0,x1); ax.set_ylim(y1,y0); ax.set_aspect('equal')
    row[0].set_title(f'{f}: {len(P)} points {cnt}',fontsize=9)
plt.tight_layout(); plt.savefig(sys.argv[1],dpi=100)
