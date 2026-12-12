# RIT SiOG — Silicon-on-Glass TFTs

Single mask-driven process deck for the silicon-on-glass thin-film transistors of C. J. Nassar's Ph.D. dissertation (Rochester Institute of Technology, 2011), with the steps it leaves out taken from R. D. Rettmann's M.S. thesis (RIT, 2011, Lot 28 traveler).

- **Technology:** 200 nm p-type (100) silicon film bonded to glass; no step above 600 °C. 50 nm LPCVD gate oxide, sputtered molybdenum gate, P 4e15 (NFET) and F 3e15 + B 4e15 (PFET) source/drain implants activated at 600 °C by solid-phase epitaxial regrowth, LPCVD ILD, aluminum, 425 °C sinter.
- **Devices in `layout/devices.json`:** `nfet_l4` … `nfet_l24` (inversion mode) and `pfet_l4` … `pfet_l24` (accumulation mode), W = 24 µm; defaults `nfet_l12`, `pfet_l12`.
- **Reference data (`reference/rit_siog_tft.json`):** the measured W/L = 24/12 µm accumulation-mode PFET (Figs. 4.13, 4.14), vector-extracted from the dissertation's figures, and its compact-model fit values.

## How to run in Open TCAD Workbench

1. Choose **Examples → RIT SiOG**: `process.in` opens with `nfet_l12` and `pfet_l12` selected.
2. Click **Run** (`F5`): each device runs the SUPREM-IV process and the Genius tests of `genius/<nfet|pfet>.inp`.
3. Open **Report → Build project report (all devices)** for the HTML report (shipped: `docs/examples/rit_siog_tft.html`).

## Key assumptions

- **Interface traps:** Dit = 1e12 cm⁻² eV⁻¹ on every silicon/oxide interface, the one fitted value (PFET subthreshold slope at VD = −0.1 V).
- **Mo work function:** 4.6 eV, a typical sputtered-Mo value, not fitted.
- **Glass:** 10 µm of oxide with a zero-field bottom; the fringing-field barrier lowering of the dissertation's Ch. 5 needs glass of the order of L, so it is understated at VD = −5 V.

## Files

- `process.in` — the mask deck with `#|` report annotations.
- `genius/nfet.inp`, `genius/pfet.inp` — Genius input (GDS-label contacts, device models, electrical tests).
- `layout/rit_siog_tft.gds`, `layout/devices.json`, `layout/make_layout.py` — layout (a redraw of the test-chip transistors) and device cuts.
- `reference/rit_siog_tft.json` — measured reference data labeled by provenance.
