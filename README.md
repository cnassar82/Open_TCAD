# Open TCAD

**Open TCAD** is an open-source semiconductor process and device simulation suite. Its main interface is **Open TCAD Wafer Fab** (`tcad-fab`), a browser GUI that connects a 64-bit **SUPREM-IV** process simulator with the **Genius** finite-volume device simulator.

Define a process once with a GDS layout and a single mask-driven deck, simulate every transistor and test structure in parallel, run I–V and quasi-static C–V sweeps, extract parameters (*V*<sub>t</sub>, *S*, DIBL, γ, *I*<sub>on</sub>/*I*<sub>off</sub>, *R*<sub>s</sub>, *X*<sub>j</sub>, *t*<sub>ox</sub>), and generate self-contained HTML reports comparing your runs against measured data.

**Project website: <https://cnassar82.github.io/Open_TCAD/>**: the history of SUPREM, what this project rebuilds, and the measured comparisons.

<p align="center">
  <img src="pages/img/ucb161_nmos_l04_cross_section.png" alt="Simulated UC Berkeley CMOS161 NMOS with a 0.4 µm gate, coloured by net doping" width="820">
</p>
<p align="center">
  <img src="pages/img/ucb161_nmos_sd_srp.png" alt="NMOS source/drain doping: this work, measured SRP and UCB TSUPREM-4" width="405">
  <img src="pages/img/ucb161_cmos_l04_idvg.png" alt="PMOS and NMOS ID-VG at 0.05 and 3.3 V: this work against measured" width="405">
</p>
<p align="center"><em>UC Berkeley CMOS161 with 0.4 µm gates (run of 24 Dec 2026). Top: the finished NMOS. Left: its source/drain doping; the simulated junction is about 0.03 µm deeper than the measured one. Right: transfer curves against the measurement; the simulated NMOS turns on too early. <a href="docs/validation.md">What matches and what does not</a>.</em></p>

---

## Quick Start

### Option A — Docker (Windows, macOS, and Linux)

```bash
docker run --rm -p 127.0.0.1:8765:8765 -v "$HOME/tcad_projects:/work" ghcr.io/cnassar82/open_tcad:latest
```

*(On Windows Command Prompt, replace `"$HOME/tcad_projects:/work"` with `"%USERPROFILE%\tcad_projects:/work"`.)*

Open the `http://localhost:8765/fab.html#t=...` URL printed in the terminal to run **Open TCAD Wafer Fab** in your browser. For one-click startup (gets the newest image and opens your browser when ready), use the OS launchers (`packaging/windows/run-docker.bat`, `packaging/macos/run-docker.command`, `packaging/linux/run-docker.sh`) or run `docker compose up` from a checkout. Your projects are kept in `tcad_projects` in your home folder; on Linux, create it first (`mkdir -p ~/tcad_projects`) so that it belongs to you.

### Option B — Native Linux install (Ubuntu 24.04/26.04, Debian 12+, Fedora 41+)

```bash
git clone https://github.com/cnassar82/Open_TCAD.git
cd Open_TCAD
./install.sh --prefix "$HOME/open-tcad" --deps install
~/open-tcad/bin/tcad-fab
```

See [INSTALL.md](INSTALL.md) for full details, manual build steps, and troubleshooting.

### First run in Wafer Fab (`tcad-fab`)

1. Launch **Open TCAD Wafer Fab** (`tcad-fab` or from your desktop application menu).
2. Click **Examples…** and open one of the shipped technology projects (for example, **RIT Advanced CMOS 2014** or **UCB CMOS 161**).
3. Click **Devices…** in the DOE panel to inspect the GDS cells and 1D points, 2D cuts, 2.5D devices *(experimental)*, or 3D windows *(experimental)*.
4. Set **Workers** in the DOE panel to run wafers and tests in parallel across CPU cores, then click **▶ Run wafers**.
5. Click finished nodes to inspect structures in the docked Viewer, or switch to **Results** to view deck checks and extracted electrical metrics.

---

## Shipped Example Technology Flows

Thirteen mask-driven process decks ship in `decks/examples.json` (`process.in` + GDS layout + one Genius file per device), so NMOS, PMOS, multiple gate lengths, and test monitors all come from a single deck. Each has a pre-built HTML report in `docs/examples/`, made from a complete run in the Wafer Fab page (24 December 2026). The last column says what it is compared with, and whether that is measured or itself a simulation:

| Example | Technology | Devices | Reference Data |
|---|---|---|---|
| **RIT PMOS150** (`decks/rit_pmos150`) | Metal-gate PMOS on n-Si | *L* = 10, 20, 40 µm | Measured Nanospec *t*<sub>ox</sub>, 4-pt *R*<sub>s</sub>, measured *I*<sub>D</sub>–*V*<sub>D</sub> / *I*<sub>D</sub>–*V*<sub>G</sub> (p. 76), RIT Athena profile |
| **RIT Sub-CMOS 2014** (`decks/rit_subcmos2014`) | 1.0 µm (λ = 0.5 µm) twin-well LOCOS CMOS | NMOS & PMOS (*L* = 2.0 µm default, 1.0 µm optional) | RIT targets (p. 11), hand calculations (pp. 52, 74), poly *R*<sub>s</sub>, measured John Galt *I*<sub>D</sub>–*V*<sub>G</sub> / *I*<sub>D</sub>–*V*<sub>D</sub> (pp. 25–29) |
| **RIT Advanced CMOS 2014** (`decks/rit_advcmos2014`) | 0.50 µm dual-poly CMOS | NMOS & PMOS (*L* = 0.50, 0.40, 0.35 µm) | Digitized RIT Athena doping profiles & Atlas *I*<sub>D</sub>–*V*<sub>G</sub> (pp. 47–49) |
| **RIT Advanced CMOS 100** (`decks/rit_advcmos100`) | 100 nm dual-poly CMOS *(drive currents 40–60 % below the reference)* | NMOS & PMOS (125 nm drawn gate; 1 µm optional) | RIT Athena doping profiles and Atlas *I*<sub>D</sub>–*V*<sub>G</sub> / *I*<sub>D</sub>–*V*<sub>D</sub> |
| **UCB CMOS 161** (`decks/ucbcmos161`) | 0.35 µm measured CMOS baseline | NMOS & PMOS (*L* = 0.4, 1.0, 2.0 µm), gate cap, S/D monitors, optional 2.5D/3D | Measured SRP profiles, gate C–V, *I*<sub>D</sub>–*V*<sub>G</sub>, *I*<sub>D</sub>–*V*<sub>D</sub>, *V*<sub>t</sub>(*L*), Table 8 |
| **UCB CMOS 161 3D** (`decks/ucbcmos161_3d`) | 3D window flow of UCB CMOS 161 *(experimental)* | 3D NMOS (`process3d`) | Same UCB CMOS 161 reference baseline |
| **UCB CMOS 180** (`decks/ucbcmos180`) | 0.35 µm-class LOCOS CMOS | NMOS & PMOS (0.30 µm drawn gate, simulated 0.40 µm; 1 µm optional) | Measured *I*<sub>D</sub>–*V*<sub>G</sub>, *I*<sub>D</sub>–*V*<sub>D</sub>, body effect, Table 6 |
| **UCB CMOS 180 STI** (`decks/ucbcmos180_sti`) | The same with shallow trench isolation *(thresholds 0.07–0.14 V too low)* | NMOS & PMOS (0.30 µm gate; 1 µm optional) | Table 6, measured on the LOCOS wafers |
| **RIT SiOG TFTs** (`decks/rit_siog_tft`) | Silicon-on-glass thin-film transistors, 600 °C max | NFET & PFET (*L* = 4–24 µm) | Measured PFET *I*<sub>D</sub>–*V*<sub>G</sub>, *I*<sub>D</sub>–*V*<sub>D</sub> (Nassar 2011) |
| **RIT 10 nm FinFET** (`decks/rit_finfet10nm`) | 3D bulk FinFET, high-k metal gate, 20 nm gate *(experimental)* | 3D n-FinFET (fin 6 nm default; 8, 12, 14 nm) | Thesis simulation: *I*<sub>D</sub>–*V*<sub>G</sub>, swing, DIBL, GIDL (Walke 2017) |
| **PoliTo 5 nm-fin FinFET** (`decks/polito_finfet5nm`) | 3D bulk FinFET, epitaxial source/drain, 25 nm gate *(experimental: on-current about 3× too low)* | 3D n- and p-FinFET | Thesis simulation: *I*<sub>D</sub>–*V*<sub>G</sub>, swing (Pelosi 2021) |
| **PoliTo 14 nm nanosheet** (`decks/polito_nanosheet14nm`) | 3D gate-all-around FET, three stacked sheets, 14 nm gate *(experimental)* | 3D n- and p-channel | Thesis simulation: on-current, *V*<sub>T</sub>, swing, DIBL (Pelosi 2021) |
| **RIT 1991 NPN** (`decks/rit_npn1991`) | Triple-diffused bipolar, planar solid sources | Vertical NPN | Measured sheet resistances, gain, Early voltage, *I*<sub>C</sub>–*V*<sub>CE</sub> |

---

## Key Capabilities

- **Open TCAD Wafer Fab (`tcad-fab`):** Browser GUI showing your process deck as editable cells next to a live DOE split tree. Includes **Process Wizards**, a GDS **Devices…** editor (1D points, 2D cuts, and experimental 2.5D/3D devices), an **Electrical** test editor, a docked 2D/3D **Viewer** (with current and E-field vector overlays), cross-wafer comparison, a **Results** table with CSV export, and an **HTML Report** generator. Completed nodes are cached on disk and restart cleanly at DOE splits.
- **Parallel Execution:** Set **Workers** per deck (bounded by a shared cross-deck slot limit defaulting to your CPU core count) to run SUPREM-IV segments and Genius tests across cores. Heavy 3D jobs have their own concurrency limit (`fab_slots_3d`, default `1`).
- **2.5D & 3D Simulation *(experimental)*:**
  - **2.5D:** Extrude a 2D cut into a 3D device mesh (either uniform or shaped across the width by orthogonal width cuts for bird's beak and narrow-width effects) and solve it in 3D Genius.
  - **3D:** Run a rectangular GDS window directly through `process3d`, mesh it for Genius, and run 3D electrical tests.
- **Modernized 64-bit SUPREM-IV:** New C++ geometry and meshing core (`CDT` + `Mmg2d`), node-budget coarsening (`method max.points=...`), thin-film mesh preservation, and an AMD + UMFPACK finite-element solver. Physics updates include continuous `diffuse` temperature ramps (`t.final`, `t.rate`, `max.dtemp`), dual-Pearson and tilted implants, reversible `{311}` TED, activation kinetics (`act.tau.0/E`, `act.poly`), P/B interface trapping, implant damage with amorphization and SPER, solid-source predeposition, furnace gas flows, titanium salicide, and calibrated 2026 defaults (`calibrated_2026.mod`).
- **Modernized Genius:** Compiles cleanly on current Linux (PETSc 3.24+, OpenMPI, CGNS 4.5, GCC 15) with a built-in native `.vtu` writer (no VTK 5.8 needed), calibrated IALM inversion-layer mobility, and corrected van Dort quantum-mechanical threshold shift. The Wafer Fab drives MOSFET (*I*<sub>D</sub>–*V*<sub>G</sub>, *I*<sub>D</sub>–*V*<sub>D</sub>, *BV*<sub>DSS</sub>), MOS capacitor (quasi-static *C*–*V*), and bipolar (Gummel, *I*<sub>C</sub>–*V*<sub>CE</sub>) sweeps with automatic parameter extraction.

---

## Documentation

- **Full Manual:** `docs/` (build locally with MkDocs or see `docs/open-tcad-manual.pdf` in the release assets).
- **Installation Guide:** [INSTALL.md](INSTALL.md)
- **Changes since upstream SUPREM-IV.GS & Genius 1.7.4:** [CHANGELOG.md](CHANGELOG.md)
- **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md)
- **Licensing & Third-Party Notices:** [LICENSE](LICENSE) and [NOTICE](NOTICE)
