# UCB CMOS161 1D / 2D / 2.5D / 3D — 2 µm × 2 µm NMOS (Poly over LOCOS)

One process deck (`process.in`, identical process flow to `ucbcmos161` with finer `ACTIVE`-edge meshing) and one GDS cell (`NMOS_2X2`) demonstrating all four simulation dimensions in **Open TCAD Wafer Fab** (`tcad-fab`):

- **1D (`nmos_2x2_1d`, `nmos_2x2_sd_1d`):** Vertical 1D columns at a single `(x, y)` point of `NMOS_2X2` (mid-channel MOS C–V with `genius/nmos_2x2_1d.inp`, and S/D diffusion monitor — off by default).
- **2D (`nmos_2x2_xy`, `nmos_2x2_zy`, `nmos_2x2_sd_zy`):** Cross-section cuts along the channel (`xy`) and across the width (`zy` at mid-channel, `sd_zy` through S/D — capturing the LOCOS bird's beak, `PFIELD` channel stop, and poly over field oxide).
- **2.5D (`nmos_2x2_25d`, experimental, off by default):** Extrudes the 2D channel cut (`nmos_2x2_xy`) across the transistor width and shapes it with the orthogonal gate (`nmos_2x2_zy`) and S/D (`nmos_2x2_sd_zy`) width cuts. Crops the outer field-oxide margins (`crop_x: [1.5, 8.65]`) so the 3D prism mesh focuses on the active and contact regions.
- **3D (`nmos_2x2_3d`, experimental, off by default):** Full 3D process and device simulation via `process3d` on a 3D window of `NMOS_2X2`.

## Running in Wafer Fab (`tcad-fab`)

1. Open **Examples → UCB CMOS 161 3D**. By default, `nmos_2x2_1d`, `nmos_2x2_xy`, and `nmos_2x2_zy` are enabled so a first run completes quickly.
2. **To run 2.5D:** Enable `nmos_2x2_25d` under **Devices** in the DOE panel and click **▶ Run wafers**. Wafer Fab runs the three 2D cuts in SUPREM-IV, fuses them in the **⊕ 2.5D assembly** row, and runs `genius/nmos_2x2_25d.inp` on the joined 3D prism mesh. Use **2.5D mesh…** in the **Electrical** view to adjust Z-plane spacing, crop, or cut X ranges.
3. **To run full 3D:** Enable `nmos_2x2_3d` under **Devices** and click **▶ Run wafers**. It uses a hybrid prism/tetrahedral 3D mesh (`mesh3d: {"elements": "hybrid"}` in `layout/devices.json`) to keep the thin gate oxide conformal. Because of the fine `ACTIVE` edge halo (`halo=0.35 halo.spac=0.035`), a full 3D process run takes ~3.5 hours and the 3D $I_D$–$V_G$ sweep takes another 1–2 hours at a few GB of RAM (a run from before the recalibration of 2026-12-23 gave $V_{T,\text{lin}} = 0.744\,\text{V}$; UCB measured $0.671\,\text{V}$ on a transistor of the same length, 2.5 µm wide. The 3D window has not been rerun since). Use **3D mesh…** in the **Electrical** view to crop the window or coarsen the mesh for faster tests.

## Results (2026-12-24)

These results are from before 2026-12-25, when the deck took over the new process settings of `ucbcmos161` (segregation, printed gate length, spacer width, implants) and `nint=3e11`. They have not been repeated since.

- **2D along the channel:** $V_{T,\text{lin}} = 0.688\,\text{V}$ against 0.671 V measured (Fig. 18a, 2.5 µm wide). Not an independent check: the long-channel threshold was part of the fit of `ucbcmos161`.
- **1D C–V:** turns on 0.20 V early at 2 fF/µm² and is 12 % too high in inversion.
- **Field oxide:** 0.65 µm, where UCB measured 0.52 µm and its own TSUPREM4 gave 0.60 µm.
- **2.5D (one transfer curve, 3 h on 4 cores):** 3.90 µA/µm at a 3.3 V gate and 50 mV drain, where the 2D cut carries 5.3: the bird's beaks take part of the width. **Its threshold and leakage are not usable:** $V_{T,\text{lin}}$ is 0.51 V (2D: 0.67 V) and 73 pA/µm flow at 0 V gate (2D: 0.02). The joined mesh has one layer from Z = 0.498 to 0.574 µm; it keeps the 8 nm gate oxide over silicon that already has the lighter doping of the bird's beak, where the width cut's oxide grows from 9 to about 50 nm. That strip turns on early.

## Notes on the Genius files

- **`nmos_2x2_25d.inp`** enables `poly_depletion=on` because the 2.5D joined mesh places the gate contact on the doped polysilicon region.
- **`nmos_2x2_3d.inp`** omits `poly_depletion=on` (treating the gate as a metallic boundary with `WorkFunction=4.17`) to keep the 3D device mesh and solver degree-of-freedom count manageable.
- See the [Wafer Fab manual](../../docs/wafer-fab.md) for details on 2.5D extrusion and 3D `process3d` workflows.
