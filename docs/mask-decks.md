# Mask-Driven Process Decks

Traditional 2D process simulation required maintaining separate hand-coded decks for NMOS, PMOS, every gate length, and every monitor structure. Open TCAD's **mask-driven deck** workflow lets you write the fabrication sequence **once** in `process.in` and derive every device — 1D points, 2D cuts, and experimental 2.5D/3D devices — automatically from a GDSII layout.

## How It Works

1. **Draw or import a GDSII layout** containing cells for each device (e.g., `NMOS`, `PMOS`, `NMOS_L040`, `GATE_CAP`, `NSD_MON`), with text labels (`source`, `drain`, `gate`, `body`) placed on the contact layer.
2. **Define devices in `layout/devices.json`** (or build them interactively in **Devices…** in Wafer Fab or the legacy Workbench). Each entry specifies its GDS cell, geometry (`point` for 1D, `cut` for 2D, `join` for 2.5D, or `window` for 3D), device `type` (`nmos`, `pmos`, `bipolar`, `generic`), gate length/width, and optional Genius overrides (such as `gate_wf` for dual-poly CMOS).
3. **Write one `process.in`** using mask cards instead of hardcoded coordinates:
   ```text
   mask name=NWELL  gds=1/0 edge.spac=0.1
   mask name=ACTIVE gds=2/0 edge.spac=0.05
   mask name=POLY   gds=4/0 edge.spac=0.01 halo=0.35 halo.spac=0.02
   mask name=NSD    gds=5/0 edge.spac=0.05
   mask name=CONT   gds=7/0 edge.spac=0.05
   maskgrid spac=0.1
   ```
4. **Reference masks on litho/etch steps:**
   ```text
   deposit photoresist thick=1.5 divisions=6
   etch photoresist mask=NWELL
   implant phosphorus dose=3e13 energy=170
   etch photoresist all
   ...
   etch poly mask=POLY invert
   ```

## Mask Card Reference

- **`mask name=NAME gds=LAYER/DATATYPE [edge.spac=...] [halo=...] [halo.spac=...] [film=T1,T2] [grow=G] [shrink=S] [shift=X] [shift.left=L] [shift.right=R]`**
  Maps a logical mask name to a GDS layer/datatype. `edge.spac` puts an X mesh line at each of the layer's edges in the cut; `halo` adds lines `halo` µm outside each drawn shape and at its center, at spacing `halo.spac` (the LDD and channel around a gate). `film=0.0005,0.0019` adds lines at the outer faces of films deposited on the sidewall (first film first), so a thin gate stack on a fin keeps its thickness in 3D. `grow`/`shrink` (µm per side) and `shift` (µm, positive to the right) transform the drawn shapes before meshing and etching: a mask bias or misalignment that can be a DOE factor (`grow={{gate_grow=0}}`). The Process Wizard's mask dialog exposes them.
- **`maskgrid spac=S [left.spac=S] [right.spac=S] [symmetric=x|z|xz]`**
  Generates the initial X `line` cards (`tag=left` through `tag=right`) aligned to every mask edge along the selected cut. `left.spac`/`right.spac` set the spacing at the cut ends, for a cut that starts inside a shape, such as the symmetry plane of a mirrored half-cell. `symmetric=` (3D windows only) mirrors the grid about the window centre, with a line on it, so a device can be cut in half there (`half_z`).
- **`doping SPECIES conc=C|dose=D [peak=P] sigma=S [lateral=L] [y=Y] [mask=NAME [invert] [grow=G] [edge.conc=C]]`** (3D windows only)
  Adds an analytic Gaussian profile to the silicon, for an ideal junction. `peak` and `sigma` (µm) set the depth profile, and `lateral` how it falls outside the mask opening. `edge.conc=1e19` puts that concentration on the opening's edge, and `grow=` then moves it, so one number sets the gate overlap or underlap.
- **`epitaxy silicon|sige|sic thick=T [ge=X] [c=X] [SPECIES=C] [r111=R] [r110=R] [r311=R] [nonselective] [time=MIN temp=C]`** (3D windows only)
  Grows crystal on every exposed crystal surface: blanket epi, raised or recessed source/drain, SiGe stressors, or Si/SiGe stacks. `thick` (µm) is the growth on a flat (100) surface, `ge`/`c` the mole fraction, and `SPECIES=` an in-situ dopant in cm⁻³. `r111=0.4` lets the {111} facets grow at 0.4 times the (100) rate, which gives the diamond shape on a fin; without rates the film is conformal. `nonselective` also grows poly on the dielectrics. With `time` and `temp` the wafer is annealed as it grows, so a buried layer diffuses up. Its lattice misfit counts once a `stress` card follows.
- **`stress [MATERIAL=PA] [relax=R] [channel=110|100] [spac=S]`** (3D windows only)
  Brings the wafer to mechanical equilibrium as it stands. Each card adds the lattice misfit of the SiGe or Si:C grown since the card before, and the intrinsic stress of new films (`nitride=1e9`: biaxial, tension positive), then relaxes the whole structure. Material etched away between two cards lets go of its load, so put one card after the source/drain epitaxy and another after the dummy gate is removed. `channel=` is the crystal direction of the window's X axis on a (100) wafer, `spac` (µm) the vertical grid of the structured part. The stress shows in the Viewer (`Stress xx[GPa]`, …) and goes to Genius with the device mesh, where it shifts the bands and changes the mobility ([Device simulation](device-simulation.md#stress)). Elastic only: a thick film with much Ge relaxes in reality, and `relax=0.3` takes 30 % of the misfit away from the alloys new to that card. That share is an input, best from a measurement (X-ray diffraction); it is not predicted.
- **`etch MATERIAL mask=NAME [invert] [grow=G] [shrink=S] [shift=X] [bias=B] [top=Y] [bottom=Y]`**
  Removes `MATERIAL` where the mask is drawn (or where it is *not* drawn when `invert` is specified). `grow`/`shrink`/`shift` transform the drawn shapes before `invert`; `bias=` moves each opening edge outward after `invert` (negative shrinks openings). An opening that reaches a cut end becomes an `etch left`/`etch right`, an interior one a polygon from `top` to `bottom`, and a full-width opening `etch all`.

## Automatic Resist and Blocked-Implant Elision

When the workbench renders `process.in` for a specific device cut:

- If a mask **completely covers** the cut (e.g., the N-well resist mask over an NMOS cell), the resist deposit, resist etch, blocked implant, and resist strip are **elided completely**.
- If a mask **completely exposes** the cut (e.g., an open well window over the entire cell), the unnecessary resist deposit/etch/strip are elided and only the implant is kept.
- If the mask **partially opens** the cut, the exact polygon etches for each opening interval are generated automatically.

## Devices File

`layout/devices.json` lists the devices of the layout:

```json
{"gds": "rit_advcmos2014.gds", "default_devices": ["nmos", "pmos"],
 "devices": {"nmos": {"cell": "NMOS", "cut": [[0, 0], [9.5, 0]], "type": "nmos",
                      "gate_length_um": 0.5, "genius": "nmos.inp"}}}
```

Per device: the GDS `cell`, the `cut` endpoints (µm), an optional `origin` (deck X of the cut start), `type` (`nmos`, `pmos`, `npn`…), descriptive entries such as `description`, any numbers a report can plot against (`gate_length_um` for `@trend`), and `genius`, the device's Genius file when it is not `genius/<device>.inp`. `default_devices` are selected when the deck is opened.

## GDS Labels as Device Contacts

Text labels in the GDS name the interval of their layer that contains them. A device's Genius file places each electrode on the conductor under the label of the same name (`CONTACT Type=OhmicContact ID=drain`), so one file serves every gate length and both polarities of a layout. See [Device Genius Files](workbench.md#device-genius-files) and [Electrodes](device-simulation.md#electrodes). DOE projects (**Process-to-device DOE → New DOE project**) use the same labels through **Contacts from GDS labels**.

## Examples

Every shipped example is a mask deck: `decks/<flow>/process.in`, `layout/<flow>.gds` and `layout/devices.json`. The generator of each layout (`layout/make_layout.py`) is kept beside it, so the assumed geometry is documented and can be changed. **New project…** in the deck library starts a mask deck from any GDS.
