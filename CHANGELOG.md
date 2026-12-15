# Changelog

All notable changes in Open TCAD relative to upstream **SUPREM-IV.GS (9433)** and **Genius Open-Source Edition (1.7.4)**.

## [Unreleased] — v0.3.0-dev

- **Tier-1 3D TCAD (`PRISM6` / `PRISM6_FVM` + `TIF3D` + 2D→3D STI extruder):**
  - Implemented 3D 6-node triangular prism elements (`Prism6` and `Prism6_FVM` in `Genius-TCAD-Open/{include,src}/geom/cell_prism6*.{h,cc}`) with exact 2D `Tri3_FVM` Voronoi duals in $X$–$Y$ and orthogonal $Z$-edge Voronoi couplings, wired into `Elem::build`, `Elem::build_clone`, and `Elem::memory_size` in `src/geom/elem.cc`.
  - Extended `TIF3D` (`src/contrib/tif3d/tif3d.{h,cc}`, `src/solution/tif3d_io.cc`) to parse 6-node prisms (`p`) and 4-node quad boundary faces (`q`) and automatically discover outer Neumann boundaries and region-to-region interfaces via `mesh.find_neighbors()`.
  - Added `workbench/extrude_3d.py` to crop and extrude any 2D Genius `device.tif` into a 3D `PRISM6` `TIF3D` mesh with graded $Z$-spacing and optional 3D Shallow Trench Isolation (STI) carving (`z > W/2` half-width symmetry).
  - Verified 3D `DDML1` + `IALM` + `GENIUS_VANDORT=1` on Narrow-Width **UCB CMOS180 STI NMOS** ($L = 0.30\,\mu\text{m}$, $W = 2.50, 0.50, 0.25, 0.15\,\mu\text{m}$), reproducing the 3D STI Inverse Narrow-Width Effect ($\Delta V_T = -130\,\text{mV}$ from $2.50\,\mu\text{m}$ to $0.15\,\mu\text{m}$, $SS$: $79.7 \to 76.6\,\text{mV/dec}$, $I_{\text{off}}/W \propto 1/W$).
  - Added automated 3D regression test `suprem4/tests/test_genius_3d_prism.py` (wired into `tests/run_all.sh`) verifying 3D resistor current conservation/accuracy, VTK export, 2D→3D STI extrusion + `IALM` solve, and 3D viewer 2D/3D cuts.
- **3D Structure Viewer with 2D & 3D cuts (`suprem_viewer/viewer_3d.py`, `suprem_viewer/suprem_viewer.py`, `workbench/app.py`):**
  - Added native 3D `.vtu` (`VTK_WEDGE`/`VTK_TETRA`/`VTK_HEXAHEDRON`) and `.tif3d` support to the Structure Viewer and Workbench file pickers.
  - **3D View mode:** Interactive 3D orbit/zoom with **3D cutaway box/plane cuts** (`X ≤`, `Y ≥`, `Z ≤`), `Mirror Z=0` symmetry toggle, translucent `Fade Oxide` toggle, and scalar field colormaps (`Material`, `potential[V]`, `electron[cm^-3]`, `Net Doping`, `log10`, `abs`).
  - **2D Slice mode:** Exact linear-interpolated **2D planar cuts** along `Z` (`X–Y`), `X` (`Z–Y`), or `Y` (`X–Z`) with an interactive slider, feeding directly into the full 2D viewer (including 1D line cuts, junctions, depletion overlays, and thickness extraction).
- **Workbench 2D→3D Extrude Wizard (`workbench/extrude_3d_wizard.py`, `workbench/app.py`, `workbench/runner.py`):**
  - Added **Extrude 2D device to 3D…** to both the **Process wizards** and **Electrical wizards** menus in the Workbench GUI, with auto-crop to gate, STI / LOCOS isolation selector, optional bottom-of-silicon body contact toggle, **multi-cut 2D→3D synthesis** (`CutSpec` + **+ Add Cut…** dialog supporting arbitrary numbers of `Z-Y` width cuts and `X-Y` Z-band cuts with `max`/`add`/`replace` doping blending and oxide carving), **Preview 3D Structure** (opens directly in the 3D viewer), and **Create & Open 3D Deck** (generates and stages `.tif3d` + `.inp` ready for **Run deck**).
  - Updated `local_tif_inputs` in `workbench/runner.py` to auto-stage `IMPORT TIF3DFile=...` meshes.
  - Added shipped 3D example `decks/ucbcmos161_3d` (**UCB CMOS161 3D: 2×2 µm NMOS, Poly over LOCOS, bottom-of-silicon body contact**) to `decks/examples.json`, verified in 3D Genius (`VT = 0.701–0.747 V` vs measured `0.72 V`).

## [0.2.0] — 2026-12-14

- **`method compress` for LOCOS & poly re-oxidation (`elast.c`, `solve_time.c`, `prepare.c`):**
  - Replaced the unordered 1988 `symfac`/`numfac` linear solver in `suprem4/src/oxide/elast.c` with a compact active-DOF SuiteSparse UMFPACK solve (backed by OpenBLAS) and upgraded `elem_stiff` from 32-bit `float` to `double` with zero-area/modulus guards — speeding up `method compress` LOCOS by **8–15×** on full CMOS meshes (`rit_subcmos2014` LOCOS: >50 min → 3 min; `rit_advcmos2014` two-stage recessed LOCOS: >25 min → 4 min) and improving thin-oxide mesh quality.
  - Fixed a heap buffer overflow in `ramp_track_defects()` (`suprem4/src/diffuse/solve_time.c`, `prepare.c`) when `do_oxide` remeshes and grows `nn` on an oxidizing temperature ramp before `solstep()` reallocates `new[]`/`noni[]` (caught via AddressSanitizer during `rit_subcmos2014` poly re-oxidation).
  - Added automated regression `suprem4/tests/run_compress_locos_poly.py` (wired into `tests/run_all.sh`) covering both LOCOS bird's beak and ramped poly re-oxidation + `regrid device`.
- **Genius solver & transfer-sweep speedup (~4.5× end-to-end on CMOS180):**
  - Optimized `adtl::AutoDScalar` (`Genius-TCAD-Open/include/math/adolc.h`) to eliminate redundant 448-byte `memset` calls on every arithmetic temporary/copy, hoist reciprocal divisions out of derivative loops, and remove the duplicate `std::pow` call in `adtl::pow`; fixed latent `numdir` initialization ordering on insulator-interface elements in `ddm1`, `ddm2`, `dg`, `hall`, and `ebm3`.
  - Optimized `Si_mob_IALM` (`Genius-TCAD-Open/src/material/Si/Si_mob_IALM.cc`) with isothermal temperature-factor caching, exact analytical chain-rule derivatives in scalars, and `BETAN=2`/`BETAP=1`/`ALPHAC=1` fast paths — cutting `SNESJacobianEval` by **4.3×** (`134.7 s → 31.3 s`) and total solve wall time by **2.80×** (`172.8 s → 61.7 s`) on the 27k-node CMOS180 mesh with identical Newton/van Dort iteration counts and drain current matching within `3.1e-10` relative difference.
  - Updated `ID–VGS transfer` sweep generation (`workbench/electrical.py`) to alternate gate sweep direction across `VBS` curves (`start → stop`, `stop → start`, …) and use coarse return steps before high-`VDS` DIBL ramps, cutting multi-`VBS` transfer bias points by ~38% (`693 → 429` on CMOS180).
- **UCB CMOS180 LOCOS & Shallow Trench Isolation (STI) examples:** Added `decks/ucbcmos180` (measured LOCOS baseline from UCB/EECS-2008-168 Table 6) and `decks/ucbcmos180_sti` (experimental 1.5 µm Si trench etch + 250 Å thermal liner oxidation + 2.0 µm TEOS fill + native `etch nitride cmp` planarization) to `decks/examples.json`, with pre-built HTML reports `docs/examples/ucbcmos180.html` and `docs/examples/ucbcmos180_sti.html`.
- **Temperature-adaptive diffusion ramp step (`solve_time.c`):** Keeps full `max.dtemp` (`5 °C`) resolution within `50 °C` of the ramp peak where >90% of Arrhenius diffusion occurs, relaxing to `2×` at `50–120 °C` below peak and `5×` (`25 °C`) below `120 °C` on inert ramps — cutting spike-anneal ramp steps from 70 to ~25 while keeping `run_diffuse_ramp.py` Arrhenius equivalence within `0.26%`.
- **Polysilicon oxidation & `OxNi` regression (`run_poly_oxidation.py`):** Added automated regression test verifying polysilicon oxidation under `method compress` (`125 nm → 105.1 nm` poly over 3 nm `OxNi`) and `OxNi` permittivity PMI export.
- **Native oxynitride (`OxNi`) support & RIT 100 nm Advanced CMOS example:** Fixed an out-of-bounds `index[]` read in `suprem4/src/dbase/thin_film.c` when diffusing with `OxNi` gate dielectrics; added `OxNi` (`mat_id = 5`) export in `suprem_viewer/make_genius_contacts.py` and `workbench/contact_export.py` with automatic `PMI real<PERMITTI>=6.5` on `OxNi` regions (keeping SiO₂ at `3.9`); promoted `decks/rit_advcmos100` to the shipped examples (`decks/examples.json`, `docs/examples/rit_advcmos100.html`).
- **SRIM-2013 fix for 25–35 keV `BF2` implant tables:** Replaced the 1991 copy-pasted `44.5 keV` rows at `25 keV` (and `44.5 keV` Si₃N₄) in `suprem4/data/sup4gs.imp` with SRIM-2013 moments for `SiO2`, `Poly`, and `Si3N4`.
- **OpenBLAS & passive OpenMP for SUPREM-IV:** `build_native64.py` links `-lopenblas` when available, `install.sh` and `Dockerfile` install `libopenblas-dev` / `openblas-devel`, and the SUPREM-IV launchers and workbench runner default to `OMP_WAIT_POLICY=passive` and `OPENBLAS_NUM_THREADS=1` (eliminating idle OpenMP spin-wait and replacing reference netlib BLAS in UMFPACK).
- **Pre-built Docker image & launchers:** GitHub Actions workflow (`.github/workflows/docker.yml`) publishes `ghcr.io/cnassar82/open-tcad:latest`, with double-click launchers for Windows (`packaging/windows/run-docker.bat`) and macOS (`packaging/macos/run-docker.command`).
- **Windows 10/11 WSL2 + WSLg installer:** `packaging/windows/install-wsl2.ps1` sets up Open TCAD inside WSL2 Ubuntu and creates native Windows Desktop and Start Menu shortcuts for the Workbench.

## [0.15.0] — 2026-12-11

### Example flows and reports
- **Six shipped examples** listed in `decks/examples.json` (read by the installer, the **Examples** menu and the test runner): RIT PMOS150, Sub-CMOS 2014, Advanced CMOS 2014, 1991 NPN, silicon-on-glass TFTs, and UCB CMOS161. The RIT 100 nm Advanced CMOS deck stays in the repository as a working deck (`decks/rit_advcmos100`, not shipped): its poly re-oxidation needs polysilicon oxidation. Reference data also ship as CSV (`reference/csv/`).
- **Step-by-step reports:** each example deck describes every checkpoint from its process document (recipe, dose, energy, page) next to the cards, and its report shows the NMOS and PMOS (or each device) cross-section after every step. Reports for all six examples are in `docs/examples/`.
- New **`@step`** report directive: a process-step cross-section with films in flat colours, silicon and poly by net chemical doping (implants show before activation), material boundaries outlined, one panel per device (`device=a,b`) on one doping scale, and a stated depth exaggeration for wide views.

### SUPREM-IV (v0.15)
- **Implant damage, amorphization and SPER:** SRIM damage table `data/sup4gs.dam`, `material silicon amorph.thr=`, Olson–Roth regrowth (`sper.v0`, `sper.E`, `sper.lat`), active limit of regrown silicon (`spe.max`), damage-only `implant fluorine`.
- **Solid-source predeposition** (`diffuse … gas.conc=`, `solid.sol`) and oxidation after an inert predeposition step.
- **Molybdenum** material; column-extrusion deposit for thick films.
- **Three-phase boron Si/SiO₂ interface trap model** (`boron … trap.max=`), exportable to Genius as a spatially varying interface charge.
- **Log-space concentration transfer and OpenMP/UMFPACK coupled diffusion solver.**
- **Unified meshing for small and large devices:** domain-scaled default element size, automatic aspect-ratio guard for wide thin films, thin films vertex-aligned with the silicon interface, an automatic diffusion regrid that only refines, anisotropic silicon grids kept through mesh updates. New `regrid` command and `method keep.grid`. The geometry core is always on.
- **Fixes:** tilted-implant sidewall leak; silicon remesh washout in geometry operations; unbounded silicide mesh growth; a deck without `boundary exposed` now exposes its top line instead of crashing at the first implant; predeposition guards; `print.1d` guard; damage-only implants as the first implant of a run; a short piece of top surface that ends at a domain side (an etch front or a deposited film 2–5 Å from the side) is no longer taken for the side wall, which had collapsed a triangle and made the geometry core refuse the UCB CMOS161 PMOS pad-oxide strip.
- **A rejected command stops the run:** a deck run in batch (as the workbench runs it) stops at the first card SUPREM-IV rejects, with exit code 1 and a message that quotes the card; a misspelt command name stops it the same way. SUPREM used to skip the card and go on, so an inline `# comment` on an implant line removed a p-well implant from a run that completed. An interactive session still reports the error and waits.
- **Gate oxide kept resolved during later oxidations:** the oxidation mesh update applied the deck's `grid.oxide` floor to every oxide, so a dry O₂ step after poly collapsed a 15 nm gate oxide from 7 to 2–3 element rows, and source/drain phosphorus crossed it into the channel (Sub-CMOS 2014 NMOS: 6e16 phosphorus at the channel surface, which made it n-type; 1e15 with the fix). A thin dielectric between two semiconductor regions is now exempt from that floor. Every material-aware regeneration (budget regrid, `regrid`, the fallback after a failed etch repair, the device mesh) now layers such a barrier the same way; the etch fallback used two layers, and a Sub-CMOS spacer etch left the gate oxide three node rows thick.

### Genius and device tests (v0.15)
- **One mobility calibration across inversion and accumulation devices:** IALM's interface-charge scattering refitted on device meshes, `NINT` 4.8e11 → 9.5e11 cm⁻² and the hole coefficient `D1P.COUL` 1.65e14 → 1.07e14 V⁻¹s⁻¹, with accumulation-layer weights `ACC.COUL` = 0.25 and `ACC.SR` = 0.0 (majority-carrier layers sit deeper than inversion layers). K: UCB CMOS161 NMOS 68.3 (measured 68) and PMOS 28.5 (28) µA/V², RIT Sub-CMOS NMOS 45.9 (43.4) µA/V², and accumulation-mode RIT SiOG PFET linear current 5.63 (measured 5.70) µA. The 2026-12-03 values were fitted on process meshes and gave K 32–38 % high once the inversion layer was resolved.
- **RIT Sub-CMOS 2014:** compact 17 µm layout keeping the John Galt 4 µm contact-to-gate spacing with backside body contact and `default_devices` set to the measured $L = 2\,\mu\text{m}$ pair (`nmos_l2`, `pmos_l2`); `contact_res=2000` Ω·µm per side on both NMOS and PMOS (bare Al on n⁺/p⁺, no silicide), matching the John Galt NMOS $g_{m,\max}$ (+6 %), $I_{\text{on}}$ (+5 %) and output family ($V_G = 4\text{–}5$ V within −3 to +7 %) and PMOS $g_{m,\max}$ (+6 %). Tests run at the John Galt test chip's conditions (VT and gm at |VD| = 0.1 V, drive current at |VGS| = 5 V, |VDS| = 4 V, output family to 5 V), with new report checks for gm,max and the drive current; digitized PMOS measured curves (p. 29) added alongside NMOS (pp. 25–27).
- **UCB CMOS161:** phosphorus trapping at the Si/SiO₂ interface (Oh & Ward, capacity 1e14 cm⁻²) in the deck, which brings the PMOS threshold 91 mV closer to the measurement; γ now uses Table 8's definition (φB = kT/q ln(N/ni), `phi_b=0.357` / `0.375`), not 2φF.
- **Device mesh:** Genius solves on a device copy of the process result (`regrid device`, `study-device-mesh.str`). The copy keeps the geometry and contacts, layers the gate dielectric and adds a structured silicon layer under it (first row 1 nm). On the process mesh, one 0.4 µm NMOS gave a linear transconductance that spread 2.6× across meshes of the same doping; on the device mesh the spread is 2 %. Drive currents reported by earlier versions were low because the inversion layer was under-resolved.
- **Bipolar tests:** Gummel plot (`test gummel`: peak gain, NF, NE, IS; fit window above the VBE = 0 leakage) and IC–VCE family (`test icvce`: gain, Early voltage).
- **Interface traps** (`physics dit=`) and **Kelvin contacts** (`CONTACT … Label=a+b`).
- **BVDSS** with the Valdinoci impact-ionization model, gradient-of-quasi-Fermi driving force, TRACE continuation and automatic silicon region; TRACE step-limiter and sub-nA noise fixes.
- A device's tests run side by side; output families alternate their sweep direction.
- In a project run, each device's Genius tests start as soon as its process finishes and overlap the next device's SUPREM-IV process (they used to wait for each other), so a multi-device project finishes in about the sum of the process times plus the last device's tests.
- A Genius step that diverges and is recovered with a smaller step no longer marks the test Failed; a run fails on an abandoned step ("give up"), a failed SOLVE or a non-zero exit.
- Genius TIF output carries potential, carriers and impact ionization.

### Open TCAD Workbench (v0.15)
- **Structure viewer:** signed-log net-doping map, depletion edges, Medici/Genius TIF reader, electrical results and CSV overlays, **Open File** dialog, and header buttons.
- **Measurement recipes:** bipolar metrics, buried-layer sheet resistance, exact silicon top.
- **Mask transforms** `grow`/`shrink`/`shift` on `mask` and `etch … mask=` (Process Wizard, DOE factors).
- **Reports:** field dropdown from `.str`/`.vtu`, CSV overlay on `@profile`, bounds on `@structure` images, a **Report** menu. A several-device directive (`@step`, `@profile`, `@curve`, `@trend` with `device=a,b`) draws the devices that finished and notes the missing ones; one failed device used to remove the whole figure.
- **Editor:** tabs, Ctrl+F find bar, empty start-up deck, New Folder in save dialogs, Etch wizard modes (dry depth, isotropic, CMP, mask).
- **Run limits:** the slow-step ("crawl") rule is off by default. Wall time per step depends on the computer's load, and the 90 s limit stopped healthy runs while several examples ran at once.
- Completed cases of an active batch are reused; a missing process structure is explained; **Output Files** refreshes when shown.
- **Run history:** a run whose folder was deleted outside the workbench is removed from the history by **Delete** or **Remove**; before, both reported an error and kept it.
- **Smooth doping maps** in the viewer (new **smooth** box, on by default) and in report cross-sections (`@step`, `@structure`; `smooth=0` for the flat map): fields are shaded between the nodes with a cubic through the node values, one material at a time, instead of one colour per triangle. Junctions no longer zig-zag along element edges; node values, and so junction positions, are unchanged.
- **Report plots:** `@curve … vbs=0` keeps only the curves at the given |VBS| (e.g. drop body-bias sweeps that have no measured data); `ymin=` / `ymax=` on `@curve` and `@profile` limit the value axis (e.g. `ymin=1e14`).
- **Project website figures** redrawn: smooth cross-sections, I–V against the measurement only, doping profile from 1e14.
- **Sub-CMOS 2014 measured curves:** the John Galt test chip's NMOS (L/W = 2/4 µm) ID–VD family and ID–VG curves, digitized from the curve-tracer screenshots (pp. 25–27) with `digitize_raster.py`, are in the deck's reference data (`reference/digitize_raster.json`). The project website compares the simulated transistor with them, and shows the UCB CMOS161 L = 0.4 µm transfer curves on linear axes.
- **Electrical results open in the viewer's I–V window** from **Output Files** (double-click or **Open selected** on `.dat`, `.csv`, `.tsv`, `*.measurement.json`): measured-data overlays, the device width and an **Extract VT / BVDSS** button in one window; the title shows the test's VT or BVDSS. **Compare DOE curves** keeps the case-comparison plot.
- **Device width in the I–V window:** the *Device width* field starts at the device's `width_um` from `devices.json` (UCB CMOS161 2.5 µm, SiOG 24 µm, PMOS150 200 µm), so simulated currents per µm sit on measured data of the drawn W; it stays editable, and is 1 µm when the device has no width.
- A deck that writes `study-start.str`, `study-device.str` or `study-device-mesh.str` (names the workbench uses itself) is refused with the deck line and what each name is for.
- The SiOG example is listed as "RIT SiOG: silicon-on-glass TFTs" in the examples pull-down and its report title; "(Nassar 2011)" was dropped from the title.

## [0.11.0] — development branch, 2026-12-05 to 2026-12-08 (not released separately)

### Open TCAD Workbench
- **Persistent projects folder & per-project output folders:** `install.sh --projects DIR` sets the projects working directory at install time (default `~/tcad_projects/`, also configurable in **Settings** or `TCAD_PROJECTS`). Projects persist across reinstalls and version upgrades; opening a shipped example copies it into the projects folder without overwriting existing work. Simulation outputs are written into `<project>/runs/` inside each project folder.
- **Delete runs:** **Run results → Delete** removes selected or all finished runs from the run history, and optionally deletes their result files. Running batches are excluded.
- **Extracted Results** pane beside Output Files: every electrical test's scalar results (VT, VT lin, SS, DIBL, β, gm, Ion/Ioff, γ, BVDSS, C–V) and the deck's `@check`/`@measure` notes for the case's device (SUPREM film thickness, junction depth, sheet resistance…) with reference and deviation; CSV export. The project report's `@check` scorecard uses the same evaluation.
- **Artifacts** tab renamed **Output Files**; files are listed in the order they were written, not alphabetically.
- **Stop** button (`Shift+F5`) in the deck editor stops the latest run; **Run results → Stop batch** (was *Cancel batch*) stops the selected batch.
- **Run to line** (`F6`, or right-click a line) runs a SUPREM4 deck up to the step on the cursor line and saves `run-to-line-N.str`. Mask decks are cut after mask rendering, so the partial run keeps the full run's mesh. **Inspect process → Run through step** now uses the same cut. Before, it truncated the deck before rendering, which changed the `maskgrid` mesh of mask decks.
- **Per-device Genius files.** A mask deck's device runs `genius/<device>.inp` (or the file its `devices.json` entry names) on its final process structure: Genius input with `physics` and `test` workbench cards, and `CONTACT` cards placed by GDS label. **Run deck** runs the process and then each selected device's tests. Run on a device file, it reruns only the Genius tests from the latest matching process structure. The examples ship as `process.in` + `genius/*.inp` (their `.doe.json` project files are removed, and `devices.json` keeps only geometry plus `"default_devices"`). The generated Genius decks are byte-identical to those of the old projects for all 25 example tests that had recorded decks.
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
