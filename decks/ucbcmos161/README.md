# UCB CMOS 161 — 0.4–2.0 µm Measured CMOS Benchmark Flow

Single mask-driven process deck based on UC Berkeley Baseline Report IV (*0.35 µm CMOS process on six-inch wafers*, A. Horvath, S. Parsa, H.-Y. Wong, UCB/ERL M05/15, 2005; Appendix B run sheet and Appendix C mask set).

- **Technology:** Dual-well LOCOS CMOS calibrated against measured SRP doping profiles, quasi-static gate C–V, sheet resistances, and transistor $I_D$–$V_G$ / $I_D$–$V_D$ / $V_t(L)$ data (Table 8 and Figs. 6–18).
- **Devices in `layout/devices.json`:** Demonstrates all four simulation dimensions from the same `process.in` — **1D** columns (`nmos_cap` gate capacitor, `nmos_sd`, `pmos_sd`), **2D** transistors (`nmos_l04`/`l1`/`l2`, `pmos_l04`/`l1`/`l2`), plus optional **2.5D** (`nmos_l2_25d` and its helper width cuts `nmos_l2_zy`/`nmos_l2_sd_zy`, off by default) and **3D** (`nmos_l2_3d`, off by default because a full 3D window takes hours).
- **Calibration:** Recalibrated on 2026-12-25 against UCB's own SPICE card (Appendix F), for both transistor types and including subthreshold. Results, reasons and what is still off: `suprem4/doc/ucb161_key_findings_20261225.md`. The gates print 0.43 µm for a drawn 0.40 µm and the spacers are 232 nm wide. Uses SUPREM-IV's default OED and boron-segregation values (written out in the deck), transient enhanced diffusion, polysilicon activation limits (`act.poly`), phosphorus interface trapping (`trap.max`), activation kinetics, IALM mobility, and van Dort quantum-mechanical threshold correction.

## How to run

1. Launch **Open TCAD Wafer Fab** (`tcad-fab`).
2. Choose **Examples → UCB CMOS 161**: `process.in` opens with the layout's default 1D and 2D devices selected.
3. Click **Devices…** to inspect the transistor, capacitor, and S/D monitor definitions in `layout/ucbcmos161.gds` (or enable the optional 2.5D/3D devices).
4. Set **Workers** for your CPU cores and click **▶ Run wafers** to run SUPREM-IV and Genius (including quasi-static C–V, multi-$V_{BS}$ body effect, $V_t(L)$ roll-off, and sheet-resistance checks).
5. Click **📄 Report** to generate the self-contained HTML report overlaying measured SRP, C–V, $I$–$V$, and Table 8 benchmarks.

## Files

- `process.in` — single hand-maintained mask deck with `#|` report annotations.
- `genius/*.inp` — the Genius input of each device (GDS-label contacts, device models, electrical tests); a device runs `genius/<device>.inp` or the file its `layout/devices.json` entry names.
- `layout/ucbcmos161.gds`, `layout/devices.json`, `layout/make_layout.py` — GDS layout and device cut definitions.
- `layout/ucbcmos161.lyp` — KLayout layer properties (layer names, colours, stipples): `klayout -l ucbcmos161.lyp ucbcmos161.gds` in `layout/`, or **File → Load Layer Properties**. The top cell `UCBCMOS161` shows every device drawn as built (W = 2.5 µm, UCB's 1.2 µm contacts, gate pad); the default 2D transistors cut along $y = 0$, while the optional 2.5D/3D devices also use width cuts or a full 3D window.
- `reference/ucbcmos161.json` — measured SRP, C–V, $I$–$V$, $V_t(L)$, and Table 8 reference data labeled by provenance.
