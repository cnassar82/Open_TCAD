# Workbench Guide

The **Open TCAD Workbench** is the central interface for building decks, managing mask layouts, running simulations, extracting measurements, running DOEs, and generating reports.

## Editor and Process Wizards

- **Open / Save / New:** Open any SUPREM-IV (`.in`), Genius (`.inp`), or workbench DOE project (`.doe.json`). **Examples** opens any of the four shipped technology benchmarks directly.
- **Process Wizards (`SUPREM4 → Process wizards`):** Interactive dialogs backed by the active SUPREM-IV command catalog (`suprem.uk`):
  - **Set up starting structure:** Rectangular 2D substrate, orientation, background doping, and model set (**SUPREM-IV defaults** or **Calibrated 2026**).
  - **Deposit, Implant, Diffuse, Oxidize, Etch:** Insert clean, editable SUPREM-IV cards at the editor caret.
  - **Models and coefficients:** Configure `method`, `oxide`, dopant, and material cards without memorizing syntax.
  - **Import GDS mask edges:** Cut a single GDS layer along a line and insert `line` / polygon `etch` cards.
- **Card Help:** Inspect parameter descriptions and units directly from the compiled catalog and generated `help/` man pages.

## Devices and GDS Mask Decks

When a mask deck (`process.in` containing `mask` / `maskgrid` / `etch ... mask=`) is opened, the workbench detects its companion `layout/devices.json`.

- Click **Devices** to select which devices to simulate, switch `devices.json`, create one with **New from GDS**, or add new cell cuts (**Add device**).
- The cut preview displays every mask opening interval along the selected cut line before you run.

## Running Simulations and Inspecting Results

- **Run deck (`F5`):** Runs the current editor deck (including unsaved edits) in an isolated case directory. For mask decks, each selected device runs as a separate case.
- **Run inputs…:** Stage auxiliary files (e.g., contour files like `resist_top.dat` or included `.mod` files) referenced by relative path.
- **Run limits (watchdog):** Automatically monitors SUPREM-IV runs for point blow-up, solver stalls, or exceeding per-case time limits, stopping runaway jobs cleanly and marking them failed.
- **Run results:** Browse run history, live logs, exit status, and generated artifacts (`.str`, `.vtu`, `.csv`, `.dat`, `.json`).

## Inspect Process and Checkpoints

- **Save checkpoint (`Insert command → Save checkpoint…`):** Inserts a `structure outfile=...` card.
- **Inspect process:** Lists every process step in execution order. Click **Run through step** to execute up to any card and capture a checkpoint, or select saved checkpoints to view cross-sections side by side (**Compare checkpoints**) with shared axes and material colors.
- **Branch from checkpoint:** Starts a continuation deck from any saved `.str` file.

## Contacts, Device Models, and Electrical Wizards

- **Assign contacts:** Interactively map electrodes on a final `.str` structure, or choose **Contacts from GDS labels** in a DOE project so contacts (`source`, `drain`, `gate`, `body`, or backside) are automatically placed on each device's aluminum pads.
- **Device models:** Select **IALM** mobility (or Lombardi/Lucet/Philips), toggle **van Dort QM** correction, set fixed oxide charge ($Q_f$), interface trap density ($D_{it}$), per-device gate work functions (for dual-poly CMOS) or semiconducting polysilicon gates, and contact resistances.
- **Electrical wizards:** Configure $I_D$–$V_{GS}$ (with optional multi-$V_{BS}$ body-bias sweeps), $I_D$–$V_{DS}$ output families, $BV_{DSS}$ breakdown, and quasi-static $C$–$V$ sweeps.

## Measurements

Open **Measurements** to define and save reusable scalar recipes evaluated on `.str` structures or electrical results:

- Layer thickness at a probe $x$ (first, last, or total film thickness).
- Junction depth $X_j$ (first net-doping sign change below the silicon surface).
- 1D doping point or cutline profiles.
- Sheet resistance $R_s$ ($\Omega/\square$) integrated over a 1D active-doping cut using Caughey–Thomas mobility.
- Extracted transfer metrics ($V_{t,\text{cc}}$, $V_{t,\text{lin}}$ via $g_{m,\max}$, $\beta$, $S$, DIBL, $\gamma$, $I_{\text{on}}/I_{\text{off}}$).

## Design of Experiments (DOE) and Analysis

- Mark numeric parameters anywhere in a process deck, device model, or electrical test using `{{factor=default}}` (**Mark factor…**).
- Choose **Process-to-device DOE → New DOE project** (or **File → Open project…** for an existing `*.doe.json`).
- Select **Full factorial** or **Latin hypercube** sampling across factors and devices (up to 128 cases per batch). Identical rendered process steps are automatically reused across cases.
- Open **DOE results → Open response table** to inspect all factors and extracted responses, plot response trends and overlays (**Analyze responses**, **Compare DOE curves**), export CSV, or **Rerun failed or canceled cases**.

## Project Reports

Add `#|` markdown notes and report directives (`@layout`, `@structure`, `@profile`, `@curve`, `@trend`, `@table`, `@check`, `@models`, `@pdfpage`) directly inside `process.in`. After running a project, choose **DOE results → Build project report** to generate a single self-contained offline HTML file with embedded figures and provenance-styled reference overlays.

## Built-in Structure Viewer

Double-click any `.str` or `.vtu` file in **Run results → Artifacts** to open the built-in viewer:

- Switch between materials, net doping, individual dopants, electrostatic potential, electric field, and carrier densities.
- Adjust Y-axis stretch, zoom into gate/spacer regions, overlay the triangular mesh, extract 1D line cuts to PNG or CSV, and measure layer thicknesses interactively.

## Settings

Open **Settings** to configure binary locations (if overriding installed defaults), runs folder, UI scale, and curated SUPREM-IV runtime options (geometry core, mesh point limit, point budget factor, thin-film layers, minimum diffusion temperature) without setting shell environment variables.
