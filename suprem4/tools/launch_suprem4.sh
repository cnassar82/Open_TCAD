#!/bin/sh
# Launch SUPREM-IV with the model/key/implant files of its build.
#
# Build: build/latest (tools/build_native64.py points it at the newest production build:
# geometry core, AMD ordering, UMFPACK).  SUPREM4_BUILD=<dir> selects another build,
# e.g. SUPREM4_BUILD=build/validated-native64 for the pre-core reference build.
# The geometry core is on unless SUPREM4_GEOMETRY_CORE is set (0 switches it off).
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
SUP4MANDIR="$root/help"
SUPREM4_GEOMETRY_CORE=${SUPREM4_GEOMETRY_CORE:-1}
export SUPREM4_HOME SUP4KEYFILE KEYFILE SUP4MODELRC SUP4IMPDATA IMPFILE SUP4MANDIR SUPREM4_GEOMETRY_CORE

exec "$candidate/src/suprem4" "$@"
