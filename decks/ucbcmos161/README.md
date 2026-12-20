# UCB CMOS 161 — 0.4–2.0 µm Measured CMOS Benchmark Flow

Single mask-driven process deck based on `process_flows/UCB/cmos161/baselinerptIV.pdf` (A. Horvath, S. Parsa, H.-Y. Wong, *0.35 µm CMOS process on six-inch wafers, Baseline Report IV*, UC Berkeley UCB/ERL M05/15, 2005; Appendix B run sheet and Appendix C mask set).

- **Technology:** Dual-well LOCOS CMOS calibrated against measured SRP doping profiles, quasi-static gate C–V, sheet resistances, and transistor $I_D$–$V_G$ / $I_D$–$V_D$ / $V_t(L)$ data (Table 8 and Figs. 6–18).
- **Devices in `layout/devices.json`:** all four Wafer Fab dimensions from the same `process.in` — **1D** columns (`nmos_cap` gate capacitor, `nmos_sd`, `pmos_sd`), **2D** transistors (`nmos_l04`/`l1`/`l2`, `pmos_l04`/`l1`/`l2`, plus `nmos_l2_zy`/`nmos_l2_sd_zy` width cuts), **2.5D** extruded 2D into 3D (`nmos_l2_25d`, off by default), and **3D** `process3d` window (`nmos_l2_3d`, off by default).
- **Calibration:** Uses `calibrated_2026.mod`, polysilicon activation limits (`act.poly`), phosphorus interface trapping (`trap.max`), activation kinetics, IALM mobility, and van Dort quantum-mechanical threshold correction.

## How to run in Open TCAD Workbench

1. Launch **Open TCAD Workbench** (`tcad-workbench` or from your desktop application menu).
2. Choose **Examples → UCB CMOS 161**: `process.in` opens with the layout's default devices selected.
3. Click **Devices** to inspect the transistor, capacitor, and S/D monitor cuts in `layout/ucbcmos161.gds`.
4. Click **Run** to execute the SUPREM-IV process simulations and Genius electrical suites (including quasi-static C–V, multi-$V_{BS}$ body effect, $V_t(L)$ roll-off, and sheet-resistance recipes).
5. Open **Report → Build project report (all devices)** to generate the self-contained HTML report overlaying measured SRP, C–V, $I$–$V$, and Table 8 benchmarks.

## Files

- `process.in` — single hand-maintained mask deck with `#|` report annotations.
- `genius/*.inp` — the Genius input of each device (GDS-label contacts, device models, electrical tests); a device runs `genius/<device>.inp` or the file its `layout/devices.json` entry names.
- `layout/ucbcmos161.gds`, `layout/devices.json`, `layout/make_layout.py` — GDS layout and device cut definitions.
- `layout/ucbcmos161.lyp` — KLayout layer properties (layer names, colours, stipples): `klayout -l ucbcmos161.lyp ucbcmos161.gds` in `layout/`, or **File → Load Layer Properties**. The top cell `UCBCMOS161` shows every device; the transistors are drawn as built (W = 2.5 µm, UCB's 1.2 µm contacts, gate pad), though the simulation uses only the cut along y = 0.
- `reference/ucbcmos161.json` — measured SRP, C–V, $I$–$V$, $V_t(L)$, and Table 8 reference data labeled by provenance.
