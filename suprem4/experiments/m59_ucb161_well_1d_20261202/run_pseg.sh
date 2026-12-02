#!/bin/bash
# m59 part 3: P Si/SiO2 segregation sensitivity (Seg.0 = 10 Grove/Leistiko/Sah, 3 = extreme) in the 1D PMOS column.
A=/home/chris/Open_TCAD/suprem4/experiments/m59_ucb161_well_1d_20261202
BIN=/home/chris/Open_TCAD/suprem4/build/native64_20261202_7238879-dirty_5/src/suprem4
cd /home/chris/Open_TCAD
for m in "${@:-10 3}"; do (CMOS161_EXTRA="boron silicon act.tau.0=0;phosphorus silicon /oxide Seg.0=$m Seg.E=0" CMOS161_SCREEN_OX_MIN=72 CMOS161_POLY_ACT="phosphorus=9e18" python3 decks/ucbcmos161/run.py --binary $BIN --layout cv --devices pmos --output $A/pseg$m --timeout 3000 > $A/pseg$m.log 2>&1) & done; wait
