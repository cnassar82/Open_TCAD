# Example Flows

Open TCAD ships with **five complete mask-driven technology projects** under `decks/`. Each project contains a single hand-maintained `process.in` (SUPREM-IV), one Genius input file per device in `genius/` (see [Device Genius files](workbench.md#device-genius-files)), a GDS layout (`layout/`), and provenance-labeled reference data (`reference/<flow>.json`).

All five flows are run entirely inside **Open TCAD Workbench**:

1. Launch **Open TCAD Workbench**.
2. Choose **Examples** and select a flow. Its `process.in` opens with the layout's default devices selected.
3. Click **Devices** to inspect the GDS cells and 2D cross-section cuts, or to choose other devices.
4. Click **Run deck** (`F5`). Each device runs the SUPREM-IV process, then the Genius tests of its file in `genius/`.
5. Open **DOE results → Build project report** to regenerate the self-contained HTML engineering report.

To change an electrical test, open the device's file (for example `genius/nmos.inp`), edit it, and click **Run deck**: only the Genius tests run, from the latest process structure that still matches `process.in`.

---

## 1. RIT PMOS150 (Metal-Gate PMOS)

- **Deck:** `decks/rit_pmos150/process.in`; **Genius files:** `genius/pmos.inp` (all three devices)
- **Source:** `process_flows/RIT/PMOS150.pdf` and `SHORT_CAD_PMOS150.pdf` (Prof. Lynn Fuller, RIT)
- **Devices:** `pmos_l20` (measured 200 × 20 µm transistor), `pmos_l10` (10 µm), `pmos_l40` (40 µm)
- **Highlights:** Four-mask metal-gate PMOS flow using native continuous furnace ramps (recipes 406, 341, 270), aluminum gate work function, and digitized **measured** $I_D$–$V_D$ / $I_D$–$V_G$ curves (p. 76), Nanospec oxide thicknesses, four-point-probe $R_s$, and RIT Athena S/D doping profile (p. 56).
- **Shipped HTML Report:** [RIT PMOS150 Report](examples/rit_pmos150.html)

## 2. RIT Sub-CMOS 2014 (1.0 µm Twin-Well LOCOS CMOS)

- **Deck:** `decks/subcmos2014/process.in`; **Genius files:** `genius/nmos.inp`, `genius/pmos.inp` (both lengths)
- **Source:** `process_flows/RIT/SubCmos2014_0p5um.pdf` (Prof. Lynn Fuller, RIT; $\lambda = 0.5\,\mu\text{m}$, $L_{\min} = 1.0\,\mu\text{m}$)
- **Devices:** `nmos`, `pmos` ($L = 1.0\,\mu\text{m}$), `nmos_l2`, `pmos_l2` ($L = 2.0\,\mu\text{m}$)
- **Highlights:** Self-aligned twin-well CMOS with LOCOS field oxidation (`oxide stress.dep=false`), channel-stop implant, n+ polysilicon gate for both NMOS and PMOS, LDD, oxide spacers, S/D anneal, and first aluminum. Compared against RIT process targets (p. 11: $V_t = \pm 0.75\,\text{V}$, $t_{\text{ox}} = 150\,\text{Å}$) and RIT hand calculations (pp. 52, 74, 89).
- **Shipped HTML Report:** [RIT Sub-CMOS 2014 Report](examples/subcmos2014.html)

## 3. RIT Advanced CMOS 2014 (0.50 µm Dual-Poly CMOS)

- **Deck:** `decks/advcmos2014/process.in`; **Genius files:** `genius/nmos.inp`, `genius/pmos.inp` (p+ poly gate, all lengths)
- **Source:** `process_flows/RIT/AdvCmos2014_0p25um.pdf` (Prof. Lynn Fuller, RIT; $\lambda = 0.25\,\mu\text{m}$, $L_{\text{poly}} = 0.50\,\mu\text{m}$)
- **Devices:** `nmos`, `pmos` ($L = 0.50\,\mu\text{m}$), `nmos_l040`, `pmos_l040` ($0.40\,\mu\text{m}$), `nmos_l035`, `pmos_l035` ($0.35\,\mu\text{m}$)
- **Highlights:** Dual-poly (n+ poly NMOS `4.17 eV`, p+ poly PMOS `5.29 eV`) twin-well CMOS with recessed field oxide, 100 Å gate oxide, LDD, nitride spacers, planarized resist patterning (`resist_top.dat`), and digitized RIT Athena/Atlas reference profiles and $I_D$–$V_G$ curves (pp. 47–49).
- **Shipped HTML Report:** [RIT Advanced CMOS 2014 Report](examples/advcmos2014.html)

## 4. UCB CMOS 161 (0.35 µm Measured CMOS Benchmark)

- **Deck:** `decks/ucbcmos161/process.in`; **Genius files:** `genius/<device>.inp` for each transistor (contact resistance, 2φF and VT criterion differ) and `genius/nmos_cap.inp` (C–V); the `*_sd` monitors are process-only
- **Source:** `process_flows/UCB/baselinerptIV.pdf` (UCB/ERL M05/15, Appendix B run sheet & Appendix C masks)
- **Devices:** NMOS and PMOS transistors at $L = 0.4, 1.0, 2.0\,\mu\text{m}$, the MOS gate capacitor (`nmos_cap`), and S/D monitor columns (`nmos_sd`, `pmos_sd`)
- **Highlights:** Primary physical calibration benchmark comparing Open TCAD against **measured** SRP doping profiles, quasi-static gate $C$–$V$, sheet resistances, multi-$V_{BS}$ $I_D$–$V_G$, $I_D$–$V_D$, $V_t(L)$ roll-off, and Table 8 parameters — alongside UCB's own TSUPREM-4 and MEDICI reference curves.
- **Shipped HTML Report:** [UCB CMOS 161 Report](examples/ucbcmos161.html)

## 5. RIT SiOG (Silicon-on-Glass TFTs)

- **Deck:** `decks/siog_tft/process.in`; **Genius files:** `genius/nfet.inp`, `genius/pfet.inp`
- **Source:** C. J. Nassar, *Compact modeling of thin-film silicon transistors fabricated on glass*, Ph.D. dissertation, RIT (2011); steps it leaves out from R. D. Rettmann, M.S. thesis, RIT (2011), Lot 28 traveler
- **Devices:** inversion-mode NFETs and accumulation-mode PFETs (p+ source/drain in the p-type film), $W = 24\,\mu\text{m}$, $L = 4, 6, 12, 24\,\mu\text{m}$; Kelvin force/sense fingers tied with `Label=a+b`
- **Highlights:** 200 nm silicon film on glass with no step above 600 °C: deposited 50 nm gate oxide, molybdenum gate, P and F + B source/drain implants activated by solid-phase epitaxial regrowth (implant damage from SRIM, Olson–Roth regrowth), and interface traps (`physics dit=1e12`). Compared against the dissertation's **measured** PFET $I_D$–$V_G$ at $V_D = -0.1$ and $-5$ V and $I_D$–$V_D$ at $V_G = -1 \ldots -5$ V (Figs. 4.13, 4.14).
- **Shipped HTML Report:** [RIT SiOG Report](examples/RIT_SiOG.html)
