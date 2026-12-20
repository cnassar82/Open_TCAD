#!/usr/bin/env bash
# Launch Open TCAD Wafer Fab via Docker Desktop on macOS (browser UI on http://localhost:8765).
# Pass "workbench" as an argument to launch the legacy Tk Workbench via noVNC (:6080).
set -euo pipefail

IMAGE="${OPEN_TCAD_IMAGE:-ghcr.io/cnassar82/open_tcad:latest}"
PROJECTS="${TCAD_PROJECTS:-$HOME/tcad_projects}"
PORT="${OPEN_TCAD_WEBGL_PORT:-8765}"
mkdir -p "$PROJECTS"

if ! command -v docker >/dev/null 2>&1; then
    echo "Docker was not found in PATH. Install Docker Desktop first: https://www.docker.com/products/docker-desktop/"
    exit 1
fi

if ! docker info >/dev/null 2>&1; then
    echo "Docker does not appear to be running. Start Docker Desktop and try again."
    exit 1
fi

if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "Pulling $IMAGE (first run only, this may take a few minutes)..."
    docker pull "$IMAGE"
fi

TOKEN="${OPEN_TCAD_VIEWER_TOKEN:-$(openssl rand -hex 16)}"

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

echo "Starting Open TCAD container ($IMAGE)..."
echo "Projects folder: $PROJECTS"
echo "Waiting for $CHECK_URL to be ready..."

(
    for _ in $(seq 1 120); do
        if curl -fsS -o /dev/null --max-time 2 "$CHECK_URL" 2>/dev/null; then
            open "$OPEN_URL"
            exit 0
        fi
        sleep 0.5
    done
) &

exec docker run --rm \
    "${PORT_ARGS[@]}" \
    -e "OPEN_TCAD_WEBGL_PORT=${PORT}" \
    -e "OPEN_TCAD_VIEWER_TOKEN=${TOKEN}" \
    -v "$PROJECTS:/work" \
    "$IMAGE" "$@"
