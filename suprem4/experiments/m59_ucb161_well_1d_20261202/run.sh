#!/bin/bash
# m59: 1D (C-V column, full flow) well/channel profiles vs SRP (Figs. 8, 9) for the diffusion model choice.
A=/home/chris/Open_TCAD/suprem4/experiments/m59_ucb161_well_1d_20261202
BIN=/home/chris/Open_TCAD/suprem4/build/native64_20261202_7238879-dirty_5/src/suprem4
cd /home/chris/Open_TCAD
one() {  # method device
  X=""; [ $2 = pmos ] && X="boron silicon act.tau.0=0"
  CMOS161_EXTRA="$X" CMOS161_METHOD=$1 CMOS161_SCREEN_OX_MIN=72 CMOS161_POLY_ACT="phosphorus=9e18" python3 decks/ucbcmos161/run.py --binary $BIN --layout cv --devices $2 --output $A/$1 --timeout 3000 > $A/$1_$2.log 2>&1
  echo "$1 $2: $(tr '\n' ' ' < $A/$1_$2.log)"
}
for m in two.dim fermi full.cpl; do for d in nmos pmos; do one $m $d & done; done; wait
