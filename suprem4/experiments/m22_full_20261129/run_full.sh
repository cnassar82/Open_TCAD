#!/bin/bash
# Full run from scratch on native64_ti7vvjmz (all audit fixes + native film >= 20 A, recovered-panic message): four flows with the audit
# profile and checkpoint timestamps, then electricals per process when both devices pass:
# UCB (App. B sweeps, QF 1e10) and SubCmos (RIT sweeps, QF 0).
A=/home/chris/Open_TCAD/suprem4/experiments/m22_full_20261129
B=/home/chris/Open_TCAD/suprem4/build/native64_ti7vvjmz/src/suprem4
F=/home/chris/Open_TCAD/suprem4/experiments/m16g_flows_20261128
E=/home/chris/Open_TCAD/suprem4/experiments
export SUPREM4_GEOMETRY_CORE=1 SUPREM4_PROFILE=1
flow() {   # case device
  local c=$1 dev=$2 out=$A/$1_$2
  mkdir -p /dev/shm/m22_$1_$2 $out
  ( declare -A seen; while [ ! -f $out/done ]; do for f in $out/$dev/*.str; do [ -e "$f" ] || continue; [ -n "${seen[$f]}" ] && continue; seen[$f]=1; echo "$(date +%s) $(basename $f .str)" >> $out/checkpoints.txt; done; sleep 2; done ) &
  echo "$(date +%s) start" >> $out/checkpoints.txt
  if [ $c = ucb ]; then
    (cd /home/chris/Open_TCAD/decks/ucbcmos2000 && SUPREM4_CORE_TMP=/dev/shm/m22_$1_$2 nice python3 run.py --binary $B --devices $dev --output $out --timeout 60000 > $out/runner.log 2>&1)
  else
    (cd /home/chris/Open_TCAD/decks/subcmos2014 && SUPREM4_CORE_TMP=/dev/shm/m22_$1_$2 nice python3 run.py --binary $B --devices $dev --deck-dir $F/decks --output $out --timeout 60000 --jobs 1 > $out/runner.log 2>&1)
  fi
  local rc=$?
  echo "$(date +%s) end rc=$rc" >> $out/checkpoints.txt
  touch $out/done
  return $rc
}
ucb_elec() {
  local O=$A/ucb_electrical
  mkdir -p $O/process/nmos $O/process/pmos
  cp $A/ucb_nmos/nmos/metal1.str $O/process/nmos/; cp $A/ucb_pmos/pmos/metal1.str $O/process/pmos/
  (cd /home/chris/Open_TCAD/decks/ucbcmos2000 && python3 prepare_electrical.py --process-results $O/process --output $O/export --qf 1e10) > $O/prepare.log 2>&1 || { echo "ucb export failed" >> $A/summary.txt; return 1; }
  cp $E/ucb_electrical_20261128/qf1e10/run.py $E/ucb_electrical_20261128/qf1e10/analyze.py $O/
  (cd $O && python3 run.py > run.log 2>&1 && python3 run.py body2 > run_body2.log 2>&1; python3 analyze.py > analyze.log 2>&1)
  echo "ucb electricals done $(date +%H:%M)" >> $A/summary.txt
}
sub_elec() {
  local O=$A/subcmos_electrical
  mkdir -p $O/process/nmos $O/process/pmos
  cp $A/subcmos_nmos/nmos/metal1.str $O/process/nmos/; cp $A/subcmos_pmos/pmos/metal1.str $O/process/pmos/
  cp $E/m16g_electrical_20261128/subcmos/run.py $E/m16g_electrical_20261128/subcmos/analyze.py $O/
  (cd $O && python3 run.py > run.log 2>&1; python3 analyze.py > analyze.log 2>&1)
  echo "subcmos electricals done $(date +%H:%M)" >> $A/summary.txt
}
( flow ucb nmos; echo $? > $A/ucb_nmos.rc ) &
( flow ucb pmos; echo $? > $A/ucb_pmos.rc ) &
( flow subcmos nmos; echo $? > $A/subcmos_nmos.rc ) &
( flow subcmos pmos; echo $? > $A/subcmos_pmos.rc ) &
# electricals when both devices of a process passed
( while [ ! -f $A/ucb_nmos.rc ] || [ ! -f $A/ucb_pmos.rc ]; do sleep 30; done
  if [ "$(cat $A/ucb_nmos.rc)$(cat $A/ucb_pmos.rc)" = "00" ]; then ucb_elec; else echo "ucb electricals skipped: a flow failed $(date +%H:%M)" >> $A/summary.txt; fi ) &
( while [ ! -f $A/subcmos_nmos.rc ] || [ ! -f $A/subcmos_pmos.rc ]; do sleep 30; done
  if [ "$(cat $A/subcmos_nmos.rc)$(cat $A/subcmos_pmos.rc)" = "00" ]; then sub_elec; else echo "subcmos electricals skipped: a flow failed $(date +%H:%M)" >> $A/summary.txt; fi ) &
wait
echo "all done $(date +%H:%M)" >> $A/summary.txt
