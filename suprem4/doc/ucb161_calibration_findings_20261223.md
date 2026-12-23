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
- **The mobility model is now one set for all processes** (section 14, evening of 2026-12-23): the published roughness constants,
  and one scattering charge per process. The old charge, 9.5e11, stood in for series resistance and lost width that the decks
  left out. Sections 12 and 13 were written before this; where they disagree, section 14 is right.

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
- **SEM photos of this run (5 October 2007) [7]:** UCB marked four poly line widths, 648, 674, 700 and 751 nm. One photo is
  labelled "0.6 µm lines"; the other has no label, and we assume the same size. On average the lines are 0.09 µm too wide,
  which would make a 0.30 µm gate 0.39 µm (0.35 to 0.45 over the four). A wide line affects NMOS and PMOS alike.
- **Against it:** UCB's SPICE model gives the CMOS161 NMOS a longer channel than we simulate (section 14). If that carried over,
  the CMOS180 NMOS gate would come out at 0.28 to 0.31 µm. CMOS170, with the same LDD, does not show the long channel.
- **In the deck since the evening of 2026-12-23:** 0.40 µm for both transistors (`grow=0.05` on the POLY mask, the layout stays as
  drawn), with CMOS161's series resistance and electrical width. Results in section 14.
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
| CMOS161 NMOS channel length | 0.33 µm under a 0.4 µm gate | 0.50 µm (UCB's SPICE card) | Leaves the linear current 10 to 20 % high. CMOS170, with the same LDD recipe, has 0.34 µm. Section 14 |
| Series resistance beyond the contacts, CMOS161 | none in the process | about 470 Ω (NMOS), 530 Ω (PMOS) | In the deck as `contact_res`. The cause is not known; silicide to silicon is the guess. Section 14 |
| CMOS150 PMOS in saturation, L = 1.2 µm | 25 % low | | Not mobility or saturation velocity alone. Section 13 |
| CMOS180 real gate length | | not reported | Inferred 0.39 µm (NMOS). UCB's SEM photos show nominal 0.6 µm lines at 0.65 to 0.75 µm; the same offset gives about 0.39 µm. No photo of the 0.3 µm gate itself. The deck uses 0.40 µm |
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

**Converted in the evening of 2026-12-23, but not rerun or validated:** all example decks now carry the new constants. Whether
each deck gets better or worse is not known.

| Decks | What they got |
|---|---|
| `ucbcmos161_3d` | The whole CMOS161 set; its process and model cards are identical to `ucbcmos161` |
| `ucbcmos180`, `ucbcmos180_sti` | The whole CMOS161 set (OED, segregation, phosphorus trap, `plus.n`, TED, activation), as in the blind test. The STI flow has never run with it |
| `rit_advcmos100` | OED and segregation. No implant damage or clusters |
| `rit_npn1991` | OED (without effect under `method fermi`) and segregation. Its own fit to the measured gain was made with the old segregation |
| `rit_pmos150`, `rit_subcmos2014`, `rit_advcmos2014`, `rit_siog_tft`, and the three 3D decks | Segregation. They use the Fermi model or the 3D engine, which have no OED |

SUPREM's built-in defaults and `calibrated_2026.mod`, which new decks start from, still hold the old values.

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
- *"`NINT` must be 9.5e11 for CMOS161"* and *"what it stands in for is not known"* (sections 8 and 12 of the first version). It stood in
  for series resistance and lost width, section 14.
- *"The PMOS excess fits a fixed resistance, the NMOS needs none"* (section 13). That was with the old mobility. With the published one
  both need about the same, 470 and 530 Ω beyond the contacts.
- *"The N-channel is 0.16 µm longer than simulated."* Said too firmly in messages: 0.05 to 0.07 µm at a charge of 2.1e11, 0.16 to 0.18 µm
  from the length series alone.
- *"Sub-CMOS needs 7.5e11 and 1440 Ω."* That was a variant with interface traps. As shipped it is 8e11 and 1390 Ω.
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

## 14. Mobility: published constants, one charge per process

Done in the evening of 2026-12-23, after sections 12 and 13.

### Why

`NINT` 9.5e11 fitted CMOS161 and Sub-CMOS but left the CMOS150 NMOS 45 % low. On 2026-12-21 (commit `daa37cb`) the surface
roughness had also been made about three times stronger than published, to fit Fig. 17 of the CMOS161 report. Both changes were
fitted to short, narrow transistors. Series resistance and lost width lower the current there in the same way as a poor mobility,
so the mobility had taken over their part.

### What the measurements say without a simulation

The CMOS161 report has curves at six gate lengths and two widths (Appendix E), and UCB's own BSIM3 model (Appendix F). Neither had
been used. UCB's model reproduces the measured linear resistance within 8 % (NMOS) and 4 % (PMOS).

| CMOS161, 0.4 µm gate, W = 2.5 µm | NMOS | PMOS |
|---|---|---|
| Electrical channel, UCB's model (`LINT` −0.049 / +0.041 µm) | 0.50 µm | 0.32 µm |
| Electrical channel, our fit to the length series | 0.49 ± 0.03 µm | 0.34 ± 0.02 µm |
| Channel in our simulation (junction to junction) | 0.33 µm | 0.30 µm |
| Series resistance, UCB's model | 704 Ω | about 950 Ω |
| Series resistance, our fit to the length series | 600 ± 290 Ω | 850 ± 110 Ω |
| Lost width, UCB's model / our fit to W = 5 and 2.5 µm | 0.12 / 0.21 µm | 0.59 / 0.43 µm |

- **UCB's Table 8 lost a minus sign.** It prints the NMOS "Delta L" as 0.048 µm; the model card has −0.049 µm. The channel is
  longer than the gate, not shorter. Table 8 quotes `LINT` and `WINT`, which count one side only.
- **CMOS170 has the same LDD recipe and no long channel:** `LINT` +0.030 µm, a 0.34 µm channel, as in our simulation. So the long
  CMOS161 NMOS channel belongs to that lot. We did not tune the arsenic to it.

### Joint fit

1D copy of the mobility model on the simulated channel profiles, linear region, CMOS150 (NMOS), CMOS161 and CMOS170, one charge
per process shared by NMOS and PMOS, widths from the measured pairs. For CMOS161 and CMOS170 the data are slopes of resistance
against length, which contain no series resistance.

| Set | rms error |
|---|---|
| As shipped (strong roughness, charge 9.5e11) | 44 % |
| Published roughness, charge 9.5e11 | 40 % |
| Strong roughness, best charge per process | 14 % |
| **Published roughness, best charge per process** | **7 %** |
| Fitted roughness, best charge | 9 % |
| Fitted roughness and phonon terms, best charge | 6.5 % |

The charge was the main error. Fitting the roughness gains nothing over the published values, and on the universal mobility
curve [9], which was not in the fit, the published set is as good as the fitted ones for electrons and better for holes. So the
constants stay as published [10].

| Process | Charge (`NINT`) | From |
|---|---|---|
| CMOS150, 1.3 µm | 2e10 cm⁻² | L = 1.2 µm transistor |
| CMOS161 | 2e11 | length series, and the L = 0.4 µm curves |
| CMOS170 | about 0 (up to 6e10) | length series; depends on one pair of widths |
| Sub-CMOS | 8e11 (7.3 to 8.9e11) | L = 2 µm transistor, together with 1390 Ω of series resistance |

### What was changed

- **Genius defaults** (`Si_mob_IALM.cc`): `DN.LUC` 1.15e18 → 3.58e18, `DP.LUC` 1.5e15 → 4.1e15, `NINT` 9.5e11 → 2e11. The rebuilt
  library gives exactly the currents of the same values set in the input file.
- **`nint=` on the `physics` card:** the charge of a process, in the Genius files, the Wafer Fab form and for 3D wafers. Not set,
  Genius's default applies.
- **CMOS161 deck** (and `ucbcmos161_3d`): `nint=2e11`; `contact_res` 198 → 718 Ω·µm (NMOS) and 40 → 577 (PMOS), the measured
  contact plus what the linear region still lacks at every gate voltage; plots at the electrical widths, 2.29 and 2.07 µm.
- **Sub-CMOS deck:** `nint=8e11`, `contact_res` 2000 → 2800 Ω·µm.

### Checked and rejected

- **A weak N-LDD.** The simulated extension is 640 Ω/sq and everything outside the gate adds 206 Ω, the same at all gate voltages.
  Several times that would be needed.
- **LDD implanted from one side only.** UCB's run sheet writes the halves as "+7° at 0°" and "−7° at 180°", which taken literally is the
  same direction twice. A shadowed edge moves the arsenic from 34 to 4 nm under the gate, but a one-sided device closes only a third
  of the NMOS gap and makes the PMOS worse.
- **Different charges for the NMOS and the PMOS of one process.** Not needed: 2.1e11 comes out of both length series.

### Results in Genius

Linear region at 50 mV, simulated over measured at equal gate drive:

| Device | Before | After |
|---|---|---|
| CMOS150 NMOS | −47 to −45 % | −1 to +3 % |
| CMOS150 PMOS | −3 to +6 % | +2 to +12 % |
| CMOS161 PMOS | −10 to +4 % | −2 to 0 % |
| CMOS161 NMOS | −12 to +8 % | +10 to +20 % |

**What got worse: low gate voltages in CMOS161.** The table above is at equal gate drive. At equal gate voltage the simulated threshold
counts too, and it is lower than in the devices of Appendix E (NMOS 0.610 against 0.687 V, PMOS 0.522 against 0.597 V):

| Linear current at gate voltage | 1.0 V | 1.2 V | 1.5 V | 2.0 V |
|---|---|---|---|---|
| NMOS before / after | +7 / +49 % | +1 / +31 % | +3 / +22 % | +9 / +15 % |
| PMOS before / after | +8 / +18 % | +3 / +10 % | +3 / +5 % | +6 / +2 % |

The NMOS drain curve at 1 V gate goes from 5 to 9 % high to 43 to 55 % high. The old charge had hidden the threshold error and the
channel length together. Both are now visible and still have to be explained.

UCB's gain factor K (peak transconductance, drawn W and L, in µA/V²):

| | Before | After | Table 8 | Appendix E device |
|---|---|---|---|---|
| NMOS | 69.3 | 94.0 | 68 | 84 |
| PMOS | 28.9 | 31.9 | 28 | 34 |

The two measured columns are different transistors, and their spread is a real error bar. The Appendix E values come from digitized curves.

**UCB's own channel length and resistance explain more than the excess.** Put into the simulated curves by calculation (NMOS 0.498 µm
and 704 Ω, PMOS 0.318 µm and 950 Ω), they turn the NMOS from 10 to 18 % high into 15 to 20 % low, and the PMOS from 0 to 1 % low
into 11 to 14 % low. So if UCB's values are right, the CMOS161 charge is below 2e11, for both transistors.

**John Galt NMOS (RIT lot F080729), L/W = 2/4 µm,** on the wafer with that lot's own p-well implant (section 4). VT is 0.58 V
simulated and 0.72 V measured, before and after. The charge and the resistance were fitted to the linear curve, so only the drain
curves test anything, and they got slightly worse. Simulated over measured at 0.5 V drain and above:

| Gate voltage | 2 V | 3 V | 4 V | 5 V |
|---|---|---|---|---|
| Before (9.5e11, 2000 Ω·µm) | +25 to +28 % | +2 to +15 % | −1 to +8 % | −3 to +5 % |
| After (8e11, 2800 Ω·µm) | +32 to +35 % | +4 to +20 % | +1 to +13 % | 0 to +10 % |

Do not compare the 2014 deck (`decks/rit_subcmos2014`) itself with this lot: it has another p-well implant (BF2 8e12 instead of
B 2e13) and a PMOS threshold implant that the lot did not get. That was done by mistake on 2026-12-23 and thrown away.

**CMOS180, nothing fitted to it** (charge, lost width and extra resistance of CMOS161 carried over):

| | NMOS | PMOS |
|---|---|---|
| 0.30 µm gate, old mobility | +25 to +33 % | +64 to +69 % |
| 0.30 µm gate, new defaults | +91 to +98 % | +104 to +124 % |
| 0.40 µm gate, new mobility and charge only | +47 to +53 % | +53 to +58 % |
| 0.40 µm gate, with CMOS161's width and resistance, by calculation | −8 to +9 % | +8 to +22 % |
| **The deck now, run through the whole process and Genius** | **−7 to +11 %** | **+9 to +22 %** |

Only the first two rows are blind: the 0.40 µm gate was chosen because it fits better. The new mobility must not be used without
the resistance and the width. The best gate lengths are 0.41 µm (NMOS) and 0.47 µm (PMOS); the curves fix only the electrical
channel, about 0.35 µm for both.

The deck as it is now (0.40 µm gate, `contact_res` 540 / 546, widths 2.29 / 2.07 µm), against UCB's curves:

| | NMOS simulated | measured | PMOS simulated | measured |
|---|---|---|---|---|
| VT at 0, 1, 2, 3 V body bias (V) | 0.475, 0.631, 0.685, 0.719 | 0.500, 0.662, 0.723, 0.752 | 0.498, 0.686, 0.767, 0.798 | 0.526, 0.715, 0.785, 0.810 |
| Drain shift at 100 nA (mV) | 46 | 46 | 49 | 40 |
| Subthreshold swing at 50 mV (mV/dec) | 83 | 80 | 86 | 85 |
| Mean ID-VDS error at 1, 2, 3, 4 V gate (%) | +19, +2, −4, −7 | | +28, +7, +4, +2 | |

- **What still misses:** VT is 25 to 38 mV low (NMOS) and 12 to 29 mV low (PMOS), which shows as the large error at a 1 V gate. Table 6
  quotes 0.54 and −0.55 V, more than UCB's own Fig. 5 gives (section 7). The PMOS linear
  current stays 9 to 22 % high. Up to 0.5 V drain the NMOS is 9 to 16 % low at 3 and 4 V gate, so
  CMOS161's resistance may be a little too high for it.
- **`decks/ucbcmos180_sti` is unchanged:** 0.30 µm gate, no series resistance. The measured curves belong to the LOCOS wafers.

### Still open

- Why the CMOS161 NMOS channel is long, and what the extra resistance is.
- The lost width rests on measurements only: one pair of transistors (W = 5 and 2.5 µm) per type, and UCB's model card. A width
  cross-section or a 2.5D run cannot test it yet. The simulated field oxide takes about 1.1 µm of the 2.5 µm, for both types, and there
  is no picture of UCB's field oxide edge to correct its shape against. Not run for that reason (2026-12-23).
- How much charge CMOS161 has: 2e11 goes with our channel length and resistance. The NMOS length series alone allows anything from
  about 0 to 2.4e11, and UCB's own channel length and resistance ask for less than 2e11.
- Why the simulated thresholds are 75 to 77 mV below the Appendix E transistors. Against Fig. 15 they were within 20 mV before; the new
  mobility lowers the extracted threshold by another 19 mV (NMOS) and 9 mV (PMOS), and that has not been scored against Fig. 15 yet.
- The saturation velocities were retuned in the same commit as the roughness and have not been looked at again.
- The CMOS180 gate length is inferred, and its series resistance and lost width are CMOS161's. None of the three was measured on that run.

## 15. Files

Runs and scripts are in `~/.cache/open-tcad-ucb161-recal/` (5.4 GB, on this machine only): `py/` scripts, `v/` runs,
`c180/` and `pwell/` digitized profiles and curves. Run the scripts from `py/` with
`~/.cache/open-tcad-lateral-trial/install/venv/bin/python`.

| Script | Does |
|---|---|
| `recal3.py`, `recal3b.py`, `rank3.py` | 1D grid and its ranking |
| `half3.py n\|p E m` | Half 0.4 µm CMOS161 device with a given OED energy and segregation |
| `fourplots.py`, `siteplots.py` | SRP, C-V, ID-VG and ID-VDS plots |
| `c180_l04_score.py` | The CMOS180 deck with its 0.40 µm gate against the measured curves |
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
| `mob1d.py`, `rl_161_170/dig/fitmob.py`, `fitcheck.py` | 1D mobility model; joint fit over the processes and its checks (20 s) |
| `rl_161_170/dig/spice_chk.py`, `r0dl.py`, `len_chk.py` | UCB's SPICE cards, series resistance and channel length from the length series |
| `ldd_dop.py`, `ldd_v.py`, `tilt_run.py`, `tilt_gen.py`, `tilt_score.py` | N-LDD doping, where the voltage drops, LDD beam direction |
| `pub_run.py`, `pub_score.py`, `sub_pub.py`, `c180_uni.py`, `c180_uni2.py` | Genius with the published constants: CMOS161, CMOS150, Sub-CMOS, CMOS180 |
| `new161.py`, `decks_ba.py`, `decks_ba_score.py` | Updated CMOS161 files; the other decks before and after |
| `vg1_n.py`, `k161.py`, `k161b.py`, `rep_data.py` | Error at equal gate voltage and equal drive; gain factor; UCB's channel length put into the curves; data of the HTML report |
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
9. Universal mobility curve: BSIM3v3.3 manual, Table 2-1, [ngspice.sourceforge.io](https://ngspice.sourceforge.io/external-documents/models/bsim330_manual.pdf).
10. M. N. Darwish et al., *IEEE Trans. Electron Devices* 44, 1529 (1997): the surface mobility model. Values as in Genius's `Si_mob_Lucent.cc`.
