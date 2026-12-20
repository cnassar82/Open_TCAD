# Getting Started

> **Note:** Open TCAD's new primary GUI is **Open TCAD Wafer Fab** (`tcad-fab`), a browser-based interface with a live wafer-flow split tree, multiprocessor parallel execution, and experimental 2.5D/3D support. See the [Wafer Fab (`tcad-fab`) Guide](wafer-fab.md) to get started in `tcad-fab`, or follow the walkthrough below for the legacy Tk **Workbench** (`tcad-workbench`).

This walkthrough takes you through your first session in the legacy **Open TCAD Workbench**: building a 1D implant/anneal deck, building a 2D LOCOS oxidation step, and running a full mask-driven CMOS example project.

## 1. Launch the Workbench

Start **Open TCAD Workbench** from your desktop application menu (or `~/open-tcad/bin/tcad-workbench`, or in the browser when using Docker). The workbench opens with an empty SUPREM4 deck in the editor; the deck library on the left lists your projects and the shipped examples.

## 2. Build a 1D Implant and Anneal with Process Wizards

1. Click **New** in the deck library (engine **SUPREM4**), or use the empty start-up deck.
2. Open **Process wizards → Set up starting structure**:
   - Set width `1.0` µm, depth `3.0` µm, substrate material **Silicon** `(100)`, background **Phosphorus** `1e15` cm⁻³.
   - Select **Calibrated 2026 (CMOS161)** under **Model set** and click **Insert into deck**.
3. Open **Process wizards → Implant**:
   - Choose **Boron**, dose `1e14` cm⁻², energy `30` keV, and click **Insert into deck**.
4. Open **Process wizards → Diffuse**:
   - Set temperature `1000` °C, time `30` min, ambient **Nitrogen**, and click **Insert into deck**.
5. Choose **Insert command → Save checkpoint** and name it `annealed.str`.
6. Click **Run deck** (or press `F5`).
7. When the run completes, open **Run results → Output Files** and double-click `annealed.str` to open it in the built-in structure viewer. Choose **Plot Line** for the vertical doping cut; **Measurements → Junction depth** reads $X_j$, and **Sheet resistance** reads $R_s$.

## 3. Build a 2D Masked LOCOS Oxidation Step

1. Start a new 2D structure via **Process wizards → Set up starting structure** (width `4.0` µm, depth `3.0` µm, lateral spacing `0.1` µm, vertical surface spacing `0.02` µm).
2. Use **Process wizards → Oxidize** (`950` °C, `30` min, **Dry O2**) to grow a pad oxide.
3. Use **Process wizards → Deposit** to deposit **Nitride** (`0.15` µm, `4` divisions).
4. Use **Process wizards → Etch** (**Polygon** or **Left/Right of line**) to open the nitride over `x > 2.0` µm.
5. Use **Process wizards → Oxidize** (`1050` °C, `90` min, **Wet O2**) to grow the LOCOS field oxide bird's beak.
6. Save a checkpoint (`locos.str`), click **Run deck**, and view `locos.str` in the structure viewer to examine the nitride uplift and bird's beak profile.

## 4. Open and Run an Example Mask-Deck Project

1. Choose **Examples → RIT Advanced CMOS 2014**. `decks/rit_advcmos2014/process.in` opens with the `nmos` and `pmos` devices selected.
2. Click **Devices** to inspect the GDS cells (`NMOS` and `PMOS`) and verify the 2D cut lines and mask openings along each cut.
3. Click **Run deck** (`F5`) to run the process and then each device's Genius tests (`genius/nmos.inp`, `genius/pmos.inp`). Each selected device runs in its own case folder under `<project>/runs/`. **Simulator log** shows the running step; **Inspect process** steps through the checkpoints written so far.
4. Once complete, select the run in **Run results** and choose **Report → Build project report (all devices)** to generate a self-contained HTML report: the process step by step, with the cross-section of both transistors after each step, then simulated profiles and $I$–$V$ curves against the RIT reference data.

## 5. Next Steps

- [Workbench Guide](workbench.md): editor, wizards, run history, viewer, DOE and reports.
- [Process Modeling](process-modeling.md) and [Device Simulation](device-simulation.md): what the simulators can do and the cards that do it.
- [Mask-Driven Process Decks](mask-decks.md): run one deck for every device of a GDS layout.
- [Command Reference](reference/commands.md): every SUPREM-IV card and parameter.
