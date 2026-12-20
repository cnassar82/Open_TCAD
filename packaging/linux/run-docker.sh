#!/usr/bin/env bash
# Launch Open TCAD Wafer Fab via Docker on Linux (browser UI on http://localhost:8765).
# Pass "workbench" as an argument to launch the legacy Tk Workbench via noVNC (:6080).
set -euo pipefail

IMAGE="${OPEN_TCAD_IMAGE:-ghcr.io/cnassar82/open_tcad:latest}"
PROJECTS="${TCAD_PROJECTS:-$HOME/tcad_projects}"
PORT="${OPEN_TCAD_WEBGL_PORT:-8765}"
mkdir -p "$PROJECTS"

if ! command -v docker >/dev/null 2>&1; then
    echo "Docker was not found in PATH. Install Docker Engine first: https://docs.docker.com/engine/install/"
    exit 1
fi

DOCKER=(docker)
if ! docker info >/dev/null 2>&1; then
    err="$(docker info 2>&1 || true)"
    if printf '%s' "$err" | grep -qi "permission denied"; then
        echo "Docker socket requires elevated privileges; using sudo (tip: run 'sudo usermod -aG docker \$USER' and re-login to avoid sudo)."
        DOCKER=(sudo docker)
        "${DOCKER[@]}" info >/dev/null
    else
        echo "Docker does not appear to be running. Start the Docker daemon (e.g. 'sudo systemctl start docker') and try again."
        exit 1
    fi
fi

if ! "${DOCKER[@]}" image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "Pulling $IMAGE (first run only, this may take a few minutes)..."
    "${DOCKER[@]}" pull "$IMAGE"
fi

if [ -n "${OPEN_TCAD_VIEWER_TOKEN:-}" ]; then
    TOKEN="$OPEN_TCAD_VIEWER_TOKEN"
elif command -v openssl >/dev/null 2>&1; then
    TOKEN="$(openssl rand -hex 16)"
elif [ -r /proc/sys/kernel/random/uuid ]; then
    TOKEN="$(tr -d '-' </proc/sys/kernel/random/uuid)"
else
    TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
fi

PORT_ARGS=(-p "${PORT}:${PORT}")
case "${1:-}" in
    workbench|tcad-workbench)
        PORT_ARGS+=(-p 6080:6080)
        CHECK_URL="http://localhost:6080/vnc.html"
        OPEN_URL="http://localhost:6080/vnc.html?autoconnect=1&resize=scale"
        ;;
    *)
        CHECK_URL="http://localhost:${PORT}/fab.html"
        OPEN_URL="http://localhost:${PORT}/fab.html#t=${TOKEN}"
        ;;
esac

url_ready() {
    if command -v curl >/dev/null 2>&1; then
        curl -fsS -o /dev/null --max-time 2 "$1" 2>/dev/null
    elif command -v python3 >/dev/null 2>&1; then
        python3 -c "import urllib.request, sys; urllib.request.urlopen(sys.argv[1], timeout=2)" "$1" >/dev/null 2>&1
    else
        return 1
    fi
}

echo "Starting Open TCAD container ($IMAGE)..."
echo "Projects folder: $PROJECTS"
echo "Open in browser: $OPEN_URL"

if command -v xdg-open >/dev/null 2>&1 && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]; then
    (
        for _ in $(seq 1 120); do
            if url_ready "$CHECK_URL"; then
                xdg-open "$OPEN_URL" >/dev/null 2>&1 || true
                exit 0
            fi
            sleep 0.5
        done
    ) &
fi

exec "${DOCKER[@]}" run --rm \
    "${PORT_ARGS[@]}" \
    -e "OPEN_TCAD_WEBGL_PORT=${PORT}" \
    -e "OPEN_TCAD_VIEWER_TOKEN=${TOKEN}" \
    -v "$PROJECTS:/work" \
    "$IMAGE" "$@"
