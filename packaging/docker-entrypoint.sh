#!/usr/bin/env bash
# Container entrypoint for Open TCAD Workbench.
#
# - If DISPLAY is already set (e.g. X11 forwarding on Linux), launch the workbench directly.
# - Otherwise start a headless Xvfb display + lightweight window manager + noVNC on port 6080
#   so the workbench is usable in any browser at http://localhost:6080.
set -euo pipefail

PREFIX="${OPEN_TCAD_PREFIX:-/opt/open-tcad}"
WORKBENCH="$PREFIX/bin/tcad-workbench"

if [ $# -gt 0 ]; then
    exec "$@"
fi

if [ -n "${DISPLAY:-}" ]; then
    exec "$WORKBENCH"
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
echo " Open TCAD Workbench is running."
echo " Open http://localhost:${NOVNC_PORT}/vnc.html?autoconnect=1&resize=scale"
echo "================================================================="

exec "$WORKBENCH"
