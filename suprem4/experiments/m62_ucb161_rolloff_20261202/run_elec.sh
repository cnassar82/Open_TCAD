#!/bin/bash
# m62 electrical stage only (silicide redone from rta.str with the UCB 10 nm pre-Ti oxide etch, silicide2.in).
A=/home/chris/Open_TCAD/suprem4/experiments/m62_ucb161_rolloff_20261202
cd /home/chris/Open_TCAD; D=decks/ucbcmos180
one() {  # name L
  R=$A/$1; O=$R/elec; rm -rf $O; mkdir -p $O/process/pmos; cp $R/tr/pmos/silicide.str $O/process/pmos/
  (cd $D && python3 prepare_electrical.py --process-results $O/process --output $O/export --devices pmos --checkpoint silicide --poly-gate semiconductor --contact-res pmos=40) > $O/prepare.log 2>&1 || { echo "$1 prepare FAILED $(date +%H:%M)" >> $A/summary.txt; return; }
  (cd $O && GENIUS_VANDORT=1 DEVICES=pmos VBS="0 1 3" GENIUS_JOBS=3 GENIUS_TIMEOUT=20000 python3 /home/chris/Open_TCAD/$D/electrical_run.py > run.log 2>&1
   DEVICES=pmos TARGETS=/home/chris/Open_TCAD/decks/ucbcmos161/targets.json GATE_L=$2 python3 /home/chris/Open_TCAD/$D/electrical_analyze.py > analyze.log 2>&1)
  echo "$1 elec done $(date +%H:%M)" >> $A/summary.txt
}
echo "elec start $(date +%H:%M)" >> $A/summary.txt
one L2_dual 2.0 & one L0.4_dual 0.4 & one L0.4_single 0.4 & wait
echo "elec all done $(date +%H:%M)" >> $A/summary.txt
