# Open TCAD Manual

**Open TCAD** is an open-source semiconductor process and device simulation suite. Its main interface is **Open TCAD Wafer Fab** (`tcad-fab`), a browser GUI that connects a 64-bit **SUPREM-IV** process simulator, the **Genius** finite-volume device simulator, and experimental **2.5D** extrusion and **3D** `process3d` flows. The older Tk **Workbench** (`tcad-workbench`) is still included for classic desktop workflows.

## What You Can Do

- Build 1D and 2D fabrication decks with interactive **Process Wizards** and cell-by-cell or full-file editing inside **Wafer Fab (`tcad-fab`)**.
- Define a technology once in a single **mask-driven process deck** (`process.in`) linked to a GDSII layout, then simulate 1D points, 2D cuts, **2.5D extruded/joined devices *(experimental)***, and **3D windows *(experimental)*** from that one file.
- Simulate CMOS, bipolar, and thin-film processes: thermal oxidation and LOCOS, analytical and tilted implants with damage, amorphization and solid-phase regrowth, furnace ramps and gas flows, solid-source predeposition, transient-enhanced diffusion, deposition, etching, CMP, and salicide.
- Run multi-factor **Design of Experiments (DOE)** studies on a live **wafer-flow split tree** with per-node caching and restarts at splits, running wafers and electrical tests in **parallel across multiple CPU cores** (**Workers** per deck and a shared cross-deck limit).
- Inspect every process checkpoint in the docked 2D/3D **Viewer** (`.str`, `.vtu`, TIF) with current and E-field vector overlays, compare wafers side by side, check extracted electrical metrics in the **Results** table (with CSV export), and generate self-contained **HTML reports** right from Wafer Fab or the legacy Tk Workbench.
- Assign electrical contacts from GDS labels, configure calibrated device physics (**IALM** inversion-layer mobility, **van Dort** quantum-mechanical correction, dual-poly gate work functions), and run $I_D$–$V_{GS}$, $I_D$–$V_{DS}$, $BV_{DSS}$, quasi-static $C$–$V$, Gummel, and $I_C$–$V_{CE}$ sweeps in **Genius**.

## Suite Architecture

```text
+-----------------------------------------------------------------------------+
|                Open TCAD Wafer Fab (tcad-fab, Browser GUI)                  |
|   Cells & Wizards | DOE Split Tree | GDS Devices | Electrical | 2D/3D View  |
+--------------+------------------------+------------------------+------------+
               |   (parallel / multiprocessor execution)         |
               v                        v                        v
+--------------------------+  +--------------------------+  +-----------------+
| SUPREM-IV (64-bit, 1D/2D)|  | process3d (exp. 3D)      |  | Genius          |
| - C++ Geometry Core      |  | - Full 3D Window Flow    |  | (PETSc / CGNS)  |
| - CDT + Mmg2d Remesh     |  | - Etch/Dep/Implant/Ox    |  | - IALM Mobility |
| - Calibrated 2026 Models |  | - 3D Device Meshing      |  | - van Dort QM   |
+------------+-------------+  +------------+-------------+  | - .vtu Export   |
             |                             |                | - DC / C-V      |
             +--- 2.5D Extrusion (exp.) ---+--------------->+-----------------+
```

## Where to Start

1. Install Open TCAD via Docker or `./install.sh` — see [Installation](installation.md).
2. Read the [Wafer Fab (`tcad-fab`) Guide](wafer-fab.md) for the new browser GUI, including multiprocessor runs and experimental 2.5D/3D workflows.
3. Follow [Getting Started](getting-started.md) to run your first 1D process, 2D LOCOS step, and full CMOS mask-deck project.
4. Explore the shipped technology projects and their reports in [Example Flows](examples.md).
