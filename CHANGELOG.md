# Changelog

All notable changes in Open TCAD relative to upstream **SUPREM-IV.GS (9433)** and **Genius Open-Source Edition (1.7.4)**.

## [Unreleased]

### Open TCAD Workbench
- **Persistent projects folder & per-project output folders:** `install.sh --projects DIR` sets the projects working directory at install time (default `~/tcad_projects/`, also configurable in **Settings** or `TCAD_PROJECTS`). Projects persist across reinstalls and version upgrades; opening a shipped example copies it into the projects folder without overwriting existing work. Simulation outputs are written into `<project>/runs/` inside each project folder.
- **Delete runs:** **Run results → Delete** removes selected or all finished runs from the run history, and optionally deletes their result files. Running batches are excluded.
- **Extracted Results** pane beside Output Files: every electrical test's scalar results (VT, VT lin, SS, DIBL, β, gm, Ion/Ioff, γ, BVDSS, C–V) and the deck's `@check`/`@measure` notes for the case's device (SUPREM film thickness, junction depth, sheet resistance…) with reference and deviation; CSV export. The project report's `@check` scorecard uses the same evaluation.
- **Artifacts** tab renamed **Output Files**; files are listed in the order they were written, not alphabetically.
- **Stop** button (`Shift+F5`) in the deck editor stops the latest run; **Run results → Stop batch** (was *Cancel batch*) stops the selected batch.
- **Run to line** (`F6`, or right-click a line) runs a SUPREM4 deck up to the step on the cursor line and saves `run-to-line-N.str`. Mask decks are cut after mask rendering, so the partial run keeps the full run's mesh. **Inspect process → Run through step** now uses the same cut. Before, it truncated the deck before rendering, which changed the `maskgrid` mesh of mask decks.
- **Per-device Genius files.** A mask deck's device runs `genius/<device>.inp` (or the file its `devices.json` entry names) on its final process structure: Genius input with `physics` and `test` workbench cards, and `CONTACT` cards placed by GDS label. **Run deck** runs the process and then each selected device's tests. Run on a device file, it reruns only the Genius tests from the latest matching process structure. The four examples now ship as `process.in` + `genius/*.inp` (their `.doe.json` project files are removed, and `devices.json` keeps only geometry plus `"default_devices"`). The generated Genius decks are byte-identical to those of the old projects for all 25 example tests that had recorded decks.
- **UCB CMOS161 layout for KLayout:** `layout/ucbcmos161.lyp` layer properties; transistors drawn as built (W = 2.5 µm, UCB's 1.2 µm contacts, poly gate pad); a `UCBCMOS161` top cell showing every device. The rendered process decks and contact label centers are unchanged.
- **New project…** (deck library) creates the folder a mask deck needs: `process.in`, `layout/` with the GDS (and `.lyp`) and `devices.json`, and `genius/`. The starter deck has a `mask` card per GDS layer and runs as written once a device cut is added.
- **Restart…** resumes a SUPREM4 deck from a structure an earlier run of it saved. It lists only checkpoints whose earlier steps match the current deck, replays the `method`/`option`/model cards before the checkpoint, and refuses a restart inside a `diffuse … continue` sequence.

### SUPREM-IV
- **Epitaxial deposition on narrow 1D/2D columns (`core/src/etch.cpp`):** `polygon_deposit` now subdivides reflecting side-wall edges at `thick / divisions` for high-aspect-ratio films (`thick > 0.5 * width`), preventing thick epi depositions from collapsing into 2 triangles and smearing substrate dopants across the epi layer during same-material region merging.
- **High-energy implant tables (`data/sup4gs.imp`, `data/sup4gs.dual`):** Replaced 1975 GJM Si/Poly moments at 100–750 keV for B, P, and As with SRIM-2013 moments, and extended `sup4gs.dual` with high-energy B (100–500 keV), P (300–750 keV), and As (300 keV) channeling entries on the existing `(tilt, rot)` grids.
- **Continuous temperature-ramp defect tracking (`src/diffuse/solve_time.c`):** Added `ramp_track_defects()` so `I`, `V`, and bulk interstitial trap occupancy `T` (`Tfrac(T)`) track equilibrium across `t.final` ramp steps (reading `nd[i]->sol[]` directly) while conserving excess TED/OED interstitials — eliminating the spurious ~17× interstitial flood during `700 → 1100 °C` ramp-ups.
- **Furnace gas-flow partial pressures (`src/diffuse/diffuse.c`, `src/data/suprem.key`):** Added optional `f.n2`, `f.ar`, `f.o2`, `f.h2`, `f.steam`, and `f.hcl` flow parameters to `diffuse`, automatically computing partial pressure of the active oxidant (including pyrogenic `2 H2 + O2 -> 2 H2O` stoichiometry) and temporary `ClPct` for HCl-enhanced oxidation.
- **Multi-rotation symmetric implants (`src/implant/implant.c`, `src/data/suprem.key`):** Added `mult.rot=` to `implant` (splitting dose equally over `rotation + k · 360° / mult.rot` while preserving crystal channeling lookup at `|angle|`, `rotation`), and fixed `imp_tilt_deg = fabs(...)` so negative angles never corrupt `sup4gs.dual` table lookups.
- **No point-budget Silicon remesh during temporary photoresist masks (`core/src/capi.cpp`):** Suppresses `[point-budget]` global remeshing while a temporary `Photoresist` (`PHRS`) mask is on the wafer (up to `3×` budget), preventing repeated numerical blurring of deep Silicon dopant profiles across masked implant/etch steps.

## [0.1.0] — 2026-12-04

### Open TCAD Workbench (New)
- Complete Tk desktop workbench (`tcad-workbench`) driving SUPREM-IV and Genius with no command-line scripts required.
- Mask-driven process flows: open one `process.in` + GDS layout (`devices.json`), preview 2D cut lines in **Devices**, and simulate NMOS, PMOS, multiple gate lengths, and monitor cells from one file.
- Automatic GDS-label contact assignment, dual-poly per-device gate work functions, IALM mobility, van Dort QM toggle, and Calibrated 2026 device presets.
- Electrical test wizards and automated extraction: $I_D$–$V_{GS}$ (with body-bias $\gamma$, constant-current and $g_{m,\max}$ $V_t$, $\beta$, $S$, DIBL, $I_{\text{on}}/I_{\text{off}}$), $I_D$–$V_{DS}$, $BV_{DSS}$, and quasi-static C–V via Gauss's law in the gate oxide.
- Measurement recipes (doping cuts, $X_j$, layer thickness, sheet resistance $R_s$, transfer metrics) and full DOE sweep + analysis window.
- Integrated `#|` project report builder generating self-contained offline HTML reports with provenance-labeled reference overlays, GDS layouts, PDF page excerpts, and scorecards.
- Built-in structure viewer (`.str` and `.vtu`), run watchdog guardrails, **Settings** dialog, and **Examples** menu.

### SUPREM-IV (Modernized 64-bit Engine & Physics)
- Native 64-bit Linux build (`suprem4/tools/build_native64.py`) with SuiteSparse AMD ordering and UMFPACK direct solver.
- C++ B-rep geometry and meshing core (`suprem4/core`) backed by CDT and Mmg2d for robust deposition, etching, oxidation, and thin-film layering.
- Deck-level `method max.points=` / `method max.nodes=` material-aware Mmg2d coarsening with strict dopant-inventory and silicon-area conservation guards.
- Native continuous temperature ramp support on `diffuse` (`t.final`, `t.rate`, `max.dtemp`).
- Dual-Pearson and tilted implant tables, reversible `{311}` transient enhanced diffusion (`plus.n`, `i311.thr`, `s311.*`), transient activation kinetics (`act.tau.0`, `act.tau.E`, `act.thresh`), polysilicon activation limits (`act.poly`), and phosphorus interface trapping (`trap.max`).
- Calibrated physics defaults in `modelrc` and `calibrated_2026.mod`: conserved intrinsic boron diffusivity (`Dix.0=0.347, Dip.0=0.41, E=3.46 eV`) and Ghezzo-Brown/TSUPREM-4 phosphorus oxide diffusivity (`Dix.0=7.23, Dix.E=4.44 eV`).
- Generated online `help/` man pages and full MkDocs command reference.

### Genius (Modernized Linux Build & Physics)
- Updated build for modern PETSc (3.19–3.24), OpenMPI, CGNS 4.4+, and GCC 14/15.
- Built-in native XML `.vtu` writer (`include/solution/vtk_native.h`, `--without-vtk`) eliminating the VTK 5.8 build requirement.
- Fixed van Dort quantum-mechanical band-gap widening ($\Delta E_g / 2$ partitioning) and 2026-12-02 solver audit fixes; IALM inversion-layer mobility integrated with workbench presets.

### Packaging, Examples & Documentation
- Four complete mask-driven GUI example projects: RIT PMOS150, RIT Sub-CMOS 2014, RIT Advanced CMOS 2014, and UCB CMOS 161.
- Automated `install.sh` source installer, `tcad-selftest`, desktop entry, multi-stage `Dockerfile` (noVNC browser GUI + X11), `INSTALL.md`, and full MkDocs manual.
