#!/usr/bin/env bash
# Open TCAD installer: builds SUPREM-IV and Genius from this source tree and installs the workbench.
#
#   ./install.sh [--prefix DIR] [--projects DIR] [--jobs N] [--deps print|install|skip] [--no-genius]
#                [--no-workbench] [--with-vtk DIR] [--python PYTHON] [--no-desktop] [--no-selftest]
#   ./install.sh --update [--prefix DIR]   (no compiling: new workbench, pages and examples, same simulators)
#
# The result is PREFIX/bin/tcad-workbench, the program users start (also in the desktop menu), and
# PREFIX/bin/tcad-fab, the Wafer Fab in the browser. The
# simulators (PREFIX/bin/suprem4, PREFIX/lib/genius) are what the workbench runs; see INSTALL.md.
set -euo pipefail

SRC=$(cd -- "$(dirname -- "$0")" && pwd)
PREFIX="$HOME/open-tcad"
PROJECTS="$HOME/tcad_projects"
JOBS=$(nproc 2>/dev/null || echo 2)
DEPS=print
GENIUS=1
WORKBENCH=1
VTK_DIR=""
DESKTOP=1
SELFTEST=1
PYTHON=""
UPDATE=0
PROJECTS_SET=0

usage() { sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }
while [ $# -gt 0 ]; do
    case $1 in
        --prefix) PREFIX=$2; shift 2 ;;
        --projects) PROJECTS=$2; PROJECTS_SET=1; shift 2 ;;
        --jobs) JOBS=$2; shift 2 ;;
        --deps) DEPS=$2; shift 2 ;;
        --no-genius) GENIUS=0; shift ;;
        --no-workbench) WORKBENCH=0; shift ;;
        --with-vtk) VTK_DIR=$2; shift 2 ;;
        --python) PYTHON=$2; shift 2 ;;
        --no-desktop) DESKTOP=0; shift ;;
        --no-selftest) SELFTEST=0; shift ;;
        --update) UPDATE=1; shift ;;
        -h|--help) usage 0 ;;
        *) echo "Unknown option: $1" >&2; usage 1 ;;
    esac
done
case $DEPS in print|install|skip) ;; *) echo "--deps must be print, install or skip" >&2; exit 1 ;; esac
PREFIX=$(mkdir -p "$PREFIX" && cd "$PREFIX" && pwd)
# --update keeps the projects folder of the installation unless --projects is given
if [ "$UPDATE" = 1 ] && [ "$PROJECTS_SET" = 0 ] && [ -f "$PREFIX/share/open-tcad/install.json" ]; then
    PROJECTS=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("projects") or "")' \
                   "$PREFIX/share/open-tcad/install.json" 2>/dev/null || true)
    [ -n "$PROJECTS" ] || PROJECTS="$HOME/tcad_projects"
fi
# Create the persistent projects directory without touching any existing projects inside it.
PROJECTS=$(mkdir -p "$PROJECTS" && cd "$PROJECTS" && pwd)
SHARE="$PREFIX/share/open-tcad"
step() { printf '\n==> %s\n' "$*"; }
fail() { printf '\nInstallation stopped: %s\n' "$*" >&2; exit 1; }
if [ "$UPDATE" = 1 ]; then
    # --update: keep the installed SUPREM-IV and Genius builds; install everything else again
    [ -x "$SHARE/suprem4/bin/suprem4" ] && [ -x "$PREFIX/bin/suprem4" ] ||
        fail "there is no Open TCAD installation in $PREFIX to update: run ./install.sh without --update."
    [ "$WORKBENCH" = 1 ] || fail "--update installs the workbench; it cannot be used with --no-workbench."
    if [ -d "$PREFIX/lib/genius" ]; then GENIUS=1; else GENIUS=0; fi
fi

# ---------------------------------------------------------------- system packages
. /etc/os-release 2>/dev/null || true
case "${ID:-} ${ID_LIKE:-}" in
    *debian*|*ubuntu*)
        PM="sudo apt-get install -y"
        PKGS="build-essential gfortran cmake flex bison libsuitesparse-dev libopenblas-dev python3 python3-venv python3-tk
              python3-dev libopenmpi-dev openmpi-bin libpetsc-real-dev libcgns-dev libhdf5-openmpi-dev
              poppler-utils xdg-utils" ;;
    *fedora*|*rhel*)
        PM="sudo dnf install -y"
        PKGS="gcc gcc-c++ gcc-gfortran make cmake flex bison suitesparse-devel openblas-devel python3 python3-tkinter
              python3-devel openmpi-devel petsc-openmpi-devel cgnslib-devel hdf5-openmpi-devel poppler-utils
              xdg-utils" ;;
    *) PM=""; PKGS="" ;;
esac
if [ "$UPDATE" = 0 ]; then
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
fi
# The workbench's Python (its venv's base) needs a Tk that draws scalable Xft fonts. Some Pythons,
# Anaconda's among them, ship a Tk without Xft that has only blurry X11 bitmap fonts. The test reads
# the Tk library's links, so it needs no display (ssh, Docker).
tk_status() {   # 0: Xft Tk + venv, 1: Tk without Xft + venv, 2: no Tk, 3: Xft Tk but no venv/ensurepip
    "$1" -c 'import tkinter' 2>/dev/null || return 2
    local lib xft=1
    lib=$("$1" -c 'import _tkinter; print(_tkinter.__file__)' 2>/dev/null) || return 2
    if ldd "$lib" 2>/dev/null | grep -q libXft; then xft=0; fi
    if ! "$1" -c 'import venv, ensurepip' 2>/dev/null; then
        if [ "$xft" = 0 ]; then return 3; fi
        return 2
    fi
    return "$xft"
}
venv_hint() {   # the package that gives a Python its venv module
    echo "python3-venv (on Ubuntu/Debian: sudo apt install python$("$1" -c 'import sys; print("%d.%d" % sys.version_info[:2])')-venv)"
}
PYTHON_WARNING=""
REUSE_VENV=0
if [ "$UPDATE" = 1 ] && [ -z "$PYTHON" ] && "$PREFIX/venv/bin/python" -c 'import tkinter, venv' 2>/dev/null; then
    REUSE_VENV=1
    WPY="$PREFIX/venv/bin/python"
    echo "Workbench Python: $WPY (kept)"
elif [ "$WORKBENCH" = 1 ]; then
    WPY="" FALLBACK="" NOVENV=""
    if [ -n "$PYTHON" ]; then
        command -v "$PYTHON" >/dev/null || fail "--python $PYTHON was not found."
        rc=0; tk_status "$PYTHON" || rc=$?
        [ "$rc" != 2 ] || fail "$PYTHON has no Tk or no venv module (install python3-tk and python3-venv)."
        [ "$rc" != 3 ] || fail "$PYTHON has no venv support: install $(venv_hint "$PYTHON")."
        [ "$rc" = 0 ] || PYTHON_WARNING="The Tk of $PYTHON has no Xft fonts, so the workbench text is blurry."
        WPY=$(command -v "$PYTHON")
    else
        for py in python3 /usr/bin/python3; do
            command -v "$py" >/dev/null || continue
            rc=0; tk_status "$py" || rc=$?
            if [ "$rc" = 0 ]; then WPY=$(command -v "$py"); break; fi
            if [ "$rc" = 1 ] && [ -z "$FALLBACK" ]; then FALLBACK=$(command -v "$py"); fi
            if [ "$rc" = 3 ] && [ -z "$NOVENV" ]; then NOVENV=$(command -v "$py"); fi
        done
        if [ -z "$WPY" ]; then
            if [ -z "$FALLBACK" ] && [ -n "$NOVENV" ]; then
                fail "$NOVENV has no venv support: install $(venv_hint "$NOVENV")."
            fi
            [ -n "$FALLBACK" ] || fail "no Python has Tk and venv (install python3-tk and python3-venv)."
            WPY=$FALLBACK
            if [ -n "$NOVENV" ]; then
                PYTHON_WARNING="The Tk of $WPY has no Xft fonts, so the workbench text is blurry. $NOVENV has
  an Xft Tk but no venv support: install $(venv_hint "$NOVENV"), then rerun install.sh."
            else
                PYTHON_WARNING="No Python with an Xft Tk was found, so the workbench text is blurry.
  Install python3-tk for the system Python, or rerun with --python PYTHON."
            fi
        fi
    fi
    echo "Workbench Python: $WPY"
    [ -z "$PYTHON_WARNING" ] || echo "Warning: $PYTHON_WARNING" >&2
fi

# ---------------------------------------------------------------- SUPREM-IV
if [ "$UPDATE" = 1 ]; then
step "Keeping the installed SUPREM-IV and Genius"
python3 "$SRC/packaging/simulator-sources" check "$SRC" "$SHARE" || true
else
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
DAMFILE="$root/data/sup4gs.dam"
SUP4MANDIR="$root/help"
OMP_WAIT_POLICY=${OMP_WAIT_POLICY:-passive}
OPENBLAS_NUM_THREADS=${OPENBLAS_NUM_THREADS:-1}
export SUPREM4_HOME SUP4KEYFILE KEYFILE SUP4MODELRC SUP4IMPDATA IMPFILE DAMFILE SUP4MANDIR
export OMP_WAIT_POLICY OPENBLAS_NUM_THREADS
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
# which sources these builds came from, for a later --update
python3 "$SRC/packaging/simulator-sources" record "$SRC" "$SHARE" "$BUILD" "$([ "$GENIUS" = 1 ] && echo genius)"
fi

# ---------------------------------------------------------------- workbench
if [ "$WORKBENCH" = 1 ]; then
step "Installing the workbench and the examples"
for part in workbench suprem_viewer process3d process_flows Manuals docs; do
    [ -e "$SRC/$part" ] || continue
    rm -rf "${SHARE:?}/$part"
    mkdir -p "$SHARE/$part"
    # node_modules: the build tools of the page's editor (suprem_viewer/webapp/editor-src); the page
    # uses the bundle they made, static/vendor/codemirror.js
    (cd "$SRC/$part" && tar --exclude='__pycache__' --exclude='*.pyc' --exclude='results' --exclude='variants' \
                            --exclude='node_modules' -cf - .) |
        (cd "$SHARE/$part" && tar -xf -)
done
rm -rf "${SHARE:?}/decks"
mkdir -p "$SHARE/decks"
cp "$SRC/decks/examples.json" "$SHARE/decks/"
# only the example flows of decks/examples.json ship; other folders of decks/ are working decks
for name in $("$WPY" -c 'import json, sys; print(" ".join(json.load(open(sys.argv[1]))["examples"]))' \
                  "$SRC/decks/examples.json"); do
    flow="$SRC/decks/$name"
    [ -f "$flow/process.in" ] || fail "decks/examples.json lists $name, which has no process.in."
    mkdir -p "$SHARE/decks/$name"
    (cd "$flow" && tar --exclude='__pycache__' --exclude='*.pyc' --exclude='results' --exclude='variants' -cf - .) |
        (cd "$SHARE/decks/$name" && tar -xf -)
done
mkdir -p "$SHARE/suprem4/tools"
cp "$SRC/suprem4/tools/maskdeck.py" "$SRC/suprem4/tools/launch_suprem4.sh" "$SHARE/suprem4/tools/"
# --clear: a venv left by an earlier install keeps its old interpreter links (venv only rewrites
# pyvenv.cfg), so a reinstall with another Python would still run the old one.
if [ "$REUSE_VENV" = 0 ]; then
    "$WPY" -m venv --clear --system-site-packages "$PREFIX/venv"
    "$PREFIX/venv/bin/python" -m pip install --quiet --upgrade pip
fi
"$PREFIX/venv/bin/python" -m pip install --quiet -r "$SRC/requirements.txt" || fail "pip could not install requirements.txt."
"$PREFIX/venv/bin/python" -c 'import json, sys; open(sys.argv[1], "w", encoding="utf-8").write(json.dumps({"projects": sys.argv[2]}, indent=2) + "\n")' \
    "$SHARE/install.json" "$PROJECTS"
cat > "$PREFIX/bin/tcad-workbench" <<'EOF'
#!/bin/sh
# Start the Open TCAD workbench.
prefix=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
exec "$prefix/venv/bin/python" "$prefix/share/open-tcad/workbench/app.py" "$@"
EOF
chmod 755 "$PREFIX/bin/tcad-workbench"
cat > "$PREFIX/bin/tcad-fab" <<'EOF'
#!/bin/sh
# Start the Open TCAD Wafer Fab in the browser: tcad-fab [DECK]
prefix=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
exec "$prefix/venv/bin/python" "$prefix/share/open-tcad/suprem_viewer/webapp/server.py" --fab "$@"
EOF
chmod 755 "$PREFIX/bin/tcad-fab"
install -m 755 "$SRC/packaging/tcad-selftest" "$PREFIX/bin/tcad-selftest"
sed -i "1s|.*|#!$PREFIX/venv/bin/python|" "$PREFIX/bin/tcad-selftest"

if [ "$DESKTOP" = 1 ]; then
    apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
    mkdir -p "$apps" "$SHARE/icons"
    cp "$SRC/packaging/open-tcad.svg" "$SHARE/icons/open-tcad.svg"
    sed -e "s|@PREFIX@|$PREFIX|g" "$SRC/packaging/open-tcad.desktop" > "$apps/open-tcad.desktop"
    sed -e "s|@PREFIX@|$PREFIX|g" "$SRC/packaging/open-tcad-fab.desktop" > "$apps/open-tcad-fab.desktop"
    command -v update-desktop-database >/dev/null && update-desktop-database "$apps" 2>/dev/null || true
fi

if [ "$SELFTEST" = 1 ]; then
    step "Checking the installation"
    "$PREFIX/bin/tcad-selftest" || fail "the self-test failed (see above)."
fi
fi

step "Done"
echo "Projects directory: $PROJECTS"
echo "Start the workbench from your applications menu (Open TCAD Workbench) or with:"
echo "  $PREFIX/bin/tcad-workbench"
echo "Then choose Examples to open one of the example projects."
echo "The Wafer Fab opens in your browser: Open TCAD Wafer Fab in the menu, or"
echo "  $PREFIX/bin/tcad-fab"
[ -z "$PYTHON_WARNING" ] || printf '\nWarning: %s\n' "$PYTHON_WARNING" >&2
