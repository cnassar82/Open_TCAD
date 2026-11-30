#!/bin/bash
# CMOS180 STI + LOCOS, NMOS + PMOS, from scratch, all fixes of 2026-11-29: graded deposits, no
# layered-film pass, regrid decades=0.5 hmin=0.005 after the LDD, no sinter, spacer etch 0.42,
# chemical oxide before the drive-in only, substrate 5.5e14.  Electricals with Boltzmann statistics.
D=/home/chris/Open_TCAD/decks/ucbcmos180
one() {
  s=$1; d=$2; R0=/home/chris/Open_TCAD/suprem4/experiments/m33_ucb180_final_20261129/${s}_${d}
  (cd $D && SUPREM4_PROFILE=1 python3 run.py --binary /home/chris/Open_TCAD/suprem4/build/native64_12hza9x4/src/suprem4 --split $s --devices $d --output $R0 --timeout 60000) > $R0.runner.log 2>&1
  rc=$?; echo "$s $d flow rc=$rc $(date +%H:%M) points $(grep -c '^c' $R0/$d/metal1.str 2>/dev/null)" >> /home/chris/Open_TCAD/suprem4/experiments/m33_ucb180_final_20261129/summary.txt; [ $rc = 0 ] || return
  O=/home/chris/Open_TCAD/suprem4/experiments/m33_ucb180_final_20261129/elec_${s}_$d; mkdir -p $O/process/$d; cp $R0/$d/metal1.str $O/process/$d/
  (cd $D && python3 prepare_electrical.py --process-results $O/process --output $O/export --devices $d) > $O/prepare.log 2>&1 || { echo "$s $d export failed" >> /home/chris/Open_TCAD/suprem4/experiments/m33_ucb180_final_20261129/summary.txt; return; }
  (cd $O/export/$d && env -u DISPLAY GENIUS_DIR=/home/chris/Open_TCAD/suprem4/experiments/rit_electrical_20261116/genius_runtime OMP_NUM_THREADS=1 HWLOC_COMPONENTS=-gl timeout 3000 /home/chris/Open_TCAD/suprem4/experiments/rit_electrical_20261116/genius_runtime/bin/genius.LINUX -i equilibrium.in > eq.log 2>&1)
  if grep -q DIVERGED $O/export/$d/eq.log; then echo "$s $d equilibrium DIVERGED $(date +%H:%M)" >> /home/chris/Open_TCAD/suprem4/experiments/m33_ucb180_final_20261129/summary.txt; return; fi
  echo "$s $d equilibrium ok, sweeps started $(date +%H:%M)" >> /home/chris/Open_TCAD/suprem4/experiments/m33_ucb180_final_20261129/summary.txt
  (cd $O && DEVICES=$d python3 $D/electrical_run.py > run.log 2>&1; DEVICES=$d python3 $D/electrical_analyze.py > analyze.log 2>&1)
  echo "$s $d electricals done $(date +%H:%M)" >> /home/chris/Open_TCAD/suprem4/experiments/m33_ucb180_final_20261129/summary.txt
}
for s in sti locos; do for d in nmos pmos; do one $s $d & done; done; wait
echo "all done $(date +%H:%M)" >> /home/chris/Open_TCAD/suprem4/experiments/m33_ucb180_final_20261129/summary.txt
