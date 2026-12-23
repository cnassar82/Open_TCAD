# UCB CMOS161 recalibration with OED and TED: what we learned (2026-12-23)

This covers the recalibration of `decks/ucbcmos161` on the corrected SUPREM, and the two blind tests that followed
(RIT Sub-CMOS and UCB CMOS180). It continues `ucb161_ted_calibration_handoff_20261223.md` and
`oxide_dopant_fixes_handoff_20261223.md`.

How sure each statement is:
- **Measured**: compared directly with published data.
- **Simulated**: a result of our own runs.
- **Inferred**: the best explanation we have, not proven.

## 1. Summary

- **CMOS161 is close, not finished.** At L = 0.4 µm VT is within 14 mV (NMOS) and 19 mV (PMOS) at 0 to 3 V body bias,
  and ID-VDS is within 9 % on average at every gate voltage. SRP and C-V each still have an open point.
- **The biggest error was the strength of oxidation-enhanced diffusion (OED).** It had been cut to about a sixth of the
  original SUPREM-IV value, and a numerical burst of interstitials was making up for it.
- **Part of the old fit came from program errors.** Fixing them changed VT by tens of millivolts, so several values had
  to be refitted.
- **Neither blind test passes yet.** In both, VT came out too low. The evidence points to wrong device inputs (real gate
  length, interface charge) more than to the OED or segregation values.
- **PMOS current is too high at low drain voltage in both UCB processes** (17 to 19 %), but only 4 to 6 % high in saturation.
  It looks like missing series resistance. The cause is not found yet; a boron trap at the oxide is ruled out (section 13).
- **A second UCB process, 1.3 µm CMOS, was added as a cross-check** (section 12). It gives no reason to change the process set.
- **The mobility model is not universal yet.** One parameter, `NINT`, must be near 1e10 for the 1.3 µm NMOS and 9.5e11 for CMOS161.
  With the shipped 9.5e11 the 1.3 µm NMOS carries 30 to 42 % too little current (section 12).

"Calibrated" here means SRP, C-V, ID-VG and ID-VDS all match for NMOS and PMOS. VT roll-off is a bonus.

## 2. The parameter set

It is in `decks/ucbcmos161/process.in` (commit `008d423`).

| Parameter | Value | What fixes it |
|---|---|---|
| OED injection | `theta.0=5.711 theta.E=0.70` | 1100 °C value (1.54 %) from the CMOS161 n-well SRP. The energy from the interstitial excess of Carroll and Sturm [1] |
| Boron segregation | `Seg.0=41.44 Seg.E=0.5127` | C(Si)/C(ox) = 0.26 at 900 °C, from body effect, C-V and the VT implant split. Checked on Machala [2] |
| Boron transport at the oxide | `Trn.0=1.66e-7` | Published default. The special `1e-8` is gone |
| Implant damage, wells to LDD | `plus.n=1` | Assumed (the usual "+1") |
| Implant damage, source/drain | `plus.n` 0.065 (N+), 0.05 (P+) | Source/drain SRP. With no damage the junctions are 60 to 80 nm too shallow, at 0.2 they are 65 to 90 nm too deep |
| Point defects and boron clusters | `ted_boron.mod`, from the LDD on | Published TED experiments. Not to be active in a step that oxidizes |
| Phosphorus activation | `act.thresh=3.5e18 act.tau.0=3e-14 act.tau.E=4.0` | N+ SRP. Does not reproduce the sheet resistance (section 8) |

Values at temperature, which is the only fair way to compare sets:

| | 750 °C | 850 °C | 900 °C | 1000 °C | 1100 °C |
|---|---|---|---|---|---|
| Injected fraction, this set | 0.20 % | 0.41 % | 0.56 % | 0.97 % | 1.54 % |
| Injected fraction, SUPREM built-in | 0.07 % | 0.12 % | 0.16 % | 0.24 % | 0.34 % |
| Injected fraction, original SUPREM-IV | 0.39 % | 0.68 % | 0.87 % | 1.33 % | 1.92 % |
| C(Si)/C(ox) for boron, this set | | 0.21 | 0.26 | 0.39 | 0.54 |
| C(Si)/C(ox) for boron, SUPREM built-in | | 0.07 | 0.11 | 0.22 | 0.40 |

**The electrical data alone do not pick the OED energy.** In the 1D grid (48 runs) three cards fit equally well. The
published oxidation data decide between them:

| Energy, segregation at 900 °C | 1D score (lower is better) | Interstitial excess at 750 / 850 °C (measured about 24 / 11.5) |
|---|---|---|
| 0.60 eV, 0.28 | 1.37 | 30 / 14 |
| 0.65 eV, 0.26 | 1.39 | 26 / 13 |
| **0.70 eV, 0.26 (used)** | **1.39** | **22 / 12** |
| 0.80 eV, 0.22 (earlier today) | 1.54 | 17 / 10 |

- The abstract of [1] does not state the ambient. We assumed dry oxygen.
- Machala measured an 11 % boron loss under a 6 nm oxide grown at 850 °C. This set gives 10.0 %.
- VT was part of the 1D score, so long-channel VT is **not** an independent check. ID-VG at high drain and ID-VDS are.

## 3. CMOS161 results

L = 0.4 µm, mirrored half devices. Channel profiles and C-V come from 1D columns.

| | NMOS | PMOS |
|---|---|---|
| VT error at 0 / 1 / 2 / 3 V body bias | −3 / +14 / +13 / +11 mV | −19 / −3 / −11 / +9 mV |
| ID-VDS, mean error at gate 1 / 2 / 3 / 4 V | +7 / −2 / +3 / +1 % | +9 / +5 / +9 / +9 % |
| ID-VG at 3.3 V drain, mean error | +12 % | −13 % |
| Junction depth (measured) | about 0.27 µm (0.25) | about 0.29 µm (0.26) |
| Sheet resistance (measured) | 62 Ω/sq (40) | 75 Ω/sq (80) |
| Well dose against the SRP | 1.41x | 1.06x |

**C-V (NMOS gate).** The simulation turns on early, and the gap grows along the rise because the measured curve rises
more gradually:

| Rising side reaches | Measured | Quasi-static simulation | Simulation at 1 MHz | UCB's own fit |
|---|---|---|---|---|
| 2.0 fF/µm² | 0.80 V | 0.67 V | 0.78 V | 0.77 V |
| 2.4 fF/µm² | 0.90 V | 0.72 V | 0.84 V | 0.80 V |
| 2.8 fF/µm² | 1.00 V | 0.77 V | 0.92 V | 0.87 V |

The capacitor is 100 µm long, so at 1 MHz its channel cannot fill fast enough from the source and drain. That would
explain most of the gap, but the report does not give the frequency.

## 4. Blind test 1: RIT Sub-CMOS NMOS, L = 2 µm (John Galt lot F080729)

Same parameter set, nothing refitted. Both simulated flows use the implant this lot really got, as noted in the deck:
boron 2e13 at 35 keV for the p-well instead of BF2 8e12 at 110 keV. The shipped model runs `method fermi`, which has no
OED or TED; the new set runs in a copy switched to `method two.dim`.

| | Measured | Shipped model | New set | New set + traps | New set + traps + fixed charge |
|---|---|---|---|---|---|
| VT | 0.719 V | 0.751 V | 0.583 V | 0.806 V | 0.602 V |
| Gate voltage at 1 nA | 0.330 V | 0.528 V | 0.376 V | 0.511 V | 0.307 V |
| Peak gm | 8.91 µS | 8.20 µS | 9.06 µS | 8.64 µS | 8.66 µS |
| ID-VDS, mean error at gate 2 / 3 / 4 / 5 V | | −13 / −10 / −10 / −10 % | +26 / +11 / +5 / +2 % | not run | +19 / +7 / +2 / 0 % |

- **Interface traps (inferred).** The measured swing is about 120 mV/decade, the simulated one 91 to 103. That difference
  asks for 6 to 9e11 traps per cm² per eV. The deck has none. We used 7e11, set from the slope alone.
- **Traps alone fail.** The slope is right, but the whole curve moves about 175 mV too high.
- **Fixed charge.** RIT's SPICE card for this process lists 3e11 cm⁻². It is a model value, not a measurement on this
  chip. With it the curve is within 42 mV below threshold.
- **Still open:** VT is 117 mV low, and current at 2 V gate is 19 % high. The real device turns on more gradually.
- **What this test cannot decide:** there are no body-bias curves, so oxide charge and channel boron look the same. It
  cannot judge the boron values to better than about 0.1 V.
- **PMOS is no proof either way.** What VT adjust this lot really got is not known (the deck notes a wrong mask).

## 5. Blind test 2: UCB CMOS180, L = 0.3 µm drawn

The wells and the source/drain are fine, so the error is in the short channel:

| | Simulated | Measured |
|---|---|---|
| P-well / n-well dose against CMOS180's own profile | 1.12x / 1.07x | 1 |
| Junction depth, N+ / P+ | 0.25 / 0.26 µm | 0.24 / 0.23 µm |
| Sheet resistance, N+ / P+ | 63 / 76 Ω/sq | 52 / 64 Ω/sq |

With the drawn gate, VT is 39 to 104 mV (NMOS) and 61 to 101 mV (PMOS) low, and ID-VDS at 2 to 4 V gate is 21 to 26 %
and 51 to 61 % high.

**The real gate is probably longer than drawn (inferred).** Two signs of channel length do not depend on mobility:

| Drain shift at 100 nA, 0.05 to 3.3 V | NMOS | PMOS |
|---|---|---|
| CMOS161 measured, drawn 0.4 µm | 48 mV | 46 mV |
| CMOS180 measured, drawn 0.3 µm | 46 mV | 40 mV |
| CMOS180 simulated at 0.3 µm | 121 mV | 121 mV |

The recipes are nearly the same, so a real 0.3 µm channel should show a clearly larger shift. Changing only the gate
length in the simulation gives:

| | NMOS meas. | 0.30 | 0.35 | 0.40 | PMOS meas. | 0.30 | 0.35 | 0.40 |
|---|---|---|---|---|---|---|---|---|
| VT (V) | 0.500 | 0.461 | 0.481 | 0.501 | 0.526 | 0.466 | 0.493 | 0.508 |
| VT step, 1 V body bias (mV) | 161 | 114 | 136 | 153 | 189 | 148 | 172 | 184 |
| Drain shift at 100 nA (mV) | 46 | 121 | 71 | 48 | 40 | 121 | 75 | 52 |
| ID at 1.5 V above VT (µA) | 33.5 | 42.9 | 36.9 | 32.1 | 10.1 | 16.8 | 13.9 | 12.0 |
| ID, gate 2 V, drain 3.04 V (µA) | 438 | 561 | 480 | 412 | 155 | 258 | 203 | 168 |
| ID, gate 3 V, drain 3.04 V (µA) | 839 | 1020 | 917 | 818 | 342 | 504 | 417 | 360 |

- **NMOS:** nine numbers ask for 0.37 to 0.45 µm, median 0.39.
- **PMOS:** six numbers ask for 0.42 to 0.49 µm. The other three (VT, body step, voltage at 10 nA) are not reached at any
  length up to 0.55 µm by extrapolation. At 0.40 µm the currents are still 5 to 21 % high.
- **One gate length does not fit both,** so part of the PMOS error is in the model.
- **Not proven:** the report calls for a microscope check of the poly lines but prints no gate length. Its own suggested
  layout rules give 0.4 µm as the smallest poly. The chip also has 0.35, 0.4, 0.5 and 1 µm transistors, so a mislabelled
  device is possible too.
- **Not run at 0.35 and 0.40 µm:** body bias above 1 V, and ID-VDS at 1 and 4 V gate.

## 6. Program errors found on the way

All are fixed on `release/v0.4`, not pushed. Each has a regression test, except the poly one.

| Error | Effect | Commit |
|---|---|---|
| Oxide at rest and growing oxide took up the wrong amount of dopant; mesh rebuilds changed the dose | An extension lost 42 % of its boron instead of about 6 %. Boron segregation had been fitted to this error | `3e853db`, `8c6ee61`, `2d9c932` (earlier session) |
| The device mesh stopped its rows under the gate too early | Current off by up to 60 %, VT by 17 mV, between meshes of the same device | `bdce2b4` |
| `plus.n` damage was also put into the poly gate | Wrong TED near the gate | `bdce2b4` |
| A temperature change between `continue` cards released a false burst of interstitials | 16 times equilibrium at 1100 °C. The Sub-CMOS well went to 2.28 µm instead of 1.90 µm | `b5d7765` |
| A nitrogen step after an oxidation still saw a growing oxide in half of each time step, once poly is on the wafer | The Sub-CMOS run stopped with "diffusion retry budget exhausted" in its last cool-down | `29f295f` |

- **The last one looked like a bad mesh but was not.** The same mesh ran without trouble in a new process, and no mesh
  edge changed during the stall. CMOS161 and CMOS180 never hit it.
- **Still open:** a LOCOS step with `method viscous` can fail at time 0 in a 20 nm wide column that lies fully under
  nitride. In such columns use `method vertical` for that step.

**Use the right build.** The installed Open TCAD is from 22 December and has none of these fixes. The recalibrated deck
only means something with `suprem4/build/latest`.

## 7. Traps in the measured data

- **VT definitions differ.** RIT's 0.75 V is where the tangent crosses zero. Our VT also subtracts VD/2, so the
  like-for-like value is 0.70 V. Extract VT the same way from both curves, or compare the curves.
- **UCB's devices differ from each other.** Its two measured 0.4 µm NMOS curves are 65 to 70 mV apart. No fit can match
  both, and most of the 3.3 V drain mismatch is this.
- **UCB's VT plot reads higher than its own curves.** With our extraction the CMOS161 curves give 42 to 50 mV less
  (NMOS) and 10 to 40 mV less (PMOS) than the plot.
- **The CMOS161 p-well SRP probably reads low.** The same implant and drive-in in CMOS180 fits within 12 %, the n-wells
  within 7 %, and UCB's own TSUPREM4 profile is 50 % above the CMOS161 SRP. Do not tune the well to it.
- **CMOS180's Table 6 disagrees with its own figures.** Its body-effect values are 0.18 and 0.14 where Fig. 5 gives 0.35
  and 0.41, and its PMOS gain of 69 µA/V² is about 18 to 20 from the curve. Use the curves.
- **UCB's two 0.4 µm PMOS devices differ by 14 to 24 %** in current at the same bias (3.3 V drain, 1 to 3 V gate, Fig. 11
  against Fig. 17). The simulation lies between them at 2 and 3 V gate, so neither figure alone can judge the drive current.
- **UCB's oxide charge is a blanket-monitor value** (surface charge analyzer, before gate and sinter). CMOS161: 9e10 cm⁻².
- **CMOS150's surface doping in Table 13 was calculated with a 30 nm oxide** instead of 20 nm, so it is 2.25 times too low.
- **Best VT data in CMOS161:** Figs. 19 and 20, medians of 185 devices, with two VT implant doses.

## 8. Open points

| Point | Simulated | Measured | What we know |
|---|---|---|---|
| PMOS current at low drain voltage | 19 % high (CMOS161), 17 % (CMOS180 at 0.40 µm) | | Behaves like 200 to 600 Ω of missing series resistance. Section 13 |
| Interface scattering charge `NINT` | 9.5e11 for CMOS161 and Sub-CMOS | about 1e10 for CMOS150 NMOS | Effective fit value. What it stands in for is not known. Section 12 |
| CMOS150 PMOS in saturation, L = 1.2 µm | 25 % low | | Not mobility or saturation velocity alone. Section 13 |
| CMOS180 real gate length | | not reported | Inferred 0.39 µm (NMOS). UCB's SEM photos show nominal 0.6 µm lines at 0.65 to 0.75 µm; the same offset gives about 0.39 µm. No photo of the 0.3 µm gate itself |
| Sub-CMOS turn-on | VT 117 mV low | 0.719 V | Too sharp near threshold, even with uniform traps |
| N+ sheet resistance | 62 / 63 Ω/sq | 40 / 52 Ω/sq | Too high in both UCB processes: phosphorus activation |
| NMOS VT step, 4e12 to 6e12 implant | 182 mV | 222 mV | The whole grid gives 178 to 197 mV, so OED and segregation cannot fix it |
| PMOS VT split between UCB's wafers | about 10 mV | 64 mV | Seen before the final card; not studied |
| C-V turn-on | 0.13 to 0.23 V early | | Mostly gone if measured at 1 MHz |
| OED in steam | about 6 times the dry excess | | Published work gives roughly the square root of the growth rate. A factor of 0.4 raised the Sub-CMOS 1D VT by about 45 mV. Needs measured steam data |
| PMOS VT at 3 V body bias, long channel (1D) | 52 mV low | 1.158 V | Closed: most likely the plot, not the model (section 12) |
| Channel width under the field oxide | about 1.4 µm of 2.5 µm (width cross-section) | lost width 0.06 (NMOS), 0.29 µm (PMOS), fitted by UCB | The simulated field oxide reaches much further in. Does not affect the 2D results, which use the full 2.5 µm. Not studied |

**Not done with the new set:** 1 and 2 µm CMOS161 devices, a full-width Wafer Fab run, the example report and website
figures, `ucbcmos161_3d`, and the STI version of CMOS180.

**Not converted:** SUPREM's built-in defaults, `ucbcmos161_3d`, both CMOS180 decks, RIT 100 nm and RIT NPN still use the
old OED and segregation. `ucbcmos161_3d` and the two CMOS180 decks also change temperature between `continue` cards, so
`b5d7765` changes their results by an amount we have not measured.

## 9. Ruled out

| Idea | Result |
|---|---|
| LDD implant damage sets the NMOS VT | 0 to 3 times the damage moves it 5 mV |
| Narrow width (2.5 µm) | 1 to 11 mV |
| Channeling tail of the BF2 VT implant | About 30 times too small |
| Screen oxide thickness | 7 mV per nm, but the step between the two doses stays the same. UCB measured 20 nm, we have 19.4 |
| Different VT extraction explains the NMOS gap | No. The same method on both curves still left 68 mV at that stage |
| PMOS body effect as a shared model error (CMOS161 and CMOS150) | No. Two different causes, both within the data's uncertainty (section 12) |
| Raising the CMOS161 charge to UCB's 9e10 | Helps the long-channel PMOS, but doubles the VT error at 0.4 µm (section 12) |
| Boron trapped at the oxide as the cause of the PMOS excess | Moves VT by 0.3 V or more; weaker traps still cost 70 to 230 mV (section 13) |
| One common doping error behind both blind tests | Not supported: the signs differ (slope in Sub-CMOS, channel length in CMOS180) |

## 10. Working method

- **1D first.** A channel column takes about 50 s and a source/drain column about 15 s. The 48-run grid was done six at a time.
  Do not trust 1D absolute VT for Sub-CMOS: it read 30 to 50 mV above Genius.
- **Then half a 0.4 µm device, mirrored.** It matches the full device within 1 mV and 1.1 %, in less than half the time:
  6 to 11 minutes for the process, 10 to 20 for the curves.
- **Restart from a saved step** when only the gate or later steps change.
- **Check the device mesh before believing a current.** Rows must reach about 24 nm under the gate, and two process meshes
  of the same device must agree. Ours agree within about 1.4 mV and 2 %. Finer columns still move VT by 4 mV.
- **Do not use a tight point limit.** At 12,000 points a late rebuild moves channel boron. The deck uses 20,000 with `keep.grid`.
- **Change temperature with a ramp** (`t.final=`), not with steps.
- **Compare processes with each other,** not only with the simulation. That is what exposed the CMOS180 gate length and
  the CMOS161 p-well SRP.

## 11. Corrections to earlier statements

Some of these are in earlier messages, commits or notes:

- *"Sub-CMOS ID-VDS is −2 and −6 % at 4 and 5 V gate."* It is +5 and +2 %. The script scored a drain voltage where RIT's
  curves have no data. The shipped model's −16 and −17 % are really −10 and −10 %.
- *"The new set fits Sub-CMOS better than the shipped model."* Not proven: better below threshold and at high gate
  voltage, worse in VT.
- *"A longer gate cannot explain CMOS180."* That used currents only. Drain shift and body effect say it can for the NMOS.
- *"CMOS180 has no measured I-V curves."* It has (Figs. 5 to 7).
- *"The p-well is 30 % high."* By dose it is 41 %.
- *"C-V is only 0.02 V early at 1 MHz."* True at 2.0 fF/µm², but 0.06 to 0.09 V higher up.
- *"PMOS drive current is 5 to 9 % high in CMOS161."* That is an average over the drain sweep. At 2 to 4 V gate it is
  19 % high up to 0.5 V drain and 4 % high from 2 V up.
- *"Channel mobility is not the cause: 64 cm²/Vs simulated at 2 µm, 66 in Table 8."* (commit `1b50a99`) That compared two
  different gate lengths. The like-for-like comparison is in section 13.
- *"A boron trap at the oxide is a possible cause of the PMOS excess."* (same commit) Ruled out, section 13.
- *"P-LDD BF₂ 5e13 in two halves"* (comment in `process.in`). UCB implanted 5e13 twice, 1e14 in total. The cards are right,
  the comment is not.
- The 2 µm NMOS VT values from the "remeshing off" run in the TED handoff come from a device mesh with the row error of
  section 6. Do not use them as a reference.

## 12. Second process: UCB 1.3 µm CMOS (lots 58 to 61 and CMOS150)

Chosen because five lots ran nearly the same recipe, so the lot-to-lot spread is a real error bar. It has no LDD and no
silicide, and boron sets VT in both channels. Sources: Baseline Reports II and III and UCB's online run cards [6, 7]. There
is no C-V curve, so it cannot meet the four-curve test alone. A 1D column takes 50 to 80 s, a restarted one 10 to 30 s.

**1D blind test**, CMOS161 set unchanged, CMOS150 at L = 5 µm. VT error in mV at 0 / 1 / 2 / 3 V body bias:

| Gate oxide, interface charge | NMOS | PMOS |
|---|---|---|
| 20 nm, 3e10 cm⁻² (assumed) | −1 / −17 / −40 / −59 | −61 / −148 / −146 / −151 |
| 20 nm, 1.1e11 (UCB's monitor value) | −75 / −91 / −114 / −133 | −22 / −73 / −71 / −77 |
| 21 nm, 1.1e11 | −36 / −32 / −41 / −48 | −29 / −74 / −64 / −63 |

- UCB reports 20 nm from C-V and 17 to 23 nm on its monitor wafers. One nm moves NMOS VT by 42 to 89 mV.
- Long-channel VT differs between lots by about 110 mV (NMOS) and 170 mV (PMOS, without lot 60, which is far off).
- N-well sheet resistance: 1,597 Ω/sq against 1,460 measured (all lots 1,390 to 1,590).
- The spreading-resistance profile of the N-channel cannot be right near the surface: on its own it gives a VT of 0.46 V,
  and 0.82 V was measured.

**PMOS body effect: no model error found.**
- **CMOS161:** only the 3 V point is off (52 mV). At L = 0.4 µm UCB's VT plot reads 18 to 46 mV above UCB's own curves, most at
  3 V. The 2 to 3 V step also shrinks from 146 mV at 2 µm to 118 mV at 0.8 µm; the simulation gives 115 mV at 2 µm.
- **CMOS150:** the measured VTs need 9 to 17 % less boron in the channel, which is within the lot spread. This PMOS conducts
  below the surface, so its first body step depends on the mobility law used to extract VT: 186 or 228 mV (measured 272 mV).

**Interface charge in CMOS161: keep 1e10.** Effect at L = 0.4 µm, from the stored curves with the gate voltage shifted by
q·ΔQf/Cox (at 1e10 this reproduces section 3):

| rms error | 1e10 (now) | 5e10 | 9e10 (UCB) |
|---|---|---|---|
| VT, NMOS / PMOS | 11 / 12 mV | 9 / 13 mV | 22 / 26 mV |
| ID-VDS, NMOS / PMOS | 4.0 / 7.9 % | 5.5 / 6.7 % | 7.3 / 5.6 % |

**OED energy and segregation.** Long-channel VT of both processes together, at UCB's charges and 21 nm for CMOS150:

| Energy, segregation at 900 °C | rms VT error |
|---|---|
| 0.90 eV, 0.22 | 34 mV |
| **0.70 eV, 0.26 (used)** | **40 mV** |
| 0.70 eV, 0.30 | 55 mV |
| 0.90 eV, 0.30 | 70 mV |

This speaks against 0.30, though mostly through the CMOS150 PMOS with its large lot spread. The first two are too close to
separate; the oxidation data of section 2 still favor 0.70 eV.

**Mobility: one value of `NINT` does not fit all processes.** The mobility model (IALM) has an interface scattering charge,
`NINT` = 9.5e11 cm⁻², fitted to CMOS161 and Sub-CMOS. With screening practically off (`CSCRN.COUL` = 1e20) it caps electron
mobility at the surface near `D1N.COUL`/`NINT` = 210 cm²/Vs. Only this value changed:

| `NINT` | CMOS150 NMOS, L = 1.2 µm, mobility at 50 mV (measured 412 to 423) | CMOS150 NMOS ID-VDS, gate 3 and 5 V | CMOS161, L = 0.4 µm, gain K, NMOS / PMOS (measured 69.9 / 29.2) |
|---|---|---|---|
| 9.5e11 (now) | 225 to 228 cm²/Vs | 30 to 42 % low | 68.8 / 28.8 µA/V² |
| 4e11 | 303 to 308 | not run | not run |
| 1e10 | 424 to 430 | **−6 to +8 %** | 133.2 / 42.3 |

- **UCB's measured fixed charge does not explain the difference:** 9e10 (CMOS161) and 1.1e11 cm⁻² (CMOS150).
- **The swing gives no sign of traps either:** 88 mV/decade simulated without traps in the CMOS161 NMOS, 85 measured; 99 against
  97 in CMOS150. Traps close to the band edge would not show in the swing, so they are not excluded.
- So `NINT` stands in for something we have not identified (inferred). Until then CMOS150 currents need their own value,
  and a new process cannot be predicted from the model.
- **Caveat:** Table 13 lists a mobility of 242 for this NMOS. That disagrees with UCB's Fig. 18 (390 to 440) and with the gain in
  the same table (K′ = 30, at least 348 cm²/Vs), which Fig. 17 reproduces.

## 13. PMOS current: looks like missing series resistance

Stored 0.4 µm curves, W = 2.5 µm, CMOS180 simulated at L = 0.40 µm. Mean error of ID-VDS:

| | Drain up to 0.5 V | Drain 2 V and up |
|---|---|---|
| CMOS161 PMOS, gate 2 to 4 V | +19 % | +4 % |
| CMOS180 PMOS, gate 2 to 3 V | +17 % | +6 % |
| CMOS161 NMOS, gate 2 to 4 V | +2 % | +1 % |
| CMOS180 NMOS, gate 2 to 3 V | −3 % | −5 % |

**One fixed extra resistance** (source plus drain) fits the PMOS better than a narrower channel does:

| Measured curves | Extra resistance, PMOS | rms error before / after | Extra resistance, NMOS |
|---|---|---|---|
| CMOS161 ID-VDS (Fig. 17) | 575 Ω | 14.0 / 4.6 % | 26 Ω |
| CMOS180 ID-VDS | 602 Ω | 12.7 / 3.0 % | −63 Ω |
| CMOS161 ID-VG at 50 mV (Fig. 15) | 253 Ω | 4.5 / 0.3 % | 142 Ω |
| CMOS161 ID-VG at 50 mV (Fig. 11/12) | 192 Ω | 5.1 / 1.5 % | 152 Ω |

- The value depends on the measured device: 200 to 600 Ω for the PMOS. It also depends on the assumed CMOS180 gate length.
- 250 Ω would improve every PMOS set except ID-VG at 3.3 V drain (Fig. 11), which goes from −14 to −16 %.

**Checked and not the cause:**

| Suspect | Result |
|---|---|
| Channel mobility at moderate gate voltage | UCB's gain factor K, same device and method: 28.8 µA/V² simulated, 29.2 from Fig. 15, 28 in Table 8 (NMOS 68.8 / 69.9 / 68). This does not test how fast mobility falls at high gate voltage |
| Metal contact resistance | The decks use UCB's measured values. CMOS180's contacts are far better, the excess is the same |
| Extension implant dose | UCB's run cards confirm 5e13 twice |
| BF₂ stopped in the gate oxide | 69 % reaches the silicon; a hand estimate gives 60 to 71 % |
| Spacer width | Ours are 350 to 380 nm. UCB's CMOS180 photo shows 238 nm, which would lower the resistance |
| Narrower PMOS channel | The simulated widths of NMOS and PMOS differ by 0.05 µm; a width factor fits worse |
| Boron moving faster in the spacer oxide | 300 times faster raises the extension only from 1,500 to 1,641 Ω/sq |

**Boron trapped at the silicon/oxide interface: ruled out.** Kohli [8] writes that it is not uncommon for 50 % of a shallow
implant to be trapped there and inactive, and SUPREM supports it (`boron silicon trap.max=`). In a 1D column of the extension
it has the right size. But the same trap takes the channel boron too (1D columns, trap active from the first step, other trap
parameters as for phosphorus):

| Trap density, binding strength | Extension sheet resistance | CMOS161 NMOS VT error, 0 / 3 V body bias | CMOS150 NMOS / PMOS VT error, 0 V |
|---|---|---|---|
| none (now) | 1,500 Ω/sq | 0 / −13 mV | −1 / −61 mV |
| 1e13 cm⁻², as phosphorus | 1,661 Ω/sq | −310 / −580 mV | −358 / +593 mV |
| 3e13 cm⁻², as phosphorus | 2,131 Ω/sq | −317 / −592 mV | −362 / +595 mV |
| 1e14 cm⁻², as phosphorus | 3,104 Ω/sq | −318 / −593 mV | −363 / +595 mV |
| 1e14 cm⁻², 0.1 of that | 2,330 Ω/sq | −232 / −433 mV | not run |
| 1e14 cm⁻², 0.03 | 1,781 Ω/sq | −144 / −273 mV | not run |
| 1e14 cm⁻², 0.01 | 1,586 Ω/sq | −70 / −141 mV | not run |

No setting raises the extension enough and spares the channel.

**CMOS150 transistor at L = 1.2 µm: does not settle it.** W = 10 µm, no silicide, no LDD. If silicide or the extension causes the
excess, it should be absent here. Set-up: half device from the gate oxide on, channel and wells from the 1D columns (no 2D
well growth), 20 nm oxide, 3e10 cm⁻², gate 1.23 µm. Source/drain damage was set to UCB's junction depths (`plus.n` 0.14 for
P+ instead of 0.05; N+ came out 226 nm deep, UCB has 170), so this is not a blind test of the source/drain. Simulated
over measured (Figs. 17 and 18), at equal gate drive, set unchanged:

| | ID-VG at 50 mV, 0.5 to 1.5 V drive | ID-VDS, drain up to 0.5 V | Drain 2 V and up |
|---|---|---|---|
| PMOS | 1.06 to 0.96 | −6 % | −25 % |
| NMOS (control) | 0.53 to 0.55 (to 1.0 V) | −41 % | −35 % |

- **No excess at low drain voltage in the PMOS.** That fits silicide or LDD resistance as the cause in CMOS161.
- **But the PMOS is 25 % low in saturation**, and its measured current rises about twice as fast with drain voltage. Until that is
  understood the low-drain result is not a clean zero: a fit gives −139 Ω, or +329 Ω if the current level is also free.
- **The device is a weak detector.** 200 to 600 Ω at W = 2.5 µm would change its low-drain current by only 4 to 10 %.
- **Mobility parameters do not close the saturation gap.** At 5 V gate it goes from −25 % to −21 % with `NINT` 1e10 and to −17 %
  with the older, higher hole saturation velocity (`VSATP0` 2.4e7). Low drain voltage stays between −6 and 0 %.
- **The NMOS was off for another reason:** the mobility model, section 12.

**Still possible (inferred):**
- **Silicide to P+ silicon.** The silicide takes up boron, which raises the resistance of this interface. The decks do not model
  it. A patent (US 5,166,770) gives about 1e-5 Ω·cm² for TiSi₂ on P+, which would add about 400 Ω at W = 2.5 µm. It gives
  the same value for phosphorus-doped N+, and the NMOS drain curves show no such excess, which speaks against it.
- **Hole mobility falling too slowly at high gate voltage.** This would look the same as missing resistance.

## 14. Files

Runs and scripts are in `~/.cache/open-tcad-ucb161-recal/` (5.4 GB, on this machine only): `py/` scripts, `v/` runs,
`c180/` and `pwell/` digitized profiles and curves. Run the scripts from `py/` with
`~/.cache/open-tcad-lateral-trial/install/venv/bin/python`.

| Script | Does |
|---|---|
| `recal3.py`, `recal3b.py`, `rank3.py` | 1D grid and its ranking |
| `half3.py n\|p E m` | Half 0.4 µm CMOS161 device with a given OED energy and segregation |
| `fourplots.py`, `siteplots.py` | SRP, C-V, ID-VG and ID-VDS plots |
| `half180.py n\|p`, `score180.py` | CMOS180 at the drawn gate |
| `gl180.py n\|p L`, `scoreL.py`, `modelfree.py` | CMOS180 at other gate lengths; UCB's two processes compared without simulation |
| `subr3.py`, `subgen.py`, `subqf.py`, `subscore.py` | Sub-CMOS process, Genius, Genius with traps and charge, scores |
| `cvfreq.py`, `pwell.py`, `leff.py` | C-V with channel fill time; p-well by depth; metallurgical channel length |
| `c150.py`, `c150_var.py`, `c150_score.py` | CMOS150 1D columns, variants, scores. Data and run cards in `c150/` |
| `pb_joint.py`, `pb_inv.py`, `pb_shift04.py` | Both processes together; boron the measured VTs need; charge as a gate shift |
| `pd_fit.py`, `pd_meas.py`, `pd_250.py` | Width or resistance fit; UCB's figures against each other; a given resistance on every curve |
| `pd_ext.py`, `pd_ldd.py`, `pd_col.py`, `pd_trap.py` | Extension sheet resistance, its dose by step, and a 5 s 1D column of it without and with a boron trap |
| `tr_ch.py 161\|150`, `tr_weak.py` | Boron trap in the channel columns; weaker traps |
| `c150_2d.py n\|p`, `c150_csv.py`, `c150_dev.py`, `c150_part.py` | CMOS150 transistor at L = 1.2 µm, UCB's Figs. 17 and 18 as data, comparison |
| `c150_nint.py`, `c150_sat.py`, `c161_nint.py`, `c150_t13.py` | Other mobility parameters, one curve per run (1.5 to 4 minutes); UCB's own definitions |

Figures and data for the website, CMOS161 only, not live: `suprem4/experiments/ucb161_recal_20261223/website/` (ignored by Git).

## References

1. M. S. Carroll and J. C. Sturm, *MRS Proc.* 610, B4.10 (2000). [doi:10.1557/PROC-610-B4.10](https://doi.org/10.1557/PROC-610-B4.10). Abstract only.
2. C. Machala et al., SISPAD 1997, p. 141.
3. M. E. Law et al., *J. Appl. Phys.* 84, 3555 (1998): interstitial injection against oxidation rate.
4. R. B. Fair and J. C. C. Tsai, *J. Electrochem. Soc.* 125, 2050 (1978): boron segregation.
5. UC Berkeley Microlab baseline reports for CMOS161 (UCB/ERL M05/15, 2005) and CMOS180.
6. UC Berkeley Microlab baseline reports for the 1.3 µm process: Report II (UCB/ERL M00/61, lots 58 to 60) and Report III (CMOS150).
7. UC Berkeley run cards and SEM photos: [nanolab.berkeley.edu/public/process/baseline](https://nanolab.berkeley.edu/public/process/baseline/baseline.shtml).
8. P. Kohli, PhD thesis, University of Texas at Austin (2003): boron lost from shallow extensions at the oxide.
