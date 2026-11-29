#!/bin/bash
# AdvCmos2014 from scratch on native64_ti7vvjmz (decks as written), profile + checkpoint times,
# then electricals (dual poly, QF 5e11) when both devices pass.
A=/home/chris/Open_TCAD/suprem4/experiments/m23_advcmos_20261129
B=/home/chris/Open_TCAD/suprem4/build/native64_ti7vvjmz/src/suprem4
export SUPREM4_GEOMETRY_CORE=1 SUPREM4_PROFILE=1
flow() {
  local dev=$1 out=$A/$1
  mkdir -p /dev/shm/m23_$dev $out
  ( declare -A seen; while [ ! -f $out/done ]; do for f in $out/$dev/*.str; do [ -e "$f" ] || continue; [ -n "${seen[$f]}" ] && continue; seen[$f]=1; echo "$(date +%s) $(basename $f .str)" >> $out/checkpoints.txt; done; sleep 2; done ) &
  echo "$(date +%s) start" >> $out/checkpoints.txt
  (cd /home/chris/Open_TCAD/decks/advcmos2014 && SUPREM4_CORE_TMP=/dev/shm/m23_$dev nice python3 run.py --binary $B --devices $dev --output $out --timeout 60000 --jobs 1 > $out/runner.log 2>&1)
  local rc=$?
  sleep 3; for f in $out/$dev/*.str; do grep -q " $(basename $f .str)$" $out/checkpoints.txt || echo "$(date +%s) $(basename $f .str)" >> $out/checkpoints.txt; done
  echo "$(date +%s) end rc=$rc" >> $out/checkpoints.txt; touch $out/done; return $rc
}
( flow nmos; echo $? > $A/nmos.rc ) &
( flow pmos; echo $? > $A/pmos.rc ) &
wait
if [ "$(cat $A/nmos.rc)$(cat $A/pmos.rc)" = "00" ]; then
  O=$A/electrical; mkdir -p $O/process/nmos $O/process/pmos
  cp $A/nmos/nmos/metal1.str $O/process/nmos/; cp $A/pmos/pmos/metal1.str $O/process/pmos/
  (cd $O && python3 run.py > run.log 2>&1; python3 analyze.py > analyze.log 2>&1)
  echo "advcmos electricals done $(date +%H:%M)" >> $A/summary.txt
else
  echo "advcmos electricals skipped: a flow failed $(date +%H:%M)" >> $A/summary.txt
fi
echo "all done $(date +%H:%M)" >> $A/summary.txt
