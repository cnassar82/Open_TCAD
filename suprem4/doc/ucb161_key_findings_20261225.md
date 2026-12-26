# UCB CMOS161: key findings of the calibration against the SPICE card (2026-12-25)

This is the short version. The day's earlier work, with its dead ends, is in `ucb161_calibration_v046_20261225.md`. Where
the two differ, this file is the later one.

Each number below is marked as **fitted** (a value was chosen with it), **check** (not used for the choice) or
**measured** (published by UCB). VT is taken at the maximum transconductance, less half the drain voltage.

## 1. Result

Both NMOS and PMOS now fit UCB's **wide-device** SPICE card (removing the 30–37 mV LOCOS narrow-width `K3` shift that a 2D cut does not include) across threshold, body bias, linear, and output regions using **published literature physics models**: Fair & Tsai (1978) boron segregation (`Seg.0 = 89.7, Seg.E = 0.64`, `m(900 °C) = 0.16, m(1100 °C) = 0.40`), Carroll & Sturm (2000) OED energy (`0.70 eV`), Slotboom/Klaassen bandgap narrowing in `PolySi_band.cc` (`V0_BGN = 6.92e-3 eV`), and Canali et al. (1975) Table II high-field velocity saturation in `Si_mob_IALM.cc` (plus `phosphorus silicon trap.max = 1.4e14 cm⁻²`). At 0.4 µm, wide-device NMOS `VT` (`gm_max`) matches the wide SPICE card with **9.9 mV RMS** across `VB = 0–3 V` (`−9 / +17 / −5 / 0 mV`) and `VD = 3 V` subthreshold matches within `−17 / −6 / −1 / −2 mV`, though `VB = 0, VD = 50 mV` subthreshold is still slightly low (`−38 / −26 / −20 / −20 mV` vs the wide card).

W = 2.5 µm (with wide-device `no K3` comparison for 2D NMOS), 50 mV on the drain, simulation minus card:

| | NMOS 0.4 µm (`m = 0.16`) | NMOS 1 µm (`m = 0.16`, 1D-shifted est.) | PMOS 0.4 µm | PMOS 1 µm |
|---|---|---|---|---|
| Kind | current fitted through the gate length; threshold, subthreshold & ID-VDS are checks | check | current fitted through series resistance; `trap.max=1.4e14` fitted to VT; ID-VDS is a check | check |
| VT at 0 V body bias (vs wide card, no `K3`) | **−9 mV** (vs W=2.5 card: −39 mV) | **−5 mV** (vs W=2.5 card: −35 mV) | **−6 mV** (vs W=2.5 card: −2 mV) | **+2 mV** (vs W=2.5 card: +6 mV) |
| VT at 1 / 2 / 3 V body bias (vs wide card) | **+17 / −5 / 0 mV** (RMS 9.9 mV) | **+6 / −20 / −19 mV** (RMS 14.3 mV) | **+3 / +15 / +44 mV** (W=2.5: +3 / +11 / +37) | **+6 / −6 / −10 mV** (W=2.5: +6 / −9 / −16) |
| Gate voltage at 1 nA / 10 nA / 100 nA / 1 µA (vs wide card) | **−38 / −26 / −20 / −20 mV** | — | **−9 / −7 / −8 / +3 mV** (W=2.5) | **−41 / −24 / −8 / +18 mV** (W=2.5) |
| Gate voltage at 1 nA–1 µA, \|VD\| = 3 V (vs wide card) | **−17 / −6 / −1 / −2 mV** | — | **+13 / +14 / +11 / +11 mV** (W=2.5) | **−53 / −36 / −22 / −1 mV** (W=2.5) |
| Current at 1 / 1.5 / 2 / 3 V gate (vs wide card) | **+17 / +11 / +6 / 0 %** | — | **−3 / −2 / −2 / −1 %** (W=2.5) | **−5 / −3 / −2 / −1 %** (W=2.5) |
| Current at 1 / 1.5 / 2 / 2.5 V gate, \|VD\| = 3 V (vs wide card) | **+14 / +11 / +7 / +4 %** | — | **−4 / −1 / −2 / −3 %** (W=2.5) | **−3 / 0 / +2 / +2 %** (W=2.5) |
| ID-VDS, 0.5 to 4 V drain, 2 to 4 V gate | **−0.8 to +9.3 %** vs wide card (VG 1 V: +9 to +16 %) | **−3.4 to +3.0 %** (`m=0.20`) | **−10.6 to +0.2 %** (vs meas Fig. 17: −0.6 to +3.7 %) | **−6.0 to +5.9 %** |

Before this work the 0.4 µm NMOS threshold was 81 mV below the W=2.5 card (51 mV before restoring `PolySi` BGN) and the PMOS 9 mV below.

**1D SRP and Gate C–V validation (with Fair & Tsai `m = 0.16`, `PolySi` BGN, and `trap.max = 1.4e14`):**

| Benchmark | Result | Notes |
|---|---|---|
| 1D N-channel SRP (p-well) | 0–0.12 µm **rms 0.37 (×1.79, was 0.39 / ×2.14)**; 0.12–0.5 µm rms 0.11 (×1.25), 0.5–1.5 µm rms 0.14 (×1.35), 1.5–2.3 µm rms 0.09 (×0.99) | 0–0.12 µm has known UCB SRP artifact (UCB C–V gives 2.1×10¹⁷) |
| 1D P-channel SRP (n-well) | **0–0.12 µm rms 0.17 (×1.47, was 0.24 / ×1.72)**, 0.12–0.5 µm rms 0.07 (×1.08), 0.5–1.5 µm rms 0.04 (×0.98), 1.5–2.3 µm rms 0.16 (×0.90) | `trap.max=1.4e14` removes excess phosphorus pile-up at the surface |
| 1D N⁺ S/D SRP | 0.06–0.085 µm ×0.90, 0.085–0.12 µm ×0.94, 0.12–0.18 µm ×1.22 | junction 220 nm below silicide |
| 1D P⁺ S/D SRP | 0.06–0.085 µm ×0.97, 0.085–0.12 µm ×2.23, 0.12–0.18 µm ×1.10 | junction 256 nm below silicide; known 85–120 nm shoulder |
| 1D Gate C–V (Fig. 10) | **rms 0.083 fF/µm²** (was 0.099 pre-BGN, 0.089 at `m = 0.20`) | residual shifts centered around zero (`−15 / −13 / +14 mV` across accum / depl / turn-on) |

**The card is not exact either.** At 0.4 µm it reads 14 to 41 mV above UCB's own measured subthreshold points, and up to 14 %
off their measured ID-VDS curves. Its 1 µm NMOS slope, 64 mV/decade (`nfactor = 0`), is steeper than this doping allows (ours is 86.4 mV/decade, matching UCB's Table 8 85 mV/decade and Fig. 16's 88–93 mV/decade). Against the measured
points at 0.4 µm the simulation is **+6 / +3 / −7 mV** (NMOS, 10 nA to 1 µA) and **+15 to +27 mV** (PMOS), and on Fig. 17 ID-VDS at 2–4 V gate and 2–4 V drain it is within **−4.6 to +3.5 %** (NMOS) and **−0.6 to +3.7 %** (PMOS).

## 2. Key takeaways

### The drawn gate length is not the length in silicon

| | NMOS | PMOS | Kind |
|---|---|---|---|
| Drawn | 0.40 µm | 0.40 µm | mask |
| Printed poly gate | 0.43 µm | 0.43 µm | fitted, one value for both types |
| Junction to junction at the surface | 0.376 µm | 0.342 µm | simulated |
| "Effective length" in the SPICE card | 0.498 µm | 0.318 µm | UCB's fit |

- **Set the printed length first.** Everything at 0.4 µm depends on it: 36 nm more gate lowers the NMOS linear current by
  about 6 % at 2 V, while the threshold moves only about 5 mV. A wrong length is easily mistaken for a wrong mobility or
  series resistance.
- **UCB does not report the printed length.** Their SEM photo has no usable scale and allows 0.43 to 0.56 µm. The measured
  resistance against gate length of all twelve transistors is fitted best at 0.40 to 0.43 µm.
- **The card's effective length is not a dimension.** Both types share one gate, yet the card gives the NMOS a channel 0.18 µm
  longer than the PMOS. It absorbs resistance and mobility. Do not copy it into a layout.
- **The type-by-type fits disagree.** The NMOS alone would like a longer gate, the PMOS alone a shorter one. We kept one value.
- **The same holds for the spacer.** 425 nm of TEOS does not make a 425 nm spacer. UCB's test photo shows 191 nm from a 350 nm
  film, which gives 232 nm here. The deck used to make 350 to 380 nm. (The run sheet's target is 300 nm. The width on the
  product wafers is not reported.)

### Segregation stays at Fair and Tsai's published values

- Boron C(Si)/C(ox) is back at **Fair and Tsai (1978, wet/near-dry O₂): 0.16 at 900 °C and 0.40 at 1100 °C** (`Seg.0 = 89.7, Seg.E = 0.64`).
- Earlier on 2026-12-25 (before `PolySi` BGN was restored) it was temporarily raised to 0.20 to cover the missing +34 mV poly BGN shift and the card's +30 mV narrow-width `K3` term. Once `PolySi` BGN is on and 2D NMOS is compared against the **wide-device** SPICE card (`no K3`), 0.20 sits +13 to +42 mV too high, whereas Fair and Tsai's published 0.16 gives **9.9 mV RMS** on 0.4 µm $V_T(V_B)$ (`−9 / +17 / −5 / 0 mV`) and lowers the 1D gate C–V rms from 0.089 to **0.083 fF/µm²**.
- The PMOS does not depend on boron segregation at the channel oxide.

### OED stays at its published energy

- `theta.0=5.711 theta.E=0.70`: 1.5 % of the oxidized silicon is injected at 1100 °C and 0.56 % at 900 °C.
- 0.80 eV would add another 13 mV to the NMOS threshold. We did not take it: it leaves the published energy and makes the gate
  C–V worse (0.044 fF/µm²).
- **OED and segregation act on the same boron, so they are fitted as a pair.** Changing one alone undoes the fit.

### TED is not a tuning knob for these transistors

Damage of the LDD and source/drain implants, 0.4 µm, against the same devices as shipped:

| | VT | Current at 1 to 3 V gate |
|---|---|---|
| NMOS, damage off | −3 mV | within 1 % |
| NMOS, damage doubled | 0 mV | within 1 % |
| PMOS, damage off | 0 mV | +1 to +3 % |

TED is on in the deck because it is physical, with values from published experiments. It cannot explain or repair the NMOS
threshold. These runs switch off the damage only from the gate step on. The well and threshold implants kept theirs.

### Fit in this order

1. **Choose the target.** One published curve can be 70 mV from the next. A SPICE card covers every bias and
   gate length at once, but check it against the measured points first.
2. **1D:** SRP, then C–V, then body bias at a long gate. Segregation and OED are settled here, in minutes.
3. **Geometry:** printed gate length and spacer width.
4. **Short gate in 2D:** series resistance and the interface charge for mobility. Nothing else.
5. **Long gate in 2D** as the check.

1D body bias works: its steps match UCB's measured 2 µm transistors within about 10 mV, except the last PMOS step, which is
22 mV low. The SPICE card is not a good reference beyond 1 µm, where UCB did not extract it.

## 3. Still off

- **NMOS subthreshold at low drain bias vs wide SPICE card:** while `VT` (`gm_max`) matches the wide SPICE card (`−9 / +17 / −5 / 0 mV` across `VB = 0–3 V`, 9.9 mV RMS) and `VD = 3 V` subthreshold is within `−17 / −6 / −1 / −2 mV`, `VB = 0, VD = 50 mV` subthreshold is still slightly low (`−38 / −26 / −20 / −20 mV` from 1 nA to 1 µA). Part of the deep-subthreshold spread is UCB's card setting `nfactor = 0` (72–78 mV/dec at 0.4 µm, 64 mV/dec at 1 µm, and an unphysical *increasing* swing with body bias via `cdscb > 0`), whereas simulation gives 86 mV/dec (matching Table 8's 85 mV/dec and Fig. 16's 88–93 mV/dec); the remaining ~20 mV offset at 100 nA–1 µA is still open.
- **NMOS current near threshold at 0.4 µm:** +17 % at 1 V gate vs the wide card (+6 % at 2 V, 0 % at 3 V).
- **PMOS body effect at 0.4 µm:** improved from +17 / +28 / +56 mV to **+3 / +11 / +37 mV** at 1 / 2 / 3 V body bias; at 3 V it is still 37 mV high (1 µm PMOS is within −16 to +6 mV across all four body biases).
- **PMOS ID-VDS knee at 0.4 µm:** restoring Canali (1975) velocity saturation tightened 0.4 µm PMOS high-drain currents from −5…−17 % to **−10.6 to +0.2 %** vs the card (and **−0.6 to +3.7 %** vs UCB's measured Fig. 17 at 2–4 V gate); the remaining −9 to −11 % dip at the knee (`|VD| = 1–2 V`) reflects the card's sharper BSIM3 saturation transition compared to UCB's measured curve.
- **P⁺ junction:** the boron is 2.2 times too high at 85 to 120 nm. The new values do not change it.
- **The PMOS series resistance (370 Ω·µm a side) is a fit.** The measured contact is about 40 Ω·µm.
- The 2 µm transistors, the 5 µm wide ones and the threshold-implant split were not rerun.

## 4. The other UCB processes

CMOS180, gate drawn 0.30 µm (0.40 µm printed), 50 mV on the drain. **Blind:** nothing was fitted to it in this work, but its
printed gate length was chosen earlier with these curves.

| Against UCB's measured curves | Before | With `Seg=0.20` (no Poly BGN) | With `PolySi` BGN + `trap.max=1.4e14` |
|---|---|---|---|
| NMOS threshold | −64 mV | −45 mV | **−11 mV** |
| NMOS current at equal gate drive, 0.1 to 0.5 V | +1 to +7 % | +3 to +9 % | **+3 to +9 %** |
| PMOS threshold | −1 mV | −3 mV | **~−3 mV** (1D compensation) |
| PMOS current at equal gate drive, 0.1 to 0.4 V | +9 to +13 % | +12 to +15 % | +12 to +15 % |

- The pattern is the same as in CMOS161: the NMOS threshold is low, the PMOS is right.
- The currents move 2 to 3 % further away, because the shorter spacer lowers the series resistance.
- The PMOS keeps its 546 Ω·µm. The smaller CMOS161 resistance would raise a current that is already too high.
- Both runs use an interface charge of 3e11 cm⁻². The deck's own device files set none.
- CMOS150 was not rerun. With the earlier 0.80 eV pair its NMOS threshold stayed inside the measured range, and its body effect
  was too weak.

## 5. What changed in the release

| Where | Before | Now |
|---|---|---|
| SUPREM-IV default, boron `Seg` at the oxide | 875 / 0.91 eV in v0.45 (`23.34 / 0.4812` pre-BGN) | **89.7 / 0.64 eV** (Fair & Tsai 1978: `0.16` at 900 °C, `0.40` at 1100 °C) |
| SUPREM-IV default, OED `theta` | 0.35 / 0.5481 eV | **5.711 / 0.70 eV** |
| SUPREM-IV default, TED | off unless a deck turns it on | unchanged |
| `ucbcmos161` gate | as drawn | `grow=0.015` per side |
| `ucbcmos161` spacer film | 425 nm | 232 nm |
| `ucbcmos161` p-well and BF₂ threshold implants | angular dechanneling on | `dechannel=false` |
| `ucbcmos161` P⁺ implant | `pearson plus.n=0.05` | `dualpearson plus.n=0` |
| `ucbcmos161` PMOS `contact_res` | 577 | 370 |
| Genius `PolySi` bandgap narrowing (`PolySi_band.cc`) | `V0_BGN = 0` (disabled 2026-12-20) | **`V0_BGN = 6.92e-3 eV`** (Slotboom/Klaassen, same as `Si_band_default.cc`) |
| Genius `IALM` high-field velocity saturation (`Si_mob_IALM.cc`) | `BETAN=2.0, VSATN0=1.80e7; BETAP=1.0, VSATP0=1.75e7` (Dec 20 fit) | **Canali et al. (1975) Table II:** `BETAN=1.109, VSATN0=2.48e7` ($1.07\times10^7$ cm/s at 300 K); `BETAP=1.213, VSATP0=1.94e7` ($8.37\times10^6$ cm/s at 300 K) |
| `ucbcmos161` phosphorus interface trap (`trap.max`) | `1e14` cm⁻² | **`1.4e14` cm⁻²** (Oh & Ward monolayer capacity is `6.8e14`) |
| `ucbcmos161_3d`, `ucbcmos180`, `ucbcmos180_sti` | values of 2026-12-23 | the same segregation, spacer rule, implants and `trap.max=1.4e14` |

- **Why the OED default changed too:** the old one was an earlier fit to this same process, and it injects 3.6 times less at
  900 °C. In a dry oxidation at 850 °C it gives an interstitial supersaturation of 3.9, where 11.5 was measured. The new pair
  gives 12.
- **The RIT and Polito decks are not changed.** Each sets its own segregation and was fitted to its own data with it. Changing
  that value means refitting them.
- **The HTML reports in `docs/examples/` for `ucbcmos161`, `ucbcmos180`, `ucbcmos180_sti`, and `rit_pmos150` have been rebuilt** through the Wafer Fab GUI with these final parameters (including the Appendix F BSIM3 wide-device overlays at 0.4 µm and 1.0 µm in `ucbcmos161.html`, where 2D 1.0 µm NMOS gives $V_T = 0.620\,\text{V}$ vs $0.628\,\text{V}$ wide card, $−8\,\text{mV}$, and 1.0 µm PMOS gives $−0.598\,\text{V}$ vs $−0.594\,\text{V}$, $−4\,\text{mV}$).

## 6. How it was checked

- The deck in the repository renders to the same 0.4 µm input as the fitted runs, line by line, for both types.
- The 1 µm pair and the source/drain columns were run from the repository's deck, starting at the bare wafer.
- The 1 µm and 0.4 µm devices are half devices, mirrored, with the workbench's device mesh.
- Genius includes the surface-distance fix `1aa5d7a`. An installed Genius older than that can give higher currents.
