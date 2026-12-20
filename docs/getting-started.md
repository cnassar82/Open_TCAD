# Getting Started

This walkthrough takes you through your first session in **Open TCAD Wafer Fab** (`tcad-fab`): running a 1D implant and anneal, trying a 2D LOCOS oxidation, and running a full mask-driven CMOS example project. (If you prefer the legacy Tk **Workbench**, `tcad-workbench`, the same wizards and example projects are available there too — see [Workbench Guide](workbench.md).)

## 1. Launch Wafer Fab

Start **Open TCAD Wafer Fab** from your application menu, run `~/open-tcad/bin/tcad-fab`, or start the Docker container (`docker compose up` or `packaging/windows/run-docker.bat`) and open the `http://localhost:8765/fab.html#t=...` URL in your browser.

## 2. Build a 1D Implant and Anneal

1. Click **New project…** in the top bar and create a plain SUPREM-IV project.
2. Open **Wizards → Set up starting structure**:
   - Set width `1.0` µm, depth `3.0` µm, substrate **Silicon** `(100)`, background **Phosphorus** `1e15` cm⁻³.
   - Select **Calibrated 2026 (CMOS161)** under **Model set** and insert the cell.
3. Add **Wizards → Implant**: **Boron**, dose `1e14` cm⁻², energy `30` keV.
4. Add **Wizards → Diffuse**: temperature `1000` °C, time `30` min, ambient **Nitrogen**.
5. Click **▶ Run wafers**.
6. Click the finished node in the wafer tree to inspect the structure in the docked **Viewer**. Use **Cut / Line** for a vertical doping profile, or add an **Extract measurement** wizard cell to read $X_j$ and $R_s$ automatically into the **Results** tab.

## 3. Build a 2D Masked LOCOS Oxidation

1. Start a new project with **Wizards → Set up starting structure** (width `4.0` µm, depth `3.0` µm, lateral spacing `0.1` µm, vertical surface spacing `0.02` µm).
2. Add **Wizards → Oxidize** (`950` °C, `30` min, **Dry O2**) for the pad oxide.
3. Add **Wizards → Deposit** for **Nitride** (`0.15` µm, `4` divisions).
4. Add **Wizards → Etch** (**Right of line** `x > 2.0` µm) to open the nitride window.
5. Add **Wizards → Oxidize** (`1050` °C, `90` min, **Wet O2**) to grow the LOCOS bird's beak.
6. Click **▶ Run wafers**, then click the final node to examine the nitride uplift and bird's beak in the Viewer.

## 4. Open and Run an Example CMOS Flow

1. Click **Examples…** and open **RIT Advanced CMOS 2014**. `process.in` opens with the `nmos` and `pmos` devices ready to run.
2. Click **Devices…** in the DOE panel to inspect the GDS cells (`NMOS` and `PMOS`), cut lines, and mask openings along each cut.
3. Set **Workers** to match your CPU cores and click **▶ Run wafers**. Wafer Fab runs the shared process steps once, branches where masks differ, and then runs each device's Genius electrical tests (`genius/nmos.inp`, `genius/pmos.inp`) in parallel.
4. Click any finished node to inspect its cross-section in the Viewer, open **Results** to check extracted parameters ($V_t$, $S$, $I_{\text{on}}$), or click **📄 Report** to generate a self-contained HTML engineering report comparing simulation against the RIT reference data.

## 5. Next Steps

- [Wafer Fab (`tcad-fab`) Guide](wafer-fab.md): cell editor, DOE split trees, parallel workers, Viewer, and experimental 2.5D/3D flows.
- [GUI Walkthrough (UCB161 NMOS)](ucb161-gui-walkthrough.md): a full step-by-step tutorial building a 0.4 µm NMOS from scratch in Wafer Fab.
- [Process Modeling](process-modeling.md), [Meshing Strategy & Best Practices](meshing.md), and [Device Simulation](device-simulation.md): what SUPREM-IV and Genius model, how to size meshes, and the cards behind them.
- [Mask-Driven Process Decks](mask-decks.md): run one deck for every device in a GDS layout.
- [Command Reference](reference/commands.md): every SUPREM-IV card and parameter.
