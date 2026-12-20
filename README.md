# Open TCAD

**Open TCAD** is a desktop semiconductor process and device simulation suite built around the **Open TCAD Wafer Fab** (`tcad-fab`) browser GUI, uniting an extensively modernized 64-bit **SUPREM-IV** process simulator with the **Genius** finite-volume device simulator. (The legacy Tk **Workbench**, `tcad-workbench`, is also still included.)

Design a CMOS process once from a GDS layout and a single mask-driven process deck, simulate every transistor and test structure from the workbench, run I–V and quasi-static C–V device sweeps, extract parameters ($V_t$, $S$, DIBL, $\gamma$, $I_{\text{on}}/I_{\text{off}}$, $R_s$, $X_j$, $t_{\text{ox}}$), and build self-contained HTML engineering reports comparing simulation against reference data.

**Project website: <https://cnassar82.github.io/Open_TCAD/>**: the history of SUPREM, what this project rebuilds, and the measured comparisons.

<p align="center">
  <img src="pages/img/ucb161_nmos_l04_cross_section.png" alt="Simulated UC Berkeley CMOS161 NMOS with a 0.4 µm gate, coloured by net doping" width="820">
</p>
<p align="center">
  <img src="pages/img/ucb161_nmos_sd_srp.png" alt="NMOS source/drain doping: this work, measured SRP and UCB TSUPREM-4" width="405">
  <img src="pages/img/ucb161_nmos_l04_idvg.png" alt="NMOS ID-VG at 0.05 and 3.3 V: this work against measured" width="405">
</p>
<p align="center"><em>UC Berkeley CMOS161, 0.4 µm NMOS (run of 13 Dec 2026). Top: the finished device. Left: source/drain doping; the simulated junction lands at the measured SRP depth. Right: transfer curves against the measurement.</em></p>

---

## Quick Start

### Option A — Docker (any OS, runs in your browser)

```bash
docker run --rm -p 8765:8765 -v "$HOME/tcad_projects:/work" ghcr.io/cnassar82/open_tcad:latest
```

Open the `http://localhost:8765/fab.html#t=...` URL printed in the terminal to use **Open TCAD Wafer Fab** directly in your browser. For one-click launch (auto-pulls and opens your browser when ready), use the OS launcher scripts (`packaging/windows/run-docker.bat`, `packaging/macos/run-docker.command`, `packaging/linux/run-docker.sh`) or run `docker compose up` from a checkout. To launch the legacy Tk workbench via noVNC instead, pass `-p 6080:6080` and append `workbench`.

### Option B — Native Linux install (Ubuntu 24.04/26.04, Debian 12+, Fedora 41+)

```bash
git clone https://github.com/cnassar82/Open_TCAD.git
cd Open_TCAD
./install.sh --prefix "$HOME/open-tcad" --deps install
~/open-tcad/bin/tcad-fab
```

The legacy Tk workbench remains available at `~/open-tcad/bin/tcad-workbench`.

See [INSTALL.md](INSTALL.md) for full details, manual build steps, and troubleshooting.

### First run in Wafer Fab (`tcad-fab`)

1. Launch **Open TCAD Wafer Fab** (`tcad-fab` or from your desktop application menu).
2. Click **Examples…** and open one of the shipped technology projects (for example, **RIT Advanced CMOS 2014** or **UCB CMOS 161**).
3. Click **Devices…** in the DOE panel to inspect the GDS cells and 1D points, 2D cuts, 2.5D devices *(experimental)*, or 3D windows *(experimental)*.
4. Set **Workers** in the DOE panel to run wafers and tests in parallel across CPU cores, then click **▶ Run wafers**.
5. Click finished nodes to inspect structures in the docked Viewer, or switch to **Results** to view deck checks and extracted electrical metrics.

---

## Shipped Example Technology Flows

All six examples are **single mask-driven process decks** (`process.in` + GDS layout + one Genius file per device) — NMOS, PMOS, multiple gate lengths, and test monitors are rendered automatically from one deck. Each ships with an HTML report (`docs/examples/`) that walks through the process step by step against the source documents:

| Example | Technology | Devices | Reference Data |
|---|---|---|---|
| **RIT PMOS150** (`decks/rit_pmos150`) | Metal-gate PMOS on n-Si | $L = 10, 20, 40\,\mu\text{m}$ | Measured Nanospec $t_{\text{ox}}$, 4-pt $R_s$, measured $I_D$–$V_D$ / $I_D$–$V_G$ (p. 76), RIT Athena profile |
| **RIT Sub-CMOS 2014** (`decks/rit_subcmos2014`) | 1.0 µm twin-well LOCOS CMOS | NMOS & PMOS ($L = 2.0\,\mu\text{m}$ default, $1.0\,\mu\text{m}$ optional) | RIT targets (p. 11), hand calculations (pp. 52, 74), poly $R_s$, measured John Galt $I_D$–$V_G$ / $I_D$–$V_D$ (pp. 25–29) |
| **RIT Advanced CMOS 2014** (`decks/rit_advcmos2014`) | 0.50 µm dual-poly CMOS | NMOS & PMOS ($L = 0.50, 0.40, 0.35\,\mu\text{m}$) | Digitized RIT Athena doping profiles & Atlas $I_D$–$V_G$ (pp. 47–49) |
| **UCB CMOS 161** (`decks/ucbcmos161`) | 0.35 µm measured CMOS baseline | NMOS & PMOS ($L = 0.4, 1.0, 2.0\,\mu\text{m}$), gate cap, S/D monitors | Measured SRP profiles, gate C–V, $I_D$–$V_G$, $I_D$–$V_D$, $V_t(L)$, Table 8 |
| **RIT SiOG TFTs** (`decks/rit_siog_tft`) | Silicon-on-glass thin-film transistors, 600 °C max | NFET & PFET ($L = 4$–$24\,\mu\text{m}$) | Measured PFET $I_D$–$V_G$, $I_D$–$V_D$ (Nassar 2011) |
| **RIT 1991 NPN** (`decks/rit_npn1991`) | Triple-diffused bipolar, planar solid sources | Vertical NPN | Measured sheet resistances, gain, Early voltage, $I_C$–$V_{CE}$ |

---

## Key Capabilities

- **Open TCAD Wafer Fab (`tcad-fab`):** The new browser GUI displaying a process deck as editable cells beside the live DOE wafer-flow split tree, with **Process Wizards**, GDS **Devices…** editor (1D points, 2D cuts, and **experimental 2.5D & 3D** devices), **Electrical** test editor, docked 2D/3D **Viewer**, cross-wafer profile comparison, and **Results** table with CSV export. Runs are cached per node and restart at splits.
- **Multiprocessor / Parallel Execution:** Configurable per-deck **Workers** and a shared cross-deck concurrency limit (defaulting to your CPU core count) run SUPREM-IV segments and Genius electrical tests in parallel across CPU cores. Heavy 3D runs have a separate concurrency limit (`fab_slots_3d`, default `1`).
- **2.5D & 3D Simulation *(experimental)*:**
  - **2.5D *(experimental)*:** Extrude a 2D cut into a 3D device mesh (uniformly, or shaped across the width by orthogonal width cuts for bird's beak and narrow-width effects) and run 3D Genius electrical tests.
  - **3D *(experimental)*:** Simulate a rectangular GDS window directly in 3D with `process3d`, mesh it for Genius, and run 3D electrical tests.
- **Legacy Open TCAD Workbench (`tcad-workbench`):** The classic Tk desktop GUI with editor, wizards, GDS mask-cut **Devices** dialog, built-in structure and doping viewer (`.str`, `.vtu`, TIF), measurement recipes, DOE sweeps, run watchdog limits, and rich `#|` HTML report builder.
- **Modernized 64-bit SUPREM-IV:** New C++ geometry & meshing core (`CDT` + `Mmg2d`), material-aware node-budget coarsening (`method max.points=...`), thin-film multi-layer mesh enforcement, AMD ordering + UMFPACK finite-element solver, native continuous `diffuse` temperature ramps (`t.final`, `t.rate`, `max.dtemp`), dual-Pearson and tilted implant tables, reversible `{311}` TED, activation kinetics (`act.tau.0/E`, `act.poly`), phosphorus and boron interface trapping, implant damage with amorphization and solid-phase epitaxial regrowth, solid-source predeposition, furnace gas flows, titanium salicide, and calibrated 2026 physics defaults (`calibrated_2026.mod`).
- **Modernized Genius:** Builds cleanly on modern Linux (PETSc 3.24+, OpenMPI, CGNS 4.5, GCC 15), includes a built-in native `.vtu` writer (no VTK 5.8 dependency required), calibrated IALM inversion-layer mobility, and corrected van Dort quantum-mechanical threshold shift. The workbench drives MOSFET ($I_D$–$V_G$, $I_D$–$V_D$, $BV_{DSS}$), MOS capacitor (quasi-static $C$–$V$) and bipolar (Gummel, $I_C$–$V_{CE}$) tests with automatic parameter extraction.

---

## Documentation

- **Full Manual:** `docs/` (build locally with MkDocs or see `docs/open-tcad-manual.pdf` in the release assets).
- **Installation Guide:** [INSTALL.md](INSTALL.md)
- **Changes since upstream SUPREM-IV.GS & Genius 1.7.4:** [CHANGELOG.md](CHANGELOG.md)
- **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md)
- **Licensing & Third-Party Notices:** [LICENSE](LICENSE) and [NOTICE](NOTICE)
