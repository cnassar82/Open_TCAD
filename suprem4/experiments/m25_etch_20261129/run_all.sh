#!/bin/bash
# Etch rewrite check (2026-11-29): all six flows from scratch on native64_ask0hyxl (exact band triangulation in polygon etch) with the m24 decks and implant model, then electricals as m24.
# with every implant at 7 deg tilt / 30 deg rotation and dual Pearson where the tables cover it
# (decks/implant_model.py), then the same electricals as m22 (UCB QF 1e10, SubCmos QF 0) and
# m23 (AdvCmos dual poly, QF 5e11).  Baselines: m22_full_20261129, m23_advcmos_20261129.
A=/home/chris/Open_TCAD/suprem4/experiments/m25_etch_20261129
B=/home/chris/Open_TCAD/suprem4/build/native64_ask0hyxl/src/suprem4
E=/home/chris/Open_TCAD/suprem4/experiments
export SUPREM4_GEOMETRY_CORE=1 SUPREM4_PROFILE=1
flow() {   # case device
  local c=$1 dev=$2 out=$A/$1_$2
  mkdir -p /dev/shm/m25_$1_$2 $out
  ( declare -A seen; while [ ! -f $out/done ]; do for f in $out/$dev/*.str; do [ -e "$f" ] || continue; [ -n "${seen[$f]}" ] && continue; seen[$f]=1; echo "$(date +%s) $(basename $f .str)" >> $out/checkpoints.txt; done; sleep 2; done ) &
  echo "$(date +%s) start" >> $out/checkpoints.txt
  case $c in
    ucb) (cd /home/chris/Open_TCAD/decks/ucbcmos2000 && SUPREM4_CORE_TMP=/dev/shm/m25_$1_$2 nice python3 run.py --binary $B --devices $dev --output $out --timeout 60000 > $out/runner.log 2>&1);;
    subcmos) (cd /home/chris/Open_TCAD/decks/subcmos2014 && SUPREM4_CORE_TMP=/dev/shm/m25_$1_$2 nice python3 run.py --binary $B --devices $dev --deck-dir $A/subcmos_decks --output $out --timeout 60000 --jobs 1 > $out/runner.log 2>&1);;
    advcmos) (cd /home/chris/Open_TCAD/decks/advcmos2014 && SUPREM4_CORE_TMP=/dev/shm/m25_$1_$2 nice python3 run.py --binary $B --devices $dev --output $out --timeout 60000 --jobs 1 > $out/runner.log 2>&1);;
  esac
  local rc=$?
  sleep 3; for f in $out/$dev/*.str; do grep -q " $(basename $f .str)$" $out/checkpoints.txt || echo "$(date +%s) $(basename $f .str)" >> $out/checkpoints.txt; done
  echo "$(date +%s) end rc=$rc" >> $out/checkpoints.txt
  touch $out/done
  return $rc
}
complete() {   # case device -> 0 when metal1 exists, no real panic and no line-start ERROR
  local L=$A/$1_$2/$2/suprem4.log
  [ -f $A/$1_$2/$2/metal1.str ] || return 1
  grep -q "suprem4 panic:" $L && return 1
  grep -q "^ERROR" $L && return 1
  return 0
}
ucb_elec() {
  local O=$A/ucb_electrical
  mkdir -p $O/process/nmos $O/process/pmos
  cp $A/ucb_nmos/nmos/metal1.str $O/process/nmos/; cp $A/ucb_pmos/pmos/metal1.str $O/process/pmos/
  (cd /home/chris/Open_TCAD/decks/ucbcmos2000 && python3 prepare_electrical.py --process-results $O/process --output $O/export --qf 1e10) > $O/prepare.log 2>&1 || { echo "ucb export failed" >> $A/summary.txt; return 1; }
  cp $E/ucb_electrical_20261128/qf1e10/run.py $E/ucb_electrical_20261128/qf1e10/analyze.py $O/
  (cd $O && python3 run.py > run.log 2>&1 && python3 run.py body2 > run_body2.log 2>&1; python3 analyze.py > analyze.log 2>&1)
}
subcmos_elec() {
  local O=$A/subcmos_electrical
  mkdir -p $O/process/nmos $O/process/pmos
  cp $A/subcmos_nmos/nmos/metal1.str $O/process/nmos/; cp $A/subcmos_pmos/pmos/metal1.str $O/process/pmos/
  cp $E/m16g_electrical_20261128/subcmos/run.py $E/m16g_electrical_20261128/subcmos/analyze.py $O/
  (cd $O && python3 run.py > run.log 2>&1; python3 analyze.py > analyze.log 2>&1)
}
advcmos_elec() {
  local O=$A/advcmos_electrical
  mkdir -p $O/process/nmos $O/process/pmos
  cp $A/advcmos_nmos/nmos/metal1.str $O/process/nmos/; cp $A/advcmos_pmos/pmos/metal1.str $O/process/pmos/
  cp $E/m23_advcmos_20261129/electrical/run.py $E/m23_advcmos_20261129/electrical/analyze.py $O/
  (cd $O && python3 run.py > run.log 2>&1; python3 analyze.py > analyze.log 2>&1)
}
for c in ucb subcmos advcmos; do for d in nmos pmos; do ( flow $c $d; echo $? > $A/${c}_$d.rc; echo "$c $d flow ended rc=$(cat $A/${c}_$d.rc) $(date +%H:%M)" >> $A/summary.txt ) & done; done
for c in ucb subcmos advcmos; do
  ( while [ ! -f $A/${c}_nmos.rc ] || [ ! -f $A/${c}_pmos.rc ]; do sleep 30; done
    if complete $c nmos && complete $c pmos; then echo "$c electricals started $(date +%H:%M)" >> $A/summary.txt; ${c}_elec; echo "$c electricals done $(date +%H:%M)" >> $A/summary.txt
    else echo "$c electricals NOT started: a flow failed $(date +%H:%M)" >> $A/summary.txt; fi ) &
done
wait
echo "all done $(date +%H:%M)" >> $A/summary.txt
