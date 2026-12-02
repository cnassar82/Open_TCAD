#!/bin/bash
# m58 part 3: L = 2 um NMOS and PMOS (m56 structures and Genius exports) with van Dort QM (GENIUS_VANDORT=1, new Genius build).
A=/home/chris/Open_TCAD/suprem4/experiments/m58_ucb161_nmos_cv_20261202
M=/home/chris/Open_TCAD/suprem4/experiments/m56_ucb161_long_channel_20261202
cd /home/chris/Open_TCAD; D=decks/ucbcmos180; G=suprem4/experiments/rit_electrical_20261116/genius_runtime
export GENIUS_VANDORT=1
one() {  # name m56case dev
  O=$A/qm_$1; mkdir -p $O/export; cp -r $M/$2/elec/export/$3 $O/export/
  (cd $O/export/$3 && env -u DISPLAY GENIUS_DIR=/home/chris/Open_TCAD/$G OMP_NUM_THREADS=1 HWLOC_COMPONENTS=-gl timeout 3000 /home/chris/Open_TCAD/$G/bin/genius.LINUX -i equilibrium.in > eq.log 2>&1)
  grep -q DIVERGED $O/export/$3/eq.log && { echo "$1 equilibrium DIVERGED" >> $A/summary.txt; return; }
  echo "$1 sweeps started $(date +%H:%M)" >> $A/summary.txt
  (cd $O && DEVICES=$3 VBS="0 1 3" GENIUS_JOBS=3 GENIUS_TIMEOUT=20000 python3 /home/chris/Open_TCAD/$D/electrical_run.py > run.log 2>&1
   DEVICES=$3 TARGETS=/home/chris/Open_TCAD/decks/ucbcmos161/targets.json GATE_L=2.0 python3 /home/chris/Open_TCAD/$D/electrical_analyze.py > analyze.log 2>&1)
  echo "$1 done $(date +%H:%M): $(grep -A4 Vt_vs_Vbs $O/analyze.log | tr -d '\n ')" >> $A/summary.txt
}
one nmos_L2 nmos_L2 nmos &
one pmos_L2 pmos_L2_base_noact pmos &
wait; echo "qm all done $(date +%H:%M)" >> $A/summary.txt
