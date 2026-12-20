# Workbench Guide (Legacy Tk GUI)

> **Note:** **Open TCAD Wafer Fab** (`tcad-fab`) is now the primary GUI for Open TCAD. See the [Wafer Fab (`tcad-fab`) Guide](wafer-fab.md) for the browser interface, cell-based DOE split tree, multiprocessor execution, and experimental 2.5D/3D device flows. The Tk **Workbench** (`tcad-workbench`) remains available for classic desktop workflows and `#|` HTML report building.

The **Open TCAD Workbench** is the legacy desktop interface for building decks, managing mask layouts, running simulations, extracting measurements, running DOEs, and generating reports.

## Editor and Process Wizards

- **Open / Save / New:** Open any SUPREM-IV (`.in`) or Genius (`.inp`) deck, including a device's Genius file (`genius/<device>.inp`). **Examples** copies any of the six shipped technology projects into your projects folder (default `~/tcad_projects/`, settable at install time with `install.sh --projects DIR` or in **Settings**) on first open and opens your working copy there so edits and results persist across reinstalls and version upgrades.
- **New project…** (deck library) creates a project folder in your projects folder: `<name>/process.in` and `<name>/genius/`. With a GDS layout it also copies the GDS, and the KLayout `.lyp` beside it, to `<name>/layout/`, writes an empty `layout/devices.json`, and starts the deck with a `mask` card for every layer drawn in the GDS (named from the `.lyp` when there is one, else `L<layer>`), `maskgrid`, and an example masked implant. **Devices** then opens so you can add a GDS cell and cut line for each device. Projects in your projects folder appear in the deck library.
- **Process Wizards (`SUPREM4 → Process wizards`):** Interactive dialogs backed by the active SUPREM-IV command catalog (`suprem.uk`):
  - **Set up starting structure:** Rectangular 2D substrate, orientation, background doping, and model set (**SUPREM-IV defaults** or **Calibrated 2026**).
  - **Deposit, Implant, Diffuse, Oxidize, Etch:** Insert clean, editable SUPREM-IV cards at the editor caret. The Etch wizard has a mode for each kind of etch: remove all, GDS mask, directional depth, isotropic (wet) depth, CMP planarize, left/right of a line, material rates, polygon and contour file. The Implant and Diffuse wizards list every parameter of the card (tilt, rotation, `mult.rot`, `dualpearson`; ramps, gas flows, predeposition).
  - **Models and coefficients** (a tab of each process wizard): configure `method`, `oxide`, dopant, and material cards without memorizing syntax.
  - **Import GDS mask edges:** Cut a single GDS layer along a line and insert `line` / polygon `etch` cards.
- **Command reference:** every card and parameter, with units and defaults, is in the [SUPREM-IV Command Reference](reference/commands.md), generated from the same catalog.
- **Editor:** tabs for several decks, `Ctrl+F` find bar (with match case), syntax colouring, and `#|` report notes in their own colour.

## Devices and GDS Mask Decks

When a mask deck (`process.in` containing `mask` / `maskgrid` / `etch ... mask=`) is opened, the workbench detects its companion `layout/devices.json`.

- Click **Devices** to select which devices to simulate, switch `devices.json`, create one with **New from GDS**, or add new cell cuts (**Add device**).
- The cut preview displays every mask opening interval along the selected cut line before you run.

## Running Simulations and Inspecting Results

- **Run deck (`F5`):** Runs the current editor deck (including unsaved edits) in an isolated case directory under `<project>/runs/` (a subfolder of the project). For mask decks, each selected device runs as a separate case: the SUPREM-IV process of the cases runs one after another, and each device's Genius tests start as soon as its process finishes, side by side.
- **Extra files…:** Stage additional auxiliary files beside the deck that it reads by relative path (`deposit/etch file=`, `source`, `structure infile=`, and Genius `IMPORT TIFFile=` files are staged automatically).
- **Run limits (watchdog):** Automatically monitors SUPREM-IV runs for point blow-up, solver stalls, or exceeding per-case time limits, stopping runaway jobs cleanly and marking them failed.
- **Stop (`Shift+F5`):** Stops the latest run: the running case is killed and its queued cases are not started. **Run results → Stop batch** stops the batch selected in the run history. Structures the run already saved are kept and can be restarted from.
- **Run to line (`F6`, or right-click a line):** Runs the deck up to the step on the cursor line and saves the structure there as `run-to-line-N.str`. A polygon etch (`etch start … done`) or loop is always run whole. For mask decks the cut is made after the mask cards are filled in, so the partial run uses the same mesh as a full run.
- **Restart… (or right-click → Restart from a checkpoint before this line):** Runs the rest of the deck from a structure an earlier run of the same deck saved. See [Restart from a Checkpoint](#restart-from-a-checkpoint).
- **Run results:** Browse run history, live logs, exit status, and output files (`.str`, `.vtu`, `.csv`, `.dat`, `.json`).
- **Extracted Results** (next to Output Files) lists what the selected case measured: every electrical test's results (VT by criterion and by linear extrapolation, subthreshold swing, DIBL, β, gm, Ion/Ioff, body-effect γ, BVDSS, C–V; currents per µm of width), and the deck's `#| @check` and scalar `#| @measure` notes that apply to the case's device, such as film thickness, junction depth or sheet resistance, with the reference value, deviation and source. Add your own with **Measurements → Reusable measurements → Add to report**. **Export CSV** saves the table.
- **Delete runs:** **Run results → Delete → Delete selected runs…** (or the `Delete` key) and **Delete all finished runs…** remove runs from the run history. Their folders stay in the run folder unless you tick **Also delete their result files**, which deletes them permanently. Running batches are never deleted; stop them first.

## Inspect Process and Checkpoints

- **Save checkpoint (`Insert command → Save checkpoint`):** Inserts a `structure outfile=...` card. **Save checkpoint and stop** and **Load checkpoint** are next to it.
- **Inspect process:** Lists every process step in execution order. Click **Run through step** to execute up to any card and capture a checkpoint (the same cut as **Run to line**), or select saved checkpoints to view cross-sections side by side (**Compare checkpoints**) with shared axes and material colors.
- **Branch from checkpoint:** Starts a continuation deck from any saved `.str` file.

## Restart from a Checkpoint

Use this to rerun only the end of a long flow after editing a later step, or to finish a run you stopped.

1. Run the deck once. Every `structure outfile=` card, and the end of a **Run to line**, saves a checkpoint, including in a run that was stopped or failed later. A file cut off by a stop is not offered.
2. Edit the steps after the checkpoint, put the cursor where you want to resume, and click **Restart…**. The dialog lists the checkpoints of earlier runs of this deck whose earlier steps are identical to the current deck, after factor values and mask cards are filled in. The one nearest above the cursor is selected. Edits to output-only cards (`echo`, `print.1d`, `plot.*`, `select`, `structure outfile`) do not hide a checkpoint. Any other edit before it does, because the checkpoint would no longer be the state the deck produces.
3. Choose whether to run to the **End of deck** or **Stop after line** (saving `run-to-line-N.str`, which can itself be restarted from), then click **Restart**. Each case replays the `method`, `option` and impurity/material model cards that come before the checkpoint (a structure file does not store them), loads the checkpoint (`structure infile=restart-checkpoint.str`, copied into the case), and runs the requested steps. For mask decks every device that saved the checkpoint restarts, using the layout that produced it. A restarted run's own saves can be restarted from in turn.

Limits:

- A checkpoint saved inside a `diffuse … continue` sequence cannot be restarted from: the continued diffusion's time-step history is not in the structure file. Save a checkpoint after the whole sequence instead.
- Restarting is exact (bit-identical to a straight run) when only diffusion follows the restart point. When oxidation follows it, the result differs slightly (about 3×10⁻⁴ relative in the solution values on the starter deck), because some oxidation state held in memory is not written to the structure file.
- The Note column flags a checkpoint saved with different Settings (SUPREM4 options). The restart uses the current Settings.
- Run to line and Restart are for SUPREM4 process decks. Process-to-device DOE batches are not offered as restart sources.

## Device Genius Files

A mask deck's devices run their electrical tests from Genius input files beside the deck, one per device: the device `nmos` runs `genius/nmos.inp`. A device's entry in `layout/devices.json` can name another file instead (`"genius": "nmos.inp"`), so several devices (for example the gate lengths of one transistor type) share one file. A device without a file runs only the process. `"default_devices"` in `devices.json` lists the devices selected when the deck is opened.

**Run deck** on the process deck runs, for each selected device, the process and then that device's file on the final structure. **Run deck** on a device file runs only its Genius tests, for every device that uses the file, starting from the latest final structure of a run whose process steps still match the process deck. If there is none, it offers to run the process first.

A device file is Genius input. The workbench writes `IMPORT`, the electrodes, equilibrium and `END`, plus `GLOBAL` and `METHOD` unless the file has its own. Two workbench cards stand in for the parts that depend on the mesh the process makes, and `test` cards write the standard measurements:

```
physics mobility=IALM qf=1e10 vandort=on            # BOUNDARY / PMI / MODEL for every interface and region
CONTACT Type=GateContact  ID=gate WorkFunction=5.29
CONTACT Type=OhmicContact ID=source
CONTACT Type=OhmicContact ID=drain
CONTACT Type=OhmicContact ID=body Label=backside
METHOD  Type=DDML1 NS=Basic LS=MUMPS MaxIteration=80   # optional: replaces the generated METHOD
test transfer vds=-0.05 vds.high=-3.3 vgs.stop=-3.3 criterion=1e-7
test output   vgs=-1.1,-2.2,-3.3 vds.stop=-3.3
test custom   prefix=breakdown                      # a run of your own Genius cards:
SOLVE Type=DCSWEEP VScan=drain VStart=0 VStep=-0.5 VStop=-10 out.prefix=breakdown
```

- **`physics`**: `mobility` (Genius default, IALM, Lucent, Philips, Lombardi, HP, Constant), `qf` (interface charge, cm⁻²), `dit` (interface traps, cm⁻² eV⁻¹, uniform over the gap), `fermi`, `damping`, `poly_depletion`, `poly_active_max` (cm⁻³), `vandort` (on/off), `contact_res` (Ω·µm on ohmic contacts). See [Device Simulation](device-simulation.md#physical-models).
- **`CONTACT`**: the electrode `ID` sits on the conductor under the GDS label of the same name in the device's cut. `Label=` names another label, `Label=a+b` wires the conductors under several labels to one electrode (Kelvin force and sense fingers), and `Label=backside` puts it on the wafer backside. Use `Material=poly|aluminum|titanium|tisi2` only when separate conductors lie under the label. A `GateContact` needs `WorkFunction=` (eV).
- **`test`** (one Genius run each, with extraction):
    - `transfer`: `vds`, `vgs.stop`, and optionally `vgs.start`, `vgs.step`, `ramp`, `criterion` (VT current, A), `vds.high` (DIBL), `body` and `vbs` (body biases), `phi_b` (the potential in γ's square roots, usually 2φF).
    - `output`: `vgs` (gate biases, comma-separated), `vds.stop`, and optionally `vds.step` and `ramp`.
    - `bvdss`: `vds.stop`, and optionally `criterion`, `impact` (local/nonlocal) and `region`.
    - `cv`: `vg.start`, `vg.stop`, and optionally `vg.step`, `x_center` and `half_width`.
    - `gummel` (bipolar): `vce` (fixed VCE), `vbe.stop`, and optionally `vbe.start`, `vbe.step` and `ramp`. Extracts the peak gain, the IC and IB ideality factors (NF, NE) and IS.
    - `icvce` (bipolar): `ib` (base currents in A, comma-separated), `vce.stop`, and optionally `vce.step`. The base is current-driven; extracts the gain and the Early voltage (the VCE-axis intercept, negative for an NPN).
    - `custom`: `prefix=`, followed by your own Genius cards (no extraction).
    - Every test takes `prefix=` (output file names; defaults `transfer`, `output`, `bvdss`, `cv`, `gummel`, `icvce`) and electrode names (`drain`, `gate`, `source`, `body`, or for the bipolar tests `emitter`, `base`, `collector`; defaults are those names).
- Genius cards after a `test` card are added to that test's run. Genius cards before the first test (`MODEL`, `PMI`, …) go into every run before equilibrium. `{{name=value}}` factors work as in the process deck, and **Design DOE** includes them.
- Write biases in the device's own polarity: a PMOS file has negative voltages.

## Contacts, Device Models, and Electrical Wizards

- **Assign contacts:** Interactively map electrodes on a final `.str` structure, or choose **Contacts from GDS labels** in a DOE project so contacts (`source`, `drain`, `gate`, `body`, or backside) are automatically placed on each device's aluminum pads.
- **Device models:** Select **IALM** mobility (or Lombardi/Lucent/Philips), toggle **van Dort QM** correction, set fixed oxide charge ($Q_f$), interface trap density ($D_{it}$), per-device gate work functions (for dual-poly CMOS) or semiconducting polysilicon gates, and contact resistances.
- **Electrical wizards:** Configure $I_D$–$V_{GS}$ (with optional multi-$V_{BS}$ body-bias sweeps), $I_D$–$V_{DS}$ output families, $BV_{DSS}$ breakdown, quasi-static $C$–$V$ sweeps, and for bipolar transistors Gummel plots and $I_C$–$V_{CE}$ families at fixed base currents.

## Measurements

Open **Measurements** to define and save reusable scalar recipes evaluated on `.str` structures or electrical results:

- Layer thickness at a probe $x$ (first, last, or total film thickness).
- Junction depth $X_j$ (first net-doping sign change below the silicon surface).
- 1D doping point or cutline profiles.
- Sheet resistance $R_s$ ($\Omega/\square$) integrated over a 1D active-doping cut using Caughey–Thomas mobility.
- Extracted transfer metrics ($V_{t,\text{cc}}$, $V_{t,\text{lin}}$ via $g_{m,\max}$, $\beta$, $S$, DIBL, $\gamma$, $I_{\text{on}}/I_{\text{off}}$).

## Design of Experiments (DOE) and Analysis

- Mark numeric parameters anywhere in a process deck, device model, or electrical test using `{{factor=default}}` (**Mark factor…**).
- Choose **Process-to-device DOE → New DOE project** (or **Open saved project** for an existing `*.doe.json`). Mask decks with [device Genius files](#device-genius-files) do not need a DOE project: **Design DOE** in the editor runs the process and every device's tests.
- Select **Full factorial** or **Latin hypercube** sampling across factors and devices (up to 128 cases per batch). Identical rendered process steps are automatically reused across cases.
- Open **DOE results → Open response table** to inspect all factors and extracted responses, plot response trends and overlays (**Analyze responses**, **Compare DOE curves**), export CSV, or **Rerun failed or canceled cases**.

## Project Reports

A report is written into the deck itself: lines starting with `#|` are Markdown (headings, tables, lists, `$…$` math), and a `#|` line starting with `@` is a directive that draws a figure or table from the run's files. The notes can sit next to the cards they describe, so the deck reads as a lab notebook. **Report → Insert Markdown** and **Insert report data** add notes at the cursor; **Preview report (no run data)** shows the layout with placeholders.

After a run, the **Report** menu builds a single self-contained HTML file (figures embedded, opens offline, prints, and has a **Slides** view):

- **Build project report (all devices)**: the deck's notes against every device of the project, each from its newest finished run (devices run as separate batches are combined). The notes are read from the deck as it is now, so they can be refined after the run without rerunning.
- **Build case report (from current editor / from saved run snapshot)**: one case.

Directives (files are relative to the case folder; `device=NAME` picks a device in a project report, `device=a,b` several where noted; `title=` sets the caption). A directive with several devices draws those that finished and notes any without a finished case under the figure; only a directive whose devices all lack results shows a warning instead of a figure:

| Directive | Draws |
|---|---|
| `@step FILE.str [device=a,b] [depth=µm] [window=x0,x1,y0,y1]` | a process-step cross-section: films in flat colours, silicon and poly by net chemical doping (so implants show before they are annealed), material boundaries outlined; one panel per device on one doping scale; wide, shallow views get a stated depth exaggeration |
| `@structure FILE [field=] [scale=log] [mesh=1] [window=…]` | a 2D map of one field (materials, net doping as a signed-log map, a dopant, potential, carriers); `field=NetDoping` counts all dopant, `field=NetActive` only the active part |
| `@compare A.str B.str` | two checkpoints side by side with shared axes and material colours |
| `@profile FILE X0 Y0 X1 Y1 [field=] [start=silicon\|top] [device=a,b] [ref=REF#id] [csv=] [abs=1]` | a 1D cut, from the silicon surface or the top of the stack, with reference series |
| `@point FILE X Y`, `@value FILE path`, `@measure …`, `@factor NAME` | a single value: a field at a point, a result of a measurement file, a saved measurement recipe, a DOE factor |
| `@curve PREFIX [device=a,b] [ref=…] [scale=log] [abs=y] [width=µm] [role=linear\|high]` | the curves of an electrical test, scaled to a drawn width, with reference curves |
| `@trend PREFIX.KEY [device=a,b,c] [x=META] [vbs=…] [ref=…]` | one result per device against a `devices.json` value (VT against gate length) |
| `@check LABEL FILE RECIPE [device=] [nominal=|ref=] [unit=] [tol=]` | a scorecard row (consecutive rows form one table), graded against a nominal or reference value |
| `@pdfpage PDF PAGE [crop=x0,y0,x1,y1]` | a page (or part of it) of a source document in `process_flows/`, with its citation |
| `@layout [device=a,b]` | the GDS cells of the devices with their cut lines |
| `@models` | the model cards of the deck and the devices' Genius models |
| `@image FILE`, `@slide` | a picture from the deck folder; a page break (a new slide) |

Reference data (`ref=reference/<flow>.json#id`) carry a provenance that sets their style: measured (filled markers), RIT/UCB/reference simulation (open markers, dashed), target (a line), hand calculation (crosses). Each figure lists its sources and pages.

The shipped examples show the pattern: an introduction and process-flow table, the model choices, one `@step` section per checkpoint described from the process documents, then a scorecard and the electrical comparison.

## Built-in Structure Viewer

Double-click any `.str` or `.vtu` file in **Run results → Output Files**, or use **Structure viewer** / **Open result** in the header, to open the built-in viewer. It reads SUPREM-IV `.str`, Genius `.vtu`, and Medici/Genius TIF files.

- Switch between materials, net doping, individual dopants, electrostatic potential, electric field, and carrier densities. A SUPREM-IV structure has two net dopings: **Net doping** (`NetDoping`) counts all dopant, so an implant shows as soon as it is done, and **Net active doping** (`NetActive`) counts only the active part, which an anneal raises: right after an implant most of the dopant is not active yet. Donor and Acceptor count all dopant too; files that store their own doping (Genius) show that as Net doping. Either net doping with **log10** is a signed-log map (acceptors blue, donors yellow to red, |N| < 1e12 cm⁻³ green at the junction; metals gray); **abs** shows the magnitude instead.
- **depletion** draws the depletion edges (white, dashed) on Genius results that carry electron and hole densities; **junction** draws the metallurgical junction.
- Adjust Y-axis stretch, zoom into gate/spacer regions, overlay the triangular mesh, extract 1D line cuts to PNG or CSV, and measure layer thicknesses interactively.
- In a line profile of the browser Viewer, **Compare structures → Add structure…** draws the same cut through other 2D structures, one colour each (the [Wafer Fab](wafer-fab.md#comparing-wafers) uses it to compare wafers).
- In a line profile window, **Overlay CSV…** adds measured or literature profiles (for example an example's `reference/csv/*.csv`). The first column is depth and every other column is one series. On a vertical cut, **overlay x shift** starts at the point where the cut enters silicon, so depths measured below the silicon surface line up.
- The viewer also opens electrical results: a Genius `.dat` table, a CSV/TSV table, or a whole workbench test (`*.measurement.json`, with all of its curves). Select one in **Output Files** and press **Structure viewer**, or use **Open…** (Ctrl+O). Choose the X and Y terminals and **Log |Y|**. Set the device width to scale 2D currents (A/µm) to a real device. Use **Overlay files…** to add more results or measured data; you can pick several files at once. Genius `.dat` tables and workbench tests are drawn with the same X and Y terminals, one colour per file, so runs can be compared. Plain CSVs, such as the measured curves in `reference/csv`, are drawn as markers.

## Settings

Open **Settings** to configure binary locations (if overriding installed defaults), projects folder (default `~/tcad_projects/`), optional global run folder override, UI scale, run limits, and curated SUPREM-IV runtime options (mesh point limit, point budget factor, thin-film layers, minimum diffusion temperature) without setting shell environment variables. See [Settings & Advanced Options](reference/settings.md).
