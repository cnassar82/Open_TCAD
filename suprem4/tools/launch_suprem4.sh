#!/bin/sh
# Launch SUPREM-IV with the model/key/implant files of its build.
#
# Build: build/latest (tools/build_native64.py points it at the newest production build:
# geometry core, AMD ordering, UMFPACK).  SUPREM4_BUILD=<dir> selects another build,
# e.g. SUPREM4_BUILD=build/validated-native64 for the pre-core reference build.
# The geometry core is always on (in a build linked with it).
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
candidate=${SUPREM4_BUILD:-"$root/build/latest"}
case $candidate in /*) ;; *) candidate="$root/$candidate" ;; esac

if [ ! -x "$candidate/src/suprem4" ]; then
    echo "SUPREM: executable is missing: $candidate/src/suprem4" >&2
    echo "SUPREM: build it with: python3 $root/tools/build_native64.py" >&2
    exit 127
fi
for name in suprem.uk modelrc sup4gs.imp; do
    if [ ! -r "$candidate/data/$name" ]; then
        echo "SUPREM: runtime data is missing: $candidate/data/$name" >&2
        exit 127
    fi
done

SUPREM4_HOME=$root
SUP4KEYFILE="$candidate/data/suprem.uk"
# The legacy key reader checks KEYFILE before the path supplied by main().
KEYFILE=$SUP4KEYFILE
SUP4MODELRC="$candidate/data/modelrc"
SUP4IMPDATA="$candidate/data/sup4gs.imp"
IMPFILE=$SUP4IMPDATA
# implant damage table of the same build (SUPREM also finds it beside IMPFILE)
DAMFILE="$candidate/data/sup4gs.dam"
SUP4MANDIR="$root/help"
OMP_WAIT_POLICY=${OMP_WAIT_POLICY:-passive}
OPENBLAS_NUM_THREADS=${OPENBLAS_NUM_THREADS:-1}
export SUPREM4_HOME SUP4KEYFILE KEYFILE SUP4MODELRC SUP4IMPDATA IMPFILE DAMFILE SUP4MANDIR
export OMP_WAIT_POLICY OPENBLAS_NUM_THREADS
# The same math kernels on every processor with AVX2 and FMA: OpenBLAS would choose them by processor, and a
# moving mesh turns a different last digit into a different mesh. So a deck gives the same result on each.
if [ -z "${OPENBLAS_CORETYPE:-}" ] && grep -qw avx2 /proc/cpuinfo 2>/dev/null && grep -qw fma /proc/cpuinfo; then
    OPENBLAS_CORETYPE=Haswell; export OPENBLAS_CORETYPE
fi

exec "$candidate/src/suprem4" "$@"
