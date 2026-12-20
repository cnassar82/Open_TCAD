# RIT Sub-CMOS 2014 — 1.0 µm Twin-Well LOCOS CMOS Flow

Single mask-driven process deck based on Lynn Fuller's RIT Sub-CMOS 2014 course slides (*SubCmos2014_0p5um.pdf*, Rochester Institute of Technology; layout $\lambda = 0.5\,\mu\text{m}$, minimum gate length $L = 1.0\,\mu\text{m}$).

- **Technology:** Self-aligned twin-well CMOS with LOCOS isolation, channel-stop implant, n+ polysilicon gates for both NMOS and PMOS, LDD implants, oxide spacers, S/D activation, contact cuts, and first aluminum.
- **Devices in `layout/devices.json`:** `nmos_l2` ($2.0\,\mu\text{m}$) and `pmos_l2` ($2.0\,\mu\text{m}$) by default (matching the John Galt test chip), plus optional `nmos` ($1.0\,\mu\text{m}$) and `pmos` ($1.0\,\mu\text{m}$). The compact 17 µm cut keeps the John Galt 4 µm contact-to-gate spacing with a backside body contact, and both Genius files set `contact_res=2000` Ω·µm per side for bare Al on n⁺/p⁺ (no silicide).
- **Reference data (`reference/rit_subcmos2014.json`):** Process targets (p. 11: $V_{DD} = 5\,\text{V}$, $V_t = \pm 0.75\,\text{V}$, $t_{\text{ox}} = 150\,\text{Å}$), hand calculations (pp. 52, 74), and polysilicon sheet resistance (p. 89); measured NMOS and PMOS parameters of the John Galt test chip (L/W = 2/4 µm, lot F080729, *CMOS Testing of First John Galt Chips*, pp. 24–30) and the measured curves digitized from its curve-tracer screenshots: NMOS pp. 25–27 (ID–VD family at VG = 1.5–5 V, ID–VG at VD = 0.1 V on linear and log axes and at VD = 5 V), PMOS p. 29 (ID–VD family at VG = −2.5 to −5 V, ID–VG at VD = −0.1 V on linear and log axes and at VD = −5 V). **That lot is a special flow**, not the 2014 flow of the deck: the old p-well implant (boron 2e13 cm⁻² at 35 keV) and no PMOS VT-adjust implant (its mask was made incorrectly). Both steps are marked `SPECIAL FLOW` in `process.in`; compare the measurements with the deck run as that flow.

## How to run

1. Launch **Open TCAD Wafer Fab** (`tcad-fab`, or the legacy Tk Workbench `tcad-workbench`).
2. Choose **Examples → RIT Sub-CMOS 2014**: `process.in` opens with the layout's default devices selected.
3. Click **Devices…** to inspect the GDS cells (`layout/rit_subcmos2014.gds`) and verify how `process.in` renders NMOS and PMOS from one deck.
4. Click **▶ Run wafers** to run SUPREM-IV through first metal and run the Genius electrical tests (IALM mobility, $I_D$–$V_{GS}$ and $I_D$–$V_{DS}$).
5. Click **📄 Report** to build the self-contained HTML report comparing simulated thicknesses, doping profiles, and electrical metrics against the PDF targets.

## Files

- `process.in` — single hand-maintained mask deck with `#|` report annotations.
- `resist_top.dat` — planarized top-surface profile used for spin-coated photoresist over the steep poly+spacer topography (conformal deposition folds over narrow spacer steps).
- `genius/*.inp` — the Genius input of each device (GDS-label contacts, device models, electrical tests); a device runs `genius/<device>.inp` or the file its `layout/devices.json` entry names.
- `layout/rit_subcmos2014.gds`, `layout/devices.json`, `layout/make_layout.py` — GDS layout and device cut definitions.
- `reference/rit_subcmos2014.json`, `reference/digitize_raster.json` — process targets, hand calculations, and digitized John Galt measurements labeled by provenance.
