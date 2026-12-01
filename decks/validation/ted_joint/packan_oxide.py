"""Diagnosis: Packan (15 points) with the 30 nm thermal oxide kept during the anneal (/oxide surface) vs bare,
parameters from a result file.   python3 packan_oxide.py fit_split.json
"""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import fit as F, common
P = json.loads((HERE / sys.argv[1]).read_text()); cards = F.pcards(P); jobs = {}
for surf in ('bare', 'oxide30'):
    for T in ('800', '900', '1000'):
        for dose in F.PK_REF['dose_cm2']:
            wd = HERE / 'out' / 'packan_oxide' / surf / f'T{T}_{dose:.0e}'
            txt = F.with_cards(F.PK.deck(int(T), F.PK_REF['anneal_s'][T], dose, 'default', F.N_F_SI180, wd), cards)
            if surf == 'oxide30':
                k = txt.index('diffuse time'); txt = txt[:k] + 'deposit oxide thick=0.03 divisions=4\n' + txt[k:]
            jobs[(surf, T, dose)] = (txt, wd)
r = common.run_all(jobs, workers=8)
for surf in ('bare', 'oxide30'):
    res = []
    for T in ('800', '900', '1000'):
        row = []
        for k, dose in enumerate(F.PK_REF['dose_cm2']):
            wd = jobs[(surf, T, dose)][1]
            m = np.sqrt(max(F.PK.sigma2(wd / 't1.str') - F.PK.sigma2(wd / 't0.str'), 1e-12) / 2) * 1e3
            res.append(np.log(m / F.PK_REF['sqrtDt_nm'][T][k])); row.append(f'{m:5.1f}/{F.PK_REF["sqrtDt_nm"][T][k]:.1f}')
        print(f'{surf:8s} {T:>4s} C  ' + '  '.join(row))
    print(f'{surf}: ln rms {np.sqrt(np.mean(np.square(res))):.3f}  failed {[k for k, v in r.items() if v[0] and k[0] == surf]}')
