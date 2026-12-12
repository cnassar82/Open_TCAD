# RIT Advanced CMOS 2014 — 0.50 µm Dual-Poly CMOS Flow

Single mask-driven process deck based on `process_flows/RIT/advanced-cmos/AdvCmos2014_0p25um.pdf` (Lynn Fuller, Rochester Institute of Technology; layout $\lambda = 0.25\,\mu\text{m}$, drawn $L_{\text{poly}} = 0.50\,\mu\text{m}$).

- **Technology:** Dual-poly (n+ poly NMOS, p+ poly PMOS) twin-well CMOS with recessed field oxide, 100 Å gate oxide, LDD implants, nitride spacers, S/D anneal, ILD, and first metal. Targets (p. 6): $V_{DD} = 3.3\,\text{V}$, $V_t = \pm 0.75\,\text{V}$, $t_{\text{ox}} = 100\,\text{Å}$.
- **Devices in `layout/devices.json`:** `nmos`, `pmos` ($L = 0.50\,\mu\text{m}$), `nmos_l040`, `pmos_l040` ($0.40\,\mu\text{m}$), `nmos_l035`, `pmos_l035` ($0.35\,\mu\text{m}$).
- **Reference data (`reference/rit_advcmos2014.json`):** Digitized RIT Athena doping profiles and Atlas $I_D$–$V_G$ curves (pp. 47–49, labeled as RIT simulation; the fabricated wafers did not yield working devices).

## How to run in Open TCAD Workbench

1. Launch **Open TCAD Workbench** (`tcad-workbench` or from your desktop application menu).
2. Choose **Examples → RIT Advanced CMOS 2014**: `process.in` opens with the layout's default devices selected.
3. Click **Devices** to inspect the GDS cells (`layout/rit_advcmos2014.gds`) and cut lines.
4. Click **Run** to execute the SUPREM-IV process flow and Genius electrical tests (IALM mobility, per-device dual-poly gate work functions, ID–VGS and ID–VDS).
5. Open **Report → Build project report (all devices)** to build the self-contained HTML report with overlaid Athena/Atlas reference comparisons.

## Key assumptions

- **PMOS $V_t$ implant:** Uses p. 53 / p. 48 (P $3.5\times 10^{12}\,\text{cm}^{-2}$ at 60 keV) appropriate for p+ poly PMOS.
- **$\text{N}_2\text{O}$ gate anneal:** Modeled in $\text{N}_2$ with final $\text{O}_2$ soak calibrated to the 100 Å gate-oxide target.
- **$\text{TiSi}_2$ salicide:** Omitted in this deck (contact cuts land directly on polysilicon and S/D silicon).

## Files

- `process.in` — single hand-maintained mask deck with `#|` report annotations.
- `resist_top.dat` — planar photoresist top-surface profile used during planarized patterning steps.
- `genius/*.inp` — the Genius input of each device (GDS-label contacts, device models, electrical tests); a device runs `genius/<device>.inp` or the file its `layout/devices.json` entry names.
- `layout/rit_advcmos2014.gds`, `layout/devices.json`, `layout/make_layout.py` — GDS layout and device cut definitions.
- `reference/rit_advcmos2014.json`, `reference/digitize_raster.json` — digitized Athena/Atlas reference data labeled by provenance.
