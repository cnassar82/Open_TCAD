#!/usr/bin/env bash
# Container entrypoint for Open TCAD (v0.4).
#
# - Default (no args, DISPLAY unset): launch Open TCAD Wafer Fab (tcad-fab) on port 8765
#   for direct use in your host browser (no VNC needed).
# - `fab [DECK]`: launch Open TCAD Wafer Fab (optionally opening DECK).
# - `workbench` / `tcad-workbench` (or no args with DISPLAY set): launch the legacy Tk Workbench
#   over X11 forwarding (when DISPLAY is set) or via headless Xvfb + noVNC on port 6080.
# - Any other command (e.g. bash, suprem4, tcad-selftest): exec directly.
set -euo pipefail

PREFIX="${OPEN_TCAD_PREFIX:-/opt/open-tcad}"
FAB="$PREFIX/bin/tcad-fab"
WORKBENCH="$PREFIX/bin/tcad-workbench"

start_workbench() {
    if [ -n "${DISPLAY:-}" ]; then
        exec "$WORKBENCH" "$@"
    fi

    export DISPLAY=:99
    SCREEN_RES="${TCAD_SCREEN:-1440x900x24}"
    NOVNC_PORT="${NOVNC_PORT:-6080}"

    Xvfb "$DISPLAY" -screen 0 "$SCREEN_RES" -ac +extension GLX +render -noreset >/tmp/xvfb.log 2>&1 &
    for _ in $(seq 1 30); do
        [ -S /tmp/.X11-unix/X99 ] && break
        sleep 0.2
    done

    openbox >/tmp/openbox.log 2>&1 &
    x11vnc -display "$DISPLAY" -rfbport 5900 -forever -shared -nopw -quiet >/tmp/x11vnc.log 2>&1 &
    websockify --web=/usr/share/novnc/ "$NOVNC_PORT" localhost:5900 >/tmp/novnc.log 2>&1 &

    echo "================================================================="
    echo " Open TCAD Workbench (legacy Tk GUI) is running."
    echo " Open http://localhost:${NOVNC_PORT}/vnc.html?autoconnect=1&resize=scale"
    echo "================================================================="

    exec "$WORKBENCH" "$@"
}

start_fab() {
    local port="${OPEN_TCAD_WEBGL_PORT:-8765}"
    echo "================================================================="
    echo " Open TCAD Wafer Fab is starting on port ${port}."
    echo " Open the http://localhost:${port}/fab.html#t=... URL printed below."
    echo "================================================================="
    exec "$FAB" "$@"
}

if [ $# -eq 0 ]; then
    if [ -n "${DISPLAY:-}" ]; then
        start_workbench
    else
        start_fab
    fi
fi

case "$1" in
    fab|tcad-fab)
        shift
        start_fab "$@"
        ;;
    workbench|tcad-workbench)
        shift
        start_workbench "$@"
        ;;
    *)
        exec "$@"
        ;;
esac
