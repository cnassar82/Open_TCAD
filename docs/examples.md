# Example Flows

Open TCAD ships with **thirteen mask-driven technology projects** under `decks/`, listed in `decks/examples.json` (other folders of `decks/` are working decks and do not ship). They are divided into two tiers:

- **Supported (7 flows — verified before release):** `rit_pmos150`, `rit_subcmos2014`, `rit_advcmos100`, `rit_npn1991`, `rit_siog_tft`, `ucbcmos161`, and `ucbcmos180`. Only supported flows are checked by the pre-release verification suite (`tests/run_all.sh`, `tests/validate_references.py`, and `.github/workflows/examples.yml`).
- **Unsupported (6 flows — experimental / not checked before release):** all 2.5D and 3D decks (`ucbcmos161_3d`, `rit_finfet10nm`, `polito_finfet5nm`, `polito_nanosheet14nm`), `rit_advcmos2014` (lacks measured electrical data to compare with), and `ucbcmos180_sti` (experimental STI split without separate measured STI electrical curves).

The **Examples…** menu in **Open TCAD Wafer Fab** groups them into **Supported** and **Unsupported** sections. Each project contains a single `process.in` (SUPREM-IV), one Genius input file per device in `genius/` (see [Device Genius files](device-simulation.md#device-genius-files)), a GDS layout (`layout/`), and provenance-labeled reference data (`reference/<flow>.json`).

All of them run directly inside **Open TCAD Wafer Fab** (`tcad-fab`):

1. Launch **Open TCAD Wafer Fab** (`tcad-fab`).
2. Click **Examples…** and select a flow. Its `process.in` opens with the layout's default devices selected.
3. Click **Devices…** to inspect the GDS cells and 1D/2D/2.5D/3D device definitions, or to enable/disable devices.
4. Set **Workers** for your CPU cores and click **▶ Run wafers**. Shared process steps run once, devices branch where their masks differ, and each device's Genius tests run in parallel.
5. Click **📄 Report** to regenerate the self-contained HTML engineering report.

Each report follows the same outline: the purpose and source of the flow, the process-flow table and the models used, then **one section per process step**: what the process document specifies for it (recipe, dose and energy, film thickness, with its page) next to the simulated cross-section of the devices after that step, and finally the electrical results and a scorecard against the reference data. The text lives in the deck as `#|` notes beside the cards, so editing the deck and rebuilding the report keeps the two in step.

In Wafer Fab, devices run in parallel across your configured **Workers** and share common upstream segments. The runs behind the reports took between 11 minutes (RIT Advanced CMOS 100 nm) and 3¼ hours (UCB CMOS161, nine devices) on a 4-core GitHub runner; toggle off devices in **Devices** for a faster look.

To change an electrical test, switch to the **Electrical** tab (or open `genius/<device>.inp`), edit it, and re-run: only the Genius tests run, reusing the cached process structure.

---

## 1. RIT PMOS150 (Metal-Gate PMOS)

- **Deck:** `decks/rit_pmos150/process.in`; **Genius files:** `genius/pmos.inp` (all three devices)
- **Source:** `process_flows/RIT/metal-gate-pmos/PMOS150.pdf` and `SHORT_CAD_PMOS150.pdf` (Prof. Lynn Fuller, RIT)
- **Devices:** `pmos_l20` (measured 200 × 20 µm transistor), `pmos_l10` (10 µm), `pmos_l40` (40 µm)
- **Highlights:** Four-mask metal-gate PMOS flow using native continuous furnace ramps (recipes 406, 341, 270), aluminum gate work function, digitized **measured** $I_D$–$V_D$ / $I_D$–$V_G$ curves (p. 76), the recipes' oxide thicknesses, and RIT's Athena S/D profile (p. 56). Nothing is fitted to the transistor: the current is 15–20 % too low from −4 V gate voltage on, $V_T$ is −1.20 V against −1.08 V, and the oxides are within 10 % of their targets.
- **Shipped HTML Report:** [RIT PMOS150 Report](examples/rit_pmos150.html)

## 2. RIT Sub-CMOS 2014 (1.0 µm Twin-Well LOCOS CMOS)

- **Deck:** `decks/rit_subcmos2014/process.in`; **Genius files:** `genius/nmos.inp`, `genius/pmos.inp` (both lengths)
- **Source:** `process_flows/RIT/subu-cmos/SubCmos2014_0p5um.pdf` (Prof. Lynn Fuller, RIT; $\lambda = 0.5\,\mu\text{m}$, $L_{\min} = 1.0\,\mu\text{m}$)
- **Devices:** `nmos_l2`, `pmos_l2` ($L = 2.0\,\mu\text{m}$, default — matching the John Galt test chip), plus optional `nmos`, `pmos` ($L = 1.0\,\mu\text{m}$); compact 17 µm cut keeping the John Galt 4 µm contact-to-gate spacing and backside body contact
- **Highlights:** Self-aligned twin-well CMOS with LOCOS field oxidation (`oxide stress.dep=false`), channel-stop implant, n+ polysilicon gate for both NMOS and PMOS, LDD, oxide spacers, S/D anneal, and first aluminum (`contact_res=2800` Ω·µm per side for bare Al contacts without silicide). Compared against RIT process targets (p. 11: $V_t = \pm 0.75\,\text{V}$, $t_{\text{ox}} = 150\,\text{Å}$), RIT hand calculations (pp. 52, 74, 89), and measured John Galt transistors (lot F080729, pp. 25–30). That lot is a special flow. Run as that flow, the NMOS gives 0.84 V and 103 µA/µm against 0.75 V and 111 µA/µm measured (partly fitted); the PMOS, not fitted, gives −1.48 V and 42 µA/µm against −2.0 V and 33 µA/µm.
- **Shipped HTML Report:** [RIT Sub-CMOS 2014 Report](examples/rit_subcmos2014.html)

## 3. RIT Advanced CMOS 2014 (0.50 µm Dual-Poly CMOS)

- **Deck:** `decks/rit_advcmos2014/process.in`; **Genius files:** `genius/nmos.inp`, `genius/pmos.inp` (p+ poly gate, all lengths)
- **Source:** `process_flows/RIT/advanced-cmos/AdvCmos2014_0p25um.pdf` (Prof. Lynn Fuller, RIT; $\lambda = 0.25\,\mu\text{m}$, $L_{\text{poly}} = 0.50\,\mu\text{m}$)
- **Devices:** `nmos`, `pmos` ($L = 0.50\,\mu\text{m}$), `nmos_l040`, `pmos_l040` ($0.40\,\mu\text{m}$), `nmos_l035`, `pmos_l035` ($0.35\,\mu\text{m}$)
- **Highlights:** Dual-poly (n+ poly NMOS `4.17 eV`, p+ poly PMOS `5.29 eV`) twin-well CMOS with recessed field oxide, 100 Å gate oxide, LDD, nitride spacers, planarized resist patterning (`resist_top.dat`), and digitized RIT Athena/Atlas reference profiles and $I_D$–$V_G$ curves (pp. 47–49). The PMOS threshold agrees with RIT's simulation (−0.72 against −0.74 V); **the NMOS threshold is 0.57 V too high** (1.30 against 0.73 V), and the PMOS does not switch off at 0.40 and 0.35 µm.
- **Shipped HTML Report:** [RIT Advanced CMOS 2014 Report](examples/rit_advcmos2014.html)

## 4. UCB CMOS 161 (0.35 µm Measured CMOS Benchmark)

- **Step-by-step GUI Walkthrough:** [Building UCB CMOS161 (NMOS $L = 0.4\,\mu\text{m}$) from Scratch in `tcad-fab`](ucb161-gui-walkthrough.md)

- **Deck:** `decks/ucbcmos161/process.in`; **Genius files:** `genius/<device>.inp` for each transistor (contact resistance, the body-effect potential `phi_b` and the VT criterion differ) and `genius/nmos_cap.inp` (C–V); the `*_sd` monitors are process-only
- **Source:** `process_flows/UCB/cmos161/baselinerptIV.pdf` (UCB/ERL M05/15, Appendix B run sheet & Appendix C masks)
- **Devices:** NMOS and PMOS transistors at $L = 0.4, 1.0, 2.0\,\mu\text{m}$, the MOS gate capacitor (`nmos_cap`), and S/D monitor columns (`nmos_sd`, `pmos_sd`)
- **Highlights:** Primary physical calibration benchmark comparing Open TCAD against **measured** SRP doping profiles, quasi-static gate $C$–$V$, sheet resistances, multi-$V_{BS}$ $I_D$–$V_G$, $I_D$–$V_D$, $V_t(L)$ roll-off, and Table 8 parameters — alongside UCB's own TSUPREM-4 and MEDICI reference curves.
- **Shipped HTML Report:** [UCB CMOS 161 Report](examples/ucbcmos161.html)

## 5. RIT SiOG (Silicon-on-Glass TFTs)

- **Deck:** `decks/rit_siog_tft/process.in`; **Genius files:** `genius/nfet.inp`, `genius/pfet.inp`
- **Source:** C. J. Nassar, *Compact modeling of thin-film silicon transistors fabricated on glass*, Ph.D. dissertation, RIT (2011); steps it leaves out from R. D. Rettmann, M.S. thesis, RIT (2011), Lot 28 traveler
- **Devices:** inversion-mode NFETs and accumulation-mode PFETs (p+ source/drain in the p-type film), $W = 24\,\mu\text{m}$, $L = 4, 6, 12, 24\,\mu\text{m}$; Kelvin force/sense fingers tied with `Label=a+b`
- **Highlights:** 200 nm silicon film on glass with no step above 600 °C: deposited 50 nm gate oxide, molybdenum gate, P and F + B source/drain implants activated by solid-phase epitaxial regrowth (implant damage from SRIM, Olson–Roth regrowth), interface traps (`physics dit=1e12`) and an interface charge that scatters the carriers (`nint=2e12`), both fitted to the PFET at $V_D = -0.1$ V. Compared against the dissertation's **measured** PFET $I_D$–$V_G$ at $V_D = -0.1$ and $-5$ V and $I_D$–$V_D$ at $V_G = -1 \ldots -5$ V (Figs. 4.13, 4.14): the fitted curve is within +9 to −2 % from $V_G = -2$ V on. The others are not fitted: 6–15 % too high at $V_D = -5$ V, and 7–19 % in the output curves from $V_G = -2$ V on. The device turns on 75–100 mV too late.
- **Shipped HTML Report:** [RIT SiOG Report](examples/rit_siog_tft.html)

## 6. RIT 1991 N-well Bipolar NPN

- **Deck:** `decks/rit_npn1991/process.in`; **Genius file:** `genius/npn.inp` (Gummel plot and IC–VCE family)
- **Source:** `process_flows/RIT/1991-NPN/RIT_1991_NPN_Process'.pdf` (A. R. La Pietra, M.S. thesis, RIT 1991)
- **Devices:** `npn`, the 30 µm × 30 µm-emitter transistor as a symmetric half-cell (mirrored through the emitter centre, currents × 60)
- **Highlights:** Triple-diffused NPN with no buried layer or epitaxy: a 48 h N-well drive, boron-nitride and phosphorus planar solid sources (`diffuse … solid.sol`, `gas.conc=`), and a wet-O2 emitter drive. Compared against the thesis's **measured** sheet resistances, gain, Early voltage and BVCEO, the measured $I_C$–$V_{CE}$ family (Fig. 5.3) and $I_C$, $I_B$–$V_{BE}$, and the author's SUPREM-III profile.
- **Status:** 2D fit (`Dvmm.0=175`, boron diffusivity 1.7×, `gas.conc=2.2e20`, `TAUN0=TAUP0=1.2e-6` s), refitted on 24 December 2026 after the boron segregation changed: gain 81–92 against the measured 83 ± 17 (fitted), Early voltage −53 V against −73 ± 44 V. **Not matched:** base sheet resistance 313 against 225 Ω/sq, pinch resistor 6.4 against 23.4 kΩ/sq, emitter 5.7 against 7 Ω/sq (see `decks/rit_npn1991/README.md`).
- **Shipped HTML Report:** [RIT 1991 NPN Report](examples/rit_npn1991.html)

## 7. RIT 100 nm Advanced CMOS (Retrograde-Well Oxynitride CMOS)

- **Deck:** `decks/rit_advcmos100/process.in`; **Genius files:** `genius/nmos.inp`, `genius/pmos.inp` ($V_{DD} = 1.2\text{ V}$, $Q_f = 3\times 10^{11}\text{ cm}^{-2}$)
- **Source:** C. K. Amareshbabu, *Modeling, Simulation and Fabrication of 100 nm ($L_{\text{eff}}$) High Performance CMOS Devices*, M.S. thesis, RIT (2014) and companion RIT Athena/Atlas slides
- **Devices:** `nmos`, `pmos` ($L_{\text{poly}} = 125\text{ nm}$, default) and long-channel `nmos_l1`, `pmos_l1` ($1.0\,\mu\text{m}$)
- **Highlights:** Retrograde wells, 3 nm deposited oxynitride (`OxNi`, $\epsilon_r = 6.5$ in Genius) gate dielectric, 250 nm nitride spacers, 4-quadrant symmetric (`mult.rot=4`) As/BF₂ extensions and S/D, 1050 °C spike anneal, and titanium salicide. Compared with RIT's Athena profiles and Atlas curves, which are simulations too. Transient enhanced diffusion uses the values fitted on UCB CMOS161, nothing is adjusted here. The NMOS current matches: 316 µA/µm at 1.2 V on gate and drain (Atlas 324), with an 88 nm channel (thesis 90 nm). **Not matched:** the PMOS current is 45 µA/µm (Atlas 55), $V_T$ is $0.520$ V (Atlas $0.567$) and $-0.569$ V (Atlas $-0.67$), and the source/drain junctions are 182 and 115 nm deep (Athena 100 and 80).
- **Shipped HTML Report:** [RIT 100 nm Advanced CMOS Report](examples/rit_advcmos100.html)

## 8. UCB CMOS180 (0.35 µm LOCOS Baseline)

- **Deck:** `decks/ucbcmos180/process.in`; **Genius files:** `genius/nmos.inp`, `genius/pmos.inp` (`IALM`, `vandort=on`, `poly_depletion=on`)
- **Source:** L. Petho, A. Pongracz, *0.35 µm CMOS Process on Six-Inch Wafers, Baseline Report VI (CMOS180)*, UCB/EECS-2008-168 (Dec. 2008)
- **Devices:** `nmos_l03`, `pmos_l03` ($W/L = 2.5/0.30\,\mu\text{m}$, default — matching Table 6 & Figs. 5–8), plus `nmos_l1`, `pmos_l1` ($L = 1.0\,\mu\text{m}$)
- **Highlights:** Twin-well, dual-poly, Ti-silicided LOCOS CMOS flow. Since 23 December 2026 the gate drawn 0.30 µm is simulated 0.40 µm long (inferred from UCB's SEM photos and curves, not reported), with the series resistance and electrical width of CMOS161. Linear current against the measured curves at equal gate drive: NMOS −9 to +9 %, PMOS +6 to +19 %; output curves on average within 9 % from a 2 V gate on. $|V_t|$ is 35 to 50 mV below Table 6. Not a blind test: the curves helped to choose the gate length.
- **Shipped HTML Report:** [UCB CMOS180 LOCOS Report](examples/ucbcmos180.html)

## 9. UCB CMOS180 STI (Shallow Trench Isolation Split)

- **Deck:** `decks/ucbcmos180_sti/process.in`; **Genius files:** `genius/nmos.inp`, `genius/pmos.inp`
- **Source:** UCB/EECS-2008-168, Section 2.2, Table 1, and Appendix B STI split
- **Devices:** `nmos_l03`, `pmos_l03` ($W/L = 2.5/0.30\,\mu\text{m}$, default), plus `nmos_l1`, `pmos_l1` ($L = 1.0\,\mu\text{m}$)
- **Highlights:** Replaces LOCOS with `1.5 µm` deep dry Si trenches, `250 Å` thermal liner oxidation, `2.0 µm` TEOS fill, and native nitride-stop CMP (`etch nitride cmp`), with Table 1's shallower STI wells and adjusted NMOS $V_T$ implant. **The thresholds are too low:** $0.488$ and $-0.418$ V, against $0.54$ and $-0.55$ V measured on the LOCOS wafers (UCB published no curves of the STI wafers). Unlike `ucbcmos180`, this deck still simulates the drawn 0.30 µm gate, without series resistance.
- **Shipped HTML Report:** [UCB CMOS180 STI Report](examples/ucbcmos180_sti.html)

## 10. RIT 10 nm FinFET (3D, experimental)

- **Deck:** `decks/rit_finfet10nm/process.in` (3D windows, run by `process3d`); **Genius file:** `genius/finfet.inp`
- **Source:** `process_flows/Design Strategies for Ultralow Power 10nm FinFETs.pdf` (A. M. Walke, M.S. thesis, RIT 2017)
- **Devices:** `fin_t6` (fin 6 nm wide and 40 nm tall, $L_g = 20\text{ nm}$, default); `fin_t8` and `fin_t12` are wider fins; `fin_t14` is defined but has not been run through the electrical test
- **Highlights:** Bulk n-FinFET with a punch-through stop, 0.5 nm SiO2 + 1.9 nm HfO2 and a 4.6 eV metal gate, solved with density-gradient quantum correction and band-to-band tunneling. Compared with the thesis's **simulated** curves (Victory Device; no measured data): swing 67 against 70.9 mV/dec, DIBL 46 against 57.5 mV/V, on current 504 against about 475 µA/µm. The $V_D = 0.75\text{ V}$ curve lies 47–51 mV to the right of the thesis's Fig. 5.7 and 16–24 mV to the left of its Fig. 3.4, which themselves disagree. A 12 nm fin loses less gate control here than in the thesis (swing 85 against 113 mV/dec); see `decks/rit_finfet10nm/README.md`.
- **Run time:** about an hour on one core, 0.7 GB.
- **Shipped HTML Report:** [RIT 10 nm FinFET Report](examples/rit_finfet10nm.html)

## 11. PoliTo FinFET with a 5 nm fin (3D, experimental)

- **Deck:** `decks/polito_finfet5nm/process.in` (3D windows, run by `process3d`); **Genius files:** `genius/nfin.inp`, `genius/pfin.inp`
- **Source:** `process_flows/FINFET_GAA_SPROCESS.pdf` (M. Pelosi, M.S. thesis, Politecnico di Torino 2021), Chapters 2 and 3
- **Devices:** `nfin`, `pfin` (fin 5 nm wide and 8 nm tall, $L_g = 25\text{ nm}$)
- **Highlights:** Fins by sidewall image transfer, source/drain regrown by selective epitaxy, replacement metal gate on 1 nm SiO2 + 1 nm HfO2. **The on-current is about 3 times too low** against the thesis's **simulated** curves (3.8 against 11.2 µA for n, 3.4 against 11.4 µA for p); the swing is 67–68 against 63–64 mV/dec. The gate work function is fitted. Use it to learn the 3D flow, not to predict drive current; `decks/polito_finfet5nm/README.md` lists what was ruled out.
- **Run time:** 41 minutes for both devices on a four-core GitHub runner; about 0.9 GB per device.
- **Shipped HTML Report:** [PoliTo FinFET Report](examples/polito_finfet5nm.html)

## 12. PoliTo 14 nm gate-all-around nanosheet (3D, experimental)

- **Deck:** `decks/polito_nanosheet14nm/process.in` (3D windows, run by `process3d`); **Genius files:** `genius/ngaa.inp`, `genius/pgaa.inp`
- **Source:** the same thesis, Chapters 4 to 6 (it prints its process deck)
- **Devices:** `ngaa`, `pgaa` (three sheets, 22 × 7 nm, $L_g = 14\text{ nm}$)
- **Highlights:** Si/SiGe stack, inner spacers, source/drain epitaxy, sheets released and wrapped by the gate. On current 103 µA (n) and 73 µA (p), against 102–104 and 65 µA in the thesis's **simulated** devices with substrate isolation, and 157 and 95 µA in those without it. This deck has no isolation, so the substrate leakage the thesis finds there is missing; see `decks/polito_nanosheet14nm/README.md`. The gate work function is fitted.
- **Run time:** about 1 hour 40 minutes on a 4-core GitHub runner with both devices solved at once (**3D jobs, all decks** set to 2), about twice that with the default limit of 1; up to 2.6 GB per device.
- **Shipped HTML Report:** [PoliTo Nanosheet Report](examples/polito_nanosheet14nm.html)
