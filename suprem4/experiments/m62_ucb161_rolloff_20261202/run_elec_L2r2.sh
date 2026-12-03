#!/bin/bash
# m62 L = 2 um electrical rerun with van Dort restricted to |net doping| < 1e19 (genius ddm_solver.cc, 2026-12-02):
# the first run's outer loop oscillated at a source corner (2.009, 0.1635) um and hit maxit at every bias.
A=/home/chris/Open_TCAD/suprem4/experiments/m62_ucb161_rolloff_20261202
cd /home/chris/Open_TCAD; D=decks/ucbcmos180
R=$A/L2_dual; O=$R/elec_r2; rm -rf $O; mkdir -p $O/process/pmos; cp $R/tr/pmos/silicide.str $O/process/pmos/
(cd $D && python3 prepare_electrical.py --process-results $O/process --output $O/export --devices pmos --checkpoint silicide --poly-gate semiconductor --contact-res pmos=40) > $O/prepare.log 2>&1 || { echo "L2 r2 prepare FAILED" >> $A/summary.txt; exit 1; }
(cd $O && GENIUS_VANDORT=1 DEVICES=pmos VBS="0 1 3" GENIUS_JOBS=3 GENIUS_TIMEOUT=20000 python3 /home/chris/Open_TCAD/$D/electrical_run.py > run.log 2>&1
 DEVICES=pmos TARGETS=/home/chris/Open_TCAD/decks/ucbcmos161/targets.json GATE_L=2.0 python3 /home/chris/Open_TCAD/$D/electrical_analyze.py > analyze.log 2>&1)
echo "L2_dual r2 elec done $(date +%H:%M)" >> $A/summary.txt
