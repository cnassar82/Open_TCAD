# 3D Devices (process3d)

!!! warning "Experimental"
    3D process and device simulation is newer and less tested than the 2D flow. Check a new device against measurements or a 2D cut before trusting its numbers.

Use 3D when the device has no cross-section that stands for all of it: a fin, a nanosheet, a corner of an isolation edge. For a planar transistor, a 2D cut is faster and better validated, and a [2.5D device](wafer-fab.md#25d-wafers-experimental) covers most narrow-width effects.

A 3D device runs the **same process deck** as the 2D ones. What makes it 3D is its entry in `layout/devices.json`: a rectangular **window** of the GDS cell instead of a cut. Draw it in **Devices…** ([Wafer Fab](wafer-fab.md#3d-wafers-experimental)).

## Your first 3D device

1. Open **Examples…** and pick **RIT 10 nm FinFET**, a working 3D flow.
2. Press **Run wafers**. 3D jobs run one at a time by default (**3D jobs, all decks** in the DOE panel).
3. Click a 3D node and choose **Show the structure** to see the wafer after that cell. Cut planes work as in any 3D view.
4. The electrical tests start by themselves once the last cell is done.

To build your own, start with a small window and a coarse grid. Get the shapes right first, then refine.

## How the wafer is described

The window is divided into columns, seen from above. Each column holds a stack of layers with exact heights, so a 1 nm oxide stays 1 nm whatever the grid. Shapes across the wafer are resolved only as finely as the columns, so **walls and curves need fine columns, flat films do not**. Empty space under an overhang is kept as a layer called `gas`.

| Setting | What it does |
|---|---|
| `maskgrid spac=0.0025` | widest column (µm) |
| `mask … edge.spac=0.0005` | column width at that mask's edges |
| `mask … film=0.022` | extra column lines at the outer face of a film on a sidewall. Give the thickness of a spacer that later becomes a hard mask |
| `maskgrid … symmetric=xz` | mirrors the grid about the window's centre, needed to simulate half a device |
| `line y loc= spac=` | depth range of the wafer |

`method`, `regrid`, `print.1d` and plot cards do nothing in 3D. A process card that 3D cannot simulate is skipped, and the run log says so: read the log of a new deck once.

## Cards for 3D devices only

The **+** menu of a cell has them under **Epitaxy / Stress / Sideways etch (3D devices)**. Analytic junctions use the [`doping` card](mask-decks.md#mask-card-reference).

### Epitaxy

`epitaxy silicon|sige|sic thick=T [ge=X] [c=X] [SPECIES=C] [r111=R] [r110=R] [r311=R] [nonselective] [time=MIN temp=C]`

Grows crystal on every exposed crystal surface, including side walls and the undersides of overhangs.

```
epitaxy sige thick=0.008 ge=0.3                        # one layer of a Si/SiGe stack
epitaxy silicon thick=0.016 phosphorus=2e20 r111=0.5   # faceted source/drain, doped as it grows
epitaxy silicon thick=2 phosphorus=1e16 time=20 temp=1050   # blanket film; a buried layer diffuses up into it
```

- **`thick`** (µm) is the growth on a flat (100) surface.
- **`ge`, `c`** are mole fractions: `sige` needs `ge`, `sic` needs `c`.
- **`SPECIES=`** is an in-situ dopant in cm⁻³, such as `boron=2e20`.
- **`r111`, `r110`, `r311`** are growth rates on those facets relative to (100). `r111=0.4` gives the diamond shape on a fin. Without any rate the film is conformal.
- **`nonselective`** also grows poly on the dielectrics.
- **`time` (min) and `temp` (°C)** anneal the wafer while the film grows.

There is no reactor model: loading effects and growth rate against temperature are not included. SiGe and Si:C diffuse, segregate and oxidize like silicon, and Ge does not interdiffuse.

### Sideways etch

`etch MATERIAL isotropic thick=T undercut`

Starts on **every** exposed face of the material: sideways into a layer stack, under a mask, inside gaps. Only that material goes, and what stays above it hangs free.

```
etch sige isotropic thick=0.005 undercut    # recess for inner spacers
etch sige isotropic thick=0.013 undercut    # release 22 nm wide sheets: more than half the width
```

How the etches differ:

| Card | Removes |
|---|---|
| `etch M dry thick=T` | straight down, up to T |
| `etch M mask=NAME` | the top layer of M in the mask's openings, all of it |
| `etch M all` | every top layer of M that is open from above |
| `etch M isotropic thick=T` | from the top surface only; follows steps, does not reach under overhangs |
| `etch M isotropic thick=T undercut` | from every exposed face, sideways and in gaps too |

`mask=` cannot be combined with `undercut`. Pattern a resist or hard mask first, as in a real process.

### Stress

`stress [MATERIAL=PA] [relax=R] [channel=110|100] [spac=S]`

Brings the wafer to mechanical equilibrium as it stands. Each card adds the lattice misfit of the SiGe or Si:C grown since the card before, and any film stress you give it, then solves for the stress everywhere.

```
stress channel=110                # after the source/drain epitaxy
stress                            # again once the dummy gate is gone
stress nitride=1e9 channel=110    # a nitride film with 1 GPa of tension
```

- **Where to put it:** one card after the source/drain epitaxy and one after the dummy gate is removed. Material etched away between two cards lets go of its load, which raises the channel stress.
- **`MATERIAL=`** is the film's own stress in Pa, biaxial, tension positive.
- **`relax`** is the share of the misfit already lost to dislocations, from 0 (the default) to 1. It applies to the alloys new to that card. The simulator does not predict it: take it from a measurement such as X-ray diffraction.
- **`channel`** is the crystal direction of the window's X axis on a (100) wafer.
- **`spac`** (µm) is the vertical grid of the structured part.

The Viewer shows the result as `Stress xx[GPa]` and so on. It goes to Genius with the device mesh, where it shifts the bands and changes the mobility ([Device simulation](device-simulation.md#stress)).

The solution is elastic only. Thick films with much Ge relax in reality, so **without `relax` treat the stress as an upper limit**. For a FinFET with a pure Ge source/drain, the channel stress came out about four times that of a published simulation, and the cause of the difference is not known.

## Worked example: a gate-all-around nanosheet

![A nanosheet transistor after four process steps, cut along the channel and across the gate](images/process3d-nanosheet.png)

These are the steps that differ from a FinFET. Three 7 nm silicon sheets, 22 nm wide, are separated by 8 nm of SiGe that is removed later.

**1. Grow the stack** (this pair three times), then pattern it with `dry` etches:

```
epitaxy sige thick=0.008 ge=0.3
epitaxy silicon thick=0.007 boron=1e15
```

**2. Recess the source/drain and make inner spacers.** After the `dry` etches have cut the stack beside the dummy gate:

```
etch sige isotropic thick=0.005 undercut
deposit nitride thick=0.02
etch nitride all
```

The nitride must **fill** the recess before it is etched back. A thin film would also stay on the ends of the sheets, and the source/drain could not connect to them.

**3. Grow the source/drain** from the sheet ends:

```
epitaxy silicon thick=0.016 phosphorus=2e21 r111=0.5
```

**4. Remove the dummy gate and release the sheets:**

```
etch poly all
etch oxide mask=GATE
etch sige isotropic thick=0.013 undercut
```

**5. Wrap the gate around them.** Films coat every surface the ambient reaches, undersides included:

```
deposit oxide thick=0.001
deposit hfo2 thick=0.001
deposit tungsten thick=0.05
```

Use `deposit oxide` here, not an oxidizing `diffuse`: oxidation does not work inside gaps.

## The device mesh

**3D mesh…** in the Electrical view (stored as `mesh3d` in `devices.json`) sets the mesh Genius gets. For thin fins and sheets:

| Setting | Value to start from | Why |
|---|---|---|
| `follow` | `false` | keeps vertical walls exact |
| `active_mask` | the fin or sheet mask | tells the mesher where the channel is |
| `h_surface` | 0.0005–0.0007 µm | first spacing at every silicon surface |
| `h_field` | 0.0015–0.0025 µm | largest spacing within `field_depth` |
| `field_depth` | the height of the fin or stack | must reach the lowest sheet |
| `half_z` | `true` | half the nodes. Needs a symmetric device and `maskgrid symmetric=` |
| `depth` | 0.12 µm | silicon kept, counted down **from the top of the silicon**. Include a raised source/drain and the whole stack, or the substrate contact touches the drain |
| `top_cap` | 0.008 µm | cuts off the gate metal that high above the silicon |

If the mesher reports that the structure *is not mirror symmetric*, look for a tilted implant from one side only or a missing `symmetric=`. For channels this thin, also set `quantum=on` (n-channel) or `quantum=holes` (p-channel) on the [`physics` card](device-simulation.md#physical-models).

## Time and memory

Measured on one core of a desktop computer:

| Job | Size | Time | Memory |
|---|---|---|---|
| Nanosheet process, whole flow | 40 × 44 columns | 1–1.7 min | 0.5 GB |
| FinFET, two Id–Vg curves with quantum correction | 46,000 nodes (half the device) | 40 min | 0.9 GB |

Genius memory grows with the node count. Before raising **3D jobs, all decks** above 1, check that two such jobs fit in your memory together.

## Checklist when a result looks wrong

- **One side of the device is doped less:** a tilted implant was shadowed by the resist. Implant from both sides (`rotation=0` and `rotation=180`).
- **The source/drain does not touch a sheet or fin:** look at the structure right after the recess for a film left on the end faces.
- **A material is still there:** the log says `buried … is kept` when `etch … all` could not reach it from above.
- **A large drain current the gate does not change:** compare `I(source)` with `I(body)` in the result file. If the drain current goes to the body, increase `depth`.
- **The current is too low:** check the doping under the spacers. Without an anneal after the epitaxy there may be nothing there.
- **The swing is poor:** check the doping just below the fin or the lowest sheet, where the gate has least control.

More detail on the numerics is in `suprem4/doc/process3d_design.md`.
