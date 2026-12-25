# GUI Walkthrough: Building UCB CMOS161 (NMOS $L = 0.4\,\mu\text{m}$) from Scratch

This tutorial walks through building the **UCB CMOS161** 0.35 µm twin-well LOCOS CMOS process flow for the **$L = 0.4\,\mu\text{m}$ NMOS** device (`NMOS_L04`) completely from scratch inside the **Open TCAD Wafer Fab (`tcad-fab`)** GUI — using the built-in dialogs and wizards throughout, without leaving the GUI to edit files.

The values in the text are those of the shipped deck, `decks/ucbcmos161/process.in`, as recalibrated on 23 December 2026. The pictures are older and may show other numbers in the same dialogs.

---

## Step 1: Create a New Mask-Driven Project

Launch `tcad-fab` and click **New project…** in the top toolbar.

1. Enter a **Project name** (e.g. `ucb161_nmos_l04`).
2. Keep or choose the **Create in** folder.
3. Click **Browse…** next to **GDS layout (optional)** and select `decks/ucbcmos161/layout/ucbcmos161.gds`.
4. Click **Create**.

![New project dialog with UCB161 GDS layout](images/ucb161-gui/01-new-project-dialog.png)

`tcad-fab` automatically:
- Copies `ucbcmos161.gds` and its matching `.lyp` layer-properties file into `<project>/layout/`.
- Creates an empty `layout/devices.json` pointing to `ucbcmos161.gds`.
- Creates `process.in` pre-populated with all 10 named `mask` cards read from the GDS/.lyp layers (`NWELL`, `PWELL`, `ACTIVE`, `POLY`, `NLDD`, `PLDD`, `NSELECT`, `PSELECT`, `CONTACT`, `PFIELD`), plus a starter `maskgrid`, Y-grid, substrate `initialize`, and example step.
- Automatically opens the **Device layouts** dialog so you can define your first device cut.

---

## Step 2: Define the `NMOS_L04` Cross-Section Cut

In the **Device layouts** dialog:

1. Set **Device name** to `nmos_l04`.
2. Set **Device type** to `NMOS` (this sets electrical test polarity and starter Genius tests).
3. Keep **Simulated as** set to `2D cut (a line)`.
4. Select **GDS cell** → `NMOS_L04`.
5. Set the cut coordinates across the channel:
   - **Cut start X / Y (µm):** `0`, `0`
   - **Cut end X / Y (µm):** `8.55`, `0`
   - **Deck X at cut start (µm):** `0`
6. Set **Gate length (µm)** to `0.4`, **Width (µm)** to `2.5`, and **Description** to `NMOS, W/L = 2.5/0.4 um (UCB161)`.
7. Click **Add** (or **Apply**). The right-hand layout preview draws the GDS cell with the red dashed cut line and prints every mask opening and contact label intersected by the cut (`PWELL 0–8.55`, `ACTIVE 1.5–7.05`, `POLY 4.05–4.45`, `CONTACT 2.15–3.35, 5.15–6.35`, `PFIELD 0–1.5, 7.05–8.55`, plus GDS labels `source`, `gate`, `drain`).
8. Click **Save devices file**, then **Close**.

![Device layouts dialog configured for NMOS_L04](images/ucb161-gui/02-device-layouts-nmos-l04.png)

---

## Step 3: Configure Models, Grid, and Substrate Setup

In the **Cells** view, click **+ Add step** and choose **Model or coefficient cards** to configure SUPREM-IV's 2D viscous oxidation solver (`method two.dim viscous oxide.rel=1e-2 grid.oxide=0.02 max.points=6000`).

![Model or coefficient cards wizard](images/ucb161-gui/03-wizard-model-cards.png)

For the full calibrated UCB CMOS161 setup, the initial cell also uses:
- **Mask / Grid** wizard (`+ Add step → Mask / Grid`): set `edge.spac=0.05` on `ACTIVE` and `edge.spac=0.02` and `grow=0.015` on `POLY` (the gate prints 0.43 µm for a drawn 0.40 µm) for fine X-mesh resolution at the LOCOS bird's beak and polysilicon gate edges, `maskgrid spac=0.1`, and the 5-segment Y-grid (`0.0` at `0.01 µm` spacing down to `10.0 µm` at `1.5 µm` spacing).
- **Model or coefficient cards** wizard: use the optional **Interface** selector (`/oxide`, `/gas`) for segregation/transport cards (such as `boron silicon /oxide Seg.0=23.34 Seg.E=0.4812 Trn.0=1.66e-7 Trn.E=0.0`), the injection of interstitials by oxidation (`interst silicon /oxide theta.0=5.711 theta.E=0.70`), `act.poly`, and `trap.max`. Copy the whole block from the first cell of the shipped deck: its values belong together.
- Click **Append to cell 1** in any wizard footer to keep setup cards grouped inside Cell 1.

---

## Step 4: Build the Process Flow with the Process Wizards

Use **+ Add step** in the **Process recipe** column to build each process operation with its dedicated wizard. Every wizard previews the exact SUPREM-IV card(s) live at the bottom before inserting.

### 4.1 Thermal Oxidation (`Oxidation` wizard)

Used for pad oxidation (`1000 °C`, `21 min`, `dryo2`), LOCOS field oxidation (`1000 °C`, `120 min`, `weto2`), screen oxide, and **gate oxidation** (`850 °C`, `40 min`, `dryo2`, followed by a `900 °C`, `30 min`, `nitrogen continue` anneal).

![Oxidation wizard configured for UCB161 gate oxide](images/ucb161-gui/04-wizard-oxidation.png)

### 4.2 Film Deposition (`Deposit a film` wizard)

Used for pad nitride (`nitride`, `0.18 µm`, `4` divisions), photoresist masking layers (`photoresist`, `0.9 µm`, `4` divisions), **polysilicon gate** (`poly`, `0.25 µm`, `10` divisions), spacer oxide (`oxide`, `0.232 µm`, the width of the finished spacer, `8` divisions), and Ti salicide (`titanium`, `0.03 µm`, `3` divisions).

![Deposit wizard configured for polysilicon gate](images/ucb161-gui/05-wizard-deposit.png)

### 4.3 Lithography & Etch (`Etch` wizard)

The **Etch** wizard supports all four etch modes needed by UCB161:
- **Mask etch** (`mode = mask`): select the material, pick a mask layer from the dropdown populated from your `mask` cards, and toggle **Invert** when keeping material *inside* the mask (such as `ACTIVE` nitride and `POLY` gate).
- **Strip all** (`mode = all`): photoresist and nitride strips (`etch photoresist all`, `etch nitride all`, `etch titanium all`).
- **Isotropic** (`mode = isotropic`): sacrificial oxide and pad oxide wet etches (`thick = 0.03`, `0.25`, `0.023 µm`).
- **Dry / anisotropic** (`mode = dry`): oxide spacer etchback (`thick = 0.232 µm`) and pre-silicide clean (`thick = 0.010 µm`).

![Etch wizard configured for inverted POLY mask etch](images/ucb161-gui/06-wizard-etch.png)

### 4.4 Ion Implantation (`Ion implant` wizard)

Used for twin wells (P `1e13 @ 150 keV`, B `5e12 @ 60 keV`), field channel-stop (B `2e13 @ 80 keV`), $V_T$ adjust (BF$_2$ `4e12 @ 50 keV`, P `2e12 @ 30 keV`), LDD (dual-rotation `0°`/`180°` As `5e13 @ 30 keV`), and **N+ source/drain** (`phosphorus`, `3e15 cm⁻²`, `40 keV`, `dualpearson`, `7°` tilt, `30°` rotation).

The shipped deck adds the interstitials an implant leaves behind, which drive transient enhanced diffusion: `plus.n=1` on the well, field, threshold and LDD implants, `0.065` on the N+ and `0` on the P+ source/drain. The p-well and BF$_2$ threshold implants also carry `dechannel=false`. The wizard has no field for either: type them at the end of the card in the cell. The LDD cell also starts with the point-defect and boron-cluster cards that go with them.

![Implant wizard configured for N+ source/drain phosphorus implant](images/ucb161-gui/07-wizard-implant.png)

### 4.5 Grouping Cards, Adaptive Regrid, and Checkpoints

- **Multi-card cells:** Click **Append to cell N** in any wizard's footer to append cards (e.g. photoresist deposit + mask etch + implant + photoresist strip) directly into an existing logical cell instead of creating a separate cell for each card.
- **Adaptive regrid (`+ Add step → Adaptive regrid`):** Insert `regrid decades=0.5 hmin=0.005` after an implant to refine the mesh along a shallow junction. The shipped deck does without it.
- **Named checkpoints (`+ Add step → Save checkpoint`):** Insert `structure outfile=<name>.str` (e.g. `locos.str`, `gate_oxide.str`, `gate.str`, `silicide.str`) at key stages so `#| @structure` and `#| @check` directives can reference them by name.

### 4.6 Process Extractions & Report Items (`Extract` and `Report` wizards)

Add automated measurements and HTML report figures using **+ Add step → Extract measurement** and **+ Add step → Report item**:

- **Extract (`Film thickness`)**: Measure `SiO2` thickness in `gate_oxide.str` at mid-channel `x = 4.275 µm` (converted to nm with `factor=1000`).
- **Extract (`Junction depth`)**: Measure N+/P-well S/D junction depth in `silicide.str` at `x = 3.0 µm`.
- **Report (`structure`)**: Embed cross-section figures of `locos.str` (`Material`) and `silicide.str` (`NetActive`, `log=1`), plus `@layout`, `@models`, and `@curve` directives.

![Extract measurement wizard for gate oxide thickness](images/ucb161-gui/08-wizard-extract.png)

![Report item wizard for final active doping figure](images/ucb161-gui/09-wizard-report.png)

Click **Save deck** (`Ctrl+S`). The **Cells** view now displays the process cells (12 in the picture; the shipped deck has 16) alongside the wafer-flow graph on the right:

![Assembled UCB161 process recipe and wafer flow](images/ucb161-gui/10-recipe-and-flow.png)

---

## Step 5: Set Up Electrical Tests (`Electrical` Tab)

Switch to the **Electrical** tab in the Process recipe header:

1. Click **Create test file…** next to `nmos_l04` to create `genius/nmos_l04.inp`. `tcad-fab` automatically detects the GDS labels intersected by the cut (`drain`, `gate`, `source`) and writes `CONTACT` cards for them plus a backside `body` contact.
2. Click **Physics…** and configure the UCB161 device models:
   - **Mobility model:** `IALM`
   - **Fixed oxide charge ($Q_f$):** `1e10`
   - **van Dort quantum correction:** `On`
   - **Poly depletion:** `On`
   - **Scattering charge (`nint`):** `3e11` cm⁻²
   - **Contact resistance:** `718` Ω·µm (Table 8's 198 Ω·µm plus the rest of the series resistance, fitted to the measured curves)
   Click **Set**.

![Electrical Physics models dialog](images/ucb161-gui/11-electrical-physics.png)

3. Use **+ Add test… → ID–VGS transfer** to configure the transfer sweep (`VDS = 0.05 V`, `High VDS = 3.3 V`, `VGS stop = 3.3 V`, `VT criterion = 2.5e-7 A/µm`, `Body biases = 0, -1, -2, -3`, `2φF = 0.357 V`).

![ID-VGS transfer test wizard](images/ucb161-gui/12-electrical-transfer-wizard.png)

4. Use **+ Add test… → ID–VDS output family** to configure the output sweep (`VGS = 1, 2, 3, 4 V`, `VDS stop = 4 V`, `VDS step = 0.1 V`). *(You can also use **Generic solve** here whenever you only want an equilibrium or custom DC bias `.vtu` / `.dat`.)*
5. Click **Save** and confirm the green check (`✓ The file reads as Genius tests.`).

![Electrical tab with saved genius/nmos_l04.inp](images/ucb161-gui/13-electrical-tab.png)

---

## Step 6: Run Wafers & Inspect the Results Table

Return to the **Cells** tab and click **▶ Run wafers** in the top bar.

- Each cell node turns green as SUPREM-IV completes and caches its checkpoint under `runs/fab/nodes/`.
- Once the process finishes (`silicide.str`), `tcad-fab` automatically runs the Genius electrical tests (`transfer` and `output`), exporting both `.dat` curve tables and the final ON-state `.vtu` structures (`transfer_final.vtu`, `output_final.vtu`).
- If you stop early or edit a downstream cell, cached upstream nodes are reused automatically.

![Wafer flow with completed process nodes](images/ucb161-gui/14-wafer-flow-completed.png)

Switch to the **Results** tab to view the live DOE table showing your extracted deck checks (`Gate oxide`, `S/D Xj`) and electrical metrics (`VT`, `Idlin`, `Idsat`, `Ioff`, `gm max`, `SS`, `DIBL`), with buttons to **+ Extract**, **⟳ Refresh**, open the **📄 HTML Report**, or **Download CSV**.

![Results table in Wafer Fab](images/ucb161-gui/15-results-table.png)

---

## Step 7: Inspect Doping, Depletion Edges, and Vectors in the Viewer

Click any completed node in the **Wafer flow** and click **Show the structure** (or click **Viewer** in the top bar) to inspect the simulated structures.

### 7.1 Final Process Structure (`silicide.str`)

Select **Field → Net active doping** (`log10` on) and enable **Overlays → junction** to inspect the LOCOS bird's beak, oxide spacers, polysilicon gate, LDD extensions, and N+/P-well junctions:

![Viewer showing final NMOS L=0.4 um net active doping and junction](images/ucb161-gui/16-viewer-process-doping.png)

### 7.2 Solved Electrical Structure (`output_final.vtu`)

Click the completed **⚡ Electrical** node in the Wafer flow and click **View `.vtu`** beside the `output` test (or `↗` to open it in a full Viewer tab) to inspect `output_final.vtu`, exported automatically at $V_{GS} = 4\,\text{V}, V_{DS} = 4\,\text{V}$:

1. Set **Field → `potential[V]`** (switching to a non-density field automatically uses linear scale).
2. Under **Overlays**, enable **depletion edges** (white dashed contour where majority carriers drop below half the net doping — clearly showing the wider reverse-biased drain depletion region on the right).
3. Under **Vectors**, enable **current** (amber) and **E-field** (cyan), and adjust **Arrow size** and **Length** (`Log (5 decades)`, `Linear`, or `Uniform`) as you zoom into the channel.

![Viewer showing potential, depletion edges, current flow, and E-field vectors](images/ucb161-gui/17-viewer-vectors-depletion.png)

---

## Step 8: Generate and View the HTML Report

Click **📄 Report** in the top toolbar (or **📄 HTML Report** in the **Results** tab).

- `tcad-fab` renders the deck's `#|` markdown notes, `@layout`, `@models`, `@structure`, `@profile`, `@check`, and `@curve` directives into a self-contained HTML report saved at `runs/fab/report.html` and opens it in a new browser tab.
- **Partial runs are supported:** you can click **📄 Report** at any time — completed checkpoints render their figures and values while unrun cells appear cleanly as placeholders.

![Generated HTML report opened from Wafer Fab](images/ucb161-gui/18-html-report.png)
