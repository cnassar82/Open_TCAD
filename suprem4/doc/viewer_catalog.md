# Structure viewer: feature catalog (2026-12-16)

Inventory of `suprem_viewer/` before the overhaul. Every item here must exist in the new
viewer, or be dropped deliberately and noted.

## Entry points
- `suprem_viewer.py PATH`: the workbench opens structures and curve files this way
  (app.py:2100, 2168; extrude_3d_wizard.py:537). Also `--initial-dir DIR`, and Ctrl+O to open a file.
- Batch/CLI: `--field --log10 --abs --mesh --junction --depletion --contours N --vmin --vmax
  --y-stretch --save PNG --line x0,y0,x1,y1 --line-samples --line-save --line-csv --list
  --plot`.
- Library use by the reports, measurements, doping and the tests: `read_structure`,
  `sample_line_profile`, `material_thickness_rows`, `draw_smooth_field`,
  `field_colour_map`, `scalar_values`, `field_display_values`, `add_material_legend`,
  `add_field_colorbar`, `Region`, `SupremStructure`. **These are kept as a library; the
  overhaul replaces the GUI only.**

## File formats
- 2D: SUPREM-IV `.str`, the alternative str format, MEDICI TIF, and Genius 2D VTU (solutions included).
- 3D: Genius VTU (tets, prisms, hexes), TIF3D, and process3d VTU (hex columns).
- Curves: Genius `.dat` I-V and CSV tables. Several result files can be overlaid.

## 2D structure view (Tk + matplotlib)
- Field picker: Material (with a legend), dopants, Net Doping, and the solution fields (potential, n, p, E…).
- Toggles:
  - `log10` and `abs`, plus a signed-log doping colormap (diverging, by decade).
  - `smooth` (node interpolation).
  - `mesh` overlay, `junction` line, `depletion` edges (requires a carrier solution).
  - Contour levels.
- Colour scale: auto, or set min/max; a colorbar.
- `Y stretch` (vertical exaggeration).
- Matplotlib toolbar: pan, zoom, home, save.
- Line profile (x0, y0, x1, y1, samples): a separate window with log/abs, Save PNG and Save CSV.
  It can overlay reference CSV files with an x shift, and finds the reference folder automatically.
- Material thicknesses along x (x0, x1, samples): a table window with Save CSV.
- Save PNG; Redraw; Apply Scale.

## 3D (same Tk window, in 3D mode)
- **2D slice:** an X, Y or Z plane, with a slider and a position entry. The slice is drawn as a 2D map
  with the 2D field options, but not every 2D feature works on slices.
- **Inline 2.5D:** a matplotlib cutaway with cuts X≤ / Y≥ / Z≤, Mirror Z=0, Fade oxide, and Reset.
- **Interactive WebGL viewer** (`webgl_3d.py`): a local HTTP server, opened in the browser.
  - Navigation: orbit, pan, zoom. View presets: Iso, Front X-Y, Side Z-Y, Top X-Z, Iso back, Reset.
  - Cut sliders X≤, Y≥, Y≤, Z≤.
  - Field colouring.
  - A 2D slice modal, rendered as a PNG on the server (a static image).
  - Docker: `OPEN_TCAD_WEBGL_HOST` / `OPEN_TCAD_WEBGL_PORT`.

## Curves window
- Choice of X and Y columns, log |Y|, |X|.
- Overlay files…, Clear overlays.
- Device width (µm) scales the simulated currents.
- Extract VT / BVDSS (the workbench recipes).
- Save PNG.

## Contact editor (`genius_contact_gui.py`)
- Pick a region or edge, with box-edge and mesh display and Y stretch.
- Add, edit and delete contacts (ohmic, or gate with a work function).
- Save TIF + deck.

## Pain points to fix
- Three different UIs: Tk 2D, matplotlib 2.5D and a browser 3D page.
- 3D slices lose the 2D tools: no line profile, junction or contours on a slice.
- Matplotlib redraws of big meshes (100k+ elements) take seconds, and every change redraws all of it.
- Doping inside a 3D structure is only visible on the outer faces or one slice at a time.
- One file per window; no side-by-side views.
