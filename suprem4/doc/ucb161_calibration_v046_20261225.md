# UCB CMOS161 recalibration on v0.46: results, dead ends and corrections (2026-12-25)

> **Superseded in part.** Later the same day the deck was fitted to UCB's SPICE card and changed (segregation 0.20 with OED
> 0.70 eV, printed gate 0.43 µm, spacer 232 nm, and the implant changes of section 2). Start with
> `ucb161_key_findings_20261225.md`. This file keeps the route, the dead ends and the rejected ideas.

This continues `ucb161_calibration_findings_20261223.md`. The work started from what the RIT 100 nm calibration taught us
(boron segregation, channelling, implant tables) and went through SRP and C-V in 1D first, then the 0.4 µm transistors.

How sure each statement is:
- **Measured**: read from UCB's report (`process_flows/UCB/cmos161/baselinerptIV.pdf`).
- **Simulated**: a result of our own runs.
- **Inferred**: the best explanation we have, not proven.

## 1. Summary

- **CMOS161 is not calibrated yet.** The PMOS fits. The 0.4 µm NMOS threshold is 119 mV below UCB's median with the deck
  as it is, and 74 mV below with a trial pair of values that is not in the deck. In subthreshold, against the Appendix E
  transistor, the error is smaller: 58 to 76 mV now and 16 to 30 mV with the pair.
- **The trial pair** is boron segregation 0.20 at 900 °C (now 0.16) with an oxidation-enhanced diffusion (OED) energy of
  0.80 eV (now 0.70). It improves the NMOS in all three UCB processes and leaves the PMOS alone (section 4).
- **The pair is a fit, and it moves away from the literature.** Published segregation gives 0.16, and published
  interstitial data favour 0.70 eV.
- **About 30 to 40 mV of the NMOS error appears only in short devices.** The measured threshold is flat from 0.4 to 1 µm.
  Ours falls by 47 mV (section 5).
- **Two program errors were found and fixed**, one in Genius and one in the Monte Carlo implant (section 7).
- **ID-VDS has not been checked** with any of these changes.

## 2. State of the deck

| Item | Value | Where |
|---|---|---|
| Boron segregation | Fair and Tsai: `Seg.0=89.7 Seg.E=0.64`, 0.16 at 900 °C, 0.40 at 1100 °C | SUPREM default, `e540eca` |
| OED | `theta.0=5.711 theta.E=0.70` | shipped deck |
| Interface charge for mobility | `nint=3e11` | shipped Genius files, `47891ed` |
| BF₂ VT implant and p-well | `dechannel=false` | working deck only |
| P⁺ implant | `dualpearson plus.n=0` instead of `pearson plus.n=0.05` | working deck only |
| Trial pair | `Seg.0=23.34 Seg.E=0.4812`, `theta.0=13.3 theta.E=0.80` | trial runs only |

All results below use the working deck. **The shipped deck does not have the three implant changes, so it will not
reproduce these numbers.**

## 3. What to compare with

UCB's own curves disagree by more than the error we are chasing, so the choice of reference matters.

**Wafer.** The report does not name the wafer for its I-V, C-V or SRP figures. The run had a BF₂ split: 4e12 on wafers 1,
2, 3, 9 and 10, and 6e12 on wafers 4 to 8. The median thresholds are 0.670 and 0.892 V (185 transistors each). The
published NMOS curves belong to the 4e12 group and the PMOS curves to wafers 1 to 5, so the wafer is most likely 1, 2 or 3
(inferred). The deck uses the same doses.

**NMOS, L = 0.4 µm, VD = 0.05 V:**

| Source | VT (V) | Use |
|---|---|---|
| Median of 185 (Fig. 19) | 0.670 | target for VT |
| Appendix E, Fig. 25 | 0.67 to 0.69 | target for the curve, from 10 nA up |
| UCB's SPICE card, run in ngspice | 0.632 | smooth reference above threshold |
| Fig. 15 | 0.635 | second device |
| Fig. 12 and Fig. 16 | 0.704 | one transistor, high by 34 mV; use it for the slope only |

- **Figs. 12 and 16 show the same transistor** (equal within 5 mV). Early in this work it was the only subthreshold
  reference, which made the gap look like 130 mV.
- **The SPICE card is sound above threshold.** In ngspice it lands within 6 mV of UCB's printed line and within about 10 %
  of the measured current from 1 to 3 V at almost every length. Below 1 µA it sits 20 to 40 mV above the measured points.
- **Do not take the subthreshold slope from Appendix E or from the card.** All seven NMOS log plots show 50 to 60 mV/decade
  between about 1 and 10 nA, at or below the limit of 59 at room temperature, and a normal slope on either side. This looks
  like a measurement range change (inferred). The card has `nfactor = 0` and gives 64 mV/decade at 1 µm, which this doping
  cannot give.
- **The slope is fine.** Fig. 16 gives 88 to 93 mV/decade in every decade, UCB's Table 8 gives 85, and ours is 86 to 88 at
  every length.
- **Fig. 30 (L = 0.8 µm) does not agree with itself:** its log plot reads 36 % more current than its linear plot. Not used.
- **UCB's threshold sources differ by about 50 mV.** At 0.4 µm Fig. 18 says 0.678 V. Our extraction gives 0.635 V from
  Fig. 15 and up to 0.687 V from Appendix E. A fit to Fig. 18 is no better than that.

## 4. Results

### 1D, long channel (fitted)

| Segregation at 900 °C / OED energy | NMOS VT error against Fig. 18 at body 0 / 1 / 2 / 3 V (mV) | C-V rms (fF/µm²) |
|---|---|---|
| 0.16 / 0.70 eV (now) | −59 / −61 / −58 / −89 | 0.120 |
| 0.20 / 0.70 eV | −31 / −24 / −14 / −42 | 0.099 |
| **0.20 / 0.80 eV (trial pair)** | **−17 / −7 / −1 / −31** | **0.094** |
| 0.26 / 0.70 eV | +4 / +23 / +43 / +18 | 0.097 |

OED energy and segregation had been fitted together on 2026-12-23 (0.26 with 0.70 eV). On 2026-12-25 only the segregation
moved to the published value, which left the pair unbalanced.

### 0.4 µm transistors, VD = 0.05 V

| | Deck now | Trial pair | Kind |
|---|---|---|---|
| NMOS VT, target 0.670 V | 0.551 | 0.596 | simulated |
| NMOS gate voltage against Appendix E, 10 nA to 1 µA | −58 to −76 mV | −16 to −30 mV | simulated |
| NMOS current against the SPICE card at VG 1 / 1.5 / 2 V | +49 / +22 / +11 % | +32 / +16 / +8 % | simulated |
| PMOS VT, target 0.555 V | 0.546 | 0.543 | simulated |
| PMOS current against the SPICE card at VG 1 / 1.5 / 2 V | −1 / −3 / −6 % | 0 / −3 / −5 % | simulated |

The currents use the effective widths fitted earlier (2.29 µm NMOS, 2.07 µm PMOS for 2.5 µm drawn).

### Other processes (blind: nothing was fitted to them)

| Process | Deck now | Trial pair | Measured |
|---|---|---|---|
| CMOS180 NMOS, L = 0.3 µm drawn, VT | 0.435 V | 0.466 V | 0.500 V |
| CMOS180 PMOS, L = 0.3 µm drawn, VT | 0.525 V | 0.522 V | 0.526 V |
| CMOS150 NMOS, long channel, VT (19.5 nm oxide) | 0.729 V | 0.749 V | 0.705 to 0.816 V, mean about 0.75 |

- **CMOS180 shows the same pattern as CMOS161:** the NMOS is too low, the PMOS is right, and the pair recovers half of the
  NMOS error. NMOS current at equal gate drive is 5 to 7 % high, PMOS 11 to 13 % high.
- **CMOS150's body effect is too weak.** Against the one device with curves at every body bias, the pair is 67 mV low at
  0 V and 143 mV low at 3 V.

## 5. What is left: the short-channel NMOS

| L (µm) | Fig. 18, relative to 1 µm (mV) | Simulated, relative to 1 µm (mV) |
|---|---|---|
| 0.4 | −7 | −47 |
| 0.5 | +6 | −31 |
| 0.6 | +13 | −24 |
| 0.8 | −14 | −9 |

Appendix E shows the same trend. Between 10 nA and 1 µA the present deck is 54 to 80 mV low at 0.4 to 0.6 µm and 20 to
48 mV low at 1 µm, so the short devices miss about 30 mV more.

**How much is left at 1 µm depends on the measure.** The present deck is 20 to 48 mV low in subthreshold (Appendix E),
76 mV against Fig. 18, and about 110 mV against the threshold extracted from Appendix E. The pair adds about 45 mV. It
could therefore close the 1 µm gap or leave up to 65 mV. That run has not been made.

**Inferred cause:** the real channel gains boron near the source and drain (a reverse short-channel effect). It needs about
0.3e12 cm⁻² more at 0.4 µm. In our simulation the boron drops by about 10 % in the last 40 nm at the gate edge, mostly
because the junction field pulls it into the n-type LDD. That drop is worth only about 6 mV. No change tried so far produces
a pile-up.

## 6. Ruled out as the NMOS cause

| Idea | Result |
|---|---|
| Wrong BF₂ dose (6e12 wafer) | would be 220 mV; the published curves belong to the 4e12 group |
| BF₂ depth or channelling | Monte Carlo and the tables agree: mean depth 36 and 33 nm, dose 3.47 and 3.51e12 |
| Screen oxide | simulated 19.4 nm, measured 20 nm |
| Narrow width | 3 to 7 mV with a bird's beak that fits the body effect |
| Boron diffusing through the gate oxide | ×10 and ×100 change VT by 6 and 1 mV |
| Source/drain damage strength | tripled: −3 mV |
| More segregation at the gate edge | no pile-up, even with no loss to the oxide |
| Interface traps | they would make the slope shallower, and the slope is right |
| One interface charge for every process | CMOS150 excludes it (+180 mV there) |
| Thicker gate oxide | raises both thresholds; the PMOS has no room for it |
| Weaker gate doping in the short NMOS | fits the extra roll-off, but SUPREM gives equal doping at every length and UCB did not measure it |

**Still open:** fluorine from the BF₂. The literature gives a negative oxide charge after fluorine implants, but at doses of
1e14 to 5e14 (Sharma et al., 2009), not 8e12. We found no paper on a channel implant like this one.

**Also open:** the threshold step from 4e12 to 6e12 BF₂ is 164 to 175 mV in simulation and 222 mV measured.

## 7. Program errors found

- **Genius, distance to the silicon surface (`1aa5d7a`).** At part of the gate the surface was not found, so surface
  scattering was missing. On CMOS161's 0.6 µm NMOS the current was 28 % too high at 2.5 V and 50 to 70 % too high just
  above threshold; two other devices were 7 to 14 % off, and 18 of 90 device meshes were affected. The 0.4 µm devices here
  did not change. A regression test was added (`suprem4/tests/test_genius_surface_distance.py`). The shipped examples have
  not been rerun, and mobility fits made since 2026-12-03 have not been rechecked.
- **SUPREM Monte Carlo implant, 256-layer limit (`a1d5fa3`).** Fine or narrow meshes were implanted too deep. The implant
  comparison in section 6 was made in pure 1D, which does not depend on it.

## 8. Corrections to earlier statements

Kept so nobody builds on them:

- **CMOS180 "107 mV and 95 mV low" was wrong.** Those runs had no segregation card, and the SUPREM build in use still had
  the old default (0.11 at 900 °C). The correct values are 64 and 33 mV.
- **"The NMOS gap is 130 mV" was measured against one high transistor** (Fig. 12).
- **"Fig. 12 has VT 0.761 V" was digitising noise.** It is 0.704 V.
- **"The slope is 10 mV/decade too shallow" was wrong.** It came from the measurement artefact in Appendix E.
- **"About 30 mV of the gap is narrow width" is withdrawn** (section 6).
- **"Monte Carlo LDD implants improve the PMOS current" is withdrawn.** The Genius error caused it.

## 9. Working rules this added

1. **Put every model value in the deck** when a trial depends on it, and read the values back from the run's own
   `case.in` before quoting a result. A missing card silently takes the default of whichever build is running.
2. **Compare the two decks line by line.** Only the intended lines may differ.
3. **Look at all measured devices before choosing a target.** One curve can be 70 mV from the next.
4. **Compare at equal current,** or smooth the transconductance first. VT from a digitised curve can be 50 mV off through
   noise alone.
5. **Compare equal gate lengths only.**
6. **When two values were fitted together, do not change one alone.**

## 10. Next steps

1. **Run the 1 µm NMOS with the trial pair.** It shows how much of the rest is common to all lengths.
2. **Add boron at the gate edge by hand** and see whether one amount fits every gate length. This is a test, not a model.
3. **If it does,** find out in a small structure whether damage from the source/drain implant can make SUPREM pile up that
   much boron, and compare the size with the literature.
4. **Decide on the trial pair.** For: better in every NMOS check and C-V, no harm to the PMOS. Against: it leaves the
   published segregation and OED values.
5. **Check ID-VDS at 0.4 µm.**
6. **P⁺ junction:** the boron profile is still 1.4 to 2.5 times too high at 85 to 120 nm.

## 11. Files

The scripts and runs are outside the repository, in `~/.cache/open-tcad-ucb161-v046/`:

| What | Script in `py/` |
|---|---|
| Trial pair in 2D, CMOS161 / CMOS180 / CMOS150 | `pair2d.py`, `c180pair.py`, `c150pair.py` |
| Scores | `trial.py`, `c180score2.py` |
| 1D segregation, OED energy and C-V | `segm.py`, `segcv.py`, `oedE.py`, `oedcv.py` |
| UCB's SPICE cards in ngspice (needs `num_threads=1`) | `spicecard.py`, `ourspice.py` |
| Appendix E log plots and Fig. 16 | `fig25c.py`, `slopeE.py`, `slopeloc.py`, `fig16.py` |
| Threshold against gate length | `lenscore_fix.py`, `borL.py` |
| Gate edge | `edge.py`, `edgesurf.py`, `edgesurf2.py` |
| Surface-distance check on a finished run | `dmincheck.py` |

The overlay of the 0.4 µm devices and the SPICE card is `v/our_04um_vs_spice.png` in the same folder.

## References

- R. B. Fair and J. C. C. Tsai, J. Electrochem. Soc. 125 (1978) 2050: boron segregation.
- Sharma et al., Vacuum 83 (2009) 1359, and Mat. Sci. Semicond. Proc. 12 (2009) 99: fluorine and flat-band shift.
