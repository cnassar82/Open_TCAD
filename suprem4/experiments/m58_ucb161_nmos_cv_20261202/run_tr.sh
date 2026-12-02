#!/bin/bash
# m58 part 2: NMOS L = 2 um transistor (m56 silicide.str) with acceptor interface traps, uniform Dit from Ei to Ei+0.5 eV.
A=/home/chris/Open_TCAD/suprem4/experiments/m58_ucb161_nmos_cv_20261202
S=/home/chris/Open_TCAD/suprem4/experiments/m56_ucb161_long_channel_20261202/nmos_L2/tr/nmos/silicide.str
cd /home/chris/Open_TCAD
D=decks/ucbcmos180; G=suprem4/experiments/rit_electrical_20261116/genius_runtime
one() {   # name dit
  O=$A/tr_$1; mkdir -p $O/process/nmos; cp $S $O/process/nmos/
  (cd $D && python3 prepare_electrical.py --process-results $O/process --output $O/export --devices nmos --checkpoint silicide --poly-gate semiconductor --contact-res nmos=198 --dit-acceptor $2 0 0.5) > $O/prepare.log 2>&1 || { echo "$1 export failed" >> $A/summary.txt; return; }
  (cd $O/export/nmos && env -u DISPLAY GENIUS_DIR=/home/chris/Open_TCAD/$G OMP_NUM_THREADS=1 HWLOC_COMPONENTS=-gl timeout 3000 /home/chris/Open_TCAD/$G/bin/genius.LINUX -i equilibrium.in > eq.log 2>&1)
  grep -q DIVERGED $O/export/nmos/eq.log && { echo "$1 equilibrium DIVERGED" >> $A/summary.txt; return; }
  echo "$1 sweeps started $(date +%H:%M)" >> $A/summary.txt
  (cd $O && DEVICES=nmos VBS="0 1 3" GENIUS_JOBS=3 GENIUS_TIMEOUT=20000 python3 /home/chris/Open_TCAD/$D/electrical_run.py > run.log 2>&1
   DEVICES=nmos TARGETS=/home/chris/Open_TCAD/decks/ucbcmos161/targets.json GATE_L=2.0 python3 /home/chris/Open_TCAD/$D/electrical_analyze.py > analyze.log 2>&1)
  echo "$1 done $(date +%H:%M): $(grep -A4 Vt_vs_Vbs $O/analyze.log | tr -d '\n ')" >> $A/summary.txt
}
echo "tr start $(date +%H:%M)" >> $A/summary.txt
one dit5e11 5e11 &
one dit1e12 1e12 &
wait
echo "tr all done $(date +%H:%M)" >> $A/summary.txt
