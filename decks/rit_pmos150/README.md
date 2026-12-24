# RIT PMOS150 — Metal-Gate PMOS Flow

Single mask-driven process deck based on Lynn Fuller's RIT PMOS 150 course slides (*PMOS150.pdf* and *SHORT_CAD_PMOS150.pdf*, Rochester Institute of Technology).

- **Technology:** 150 mm p-channel metal-gate (aluminum) MOSFET on n-type (100) silicon.
- **Devices in `layout/devices.json`:** `pmos_l20` (measured 200 × 20 µm device), `pmos_l10` (10 µm), and `pmos_l40` (40 µm).
- **Reference data (`reference/rit_pmos150.json`):** measured 200 × 20 µm PMOS $I_D$–$V_D$ and $I_D$–$V_G$ curves (p. 76, $V_t \approx -1.13$ V), the recipes' oxide thicknesses (targets), and RIT's Athena S/D profile (p. 56, a simulation, junction ≈ 2.0 µm).
- **Result (24 December 2026, nothing fitted):** the shipped report shows a current about 40 % below the measured one. Most of that was a coarse mesh under the aluminum gate, fixed since: on the new mesh ID–VG at −0.1 V drain is within 5 % rms from VG = −2 to −9.9 V. The report and the output curves have not been rerun yet; $V_T$ −1.20 V against −1.08 V (linear extrapolation); oxides within 10 % of the targets.

## How to run

1. Launch **Open TCAD Wafer Fab** (`tcad-fab`).
2. Choose **Examples → RIT PMOS150**: `process.in` opens with the layout's default devices selected.
3. Click **Devices…** to inspect the GDS layout (`layout/rit_pmos150.gds`) and cut lines for each gate length.
4. Click **▶ Run wafers** to execute the SUPREM-IV process flow and Genius electrical sweeps ($I_D$–$V_{GS}$, $I_D$–$V_{DS}$) for the selected devices.
5. Click **📄 Report** to regenerate the self-contained HTML report with doping profiles, electrical curves, and reference comparisons.

## Files

- `process.in` — single hand-maintained mask deck with `#|` report annotations.
- `genius/*.inp` — the Genius input of each device (GDS-label contacts, device models, electrical tests); a device runs `genius/<device>.inp` or the file its `layout/devices.json` entry names.
- `layout/rit_pmos150.gds`, `layout/devices.json`, `layout/make_layout.py` — GDS layout and device cut definitions.
- `reference/rit_pmos150.json`, `reference/digitize_raster.json` — digitized reference curves and targets labeled by provenance.
