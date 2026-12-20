# Contributing to Open TCAD

Thank you for your interest in contributing to Open TCAD!

## Scope and Guiding Principles

- **GUI first:** Open TCAD is built around **Open TCAD Wafer Fab** (`suprem_viewer/webapp/` + `workbench/fab*.py`) and the legacy **Workbench** (`workbench/`). New user-facing workflows (models, measurements, electrical tests, report directives) should be accessible from the GUI rather than requiring external wrapper scripts.
- **Physics in defaults, not per-deck hacks:** Calibrated physical models belong in `suprem4/data/modelrc`, `suprem4/data/models/calibrated_2026.mod`, or compiled C/C++ model code—not ad-hoc overrides in example decks. Always verify physics changes on 1D unit benchmarks before running full 2D CMOS flows.
- **Licensing boundaries:** New code outside `suprem4/` and `Genius-TCAD-Open/` is licensed under GPL-3.0 (`LICENSE`). Do not modify or relicense the upstream license files inside `suprem4/` or `Genius-TCAD-Open/` (see `NOTICE`).
- **C89 compatibility in SUPREM-IV:** Legacy C sources under `suprem4/src/` compile with `-std=gnu89` (declare variables at the top of blocks and use `/* ... */` comments). If you edit `suprem4/src/data/suprem.key`, rebuild `suprem.uk` and regenerate the command reference (`docs/tools/gen_command_ref.py`).

## Development Workflow

1. Fork the repository and create a topic branch from `main`.
2. Build and verify locally:
   ```bash
   ./install.sh --prefix /tmp/open-tcad-dev --deps skip --no-desktop
   ./tests/run_all.sh --quick
   ```
3. Ensure no machine-specific paths (`/home/...`) or large raw simulation outputs (`*.str`, `*.vtu`, `*.cgns`) are staged.
4. Open a pull request describing the physics, numerical, or GUI change and the tests you ran.

### Running from a source checkout

Both Wafer Fab (`python3 suprem_viewer/webapp/server.py --fab`) and the legacy Tk Workbench (`python3 workbench/app.py` or `workbench/launch.sh`) pick up the simulators built inside the checkout automatically:

```bash
python3 suprem4/tools/build_native64.py --jobs "$(nproc)"        # SUPREM-IV -> suprem4/build/latest
cd Genius-TCAD-Open                                               # Genius -> Genius-TCAD-Open/build/install
python3 ./waf configure --prefix="$PWD/build/install" \
    --with-petsc-dir="$PETSC_DIR" --with-petsc-arch=. --without-vtk
python3 ./waf build install -j"$(nproc)"
```

Rerun `./waf build install` after changing Genius sources. **Settings → Simulators** shows which
binaries the workbench is using.
