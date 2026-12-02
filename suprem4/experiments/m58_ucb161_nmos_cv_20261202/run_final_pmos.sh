#!/bin/bash
# m58 part 5: NMOS L = 2 um, full process with n-well dose 9.3e12 (measured well Rs 770 vs 717 ohm/sq), electricals with van Dort QM.
A=/home/chris/Open_TCAD/suprem4/experiments/m58_ucb161_nmos_cv_20261202
BIN=/home/chris/Open_TCAD/suprem4/build/native64_20261202_7238879-dirty_5/src/suprem4
cd /home/chris/Open_TCAD; D=decks/ucbcmos180; G=suprem4/experiments/rit_electrical_20261116/genius_runtime
R=$A/final_pmos_L2
echo "final_pmos_L2 process start $(date +%H:%M)" >> $A/summary.txt
CMOS161_EXTRA="boron silicon act.tau.0=0" CMOS161_NWELL_DOSE=9.3e12 CMOS161_SCREEN_OX_MIN=72 CMOS161_GATE_L=2.0 python3 decks/ucbcmos161/run.py --binary $BIN --devices pmos --output $R/tr --timeout 40000 > $R.process.log 2>&1
echo "final_pmos_L2 process done $(date +%H:%M): $(tr '\n' ' ' < $R.process.log)" >> $A/summary.txt
[ -f $R/tr/pmos/silicide.str ] || exit 1
O=$R/elec; mkdir -p $O/process/pmos; cp $R/tr/pmos/silicide.str $O/process/pmos/
(cd $D && python3 prepare_electrical.py --process-results $O/process --output $O/export --devices pmos --checkpoint silicide --poly-gate semiconductor --contact-res pmos=40) > $O/prepare.log 2>&1 || exit 1
export GENIUS_VANDORT=1
(cd $O/export/pmos && env -u DISPLAY GENIUS_DIR=/home/chris/Open_TCAD/$G OMP_NUM_THREADS=1 HWLOC_COMPONENTS=-gl timeout 3000 /home/chris/Open_TCAD/$G/bin/genius.LINUX -i equilibrium.in > eq.log 2>&1)
echo "final_pmos_L2 sweeps started $(date +%H:%M)" >> $A/summary.txt
(cd $O && DEVICES=pmos VBS="0 1 3" GENIUS_JOBS=3 GENIUS_TIMEOUT=20000 python3 /home/chris/Open_TCAD/$D/electrical_run.py > run.log 2>&1
 DEVICES=pmos TARGETS=/home/chris/Open_TCAD/decks/ucbcmos161/targets.json GATE_L=2.0 python3 /home/chris/Open_TCAD/$D/electrical_analyze.py > analyze.log 2>&1)
echo "final_pmos_L2 done $(date +%H:%M): $(grep -A4 Vt_vs_Vbs $O/analyze.log | tr -d '\n ')" >> $A/summary.txt
