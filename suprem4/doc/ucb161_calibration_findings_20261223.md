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
- **PMOS drive current is too high in both UCB processes.** That is the next model problem to look at.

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
- **Best VT data in CMOS161:** Figs. 19 and 20, medians of 185 devices, with two VT implant doses.

## 8. Open points

| Point | Simulated | Measured | What we know |
|---|---|---|---|
| PMOS drive current | 5 to 9 % high (CMOS161), 5 to 21 % (CMOS180 at 0.40 µm) | | In both UCB processes. Suggested next |
| CMOS180 real gate length | | not reported | Inferred 0.39 µm (NMOS). A gate measurement would settle it |
| Sub-CMOS turn-on | VT 117 mV low | 0.719 V | Too sharp near threshold, even with uniform traps |
| N+ sheet resistance | 62 / 63 Ω/sq | 40 / 52 Ω/sq | Too high in both UCB processes: phosphorus activation |
| NMOS VT step, 4e12 to 6e12 implant | 182 mV | 222 mV | The whole grid gives 178 to 197 mV, so OED and segregation cannot fix it |
| PMOS VT split between UCB's wafers | about 10 mV | 64 mV | Seen before the final card; not studied |
| C-V turn-on | 0.13 to 0.23 V early | | Mostly gone if measured at 1 MHz |
| OED in steam | about 6 times the dry excess | | Published work gives roughly the square root of the growth rate. A factor of 0.4 raised the Sub-CMOS 1D VT by about 45 mV. Needs measured steam data |
| PMOS VT at 3 V body bias, long channel (1D) | 52 mV low | 1.158 V | Hardly changes with OED or segregation |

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
- The 2 µm NMOS VT values from the "remeshing off" run in the TED handoff come from a device mesh with the row error of
  section 6. Do not use them as a reference.

## 12. Files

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

Figures and data for the website, CMOS161 only, not live: `suprem4/experiments/ucb161_recal_20261223/website/` (ignored by Git).

## References

1. M. S. Carroll and J. C. Sturm, *MRS Proc.* 610, B4.10 (2000). [doi:10.1557/PROC-610-B4.10](https://doi.org/10.1557/PROC-610-B4.10). Abstract only.
2. C. Machala et al., SISPAD 1997, p. 141.
3. M. E. Law et al., *J. Appl. Phys.* 84, 3555 (1998): interstitial injection against oxidation rate.
4. R. B. Fair and J. C. C. Tsai, *J. Electrochem. Soc.* 125, 2050 (1978): boron segregation.
5. UC Berkeley Microlab baseline reports for CMOS161 (UCB/ERL M05/15, 2005) and CMOS180.
