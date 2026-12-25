# RIT 100 nm Advanced CMOS

One mask-driven process deck for the NMOS and PMOS of C. K. Amareshbabu, *Modeling, Simulation and Fabrication of 100 nm ($L_{\text{eff}}$) High Performance CMOS Devices* (RIT MS thesis, 2014; `process_flows/RIT/100nm-cmos/Modeling Simulation and Fabrication of 100 nm (Leff) High Perfor.pdf`).

**This example reproduces a simulation, not a measured wafer.** The thesis simulated the process with Athena and the transistors with Atlas; its fabricated wafers leaked too much through the gate to give transistor data. SUPREM-IV and Genius are therefore set to the models and default parameters of Athena and Atlas. These are not the calibrated settings of the other examples, so do not use this deck to predict a real wafer.

- **Technology:** 430 Å pad oxide, retrograde wells (p-well B 7e13 / 1e14, n-well P 2e13 / 7e13), 3 nm deposited oxynitride gate dielectric, 250 nm poly gate (125 nm drawn), 250 Å deposited re-oxidation oxide with 15 min at 1000 °C, As/BF₂ extensions, 250 nm nitride spacers, P/BF₂ source/drain, 1050 °C spike anneal, titanium salicide, 300 nm TEOS and 300 nm aluminum.
- **Devices in `layout/devices.json`:** `nmos`, `pmos` (125 nm drawn poly, the defaults) and the long-channel `nmos_l1`, `pmos_l1` (1 µm).
- **Reference data (`reference/rit_advcmos100.json`):** the items named `thesis_…` are the ones used here, at 1.2 V. The others come from RIT's slides of the same process (`RIT_100nm_AdvCmosProcessSimulation.pdf`: 1.5 V, other well doses, other thresholds) and are kept for information.

## Results against the thesis

Everything here is a comparison of two simulations: SUPREM-IV and Genius against Athena and Atlas, with the same process and the same model parameters. Nothing was adjusted to the thresholds or currents.

| At 1.2 V | NMOS, thesis | NMOS, here | PMOS, thesis | PMOS, here |
|---|---|---|---|---|
| Threshold (V) | 0.492 (text: 0.479) | 0.513 | −0.586 (text: −0.58) | −0.613 |
| Current at 0.1 V on the drain (µA/µm) | 77 | 59 | 17.5 | 19.9 |
| Drive current (µA/µm) | 299 | 216 | 62 | 63 |
| Subthreshold swing (mV/dec) | 80 | 79 | 80 | 81 |
| DIBL (mV/V) | 2.9 | 3.1 | 4.1 | 3.7 |
| Extension junction (nm) | 40 | 36 | 50 | 52 |
| Source/drain junction (nm) | 102 | 73 | 85 | 86 |

The thesis values are read from its curves. Its Table 2 gives swings of 108 and 96 mV/dec, which its own curves do not show.

- **PMOS: matches.** Doping and junctions agree and the drive current is within 2 %. The threshold is 27 mV larger, and the current at 0.1 V on the drain 14 % higher.
- **NMOS: 28 % less drive current.** More than half of this is the mesh of the thesis. Its NMOS deck has 10 nm steps at the silicon surface (its PMOS deck 1 nm), and the depletion layer is only about 16 nm deep. The same transistor solved on that mesh gives 268 µA/µm and a 55 mV smaller threshold. The finer mesh used here is the better answer, so the thesis' 299 µA/µm is not a target.
- **NMOS source/drain: too shallow,** 73 nm against 102 nm. The cause is not known.
- **NMOS channel doping: 4.9e18 at the surface, thesis 3.8e18 cm⁻³.** The thesis used a Monte Carlo implant with channelling, this deck implant tables. That may be the reason; it was not tested.

## How to run in Open TCAD Wafer Fab

1. Choose **Examples → RIT 100 nm Advanced CMOS**: `process.in` opens with `nmos` and `pmos` selected.
2. Click **▶ Run wafers**: each device runs the SUPREM-IV process and the Genius tests of `genius/<nmos|pmos>.inp`.
3. Click **📄 Report** for the HTML report (pre-built copy at `docs/examples/rit_advcmos100.html`).

## Model notes

- **Process, Athena's models:** `method full.cpl` with Athena's default coefficients (Athena User's Manual, Appendix B). SUPREM-IV's activation kinetics, polysilicon activation limits and interstitial traps are switched off, because Athena does not use them by default. There is no implant damage on the wells' retrograde implants, the extensions and the source/drain, as in the thesis appendix, so there is no transient enhanced diffusion.
- **One number is read from the thesis results:** the boron solubility at 700 °C (1.4e19 cm⁻³), from the flat tops of its p⁺ profiles. The manual's table starts at 800 °C.
- **Implant beam:** the thesis simulates half a transistor with one tilted beam and mirrors it, so on both sides the beam points at the gate. The layout has the select windows cut at the gate centre (`NSEL_S`, `NSEL_D`, `PSEL_S`, `PSEL_D`), and the deck implants each half from its own side. These are a simulation aid, not masks of the process.
- **Re-oxidation anneal:** the thesis' PMOS deck ramps from and to 800 °C, its NMOS deck does not. The re-oxidation step has two splits, `no_ramps` and `ramps`, and the saved design (`process.fab.json`) prunes the other one, so each device runs its own thesis version. To try the other combination, put the pruned wafers back in the **DOE** panel.
- **Device, Atlas' models** (`models cvt srh`): Lombardi CVT mobility, Boltzmann statistics, SRH only, no band-gap narrowing, $Q_f = 3\times 10^{11}\text{ cm}^{-2}$, gates at 4.17 and 5.25 eV, and Atlas' silicon (1.08 eV, permittivity 11.8) and oxynitride (permittivity 7.5). The `PMI` cards in `genius/*.inp` set these; they replace the exporter's 6.5 for oxynitride.

## Files

- `process.in` — the mask deck with `#|` report annotations.
- `process.fab.json` — the saved design: devices and the re-oxidation split of each.
- `genius/nmos.inp`, `genius/pmos.inp` — Genius input.
- `layout/rit_advcmos100.gds`, `layout/devices.json`, `layout/make_layout.py` — layout and device cuts.
- `reference/rit_advcmos100.json`, `reference/digitize_raster.json` — reference data and the digitizer spec that extracts it.
