# Open TCAD

**Open TCAD** is a desktop semiconductor process and device simulation suite built around the **Open TCAD Workbench** GUI, uniting an extensively modernized 64-bit **SUPREM-IV** process simulator with the **Genius** finite-volume device simulator.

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
docker build -t open-tcad:0.1 .
docker run --rm -p 6080:6080 -v "$PWD:/work" open-tcad:0.1
```

Open `http://localhost:6080/vnc.html?autoconnect=1&resize=scale` in your browser.

### Option B — Native Linux install (Ubuntu 24.04/26.04, Debian 12+, Fedora 41+)

```bash
git clone https://github.com/cnassar82/Open_TCAD.git
cd Open_TCAD
./install.sh --prefix "$HOME/open-tcad" --deps install
~/open-tcad/bin/tcad-workbench
```

See [INSTALL.md](INSTALL.md) for full details, manual build steps, and troubleshooting.

### First run in the Workbench

1. Launch **Open TCAD Workbench** (`tcad-workbench` or from your desktop application menu).
2. Choose **Examples** and open one of the six shipped technology projects (for example, **RIT Advanced CMOS 2014**).
3. Click **Devices** to inspect the GDS cells and 2D cut lines.
4. Click **Run deck** (`F5`) to run the process flow and each device's electrical tests.
5. Open **Report → Build project report (all devices)** to generate a self-contained HTML report.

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

- **Open TCAD Workbench:** Editor with process/electrical/contact wizards, GDS mask-cut **Devices** dialog, built-in structure and doping viewer (`.str`, `.vtu`, TIF), process & electrical measurement recipes, Design of Experiments (DOE) sweeps and analysis window, run watchdog limits, **Settings** dialog, and rich `#|` HTML report builder.
- **Modernized 64-bit SUPREM-IV:** New C++ geometry & meshing core (`CDT` + `Mmg2d`), material-aware node-budget coarsening (`method max.points=...`), thin-film multi-layer mesh enforcement, AMD ordering + UMFPACK finite-element solver, native continuous `diffuse` temperature ramps (`t.final`, `t.rate`, `max.dtemp`), dual-Pearson and tilted implant tables, reversible `{311}` TED, activation kinetics (`act.tau.0/E`, `act.poly`), phosphorus and boron interface trapping, implant damage with amorphization and solid-phase epitaxial regrowth, solid-source predeposition, furnace gas flows, titanium salicide, and calibrated 2026 physics defaults (`calibrated_2026.mod`).
- **Modernized Genius:** Builds cleanly on modern Linux (PETSc 3.24+, OpenMPI, CGNS 4.5, GCC 15), includes a built-in native `.vtu` writer (no VTK 5.8 dependency required), calibrated IALM inversion-layer mobility, and corrected van Dort quantum-mechanical threshold shift. The workbench drives MOSFET ($I_D$–$V_G$, $I_D$–$V_D$, $BV_{DSS}$), MOS capacitor (quasi-static $C$–$V$) and bipolar (Gummel, $I_C$–$V_{CE}$) tests with automatic parameter extraction.

---

## Documentation

- **Full Manual:** `docs/` (build locally with MkDocs or see `docs/open-tcad-manual.pdf` in the release assets).
- **Installation Guide:** [INSTALL.md](INSTALL.md)
- **Changes since upstream SUPREM-IV.GS & Genius 1.7.4:** [CHANGELOG.md](CHANGELOG.md)
- **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md)
- **Licensing & Third-Party Notices:** [LICENSE](LICENSE) and [NOTICE](NOTICE)
