# RIT Sub-CMOS 2014 — 1.0 µm Twin-Well LOCOS CMOS Flow

Single mask-driven process deck based on `process_flows/RIT/subu-cmos/SubCmos2014_0p5um.pdf` (Lynn Fuller, Rochester Institute of Technology; layout $\lambda = 0.5\,\mu\text{m}$, minimum gate length $L = 1.0\,\mu\text{m}$).

- **Technology:** Self-aligned twin-well CMOS with LOCOS isolation, channel-stop implant, n+ polysilicon gates for both NMOS and PMOS, LDD implants, oxide spacers, S/D activation, contact cuts, and first aluminum.
- **Devices in `layout/devices.json`:** `nmos` ($L = 1.0\,\mu\text{m}$), `pmos` ($L = 1.0\,\mu\text{m}$), `nmos_l2` ($2.0\,\mu\text{m}$), and `pmos_l2` ($2.0\,\mu\text{m}$).
- **Reference data (`reference/rit_subcmos2014.json`):** Process targets (p. 11: $V_{DD} = 5\,\text{V}$, $V_t = \pm 0.75\,\text{V}$, $t_{\text{ox}} = 150\,\text{Å}$), hand calculations (pp. 52, 74), and polysilicon sheet resistance (p. 89); measured NMOS and PMOS parameters of the John Galt test chip (L/W = 2/4 µm, lot F080729, *CMOS Testing of First John Galt Chips*, pp. 24–30) and the measured NMOS curves digitized from its curve-tracer screenshots (pp. 25–27: ID–VD family at VG = 1.5–5 V, ID–VG at VD = 0.1 V on linear and log axes and at VD = 5 V).

## How to run in Open TCAD Workbench

1. Launch **Open TCAD Workbench** (`tcad-workbench` or from your desktop application menu).
2. Choose **Examples → RIT Sub-CMOS 2014**: `process.in` opens with the layout's default devices selected.
3. Click **Devices** to inspect the GDS cells (`layout/rit_subcmos2014.gds`) and verify how `process.in` renders NMOS and PMOS from one deck.
4. Click **Run** to run SUPREM-IV through first metal and run the Genius electrical tests (IALM mobility, ID–VGS and ID–VDS).
5. Open **Report → Build project report (all devices)** to build the self-contained HTML report comparing simulated thicknesses, doping profiles, and electrical metrics against the PDF targets.

## Files

- `process.in` — single hand-maintained mask deck with `#|` report annotations.
- `genius/*.inp` — the Genius input of each device (GDS-label contacts, device models, electrical tests); a device runs `genius/<device>.inp` or the file its `layout/devices.json` entry names.
- `layout/rit_subcmos2014.gds`, `layout/devices.json`, `layout/make_layout.py` — GDS layout and device cut definitions.
- `reference/rit_subcmos2014.json`, `reference/digitize_raster.json` — process targets, hand calculations and John Galt measurements labeled by provenance; the digitizer spec for the measured curves (`suprem4/tools/digitize_raster.py`).
