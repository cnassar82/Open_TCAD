#!/bin/bash
# AdvCmos PMOS rerun on native64_91u30pqs (etch: slits below the resolution go back to the
# etched material).  The first PMOS run's LDD resist etch fell back, the mesh was regenerated
# 16k -> 25k and compounded to 60k points (98 min).  Electricals in advcmos_electrical_rerun
# (NMOS from advcmos_nmos, which ran on native64_4xgz4e6q).
A=/home/chris/Open_TCAD/suprem4/experiments/m24_implant_20261129
B=/home/chris/Open_TCAD/suprem4/build/native64_91u30pqs/src/suprem4
E=/home/chris/Open_TCAD/suprem4/experiments
export SUPREM4_GEOMETRY_CORE=1 SUPREM4_PROFILE=1
out=$A/advcmos_pmos_rerun; dev=pmos
mkdir -p /dev/shm/m24_advcmos_pmos2 $out
( declare -A seen; while [ ! -f $out/done ]; do for f in $out/$dev/*.str; do [ -e "$f" ] || continue; [ -n "${seen[$f]}" ] && continue; seen[$f]=1; echo "$(date +%s) $(basename $f .str)" >> $out/checkpoints.txt; done; sleep 2; done ) &
echo "$(date +%s) start" >> $out/checkpoints.txt
(cd /home/chris/Open_TCAD/decks/advcmos2014 && SUPREM4_CORE_TMP=/dev/shm/m24_advcmos_pmos2 nice python3 run.py --binary $B --devices $dev --output $out --timeout 60000 --jobs 1 > $out/runner.log 2>&1)
rc=$?
sleep 3; for f in $out/$dev/*.str; do grep -q " $(basename $f .str)$" $out/checkpoints.txt || echo "$(date +%s) $(basename $f .str)" >> $out/checkpoints.txt; done
echo "$(date +%s) end rc=$rc" >> $out/checkpoints.txt; touch $out/done
echo "advcmos pmos (rerun, native64_91u30pqs) flow ended rc=$rc $(date +%H:%M)" >> $A/summary.txt
if [ $rc = 0 ]; then
  O=$A/advcmos_electrical_rerun; mkdir -p $O/process/nmos $O/process/pmos
  cp $A/advcmos_nmos/nmos/metal1.str $O/process/nmos/; cp $out/pmos/metal1.str $O/process/pmos/
  cp $E/m23_advcmos_20261129/electrical/run.py $E/m23_advcmos_20261129/electrical/analyze.py $O/
  (cd $O && python3 run.py > run.log 2>&1; python3 analyze.py > analyze.log 2>&1)
  echo "advcmos electricals (rerun) done $(date +%H:%M)" >> $A/summary.txt
fi
