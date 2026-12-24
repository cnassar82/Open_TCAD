#!/usr/bin/env bash
# Container entrypoint for Open TCAD (v0.4).
#
# - Default (no args): launch Open TCAD Wafer Fab (tcad-fab) on port 8765 for use in your host browser.
# - `fab [DECK]`: launch Open TCAD Wafer Fab (optionally opening DECK).
# - Any other command (e.g. bash, suprem4, tcad-selftest): exec directly.
#
# The programs run as the owner of the mounted projects folder (/work), so on Linux the files they
# write belong to you, not to root. Settings are kept in /work/.open-tcad and outlive the container.
set -euo pipefail

PREFIX="${OPEN_TCAD_PREFIX:-/opt/open-tcad}"
FAB="$PREFIX/bin/tcad-fab"
WORK=/work

RUN_AS=()
if [ "$(id -u)" = 0 ]; then
    owner="$(stat -c '%u:%g' "$WORK" 2>/dev/null || echo 0:0)"
    if [ "${owner%%:*}" != 0 ]; then
        RUN_AS=(setpriv --reuid "${owner%%:*}" --regid "${owner##*:}" --clear-groups)
        # projects written by images before v0.4, which ran as root
        while IFS= read -r -d '' folder; do
            echo "Giving $folder back to the owner of the projects folder (an older image made it as root)."
            chown -hR "$owner" "$folder" || true
        done < <(find "$WORK" -mindepth 1 -maxdepth 1 -uid 0 -print0 2>/dev/null)
    fi
fi

# a home folder the user can write, whoever that is
export HOME=/tmp/open-tcad-home
mkdir -p "$HOME"
[ ${#RUN_AS[@]} -eq 0 ] || chown "$owner" "$HOME"
if [ -z "${XDG_CONFIG_HOME:-}" ] && "${RUN_AS[@]}" test -w "$WORK"; then
    export XDG_CONFIG_HOME="$WORK/.open-tcad"
fi
export MPLCONFIGDIR="${MPLCONFIGDIR:-$HOME/matplotlib}"

start_fab() {
    local port="${OPEN_TCAD_WEBGL_PORT:-8765}"
    echo "================================================================="
    echo " Open TCAD Wafer Fab is starting on port ${port}."
    echo " Open the http://localhost:${port}/fab.html#t=... URL printed below."
    if ! mountpoint -q "$WORK"; then
        echo
        echo " No folder of your computer is mounted at $WORK: your projects are"
        echo " deleted with this container. Add -v \"\$HOME/tcad_projects:$WORK\"."
    elif [ "$(id -u)" = 0 ] && [ "$owner" = 0:0 ]; then
        case "$(stat -f -c %T "$WORK")" in
            ext2/ext3|xfs|btrfs|zfs)    # Linux; Docker Desktop's shared folders are none of these
                echo
                echo " Your projects folder belongs to root (Docker creates a missing folder"
                echo " that way). To own your files, stop this and run on your computer:"
                echo "   sudo chown -R \"\$USER\" ~/tcad_projects"
                ;;
        esac
    fi
    echo "================================================================="
    exec "${RUN_AS[@]}" "$FAB" "$@"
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
        exec "${RUN_AS[@]}" "$@"
        ;;
esac
