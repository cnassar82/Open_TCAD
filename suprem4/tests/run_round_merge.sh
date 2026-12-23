#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT HUP INT TERM
"${CXX:-g++}" -std=c++17 -O1 -g -Wall -Wextra -fsanitize=address,undefined "$root/core/tests/round_merge.cpp" -o "$work/test"
"$work/test"
