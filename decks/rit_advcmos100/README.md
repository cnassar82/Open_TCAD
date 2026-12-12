# RIT 100 nm Advanced CMOS

Single mask-driven process deck for the 100 nm NMOS and PMOS of RIT's Athena/Atlas simulation study (L. Fuller, C. Amareshbabu, S. Parikh, RIT 2014; `process_flows/RIT/100nm-cmos/RIT_100nm_AdvCmosProcessSimulation.pdf`). The furnace steps the slides name by recipe run as RIT's Bruce furnace recipes (`process_flows/RIT/other/Bruce_Furnace.pdf`) do in the Advanced CMOS 2014 flow.

- **Technology:** retrograde wells, 3 nm gate dielectric, 200 nm poly with a 125 nm mask length (100 nm after the poly re-oxidation), As/BF2 extensions, 150 nm nitride spacers, P/BF2 source/drain, a spike anneal, titanium salicide, TEOS and aluminum. There is no field oxide: the slides simulate each transistor alone.
- **Devices in `layout/devices.json`:** `nmos`, `pmos` (125 nm drawn poly) and the long-channel `nmos_l1`, `pmos_l1` (1 µm). The defaults are `nmos` and `pmos`.
- **Reference data (`reference/rit_advcmos100.json`):** the slides' Athena net-doping cuts and Atlas curves (ID–VG, the DIBL pair, the output families), digitized from the slide images, and their VT, DIBL, subthreshold slope, drive current and junction depths. All of it is RIT simulation, not measurement.

## How to run in Open TCAD Workbench

1. Choose **Examples → RIT 100 nm Advanced CMOS**: `process.in` opens with `nmos` and `pmos` selected.
2. Click **Run** (`F5`): each device runs the SUPREM-IV process and the Genius tests of `genius/<nmos|pmos>.inp`.
3. Open **Report → Build project report (all devices)** for the HTML report.

## Key assumptions

- **Drain biases of the reference curves:** not stated on the slides; taken as |VD| = 0.1 V (VT and low-VD DIBL curves) and 1.5 V (high-VD DIBL curves).
- **Gate dielectric:** 3 nm of deposited oxide (the slides' Athena model deposits oxynitride).
- **Re-oxidation:** recipe 252 with a 15 min dry soak at 1000 °C, which grows the slides' 250 Å on silicon.
- **Implants:** dual Pearson at 7° tilt and 30° rotation; the slides used Monte Carlo.

## Files

- `process.in` — the mask deck with `#|` report annotations.
- `genius/nmos.inp`, `genius/pmos.inp` — Genius input.
- `layout/rit_advcmos100.gds`, `layout/devices.json`, `layout/make_layout.py` — layout and device cuts.
- `reference/rit_advcmos100.json`, `reference/digitize_raster.json` — reference data and the digitizer spec that extracts it.
