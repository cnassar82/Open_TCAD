#!/bin/bash
# m59 part 2: P interface trap (Oh & Ward form) capacity scan in the 1D PMOS column (two.dim).
A=/home/chris/Open_TCAD/suprem4/experiments/m59_ucb161_well_1d_20261202
BIN=/home/chris/Open_TCAD/suprem4/build/native64_20261202_7238879-dirty_5/src/suprem4
cd /home/chris/Open_TCAD
for tm in "$@"; do
 (CMOS161_EXTRA="boron silicon act.tau.0=0;phosphorus silicon trap.max=$tm trap.h.0=0.715 trap.h.E=1.75 trap.r.0=4e-3 trap.r.E=0.37" CMOS161_SCREEN_OX_MIN=72 CMOS161_POLY_ACT="phosphorus=9e18" python3 decks/ucbcmos161/run.py --binary $BIN --layout cv --devices pmos --output $A/trap$tm --timeout 3000 > $A/trap$tm.log 2>&1; echo "trap $tm: $(tr '\n' ' ' < $A/trap$tm.log)") &
done; wait
