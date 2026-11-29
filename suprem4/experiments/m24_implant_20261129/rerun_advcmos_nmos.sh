#!/bin/bash
# AdvCmos NMOS rerun on native64_4xgz4e6q (core etch stitch repairs: flat triangles and
# T-junctions in any material); same decks and implant model as run_all.sh.
A=/home/chris/Open_TCAD/suprem4/experiments/m24_implant_20261129
B=/home/chris/Open_TCAD/suprem4/build/native64_4xgz4e6q/src/suprem4
export SUPREM4_GEOMETRY_CORE=1 SUPREM4_PROFILE=1
out=$A/advcmos_nmos; dev=nmos
mkdir -p /dev/shm/m24_advcmos_nmos2 $out
( declare -A seen; while [ ! -f $out/done ]; do for f in $out/$dev/*.str; do [ -e "$f" ] || continue; [ -n "${seen[$f]}" ] && continue; seen[$f]=1; echo "$(date +%s) $(basename $f .str)" >> $out/checkpoints.txt; done; sleep 2; done ) &
echo "$(date +%s) start" >> $out/checkpoints.txt
(cd /home/chris/Open_TCAD/decks/advcmos2014 && SUPREM4_CORE_TMP=/dev/shm/m24_advcmos_nmos2 nice python3 run.py --binary $B --devices $dev --output $out --timeout 60000 --jobs 1 > $out/runner.log 2>&1)
rc=$?
sleep 3; for f in $out/$dev/*.str; do grep -q " $(basename $f .str)$" $out/checkpoints.txt || echo "$(date +%s) $(basename $f .str)" >> $out/checkpoints.txt; done
echo "$(date +%s) end rc=$rc" >> $out/checkpoints.txt; touch $out/done
echo $rc > $A/advcmos_nmos.rc
echo "advcmos nmos (rerun) flow ended rc=$rc $(date +%H:%M)" >> $A/summary.txt
