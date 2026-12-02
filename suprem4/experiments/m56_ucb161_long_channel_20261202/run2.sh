#!/bin/bash
# m56 run2: PMOS L = 2 um resumed after ldd.str with boron activation kinetics OFF (act.tau.0=0): the kinetics make
# Newton stall at boron ~ act.thresh (1e19, BF2 LDD) in the TEOS anneal (teos_test/); long-channel Vt / gamma do not
# depend on S/D activation.  Build dirty_7 (watchdog in run.py).
A=/home/chris/Open_TCAD/suprem4/experiments/m56_ucb161_long_channel_20261202
BIN=/home/chris/Open_TCAD/suprem4/build/native64_20261202_7238879-dirty_7/src/suprem4
cd /home/chris/Open_TCAD
D=decks/ucbcmos180; G=suprem4/experiments/rit_electrical_20261116/genius_runtime
TRAP="phosphorus silicon trap.max=6.8e14 trap.h.0=0.715 trap.h.E=1.75 trap.r.0=4e-3 trap.r.E=0.37"
NOACT="boron silicon act.tau.0=0"
case_run() {   # name device extra gate_L resume_dir
  name=$1; dev=$2; extra=$3; L=$4; RES=$5; R=$A/$name
  echo "$name process start $(date +%H:%M)" >> $A/summary.txt
  CMOS161_EXTRA="$extra" CMOS161_SCREEN_OX_MIN=72 CMOS161_GATE_L=$L python3 decks/ucbcmos161/run.py --binary $BIN --devices $dev --output $R/tr --resume $RES --after ldd --timeout 40000 > $R.process.log 2>&1
  echo "$name process done $(date +%H:%M): $(tr '\n' ' ' < $R.process.log)" >> $A/summary.txt
  [ -f $R/tr/$dev/silicide.str ] || { echo "$name: no silicide.str" >> $A/summary.txt; return; }
  O=$R/elec; mkdir -p $O/process/$dev; cp $R/tr/$dev/silicide.str $O/process/$dev/
  (cd $D && python3 prepare_electrical.py --process-results $O/process --output $O/export --devices $dev --checkpoint silicide --poly-gate semiconductor --contact-res nmos=198 pmos=40) > $O/prepare.log 2>&1 || { echo "$name export failed" >> $A/summary.txt; return; }
  (cd $O/export/$dev && env -u DISPLAY GENIUS_DIR=/home/chris/Open_TCAD/$G OMP_NUM_THREADS=1 HWLOC_COMPONENTS=-gl timeout 3000 /home/chris/Open_TCAD/$G/bin/genius.LINUX -i equilibrium.in > eq.log 2>&1)
  grep -q DIVERGED $O/export/$dev/eq.log && { echo "$name equilibrium DIVERGED" >> $A/summary.txt; return; }
  echo "$name sweeps started $(date +%H:%M)" >> $A/summary.txt
  (cd $O && DEVICES=$dev VBS="0 1 2 3" GENIUS_JOBS=2 GENIUS_TIMEOUT=20000 python3 /home/chris/Open_TCAD/$D/electrical_run.py > run.log 2>&1
   DEVICES=$dev TARGETS=/home/chris/Open_TCAD/decks/ucbcmos161/targets.json GATE_L=$L python3 /home/chris/Open_TCAD/$D/electrical_analyze.py > analyze.log 2>&1)
  echo "$name done $(date +%H:%M)" >> $A/summary.txt
}
echo "run2 start $(date +%H:%M)" >> $A/summary.txt
case_run pmos_L2_base_noact pmos "$NOACT" 2.0 $A/pmos_L2_base/tr &
case_run pmos_L2_trap_noact pmos "$TRAP;$NOACT" 2.0 $A/pmos_L2_trap/tr &
wait
echo "run2 all done $(date +%H:%M)" >> $A/summary.txt
