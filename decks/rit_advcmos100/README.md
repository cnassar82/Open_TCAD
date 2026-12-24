# RIT 100 nm Advanced CMOS

Single mask-driven process deck for the 100 nm effective-channel-length NMOS and PMOS of RIT's Athena/Atlas simulation study: C. K. Amareshbabu, *Modeling, Simulation and Fabrication of 100 nm ($L_{\text{eff}}$) High Performance CMOS Devices* (RIT MS Thesis, 2014; `process_flows/RIT/100nm-cmos/Modeling Simulation and Fabrication of 100 nm (Leff) High Perfor.pdf`) and the companion slide deck (`RIT_100nm_AdvCmosProcessSimulation.pdf`).

- **Technology:** 430 Å pad oxide, retrograde wells (P-well B 7e13 / 1e14, N-well P 2e13 / 7e13), 3 nm deposited oxynitride (`OxNi`, $\epsilon_r = 6.5$ in Genius) gate dielectric + 900 °C N₂ anneal, 250 nm poly gate (125 nm drawn mask length), 250 Å deposited re-oxidation oxide + 15 min 1000 °C N₂ anneal, 4-quadrant symmetric (`mult.rot=4`) As/BF₂ extensions, 250 nm nitride spacers, P/BF₂ source/drain, 1050 °C spike anneal, titanium salicide, 300 nm TEOS, and 300 nm aluminum.
- **Devices in `layout/devices.json`:** `nmos`, `pmos` (125 nm drawn poly) and the long-channel `nmos_l1`, `pmos_l1` (1 µm). The defaults are `nmos` and `pmos`.
- **Reference data (`reference/rit_advcmos100.json`):** RIT's Athena net-doping cuts (well drive-in, retrograde well) and Atlas electrical metrics. All reference data are RIT TCAD simulations (fabricated wafers suffered excessive gate leakage through the 3 nm dielectric).

## Results against RIT's Atlas simulation

The extensions and the source/drain have transient enhanced diffusion with the values fitted on UCB CMOS161; nothing was adjusted for this process.

- **NMOS current matches:** 316 µA/µm at 1.2 V on gate and drain, where the slides give 324 (the thesis: 300). The channel is 88 nm long under the 125 nm gate (thesis: 90 nm).
- **PMOS current is too low:** 45 µA/µm, where the slides give 55 and the thesis 63. The slides use a 2.5 times higher n-well dose than the thesis deck followed here.
- **Thresholds are too small:** 0.520 against 0.567 V (NMOS), −0.569 against −0.67 V (PMOS); the thesis quotes 0.479 and −0.58 V.
- **Junctions are too deep:** 182 and 115 nm after the anneal, against 100 and 80 nm.
- Subthreshold swing is 81 / 82 mV/dec against 103 / 96, DIBL 5 / 2 mV/V against 10 / 12.
- On lateral grids 6 % finer and coarser the thresholds stay within 2 mV and the currents within 1 % (NMOS) and 3 % (PMOS).

## How to run in Open TCAD Wafer Fab

1. Choose **Examples → RIT 100 nm Advanced CMOS**: `process.in` opens with `nmos` and `pmos` selected.
2. Click **▶ Run wafers**: each device runs the SUPREM-IV process and the Genius tests of `genius/<nmos|pmos>.inp`.
3. Click **📄 Report** for the HTML report (pre-built copy at `docs/examples/rit_advcmos100.html`).

## Model notes

- **Gate dielectric (`OxNi`):** SUPREM-IV deposits 30 Å of `oxynitride` (`OxNi`, `mat_id = 5`); the Genius exporter automatically assigns relative permittivity $\epsilon_r = 6.5$ to `OxNi` regions while keeping SiO₂ films at $\epsilon_r = 3.9$.
- **Symmetric self-aligned implants:** Extensions and source/drain use `dualpearson angle=7 rotation=30 mult.rot=4` so the 250 nm poly gate does not shadow the source side, matching Athena's mirrored half-cell.
- **Electrical setup:** Genius `IALM` mobility, $Q_f = 3\times 10^{11}\text{ cm}^{-2}$ (classical DDML1, $V_{DD} = 1.2\text{ V}$), matching the thesis Atlas setup.

## Files

- `process.in` — the mask deck with `#|` report annotations.
- `genius/nmos.inp`, `genius/pmos.inp` — Genius input.
- `layout/rit_advcmos100.gds`, `layout/devices.json`, `layout/make_layout.py` — layout and device cuts.
- `reference/rit_advcmos100.json`, `reference/digitize_raster.json` — reference data and the digitizer spec that extracts it.
