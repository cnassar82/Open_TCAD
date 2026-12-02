#!/bin/bash
# m59 part 3: PMOS with the P interface trap at trap.max = 1e14 (1D: removes 2.9e11 cm-2 from the top 0.3 um),
# van Dort QM in Genius.  L = 2 um calibrates, L = 0.4 um validates (Table 8 Vt -0.57 V, gamma 0.33/0.31).
A=/home/chris/Open_TCAD/suprem4/experiments/m59_ucb161_well_1d_20261202
BIN=/home/chris/Open_TCAD/suprem4/build/native64_20261202_7238879-dirty_5/src/suprem4
cd /home/chris/Open_TCAD; D=decks/ucbcmos180; G=suprem4/experiments/rit_electrical_20261116/genius_runtime
one() {  # L
  R=$A/pmos_trap1e14_L$1; mkdir -p $R
  echo "L=$1 process start $(date +%H:%M)" >> $A/summary.txt
  CMOS161_EXTRA="boron silicon act.tau.0=0;phosphorus silicon trap.max=1e14 trap.h.0=0.715 trap.h.E=1.75 trap.r.0=4e-3 trap.r.E=0.37" CMOS161_SCREEN_OX_MIN=72 CMOS161_POLY_ACT="phosphorus=9e18" CMOS161_GATE_L=$1 python3 decks/ucbcmos161/run.py --binary $BIN --devices pmos --output $R/tr --timeout 40000 > $R/process.log 2>&1
  echo "L=$1 process done $(date +%H:%M): $(tr '\n' ' ' < $R/process.log)" >> $A/summary.txt
  [ -f $R/tr/pmos/silicide.str ] || return
  O=$R/elec; mkdir -p $O/process/pmos; cp $R/tr/pmos/silicide.str $O/process/pmos/
  (cd $D && python3 prepare_electrical.py --process-results $O/process --output $O/export --devices pmos --checkpoint silicide --poly-gate semiconductor --contact-res pmos=40) > $O/prepare.log 2>&1 || return
  (cd $O/export/pmos && GENIUS_VANDORT=1 env -u DISPLAY GENIUS_DIR=/home/chris/Open_TCAD/$G OMP_NUM_THREADS=1 HWLOC_COMPONENTS=-gl timeout 3000 /home/chris/Open_TCAD/$G/bin/genius.LINUX -i equilibrium.in > eq.log 2>&1)
  (cd $O && GENIUS_VANDORT=1 DEVICES=pmos VBS="0 1 3" GENIUS_JOBS=3 GENIUS_TIMEOUT=20000 python3 /home/chris/Open_TCAD/$D/electrical_run.py > run.log 2>&1
   DEVICES=pmos TARGETS=/home/chris/Open_TCAD/decks/ucbcmos161/targets.json GATE_L=$1 python3 /home/chris/Open_TCAD/$D/electrical_analyze.py > analyze.log 2>&1)
  echo "L=$1 done $(date +%H:%M): $(grep -A4 Vt_vs_Vbs $O/analyze.log | tr -d '\n ') $(grep -E '"gamma[12]"' $O/analyze.log | head -2 | tr -d '\n ')" >> $A/summary.txt
}
one 2.0 & one 0.4 & wait
echo "all done $(date +%H:%M)" >> $A/summary.txt
