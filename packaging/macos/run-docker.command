#!/usr/bin/env bash
# Launch Open TCAD Workbench via Docker Desktop on macOS (browser UI on http://localhost:6080)
set -euo pipefail

IMAGE="${OPEN_TCAD_IMAGE:-ghcr.io/cnassar82/open-tcad:latest}"
PROJECTS="${TCAD_PROJECTS:-$HOME/tcad_projects}"
mkdir -p "$PROJECTS"

if ! command -v docker >/dev/null 2>&1; then
    echo "Docker was not found in PATH. Install Docker Desktop first: https://www.docker.com/products/docker-desktop/"
    exit 1
fi

echo "Starting Open TCAD Workbench container ($IMAGE)..."
echo "Projects folder: $PROJECTS"
echo "Interactive 2.5D WebGL viewer (when launched): http://localhost:8765/"
(sleep 4 && open "http://localhost:6080/vnc.html?autoconnect=1&resize=scale") &

exec docker run --rm -p 6080:6080 -p 8765:8765 -v "$PROJECTS:/work" "$IMAGE"
