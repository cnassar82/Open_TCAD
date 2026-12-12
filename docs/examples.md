# Example Flows

Open TCAD ships with **seven mask-driven technology projects** under `decks/`, listed in `decks/examples.json` (other folders of `decks/` are working decks and do not ship). Each project contains a single hand-maintained `process.in` (SUPREM-IV), one Genius input file per device in `genius/` (see [Device Genius files](workbench.md#device-genius-files)), a GDS layout (`layout/`), and provenance-labeled reference data (`reference/<flow>.json`).

All of them run entirely inside **Open TCAD Workbench**:

1. Launch **Open TCAD Workbench**.
2. Choose **Examples** and select a flow. Its `process.in` opens with the layout's default devices selected.
3. Click **Devices** to inspect the GDS cells and 2D cross-section cuts, or to choose other devices.
4. Click **Run deck** (`F5`). Each device runs the SUPREM-IV process, then the Genius tests of its file in `genius/`.
5. Open **Report → Build project report (all devices)** to regenerate the self-contained HTML engineering report.

Each report follows the same outline: the purpose and source of the flow, the process-flow table and the models used, then **one section per process step**: what the process document specifies for it (recipe, dose and energy, film thickness, with its page) next to the simulated cross-section of the devices after that step, and finally the electrical results and a scorecard against the reference data. The text lives in the deck as `#|` notes beside the cards, so editing the deck and rebuilding the report keeps the two in step.

The process of a project's devices runs one device after another; each device's Genius tests start as soon as its process finishes. A full example takes from about half an hour (PMOS150) to several hours (UCB CMOS161, with nine devices) on a desktop; choose fewer devices in **Devices** for a quick look.

To change an electrical test, open the device's file (for example `genius/nmos.inp`), edit it, and click **Run deck**: only the Genius tests run, from the latest process structure that still matches `process.in`.

---

## 1. RIT PMOS150 (Metal-Gate PMOS)

- **Deck:** `decks/rit_pmos150/process.in`; **Genius files:** `genius/pmos.inp` (all three devices)
- **Source:** `process_flows/RIT/metal-gate-pmos/PMOS150.pdf` and `SHORT_CAD_PMOS150.pdf` (Prof. Lynn Fuller, RIT)
- **Devices:** `pmos_l20` (measured 200 × 20 µm transistor), `pmos_l10` (10 µm), `pmos_l40` (40 µm)
- **Highlights:** Four-mask metal-gate PMOS flow using native continuous furnace ramps (recipes 406, 341, 270), aluminum gate work function, and digitized **measured** $I_D$–$V_D$ / $I_D$–$V_G$ curves (p. 76), Nanospec oxide thicknesses, four-point-probe $R_s$, and RIT Athena S/D doping profile (p. 56).
- **Shipped HTML Report:** [RIT PMOS150 Report](examples/rit_pmos150.html)

## 2. RIT Sub-CMOS 2014 (1.0 µm Twin-Well LOCOS CMOS)

- **Deck:** `decks/rit_subcmos2014/process.in`; **Genius files:** `genius/nmos.inp`, `genius/pmos.inp` (both lengths)
- **Source:** `process_flows/RIT/subu-cmos/SubCmos2014_0p5um.pdf` (Prof. Lynn Fuller, RIT; $\lambda = 0.5\,\mu\text{m}$, $L_{\min} = 1.0\,\mu\text{m}$)
- **Devices:** `nmos`, `pmos` ($L = 1.0\,\mu\text{m}$), `nmos_l2`, `pmos_l2` ($L = 2.0\,\mu\text{m}$)
- **Highlights:** Self-aligned twin-well CMOS with LOCOS field oxidation (`oxide stress.dep=false`), channel-stop implant, n+ polysilicon gate for both NMOS and PMOS, LDD, oxide spacers, S/D anneal, and first aluminum. Compared against RIT process targets (p. 11: $V_t = \pm 0.75\,\text{V}$, $t_{\text{ox}} = 150\,\text{Å}$) and RIT hand calculations (pp. 52, 74, 89).
- **Shipped HTML Report:** [RIT Sub-CMOS 2014 Report](examples/rit_subcmos2014.html)

## 3. RIT Advanced CMOS 2014 (0.50 µm Dual-Poly CMOS)

- **Deck:** `decks/rit_advcmos2014/process.in`; **Genius files:** `genius/nmos.inp`, `genius/pmos.inp` (p+ poly gate, all lengths)
- **Source:** `process_flows/RIT/advanced-cmos/AdvCmos2014_0p25um.pdf` (Prof. Lynn Fuller, RIT; $\lambda = 0.25\,\mu\text{m}$, $L_{\text{poly}} = 0.50\,\mu\text{m}$)
- **Devices:** `nmos`, `pmos` ($L = 0.50\,\mu\text{m}$), `nmos_l040`, `pmos_l040` ($0.40\,\mu\text{m}$), `nmos_l035`, `pmos_l035` ($0.35\,\mu\text{m}$)
- **Highlights:** Dual-poly (n+ poly NMOS `4.17 eV`, p+ poly PMOS `5.29 eV`) twin-well CMOS with recessed field oxide, 100 Å gate oxide, LDD, nitride spacers, planarized resist patterning (`resist_top.dat`), and digitized RIT Athena/Atlas reference profiles and $I_D$–$V_G$ curves (pp. 47–49).
- **Shipped HTML Report:** [RIT Advanced CMOS 2014 Report](examples/rit_advcmos2014.html)

## 4. UCB CMOS 161 (0.35 µm Measured CMOS Benchmark)

- **Deck:** `decks/ucbcmos161/process.in`; **Genius files:** `genius/<device>.inp` for each transistor (contact resistance, 2φF and VT criterion differ) and `genius/nmos_cap.inp` (C–V); the `*_sd` monitors are process-only
- **Source:** `process_flows/UCB/baselinerptIV.pdf` (UCB/ERL M05/15, Appendix B run sheet & Appendix C masks)
- **Devices:** NMOS and PMOS transistors at $L = 0.4, 1.0, 2.0\,\mu\text{m}$, the MOS gate capacitor (`nmos_cap`), and S/D monitor columns (`nmos_sd`, `pmos_sd`)
- **Highlights:** Primary physical calibration benchmark comparing Open TCAD against **measured** SRP doping profiles, quasi-static gate $C$–$V$, sheet resistances, multi-$V_{BS}$ $I_D$–$V_G$, $I_D$–$V_D$, $V_t(L)$ roll-off, and Table 8 parameters — alongside UCB's own TSUPREM-4 and MEDICI reference curves.
- **Shipped HTML Report:** [UCB CMOS 161 Report](examples/ucbcmos161.html)

## 5. RIT SiOG (Silicon-on-Glass TFTs)

- **Deck:** `decks/rit_siog_tft/process.in`; **Genius files:** `genius/nfet.inp`, `genius/pfet.inp`
- **Source:** C. J. Nassar, *Compact modeling of thin-film silicon transistors fabricated on glass*, Ph.D. dissertation, RIT (2011); steps it leaves out from R. D. Rettmann, M.S. thesis, RIT (2011), Lot 28 traveler
- **Devices:** inversion-mode NFETs and accumulation-mode PFETs (p+ source/drain in the p-type film), $W = 24\,\mu\text{m}$, $L = 4, 6, 12, 24\,\mu\text{m}$; Kelvin force/sense fingers tied with `Label=a+b`
- **Highlights:** 200 nm silicon film on glass with no step above 600 °C: deposited 50 nm gate oxide, molybdenum gate, P and F + B source/drain implants activated by solid-phase epitaxial regrowth (implant damage from SRIM, Olson–Roth regrowth), and interface traps (`physics dit=1e12`). Compared against the dissertation's **measured** PFET $I_D$–$V_G$ at $V_D = -0.1$ and $-5$ V and $I_D$–$V_D$ at $V_G = -1 \ldots -5$ V (Figs. 4.13, 4.14).
- **Shipped HTML Report:** [RIT SiOG Report](examples/rit_siog_tft.html)

## 6. RIT 100 nm Advanced CMOS

- **Deck:** `decks/rit_advcmos100/process.in`; **Genius files:** `genius/nmos.inp`, `genius/pmos.inp`
- **Source:** `process_flows/RIT/100nm-cmos/RIT_100nm_AdvCmosProcessSimulation.pdf` (L. Fuller, C. Amareshbabu, S. Parikh, RIT 2014) with the Bruce furnace recipes of `process_flows/RIT/other/Bruce_Furnace.pdf`
- **Devices:** `nmos`, `pmos` (125 nm drawn poly, 100 nm after the poly re-oxidation) and the long-channel `nmos_l1`, `pmos_l1` (1 µm)
- **Highlights:** Retrograde wells, 3 nm gate dielectric, As/BF2 extensions, nitride spacers, a spike anneal and titanium salicide, compared against the slides' Athena net-doping cuts and Atlas $I_D$–$V_G$, DIBL and output curves (RIT simulation, not measurement).
- **Status:** work in progress. The poly re-oxidation still thickens and lifts the thin gate dielectric, so the short NMOS does not turn on yet.
- **Shipped HTML Report:** [RIT 100 nm Advanced CMOS Report](examples/rit_advcmos100.html)

## 7. RIT 1991 N-well Bipolar NPN

- **Deck:** `decks/rit_npn1991/process.in`; **Genius file:** `genius/npn.inp` (Gummel plot and IC–VCE family)
- **Source:** `process_flows/RIT/1991-NPN/RIT_1991_NPN_Process'.pdf` (A. R. La Pietra, M.S. thesis, RIT 1991)
- **Devices:** `npn`, the 30 µm × 30 µm-emitter transistor as a symmetric half-cell (mirrored through the emitter centre, currents × 60)
- **Highlights:** Triple-diffused NPN with no buried layer or epitaxy: a 48 h N-well drive, boron-nitride and phosphorus planar solid sources (`diffuse … solid.sol`, `gas.conc=`), and a wet-O2 emitter drive. Compared against the thesis's **measured** sheet resistances, gain, Early voltage and BVCEO, the measured $I_C$–$V_{CE}$ family (Fig. 5.3) and $I_C$, $I_B$–$V_{BE}$, and the author's SUPREM-III profile.
- **Status:** calibrated 2D fit (`Dvmm.0=175`, boron diffusivity 1.7×, `gas.conc=7.5e19`, `TAUN0=TAUP0=1.2e-6` s): gain 90–101 against the measured 83 ± 17, Early voltage −66 to −68 V against −73 ± 44 V, base sheet resistance 228 Ω/sq against 225 Ω/sq (pinch resistor 8.6 kΩ/sq vs. 23.4 kΩ/sq, emitter 5.6 vs. 7 Ω/sq; see `decks/rit_npn1991/README.md`).
- **Shipped HTML Report:** [RIT 1991 NPN Report](examples/rit_npn1991.html)
