#!/bin/bash
# Etch rewrite check (2026-11-29), one case: AdvCmos PMOS from scratch on native64_j3lfk81q
# (exact band triangulation in polygon etch).  Its previous runs: m24 first run 1 etch
# fallback + regenerations, 60k points, 98 min; m24 rerun 1 fallback + 3 regenerations, 49k.
A=/home/chris/Open_TCAD/suprem4/experiments/m25_etch_20261129
B=/home/chris/Open_TCAD/suprem4/build/native64_j3lfk81q/src/suprem4
export SUPREM4_GEOMETRY_CORE=1 SUPREM4_PROFILE=1
out=$A/advcmos_pmos; dev=pmos
mkdir -p /dev/shm/m25_advcmos_pmos $out
( declare -A seen; while [ ! -f $out/done ]; do for f in $out/$dev/*.str; do [ -e "$f" ] || continue; [ -n "${seen[$f]}" ] && continue; seen[$f]=1; echo "$(date +%s) $(basename $f .str)" >> $out/checkpoints.txt; done; sleep 2; done ) &
echo "$(date +%s) start" >> $out/checkpoints.txt
(cd /home/chris/Open_TCAD/decks/advcmos2014 && SUPREM4_CORE_TMP=/dev/shm/m25_advcmos_pmos nice python3 run.py --binary $B --devices $dev --output $out --timeout 60000 --jobs 1 > $out/runner.log 2>&1)
rc=$?
sleep 3; for f in $out/$dev/*.str; do grep -q " $(basename $f .str)$" $out/checkpoints.txt || echo "$(date +%s) $(basename $f .str)" >> $out/checkpoints.txt; done
echo "$(date +%s) end rc=$rc" >> $out/checkpoints.txt; touch $out/done
echo "advcmos pmos flow ended rc=$rc $(date +%H:%M)" >> $A/summary.txt
