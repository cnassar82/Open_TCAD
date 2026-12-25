# RIT PMOS150 — Metal-Gate PMOS Flow

Single mask-driven process deck based on Lynn Fuller's RIT PMOS 150 course slides (*PMOS150.pdf* and *SHORT_CAD_PMOS150.pdf*, Rochester Institute of Technology).

- **Technology:** 150 mm p-channel metal-gate (aluminum) MOSFET on n-type (100) silicon (5–15 Ω·cm).
- **Device in `layout/devices.json`:** `pmos_l20` (the measured 200 × 20 µm transistor).
- **Reference data (`reference/rit_pmos150.json`):** Measured 200 × 20 µm PMOS $I_D$–$V_D$ and $I_D$–$V_G$ curves (p. 76, $V_T = -1.0785$ V linear extrapolation), RIT Athena S/D profile and junction depth (~2.0 µm, p. 56, RIT simulation), furnace oxide thickness targets (6500 / 4000 / 8000 / 700 Å, pp. 15, 38–39, 54), and nominal P⁺ sheet resistance target (~100 Ω/sq, `SHORT_CAD_PMOS150.pdf` p. 14). *(Note: the CDE ResMap wafer map on pp. 7, 48 and groove-and-stain image on p. 46 of `PMOS150.pdf` are generic demonstration/textbook figures, not PMOS150 measurements.)*
- **Result (v0.46):** gate oxide `699.7 Å` vs `700 Å` target; $V_T = -1.067\text{ V}$ vs `-1.079 V` measured (`+11.9 mV`), peak $g_m = 17.6\text{ µS}$ vs `17.0 µS` (`+3.5%`), linear and saturation $|I_D|$ within `2–12%` of measured curves across $V_{GS} = -2\ldots-10\text{ V}$; S/D $R_s = 110.8\text{ }\Omega/\text{sq}$.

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
