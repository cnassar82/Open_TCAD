#!/bin/bash
# CMOS161 electricals (after decks/ucbcmos161/run.py): Genius export with the CMOS180 tooling
# m36: SUPREM poly activation limit (phosphorus act.poly=1.6e19) and a semiconductor (depleting) poly gate
# (Al + TiSi2 source/drain, poly + TiSi2 gate, n+ 4.17 / p+ 5.29 eV, QF 1e10, Lucent, Boltzmann),
# from silicide.str (no PSG/metal; S/D silicide electrodes); Table 8 sweeps at |Vbs| = 0-3 V and Id-Vd at |Vg| = 1-4 V, L = 0.4 um drawn.
A=/home/chris/Open_TCAD/suprem4/experiments/m36_ucb161_polyact_20261130/tr
D=/home/chris/Open_TCAD/decks/ucbcmos180
G=/home/chris/Open_TCAD/suprem4/experiments/rit_electrical_20261116/genius_runtime
one() {
  d=$1; O=$A/elec_$d; mkdir -p $O/process/$d; cp $A/$d/silicide.str $O/process/$d/ || { echo "$d no silicide" >> $A/summary.txt; return; }
  (cd $D && python3 prepare_electrical.py --process-results $O/process --output $O/export --devices $d --checkpoint silicide --poly-gate semiconductor) > $O/prepare.log 2>&1 || { echo "$d export failed" >> $A/summary.txt; return; }
  (cd $O/export/$d && env -u DISPLAY GENIUS_DIR=$G OMP_NUM_THREADS=1 HWLOC_COMPONENTS=-gl timeout 3000 $G/bin/genius.LINUX -i equilibrium.in > eq.log 2>&1)
  if grep -q DIVERGED $O/export/$d/eq.log; then echo "$d equilibrium DIVERGED $(date +%H:%M)" >> $A/summary.txt; return; fi
  echo "$d equilibrium ok, sweeps started $(date +%H:%M)" >> $A/summary.txt
  (cd $O && DEVICES=$d VBS="0 1 2 3" IDVD_VG="1 2 3 4" GENIUS_JOBS=5 GENIUS_TIMEOUT=20000 python3 $D/electrical_run.py > run.log 2>&1
   DEVICES=$d TARGETS=/home/chris/Open_TCAD/decks/ucbcmos161/targets.json GATE_L=0.4 python3 $D/electrical_analyze.py > analyze.log 2>&1)
  echo "$d electricals done $(date +%H:%M)" >> $A/summary.txt
}
# the flow ends at the silicide (2026-11-30): start when both silicide checkpoints exist, then stop
# the PSG / contact / metal steps of the running decks
while [ ! -f $A/results.json ]; do sleep 30; done
echo "process done (silicide) $(date +%H:%M)" >> $A/summary.txt
for d in nmos pmos; do one $d & done; wait
echo "all done $(date +%H:%M)" >> $A/summary.txt
