# RIT SiOG — Silicon-on-Glass TFTs

Single mask-driven process deck for the silicon-on-glass thin-film transistors of C. J. Nassar's Ph.D. dissertation (Rochester Institute of Technology, 2011), with the steps it leaves out taken from R. D. Rettmann's M.S. thesis (RIT, 2011, Lot 28 traveler).

- **Technology:** 200 nm p-type (100) silicon film bonded to glass; no step above 600 °C. 50 nm LPCVD gate oxide, sputtered molybdenum gate, P 4e15 (NFET) and F 3e15 + B 4e15 (PFET) source/drain implants activated at 600 °C by solid-phase epitaxial regrowth, LPCVD ILD, aluminum, 425 °C sinter.
- **Devices in `layout/devices.json`:** `nfet_l4` … `nfet_l24` (inversion mode) and `pfet_l4` … `pfet_l24` (accumulation mode), W = 24 µm; defaults `nfet_l12` and `pfet_l12` (L = 12 µm is the measured PFET length in the dissertation; keeping two defaults keeps run times fast).
- **Reference data (`reference/rit_siog_tft.json`):** the measured W/L = 24/12 µm accumulation-mode PFET (Figs. 4.13, 4.14), vector-extracted from the dissertation's figures, and its compact-model fit values.

## How to run

1. Launch **Open TCAD Wafer Fab** (`tcad-fab`) and choose **Examples → RIT SiOG**. `process.in` opens with `nfet_l12` and `pfet_l12` selected.
2. Click **▶ Run wafers**: each device runs SUPREM-IV and the Genius tests in `genius/nfet.inp` or `genius/pfet.inp`.
3. Click **📄 Report** for the self-contained HTML report.

## Key assumptions

- **Interface traps:** $D_{it} = 10^{12}\,\text{cm}^{-2}\,\text{eV}^{-1}$ on every silicon/oxide interface — fitted to the PFET subthreshold slope at $V_D = -0.1\,\text{V}$.
- **Interface charge that scatters the carriers:** `nint` = $2 \times 10^{12}\,\text{cm}^{-2}$, fitted to the PFET current on the same curve, with full scattering in the accumulation layer (`ACC.COUL` = `ACC.SR` = 1). The other curves are not fitted: the PFET is 6–15 % too high at $V_D = -5\,\text{V}$ and turns on 75–100 mV too late.
- **NFET:** the same two values. It has no measured curve, so it is not checked against data.
- **Mo work function:** 4.6 eV, a typical sputtered-Mo value, not fitted.
- **Glass thickness:** Modeled as 10 µm of oxide with a zero-field bottom to keep the mesh small and fast. Fringing-field barrier lowering (dissertation Ch. 5, modeled there with 40 µm of glass) needs glass several times thicker than $L$, so DIBL/FFIBL is understated at $V_D = -5\,\text{V}$.

## Files

- `process.in` — the mask deck with `#|` report annotations.
- `genius/nfet.inp`, `genius/pfet.inp` — Genius input (GDS-label contacts, device models, electrical tests).
- `layout/rit_siog_tft.gds`, `layout/devices.json`, `layout/make_layout.py` — layout (a redraw of the test-chip transistors) and device cuts.
- `reference/rit_siog_tft.json` — measured reference data labeled by provenance.
