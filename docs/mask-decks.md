# Mask-Driven Decks in the Workbench

Traditional 2D process simulation required maintaining separate hand-coded decks for NMOS, PMOS, every gate length, and every monitor structure. Open TCAD's **mask-driven deck** workflow lets you write the fabrication sequence **once** in `process.in` and derive every device automatically from a GDSII layout.

## How It Works

1. **Draw or import a GDSII layout** containing cells for each device (e.g., `NMOS`, `PMOS`, `NMOS_L040`, `GATE_CAP`, `NSD_MON`), with text labels (`source`, `drain`, `gate`, `body`) placed on the contact layer.
2. **Define cuts in `layout/devices.json`** (or build it interactively in **Devices → New from GDS** / **Add device**). Each device entry specifies its GDS cell, cut endpoints `[[x0, y0], [x1, y1]]`, optional `origin`, device `type` (`nmos` / `pmos`), gate length, and optional per-device Genius overrides (such as `gate_wf` for dual-poly CMOS).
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

- **`mask name=NAME gds=LAYER/DATATYPE [edge.spac=...] [halo=...] [halo.spac=...]`**
  Maps a logical mask name to a GDS layer/datatype and tells `maskgrid` how finely to mesh around mask edges and channel halos.
- **`maskgrid spac=S`**
  Automatically generates the initial X `line` cards (`tag=left` through `tag=right`) aligned to every mask edge along the selected cut.
- **`etch MATERIAL mask=NAME [invert] [bias=UM]`**
  Removes `MATERIAL` where the mask is drawn (or where it is *not* drawn when `invert` is specified). `bias=` shifts opening edges outward by `UM` µm.

## Automatic Resist and Blocked-Implant Elision

When the workbench renders `process.in` for a specific device cut:

- If a mask **completely covers** the cut (e.g., the N-well resist mask over an NMOS cell), the resist deposit, resist etch, blocked implant, and resist strip are **elided completely**.
- If a mask **completely exposes** the cut (e.g., an open well window over the entire cell), the unnecessary resist deposit/etch/strip are elided and only the implant is kept.
- If the mask **partially opens** the cut, the exact polygon etches for each opening interval are generated automatically.

## GDS Labels as Device Contacts

In a DOE project (**Process-to-device DOE → New DOE project**), click **Contacts from GDS labels**. Text labels placed on the contact layer (`source`, `drain`, `gate`, `body`) are projected onto each device's 2D cut and matched to the corresponding aluminum pads on the final `.str` mesh. This allows one DOE project to characterize NMOS, PMOS, multiple gate lengths, and MOS capacitors simultaneously without manual contact re-picking.
