# Open TCAD Manual

**Open TCAD** is an open-source desktop semiconductor process and device simulation suite. You work inside the **Open TCAD Workbench**, which drives an extensively modernized 64-bit **SUPREM-IV** 2D process simulator and the **Genius** finite-volume device simulator.

## What You Can Do

- Build 1D and 2D fabrication decks with interactive **Process Wizards** and an integrated editor.
- Define a technology once in a single **mask-driven process deck** (`process.in`) linked to a GDSII layout, then simulate NMOS, PMOS, multiple gate lengths, capacitors, and monitor structures from that one file.
- Simulate CMOS, bipolar and thin-film processes: thermal oxidation and LOCOS, analytical and tilted implants with damage, amorphization and solid-phase regrowth, furnace ramps and gas flows, solid-source predeposition, transient-enhanced diffusion, deposition, etching, CMP and salicide.
- Inspect every process checkpoint visually in the built-in structure and doping viewer (`.str`, `.vtu`, TIF), measure oxide thickness, junction depth ($X_j$), and sheet resistance ($R_s$).
- Assign electrical contacts directly from GDS labels, configure calibrated device physics (**IALM** inversion-layer mobility, **van Dort** quantum-mechanical correction, dual-poly gate work functions), and run $I_D$–$V_{GS}$, $I_D$–$V_{DS}$, $BV_{DSS}$, quasi-static $C$–$V$, Gummel and $I_C$–$V_{CE}$ sweeps in **Genius**.
- Run multi-factor **Design of Experiments (DOE)** studies, analyze response surfaces, and generate self-contained offline **HTML engineering reports** that walk through the process step by step and overlay reference data.

## Suite Architecture

```text
+-----------------------------------------------------------------------+
|                       Open TCAD Workbench (GUI)                       |
|  Editor & Wizards | GDS Devices | Measurements | DOE | Report Builder |
+-------------------------+-----------------------------+---------------+
                          |                             |
                          v                             v
             +--------------------------+   +--------------------------+
             |  SUPREM-IV (64-bit)      |   |  Genius (PETSc/CGNS)     |
             |  - C++ Geometry Core     |   |  - IALM Mobility         |
             |  - CDT + Mmg2d Remesh    |-->|  - van Dort QM           |
             |  - UMFPACK + AMD Solver  |   |  - Native .vtu Export    |
             |  - Calibrated 2026 Models|   |  - DC / Quasi-Static C-V |
             +--------------------------+   +--------------------------+
```

## Where to Start

1. Install Open TCAD via Docker or `./install.sh` — see [Installation](installation.md).
2. Follow [Getting Started](getting-started.md) to run your first 1D process, 2D LOCOS step, and full CMOS mask-deck project in the workbench.
3. Explore the seven shipped technology projects and their reports in [Example Flows](examples.md).
