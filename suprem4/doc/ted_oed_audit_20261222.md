# TED / OED audit and UCB CMOS161, 2026-12-22

**2026-12-23: recalibrating? Start with `ucb161_ted_calibration_handoff_20261223.md`.** Every run below has the old boron segregation
flux (oxide at rest took up too much boron, growing oxide too little). The P-LDD and NMOS channel conclusions must be redone.

1D columns only (`nmos_sd`, `pmos_sd`, 0.2 um wide), shipped SUPREM build `native64_20261222_61e41b3-dirty`.
No source, deck or model file was changed. The gate overlap, VT and currents have **not** been re-run in 2D.

## Result

The UCB161 deck is not free of TED. Its 900 -> 1050 C RTA contains an artificial interstitial burst, and the
3x "fluorine" slow-down of boron compensates for part of it. With both removed, `ted_boron.mod` plus implant damage gives
the same P-LDD and better source/drain junctions.

## The artefact

`diffuse ... temp=1050 continue` after a 900 C card keeps the 900 C trap occupancy (4 % empty). At 1050 C the
equilibrium is 19 % empty, so the 2e18 cm-3 bulk traps release interstitials: I/I* = 7-9 through the 5 s step.
`ramp_track_defects` (`src/diffuse/solve_time.c:62`) exists to prevent this, but is called only inside a ramp card
(`t.final`), not for a temperature jump between two cards joined by `continue`.

P-LDD boron after the RTA, same start (57.4 nm at 1e17):

| RTA | I/I* at 100 nm | depth at 1e17 (nm) |
|---|---|---|
| shipped (jump + `continue`) | 7.15 | 86.8 |
| 0.6 s ramp card 900 -> 1050 first | 1.03 | 63.8 |
| 1050 C without `continue` | 1.00 | 63.2 |
| traps off, jump + `continue` | 2.09 | 68.2 |

Same pattern (upward jump with `continue`): the UCB161 well ramp (794/881/969/1056 C) and gate anneal (850 -> 900 C),
ucbcmos161_3d, ucbcmos180, ucbcmos180_sti, rit_subcmos2014, rit_advcmos2014.

Wells with all jumps replaced by ramp cards: n-well Rs 1113 -> 1034 ohm/sq (measured 770); PMOS channel doping
0-100 nm +14 %, 100-300 nm +31 %; channel SRP rms 0.14 -> 0.21 (PMOS), 0.23 -> 0.25 decades (NMOS).

## Source/drain

xj in nm, Rs in ohm/sq, SRP rms in decades. Measured: N+ 250 / 40, P+ 260 / 80. All rows but the first use ramp cards.
Q = effective S/D damage dose (`plus.n` = Q / 3e15).

| Case | N+ xj | N+ Rs | N+ rms | P+ xj | P+ Rs | P+ rms |
|---|---|---|---|---|---|---|
| shipped deck | 217 | 34 | 0.77 | 216 | 74 | 0.53 |
| artefact removed, no TED | 197 | 35 | 1.01 | 173 | 78 | 0.78 |
| ted_boron.mod, Q 1.5e14 | 237 | 33 | 0.48 | 254 | 75 | 0.17 |
| lambda 0.1 um (Lim 1995), Q 6e13 | 248 | 33 | 0.58 | 263 | 76 | 0.17 |

- Q is fitted (one value, both junctions). For the amorphizing P implant, 8 % of the +1 dose (2.5e14) lies beyond
  84 nm, about the amorphous depth: the same order as Q. For B the rest is assumed held in loops and clusters.
- Boron clusters left on for the S/D give P+ Rs 400: they double count with act.tau. Switch them off there.

## P-LDD (final, after the RTA)

| Case | 1e17 (nm) | 1e18 (nm) |
|---|---|---|
| shipped: artefact, boron / 3 | 86.8 | 66.8 |
| artefact removed, boron / 3 | 63.8 | 50.9 |
| artefact removed, full boron diffusivity, no TED | 86.1 | 68.6 |
| **artefact removed, full diffusivity, ted_boron.mod + clusters + LDD plus.n=1** | **88.1** | **64.6** |
| same with lambda 0.1 um instead of ted_boron.mod | 128.4 | 83.7 |

## N+ profile against SRP (1D, second round)

Depths in nm from the silicide top (offset 1.6 nm, from the 2D baseline). SRP errors here stop at the measured junction,
so they differ slightly from the table above. All rows but the first: ramp card in the RTA, `ted_boron.mod`.

| Phosphorus setting | 1e20 | 1e19 | 1e18 | 1e17 | xj | rms | Rs |
|---|---|---|---|---|---|---|---|
| measured | 74 | 128 | 183 | 229 | 251 | | 40 |
| shipped deck | 103 | 143 | 168 | 191 | 218 | 0.71 | 34 |
| Q 1.5e14, act.thresh 1e20 (used in the 2D run) | 112 | 163 | 194 | 219 | 239 | 0.54 | 33 |
| Q 1.5e14, act.thresh 1e19 | 108 | 154 | 190 | 217 | 237 | 0.45 | 38 |
| Q 1.8e14, act.thresh 3e18, act.tau x 2 | 94 | 144 | 193 | 221 | 243 | 0.40 | 46 |
| **Q 2e14, act.thresh 3e18, act.tau x 3** | 75 | 142 | 197 | 226 | 248 | **0.27** | 51 |
| {311} only below the regrown layer, plus.n 0.4, 3e18, x 3 | 77 | 139 | 196 | 226 | 248 | 0.23 | 49 |
| same, plus.n 1 (nothing fitted), 3e18, x 2 | 65 | 179 | 250 | 285 | 315 | 0.84 | 49 |

- As implanted, 1e20 is already at 93 nm; the SRP after the anneal has it at 74 nm, close to the amorphous depth (78 nm).
  The phosphorus below the regrown layer must therefore be partly inactive and immobile after the RTA.
- SRP and Rs pull in opposite directions: together they need about 3.4e20 active in the top 50 nm; the simulation has 2-2.5e20.
- act.thresh, act.tau and Q are fitted to this one profile. Not checked on another process.
- The "below the regrown layer" rows were made by editing I311 in the structure file; the source is unchanged (audit item 2).

## N+ profile, third round: least-squares fit (1D)

Fitted: `act.thresh`, `act.tau`, `plus.n`. Targets: the active depth at each of the 14 SRP points between 70 nm and the junction
(5 nm weight) and Rs = 40 (10 % weight). SRP measures carriers, so the compared quantity is the active profile, and the
900 C 10 s PSG densification (App. B 43.4) is included before the comparison; it changes Rs by less than 1 ohm/sq.
"Error" is the rms depth error. The digitized SRP points are about 12 nm apart, so errors below that are not resolved.

| Case | mesh | 1e20 | 1e19 | 1e18 | 1e17 | xj | error (nm) | Rs |
|---|---|---|---|---|---|---|---|---|
| measured | | 74 | 128 | 183 | 229 | 251 | | 40 |
| shipped deck | deck | 103 | 143 | 168 | 191 | 218 | 25.6 | 34 |
| Q 1.5e14, act.thresh 1e20 (used in the 2D run) | deck | 112 | 163 | 194 | 219 | 239 | 27.4 | 33 |
| Q 2e14, 3e18, act.tau x 3 (second round) | deck | 75 | 142 | 197 | 226 | 248 | 12.9 | 51 |
| **fit, rounded cards** | deck | 73 | 130 | 196 | 225 | 247 | **8.2** | 58 |
| **fit, rounded cards** | converged | 73 | 130 | 192 | 217 | 236 | **9.0** | 59 |
| {311} only below the regrown layer, refitted | converged | 74 | 131 | 192 | 217 | 236 | 8.3 | 54 |
| implanted P above act.thresh starts inactive, diffused P active | converged | 104 | 164 | 193 | 214 | 230 | 26.5 | 35 |

Rounded cards: `phosphorus silicon act.thresh=3.5e18 act.tau.0=3e-14 act.tau.E=4.0` and `plus.n=0.065` on the N+ implant, with
`ted_boron.mod` and the ramp card in the RTA.

- The time constant is 52 s at 1050 C, ten times the 5 s step: the fit says that P above 3.5e18 below the regrown layer hardly
  activates in this RTA. The 900 C value is not determined by the data (4.6e3 s against 10 s).
- Rs is not matched: 58-59 against 40. The SRP below 50 nm alone gives 128 ohm/sq. With the top 50 nm fully active as implanted
  the total is 39, so SRP and Rs are consistent with each other. The simulation has 1.15e15 of the 1.58e15 cm-2 left in the top
  50 nm, and 8.5e14 of it active. Refitting with {311} removed from the regrown layer recovers 4-5 ohm/sq only.
- Changing the high-concentration diffusivity (Dvm, Dvmm down to x 0.06) or the solubility (Solmi n_e) did not remove the conflict.
- The deck's 1D mesh deepens the junction by about 11 nm against a converged mesh (236 -> 247 nm).
- Last row: scratch copy of `active.c`; it was stopped after four evaluations. The other rows use the installed SUPREM or a
  scratch build that reproduces it.
- Fitted to one profile, not checked on a second process, and not run in 2D.

## Check on a second process: CMOS180 source/drain (1D, nothing refitted)

Measured: Solecon SRA, EECS-2008-168 Fig. 4 (PDF page 18), digitized here for the first time. The digitized N+ curve integrates
to 1.09e15 cm-2 and 76 ohm/sq (printed on the plot: 1e15, 73); P+ to 1.14e15 and 109 (printed: 1.2e15, 97). Four-point Rs (Table 6):
52 / 64, taken during processing on the channel monitor wafers (App. B step 45 d), not on the SRA samples.
Implants and RTA are the same as in CMOS161. Column = the shipped `decks/ucbcmos180/process.in` cards for the middle of the source/drain.

| Case | 1e20 | 1e19 | 1e18 | 1e17 | xj | depth error (nm) | Rs |
|---|---|---|---|---|---|---|---|
| **N+ measured** | 58 | 128 | 185 | 224 | 235 | | 73 SRA, 52 four-point |
| shipped deck | 104 | 142 | 166 | 188 | 212 | 28.0 | 34 |
| real TED, act.thresh 1e20 (N+ setting of the 2D run) | 113 | 162 | 193 | 217 | 239 | 34.0 | 32 |
| **CMOS161 fit** (3.5e18, 3e-14, 4.0, plus.n 0.065) | 71 | 128 | 195 | 223 | 248 | **8.0** | 59 |
| same, fine mesh | 71 | 129 | 191 | 216 | 235 | 7.3 | 58 |
| **P+ measured** | 89 | 149 | 197 | 218 | 224 | | 97 SRA, 64 four-point |
| shipped deck (dual Pearson) | 113 | 164 | 215 | 261 | 284 | 19.5 | 73 |
| real TED, plus.n 0.05 | 113 | 161 | 242 | 286 | 304 | 31.4 | 73 |
| shipped, single Pearson as in the CMOS161 deck | 111 | 155 | 183 | - | 207 | 15.7 | 76 |
| real TED, plus.n 0.05, single Pearson | 111 | 150 | 213 | 242 | 260 | 12.1 | 76 |

- N+: the phosphorus activation settings carry over. A shift of the SRA depth zero by -10 to +5 nm leaves the error at 5-12 nm (shipped: 28-29).
- P+: open. The CMOS161 deck uses the single Pearson for B 20 keV, the CMOS180 decks the dual Pearson. With the same table the tail is
  still 16-36 nm too deep below 1e18. The two measured P+ junctions differ by 41 nm (265 / 224) for the same listed implant and
  RTA; the simulation gives 256 / 260.
- SRA Rs is 1.4-1.5 x the four-point Rs for both types here. The CMOS161 N+ fit to the SRP has the same ratio (58 / 40), so its Rs
  mismatch is not evidence against the fit. This replaces the "SRP and Rs are consistent with each other" remark above, which
  assumed a fully active top 50 nm; the CMOS180 SRA shows only 1.1-1.6e20 there.

Digitized points, nm:cm-3.
N+ 11:1.25e+20 23:1.52e+20 34:1.59e+20 45:1.48e+20 55:1.11e+20 66:7.35e+19 77:4.82e+19 88:3.46e+19 99:2.51e+19 110:1.82e+19 121:1.35e+19 132:8.27e+18 143:5.84e+18 153:4.08e+18 164:2.96e+18 175:1.96e+18 186:9.39e+17 197:4.72e+17 208:2.55e+17 219:1.40e+17 230:6.09e+16
P+ 12:4.78e+19 23:7.97e+19 34:1.12e+20 44:1.27e+20 55:1.23e+20 65:1.08e+20 77:1.08e+20 88:1.04e+20 99:7.26e+19 109:5.20e+19 121:3.59e+19 131:2.41e+19 142:1.49e+19 153:8.13e+18 164:5.66e+18 174:3.76e+18 186:2.04e+18 196:1.05e+18 207:5.31e+17 218:2.10e+17

## 2D result, L = 0.4 um (LDD-to-RTA recipe, older N+ setting)

Output curves against the measured ID-VD (VG = 1-4 V), rms in % of full scale: NMOS shipped 0.8, real TED 0.9; PMOS shipped 1.9,
real TED 5.2 (current at VD = 3.3 V, VG = 2-4 V is 12-14 % low; shipped 0.5-5 % low).

| | NMOS VT | K | SS | gamma1 | PMOS VT | K | SS | gamma1 |
|---|---|---|---|---|---|---|---|---|
| measured | 0.67 | 68 | | 0.37 | -0.57 | 28 | | 0.33 |
| shipped | 0.647 | 69.6 | 87.9 | 0.453 | -0.565 | 28.2 | 85.6 | 0.398 |
| real TED | 0.650 | 69.0 | 87.8 | 0.452 | -0.624 | 27.3 | 85.9 | 0.400 |

- NMOS unchanged. PMOS |VT| +59 mV. Gate overlap (50.5 -> 52.3 nm) and channel phosphorus dose (0-100 nm, -0.5 %) are the same.
- The difference is in the gate: active boron at the poly/oxide interface drops from 4.0e19 to 1.0e19. Hand estimate: kT/q ln 4 = 36 mV
  plus 20 mV more poly depletion = 56 mV. Not isolated with a separate run.
- Cause (1D gate column, fine mesh, boron at the poly/oxide interface after the RTA): no TED cards 4.9e19; ramp card only 4.9e19;
  Cstar + Ksurf, clusters or LDD plus.n alone 4.9e19; `plus.n=0.05` on the P+ implant alone 4.8e18. `implant.c:289` adds the '+n'
  interstitials to poly as well as silicon. They raise I in the poly by up to 1e5 and deplete V, and boron in the poly hardly
  moves until they are gone. Real poly takes up point defects at grain boundaries, and boron diffuses along them (Ghannam 1987:
  2-3 orders of magnitude faster than in crystalline silicon). Proposed: '+n' interstitials in silicon only. Source not changed.
  Tested in a scratch build: interface boron 4.6e18 -> 4.9e19 with all TED cards; the N+ silicon profile is identical. 2D pair with
  this build and the fitted N+ cards started 2026-12-22 18:32.
- The 4e19 active boron comes from the P+ poly sheet resistance (200 ohm/sq); the C-V data are for the N+ gate only.

## 2D result with the corrected damage model and the fitted N+ cards, L = 0.4 um

SUPREM: scratch build, one change in `implant/implant.c` (the '+n' loop): `nd[k]->mater == Si || nd[k]->mater == Poly` ->
`nd[k]->mater == Si`. Deck: the 2D recipe above plus `phosphorus silicon act.thresh=3.5e18 act.tau.0=3e-14 act.tau.E=4.0` and
`plus.n=0.065` on the N+ implant. Nothing was tuned on the transistors.

| | NMOS VT | K | SS | gamma1 | ID-VD rms | PMOS VT | K | SS | gamma1 | ID-VD rms |
|---|---|---|---|---|---|---|---|---|---|---|
| measured | 0.67 | 68 | | 0.37 | | -0.57 | 28 | | 0.33 | |
| shipped | 0.647 | 69.6 | 87.9 | 0.453 | 0.8 % | -0.565 | 28.1 | 85.6 | 0.398 | 1.9 % |
| real TED, '+n' in poly too | 0.650 | 69.0 | 87.8 | 0.452 | 0.9 % | -0.624 | 27.3 | 85.9 | 0.400 | 5.2 % |
| **real TED, corrected** | 0.657 | 69.1 | 87.9 | 0.455 | 1.3 % | -0.562 | 28.6 | 85.3 | 0.390 | 2.3 % |

ID at VD = 3.3 V against measured, VG 1/2/3/4 V: NMOS -10.7/-6.8/-1.7/-1.5 % (shipped -4.8/-4.7/+0.3/+0.7);
PMOS -6.0/-2.5/+1.2/+1.7 % (shipped -9.2/-4.9/-1.1/-0.5).

- PMOS gate: active boron at the oxide 4.4e19 (shipped 4.0e19, uncorrected 1.0e19).
- NMOS gate: phosphorus is less uniform than shipped, 1.6e19 active at the oxide (shipped 1.9e19).
- Gate C-V (N+ gate, -4 to 3 V): inversion (VG >= 1.5 V) mean error +0.065 fF/um2, shipped +0.124; C at 2.9 V 3.65 (shipped 3.68, measured 3.62).
  Both turn on too early (3.51-3.57 at 1 V, measured 2.78).
- Transfer, ID at |VG| = 3.25 V against measured, VD 0.05 / 3.3 V: NMOS +1.7 / -1.1 % (shipped +4.1 / +0.9); PMOS +11.3 / -18.2 %
  (shipped +9.2 / -20.0). The PMOS figures of the report disagree with each other: 465 uA in Fig. 11, about 377 uA from Fig. 17.
- VT against L (VT_lin, V; report Fig. 18), body bias 0 / 1 / 2 / 3 V:

| | L (um) | real TED | shipped | measured |
|---|---|---|---|---|
| NMOS | 2 | 0.677 / 0.959 / 1.131 / 1.250 | 0.670 / 0.951 / 1.121 / 1.236 | 0.671 / 0.932 / 1.078 / 1.173 |
| NMOS | 1 | 0.700 / 0.984 / 1.153 / 1.265 | not run | 0.685 / 0.939 / 1.064 / 1.166 |
| NMOS | 0.4 | 0.657 / 0.916 / 1.041 / 1.108 | 0.647 / 0.904 / 1.023 / 1.088 | 0.678 / 0.898 / 0.976 / 1.017 |
| PMOS | 2 | 0.623 / 0.877 / 1.045 / 1.172 | 0.622 / 0.878 / 1.046 / 1.173 | 0.602 / 0.856 / 1.012 / 1.158 |
| PMOS | 1 | 0.592 / 0.839 / 1.001 / 1.123 | not run | 0.581 / 0.821 / 0.964 / 1.096 |
| PMOS | 0.4 | 0.562 / 0.781 / 0.910 / 1.002 | 0.565 / 0.788 / 0.920 / 1.014 | 0.567 / 0.765 / 0.866 / 0.957 |

- Real TED moves VT at 2 um by +7 mV (NMOS) and +1 mV (PMOS): the long channel is not disturbed.
- **The NMOS hump at 1 um is numerical, not TED.** No boron pile-up at the gate edges. The BF2 threshold implant lands on a
  coarse mesh: boron dose in 0-100 nm (total) after the implant 3.58 +- 0.26e12 along the 2 um gate, 3.64 +- 0.05e12 at 1 um. It carries
  through to the final net dose: 2.29 +- 0.13 (2 um), 2.42 +- 0.04 (1 um), 2.44 +- 0.02 (0.4 um). The shipped deck has the same (2.29 / 2.44).
- **Rerun with an even implant dose** (`method max.points=20000`, `regrid scale=0.7 hmin=0.005` before the threshold implants, budget 10000 after;
  scratch copy). Dose after gate oxidation +-0.5 % along the gate (was +-6.5 %); implanted dose within about 1 % of a 2 nm 1D reference. At 0.4 um the dose
  changes by 0.2 %, so that device was not rerun. NMOS VT_lin (V), body bias 0 / 1 / 2 / 3 V:

| L (um) | refined mesh | measured |
|---|---|---|
| 2 | 0.704 / 0.988 / 1.161 / 1.280 | 0.671 / 0.932 / 1.078 / 1.173 |
| 1 | 0.694 / 0.970 / 1.126 / 1.226 | 0.685 / 0.939 / 1.064 / 1.166 |

  The hump is gone. The long-channel NMOS is 33 mV too high (107 mV at 3 V body bias); 2 to 0.4 um drops 47 mV, measured rises 7 mV.
  The shipped deck has the same uneven dose at 2 um; it was not rerun with the refined mesh.
- **`regrid hmax=0.05 hmin=0.002` (meshing guide remedy) is wrong for this deck** (2026-12-23, build 61e41b3): it resets the channel to 50 nm elements.
  Boron in 0-100 nm after the BF2 implant, 2 um gate (1e12, 1D reference about 3.65 with the well): as is 3.60 +- 0.26 (399 channel points), hmax card
  3.09 +- 0.30 (115 points, 44753 in total), `scale=0.7 hmin=0.005` 3.68 +- 0.01 (2249 points, 15264 in total). Keep `scale=0.7` here until implants are
  averaged over the mesh cells (separate SUPREM change, in work in another session).
- **Every automatic remesh pushes channel boron deeper (2026-12-23).** Total boron at 100-200 nm under the 2 um gate (1e12 cm-2, refined 2D run against
  a fine 1D column of the same steps):

| step | 1D | 2D as run | 2D, `method keep.grid` in that step |
|---|---|---|---|
| after the threshold implant | 0.292 | 0.316 | |
| after gate oxidation | 0.409 | 0.495 | |
| spacer anneal, growth | +0.057 | +0.123 (3 remeshes) | +0.062 |
| RTA, growth | +0.008 | +0.133 (5 remeshes) | +0.006 |
| after the RTA | 0.474 | 0.787 | |

  Remesh only, no diffusion (`regrid decades=0.5 hmin=0.005` on the saved gate oxide structure): 0.495 -> 0.528 (one) -> 0.572 (three).
  Inventory is conserved (error 1e-15); the profile is smeared. The shipped deck has the same body-effect error, so it is not TED.
- **Body effect of the 2 um NMOS**, VT steps 0-1 / 1-2 / 2-3 V (mV), depletion charge of the profile: 1D 273 / 142 / 89, 2D as run 268 / 170 / 118,
  measured 261 / 146 / 95 (Genius on the 2D structure: 283 / 173 / 120). So the well and implant tail look right; most of the body-effect error is smearing.
- **Constant offset left:** the 1D profile gives 20-32 mV more VT than the refined 2D one, so a clean 2 um VT is estimated at 0.72-0.74 V, measured 0.671 V.
  2D with remeshing off (2026-12-23, build 249a28f): 0.716 / 0.997 / 1.146 / 1.242 V at 0 / 1 / 2 / 3 V body bias, 0.4 um 0.665 / 0.903 / 0.996 / 1.056.
  Candidates, before the segregation error was known: boron in the first tens of nm, gate work function, oxide charge, quantum correction.

## Cards to try in 2D

- From the LDD cell: the `interst silicon` cards of `ted_boron.mod` and `boron silicon cl.ac=5e-9 cl.fac=1.9 cl.n=0`;
  `plus.n=1` on the LDD implants; delete the `Dix.0=0.116` line of the TEOS anneal.
- Before the S/D implants: `boron silicon cl.ac=0`; `plus.n=0.05` on both S/D implants.
- RTA: `diffuse time=0.01 temp=900 t.final=1050 nitrogen continue` between the two cards.
- Wells and gate anneal: leave for a second step. Ramp cards there change the channel doping, so the phosphorus
  trap capacity (`trap.max=1e14`, fitted to the long-channel PMOS VT) has to be refitted.

## Audit list

| # | Finding | Status |
|---|---|---|
| 1 | Trap burst at an isothermal `continue` with a new temperature (`solve_time.c`, `start_step`) | confirmed by runs |
| 2 | Regrowth (`sper.c:185`) clears Damage but not I311: 2.71e15 of 2.73e15 cm-2 remain in the regrown 84 nm | confirmed by a run; bites with `plus.n` on amorphizing implants |
| 3 | Default inert surface sink too weak: lambda 9.7 um at 900 C vs ~0.1 um (Lim 1995). `plus.n` with the defaults puts the LDD at 520 nm | confirmed by a run |
| 4 | `plus.n` has no dose saturation, ion or energy dependence (`implant.c`) | code reading |
| 5 | Clusters + act.tau double count deactivation in the S/D | confirmed by runs |
| 6 | `ted_boron.mod`: constant Ksurf, so lambda runs from 1 nm (800 C) to 2 um (1100 C); Krat=0 weakens OED. Use after the last oxidation only | arithmetic; OED not re-run |
| 7 | `BAsblock_set` (`block_set.c`): Jacobian term reuses `dval[is]` after `dact` was added; convergence only, clusters on only | code reading |
| 8 | Default D_I C_I* is within 1-23 % of Bracht from 750 to 1100 C; OED and flux equations consistent | checked, no error |

Possible fix for 1: call `ramp_track_defects(prev_temp, temp)` when `cont` and the temperature differs from `prev_temp`.
It changes every deck listed above, so their calibrations need a re-check.

## RIT Sub-CMOS source/drain with the same cards (1D, 2026-12-22)

The deck runs `method fermi`: no point defects, so no TED, no OED and no trap burst. Uniform wells, 15 nm oxide, deck implants and anneal.

| | xj N+ (nm) | Rs N+ (ohm/sq) | xj P+ (nm) | Rs P+ (ohm/sq) |
|---|---|---|---|---|
| shipped (`method fermi`) | 463 | 40.2 | 633 | 77.8 |
| `method fermi` + N+ activation card | 449 | 42.1 | - | - |
| `method two.dim`, no TED cards | 531 | 39.7 | 680 | 77.3 |
| `method two.dim`, all TED and activation cards | 519 | 41.3 | 677 | 77.2 |

The cards change little here (N+ 96 % active). Turning point defects on deepens the junctions by 47-68 nm, with or without the cards.
No SRP or measured junction depth exists for this process, so this shows no conflict; it does not validate the cards.
