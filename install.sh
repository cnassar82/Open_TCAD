#!/usr/bin/env bash
# Open TCAD installer: builds SUPREM-IV and Genius from this source tree and installs the workbench.
#
#   ./install.sh [--prefix DIR] [--jobs N] [--deps print|install|skip] [--no-genius] [--no-workbench]
#                [--with-vtk DIR] [--no-desktop] [--no-selftest]
#
# The result is PREFIX/bin/tcad-workbench, the program users start (also in the desktop menu). The
# simulators (PREFIX/bin/suprem4, PREFIX/lib/genius) are what the workbench runs; see INSTALL.md.
set -euo pipefail

SRC=$(cd -- "$(dirname -- "$0")" && pwd)
PREFIX="$HOME/open-tcad"
JOBS=$(nproc 2>/dev/null || echo 2)
DEPS=print
GENIUS=1
WORKBENCH=1
VTK_DIR=""
DESKTOP=1
SELFTEST=1

usage() { sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }
while [ $# -gt 0 ]; do
    case $1 in
        --prefix) PREFIX=$2; shift 2 ;;
        --jobs) JOBS=$2; shift 2 ;;
        --deps) DEPS=$2; shift 2 ;;
        --no-genius) GENIUS=0; shift ;;
        --no-workbench) WORKBENCH=0; shift ;;
        --with-vtk) VTK_DIR=$2; shift 2 ;;
        --no-desktop) DESKTOP=0; shift ;;
        --no-selftest) SELFTEST=0; shift ;;
        -h|--help) usage 0 ;;
        *) echo "Unknown option: $1" >&2; usage 1 ;;
    esac
done
case $DEPS in print|install|skip) ;; *) echo "--deps must be print, install or skip" >&2; exit 1 ;; esac
PREFIX=$(mkdir -p "$PREFIX" && cd "$PREFIX" && pwd)
SHARE="$PREFIX/share/open-tcad"
step() { printf '\n==> %s\n' "$*"; }
fail() { printf '\nInstallation stopped: %s\n' "$*" >&2; exit 1; }

# ---------------------------------------------------------------- system packages
. /etc/os-release 2>/dev/null || true
case "${ID:-} ${ID_LIKE:-}" in
    *debian*|*ubuntu*)
        PM="sudo apt-get install -y"
        PKGS="build-essential gfortran cmake flex bison libsuitesparse-dev python3 python3-venv python3-tk
              python3-dev libopenmpi-dev openmpi-bin libpetsc-real-dev libcgns-dev libhdf5-openmpi-dev
              poppler-utils xdg-utils" ;;
    *fedora*|*rhel*)
        PM="sudo dnf install -y"
        PKGS="gcc gcc-c++ gcc-gfortran make cmake flex bison suitesparse-devel python3 python3-tkinter
              python3-devel openmpi-devel petsc-openmpi-devel cgnslib-devel hdf5-openmpi-devel poppler-utils
              xdg-utils" ;;
    *) PM=""; PKGS="" ;;
esac
step "System packages"
if [ -z "$PM" ]; then
    echo "Unrecognised distribution (${PRETTY_NAME:-unknown}); install the packages listed in INSTALL.md."
elif [ "$DEPS" = install ]; then
    case $PM in *apt-get*) sudo apt-get update ;; esac
    # shellcheck disable=SC2086
    $PM $PKGS
elif [ "$DEPS" = print ]; then
    echo "This build needs (run it, or rerun with --deps install):"
    echo "  $PM $(echo $PKGS)"
fi
for tool in gcc g++ gfortran cmake make python3 flex bison; do
    command -v "$tool" >/dev/null || fail "$tool is not installed (see the package list above)."
done
if [ "$WORKBENCH" = 1 ]; then
    python3 -c 'import tkinter' 2>/dev/null || fail "Python has no Tk (install python3-tk / python3-tkinter)."
fi

# ---------------------------------------------------------------- SUPREM-IV
step "Building SUPREM-IV (geometry core, AMD ordering, UMFPACK)"
python3 "$SRC/suprem4/tools/build_native64.py" --jobs "$JOBS" || fail "the SUPREM-IV build failed (log above)."
BUILD=$(readlink -f "$SRC/suprem4/build/latest")
mkdir -p "$SHARE/suprem4/bin" "$SHARE/suprem4/data" "$PREFIX/bin"
install -m 755 "$BUILD/src/suprem4" "$SHARE/suprem4/bin/suprem4"
cp -r "$BUILD/data/." "$SHARE/suprem4/data/"
mkdir -p "$SHARE/suprem4/help"
[ -d "$SRC/suprem4/help" ] && cp -r "$SRC/suprem4/help/." "$SHARE/suprem4/help/" 2>/dev/null || true
cat > "$PREFIX/bin/suprem4" <<'EOF'
#!/bin/sh
# SUPREM-IV with the data files of this installation (the workbench runs it; see INSTALL.md).
root=$(CDPATH= cd -- "$(dirname -- "$0")/../share/open-tcad/suprem4" && pwd)
SUPREM4_HOME=$root
SUP4KEYFILE="$root/data/suprem.uk"; KEYFILE=$SUP4KEYFILE
SUP4MODELRC="$root/data/modelrc"
SUP4IMPDATA="$root/data/sup4gs.imp"; IMPFILE=$SUP4IMPDATA
SUP4MANDIR="$root/help"
SUPREM4_GEOMETRY_CORE=${SUPREM4_GEOMETRY_CORE:-1}
export SUPREM4_HOME SUP4KEYFILE KEYFILE SUP4MODELRC SUP4IMPDATA IMPFILE SUP4MANDIR SUPREM4_GEOMETRY_CORE
exec "$root/bin/suprem4" "$@"
EOF
chmod 755 "$PREFIX/bin/suprem4"

# ---------------------------------------------------------------- Genius
if [ "$GENIUS" = 1 ]; then
    step "Building Genius (PETSc, MPI, CGNS)"
    PETSC=${PETSC_DIR:-}
    if [ -z "$PETSC" ]; then
        PETSC=$(ls -d /usr/lib/petscdir/petsc3.*/x86_64-linux-gnu-real \
                      /usr/lib/petscdir/petsc3.*/*-linux-gnu-real \
                      /usr/lib64/openmpi /usr/lib/petsc 2>/dev/null |
                while read -r d; do [ -f "$d/include/petscversion.h" ] && echo "$d"; done |
                sort -V | tail -1 || true)
    fi
    [ -n "$PETSC" ] && [ -f "$PETSC/include/petscversion.h" ] ||
        fail "PETSc was not found; set PETSC_DIR to its installation (see INSTALL.md)."
    if [ -n "$VTK_DIR" ]; then
        VTK_OPTS="--with-vtk-dir=$VTK_DIR --with-vtk-ver=$(basename "$(ls -d "$VTK_DIR"/include/vtk-* | head -1)")"
    else
        VTK_OPTS="--without-vtk"     # the native .vtu writer (include/solution/vtk_native.h)
    fi
    GBUILD="$SRC/Genius-TCAD-Open"
    # shellcheck disable=SC2086
    (cd "$GBUILD" && python3 ./waf configure --prefix="$PREFIX/lib/genius" --with-petsc-dir="$PETSC" \
        --with-petsc-arch=${PETSC_ARCH:-.} $VTK_OPTS && python3 ./waf build install -j"$JOBS") ||
        fail "the Genius build failed (log above)."
fi

# ---------------------------------------------------------------- workbench
if [ "$WORKBENCH" = 1 ]; then
step "Installing the workbench and the examples"
for part in workbench suprem_viewer process_flows Manuals docs; do
    [ -e "$SRC/$part" ] || continue
    rm -rf "${SHARE:?}/$part"
    mkdir -p "$SHARE/$part"
    (cd "$SRC/$part" && tar --exclude='__pycache__' --exclude='*.pyc' --exclude='results' --exclude='variants' -cf - .) |
        (cd "$SHARE/$part" && tar -xf -)
done
rm -rf "${SHARE:?}/decks"
mkdir -p "$SHARE/decks"
for flow in "$SRC"/decks/*; do
    [ -f "$flow/process.in" ] || continue
    name=$(basename "$flow")
    mkdir -p "$SHARE/decks/$name"
    (cd "$flow" && tar --exclude='__pycache__' --exclude='*.pyc' --exclude='results' --exclude='variants' -cf - .) |
        (cd "$SHARE/decks/$name" && tar -xf -)
done
mkdir -p "$SHARE/suprem4/tools"
cp "$SRC/suprem4/tools/maskdeck.py" "$SRC/suprem4/tools/launch_suprem4.sh" "$SHARE/suprem4/tools/"
python3 -m venv --system-site-packages "$PREFIX/venv"
"$PREFIX/venv/bin/python" -m pip install --quiet --upgrade pip
"$PREFIX/venv/bin/python" -m pip install --quiet -r "$SRC/requirements.txt" || fail "pip could not install requirements.txt."
cat > "$PREFIX/bin/tcad-workbench" <<'EOF'
#!/bin/sh
# Start the Open TCAD workbench.
prefix=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
exec "$prefix/venv/bin/python" "$prefix/share/open-tcad/workbench/app.py" "$@"
EOF
chmod 755 "$PREFIX/bin/tcad-workbench"
install -m 755 "$SRC/packaging/tcad-selftest" "$PREFIX/bin/tcad-selftest"
sed -i "1s|.*|#!$PREFIX/venv/bin/python|" "$PREFIX/bin/tcad-selftest"

if [ "$DESKTOP" = 1 ]; then
    apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
    mkdir -p "$apps" "$SHARE/icons"
    cp "$SRC/packaging/open-tcad.svg" "$SHARE/icons/open-tcad.svg"
    sed -e "s|@PREFIX@|$PREFIX|g" "$SRC/packaging/open-tcad.desktop" > "$apps/open-tcad.desktop"
    command -v update-desktop-database >/dev/null && update-desktop-database "$apps" 2>/dev/null || true
fi

if [ "$SELFTEST" = 1 ]; then
    step "Checking the installation"
    "$PREFIX/bin/tcad-selftest" || fail "the self-test failed (see above)."
fi
fi

step "Done"
echo "Start the workbench from your applications menu (Open TCAD Workbench) or with:"
echo "  $PREFIX/bin/tcad-workbench"
echo "Then choose Examples to open one of the example projects."
