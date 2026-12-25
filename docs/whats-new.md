# What's New

## Open TCAD v0.46 (in development)

- **RIT 100 nm CMOS now reproduces RIT's own simulation** with the models and default parameters of Athena and Atlas, and compares with the thesis instead of the slides. The PMOS matches: 63 µA/µm at 1.2 V against 62, threshold −0.613 V against −0.586 V. The NMOS gives 216 µA/µm against 299; more than half of the difference comes from the coarse surface mesh of the thesis' NMOS deck.
- **Correction to v0.45:** the 316 µA/µm of this example's NMOS did not mean a match. The transient enhanced diffusion of its extensions used a damage factor fitted at much smaller doses, which made the channel too short.
- **Wafer Fab:** pruned wafers stay valid when you switch one of their devices or variants off in the DOE panel, and apply again when you switch it back on.

## Open TCAD v0.45

### Results that change

- **Finer device mesh under every gate.** Each channel point now has a 1 nm first row, and the poly gate has fine rows too. Results of every transistor with a poly gate can change: the thresholds of UCB CMOS161 and CMOS180 are 14 to 21 mV larger, and the gate C–V of CMOS161 in inversion is 1.5 % too high instead of 12 %.
- **RIT 100 nm CMOS** includes transient enhanced diffusion. The NMOS current at 1.2 V is 316 µA/µm, against 324 in RIT's own simulation (183 before).
- **RIT Sub-CMOS** keeps its mesh through the flow, so its PMOS threshold depends much less on the starting mesh. With the flow of the measured lot, both thresholds are now further from the measurement: 0.84 against 0.75 V and −1.48 against −2.0 V.
- **Silicon-on-glass PFET** refitted on the finer mesh. **RIT PMOS150**, with nothing refitted, is 15 to 20 % below the measured current.
- **Still no process is fully calibrated.** The CMOS161 NMOS threshold falls by 62 mV from 2 to 0.4 µm, where the wafers stay flat (38 mV before). [Model Validation](validation.md) has all the numbers.
- **Example reports:** all 13 were checked for this release, and those whose results changed were made again from new runs. A project you copied earlier keeps its old deck; **Examples… → New copy** gives you the new one.

### Wafer Fab

- **Workers is now the limit:** Genius tests count too, with all their cores. Before, every test of a wafer started at once. All settings are under **Runs in parallel** in the DOE panel.
- **Clean up…** deletes a project's stale runs, all its runs, or the whole project, with a warning first.
- **Curves are named by their bias**, such as `output · VGS = -1 V`, not by a run number. This also works for results you already have.
- **PMOS currents** are drawn as magnitudes in every report.
- **Electrical tests start more safely:** some 100 nm PMOS runs used to stop at the first solve.

### Packaging and manual

- **PDF manual:** attached to every [release](https://github.com/cnassar82/Open_TCAD/releases) on GitHub.
- **macOS launcher:** tested for the first time, on an Intel Mac. Apple Silicon and Docker Desktop on a Mac are not tested.
- **Meshing:** the manual explains when to [keep the grid](meshing.md#keep-the-grid-method-keepgrid), with measured examples.

---

## Open TCAD v0.4

### Calibration (23 December 2026)

- **UCB CMOS161 recalibrated** with oxidation-enhanced and transient enhanced diffusion on, and every example deck uses its constants.
- **IALM mobility has its published surface roughness again.** One value is fitted per process: the interface charge that scatters the channel carriers, `nint=` on the `physics` card. A deck without a series resistance and a charge of its own carries more current than before.
- **UCB CMOS180** is simulated with a 0.40 µm gate, and its report shows UCB's measured curves.
- **RIT 1991 NPN** has a refitted base source: the new boron segregation had raised its gain to 423.
- **No process is fully calibrated yet.** [Model Validation](validation.md) lists what is fitted, what was tested blind and what is still off.

### Simulator fixes that change results

- **SUPREM-IV:** implants, deposits and mesh rebuilds keep their dose on every mesh; oxide at rest no longer swallows dopant and growing oxide takes up its full share; anneals written as temperature steps no longer flood the wafer with interstitials; a failed step stops the run.
- **Genius:** impact ionization was too weak, so breakdown voltages came out too high; the curve tracer follows the current through breakdown; every channel gets the same device mesh.
- The [changelog](https://github.com/cnassar82/Open_TCAD/blob/main/CHANGELOG.md) has the details and numbers.

### Docker

- **Files stay yours:** on Linux the image runs its programs as the owner of the projects folder, and settings outlive the container.
- **Always current:** the launchers for Windows, macOS and Linux get the newest image at every start.
- **Tested before it is published:** each image has run an example through the Wafer Fab page on Linux and Windows.

### Wafer Fab (`tcad-fab`) — new primary browser GUI

- **Browser-based virtual wafer fab (`tcad-fab`):** The Open TCAD GUI (it replaces the Tk **Workbench**, `tcad-workbench`, which is no longer included). Displays a process deck as editable cells (`#%% cell` / `#%% variant` comment markers, keeping decks valid SUPREM-IV files) beside a live **DOE wafer-flow split tree**.
- **In-browser editing & projects:** CodeMirror 6 cell and full-file editors with SUPREM-IV completion, **Process Wizards** (including **Extract measurement** and **Report item**), **Examples…** and **New project…** dialogs, and a GDS **Devices…** editor (1D points, 2D cuts, Mask layers editor, Generic device type, and experimental 2.5D/3D devices).
- **Electrical view, Results & HTML Reports:** Configure per-device Genius tests in the browser (starter templates, live card checks, polarity-aware test forms, Generic solve, contact/physics forms). **Results** tabulates DOE choices, deck `#| @check` values, and extracted electrical metrics with CSV download, and **📄 Report** builds self-contained HTML reports (including from partial runs).
- **Docked 2D/3D Viewer & comparison:** Inspect structures (`.str`, `.vtu`, TIF) in a docked Viewer tab with scalable current-density and E-field vector overlays, compare profiles across wafers, and flag nodes *changed since they ran* (amber ring). **Clean up…** resets a project's `runs/fab/` cache, and **`? Docs`** opens this manual.

### Multiprocessor / parallel execution

- **Parallel wafer & test execution:** Independent process segments and Genius electrical tests run simultaneously across multiple CPU cores.
- **Per-deck and cross-deck concurrency limits:** Set **Workers** per deck in the DOE panel, and cap total concurrent runs across multiple background decks via the shared limit under **⟳ N running** (defaults to your CPU core count, saved in Settings).
- **Separate 3D slot limit:** Experimental 3D/2.5D runs share a dedicated concurrency limit (`fab_slots_3d`, default `1`) because of their higher CPU and memory footprint.
- **Fast updates without recompiling:** `./install.sh --update` updates `tcad-fab`, the viewer, examples, docs, and Python packages while keeping compiled simulators when their sources have not changed.

### 2.5D & 3D simulation *(experimental)*

- **2.5D extrusion & joined cuts *(experimental)*:** Extrude a 2D channel cut into a 3D `PRISM6` / `TIF3D` Genius mesh — uniformly across `width_um`, or shaped across the width by orthogonal 2D width cuts (capturing LOCOS bird's beak, active-edge doping falloff, channel stop, and poly over field oxide) in minutes instead of hours. Configure mesh options via **2.5D mesh…** in the Electrical view.
- **Full 3D window simulation (`process3d`, *experimental*):** Simulate a rectangular GDS layout window directly in 3D using the same process deck, with per-cell `.vtu`/state caching, exact restarts at splits, 3D device meshing for Genius, GDS-label contacts, and a **3D mesh…** form.
- **Epitaxy, sideways etching and stress in 3D *(experimental)*:** grow faceted, doped silicon, SiGe or Si:C; recess or release a buried layer; solve the lattice-misfit stress and pass it to Genius. Enough for FinFETs and gate-all-around nanosheets, with a worked example in [3D Devices](process-3d.md).
- **Structure Viewer updates:** GPU WebGL2 3D/2.5D viewer with live cutaway sliders and 2D slices; separate **Net doping** (all dopant, showing implants immediately) and **Net active doping** fields.

---

## Open TCAD v0.2 – v0.3

- **`method compress` speedup (8–15×):** Replaced the legacy unordered elastic solver in `elast.c` with SuiteSparse UMFPACK + OpenBLAS and `double`-precision element stiffness; fixed a ramp-oxidation defect-tracking buffer overflow.
- **Genius solver speedup (~4.5× end-to-end on CMOS180):** Optimized `adtl::AutoDScalar` and `Si_mob_IALM` (analytical chain-rule derivatives and isothermal caching) and alternated sweep directions across `VBS` curves.
- **Temperature-adaptive diffusion ramp stepping:** Full `max.dtemp` resolution near ramp peak with relaxed steps well below peak.
- **New examples & materials:** Added **UCB CMOS180** (0.30 µm LOCOS) and **RIT 100 nm Advanced CMOS** (`OxNi` gate dielectric support); updated SRIM-2013 `BF2` tables; added `libopenblas-dev` linking and passive OpenMP defaults.
- **Packaging:** Pre-built Docker image workflow (`ghcr.io/cnassar82/open_tcad:latest`), Windows/macOS Docker launchers, and a Windows WSL2 + WSLg installer.

---

## Open TCAD v0.15

### Example flows and reports

- **Six example projects** (`decks/examples.json`): RIT PMOS150, Sub-CMOS 2014, Advanced CMOS 2014, the 1991 bipolar NPN, the silicon-on-glass TFTs, and UCB CMOS161. Each is one mask deck for every device of its layout, with per-device Genius files and reference data as JSON and CSV.
- **Step-by-step reports.** Every example's report now walks through the process one checkpoint at a time: the step as the process document describes it (recipe, dose, energy, page), and the simulated cross-section for the NMOS and PMOS (or each device) after it. The new `@step` report directive draws these figures: films in flat colours, silicon by net chemical doping, so implants show before they are annealed.
- Reports for all six examples ship in `docs/examples/`.

### SUPREM-IV

- **Implant damage, amorphization and solid-phase epitaxial regrowth.** SRIM damage tables (`sup4gs.dam`), `material silicon amorph.thr=`, Olson–Roth regrowth (`sper.v0`, `sper.E`, `sper.lat`), and the active limit of regrown silicon (`spe.max`). `implant fluorine` is a damage-only pre-amorphization implant. Low-temperature (600 °C) source/drain activation now works.
- **Solid-source predeposition:** `diffuse … boron gas.conc=` and `diffuse … phosphorus solid.sol` hold the exposed silicon at a surface concentration (planar BN and phosphorus sources).
- **Furnace gas flows:** `diffuse f.o2= f.h2= f.steam= f.n2= f.ar= f.hcl=` compute the oxidant partial pressure (pyrogenic steam, HCl).
- **Implants:** `mult.rot=` symmetric multi-rotation implants; SRIM-2013 high-energy B, P and As moments and dual-Pearson channeling entries; negative tilts handled.
- **Materials:** molybdenum; titanium silicide from `deposit titanium` + anneal (TSUPREM-4 growth law).
- **Boron interface trapping:** a three-phase Si/SiO₂ trap model (`boron … trap.max=`); the trapped charge can be passed to Genius as a spatially varying interface charge.
- **Meshing for small and large devices with one rule:** a domain-scaled largest element, an automatic aspect-ratio guard for wide thin films, thin films aligned vertex for vertex with the silicon, and an automatic regrid that only refines. New `regrid` command (`hmax`, `decades`, `hmin`, `hgrad`, `scale`, `coarsen`) and `method keep.grid`. The geometry core is always on.
- **Speed:** log-space concentration transfer and an OpenMP/UMFPACK coupled diffusion solver (up to 38× faster diffusion steps on large meshes); no silicon remesh while photoresist masks are on the wafer.
- **A rejected command stops the run:** a card SUPREM-IV cannot read (an unknown parameter, a `#` comment after a card) or a misspelt command name now stops a batch run at once, with a message quoting the card, instead of being skipped while the run carries on.
- **Robustness:** a deck without `boundary exposed` exposes its top line (it used to crash on the first implant); epitaxial deposition on narrow columns no longer smears the substrate doping into the new layer; tilted implants no longer leak through sidewalls; temperature ramps track point defects and trapped interstitials without the spurious interstitial flood of a ramp-up.

### Genius and device tests

- **Device mesh:** Genius solves on a device copy of each process result, with a structured silicon layer under the gate (first row 1 nm). Drive currents no longer depend on the process mesh: the transconductance spread across meshes of one 0.4 µm NMOS fell from 2.6× to 2 %. Currents are higher than in earlier versions, which under-resolved the inversion layer ([Device Simulation](device-simulation.md#the-device-mesh)).
- **Bipolar tests:** `test gummel` (IC and IB against VBE; peak gain, NF, NE, IS) and `test icvce` (IC–VCE family at fixed base currents; gain and Early voltage).
- **Interface traps:** `physics dit=` places uniform interface traps on every Si/insulator interface.
- **Kelvin contacts:** `CONTACT … Label=a+b` wires the conductors under several GDS labels to one electrode.
- **Breakdown:** BVDSS uses the Valdinoci impact-ionization model with the gradient-of-quasi-Fermi driving force and a curve tracer through the knee.
- The tests of a device run side by side, one per core; output families alternate their sweep direction.
- In a project run, a device's Genius tests overlap the next device's SUPREM-IV process instead of waiting for it.
- Genius exports potential, carriers and impact ionization in its TIF output.

### Workbench

- **Structure viewer:** signed-log net-doping map, depletion edges on Genius results, Medici/Genius TIF reader, overlays of several electrical results and CSV data, and a **Structure viewer** / **Open result** button in the header.
- **Report menu:** **Build project report (all devices)**, case reports from the editor or from a run snapshot, and **Preview report (no run data)**. `@structure` takes `xmin`/`xmax`/`ymin`/`ymax`; `@profile` overlays CSV data (`csv=`).
- **Mask transforms:** `grow`, `shrink` and `shift` on `mask` and `etch … mask=` cards (also in the Process Wizard and as DOE factors).
- **Editor:** tabs, Ctrl+F find bar, an empty start-up deck, **New Folder** in save dialogs; the Etch wizard offers dry depth, isotropic, CMP and mask modes.
- Completed cases of an active batch are reused, and a missing process structure is explained.

---

## Open TCAD v0.1

Open TCAD builds on **SUPREM-IV.GS (9433)** and **Genius Open-Source Edition (1.7.4)** with a unified desktop workbench, modern 64-bit numerical engines, and calibrated semiconductor process and device physics.

### Open TCAD Workbench (New)

- **Single GUI workflow:** Create, edit, run, inspect, measure, and report full process-to-device flows without writing shell or Python wrapper scripts.
- **Mask-driven process flows:** Link one `process.in` to a GDSII layout (`layout/devices.json`) so NMOS, PMOS, gate-length splits, capacitors, and monitor columns are generated from a single process specification.
- **Automated electrical characterization:** Assign contacts from GDS labels, run $I_D$–$V_{GS}$ (with body-bias $\gamma$, constant-current and $g_{m,\max}$ $V_t$, $\beta$, $S$, DIBL, $I_{\text{on}}/I_{\text{off}}$), $I_D$–$V_{DS}$, $BV_{DSS}$, and quasi-static $C$–$V$ sweeps.
- **Measurement recipes & DOE:** Extract $t_{\text{ox}}$, $X_j$, doping cuts, sheet resistance $R_s$, and electrical metrics across full-factorial or Latin-hypercube sweeps.
- **Self-contained HTML project reports:** Embed `#|` markdown notes and report directives directly in `process.in` and build offline reports with provenance-labeled reference overlays and PDF page excerpts.
- **Built-in guardrails & Settings:** Run watchdog limits (point blow-up, stall, timeout) and curated simulator options configured in **Settings**.

### SUPREM-IV Modernization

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

### Genius Modernization

- **Modern Linux build:** Compiles cleanly against distribution PETSc 3.19–3.24, OpenMPI, CGNS 4.4+, and GCC 14/15.
- **Native `.vtu` XML writer (`--without-vtk`):** Eliminates the legacy VTK 5.8 build requirement while producing standard appended base64 `.vtu` files readable by the workbench viewer, C–V extractor, and ParaView.
- **Calibrated device models:** Integrated **IALM** inversion-layer mobility preset and corrected **van Dort** quantum-mechanical band-gap widening ($\Delta E_g / 2$ partitioning).
