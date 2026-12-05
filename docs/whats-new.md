# What's New in Open TCAD v0.1

Open TCAD builds on **SUPREM-IV.GS (9433)** and **Genius Open-Source Edition (1.7.4)** with a unified desktop workbench, modern 64-bit numerical engines, and calibrated semiconductor process and device physics.

## Open TCAD Workbench (New)

- **Single GUI workflow:** Create, edit, run, inspect, measure, and report full process-to-device flows without writing shell or Python wrapper scripts.
- **Mask-driven process flows:** Link one `process.in` to a GDSII layout (`layout/devices.json`) so NMOS, PMOS, gate-length splits, capacitors, and monitor columns are generated from a single process specification.
- **Automated electrical characterization:** Assign contacts from GDS labels, run $I_D$–$V_{GS}$ (with body-bias $\gamma$, constant-current and $g_{m,\max}$ $V_t$, $\beta$, $S$, DIBL, $I_{\text{on}}/I_{\text{off}}$), $I_D$–$V_{DS}$, $BV_{DSS}$, and quasi-static $C$–$V$ sweeps.
- **Measurement recipes & DOE:** Extract $t_{\text{ox}}$, $X_j$, doping cuts, sheet resistance $R_s$, and electrical metrics across full-factorial or Latin-hypercube sweeps.
- **Self-contained HTML project reports:** Embed `#|` markdown notes and report directives directly in `process.in` and build offline reports with provenance-labeled reference overlays and PDF page excerpts.
- **Built-in guardrails & Settings:** Run watchdog limits (point blow-up, stall, timeout) and curated simulator options configured in **Settings**.

## SUPREM-IV Modernization

- **Native 64-bit Linux build** with SuiteSparse **AMD** matrix ordering and **UMFPACK** direct finite-element solver.
- **C++ Geometry & Meshing Core (`suprem4/core`):** Constrained Delaunay Triangulation (**CDT**) and anisotropic **Mmg2d** adaptation replace fragile legacy triangle surgery during deposition, polygon/isotropic etching, planarization, and oxidation.
- **Deck-level mesh point budget (`method max.points=` / `max.nodes=`):** Material-aware Mmg2d coarsening caps 2D node counts with strict dopant-inventory ($\le 10^{-3}$) and silicon-area ($\le 0.1\%$) conservation guards, cutting long CMOS anneal times by up to $6\times$.
- **Thin-film multi-layer enforcement:** Guarantees at least 4 element layers across thin gate oxides prior to diffusion to eliminate numerical dopant leakage.
- **Native continuous temperature ramps:** `diffuse t.final=... t.rate=... max.dtemp=...` integrates furnace ramps smoothly without step-staircase approximations.
- **Calibrated 2026 physics (`modelrc` and `calibrated_2026.mod`):**
  - Dual-Pearson and tilted ion-implant tables (including SRIM P-in-nitride tables).
  - Reversible `{311}` transient enhanced diffusion (`plus.n`, `i311.thr`, `s311.*`) and boron-interstitial clustering (`BCL`).
  - Transient activation kinetics (`act.tau.0`, `act.tau.E`, `act.thresh`) and polysilicon activation limits (`act.poly`).
  - Phosphorus interface trapping (`trap.max`).
  - Conserved intrinsic boron diffusivity (`Dix.0=0.347`, `Dip.0=0.41`, `E=3.46 eV`) and Ghezzo-Brown/TSUPREM-4 phosphorus diffusivity in $\text{SiO}_2$ (`Dix.0=7.23`, `Dix.E=4.44 eV`).
- **Online `man` help pages** generated directly from `suprem.key`.

## Genius Modernization

- **Modern Linux build:** Compiles cleanly against distribution PETSc 3.19–3.24, OpenMPI, CGNS 4.4+, and GCC 14/15.
- **Native `.vtu` XML writer (`--without-vtk`):** Eliminates the legacy VTK 5.8 build requirement while producing standard appended base64 `.vtu` files readable by the workbench viewer, C–V extractor, and ParaView.
- **Calibrated device models:** Integrated **IALM** inversion-layer mobility preset and corrected **van Dort** quantum-mechanical band-gap widening ($\Delta E_g / 2$ partitioning).
