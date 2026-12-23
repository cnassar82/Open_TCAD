#!/bin/bash
# Tilted / rotated / dual-Pearson implant tests (doc/implant_tilt.md).
# usage: run_implant_tilt.sh SUPREM4_BINARY      (runs in a scratch copy of this folder)
# Checks: dose conservation (bare Si 0-60 deg, 10 nm screen oxide 0-60 deg, poly gate),
# +-30 deg mirror symmetry, rotation invariance of the vertical moments and their TRIM
# tilt ratios, and dual-Pearson dose in a 0.2 um strip.  Exit 1 on any failure.
set -u
S4=$(readlink -f "$1")
SRC=$(cd "$(dirname "$0")" && pwd)
D=$(readlink -f "$SRC/../../data")
export SUP4KEYFILE=$D/suprem.uk KEYFILE=$D/suprem.uk SUP4MODELRC=$D/modelrc SUP4IMPDATA=$D/sup4gs.imp IMPFILE=$D/sup4gs.imp
export PYTHONPATH=$(dirname "$SRC")${PYTHONPATH:+:$PYTHONPATH}   # inventory_audit
W=$(mktemp -d); cp "$SRC"/*.in "$SRC"/*.py "$W"/; cd "$W"
fail=0
check() { # label value lo hi
    if python3 -c "import sys; v=float('$2'); sys.exit(0 if $3 <= v <= $4 else 1)"; then echo "  ok    $1 = $2"
    else echo "  FAIL  $1 = $2 (want $3 .. $4)"; fail=1; fi; }
tot() { python3 dose.py $1 $2 10 ${3:-} | awk '{print $3}'; }
run() { "$S4" $1.in > $1.log 2>&1 || { echo "  FAIL  $1 did not run"; fail=1; }; }

echo "== bare Si, As 30 keV 1e15 cm-2"
for a in 0 7 30 45 60; do run f$a; check "dose tilt $a" "$(tot flat_$a.str s2)" 0.998e15 1.002e15; done
echo "== 10 nm screen oxide (oxide + Si)"
for a in 0 30 45 60; do run scr_a$a; o=$(tot scr_a$a.str s2 1); s=$(tot scr_a$a.str s2 3)
    check "dose tilt $a" "$(python3 -c "print($o+$s)")" 0.998e15 1.002e15; done
echo "== rotation at 30 deg tilt: vertical Rp / dRp relative to normal incidence (TRIM 0.866 / 0.947)"
for r in 0 45 90; do run rot$r; done; run rotn
python3 mom.py rot_n rot_0 rot_45 rot_90 > mom.txt
read rp0 s0 <<< "$(awk '/rot_n/{print $5, $7}' mom.txt)"
for r in 0 45 90; do read rp s <<< "$(awk -v t=rot_$r '$1==t{print $5, $7}' mom.txt)"
    check "Rp ratio rot $r" "$(python3 -c "print($rp/$rp0)")" 0.856 0.876
    check "dRp ratio rot $r" "$(python3 -c "print($s/$s0)")" 0.93 0.96; done
echo "== poly gate on 10 nm oxide (geometry core mesh)"
export SUPREM4_CORE_TMP=$W/core; mkdir -p $W/core
for f in g_0 g_p30 g_m30; do run $f; done
gt() { python3 -c "print($(tot $1.str s2 1)+$(tot $1.str s2 3)+$(tot $1.str s2 4))"; }
# the rest leaves through the side walls of the gate: 0.9919 and 0.983 also with 2.5 nm elements
check "dose 0 deg" "$(gt g_0)" 0.990e15 0.994e15
check "dose +30 deg" "$(gt g_p30)" 0.981e15 0.985e15
check "dose -30 / +30" "$(python3 -c "print($(gt g_m30)/$(gt g_p30))")" 0.995 1.005
check "poly -30 / +30" "$(python3 -c "print($(tot g_m30.str s2 4)/$(tot g_p30.str s2 4))")" 0.99 1.01
echo "== dual Pearson (Tasch B / BF2) in a 0.2 um strip, 7 deg, rotation 30"
for f in tasch_b35_2e13 tasch_b35_1e16 tasch_bf65_5e14; do run $f; done
check "B 2e13" "$(tot tasch_b35_2e13.str s5)" 1.998e13 2.002e13
check "B 1e16" "$(tot tasch_b35_1e16.str s5)" 0.998e16 1.002e16
check "BF2 5e14" "$(tot tasch_bf65_5e14.str s5)" 4.99e14 5.01e14
rm -rf "$W"
[ $fail = 0 ] && echo "ALL PASS" || echo "FAILURES"
exit $fail
