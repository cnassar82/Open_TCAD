# UCB CMOS161 with real TED: calibration handoff (2026-12-23)

For whoever recalibrates UCB161 after the boron segregation and mesh-rebuild fixes. It lists every value I set, what it
was fitted to, how, and whether it still holds. Long tables and side studies are in `ted_oed_audit_20261222.md` ("the audit"). The
shipped calibration, which I started from, is in `ucb161_calibration_20261220.md`.

## 1. Read this first

- **Goal:** real transient enhanced diffusion (TED) in UCB161 while keeping the good fit. Transistor VT is a check, never a tuning target.
- **Nothing here is shipped.** `decks/ucbcmos161` and the SUPREM source are unchanged by me. All work is in scratch copies (section 9).
- **All my runs contain the old boron segregation flux.** It has two errors (found and fixed by another session, uncommitted
  on 2026-12-23: `src/diffuse/film_exchange.c`):
  1. Oxide at rest took up boron through its whole mesh cell. A BF2 extension under 7.5 nm oxide loses 42 % in the spacer anneal; about 6 % is right.
  2. Growing oxide took up about half the dopant it should.
- **Refit first:** boron segregation, then the NMOS channel, then the P-LDD. **Probably still good:** the N+ source/drain. Section 6 goes value by value.
- **Two things are still in the source as of commit ecebce8** and matter as soon as TED is on: the trap burst (4.1) and the implant
  damage in poly (4.6).

## 2. Builds used

| Name | Source | Extra change | Used for |
|---|---|---|---|
| installed | 61e41b3-dirty, Dec 22 09:01 | none | all 1D fits, first 2D pair |
| scratch A | same | '+n' damage in silicon only (4.6) | all 2D runs of Dec 22, 1D channel study |
| scratch B | 249a28f (implant averaging + mesh rebuild fix) | same | the 2D pair of Dec 23 with remeshing off |

None has `film_exchange.c` or the rebuild dose count of 2026-12-23. The installed build also predates 859cb57, which fixed the implant dose
in thick films, so **poly gates were underdoped in every run except scratch B**.

## 3. Measured data and conventions

All CMOS161 curves are in `decks/ucbcmos161/reference/ucbcmos161.json` (id in brackets).

| Quantity | NMOS | PMOS | Source |
|---|---|---|---|
| S/D profile | `nmos_sd_srp` | `pmos_sd_srp` | SRP, Figs. 7 and 6 |
| depth at 1e20 / 1e19 / 1e18 / 1e17 (nm) | 74 / 128 / 183 / 229 | 83 / 156 / 207 / 245 | read from the SRP |
| junction (nm) | 251 SRP, 250 Table 8 | 265 SRP, 260 Table 8 | |
| S/D sheet resistance (ohm/sq) | 40 | 80 | Table 8 |
| well sheet resistance (ohm/sq) | 710 (not usable: p-well in a p-wafer) | 770 | Table 8 |
| VT against L and body bias | `nmos_vt_vs_l_vbs0..3` | `pmos_vt_vs_l_vbs0..3` | Fig. 18 |
| gate C-V | `cv_measured` | none | Fig. 10, N+ gate |
| output, transfer | `nmos_idvd_vg1..4`, `nmos_idvg_measured_*` | same for PMOS | Figs. 17, 12, 11 |

Second process, used only as a check: CMOS180 S/D profiles (EECS-2008-168 Fig. 4, PDF page 18). I digitized them; the points are in the audit.

- **SRP and SRA measure carriers.** Compare them with the *active* profile, not the total.
- **Depth zero** of the SRP is the silicide top, 1.6 nm above the simulated silicon surface before the silicide.
- **SRP points shallower than 50 nm** were left out (70 nm in the N+ fit): silicide region. Points are about 12 nm apart, so errors below that are not resolved.
- **The channel SRP is not a target.** It reads 2-5x below the doping that the measured body effect needs, and UCB blames the SRP too.
- **VT** is the tool's `VT_lin`: linear extrapolation at maximum gm, VD = 0.05 V, minus VD/2. `vtl.py` gives it without the -25 mV.
- **Body-effect steps** (VT at 1-0, 2-1, 3-2 V body bias) measure the channel doping without any constant VT error. Measured, NMOS 2 um: 261 / 146 / 95 mV.
- `plus.n` = extra interstitials per implanted ion. Q = `plus.n` x dose.

## 4. What I did, in order

### 4.1 Removed the trap burst (numerical error, not a fit)
`diffuse ... temp=1050 continue` after a 900 C card keeps the 900 C trap filling, and the traps then release their interstitials at once: I/I* = 7-9
through the 5 s step. The shipped deck gets its "TED" from this. Fix in the deck, between the two RTA cards:
`diffuse time=0.01 temp=900 t.final=1050 nitrogen continue`

P-LDD depth at 1e17 after the RTA: 86.8 nm with the burst, 63.8 nm without.

**Not done:** the same jump sits in the well ramp (794/881/969/1056 C) and the gate anneal (850 -> 900 C). With ramp cards there, the n-well sheet
resistance goes 1113 -> 1034 ohm/sq (measured 770), and the PMOS channel phosphorus rises 14 % (0-100 nm). `trap.max` must be refitted with that change.

### 4.2 Turned TED on (literature values, not fitted to UCB161)
From the LDD cell on, after the last oxidation, the cards of `data/models/ted_boron.mod`: `Cstar`, `Ksurf`, `Krat`, and the boron clusters
`cl.ac=5e-9 cl.fac=1.9 cl.n=0`. They were fitted on 2026-12-01 to Packan, Stolk, Cowern and Lim, and tested on Michel 1987 (22 nm rms).
They must not be active during an oxidation: `Krat=0` weakens OED.

### 4.3 LDD damage: `plus.n=1` (assumed, not fitted)
The usual "+1" for a non-amorphizing dose, on both BF2 and both As LDD implants.

### 4.4 Removed the 3x slow boron ("fluorine") in the spacer anneal
The shipped card `Dix.0=0.116 Dip.0=0.137` before the 900 C TEOS anneal is gone; boron keeps `Dix.0=0.347 Dip.0=0.41` throughout.
Reason: with the burst gone and TED on, the full diffusivity gives the shipped P-LDD again.

| P-LDD after the RTA (1D) | 1e17 (nm) | 1e18 (nm) |
|---|---|---|
| shipped: burst, boron / 3 | 86.8 | 66.8 |
| no burst, full diffusivity, no TED | 86.1 | 68.6 |
| **no burst, full diffusivity, TED (used)** | **88.1** | **64.6** |

**There is no measured P-LDD profile.** The target was the shipped P-LDD, which the segregation error had already thinned. Redo this step.

### 4.5 Source/drain: damage and phosphorus activation (fitted, 1D)
Boron clusters off before the S/D implants (`boron silicon cl.ac=0`), because they count the deactivation twice with `act.tau` (P+ Rs 400).

**P+ damage: `plus.n=0.05`** (Q = 1.5e14). Chosen by hand from Q = 1e14, 1.5e14 and 2e14 against the SRP: junction 254 nm (measured 260), Rs 75 (80), 0.17 decades rms.

**N+ damage and activation**, fitted together by least squares:
- Parameters: `act.thresh`, a factor on `act.tau.0` (with E = 4.0 fixed), and `plus.n`. Phosphorus diffusivities unchanged.
- Targets: depth of the active profile at each of the 14 SRP points from 70 nm to just above the junction (weight 1 / 5 nm), and Rs = 40 (weight 1 / 10 %).
- Column: 0.05 um wide, 2-4 nm rows, starting from the As and B profiles after the spacer step. The 900 C 10 s PSG anneal is included.
- Result: 3.65e18, factor 7.5, 0.0653. Rounded cards:

`phosphorus silicon act.thresh=3.5e18 act.tau.0=3e-14 act.tau.E=4.0` and `plus.n=0.065` on the N+ implant.

| N+ (nm) | 1e20 | 1e19 | 1e18 | 1e17 | junction | rms error | Rs |
|---|---|---|---|---|---|---|---|
| measured | 74 | 128 | 183 | 229 | 251 | | 40 |
| shipped | 103 | 143 | 168 | 191 | 218 | 26 | 34 |
| **fitted, deck mesh** | 73 | 130 | 196 | 225 | 247 | **8** | 58 |
| **fitted, fine mesh** | 73 | 130 | 192 | 217 | 236 | **9** | 59 |

- **Rs stays at 58, measured 40.** On CMOS180 the sheet resistance from the SRA profile is itself 1.4-1.5x the four-point value, so this does not count against the fit.
- **`act.tau.E` is not determined.** The data fix only the 1050 C time constant (52 s).
- **Check on CMOS180, nothing refitted:** N+ error 28 -> 8 nm. P+ is not solved there: 31 nm (dual Pearson), 12 nm (single).

### 4.6 Implant damage in silicon only (source change, scratch only)
`src/implant/implant.c`, '+n' loop: `nd[k]->mater == Si || nd[k]->mater == Poly` becomes `nd[k]->mater == Si`.
With damage in the poly, boron there hardly moves. The P+ gate then has 4.6e18 instead of 4.9e19 active boron at the oxide, and PMOS |VT| rises by 59 mV.
**Commit ecebce8 still has the old line. TED on the PMOS needs this change; the user has not decided on it yet.**

### 4.7 Mesh (numerical, not a fit)
- **Uneven threshold implant:** the coarsened channel gave +-7 % dose along the 2 um gate. Fixed in the source by 249a28f (now 3.54-3.70e12 along the gate).
- **Every automatic remesh pushes channel boron deeper**, with the total conserved. **Still there in 249a28f.** Test (17 s): section 9.

Deck cards that avoid it (`process_keep.in`):

| Where | Card | Why |
|---|---|---|
| before the threshold implants | `method max.points=20000`, `regrid scale=0.7 hmin=0.005` | later steps keep this mesh |
| between the gate oxidation and its N2 anneal | `method max.points=40000 keep.grid` | no remeshing from here on |
| LDD cell | `regrid decades=0.5 hmin=0.005` removed | it smears too; the LDD moves by less than 2 nm |

- `keep.grid` must stay off while the gate oxide grows, or the oxide can stay one element thick.
- `regrid hmax=0.05 hmin=0.002` is wrong here: 50 nm channel elements and 15 % less dose.
- Side effect: with `max.points=40000` still set, the 2 um device mesh has 59,000 points instead of 16,000, and Genius is slower.

## 5. Results

Channel boron, 2 um NMOS, 0-100 / 100-200 nm (1e12 cm-2). The 1D column has the same segregation error, so agreement proves the mesh, not the boron.

| After | fine 1D | 2D, remeshing on | 2D, remeshing off |
|---|---|---|---|
| threshold implant | 3.68 / 0.29 | 3.70 / 0.32 | 3.66 / 0.32 |
| gate oxidation | 2.56 / 0.41 | 2.48 / 0.49 | 2.47 / 0.44 |
| RTA | 2.55 / 0.47 | 2.45 / 0.79 | 2.44 / 0.50 |

VT_lin (V) at 0 / 1 / 2 / 3 V body bias (PMOS as magnitudes):

| | L (um) | shipped deck | real TED | real TED, even implant | real TED, even implant, remeshing off | measured |
|---|---|---|---|---|---|---|
| NMOS | 2 | .670/.951/1.121/1.236 | .677/.959/1.131/1.250 | .704/.988/1.161/1.280 | .716/.997/1.146/1.242 | .671/.932/1.078/1.173 |
| NMOS | 1 | not run | .700/.984/1.153/1.265 | .694/.970/1.126/1.226 | not run | .685/.939/1.064/1.166 |
| NMOS | 0.4 | .647/.904/1.023/1.088 | .657/.916/1.041/1.108 | not run | .665/.903/.996/1.056 | .678/.898/.976/1.017 |
| PMOS | 2 | .622/.878/1.046/1.173 | .623/.877/1.045/1.172 | not run | not run | .602/.856/1.012/1.158 |
| PMOS | 1 | not run | .592/.839/1.001/1.123 | not run | not run | .581/.821/.964/1.096 |
| PMOS | 0.4 | .565/.788/.920/1.014 | .562/.781/.910/1.002 | not run | not run | .567/.765/.866/.957 |

- **The good shipped NMOS VT at 2 um is partly luck:** an uneven implant (-27 mV) hid part of an error. The clean value is about 45 mV too high.
- **Body effect:** remeshing caused most of the excess. NMOS 2 um steps are now 281 / 149 / 96 mV, measured 261 / 146 / 95.
- **Short gate:** from 2 to 0.4 um VT falls 51 mV; measured, it rises 7 mV. TED does not create the measured rise.

Other checks at 0.4 um, real TED (before the implant and remesh changes) against shipped:

| | NMOS TED | NMOS shipped | PMOS TED | PMOS shipped |
|---|---|---|---|---|
| ID-VD rms, % of full scale | 1.3 | 0.8 | 2.3 | 1.9 |
| K, uA/V2 (measured 68 / 28) | 69.1 | 69.6 | 28.6 | 28.1 |
| gamma1, V^0.5 (measured 0.37 / 0.33) | 0.455 | 0.453 | 0.390 | 0.398 |

Gate C-V in inversion: +0.065 fF/um2 mean error, shipped +0.124. Both turn on 0.1-0.2 V too early.

## 6. What still holds after the fixes

| Value or finding | Fitted by | Now |
|---|---|---|
| `boron /oxide Seg.0=875 Seg.E=0.91` | shipped | **Redo first.** Tuned with half the uptake. The other session proposes Fair and Tsai near-dry (0.58 at 1200 C, 0.64 eV) |
| `boron /oxide Trn.0=1e-8` | shipped (PMOS Delta L) | **Redo.** Tuned with the 42 % loss |
| boron x 1 in the spacer anneal (4.4) | me | **Redo.** My PMOS extension lost 36 % (0.4 um) and 26 % (2 um) of its boron there (60 nm outside the gate edge) |
| LDD `plus.n=1` | assumed | Keep, then check the P-LDD again |
| P+ `plus.n=0.05` | me | **Recheck** against the SRP; 1D, minutes |
| N+ `act.thresh`, `act.tau`, `plus.n=0.065` | me | Probably fine: phosphorus, no growing oxide. Rerun the 1D check, because the new flux covers phosphorus too |
| clusters off for the S/D | me | Holds: independent of segregation |
| `phosphorus trap.max=1e14` | shipped (PMOS 2 um VT) | **Recheck:** the phosphorus flux and the well ramp both change it |
| `act.poly` 1.35e19 P / 4e19 B | shipped (C-V, poly Rs) | **Recheck:** the film dose fix changes the poly doping |
| trap burst (4.1), damage in poly (4.6) | findings | Hold; both still in the source |
| remesh smearing (4.7) | finding | Holds on 249a28f. Not tested with the new rebuild dose count |
| NMOS 2 um about 45 mV too high | finding | **Open again.** Extra boron uptake lowers VT, so do not look for another cause before segregation is redone |

**How sensitive the NMOS is:** in 1D, the gate oxidation step already takes about 1.0e12 of the 4.0e12 cm-2 boron out of the top 200 nm. Removing another
1e11 cm-2 near the surface lowers VT by up to 38 mV (q dN / Cox, hand estimate). Correct uptake with today's `Seg` may therefore overshoot far below 0.67 V.

## 7. Suggested order

1. **Freeze the source.** Commit and build the segregation and rebuild fixes. Get the user's decision on 4.6. Old saved wafer steps must not be reused.
2. **Mesh check.** Run the NMOS 2 um process only, and compare the channel boron with a fine 1D column after each step. Go on when 100-200 nm agrees within about 5 %.
3. **Segregation.** Set `Seg` from published data, not from VT. This is the user's decision, since it also changes the other flows.
4. **Wells and channel, 2 um.** Add ramp cards to the well ramp and gate anneal, then refit `trap.max`. Judge by the body-effect steps first and the VT offset last.
5. **Gate.** Recheck `act.poly` with the C-V curve and the poly sheet resistance.
6. **P-LDD.** Redo 4.4 with the right dose. Targets: PMOS Delta L 50 nm, VT against L, and K.
7. **Source/drain.** Rerun the N+ and P+ columns, first unchanged. Then check CMOS180, also unchanged.
8. **Transistors.** 2 um first, then 1 and 0.4 um. After that Sub-CMOS and CMOS180 with the same parameters.

## 8. Tried and rejected

- **{311} defects only below the regrown layer:** 8.3 instead of 9.0 nm error. Needs a source change; not worth it.
- **Lower phosphorus diffusivity (down to x 0.06) or Solmi's solubility:** did not resolve the SRP-Rs conflict.
- **Implanted P above `act.thresh` starts inactive, diffused P active:** 26 nm error.
- **Constant 0.1 um interstitial recombination length instead of `ted_boron.mod`:** P-LDD 128 nm deep.
- **RIT Sub-CMOS as a TED check:** its deck runs `method fermi`, without point defects, and has no measured profile.

## 9. Files

Home disk, base `~/.cache/open-tcad-lateral-trial/`:

| Path | What |
|---|---|
| `ted3/ucbcmos161/process_shipped.in` | copy of the shipped deck |
| `ted3/ucbcmos161/process.in` | real-TED recipe (4.1-4.5) |
| `ted3/ucbcmos161/process_mesh.in` | same, even threshold implant |
| `ted3/ucbcmos161/process_keep.in` | same, remeshing off: **start from this one** |
| `ted3/ucbcmos161/genius/*.inp` | test cards; the output sweep is removed for 1 and 2 um |
| `ted3/ucbcmos161/runs/fab/segments/` | all 2D runs (list below) |
| `work/newsrc/suprem4`, `work/newbuild` | scratch B source and build |
| `work/fabN.py`, `work/launchN.sh` | run a 2D pair with a chosen build, memory and CPU capped |
| `work/chlib.py`, `chrun.py`, `ch2lib.py` | 1D channel column and its comparison with 2D |
| `work/ch/gate_ox_remesh_x3/case.in` | remesh test: 100-200 nm boron should stay at 0.495e12, gives 0.572e12 |
| `work/handoff_20261223/scratchpad/` | copy of the 1D fit scripts and their runs |

In that copy: `lib1d.py` (run, read), `nfit.py` (scores), `opt2.py` (N+ fit; result `opt2_cap_ss_noV.json`), `scan.py` (S/D damage),
`ldd2.py` (P-LDD), `rta1.py` (trap burst), `wells.py`, `sd180.py` and `back180.py` (CMOS180), `c180/sra180.json` (digitized SRA), `vtl.py` (VT),
`sup/` (scratch A build). The scripts hold absolute paths to `/tmp/claude-1000/s/109199171189/scratchpad`; replace those first.
`fabM.py` reuses saved steps of another build on purpose. Do not use it after a source change; use `fabN.py`.

2D runs (time stamps in `segments/`, all 2026-12): shipped 0.4 um 22-140510 (N) and 22-142038 (P); shipped 2 um 22-205739 (N), 22-205819 (P);
TED 0.4 um 22-183933 (N), 22-183802 (P); TED 2 um 22-193730 (N), 22-195421 (P); TED 1 um 22-201910 (N), 22-203759 (P);
even implant 2 um 22-220544, 1 um 22-220347 (N); remeshing off 2 um 23-053215, 0.4 um 23-052455 (N).

Measured run times on 2 cores, two devices at once: process 24-31 min from the bare wafer with remeshing off, Genius transfer at 4 body biases 48 min
on the 16,000-point mesh and about 75 min on the 59,000-point mesh. A 1D S/D or channel column takes seconds.

## 10. Statements of mine that were wrong

- "The channel has 30 % too much doping": it was remesh smearing.
- "The interstitial burst pushes boron through the poly": the opposite, the damage in the poly held it back.
- "SRP and Rs agree if the top 50 nm is fully active": the CMOS180 data show it is not.
- "The shipped 2 um NMOS VT is 60 mV high": an outdated number; it is 0.670 V.
