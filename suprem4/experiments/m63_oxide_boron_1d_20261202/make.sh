#!/bin/bash
# m63: 1D boron transport poly -> 8 nm gate oxide -> Si, 30 min 900 C N2 (CMOS161 TEOS anneal), vs analytic
# (oxide D_B = 3.16e-4 exp(-3.53/kT) = 2.1e-19 cm2/s: sqrt(Dt) = 0.2 nm).  Cases: oxide divisions x layering.
B=/home/chris/Open_TCAD/suprem4; BIN=$B/build/native64_20261202_9661033-dirty/src/suprem4
run() { # name divisions layers
cat > $1.in <<EOD
option quiet
method two.dim
boron silicon /oxide Seg.0=875 Seg.E=0.91
boron poly /oxide Seg.0=875 Seg.E=0.91
line x loc=0 spac=0.05 tag=left
line x loc=0.1 spac=0.05 tag=right
line y loc=0 spac=0.002 tag=top
line y loc=0.1 spac=0.01
line y loc=1 spac=0.1 tag=bottom
region silicon xlo=left xhi=right ylo=top yhi=bottom
boundary exposed xlo=left xhi=right ylo=top yhi=top
boundary backside xlo=left xhi=right ylo=bottom yhi=bottom
initialize phosphorus conc=2e17 orient=100
deposit oxide thick=0.008 divisions=$2
deposit poly thick=0.25 divisions=10 space=0.01
implant bf2 dose=1e14 energy=10 pearson
structure outfile=$1_pre.str
diffuse time=30 temp=900 nitrogen
structure outfile=$1.str
quit
EOD
mkdir -p /dev/shm/m63_$1; SUPREM4_THIN_FILM_LAYERS=$3 SUP4KEYFILE=$B/data/suprem.uk KEYFILE=$B/data/suprem.uk SUP4MODELRC=$B/data/modelrc SUP4IMPDATA=$B/data/sup4gs.imp IMPFILE=$B/data/sup4gs.imp SUPREM4_GEOMETRY_CORE=1 SUPREM4_CORE_TMP=/dev/shm/m63_$1 timeout 900 $BIN $1.in > $1.log 2>&1; echo "$1 exit $?"
}
run d2_off 2 0 & run d16_off 16 0 & run d2_on 2 4 & run d16_on 16 4 & wait
