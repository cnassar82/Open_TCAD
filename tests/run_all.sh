#!/usr/bin/env bash
# Open TCAD release verification runner.
#
#   ./tests/run_all.sh --quick [--part NAME]... [--python PYTHON] [--prefix DIR]
#
# Runs the fast verification suite. --part runs only the named parts, which do not depend on each
# other (CI runs them side by side): gui, suprem, mesh, process3d, fab, genius, decks.
#   1. Wafer Fab unit tests (C-V, device models, per-device Genius files, measurement recipes, project reports, run guard, run status, transfer metrics)
#   2. SUPREM-IV fast physics & mesh regression tests (diffuse ramps, max.points, run to line / restart)
#   3. Mask-deck rendering check for every device of the supported example flows (decks/examples.json)
#   4. Reference JSON schema validation
#   5. Command reference & help/ man-page coverage check (plus mkdocs --strict if installed)
#   6. Repo hygiene checks (no /home/chris paths, no excluded simulator name, upstream licenses untouched)
#   7. tcad-selftest (when --prefix DIR is passed or TCAD_PREFIX is set)
set -euo pipefail

ROOT=$(cd -- "$(dirname -- "$0")/.." && pwd)
PY="${TCAD_PYTHON:-python3}"
PREFIX="${TCAD_PREFIX:-}"
QUICK=0
PARTS=""
ALL_PARTS="gui suprem mesh process3d fab genius decks"

while [ $# -gt 0 ]; do
    case $1 in
        --quick) QUICK=1; shift ;;
        --part)
            case " $ALL_PARTS " in
                *" $2 "*) PARTS="$PARTS $2"; shift 2 ;;
                *) echo "Unknown part: $2 (use one of: $ALL_PARTS)" >&2; exit 2 ;;
            esac ;;
        --python) PY=$2; shift 2 ;;
        --prefix) PREFIX=$2; shift 2 ;;
        *) echo "Unknown option: $1" >&2; exit 2 ;;
    esac
done
if [ -n "$PREFIX" ] && [ -x "$PREFIX/venv/bin/python" ] && [ "$PY" = "python3" ]; then
    PY="$PREFIX/venv/bin/python"
fi

step() { printf '\n==> %s\n' "$*"; }
part() { [ -z "$PARTS" ] || case " $PARTS " in *" $1 "*) ;; *) return 1 ;; esac; }

if part gui; then
step "1. Wafer Fab and viewer unit tests"
for t in \
    suprem4/tests/test_bipolar_tests.py \
    suprem4/tests/test_cv_measurement.py \
    suprem4/tests/test_device_models.py \
    suprem4/tests/test_device_deck.py \
    suprem4/tests/test_new_project.py \
    suprem4/tests/test_extracted.py \
    suprem4/tests/test_measurement_recipes.py \
    suprem4/tests/test_doe_analysis.py \
    suprem4/tests/test_boundary_axis_overlap.py \
    suprem4/tests/test_mask_doe.py \
    suprem4/tests/test_project_report.py \
    suprem4/tests/test_viewer_curves.py \
    suprem4/tests/test_smooth_map.py \
    suprem4/tests/test_parallel_tests.py \
    suprem4/tests/test_run_guard.py \
    suprem4/tests/test_run_status.py \
    suprem4/tests/test_transfer_metrics.py \
    suprem4/tests/test_fab.py
do
    echo "  run  $t"
    "$PY" "$ROOT/$t"
done
fi

# TCAD_SUPREM4 may be a launcher (bin/suprem4) or a raw build executable (build/<dir>/src/suprem4):
# the tests give a raw executable its build's data files and leave them to a launcher.
SUPREM_BIN="${TCAD_SUPREM4:-}"
if [ -z "$SUPREM_BIN" ] && [ -n "$PREFIX" ] && [ -x "$PREFIX/bin/suprem4" ]; then
    SUPREM_BIN="$PREFIX/bin/suprem4"
fi
SUPREM_BIN="${SUPREM_BIN:-$ROOT/suprem4/bin/suprem4}"
MESH_OUT="$(mktemp -d)"   # output folders of the mesh checks
trap 'rm -rf "$MESH_OUT"' EXIT
if part suprem; then
step "2a. SUPREM-IV fast physics regressions"
for t in run_diffuse_ramp run_poly_oxidation run_compress_locos_poly run_max_points run_damage_only_implant run_predep_solid run_tensor_columns run_masking_oxide_implant run_isotropic_etch run_input_errors run_damage_pisces; do
    echo "  run  suprem4/tests/$t.py"
    "$PY" "$ROOT/suprem4/tests/$t.py" --binary "$SUPREM_BIN"
done
fi

# mesh, etch, deposit and dose checks (each a few seconds; run_large_mesh about 15 s)
if part mesh; then
step "2b. SUPREM-IV mesh, etch, deposit and dose regressions"
for t in run_macros run_deposit_dose run_device_mesh_rows run_deposition_spacing run_deposit_etch_identity run_etch_buffer_regression run_native_oxide_join run_native_oxide_end_face run_native_seed_loops run_rit_locos_strip run_structure_roundtrip run_diffusion_restart run_temperature_steps run_inert_after_oxidation run_implant_failure run_implant_dose run_film_exchange run_rebuild_dose run_large_mesh; do
    echo "--- $t"
    case $t in
        run_deposition_spacing|run_deposit_etch_identity|run_etch_buffer_regression|run_native_seed_loops)
            "$PY" "$ROOT/suprem4/tests/$t.py" --binary "$SUPREM_BIN" --output "$MESH_OUT/$t" ;;
        run_rit_locos_strip)   # reads the data files beside the executable; an installed suprem4 is a launcher
            real="$(dirname "$SUPREM_BIN")/../share/open-tcad/suprem4/bin/suprem4"
            [ -x "$real" ] || real="$SUPREM_BIN"
            "$PY" "$ROOT/suprem4/tests/$t.py" --binary "$real" ;;
        *)  "$PY" "$ROOT/suprem4/tests/$t.py" --binary "$SUPREM_BIN" ;;
    esac
done
"$PY" "$ROOT/suprem4/tests/run_fe_triangle7.py"
if command -v "${CC:-gcc}" >/dev/null 2>&1; then
    sh "$ROOT/suprem4/tests/run_implant_cell.sh"
    sh "$ROOT/suprem4/tests/run_half_clearance.sh"
fi
if command -v "${CXX:-g++}" >/dev/null 2>&1; then
    sh "$ROOT/suprem4/tests/run_round_merge.sh"
fi
fi

if part process3d; then
step "2c. 3D process simulation (no simulator needed; about two minutes)"
if "$PY" -c 'import pytest' 2>/dev/null; then
    PYTHONPATH="$ROOT" "$PY" -m pytest -q -p no:cacheprovider "$ROOT"/suprem4/tests/test_process3d_*.py
else
    echo "  skip suprem4/tests/test_process3d_*.py (pytest is not installed)"
fi
fi

if part fab; then
step "2d. Wafer Fab runs with real simulators"
# test_deck_points runs SUPREM as the Wafer Fab does, through a launcher that sets the data
# files: for a raw executable it uses the default launcher instead
echo "  run  suprem4/tests/test_deck_points.py (run to line, restart from checkpoint)"
if head -c 2 "$SUPREM_BIN" | grep -q '#!'; then
    TCAD_SUPREM4="$SUPREM_BIN" "$PY" "$ROOT/suprem4/tests/test_deck_points.py"
else
    env -u TCAD_SUPREM4 "$PY" "$ROOT/suprem4/tests/test_deck_points.py"
fi
echo "  run  suprem4/tests/test_fab_run.py (wafer fab: shared segments, restarts at splits, cache)"
if head -c 2 "$SUPREM_BIN" | grep -q '#!'; then
    TCAD_SUPREM4="$SUPREM_BIN" "$PY" "$ROOT/suprem4/tests/test_fab_run.py"
else
    env -u TCAD_SUPREM4 "$PY" "$ROOT/suprem4/tests/test_fab_run.py"
fi
fi

if part genius; then
step "2e. Genius regressions"
echo "  run  suprem4/tests/test_genius_3d_prism.py (3D PRISM6_FVM + TIF3D + STI extrusion)"
OPEN_TCAD_PREFIX="$PREFIX" "$PY" "$ROOT/suprem4/tests/test_genius_3d_prism.py"
echo "  run  suprem4/tests/test_genius_quantum.py (density gradient, HfO2, band-to-band tunneling)"
OPEN_TCAD_PREFIX="$PREFIX" "$PY" "$ROOT/suprem4/tests/test_genius_quantum.py"
echo "  run  suprem4/tests/test_genius_breakdown.py (impact ionization, curve tracer, breakdown voltage)"
OPEN_TCAD_PREFIX="$PREFIX" "$PY" "$ROOT/suprem4/tests/test_genius_breakdown.py"
echo "  run  suprem4/tests/test_genius_surface_distance.py (distance to the silicon surface)"
OPEN_TCAD_PREFIX="$PREFIX" "$PY" "$ROOT/suprem4/tests/test_genius_surface_distance.py"
echo "  run  suprem4/tests/test_genius_stress.py (mechanical stress)"
OPEN_TCAD_PREFIX="$PREFIX" "$PY" "$ROOT/suprem4/tests/test_genius_stress.py"

fi

if part decks; then
step "3. Mask-deck rendering check across the supported flows (decks/examples.json)"
"$PY" - "$ROOT" <<'EOF'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
sys.path.insert(0, str(root / "suprem4/tools"))
import maskdeck

manifest = json.loads((root / "decks/examples.json").read_text())
flows = manifest.get("supported", manifest.get("examples", []))
count = 0
for flow in flows:
    fdir = root / "decks" / flow
    deck = (fdir / "process.in").read_text(encoding="utf-8")
    layers = {n: l.gds for n, l in maskdeck.parse_layers(deck).items()}
    dfile = fdir / "layout/devices.json"
    devices = json.loads(dfile.read_text(encoding="utf-8"))["devices"]
    for name, spec in devices.items():
        if "join" in spec or "window" in spec:
            continue   # 2.5D assemblies and 3D process3d windows are not 1D/2D maskdeck cuts
        rendered, _ = maskdeck.render(deck, maskdeck.load_layout(dfile, name, layers))
        code_lines = "\n".join(l for l in rendered.splitlines() if not l.lstrip().startswith("#"))
        assert "mask=" not in code_lines, f"{flow}/{name}: unrendered mask= left in output"
        assert "maskgrid" not in code_lines, f"{flow}/{name}: unrendered maskgrid left in output"
        assert "line x" in code_lines, f"{flow}/{name}: missing rendered X mesh lines"
        count += 1
    print(f"  ok    {flow}: {len(devices)} device(s) rendered cleanly")
print(f"PASS mask-deck rendering: {count} total devices across {len(flows)} supported flows.")
EOF

step "4. Reference schema validation"
"$PY" "$ROOT/tests/validate_references.py"

step "5. Command reference, help pages, and MkDocs check"
"$PY" "$ROOT/docs/tools/gen_command_ref.py" --check
if command -v mkdocs >/dev/null 2>&1; then
    (cd "$ROOT" && mkdocs build --strict -d /tmp/open-tcad-mkdocs-check)
    rm -rf /tmp/open-tcad-mkdocs-check
elif [ -n "$PREFIX" ] && [ -x "$PREFIX/venv/bin/mkdocs" ]; then
    (cd "$ROOT" && "$PREFIX/venv/bin/mkdocs" build --strict -d /tmp/open-tcad-mkdocs-check)
    rm -rf /tmp/open-tcad-mkdocs-check
else
    echo "  skip  mkdocs not installed in PATH"
fi

step "6. Repo hygiene checks"
if git -C "$ROOT" grep -n '/home/chris' -- ':!*.pdf' ':!tests/run_all.sh' >/dev/null 2>&1; then
    echo "FAIL: found /home/chris paths in tracked files:" >&2
    git -C "$ROOT" grep -n '/home/chris' -- ':!*.pdf' ':!tests/run_all.sh' >&2
    exit 1
fi
echo "  ok    no /home/chris paths in tracked files"
EXCLUDED="floo""xs"   # split so this script never contains the name itself
if git -C "$ROOT" grep -in "$EXCLUDED" -- ':!*.pdf' ':!tests/run_all.sh' >/dev/null 2>&1; then
    echo "FAIL: excluded simulator name found in tracked files" >&2
    exit 1
fi
echo "  ok    clean terminology check"
if git -C "$ROOT" rev-parse --verify main >/dev/null 2>&1; then
    if [ -n "$(git -C "$ROOT" diff main -- 'suprem4/README' 'Genius-TCAD-Open/COPYRIGHT' 'Genius-TCAD-Open/LICENSE.GPL3')" ]; then
        echo "FAIL: upstream license files under suprem4/ or Genius-TCAD-Open/ were modified" >&2
        exit 1
    fi
    echo "  ok    upstream license files unchanged relative to main"
fi

if [ -n "$PREFIX" ] && [ -x "$PREFIX/bin/tcad-selftest" ]; then
    step "7. Installed toolchain self-test ($PREFIX/bin/tcad-selftest)"
    "$PREFIX/bin/tcad-selftest"
fi
fi

if [ -n "$PARTS" ]; then
    printf '\nCHECKS PASSED:%s\n' "$PARTS"
else
    printf '\nALL QUICK CHECKS PASSED.\n'
fi
