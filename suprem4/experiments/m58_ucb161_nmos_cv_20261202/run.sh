#!/bin/bash
# m58: NMOS C-V column (Fig. 10) with the m56 deck (build 7238879-dirty_5, 72 min screen) to split the
# -88 mV long-channel NMOS Vt offset into flat-band / surface doping / inversion (Dit) terms.
A=/home/chris/Open_TCAD/suprem4/experiments/m58_ucb161_nmos_cv_20261202
BIN=/home/chris/Open_TCAD/suprem4/build/native64_20261202_7238879-dirty_5/src/suprem4
cd /home/chris/Open_TCAD
CMOS161_SCREEN_OX_MIN=72 python3 decks/ucbcmos161/run.py --binary $BIN --layout cv --devices nmos --output $A/cv --timeout 6000 > $A/process.log 2>&1
python3 decks/ucbcmos161/cv.py $A/cv --devices nmos > $A/cv_genius.log 2>&1
echo "done $(date +%H:%M)" >> $A/process.log
