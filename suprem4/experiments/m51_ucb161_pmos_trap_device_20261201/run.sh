#!/bin/bash
# CMOS161 PMOS transistor + Genius electricals: baseline vs the Oh & Ward phosphorus interface trap
# (phosphorus silicon trap.max=6.8e14 trap.h.0=0.715 trap.h.E=1.75 trap.r.0=4e-3 trap.r.E=0.37; m50 README).
# build/latest ea98fa1.  Electricals as m43 (Lucent, depleting poly gate, contact resistance 40 ohm um).
A=/home/chris/Open_TCAD/suprem4/experiments/m51_ucb161_pmos_trap_device_20261201
cd /home/chris/Open_TCAD
D=decks/ucbcmos180; G=suprem4/experiments/rit_electrical_20261116/genius_runtime
case_run() {
  name=$1; extra=$2; R=$A/$name
  echo "$name process start $(date +%H:%M)" >> $A/summary.txt
  CMOS161_EXTRA="$extra" python3 decks/ucbcmos161/run.py --devices pmos --output $R/tr --timeout 30000 > $R.process.log 2>&1
  echo "$name process done $(date +%H:%M): $(tr '\n' ' ' < $R.process.log)" >> $A/summary.txt
  [ -f $R/tr/pmos/silicide.str ] || { echo "$name: no silicide.str" >> $A/summary.txt; return; }
  O=$R/elec_pmos; mkdir -p $O/process/pmos; cp $R/tr/pmos/silicide.str $O/process/pmos/
  (cd $D && python3 prepare_electrical.py --process-results $O/process --output $O/export --devices pmos --checkpoint silicide --poly-gate semiconductor --contact-res pmos=40) > $O/prepare.log 2>&1 || { echo "$name export failed" >> $A/summary.txt; return; }
  (cd $O/export/pmos && env -u DISPLAY GENIUS_DIR=/home/chris/Open_TCAD/$G OMP_NUM_THREADS=1 HWLOC_COMPONENTS=-gl timeout 3000 /home/chris/Open_TCAD/$G/bin/genius.LINUX -i equilibrium.in > eq.log 2>&1)
  grep -q DIVERGED $O/export/pmos/eq.log && { echo "$name equilibrium DIVERGED" >> $A/summary.txt; return; }
  echo "$name sweeps started $(date +%H:%M)" >> $A/summary.txt
  (cd $O && DEVICES=pmos VBS="0 1 2 3" GENIUS_JOBS=3 GENIUS_TIMEOUT=20000 python3 /home/chris/Open_TCAD/$D/electrical_run.py > run.log 2>&1
   DEVICES=pmos TARGETS=/home/chris/Open_TCAD/decks/ucbcmos161/targets.json GATE_L=0.4 python3 /home/chris/Open_TCAD/$D/electrical_analyze.py > analyze.log 2>&1)
  echo "$name done $(date +%H:%M)" >> $A/summary.txt
}
echo "start $(date +%H:%M)" > $A/summary.txt
case_run base "" &
case_run trap "phosphorus silicon trap.max=6.8e14 trap.h.0=0.715 trap.h.E=1.75 trap.r.0=4e-3 trap.r.E=0.37" &
wait
echo "all done $(date +%H:%M)" >> $A/summary.txt
