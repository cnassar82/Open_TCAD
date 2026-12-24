# Meshing Strategy & Best Practices

If you have used classic Stanford SUPREM-IV.GS (or commercial TSUPREM-4), meshing in Open TCAD will feel noticeably different—and much more forgiving. This guide explains how Open TCAD's meshing works, what you still need to control in your deck, and practical settings that work well across 1D, 2D, 2.5D, and 3D flows.

---

## How Open TCAD Differs from Classic SUPREM-IV

In classic SUPREM-IV.GS, you had to carefully hand-craft the starting grid to anticipate every moving boundary (oxidation, etch, deposition) and every junction, because the original triangulation deformed directly and could easily tangle or collapse. You also had to over-refine the gate channel from line 1 if you planned to hand the mesh to a device simulator.

Open TCAD changes four things:

1. **Exact boundary geometry core (`CDT` + `Mmg2d`).** Every deposition, etch, CMP planarization, oxidation, and silicidation updates exact material polygons and rebuilds or adapts a conforming mesh automatically. You do not need to over-mesh the starting grid just to survive LOCOS or spacer etchback.
2. **Automatic doping-driven regrid.** Before diffusion steps, SUPREM-IV automatically refines silicon (never coarsens it) where dopant gradients exceed what the current mesh resolves.
3. **Automatic thin-film layering.** Before non-oxidizing diffusions, thin dielectrics like gate oxide are automatically refined to at least `SUPREM4_THIN_FILM_LAYERS` (default `4`) vertex-aligned layers so dopants cannot leak numerically across a thin gate oxide.
4. **Separate device mesh (`regrid device`).** Before Genius runs, Open TCAD automatically builds a separate device copy (`study-device-mesh.str`) with a structured **1 nm** first silicon row under thin gate dielectrics. That means **you do not need a 1 nm surface Y-grid at the start of your process deck** just to get accurate MOSFET currents.

---

## Starting Grid Best Practices

### Vertical (Y) grid

Start fine enough to resolve implants and shallow junctions, then coarsen smoothly into the substrate. Keep the substrate deep enough to hold the wells and depletion regions (`10 µm` is standard for bulk CMOS):

```text
line y loc=0   spac=0.01  tag=top
line y loc=0.1 spac=0.025
line y loc=0.4 spac=0.08
line y loc=1.5 spac=0.25
line y loc=10  spac=1.5   tag=bottom
```

- **Surface (`y = 0`):** `0.01–0.015 µm` works well for most CMOS flows (`0.005 µm` for ultra-shallow 100 nm junctions; `0.015–0.02 µm` for deeper STI trenches or older micron-scale flows).
- **Channel / S/D region (`0.1–0.4 µm`):** `0.025–0.08 µm`.
- **Well / substrate (`1–10 µm`):** Coarsen to `0.25–2.0 µm` so you do not waste nodes in flat bulk silicon.

### Lateral (X) grid in mask decks

In a mask deck, keep `maskgrid` coarse and let `edge.spac` and `halo` place fine lines only where geometry or doping actually changes:

```text
mask name=NWELL   gds=1/0
mask name=PWELL   gds=2/0
mask name=ACTIVE  gds=3/0 edge.spac=0.05
mask name=POLY    gds=4/0 edge.spac=0.02 halo=0.35 halo.spac=0.02
mask name=NLDD    gds=5/0
mask name=PLDD    gds=6/0
maskgrid spac=0.1
```

- **Keep `maskgrid` coarse:** `0.1–0.5 µm` for 0.35–2 µm CMOS (`0.05 µm` for 100 nm CMOS, `2.5 µm` for 20 µm metal-gate PMOS).
- **Refine `POLY` edges + halo:** Put your finest `edge.spac` (`0.005–0.04 µm`) on `POLY`, and use `halo=` + `halo.spac=` to extend a fine band across the channel and LDD/extension junctions without refining the rest of the wafer.
- **Refine `ACTIVE` edges:** Use `edge.spac=0.04–0.05 µm` for 2D LOCOS bird's beak. For Z–Y width cuts or 3D windows where the bird's beak is the focus, tighten it to `edge.spac=0.025 halo=0.35 halo.spac=0.035`.
- **Leave broad masks coarse:** Well, select, and contact masks rarely need tight `edge.spac` (leave it off or use `0.04–0.1 µm`).

---

## Controlling Mesh Size & Solver Speed

### Set a node budget (`method max.points=N`)

Long 2D CMOS flows with multiple oxidations and implants will steadily grow the mesh if left uncapped. Always set `method max.points=` (also accepted as `max.nodes=`) near the top of a 2D deck:

```text
method two.dim viscous oxide.rel=1e-2 grid.oxide=0.02 max.points=6000
```

- **Typical values:** `6000–10000` for 2D CMOS flows (`9000–10000` for 100 nm CMOS or deep STI trenches).
- **Safety checks:** When the budget triggers, Open TCAD coarsens flat regions with material-aware sizing while checking that dopant inventory stays conserved within `1e-3` and silicon area within `0.1%`.
- **Photoresist protection:** While photoresist is on the wafer, the budget is temporarily relaxed so masked implants do not trigger an unwanted remesh of the silicon.
- Set `max.points=0` to disable the cap.

### Oxide spacing and viscous LOCOS convergence

- **`grid.oxide=`** sets the target element spacing inside growing oxides (`0.02–0.04 µm` for CMOS, `0.03 µm` for deep STI trenches, `0.05 µm` for wide bipolar). Too small a value explodes node count inside thick field oxides; too large a value under-resolves the bird's beak.
- **Viscous LOCOS:** Use `method ... viscous oxide.rel=1e-2` (relaxed viscous-flow Newton tolerance). If stress-dependent viscosity stalls near sharp nitride corners, add `oxide stress.dep=false`—it keeps the bird's beak shape while converging reliably.
- **Never use `method erfc` for masked LOCOS:** SUPREM-IV's analytical `erfc` model ignores nitride masks.

---

## Explicit `regrid` vs. `method keep.grid`

### When to use explicit `regrid`

Automatic regrid runs before diffusion, which is usually enough. There are three cases where an explicit `regrid` card helps:

1. **Right after shallow LDD / extension implants** (before spacer deposition and RTA):
   ```text
   regrid decades=0.5 hmin=0.005
   ```
   This captures steep lateral and vertical junction gradients immediately (`decks/ucbcmos161`, `decks/ucbcmos180`).
2. **At the end of a non-mask or thin-film flow** (`regrid` in `decks/rit_siog_tft`) to produce well-conditioned triangles before device export.

3. **Before a shallow implant into a wafer with widely spaced `line x` cards:** the automatic regrid after `initialize` makes the elements under the surface about as tall as the lateral spacing, whatever the `line y` cards say. Every mesh point takes the average of the implanted profile over its volume, so the dose in each layer is right on any mesh, but a profile thinner than an element is spread over the element and ends up too deep. SUPREM-IV warns when the silicon elements are more than twice as tall as the implant's straggle. Refine first:
   ```text
   regrid
   ```
   Depth at 1e17 cm⁻³ after 1e14 cm⁻² implants (`pearson`), in nm:

   | Implant | Correct (fine rows, `keep.grid`) | Default, X lines 0.25 µm apart | Default, 0.05 µm | 0.25 µm with `regrid` first |
   | --- | --- | --- | --- | --- |
   | As 40 keV, bare silicon | 80 | **163** | 85 | 89 |
   | B 10 keV, bare silicon | 92 | **167** | 101 | 104 |
   | BF₂ 10 keV through 20 nm oxide | 14 | **82** | 23 | 17 |
   | B 100 keV, 1e13 cm⁻², bare silicon | 456 | 467 | 451 | – |

   Leave `hmax` out on a real wafer. It limits the elements of the whole wafer, so `hmax=0.05` took 38,000–60,000 points on the UCB 0.16 µm and Sub-CMOS wafers, where plain `regrid` takes 7,000–10,000. Above `method max.points` SUPREM-IV then coarsens the surface as well, and the shallow implant gets worse. If the warning stays after `regrid` (a deep implant into a very wide wafer), raise `max.points` and lower `hmax` step by step. Without the warning, no `regrid` is needed: for B 100 keV it made the depth worse (557 instead of 490 nm at 1e14 cm⁻²).

   The other warning, `implant retained … of the requested dose`, means that ions left the structure: through the bottom of a thin one, or the open side of a tall gate or mask.

### When to use `method keep.grid`

`method keep.grid` turns off automatic doping regrid so silicon keeps its original vertical `line` columns. Use it **only** when a wide uniform device requires every column to share the exact same 1D vertical profile—for example, a wide bipolar emitter (`decks/rit_npn1991`, which uses `2 µm` X columns of `20 nm` Y rows down to `2.5 µm` and `max.points=26000`).

> **Tradeoff:** With `keep.grid`, a growing thermal oxide over wide fixed columns can remain one element thick, which makes dopant segregation into the oxide sensitive to column width. For MOSFETs, leave `keep.grid` off.

---

## Steep Topography, Resist, and Etch Tricks

- **Planarized resist over poly + spacers:** Conformal `deposit photoresist thick=... divisions=...` works well on flat or gently stepped surfaces, but over tall polysilicon gates with steep sidewall spacers it can fold or pinch. Use `deposit photoresist file=resist_top.dat divisions=8` with a flat top-surface profile to model spin-coated resist cleanly (`decks/rit_subcmos2014`, `decks/rit_advcmos2014`).
- **Resist thickness vs. dry etch depth:** If you approximate a wet BOE etch with `etch oxide dry thick=1.5`, make sure the photoresist is thicker than the etch depth (e.g., `1.8 µm` instead of `1.3 µm`) so the mask is not etched away.
- **Clearing tall metal topography:** On tall final metallization steps, `etch aluminum mask=METAL1 invert top=-6` extends the etch window well above the highest aluminum feature so no stray slivers remain.

---

## The Device Mesh Handoff (`regrid device`)

Genius does **not** solve on the process mesh. After the last process step, Wafer Fab automatically runs `regrid device`, writing `study-device-mesh.str` while keeping `study-device.str` untouched:

- Boundaries and material interfaces keep their shape to 0.3 nm, with their points re-spaced to 8 nm (wider where the process mesh is wider), so the channel gets the same mesh whatever spacing the process steps left.
- Dopant profiles are transferred with inventory conserved.
- Thin gate dielectrics are layered.
- Silicon under thin gate dielectrics gets a structured layer of right-angled cells: `surf.first = 1 nm` first row, growing by `1.3×` down to `surf.depth = 25 nm`. It goes on for 25 nm past the gate's edges, and a poly gate has the same rows on its side.
- A gate is silicon, poly or metal (aluminum, molybdenum, titanium, titanium silicide) facing silicon across at most `0.1 µm` of oxide or oxynitride. For a gate on a thicker oxide, raise **Device mesh: thickest gate oxide** in **Settings** (`SUPREM4_DEVICE_GATE_OXIDE_MAX_UM`). If a run log says `device surface layer: 0 points`, no gate was found.

This matters hugely for mobility accuracy: on raw process meshes (2–6 nm first rows and obtuse triangles in the channel), linear transconductance can vary by >2× across meshes. On the structured device mesh, spread drops to ~2%, and the calibrated `IALM` surface-scattering parameters assume this 1 nm first row.

You only need to write `regrid device` explicitly in a deck if you are exporting a structure directly from the command line.

---

## 2.5D & 3D Meshing Guidelines *(Experimental)*

- **2.5D extrusion (`layout/devices.json` `"extrude"` / **2.5D mesh…**):**
  - **Crop outer field oxide:** Set `crop_x` (for example `[1.5, 8.65]` in `ucbcmos161`) to drop wide outer field-oxide margins so the 3D prism mesh focuses on the active and contact regions.
  - **Z–Y width cuts:** Put a finer `ACTIVE` edge spacing and halo (`edge.spac=0.025 halo=0.35 halo.spac=0.035`) on the deck so the width cuts resolve the LOCOS bird's beak. Z planes are placed automatically—fine where the silicon surface drops and coarse in the flat channel center.
- **Full 3D windows (`process3d` / **3D mesh…**):**
  - **Keep the window tight:** Every extra micron of window area multiplies 3D column count and Genius memory.
  - **Use hybrid elements (`"elements": "hybrid"`):** Keeps thin gate oxides conformal without exploding the prism count.
  - **Iterate coarse, validate fine:** Use **3D mesh…** in the **Electrical** view to crop the window or coarsen spacing while debugging, then tighten for final runs (which can take several hours and several GB of RAM).

---

## Quick Reference: Starting Settings by Device Type

| Flow Type | `maskgrid` | Key `edge.spac` / `halo` | Surface Y `spac` | `grid.oxide` | `max.points` | Notes |
|---|---|---|---|---|---|---|
| **1D column** (`point`) | n/a | n/a | `0.005–0.01 µm` | `0.02 µm` | default | Very fast (seconds) |
| **2D CMOS (0.35–1.0 µm)** | `0.1–0.5 µm` | `ACTIVE 0.05`, `POLY 0.02` (`halo 0.35`) | `0.01 µm` | `0.02–0.04 µm` | `6000–10000` | `regrid decades=0.5 hmin=0.005` after LDD |
| **2D 100 nm CMOS** | `0.05 µm` | `POLY 0.005` (`halo 0.3, halo.spac 0.01`) | `0.005 µm` | `0.02 µm` | `9000` | Use `mult.rot=4` on self-aligned implants |
| **2D STI CMOS** | `0.1 µm` | `ACTIVE 0.05`, `POLY 0.02` | `0.015 µm` | `0.03 µm` | `10000` | `oxide stress.dep=false`, `etch nitride cmp` |
| **Wide Bipolar NPN** | `2.0 µm` | `BASE/EMITTER 0.25` | `0.02 µm` (to 2.5 µm) | `0.05 µm` | `26000` | Add `method keep.grid` for uniform emitter |
| **2.5D / 3D MOSFET** *(exp.)* | `0.1 µm` | `ACTIVE 0.025` (`halo 0.35, halo.spac 0.035`) | `0.01 µm` | `0.02 µm` | `6000` | Set `crop_x` (2.5D) or `elements: hybrid` (3D) |
