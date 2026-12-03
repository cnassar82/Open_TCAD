#!/bin/bash
# m62: PMOS roll-off bound. All: B activation kinetics ON (active.c 30f74b3), endpoint spacer etch (8 nm gate oxide
# kept as S/D screen, run sheet 35.1 / UCB deck), P trap 1e14, P act.poly 9e18, van Dort QM.
# L2_dual = reference; L0.4_dual = current S/D model; L0.4_single = no channelling tail (lower bound on xj).
A=/home/chris/Open_TCAD/suprem4/experiments/m62_ucb161_rolloff_20261202
BIN=/home/chris/Open_TCAD/suprem4/build/native64_20261202_9661033-dirty/src/suprem4
cd /home/chris/Open_TCAD; D=decks/ucbcmos180; G=suprem4/experiments/rit_electrical_20261116/genius_runtime
EP="etch oxide dry thick=0.445=>etch oxide dry thick=0.425;etch oxide dry thick=0.003=>etch oxide dry thick=0.010"   # endpoint spacer etch; UCB deck 10 nm oxide etch before Ti
SINGLE="implant boron dose=3e+15 energy=20 dualpearson=>implant boron dose=3e+15 energy=20 pearson"
one() {  # name L replace
  R=$A/$1; mkdir -p $R
  echo "$1 process start $(date +%H:%M)" >> $A/summary.txt
  CMOS161_REPLACE="$3" CMOS161_EXTRA="phosphorus silicon trap.max=1e14 trap.h.0=0.715 trap.h.E=1.75 trap.r.0=4e-3 trap.r.E=0.37" CMOS161_SCREEN_OX_MIN=72 CMOS161_POLY_ACT="phosphorus=9e18" CMOS161_GATE_L=$2 python3 decks/ucbcmos161/run.py --binary $BIN --devices pmos --output $R/tr --timeout 40000 > $R/process.log 2>&1
  echo "$1 process done $(date +%H:%M): $(tr '\n' ' ' < $R/process.log)" >> $A/summary.txt
  [ -f $R/tr/pmos/silicide.str ] || return
  O=$R/elec; mkdir -p $O/process/pmos; cp $R/tr/pmos/silicide.str $O/process/pmos/
  (cd $D && python3 prepare_electrical.py --process-results $O/process --output $O/export --devices pmos --checkpoint silicide --poly-gate semiconductor --contact-res pmos=40) > $O/prepare.log 2>&1 || return
  (cd $O && GENIUS_VANDORT=1 DEVICES=pmos VBS="0 1 3" GENIUS_JOBS=3 GENIUS_TIMEOUT=20000 python3 /home/chris/Open_TCAD/$D/electrical_run.py > run.log 2>&1
   DEVICES=pmos TARGETS=/home/chris/Open_TCAD/decks/ucbcmos161/targets.json GATE_L=$2 python3 /home/chris/Open_TCAD/$D/electrical_analyze.py > analyze.log 2>&1)
  echo "$1 done $(date +%H:%M)" >> $A/summary.txt
}
one L2_dual 2.0 "$EP" & one L0.4_dual 0.4 "$EP" & one L0.4_single 0.4 "$EP;$SINGLE" & wait
echo "all done $(date +%H:%M)" >> $A/summary.txt
