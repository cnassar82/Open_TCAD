#!/bin/bash
# M1 acceptance, nightly tier: core replay corpus, full geometry suite, and both
# SubCmos RIT flows (NMOS, PMOS) with the core on for every oxidation / etch /
# deposit.  The flows' electricals are compared against the RIT PDF values
# (the documented truth), not against a core-off run.
#   tools/run_m1_nightly.sh BUILD_DIR CORE_BUILD OUT [DECK_DIR]
set -u
B=$(realpath "$1"); C=$(realpath "$2"); OUT=$(realpath -m "$3")
DECKS=${4:-/home/chris/Open_TCAD/decks/subcmos2014}
S=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$OUT"
export TMPDIR=$S/build/tmp
python3 "$S/tools/core_corpus.py" run --core "$C" --jobs 4 > "$OUT/corpus.txt" 2>&1; echo "corpus exit $?" | tee -a "$OUT/summary.txt"
python3 "$S/tools/run_geometry_suite.py" --build "$B" --core-build "$C" --out "$OUT/suite" --tier full --jobs 6 \
    > "$OUT/suite.txt" 2>&1; echo "suite exit $?" | tee -a "$OUT/summary.txt"
for dev in nmos pmos; do
  mkdir -p /dev/shm/m1n_$dev
  (cd "$DECKS" && SUPREM4_GEOMETRY_CORE=1 SUPREM4_CORE_TMP=/dev/shm/m1n_$dev \
     python3 run.py --binary "$B/src/suprem4" --devices $dev --deck-dir "$DECKS" --output "$OUT/$dev" --timeout 40000 --jobs 1 \
     > "$OUT/$dev.log" 2>&1; echo "$dev flow exit $?" >> "$OUT/summary.txt") &
done
wait
cat "$OUT/summary.txt"
