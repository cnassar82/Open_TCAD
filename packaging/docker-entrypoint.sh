#!/usr/bin/env bash
# Container entrypoint for Open TCAD (v0.4).
#
# - Default (no args): launch Open TCAD Wafer Fab (tcad-fab) on port 8765 for use in your host browser.
# - `fab [DECK]`: launch Open TCAD Wafer Fab (optionally opening DECK).
# - Any other command (e.g. bash, suprem4, tcad-selftest): exec directly.
set -euo pipefail

PREFIX="${OPEN_TCAD_PREFIX:-/opt/open-tcad}"
FAB="$PREFIX/bin/tcad-fab"

start_fab() {
    local port="${OPEN_TCAD_WEBGL_PORT:-8765}"
    echo "================================================================="
    echo " Open TCAD Wafer Fab is starting on port ${port}."
    echo " Open the http://localhost:${port}/fab.html#t=... URL printed below."
    echo "================================================================="
    exec "$FAB" "$@"
}

[ $# -gt 0 ] || start_fab

case "$1" in
    fab|tcad-fab)
        shift
        start_fab "$@"
        ;;
    workbench|tcad-workbench)
        echo "The Tk workbench was removed; the Wafer Fab replaces it: run the image without arguments." >&2
        exit 2
        ;;
    *)
        exec "$@"
        ;;
esac
