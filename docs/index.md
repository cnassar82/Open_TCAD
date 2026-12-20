# Open TCAD Manual

**Open TCAD** is an open-source desktop semiconductor process and device simulation suite. Its primary GUI is **Open TCAD Wafer Fab** (`tcad-fab`), a browser-based interface that drives an extensively modernized 64-bit **SUPREM-IV** process simulator, the **Genius** finite-volume device simulator, and (experimentally) **2.5D** extrusion and **3D** `process3d` flows. The legacy Tk **Open TCAD Workbench** (`tcad-workbench`) is also still included.

## What You Can Do

- Build 1D and 2D fabrication decks with interactive **Process Wizards** and cell-by-cell or full-file editing inside **Wafer Fab (`tcad-fab`)**.
- Define a technology once in a single **mask-driven process deck** (`process.in`) linked to a GDSII layout, then simulate 1D points, 2D cuts, **2.5D extruded/joined devices *(experimental)***, and **3D windows *(experimental)*** from that one file.
- Simulate CMOS, bipolar and thin-film processes: thermal oxidation and LOCOS, analytical and tilted implants with damage, amorphization and solid-phase regrowth, furnace ramps and gas flows, solid-source predeposition, transient-enhanced diffusion, deposition, etching, CMP and salicide.
- Run multi-factor **Design of Experiments (DOE)** studies on a live **wafer-flow split tree** with per-node caching and restarts at splits, running wafers and electrical tests in **parallel across multiple CPU cores** (**Workers** per deck and a shared cross-deck limit).
- Inspect every process checkpoint visually in the docked 2D/3D **Viewer** (`.str`, `.vtu`, TIF), compare wafers side by side, and view deck checks and extracted electrical metrics in the **Results** table (CSV export).
- Assign electrical contacts directly from GDS labels, configure calibrated device physics (**IALM** inversion-layer mobility, **van Dort** quantum-mechanical correction, dual-poly gate work functions), and run <i>I</i><sub>D</sub>–<i>V</i><sub>GS</sub>, <i>I</i><sub>D</sub>–<i>V</i><sub>DS</sub>, <i>BV</i><sub>DSS</sub>, quasi-static <i>C</i>–<i>V</i>, Gummel and <i>I</i><sub>C</sub>–<i>V</i><sub>CE</sub> sweeps in **Genius**.
- Use the legacy Tk **Workbench** for self-contained offline **HTML engineering reports** (`#|` report builder) and classic desktop workflows.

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
