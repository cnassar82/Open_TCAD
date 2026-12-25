#!/bin/sh
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
${CC:-gcc} -m64 -O2 -Wall -Wextra -std=gnu89 -fcommon \
    -fsanitize=address,undefined -fno-omit-frame-pointer \
    -I"$ROOT/src/include" -I"$ROOT/src/implant" \
    "$ROOT/tests/mc_physics.c" \
    "$ROOT/src/implant/mc_phys.c" \
    "$ROOT/src/implant/mc_crystal.c" \
    -lm -o "$TMP/mc_physics"
"$TMP/mc_physics"
