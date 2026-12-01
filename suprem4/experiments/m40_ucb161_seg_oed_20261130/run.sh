#!/bin/bash
# CMOS161 transistors with literature boron segregation (m(1100 C) = 0.25, Fair & Tsai) and oxidation-
# enhanced diffusion (method two.dim, interstitial injection 0.3x default); poly act.poly 1.6e19.
# Electricals as m36 (Lucent, depleting poly gate, no contact resistance) for a like-for-like Vt / gamma.
A=/home/chris/Open_TCAD/suprem4/experiments/m40_ucb161_seg_oed_20261130
cd /home/chris/Open_TCAD
export CMOS161_METHOD=two.dim
export CMOS161_EXTRA="boron silicon /oxide Seg.0=547 Seg.E=0.91; boron poly /oxide Seg.0=547 Seg.E=0.91; interst sili /oxi theta.0=0.591 theta.E=0.5481"
python3 decks/ucbcmos161/run.py --output $A/tr --timeout 30000 > $A/tr.log 2>&1
echo "process $(date +%H:%M): $(cat $A/tr.log | tr '\n' ' ')" >> $A/summary.txt
D=decks/ucbcmos180; G=suprem4/experiments/rit_electrical_20261116/genius_runtime
one() {
  d=$1; O=$A/elec_$d; mkdir -p $O/process/$d; cp $A/tr/$d/silicide.str $O/process/$d/ || return
  (cd $D && python3 prepare_electrical.py --process-results $O/process --output $O/export --devices $d --checkpoint silicide --poly-gate semiconductor) > $O/prepare.log 2>&1 || { echo "$d export failed" >> $A/summary.txt; return; }
  (cd $O/export/$d && env -u DISPLAY GENIUS_DIR=/home/chris/Open_TCAD/$G OMP_NUM_THREADS=1 HWLOC_COMPONENTS=-gl timeout 3000 /home/chris/Open_TCAD/$G/bin/genius.LINUX -i equilibrium.in > eq.log 2>&1)
  grep -q DIVERGED $O/export/$d/eq.log && { echo "$d equilibrium DIVERGED" >> $A/summary.txt; return; }
  echo "$d sweeps started $(date +%H:%M)" >> $A/summary.txt
  (cd $O && DEVICES=$d VBS="0 1 2 3" GENIUS_JOBS=4 GENIUS_TIMEOUT=20000 python3 /home/chris/Open_TCAD/$D/electrical_run.py > run.log 2>&1
   DEVICES=$d TARGETS=/home/chris/Open_TCAD/decks/ucbcmos161/targets.json GATE_L=0.4 python3 /home/chris/Open_TCAD/$D/electrical_analyze.py > analyze.log 2>&1)
  echo "$d done $(date +%H:%M)" >> $A/summary.txt
}
for d in nmos pmos; do [ -f $A/tr/$d/silicide.str ] && one $d & done; wait
echo "all done $(date +%H:%M)" >> $A/summary.txt
