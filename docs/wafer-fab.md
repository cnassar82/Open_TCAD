# Wafer Fab (`tcad-fab`)

**Open TCAD Wafer Fab** (`tcad-fab`) is the browser GUI of Open TCAD. It shows a process deck as a list of cells (the process recipe) beside the wafers of a design of experiments (the wafer flow). Each row of the wafer flow lines up with its cell. It creates projects, edits decks (cell by cell, or the whole file) with process wizards, edits device layouts (1D points, 2D cuts, and **experimental 2.5D and 3D** devices) and the design, shows the split tree, runs wafers and electrical tests in **parallel across multiple CPU cores**, and compares them in a docked 2D/3D Viewer.

Start **Open TCAD Wafer Fab** from your application menu, or `tcad-fab` from a shell, optionally with a deck:

```sh
~/open-tcad/bin/tcad-fab ~/tcad_projects/my_cmos/process.in
```

From a source checkout, use `python3 suprem_viewer/webapp/server.py --fab [DECK]` with a Python that has `gdstk`.

It uses the same local server, access token and theme as the Viewer. **↗** opens the Viewer in another tab, and **? Docs** opens this manual. The deck list shows the `.in` files of the projects in your projects folder.

## Projects and devices

**Examples…** lists the shipped example projects. The first time you open one, it is copied into your projects folder and you work on that copy. Later, **Open my copy** reopens it, and **New copy** copies the shipped example again beside it (`rit_advcmos2014_2`, …), for example to get a newer release's version. Each example opens with its process cells and its device layouts, and no experiment: the layouts the example runs by default are on, and you turn the others on and off under **Devices** in the DOE panel. Both `ucbcmos161` and `ucbcmos161_3d` include examples of all four dimensions: 1D columns, 2D cuts, 2.5D extruded/joined devices *(experimental, off by default)*, and 3D windows *(experimental, off by default; see [3D wafers (experimental)](#3d-wafers-experimental) and [2.5D wafers (experimental)](#25d-wafers-experimental))*.

**New project…** creates a project folder in your projects folder (or the folder you give): `process.in`, a `genius/` folder for device simulation files and, with a GDS layout, `layout/` with a copy of the GDS (and its KLayout `.lyp`) and `layout/devices.json`. With a GDS, the deck starts with a `mask name=… gds=…` card for every layer drawn in it (named from the `.lyp` when there is one) and `maskgrid` for the X mesh.

A mask deck runs one case per **device**: a GDS cell and either a **1D point** (a vertical column at `(x, y)` simulated by SUPREM-IV with every mask at that point all-on or all-off), a straight **2D cut** through the cell (simulated by SUPREM-IV on the cross-section under the line), **2.5D** *(experimental)* (a 2D cut extruded into 3D, optionally shaped by orthogonal width cuts; see [2.5D wafers (experimental)](#25d-wafers-experimental)), or a **3D window** *(experimental)*, a rectangle of the cell (simulated by process3d on the volume under it; see [3D wafers (experimental)](#3d-wafers-experimental)). **Devices…** (DOE panel) edits them, and opens by itself after a new project with a GDS:

- Pick a device on the left, or **Add device**, then fill in its name, **Simulated as** (1D point, 2D cut, 2.5D or 3D window), GDS cell and coordinates. The cell is drawn on the deck's mask layers: click to place a 1D point, drag across it to draw a 2D cut (straight across or down; hold Shift for any angle), or drag a rectangle for a 3D window. **Deck X at cut start** places a cut in the deck's X coordinates. For a 2.5D device, pick the base cut and optionally tick width cuts (leave them unchecked for uniform extrusion of the base cut into 3D, or drag across the base cut to draw a new width cut at right angles to it).
- The panel under the drawing lists, as you type, which masks are present or absent at a 1D point and its labels; where each mask is drawn along a 2D cut (in deck X) and the GDS labels it crosses; for a 3D window its size and the mask shapes and labels inside it; for a 2.5D device where each width cut applies along the base cut (or the uniform extrusion span).
- **Apply** (or **Add**) puts the device into the list. **Save devices file** writes `layout/devices.json`, only if no one changed it since the dialog read it, and not while the deck's wafers run.
- A mask deck without a devices file asks for its GDS layout and writes `layout/devices.json` beside the deck, naming the GDS where it is.

## Cells

The deck file is the only record of the process, and a deck needs no changes to open:

- A cell ends after each checkpoint (`structure outfile=NAME.str`) and the `#|` report notes that follow it. A `#| @step NAME.str title="..."` note gives the cell its title.
- A checkpoint is not a cell boundary when the run cannot be cut there: inside a loop or an etch polygon, or before a `diffuse … continue`. A tail holding only `quit` joins the last cell.
- To place cells yourself, start each one with `#%% cell id=NAME title="..."`. Lines before the first marker form a setup cell.
- A cell can hold alternative implementations of its step, for example dry or wet oxidation:

```
#%% cell id=reox title="Poly re-oxidation"
#%% variant name=dry
diffuse time=20 temp=900 dryo2
#%% variant name=wet
#%> diffuse time=15 temp=900 weto2
```

The variant whose lines are not commented out with `#%> ` is the one a plain run uses. Every fab marker is a comment, so the file stays a deck that `maskdeck.py render` and SUPREM-IV run unchanged.

## Editing the deck

Point at a cell to see its tools: **✎** edits its cards, **+** adds a step below it, **↑ ↓** move it, **⊘** turns it off or on again, and **✕** deletes it. **+ Add step** at the end of the recipe adds a last step. Edits change the page's copy of the deck; the split tree follows them at once, and the file changes only when you click **Save deck** (Ctrl+S).

- **The cell editor** shows the cell's lines with the line numbers of the file. **Apply** (Ctrl+Enter) puts them into the deck, **Cancel** (Esc) leaves the cell as it was. The title field renames the cell.
- **Deck file** (top right of the recipe) shows the whole file in one editor, for edits across cells. **Cells** goes back to the cards.
- Both editors complete SUPREM-IV commands and their parameters from the build you run (Ctrl+Space), and find text with Ctrl+F.
- **Wizard ▾** in an editor writes cards at the cursor. **+** and **+ Add step** open the same wizards and add their cards as a new cell: deposit, implant, anneal, oxidation, etch (including mask etches with the deck's mask names), model and coefficient cards, and the starting structure. The wizards check the values as you type and show the cards they write.
- A deck without cell markers stays without them when you edit or delete cells. Adding, moving, renaming or turning off a cell writes a `#%% cell` line before every cell first, so the cells stay as they were; the page asks once.
- Turning a cell off comments out each of its lines with one more `#%> `, so turning it on again gives back exactly the lines you had, inactive variants included.
- **Save deck** writes the file only if nobody changed it since the page read it. If another editor did, the page says so and keeps your edits: copy what you need from **Deck file**, then reload (⟳).
- Wafers run the saved deck. **Run wafers** with unsaved edits asks to save first. The deck cannot be saved while its wafers run.

## Design of experiments

The deck says what may vary: `{{name=default}}` factor values (type them in a cell) and cell variants. The **DOE** panel chooses what this experiment uses:

- **Devices** of a mask deck (cells and cuts of `layout/devices.json`; **Devices…** edits them).
- **Factors**: the levels of each factor, separated by commas or spaces. An empty field keeps the default. **⋯** fills in levels from a range, evenly spaced or (log) evenly spaced in decades: `1e13` to `1e15` with 3 levels gives `1e13, 1e14, 1e15`.
- **Cell variants**: the variants a cell's wafers get. **Bypass a cell in some wafers** adds a choice between the cell *as written* and *skip*.
- **Pruned wafers**: select a node and click **Prune these wafers** to leave its combinations out. This also gives each device its own split of a step: `rit_advcmos100` runs a different re-oxidation anneal on the NMOS and the PMOS this way.

Clicking a split badge on a recipe card (such as `dose ×3`) shows its setting in the DOE panel.

**Making things vary.** In a cell editor or **Deck file**, put the cursor on a number (or select it) and click **{{ }} Factor**: the value becomes `{{name=value}}` and appears under Factors. **⑂** on a recipe card adds a variant, another way to do that cell's step. The variant editor starts from a copy of what the cell runs now. The cell's lines become the first variant (`base` by default), the new one is written commented out, and the DOE then compares both. Click a variant's name on the card to edit it, delete it, or make it the one a plain run of the deck uses (**Use in plain runs**). Deleting the second-to-last variant gives a plain cell back.

Every combination of the choices is a wafer. **Save design** writes the design beside the deck as `<deck>.fab.json` (`process.fab.json`) and leaves the deck unchanged.

## The wafer flow

Each node is a group of wafers that are identical up to that row, so they are simulated once there. The tree comes from the decks themselves, not from where a choice is set: at each row, wafers share a node while their rendered decks agree on every step that changes the structure. Comments and output cards such as `print.1d` and `structure outfile=` are ignored. This has consequences:

- A choice splits the wafers at the first cell where it changes the deck. The badge on the recipe card sits there.
- Devices of a mask deck share nodes for as long as their cuts give the same mesh and steps. In `rit_advcmos2014`, NMOS and PMOS share the first five cells.
- A choice with no effect on a branch doesn't split it. A PWELL-masked implant is dropped on the PMOS cut, so sweeping its dose splits only the NMOS wafers.
- Editing a cell changes the nodes of that row and every row below it. An edit that changes how earlier steps render also changes earlier rows: moving a mask edge changes the `maskgrid` mesh from the first row.

Wafers are numbered depth-first through the tree, so every node holds a contiguous range such as `4–6`. A dashed node has no process step for its wafers in that cell (a bypassed cell).

Drag or Shift+wheel to pan the wafer flow. Ctrl+wheel or the − / + buttons zoom it, and ⤢ fits all wafers to the width.

## Running wafers

**▶ Run wafers** runs every wafer of the design as it is in the DOE panel (saved or not) on the deck as saved on disk. The buttons on a recipe card, shown when you point at it, run part of the flow:

- **▶ Run cell** runs that cell for every wafer, and any cells above it that have not run.
- **⇥ Run up to here** runs that cell and every cell above it.
- **⤓ Run from here** runs that cell and every cell below it again, even when they have already run, and reuses the cells above.
- **Run to this node** (node panel) runs only the wafers of the selected node, up to its cell.

**■ Stop** stops the run. The nodes that finished are kept, and the stopped ones go back to pending.

**Shared work.** A node runs once for all of its wafers. The wafers below a split restart from the structure their node saved: a chain of cells with no split between them runs as one straight SUPREM-IV run, and a run restarts only where wafers split. Each restart replays the `method`, `option` and model cards before it, because a structure file does not store them. The test flows match straight runs of the same decks exactly, including a split right before an oxidation, but a restart followed by oxidation can differ slightly (about 3×10⁻⁴ relative in the solution values on the starter deck), because some oxidation state held in memory is not written to the structure file. Wafers cannot split between a diffusion and its `diffuse … continue`.

**Reuse.** Finished nodes are kept in the project's `runs/fab/` folder: `nodes/` holds each node's structure, and `segments/` holds the runs that produced them, with their logs and output files. A node is reused for as long as its key is unchanged: the steps of its cell and every cell above it, the SUPREM-IV build and data files, the SUPREM-IV options in **Settings**, and the input files the deck reads. Editing a cell therefore runs that cell and everything below it again, never what is above. Comments, including `#|` report notes, are not steps and change no key.

**Changed since it ran.** A node that finished before an edit of its cell or a cell above it (or a change of its input files, the SUPREM-IV options or the build) is drawn with an amber ring and a dashed outline, and the status line counts it ("2 changed since they ran"). Its node panel says so, and **Show the result from before the change** opens the structure it had. Run wafers, or Run to this node, runs it with the deck as it is now; the earlier result stays in the cache, so undoing the edit brings it back without a run. Wafers of a new split (another factor level) are new, not changed. Unsaved edits of the deck flag the nodes they would run again.

**Clean up…** (in the bar at the top) lists the projects of your projects folder with the space they take, and deletes what you no longer need:

- **Delete stale runs** deletes the results that no longer match: the deck, its layout or Genius files, the SUPREM-IV options or the programs changed since they ran, or their deck is gone. It also removes what stopped or repeated runs left behind. Results of devices and factor levels that are only switched off stay. After an update of Open TCAD all earlier results can be stale; the question before deleting says so. The decks count as they are saved, and undoing an edit no longer brings a deleted result back without a run.
- **Delete all runs** deletes every result of the project (its `runs/fab/` folder). Decks, designs and layouts are kept, and every wafer runs from the start next time.
- **Delete project…** deletes the project's folder with everything in it. A warning shows the folder, how many files it holds and its size, and you have to type the project's name. This cannot be undone. An example you deleted can be copied again from **Examples…**, without your changes.

None of them works while wafers of the project run; stop them first. If a deck has an error, stale results cannot be told from good ones, and **Delete stale runs** is switched off.

**Status & multiprocessor execution.** Node dots are grey (pending), amber (queued), blue (running), green (finished), red (failed) or an amber ring (changed since it ran). **Wafer Fab** runs independent process segments and electrical tests in **parallel across multiple CPU cores**:

The **Runs in parallel** section of the DOE panel sets how many, and shows below the settings how many runs and CPU cores your choice adds up to:

- **Workers** (default 2, saved with the design): how many programs of this deck run at once, SUPREM-IV runs and Genius tests alike. With 1, everything runs one after another.
- **Genius cores** (default 1): the CPU cores of each Genius test.
- **CPU cores, all decks** (default: all of your computer's): what the runs of all decks together may use. A SUPREM-IV run takes one core, a Genius test its Genius cores. Runs that have to wait show as *queued*. The **⟳ N running** menu in the top bar has the same setting.
- **3D jobs, all decks** (default 1): `process3d` runs and the Genius tests of 2.5D and 3D wafers at once, because each can take several cores and a few GB of memory.

A change of the two limits for all decks also applies to runs that are already going; Workers applies from the next run.

A failed run marks its unfinished nodes failed, and the node panel shows the end of its log. Nodes that finished before the failure stay finished.

**Results & Viewer.** Click a finished node: **Show the structure** opens it in the docked Viewer below the recipe (↗ beside it opens a Viewer tab instead). For electrical `.vtu` structures, the Viewer also supports scalable **current-density** and **electric-field** vector overlays. The node panel lists the files of the run that produced it, such as the deck's own `structure outfile=` saves; click one to show it in the dock, or Ctrl+click it for a tab. **▤ Viewer** in the top bar shows or hides the dock, drag its top edge to resize it, ⚙ shows the Viewer's settings panel, and ↗ opens what the dock shows in a Viewer tab.

**Several decks.** A run belongs to its deck, not to the page: switch to another deck or project and the wafers keep running in the background, and switching back shows them again. Decks with running wafers have a ● in the deck list, and **⟳ N running** in the top bar lists them (**Open** jumps to a deck, **■ Stop** stops its wafers). When a background deck finishes, a notification appears. All active decks share the cross-deck concurrency limit configured at the bottom of that menu.

## Electrical tests

A mask deck whose devices have Genius files (`genius/<device>.inp`, or the file a device's entry in `layout/devices.json` names with `"genius"`) gets one more row after its last cell: **⚡ Electrical tests**, with one node per wafer. Running it takes two steps:

1. a short SUPREM-IV run from the wafer's final structure replays the setup cards and runs `regrid device`, the device mesh Genius solves on;
2. the contacts are placed from the mask labels and the file's `CONTACT` cards, the device is exported, and each `test` card of the file runs as its own Genius run (transfer, output, BVDSS, C–V, …). The tests of all wafers run side by side within the shared limit of runs.

An electrical node is cached like a cell. Its key is the wafer's last process node, the Genius file as that wafer renders it (factors substituted) and the Genius build, so editing a test card runs only the electrical row again. Its node panel shows each test's results (VT, Idlin, Ion, Ioff, gm, SS, DIBL, BVDSS) and lists the curves and files; **Show the structure** opens the device mesh. ▶ on the card runs the electrical tests of every wafer, and the process too where it has not run; ⤓ runs them again. A device without a Genius file runs the process only.

**Turning the tests off:** **Electrical tests** in the DOE panel's Design section (or saved as `"electrical": false` in `<deck>.fab.json`) leaves the row out: the wafers end after the process, the Genius files are not checked (a missing one does not stop the run), and the Results table has no electrical values. The ⚡ card then says the tests are off, with **Turn on**. The tests stay editable in the Electrical view, and electrical results already in the cache come back when you turn them on again.

### Setting up the tests: the Electrical view

**Electrical** (beside Cells, Deck file and Results), **✎ Edit tests** on the ⚡ card, or **Set up tests…** where no device has tests yet, opens the tests of the deck's devices:

- **The devices** of `layout/devices.json`, each with its type, its Genius file (or *none: process only*, or *missing* when `devices.json` names a file that is not there, which stops the deck from running), whether the file reads as Genius tests, and the GDS labels in its cut (what `CONTACT` cards name).
- **Create test file…** gives a device a starter file for its type: physics (IALM mobility, Qf 1e10, van Dort), contacts on its cut's labels (`body` on the wafer backside unless the cut has a body label; gate work function 4.17 eV for NMOS, 5.29 eV for PMOS), and for a MOSFET a transfer test (VT, gm, SS, Idlin at VDS 0.1 V; DIBL, Idsat and Ioff at 3.3 V) and an output family; Gummel and IC–VCE for a bipolar device. Or it shares the file of another device. A file not named `<device>.inp` is recorded in the device's `devices.json` entry (`"genius"`).
- **One tab per file** in the deck's editor, checked as you type. **+ Add test…** (transfer, output, BVDSS, C–V; Gummel and IC–VCE for bipolar devices) is a form with a field and hint per setting, its biases in the device's own polarity (negative for a PMOS) and its electrodes from the file's contacts. **+ Contact…** adds a `CONTACT` card on a label of the cut (or the backside); **Physics…** sets the physics card. Each form shows the card it writes. A numeric field can hold `{{name=value}}`, which makes it a DOE factor. **Save** (Ctrl+S) writes the file; it is refused while the deck's wafers run, and when the file changed on disk since the page read it.

The Devices dialog shows each device's Genius file as well. Saving a file changes the keys of the electrical nodes that use it, so only the electrical row runs again.

## 3D wafers (experimental)

!!! warning "Experimental"
    Full 3D process and device simulation (`process3d` and 3D Genius tests) is **experimental**. Expect long run times, higher memory usage, and evolving meshing/physics behavior compared with mature 2D SUPREM-IV flows.

A device that is a **window** runs the same deck in 3D with process3d: the same cells, factors, variants and mask cards. In the DOE panel it is marked *(3D)*, and its nodes in the wafer flow have a dashed outline and a **3D** tag. It is a wafer like the others:

- **Nodes per cell**, cached the same way. A 3D node keeps `<cell>.vtu`, which **Show the structure** opens in the dock's 3D view, and `<cell>.p3d.npz`, the exact 3D state. Its key adds the process3d sources, the window and the GDS file, so moving the window runs the 3D nodes again and nothing else.
- **Restarts at splits.** A branch continues from its parent node's saved state (`structure infile=`). A restarted 3D run matches a straight one exactly.
- **Electrical tests.** The device's Genius file works as in 2D (physics, `CONTACT` and `test` cards, the Electrical view's forms). The 3D step meshes the final structure for Genius (process3d.device). Contacts come from the window's GDS labels: a label on `CONTACT` names its contact opening, a label on another mask (the gate label on `POLY`) names that conductor, and `body` is the silicon bottom. Each test card then runs as a Genius run on that mesh. **3D mesh…** on the device's row of the Electrical view sets the mesh: elements (prism or hybrid), silicon depth, spacing above the surface and its growth, a crop of the window, and the drawn width. The settings are saved as `"mesh3d"` and `"width_um"` in `layout/devices.json`.
- **Results.** A 3D device's currents are those of the whole device. With `width_um` set, the Results table divides them by it, so 3D and 2D devices compare per µm. The physics card's `contact_res` (Ω·µm) also becomes Ω per contact.

**Cost.** One 3D process run takes minutes for a small window and hours for a whole transistor with a fine grid at the active edges. Each 3D Genius run takes up to a few GB of memory, and an Id–Vg on a full device takes from under an hour (cropped, coarser spacing) to several hours. So 3D runs and the tests of 3D devices go one at a time, unless you raise **3D jobs, all decks** in the DOE panel. Keep 3D windows small, and turn on only the 3D devices you need in the DOE panel. The shipped `ucbcmos161_3d` example has a full 3D window, `nmos_2x2_3d`, which is off by default: running it takes hours. `rit_finfet10nm` is small enough to run in 3D by default.

**Fins and metal gates.** Thin fins need a mesh that keeps the vertical walls exact. In **3D mesh…**, set **Levels follow the surface** to *no*, name the fin mask in **Active silicon mask**, and use about 0.5 nm for **Spacing at the silicon surface**. `"half_z": true` in `devices.json` simulates half of a symmetric fin, and the Results table still gives the current of the whole device. A tungsten gate becomes a metal electrode with the `WorkFunction=` of its `CONTACT` card.

For the 3D-only cards, a worked nanosheet and mesh settings, see [3D Devices](process-3d.md).

## 2.5D wafers (experimental)

!!! warning "Experimental"
    2.5D extrusion and joined-cut 3D device simulation are **experimental**. Verify generated 3D meshes, contact placement, and width normalization carefully against reference 2D or measured data.

A **2.5D device** extrudes a 2D cut of a cell into a 3D device mesh (uniformly, or shaped across the width by orthogonal 2D width cuts), which its Genius tests then run on. It costs one (or a few) 2D process runs and an extrusion, instead of a 3D process run: minutes, not hours. With width cuts, it is how the narrow-width effects of a transistor (the LOCOS bird's beak under the gate edge, the channel stop, the poly running out over the field oxide) get into its electrical results.

- **Base cut.** The 2D cut along the channel: source, gate, drain. Its device mesh is extruded across the width, and its contacts (from its GDS labels, as in 2D) are the device's.
- **Width cuts (optional).** Leave empty for uniform extrusion of the base cut across half of `width_um`. Otherwise, add 2D cuts across the base cut, at right angles to it, from the middle of the channel out past the active edge: one through the gate, one through the source/drain. Where it applies, each changes the base cut across the width as it changes itself from where it crosses the base cut: its oxide is carved into the silicon where its own silicon surface has dropped (the LOCOS bird's beak; nm differences between the two process runs are ignored), and the base cut's doping follows its doping (a source/drain that ends at the active edge falls off, the field implant is added). So the middle of the channel, Z = 0, is exactly the 2D device of the base cut.

**How placement and Z-meshing work:**

- **Symmetry & span:** Z = 0 is the base cut (center of the channel, mirror-symmetric), the active edge sits at `width_um / 2`, and the 3D mesh extends to the end of the shortest width cut.
- **Automatic cut matching:** Along the base cut, each width cut applies wherever the layout masks across Z match that cut's own masks best — so a gate width cut covers the poly span, an S/D width cut covers both sides out to the active edge, and unmatched field-oxide ends extrude unchanged.
- **Z-plane spacing:** Z planes cluster where the width cuts' silicon surface drops (bird's beak tips, STI edges) and stay coarse in the flat channel center and under thick field oxide, with a plane placed where S/D contacts end across the width.
- **Overrides:** The Devices dialog previews the matched ranges; **2.5D mesh…** in the Electrical view lets you override cut X ranges, Z spacing, doping blend, oxide carving, crop, and depth (saved under `"extrude"` in `layout/devices.json`).

**How it runs in Wafer Fab:**

- **Wafers & assembly:** A 2.5D wafer shares process nodes with its base cut, while its width cuts run as separate input wafers (dotted outlines, no tests). Below the cells, **⊕ 2.5D assembly** runs the `regrid device` handoff for each cut, exports them, and extrudes the 3D mesh (**Show the structure** opens it in the 3D Viewer).
- **Caching:** Moving a width cut re-runs its assembly and tests; its own 2D process re-runs only if it now crosses different masks.
- **Electrical tests & normalization:** Tests run on the joined 3D mesh one at a time. The Genius file works just like 2D, except the gate contact must sit on poly (`physics poly_depletion=on`). Because the mesh models half the device, the Results table divides currents by `width_um / 2` to report per-µm values.

The shipped `ucbcmos161_3d` example has a 2.5D device, `nmos_2x2_25d`: its channel cut joined with the gate and S/D width cuts. It is off by default; turn it on under **Devices** in the DOE panel. Its current at high gate voltage is plausible (about three quarters of the 2D transistor's per drawn width), but its threshold is 0.16 V too low, because the mesh is too coarse across the bird's beak: see [Known limitations](troubleshooting.md).

## Results table

**Results** (beside Cells and Deck file) shows one row per wafer:

- **DOE:** its device (its mask set), factor levels and cell variants;
- **Deck checks:** every `#| @check` and scalar `#| @measure` note of the deck that applies to the wafer's device, such as gate and field oxide thickness, well doping and junction depth, or a transfer metric with its scale factor and unit (the same values as the project report's scorecard);
- **Electrical:** the standard results of the wafer's Genius tests: VT, VT by linear extrapolation, Idlin (the low-VDS current at the top gate voltage), Idsat (Ion at the high VDS), Ioff, gm max, SS, DIBL and BVDSS, each where a test gives it. Currents and conductances are per µm of width.

A wafer's files are found in the run folders of its nodes, the last cell first. A dash marks a check of another device, and … one not measured yet (point at it for the reason, such as a cell that has not run). **Download CSV** saves the table; **⟳ Refresh** measures again, and the table refreshes by itself when a run ends. Add a column with **+ Add step → Extract measurement** (which writes a `#| @check` / `#| @measure` card).

## HTML reports

Click **📄 Report** (or **📄 HTML Report** in the Results view) to generate a self-contained HTML engineering report directly from Wafer Fab, including partial runs. Use **+ Add step → Report item** to insert `#| @structure`, `#| @layout`, `#| @models`, and `#| @curve` directives without editing raw syntax. All directives: [Project Reports](reports.md).

## Comparing wafers

Ctrl+click nodes in the wafer flow to pick them (they get an orange ring), or use **Pick this node** in the node panel. **Compare** opens the first picked structure in the dock with a vertical cut through its middle, and the profile of that cut draws the same line through every other picked structure, one colour per wafer. **Compare all at this cell** does the same for every node of the selected node's row. Wafers that have not run are left out. Each wafer is named by its numbers and the choices that tell it from the others, for example `W4 dose=2e13 anneal skip`.

In the profile, the cut moves through all the structures at once. The **depth from the silicon surface** axis lines up wafers whose films differ. **Save CSV** writes one block of rows per structure. The same comparison works in the Viewer on its own: in a profile's **Compare structures** section, **Add structure…** adds any 2D structure file.

## Settings

**Settings…** (DOE panel, Design section) sets the SUPREM-IV options and run limits that every run of this server uses, and shows which SUPREM-IV, Genius and projects folder are in use. See [Settings & Advanced Options](reference/settings.md).

The server keeps running while wafers run, even with no Wafer Fab window open. Stopping the server stops its runs.
