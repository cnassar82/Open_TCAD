#!/bin/bash
# m61: PMOS P+ S/D boron profile, 1D source/drain column (sd layout), same settings as m59 (QM-era PMOS).
# dual = deck default (Tasch dual Pearson, channelling tail); single = single Pearson (no channelling tail).
A=/home/chris/Open_TCAD/suprem4/experiments/m61_ucb161_sd_1d_20261202
BIN=/home/chris/Open_TCAD/suprem4/build/native64_20261202_9661033-dirty/src/suprem4
cd /home/chris/Open_TCAD
export CMOS161_REPLACE="etch oxide dry thick=0.445=>etch oxide dry thick=0.425" CMOS161_EXTRA="phosphorus silicon trap.max=1e14 trap.h.0=0.715 trap.h.E=1.75 trap.r.0=4e-3 trap.r.E=0.37" CMOS161_SCREEN_OX_MIN=72 CMOS161_POLY_ACT="phosphorus=9e18"
(python3 decks/ucbcmos161/run.py --binary $BIN --layout sd --devices pmos --output $A/dual_kin_ep --timeout 3000 > $A/dual_kin_ep.log 2>&1) &
(CMOS161_REPLACE="etch oxide dry thick=0.445=>etch oxide dry thick=0.425;implant boron dose=3e+15 energy=20 dualpearson=>implant boron dose=3e+15 energy=20 pearson" python3 decks/ucbcmos161/run.py --binary $BIN --layout sd --devices pmos --output $A/single_kin_ep --timeout 3000 > $A/single_kin_ep.log 2>&1) &
wait
