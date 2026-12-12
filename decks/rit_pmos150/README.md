# RIT PMOS150 — Metal-Gate PMOS Flow

Single mask-driven process deck based on `process_flows/RIT/metal-gate-pmos/PMOS150.pdf` and `process_flows/RIT/metal-gate-pmos/SHORT_CAD_PMOS150.pdf` (Lynn Fuller, Rochester Institute of Technology).

- **Technology:** 150 mm p-channel metal-gate (aluminum) MOSFET on n-type (100) silicon.
- **Devices in `layout/devices.json`:** `pmos_l20` (measured 200 × 20 µm device), `pmos_l10` (10 µm), and `pmos_l40` (40 µm).
- **Reference data (`reference/rit_pmos150.json`):** Measured Nanospec oxide thicknesses, four-point-probe sheet resistance (pp. 47–48, 60), junction depth (~2.0 µm), Athena S/D profile (p. 56, RIT simulation), and measured 200 × 20 µm PMOS $I_D$–$V_D$ and $I_D$–$V_G$ curves (p. 76, $V_t \approx -1.13$ V).

## How to run in Open TCAD Workbench

1. Launch **Open TCAD Workbench** (`tcad-workbench` or from your desktop application menu).
2. Choose **Examples → RIT PMOS150**: `process.in` opens with the layout's default devices selected.
3. Click **Devices** to inspect the GDS layout (`layout/rit_pmos150.gds`) and cut lines for each gate length.
4. Click **Run** to execute the SUPREM-IV process flow and Genius electrical sweeps (ID–VGS, ID–VDS) for the selected devices.
5. When finished, open **Report → Build project report (all devices)** to regenerate the self-contained HTML report with doping profiles, electrical curves, and reference comparisons.

## Files

- `process.in` — single hand-maintained mask deck with `#|` report annotations.
- `genius/*.inp` — the Genius input of each device (GDS-label contacts, device models, electrical tests); a device runs `genius/<device>.inp` or the file its `layout/devices.json` entry names.
- `layout/rit_pmos150.gds`, `layout/devices.json`, `layout/make_layout.py` — GDS layout and device cut definitions.
- `reference/rit_pmos150.json`, `reference/digitize_raster.json` — digitized reference curves and targets labeled by provenance.
