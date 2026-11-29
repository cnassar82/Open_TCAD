#!/bin/bash
# The runner failed AdvCmos PMOS on a recovered core diagnostic ("geometry pass: error: ...",
# matched case-insensitively; reworded in the core after this run started).  Electricals run
# when both flows have metal1, no real panic and no line-start ERROR.
A=/home/chris/Open_TCAD/suprem4/experiments/m23_advcmos_20261129
while [ ! -f $A/nmos.rc ] || [ ! -f $A/pmos.rc ]; do sleep 30; done
sleep 20
grep -q "advcmos electricals done" $A/summary.txt && exit 0
ok=1
for d in nmos pmos; do
  L=$A/$d/$d/suprem4.log
  [ -f $A/$d/$d/metal1.str ] || ok=0
  grep -q "suprem4 panic:" $L && ok=0
  grep -q "^ERROR" $L && ok=0
done
if [ $ok = 1 ]; then
  echo "advcmos electricals started (flows complete; only recovered core diagnostics) $(date +%H:%M)" >> $A/summary.txt
  O=$A/electrical; mkdir -p $O/process/nmos $O/process/pmos
  cp $A/nmos/nmos/metal1.str $O/process/nmos/; cp $A/pmos/pmos/metal1.str $O/process/pmos/
  (cd $O && python3 run.py > run.log 2>&1; python3 analyze.py > analyze.log 2>&1)
  echo "advcmos electricals done $(date +%H:%M)" >> $A/summary.txt
else
  echo "advcmos electricals not started: a real failure $(date +%H:%M)" >> $A/summary.txt
fi
