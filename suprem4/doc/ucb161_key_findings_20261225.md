# UCB CMOS161: key findings of the calibration against the SPICE card (2026-12-25)

This is the short version. The day's earlier work, with its dead ends, is in `ucb161_calibration_v046_20261225.md`. Where
the two differ, this file is the later one.

Each number below is marked as **fitted** (a value was chosen with it), **check** (not used for the choice) or
**measured** (published by UCB). VT is taken at the maximum transconductance, less half the drain voltage.

## 1. Result

The PMOS fits UCB's SPICE card at both gate lengths, and at 0.4 µm without body bias also in subthreshold. The NMOS fits from about 1.5 V gate
voltage up, but its threshold is still 41 to 51 mV low. About 30 mV of that is a narrow-width term in the card that a 2D
simulation cannot contain.

W = 2.5 µm, 50 mV on the drain, simulation minus card:

| | NMOS 0.4 µm | NMOS 1 µm | PMOS 0.4 µm | PMOS 1 µm |
|---|---|---|---|---|
| Kind | current fitted through the gate length; threshold is a check | threshold fitted in 1D; 2D is a check | current fitted through the series resistance; threshold is a check | check |
| VT at 0 V body bias | −51 mV | −41 mV | +1 mV | −1 mV |
| Same, card without its width term | −21 mV | −11 mV | −3 mV | −5 mV |
| VT at 1 / 2 / 3 V body bias | −23 / −49 / −46 mV | −23 / −32 / −44 mV | +17 / +28 / +56 mV | +5 / −7 / −13 mV |
| Gate voltage at 1 nA / 10 nA / 100 nA / 1 µA | −82 / −70 / −64 / −62 mV | −95 / −76 / −63 / −50 mV | −8 / −6 / −5 / +9 mV | −50 / −33 / −16 / +15 mV |
| Current at 1 / 1.5 / 2 / 3 V gate | +33 / +17 / +9 / +2 % | +19 / +9 / +5 / 0 % | −7 / −5 / −5 / −4 % | −4 / −3 / −3 / −1 % |
| ID-VDS, 0.5 to 4 V drain, 2 to 4 V gate | 0 to +15 % | 0 to +14 % | −7 to −19 % | −2 to −10 % |

Before this work the 0.4 µm NMOS threshold was 81 mV below the card and the PMOS 9 mV below.

**The card is not exact either.** At 0.4 µm it reads 14 to 41 mV above UCB's own measured subthreshold points, and up to 14 %
off their measured ID-VDS curves. Its 1 µm NMOS slope, 67 mV/decade, is steeper than this doping allows. Against the measured
points at 0.4 µm the simulation is 29 to 43 mV low (NMOS) and 23 to 27 mV high (PMOS) from 10 nA to 1 µA.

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

### Segregation sets the NMOS threshold

- Boron C(Si)/C(ox) at 900 °C is now **0.20** (fitted). The 1100 °C value stays at the published 0.40.
- Going from 0.16 to 0.20 raises the 1 µm NMOS threshold by 28 to 47 mV at every body bias. The PMOS does not move.
- The gate C–V agrees: it needs no extra threshold shift at 0.20, and its error falls from 0.040 to 0.036 fF/µm².
- Fair and Tsai's published value is 0.16, so this is a fit that moves away from the literature.
- The channel boron profile hardly changes. SRP cannot tell 0.16 from 0.20: the difference is in the top 0.1 µm.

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

- **NMOS threshold, 41 to 51 mV low.** The card's width term covers about 30 mV, but UCB fitted that term from very few wide
  devices.
- **NMOS current near threshold:** 33 % high at 1 V gate at 0.4 µm, and about 49 % above the measured ID-VDS curve there.
- **PMOS body effect at 0.4 µm:** the threshold is 17, 28 and 56 mV too high at 1, 2 and 3 V, and the deep subthreshold (1 nA)
  74 to 90 mV. At 1 µm it is right.
- **PMOS ID-VDS at 0.4 µm:** 7 to 19 % below the card. Against UCB's measured curves it is −11 to +2 %.
- **P⁺ junction:** the boron is 2.2 times too high at 85 to 120 nm. The new values do not change it.
- **The PMOS series resistance (370 Ω·µm a side) is a fit.** The measured contact is about 40 Ω·µm.
- The 2 µm transistors, the 5 µm wide ones and the threshold-implant split were not rerun.

## 4. The other UCB processes

CMOS180, gate drawn 0.30 µm (0.40 µm printed), 50 mV on the drain. **Blind:** nothing was fitted to it in this work, but its
printed gate length was chosen earlier with these curves.

| Against UCB's measured curves | Before | With the new process settings |
|---|---|---|
| NMOS threshold | −64 mV | **−45 mV** |
| NMOS current at equal gate drive, 0.1 to 0.5 V | +1 to +7 % | +3 to +9 % |
| PMOS threshold | −1 mV | −3 mV |
| PMOS current at equal gate drive, 0.1 to 0.4 V | +9 to +13 % | +12 to +15 % |

- The pattern is the same as in CMOS161: the NMOS threshold is low, the PMOS is right.
- The currents move 2 to 3 % further away, because the shorter spacer lowers the series resistance.
- The PMOS keeps its 546 Ω·µm. The smaller CMOS161 resistance would raise a current that is already too high.
- Both runs use an interface charge of 3e11 cm⁻². The deck's own device files set none.
- CMOS150 was not rerun. With the earlier 0.80 eV pair its NMOS threshold stayed inside the measured range, and its body effect
  was too weak.

## 5. What changed in the release

| Where | Before | Now |
|---|---|---|
| SUPREM-IV default, boron `Seg` at the oxide | 89.7 / 0.64 eV (875 / 0.91 eV in v0.45) | **23.34 / 0.4812 eV** |
| SUPREM-IV default, OED `theta` | 0.35 / 0.5481 eV | **5.711 / 0.70 eV** |
| SUPREM-IV default, TED | off unless a deck turns it on | unchanged |
| `ucbcmos161` gate | as drawn | `grow=0.015` per side |
| `ucbcmos161` spacer film | 425 nm | 232 nm |
| `ucbcmos161` p-well and BF₂ threshold implants | angular dechanneling on | `dechannel=false` |
| `ucbcmos161` P⁺ implant | `pearson plus.n=0.05` | `dualpearson plus.n=0` |
| `ucbcmos161` PMOS `contact_res` | 577 | 370 |
| `ucbcmos161_3d`, `ucbcmos180`, `ucbcmos180_sti` | values of 2026-12-23 | the same segregation, spacer rule and implants |

- **Why the OED default changed too:** the old one was an earlier fit to this same process, and it injects 3.6 times less at
  900 °C. In a dry oxidation at 850 °C it gives an interstitial supersaturation of 3.9, where 11.5 was measured. The new pair
  gives 12.
- **The RIT and Polito decks are not changed.** Each sets its own segregation and was fitted to its own data with it. Changing
  that value means refitting them.
- **The HTML reports in `docs/examples/` are still the runs of 24 December.** They do not show these values yet.

## 6. How it was checked

- The deck in the repository renders to the same 0.4 µm input as the fitted runs, line by line, for both types.
- The 1 µm pair and the source/drain columns were run from the repository's deck, starting at the bare wafer.
- The 1 µm and 0.4 µm devices are half devices, mirrored, with the workbench's device mesh.
- Genius includes the surface-distance fix `1aa5d7a`. An installed Genius older than that can give higher currents.
