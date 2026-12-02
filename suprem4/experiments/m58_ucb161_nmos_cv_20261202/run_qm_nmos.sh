#!/bin/bash
# m58 part 3b: NMOS L = 2 um with van Dort QM, Genius rebuilt with tol 1 meV, relaxation 0.5, max 8 outer iterations.
A=/home/chris/Open_TCAD/suprem4/experiments/m58_ucb161_nmos_cv_20261202
M=/home/chris/Open_TCAD/suprem4/experiments/m56_ucb161_long_channel_20261202
cd /home/chris/Open_TCAD; D=decks/ucbcmos180; G=suprem4/experiments/rit_electrical_20261116/genius_runtime
export GENIUS_VANDORT=1
O=$A/qm_nmos_L2; mkdir -p $O/export; cp -r $M/nmos_L2/elec/export/nmos $O/export/
(cd $O/export/nmos && env -u DISPLAY GENIUS_DIR=/home/chris/Open_TCAD/$G OMP_NUM_THREADS=1 HWLOC_COMPONENTS=-gl timeout 3000 /home/chris/Open_TCAD/$G/bin/genius.LINUX -i equilibrium.in > eq.log 2>&1)
echo "qm_nmos_L2 (tol 1 meV) sweeps started $(date +%H:%M)" >> $A/summary.txt
(cd $O && DEVICES=nmos VBS="0 1 3" GENIUS_JOBS=3 GENIUS_TIMEOUT=20000 python3 /home/chris/Open_TCAD/$D/electrical_run.py > run.log 2>&1
 DEVICES=nmos TARGETS=/home/chris/Open_TCAD/decks/ucbcmos161/targets.json GATE_L=2.0 python3 /home/chris/Open_TCAD/$D/electrical_analyze.py > analyze.log 2>&1)
echo "qm_nmos_L2 done $(date +%H:%M): $(grep -A4 Vt_vs_Vbs $O/analyze.log | tr -d '\n ')" >> $A/summary.txt
