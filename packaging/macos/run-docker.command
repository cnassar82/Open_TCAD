#!/usr/bin/env bash
# Launch Open TCAD Wafer Fab via Docker Desktop on macOS (browser UI on http://localhost:8765).
# The port is published on this computer only (127.0.0.1).
set -euo pipefail

# the published image is x86-64: Macs with Apple Silicon run it emulated
[ -n "${OPEN_TCAD_IMAGE:-}" ] || export DOCKER_DEFAULT_PLATFORM="${DOCKER_DEFAULT_PLATFORM:-linux/amd64}"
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

echo "Getting the latest $IMAGE (the first time takes a few minutes)..."
if ! docker pull "$IMAGE"; then
    if docker image inspect "$IMAGE" >/dev/null 2>&1; then
        echo "Could not check for a newer image (offline, or an image built here): using the one on this computer."
    else
        echo "Could not get $IMAGE."
        exit 1
    fi
fi

TOKEN="${OPEN_TCAD_VIEWER_TOKEN:-$(openssl rand -hex 16)}"

CHECK_URL="http://localhost:${PORT}/fab.html"
OPEN_URL="http://localhost:${PORT}/fab.html#t=${TOKEN}"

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
    -p "127.0.0.1:${PORT}:${PORT}" \
    -e "OPEN_TCAD_WEBGL_PORT=${PORT}" \
    -e "OPEN_TCAD_VIEWER_TOKEN=${TOKEN}" \
    -v "$PROJECTS:/work" \
    "$IMAGE" "$@"
