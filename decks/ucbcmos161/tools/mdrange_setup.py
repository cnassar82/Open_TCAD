#!/usr/bin/env python3
"""Write an MDRANGE (gitlab.com/acclab/MDRANGE, GPL-3.0+, run as an external program) input folder
for an implant into <100> silicon: crystalline Si under an amorphous surface layer.

    mdrange_setup.py OUT --ion 11B --E keV --tilt 7 --rot 30 --amorph A --n IONS [--seed N]

rot is the twist from the <110> wafer flat (as in the implant tables); in MDRANGE's cubic cell
(x along [100]) that is an azimuth of 45 - rot.  The amorphous and crystalline 216-atom cells and
the ZBL universal potential come from MDRANGE's examples/assi15; electronic stopping is ZBL96
(bin/zbl96, eV/A vs m/s), or with --penr in the crystal the PENR model on the 3D charge density.
Not the REED variant (mdhreed): its method is patented in the US and the authors forbid US use.
"""
import argparse, shutil, subprocess
from pathlib import Path

MD = Path('/home/chris/third_party/MDRANGE')
EX = MD / 'examples/assi15'
IONS = {'11B': (5, 11.009), '31P': (15, 30.974), '75As': (33, 74.922), '28Si': (14, 27.977)}

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument('out', type=Path)
p.add_argument('--ion', choices=IONS, required=True)
p.add_argument('--E', type=float, required=True, help='keV')
p.add_argument('--tilt', type=float, default=7.0)
p.add_argument('--rot', type=float, default=30.0)
p.add_argument('--amorph', type=float, default=10.0, help='amorphous surface layer (A)')
p.add_argument('--n', type=int, default=10000)
p.add_argument('--seed', type=int, default=23206)
p.add_argument('--debye', type=float, default=519.0,
               help='Debye temperature of the crystal layer (K); 519 as the validated MDRANGE mdh3 examples '
                    '(room-temperature Si vibration amplitude; the older assi15 example uses 345)')
p.add_argument('--damage', type=float, default=0.0,
               help='damage build-up at this fluence (cm-2): MDRANGE examples_mdh3/damagebuildup (20 Si '
                    'states, crystal to amorphous, from MD amorphisation; Peltola et al.), PENR stopping '
                    'with the spherical Si charge density')
p.add_argument('--penr', action='store_true',
               help='crystal layer: PENR electronic stopping with the full 3D charge density of Si '
                    '(MDRANGE PENR_stopping/3Dcharge.Si and stopping.<ion>; Phys. Rev. B 62, 3109 (2000))')
a = p.parse_args()
a.out.mkdir(parents=True, exist_ok=True)
Z, m = IONS[a.ion]
SYM = {'11B': 'B', '31P': 'P', '75As': 'As', '28Si': 'si'}[a.ion]
if a.damage:
    DB = MD / 'examples_mdh3/damagebuildup'
    # the Si damage series as shipped is split across two names: state 0 (crystal, D = 0) and state 1
    # are coords.in.2.0 / 2.1, states 2-19 are coords.in.1.2 ... 1.19 (coords.in.1.0 / 1.1 are SiO2
    # surface cells, 285 atoms with O - using them as state 0 gave 4x too long ranges)
    for k in range(20):
        src = DB / (f'coords.in.2.{k}' if k < 2 else f'coords.in.1.{k}')
        shutil.copy(src, a.out / f'coords.in.1.{k}')
    shutil.copy(MD / 'PENR_stopping' / 'cdens.Si', a.out / 'cdens.in')
    shutil.copy(MD / 'PENR_stopping' / f'stopping.{SYM}', a.out / 'stopping.in')
    st = subprocess.run([str(MD / 'bin/zbl96'), '-1', '-15', a.ion, 'Si', '0', '8e5', '5000'],
                        capture_output=True, text=True, check=True).stdout
    (a.out / 'elstop.in.1').write_text(st)
    zbl = ''.join(f'pot->rep.ai[{i}]:= {ai}\npot->rep.bi[{i}]:= {bi}\n' for i, (ai, bi) in
                  enumerate([(0.1818, -3.2), (0.5099, -0.9423), (0.2802, -0.4029), (0.02817, -0.2016), (0, 0), (0, 0)]))
    fii = 45.0 - a.rot
    (a.out / 'param.in').write_text(f'''type[0].Z:= {Z}
type[0].m:= {m}
type[1].Z:= 14
type[1].m:= 28.0855
physical->Damage:= 1
physical->Dose:= {a.damage:g}
physical->scaling:= 1
reccalc->E0:= {a.E * 1000:.1f}
reccalc->Atype:= 0
reccalc->Ncalc:= {a.n}
reccalc->Trange:= 0
reccalc->type:= 1
reccalc->Fii0:= {fii:g}
reccalc->Fiimax:= {fii:g}
reccalc->Theta0:= {a.tilt:g}
reccalc->Thetamax:= {a.tilt:g}
reccalc->Startmin.x:= -2.715
reccalc->Startmax.x:= 2.715
reccalc->Startmin.y:= -2.715
reccalc->Startmax.y:= 2.715
reccalc->Startmin.z:= -3
reccalc->Startmax.z:= -3
pot->rep.type[0][1]:= 1
{zbl}layers->Nlayers:= 1
layers->Natomsmax:= 4320
layers->Ninistate:= 10
layers->layer[0].Namorph:= 20
layers->layer[0].elstop:= 1
layers->layer[0].debyet:= {a.debye:g}
box->Max.x:= 21.72
box->Max.y:= 21.72
box->Max.z:= 21.72
box->movelim.x:= 5.43
box->movelim.y:= 5.43
box->movelim.z:= 5.43
physical->Tini:= 300
gen->seed:= {a.seed}
potcrit->Rmrec:= 4
potcrit->R0rec:= 3
elstop->scale:= 1
pot->rep.scale:= 1
''')
    print(a.out)
    raise SystemExit
shutil.copy(EX / 'coords.in.1.abini216', a.out / 'coords.in.1')     # amorphous Si (ab initio MD)
shutil.copy(EX / 'coords.in.2.cryst216', a.out / 'coords.in.2')     # crystalline Si
st = subprocess.run([str(MD / 'bin/zbl96'), '-1', '-15', a.ion, 'Si', '0', '8e5', '5000'],
                    capture_output=True, text=True, check=True).stdout
for k in (1, 2):
    (a.out / f'elstop.in.{k}').write_text(st)
par = (EX / 'param.in').read_text()
fii = 45.0 - a.rot
rep = {'type[0].Z:= 33': f'type[0].Z:= {Z}', 'type[0].m:= 75.0': f'type[0].m:= {m}',
       'reccalc->E0:= 15000.0': f'reccalc->E0:= {a.E * 1000:.1f}',
       'reccalc->Ncalc:= 10000': f'reccalc->Ncalc:= {a.n}',
       'reccalc->Fii0:= 0\t': f'reccalc->Fii0:= {fii:g}\t', 'reccalc->Fiimax:= 0\t': f'reccalc->Fiimax:= {fii:g}\t',
       'reccalc->Theta0:= 0\t': f'reccalc->Theta0:= {a.tilt:g}\t', 'reccalc->Thetamax:= 0\t': f'reccalc->Thetamax:= {a.tilt:g}\t',
       'layers->layer[0].maxz:= 20.0': f'layers->layer[0].maxz:= {a.amorph:g}',
       'layers->layer[1].minz:= 20.0': f'layers->layer[1].minz:= {a.amorph:g}',
       'gen->seed:= 23206': f'gen->seed:= {a.seed}'}
for k, v in rep.items():
    assert k in par, k
    par = par.replace(k, v)
par = par.replace('layers->layer[1].debyet:= 345', f'layers->layer[1].debyet:= {a.debye:g}')
if a.penr:
    sym = {'11B': 'B', '31P': 'P', '75As': 'As', '28Si': 'si'}[a.ion]
    shutil.copy(MD / 'PENR_stopping' / '3Dcharge.Si', a.out / 'charge.in')
    shutil.copy(MD / 'PENR_stopping' / f'stopping.{sym}', a.out / 'stopping.in')
    par = par.replace(f'layers->layer[1].debyet:= {a.debye:g}', f'layers->layer[1].debyet:= {a.debye:g}\nlayers->layer[1].elstop:= 1\nlayers->layer[1].fulldensity:= 1')
(a.out / 'param.in').write_text(par)
print(a.out)
