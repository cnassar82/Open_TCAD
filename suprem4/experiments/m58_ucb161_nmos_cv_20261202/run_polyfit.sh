#!/bin/bash
# m58 part 4: refit phosphorus act.poly on the Fig. 10 inversion branch with van Dort QM on (current deck, 72 min screen).
A=/home/chris/Open_TCAD/suprem4/experiments/m58_ucb161_nmos_cv_20261202
BIN=/home/chris/Open_TCAD/suprem4/build/native64_20261202_7238879-dirty_5/src/suprem4
cd /home/chris/Open_TCAD
one() {
  CMOS161_POLY_ACT="${POLY_EXTRA:+$POLY_EXTRA,}phosphorus=$1" CMOS161_SCREEN_OX_MIN=72 python3 decks/ucbcmos161/run.py --binary $BIN --layout cv --devices nmos --output $A/cvp$1 --timeout 6000 > $A/cvp$1.process.log 2>&1
  GENIUS_VANDORT=1 python3 decks/ucbcmos161/cv.py $A/cvp$1 --devices nmos --tag qm > $A/cvp$1.cv.log 2>&1
  echo "polyfit $1: $(tail -n 1 $A/cvp$1.cv.log)" >> $A/summary.txt
}
for v in "$@"; do one $v & done; wait
