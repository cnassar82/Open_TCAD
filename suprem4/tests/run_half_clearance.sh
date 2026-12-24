#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT HUP INT TERM
"${CC:-gcc}" -std=gnu89 -O2 -g -fsanitize=address,undefined -fno-pie -no-pie \
 -I "$root/src/include" "$root/tests/half_clearance_test.c" -lm -o "$work/test"
"$work/test"
