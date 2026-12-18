# Wafer Fab (preview)

The **Wafer Fab** is the browser interface that will replace the Tk workbench. It shows a process deck as a list of cells (the process recipe) beside the wafers of a design of experiments (the wafer flow). Each row of the wafer flow lines up with its cell. This preview reads decks and designs, edits the design, and shows the split tree. Running wafers from the tree, editing cells and the process wizards come in later releases; until then, edit and run decks in the [Workbench](workbench.md).

Open it from the repository root, optionally with a deck:

```sh
python3 suprem_viewer/webapp/server.py --fab decks/rit_advcmos2014/process.in
```

It uses the same local server, access token and theme as the Viewer. **Viewer ↗** opens the Viewer in another tab. The deck list shows the `.in` files of the projects in your projects folder.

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

The variant whose lines are not commented out with `#%> ` is the one a plain run uses. Every fab marker is a comment, so the file stays a deck that the Workbench, `maskdeck.py render` and SUPREM-IV run unchanged.

## Design of experiments

The deck says what may vary: `{{name=default}}` factor values (Workbench: **Mark factor**) and cell variants. The **DOE** panel chooses what this experiment uses:

- **Devices** of a mask deck (cells and cuts of `layout/devices.json`).
- **Factors**: the levels of each factor, separated by commas or spaces. An empty field keeps the default.
- **Cell variants**: the variants a cell's wafers get. **Bypass a cell in some wafers** adds a choice between the cell *as written* and *skip*.
- **Pruned wafers**: select a node and click **Prune these wafers** to leave its combinations out.

Every combination of the choices is a wafer. **Save design** writes the design beside the deck as `<deck>.fab.json` (`process.fab.json`) and leaves the deck unchanged.

## The wafer flow

Each node is a group of wafers that are identical up to that row, so they are simulated once there. The tree comes from the decks themselves, not from where a choice is set: at each row, wafers share a node while their rendered decks agree on every step that changes the structure. Comments and output cards such as `print.1d` and `structure outfile=` are ignored. This has consequences:

- A choice splits the wafers at the first cell where it changes the deck. The badge on the recipe card sits there.
- Devices of a mask deck share nodes for as long as their cuts give the same mesh and steps. In `rit_advcmos2014`, NMOS and PMOS share the first five cells.
- A choice with no effect on a branch doesn't split it. A PWELL-masked implant is dropped on the PMOS cut, so sweeping its dose splits only the NMOS wafers.
- Editing a cell changes the nodes of that row and every row below it. An edit that changes how earlier steps render also changes earlier rows: moving a mask edge changes the `maskgrid` mesh from the first row.

Wafers are numbered depth-first through the tree, so every node holds a contiguous range such as `4–6`. A dashed node has no process step for its wafers in that cell (a bypassed cell).

Drag or Shift+wheel to pan the wafer flow. Ctrl+wheel or the − / + buttons zoom it, and ⤢ fits all wafers to the width.
