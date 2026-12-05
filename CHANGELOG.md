# Changelog

All notable changes in Open TCAD relative to upstream **SUPREM-IV.GS (9433)** and **Genius Open-Source Edition (1.7.4)**.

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
