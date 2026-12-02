# Validation suite (1D, literature data)

Small 1D SUPREM-IV cases against digitized literature measurements; each runs in seconds to a minute.
The papers stay out of git (`literature/`, listed in `suprem4/doc/literature.md`); each case keeps
the digitized points, the source, and how they were digitized and checked in `reference.json`.

| Case | Data | Tests | Status (2026-12-01) |
|---|---|---|---|
| `oxidation_massoud1985` | Massoud et al., JECS 132, 1745 (1985), Fig. 2 + Table III | dry O2 rate constants and the thin-oxide regime, 800-1000 C, 15-600 A | SUPREM defaults: 5-22 % rms (all fail, too thin); `oxidation_massoud1985.mod`: 2.6-3.2 % at 800-950 C (pass), 5.2 % at 1000 C (the paper's own Arrhenius fit is 8-12 % below its Table III there) |
| `ted_stolk1997` | Stolk et al., JAP 81, 6031 (1997), Fig. 12 (+ Fig. 6) | time-averaged I/I* vs depth at 790 C (10, 30 min) and 670 C (15 min, 1 h, 5 h): the interstitial part of TED, independent of B clustering | prototype only (no SUPREM model yet), see below |
| `ted_stolk1997_fz` | Stolk et al. 1997, Fig. 1: 30 keV B 1.5e14 into FZ Si, 800 C 35 min, SIMS + carriers | TED of an implanted B profile in device-like material: {311} release, free I, B clustering (immobile, inactive peak) | prototype (proto.py), see below |
| `ted_packan1990` | Packan & Plummer, APL 56, 1787 (1990), Fig. 4 | B profile motion vs 29Si dose (1e12-1e14) at 800 / 900 / 1000 C; intrinsic B, FZ: the interstitial budget without clustering | prototype fit, 4.2 % rms (below) |
| `ted_cowern1990` | Cowern, Janssen & Jos, JAP 68, 6191 (1990), Fig. 4(a) | 25 keV B 2e13 / 3e14, 900 C 15 min: dose dependence of TED at another temperature | prediction (no fit): 2e13 under, 3e14 over (below) |
| `ted_eaglesham1994` | Eaglesham et al., APL 65, 2305 (1994), Fig. 1 + 4b | transient enhanced diffusion of B marker spikes from a +1 interstitial excess, 815 C | no {311} model yet: inert diffusion under-broadens the deep spikes (peaks 1.4-1.7x), free +1 interstitials wash them out (0.2-0.4x); the {311} model must land in between, with Fig. 4b (5e13, 0.024 / s) for its release rate |

    python3 decks/validation/<case>/case.py [--models default|calibrated|FILE] [--out DIR]

`common.py` has the 1D column, the runner (`suprem4/tools/launch_suprem4.sh`, so `build/latest` unless
`SUPREM4_BUILD` is set) and structure readers.  Outputs go to `<case>/out/` (not in git).

## {311} prototype (ted_eaglesham1994/proto311.py, 2026-12-01)

Python 1D model (B, free I, I stored in {311}; SUPREM's default I and B parameters; release k_r from
Fig. 4b), seconds per run.  Findings, at the measured 10 min:

| Variant | spike peaks / SIMS (0.07 -> 0.66 um) |
|---|---|
| {311} store, or free +1 (same: the release timing hardly matters) | 0.25 0.22 0.48 0.41 0.42 0.38 |
| + bulk trap, diffusion length 0.3 um | 0.28 0.27 0.72 0.72 0.87 0.94 |
| + bulk trap 0.1 um | 0.34 0.46 1.68 2.02 2.58 2.63 |
| + B immobile above 1e18 / 3e18 (crude clustering), trap 0.3 um | 0.33 0.34 2.1 ... / 0.28 0.27 0.73 ... |

- The deep spikes fix the interstitial diffusion length (a bulk trap, ~0.2-0.3 um).
- The shallow spikes cannot be matched with SUPREM's D_I C_I* (1.9e3 /cm/s at 815 C, Bracht's
  high-temperature value): releasing 5e13 through the surface needs I/I* ~ 1e3 for ~40 s, which
  destroys them.  Either D_I C_I* at 815 C is much larger (as TED-based extractions suggest), or the
  interstitials leave another way; these 1-2e19 spikes also cluster, which hides the difference.
- Needed: low-concentration marker data (no clustering) at several temperatures / doses, e.g. Stolk
  et al., J. Appl. Phys. 81, 6031 (1997), and a low-temperature D_I C_I* (Cowern et al.).

### Version b (proto311b.py): trap-limited transport + B clustering (Stolk et al. 1997)

Stolk et al., JAP 81, 6031 (1997) (`literature/stolk1997.pdf`) and Cowern et al., PRL 69, 116 (1992)
(`literature/cowern1992.pdf`): in MBE superlattices (C ~1e18) interstitial transport is trap-limited,
D_I^eff = 1.3e-12 cm2/s at 790 C (Ea ~3.8 eV) vs SUPREM's free D_I ~6e-10; Eaglesham's Fig. 1 is Stolk's
Fig. 11a at the calibrated sample temperature 790 C; {311} decay K311 Ea = 3.8 +- 0.2 eV; B clustering
dBc/dt = 4 pi a_c D_B B_s^2 (a_c = 0.5 A).  Saturable traps with D_eff set to Stolk's value give, with no
fitting, I/I* ~110-310 near the damage at 10 min and 27-63 at 30 min (Stolk Fig. 12a: ~200 and ~60).
Spike peaks / SIMS at 10 min: 0.59 0.49 1.41 1.22 1.34 1.25 (clustering freezes the deep 1.7e19 peaks,
which Stolk finds mobile); next: the clustering kinetics and Stolk's 1e18 superlattice (Fig. 14a, no
clustering) and multi-temperature data (Figs. 5, 12, 15).

### Interstitial transport in MBE markers (ted_stolk1997, 2026-12-01)

Fig. 12 against proto311b (release K311 3.8 eV, +1 store) with interstitial traps:
- reversible traps tuned to Stolk's D_eff (1.3e-12 cm2/s at 790 C): right near the damage at short times, but
  a buffered profile keeps spreading at 670 C (data: stationary, L = 480 A, up to 1 h); rms ~1.3 decades;
- an irreversible saturable sink for the excess (capacity T, radius a_T; best T ~3e18, a_T 0.35 A, i.e.
  4 pi a_T T as Stolk's estimate): 790 C within 0.2-0.4 dec, 670 C too strongly captured early and saturated
  late; rms ~1.0 decade.  No (T, a_T, K) fits both temperatures.
Stolk fits each temperature with a different picture (pure D_eff at 790 C, stationary sink at 670 C); a
consistent model needs the carbon reactions (C_s + I <-> C_i, C_i + C_s -> C_iC_s).  This physics is specific
to MBE marker material (C ~1e18); CZ / FZ device wafers have far less carbon.  Decision pending: model the
carbon chemistry, or validate {311} + B clustering on implanted B in FZ Si (Stolk Figs. 1 / 18a) instead.

### Implanted B in FZ Si (ted_stolk1997_fz/proto.py, 2026-12-01)

Literature parameters only: +1 store, K311 (3.8 eV, Stolk / Eaglesham), SUPREM's D_I and I*, B clustering
4 pi a_c D_B B_s^2 with a_c = 0.5 A (Stolk eq. 6b), free I transport (FZ: no carbon traps).

| Variant | SIMS rms | 1e17 depth (um) | active B at the peak |
|---|---|---|---|
| as-implanted / measured | | 0.335 / **0.433** | SRP ~2.7e18 |
| {311} store, no clustering | 0.37 dec | 0.523 | (all active) |
| + clustering (Stolk, no reverse) | **0.18 dec** | **0.416** | 2e17 (clusters nearly all B) |
| + clustering with an equilibrium level B_eq = 2e18 | 0.21 dec | 0.50 | 1.8e18 |

- The model structure reproduces TED of implanted B in FZ Si (tail motion, immobile peak) from literature
  parameters; the remaining error is the integrated enhancement: with the physical cluster equilibrium (active
  plateau ~2e18 as measured) the tail moves ~1.7x too far, i.e. ~3x too much time-integrated I/I*.
- Candidates, not separable with this one dataset: D_I C_I* at 800 C (SUPREM / Bracht high-T value), the
  number of interstitials (+1 vs the measured B dose), interstitials bound in B clusters (taken from the total
  budget, incl. the {311} store).  Needs a second FZ dataset (other dose / temperature).
- The digitized annealed SIMS has two small branch-switching steps (0.27, 0.38 um).

### Interstitial budget from Packan & Plummer (ted_packan1990, 2026-12-01) and the FZ prediction

`ted_packan1990/proto.py`, fitted to the 15 points of Fig. 4 with three physical parameters (`fit.json`):
- N_F = 3.8e13 cm-2 free interstitials from Frenkel pairs (180 keV Si; dose-independent: Cowern 1992's
  low saturation dose), on top of +1 per ion stored in {311} above 5e12 cm-2;
- D_I C_I* = 0.42 x SUPREM's at 1000 C with activation 3.8 eV instead of 4.8 (-1.02 +- 0.03 eV), i.e. 2.4x
  SUPREM's at 800 C; rms 4.2 %.  SUPREM's defaults: rms 65 %, temperature trend inverted in strength.

Independent prediction of Stolk's FZ profile (ted_stolk1997_fz, nothing refitted; cluster equilibrium =
Cowern 1990's C_enh 3.5e18 at 800 C): 1e17 depth 0.441 um (measured 0.433; SUPREM defaults 0.530), active
peak 2.8e18 (SRP 2.7e18), carriers 0.10 dec, SIMS 0.16 dec (`ted_stolk1997_fz/out/prediction.png`).
The model to port to SUPREM: {311} store (+1, K311 3.8 eV), Frenkel floor (scaled by ion / energy), D_I C_I*
(3.8 eV), B clustering 4 pi a_c D_B (B_s^2 - C_enh^2) with C_enh ~ n_i (Cowern 1990 Fig. 6).

### Cowern 1990, 900 C dose series (ted_cowern1990/predict.py): open discrepancy

Prediction with the Packan D_I C_I*, Stolk {311} release and the paper's C_enh = 8e18 (1e17 depth, um):

| | as-implanted | SIMS | model | + Frenkel 1e13 + 1 I per clustered B |
|---|---|---|---|---|
| 2e13 | 0.272 | 0.299 | 0.283 | 0.287 |
| 3e14 | 0.333 | 0.424 | 0.518 | 0.472 |

The measured TED depends weakly on dose (Cowern: saturates near 3e14); the +1 store scales linearly.
Interstitials bound in B clusters (physical, Stolk Fig. 8) remove half of the 3e14 excess; the rest is likely
extrinsic physics in the 1e18-5e18 shoulder above n_i (charged interstitials, SUPREM's own charge-state model),
to be checked in the SUPREM implementation rather than with more prototype parameters.

### SUPREM port, steps 1-2 (2026-12-01)

1. `I311` species ({311} store, release k311 3.8 eV) and `implant ... plus.n=1` (23c1753).  Verified: the store
   fills with the dose and releases as exp(-k311 t); with a sink-like surface SUPREM is within ~15 % of the
   1D prototype (the rest: SUPREM's vacancy / charge-state physics).
2. Interstitial parameters fitted in SUPREM itself (`ted_packan1990/fit_suprem.py`, `fit_suprem.json`), 15
   points, rms 5.6 %: D_I C_I* 0.26x SUPREM's at 1000 C with activation 3.63 eV (C_I* re-activated, D_I
   kept); Frenkel floor 4.6e13 cm-2 (180 keV Si); interstitial surface recombination >= 3e-2 cm/s (sink-like,
   at the fit bound; 1e2 cm/s is too stiff for the time stepper).  SUPREM's default Ksurf (~1e-5 cm/s at
   800 C) gives 1.5-2x too much TED.
Next: boron clustering (static, inactive peak; C_enh ~ n_i), then Stolk FZ and Cowern in SUPREM.

### SUPREM port, step 3: boron clusters as a species (2026-12-01)

Clustered boron is the immobile pseudo species BCL (index 28, `diffuse/active.c boron_clusters`): the boron
solution stays the total, active (flux-carrying) boron is capped at total - BCL, clusters form under I/I* > 1 at
Stolk's rate 4 pi a_c D_B(S) (u^2 - C_enh^2) above C_enh = cl.fac x n_i, and dissolve with boron's act.tau
otherwise.  Cards: `boron silicon cl.ac=5e-9 cl.fac=1.9 [cl.n=...]` (off by default).  A first attempt that
clustered through the active field alone leaked (fresh and clustered boron indistinguishable) and was replaced.
Also fixed: profile-loaded dopants had no activation kinetics (no active field during the diffusion).

Stolk FZ in SUPREM (`ted_stolk1997_fz/suprem_case.py`; interstitials from the in-SUPREM Packan fit, cl.n 0):
1e17 at 0.446 um (0.433), peak total 5.9e18 (8.7e18), clustered 3.4e13 cm-2, SIMS 0.20 dec, carriers 0.08 dec.
Open: (1) boron piles up at the surface (1.4e19): the pair flux J ~ grad(B I/I*) with the sink-like surface of
the Packan fit; the surface recombination needs a joint calibration (Packan + Stolk + Cowern); (2) cl.n > 0
(interstitials bound in clusters, needed for Cowern's 3e14) is too stiff without its Jacobian terms.

### Phase 1: solver checks (2026-12-01)

- Cluster-interstitial binding (cl.n) was too stiff: fixed with (a) the exact d BCL / d I in the interstitial
  Jacobian and (b) a formation rate driven by the interstitial excess, D_B Fi (S - 1), continuous at S = 1
  (D_B(S) jumped at S = 1 and stalled Newton).  cl.n 0 / 0.5 / 1 now take 28-31 steps (4 s); Stolk FZ with
  cl.n = 1: 1e17 at 0.4305 um (0.433), SIMS 0.174 dec.
- Time-step refinement: rel.error 1e-3 -> 1e-4 on boron and interstitials (27 -> 157 steps) changes the
  profile by 0.007 dec rms, the tail by 1e-4 um: converged.  (rel.error is per species: `method boron rel.error=`.)
- The backward-Euler integrator refuses custom transient terms (interstitials): no BE cross-check possible.
- Boron conservation: CORRECTED.  The earlier "+3.9 % with the activation kinetics" came from `print.1d layers`,
  whose integral interpolates along a line and is wrong across the steep surface pile-up.  The solver's own
  inventory (sum of C x control area after every accepted step, `SUPREM4_INVENTORY_DIAG=1`, diffuse/time.c) is
  conserved to machine precision: 1e-16-2e-15 per step with I311 + activation kinetics, and with the cluster
  species (closed surface).  The activation kinetics and the CMOS161 default set are not affected.
- On a bare surface SUPREM evaporates boron (boron /gas Trn.0 = 27.9, 2.48 eV): 2-3 % of the Stolk dose with
  the surface pile-up; physical model, not a leak.

### Phase 1 complete, Phase 2 calibrated but NOT accepted (2026-12-01)

Phase 1 (solver): conservation exact (above); time-step refinement converged (rel.error 1e-3 vs 1e-4: 0.0016 dec
rms); cl.n stiffness fixed; restarts ('diffuse ... continue') pass for Ksurf <= 1e-2 cm/s.  Open bug, documented:
with Ksurf = 3e-2, the {311} store and no activation kinetics, a restart at 3.5 min fails (a surface-node
interstitial update goes negative independently of dt); reproducer ted_stolk1997_fz/out_suprem/seg_nokin.

Phase 2 (`ted_joint/fit.py`, `fit.json`): Packan + Stolk FZ + Cowern 900 C, datasets weighted equally, free
D_I C_I* (scale, activation), Ksurf (<= 1e-2), cl.n; fixed k311, a_c, C_enh = 1.9 n_i, Frenkel floor (0 for B).
Result: D_I C_I* 0.53x SUPREM's at 1000 C with activation 3.78 eV (same as the independent prototype fit),
Ksurf 5e-3 cm/s, cl.n 1.09 +- 0.51; scale / activation / Ksurf correlated |r| 0.93-0.97 (a combination is
determined, not each).  Errors (ln rms): Packan 0.20 (alone 0.056), Stolk 0.41, Cowern 0.68; 1e17 depths: Stolk
0.400 (0.433), Cowern 2e13 0.282 (0.299), 3e14 0.449 (0.424).
Acceptance (`ted_joint/accept.py`, `accept.json`, `heldout.png`): restart (10 segments) and refinement pass;
held-out Cowern 800 C (Fig. 1a, 2e14, 15 min / 4 h) FAILS: peak, shoulder and tail to ~5e17 right, but the deep
tail below ~3e17 too short (1e17 at 0.369 / 0.376 um vs 0.411 / 0.438; ~1 dec rms over the tail points).
Interpretation: the measured c-Si TED tails are exponential and keep advancing at 800 C; a Fickian pair-diffusion
model cannot make them.  Missing physics candidates, in order: boron interstitial long-range migration (kick-out,
non-Fickian tails: Cowern 1990 / 1992), +n / Frenkel source for B implants (set to 0 here), C_enh(T).
The TED parameters are therefore NOT put into calibrated_2026.mod.

### Diagnosis of the Phase 2 failure (2026-12-01, fit-set data only; the held-out set stays unused)

Two hypotheses refuted:
1. Non-Fickian kick-out tails (B_i migration): the held-out tail decays ~1 decade / 0.13 um (57 nm length), but
   Cowern's migration length is 0.07 nm exp(0.4 eV/kT) ~5 nm at 800 C: an order of magnitude too short.
2. Interstitial under-saturation after TED: Stolk run, I at 0.4 um 6e12-2e13 at 35-240 min vs I* ~3.5e12
   (S ~2-5, a mild supersaturation).  (An earlier estimate of 36 nm normal diffusion in 4 h at 800 C was an
   arithmetic error: sqrt(2 D t) = 11 nm.)
Sensitivity of the 1e17 depth to the B-implant terms (joint-fit parameters; Stolk 800 C 1.5e14 / Cowern 900 C
2e13 / 3e14; data 0.433 / 0.299 / 0.424 um):

| change | Stolk | Cowern 2e13 | Cowern 3e14 |
|---|---|---|---|
| joint fit | 0.400 | 0.282 | 0.449 |
| +n 1.4 | 0.425 | 0.284 | 0.498 |
| Frenkel floor for B 1e13 | 0.405 | 0.285 | 0.454 |
| cl.n 0 | 0.413 | 0.282 | 0.480 |
| C_enh = n_i | 0.390 | 0.282 | 0.403 |

No term moves 800 C / 1.5e14 up and 900 C / 3e14 down, as the data require: a mechanism that removes
interstitials at high dose and higher temperature is missing.  Candidate (Stolk 1997 Sec. III, Fig. 10): above
~1e14 cm-2 {311} defects unfault into dislocation loops, far more stable interstitial sinks / stores.  The Cowern
2e13 deficit (-17 nm) responds to nothing and is near the +-10 nm reading uncertainty of that figure.

### Loop-sink test and the real cause of the held-out failure (2026-12-01)

Test of the proposed {311} -> loop sink before implementing it: a sink can only remove interstitials, so the fit
was redone without Cowern 900 C / 3e14 (`ted_joint/fit.py --drop 3e14 --out fit_no3e14.json`; then
`TED_PARAMS=fit_no3e14.json accept.py`).  Result: D_I C_I* 0.15x at 1000 C, activation 3.36 eV, Ksurf 8.7e-3,
cl.n 1.62; Stolk 1e17 depth 0.426 um (0.433), Cowern 2e13 0.288 (0.299), Packan 0.21 ln rms.  The held-out case is
unchanged: 1e17 at 0.364 / 0.380 um (15 min / 4 h; data 0.411 / 0.438), ~1 dec rms.  A high-dose sink cannot fix
it; the loop model was not built.  (`build/latest` had to be rebuilt first: it pointed at a build without the
TED cards; the committed fit reproduces exactly on native64_20261201_9ab4074.)

The data themselves are consistent at 800 C: Stolk 1.5e14 moves 0.335 -> 0.433 um in 35 min, Cowern 2e14
0.330 -> 0.411 (15 min) -> 0.438 (4 h).  The model moves Stolk +91 nm but Cowern only +34 nm.  Single-factor
variants of the held-out case (`ted_joint/heldout_variants.py`, fit_no3e14 parameters, 15 min):

| variant | 1e17 depth (0.411) | rms (dec) |
|---|---|---|
| as fitted (cl.n 1.62) | 0.364 | 1.07 |
| cl.n = 0 | 0.458 | 0.31 |
| no clusters at all | 0.465 | 0.48 |
| no oxide cap | 0.363 | 1.09 |

Cause: the interstitials bound in boron clusters (cl.n).  Cowern's 800 C peak (1.7e19, 4.9x C_enh) is 2x Stolk's,
so a fixed cl.n locks up most of the +1 interstitials there; the fit sets cl.n from the 900 C / 3e14 case alone.
The oxide cap is irrelevant.  With cl.n = 0, Cowern 900 C / 3e14 becomes too deep (0.480 vs 0.424, sensitivity
table above): the fixed-stoichiometry binding is the mis-specified term, not a missing sink.
Note: the held-out set has now been looked at in three diagnoses; it is no longer a clean blind test.

### Cluster time line: S-dependent release ruled out (2026-12-01, `ted_joint/cluster_timeline.py`)

Joint-fit parameters, restarts at the listed times, Cowern 900 C / 3e14 and 800 C / 2e14 (1e17 depth, um):

| | 900 C 2 s | 15 s | 900 s | 800 C 10 s | 100 s | 900 s |
|---|---|---|---|---|---|---|
| cl.n 1.09 | 0.360 | 0.424 | 0.449 | 0.332 | 0.346 | 0.369 |
| cl.n 0 | 0.420 | 0.472 | 0.480 | 0.337 | 0.388 | 0.410 |

- 900 C: all 1.2e14 clustered B forms within 2 s, during the {311} burst; the burst sets the depth by 15 s.  With
  cl.n 1.09 the 15 s depth equals the data (0.424); the later +25 nm comes from clusters dissolving
  (1.2e14 -> 7.4e13, boron act.tau) and returning their bound interstitials.
- 800 C: clusters form over ~100 s, alongside the {311} release, and bind 1e14 interstitials: -41 nm.  With
  cl.n 0 the held-out 15 min depth is 0.410 (data 0.411).
Consequence: releasing bound interstitials as S falls (the proposed "option 1") adds TED in both cases, which is
the wrong direction at 900 C.  The binding per clustered B is similar in both cases (~1e14), and the data
want it at 900 C / 3e14 but not at 800 C / 2e14.  So the discriminating physics is not in the cluster-
interstitial balance.  With cl.n = 0 both 800 C cases are within 20 nm and only the 900 C high-dose burst is
too strong (by 0.05 um, already at 15 s).

### {311} release rate at 900 C: no lever (2026-12-01, `ted_joint/k311_scan.py`)

Cowern 900 C, cl.n 0, joint-fit D_I C_I* and Ksurf, k311.0 scaled by f (k311 at 900 C 0.53 ... 0.0045 /s; Stolk's
+-0.2 eV pinned at 815 C allows only +-17 %): 1e17 depth 0.480-0.482 (3e14) and 0.281-0.282 (2e13) for f = 1.17 ...
0.03, 0.476 at f = 0.01.  The TED depth is set by the interstitial inventory (+1) and D_I C_I*, not by how fast
the store releases it.  The 900 C / 3e14 excess is not a release-rate effect either.
Fallback (agreed): cl.n = 0, fit on Packan + Stolk + Cowern 2e13 (`fit.py --drop 3e14 --cln 0 --out fit_cln0.json`),
900 C / 3e14 documented as out of scope.

### Fallback fit with cl.n = 0 (2026-12-01, `ted_joint/fit_cln0.json`, `accept_fit_cln0.json`): NOT accepted

Packan + Stolk FZ + Cowern 2e13, cl.n fixed 0: D_I C_I* 0.97x SUPREM's at 1000 C, activation shift -0.74 eV
(sd 0.08), Ksurf 1.4e-4 cm/s (ln sd 0.26); correlations <= 0.58 (well determined, unlike the joint fit).
Errors (ln rms): Packan 0.23, Stolk 0.38 (1e17 at 0.428, data 0.433), Cowern 2e13 0.22 (0.293 vs 0.299).
Held-out Cowern 800 C: 0.20 / 0.21 dec rms (was ~1 dec); 1e17 at 0.438 / 0.440 (data 0.411 / 0.438): the model
finishes the transient by 15 min where the data still move.  Restart, refinement, conservation pass.
But Cowern 900 C / 3e14 with these parameters: 1e17 at 0.740 um (data 0.424).  The low Ksurf that the 800 C data
prefer lets a 900 C high-dose burst run away; this dose / temperature range is ordinary CMOS (wells, LDD), so it
cannot be declared out of scope.  calibrated_2026.mod unchanged.
Surfaces in the decks: Packan and Stolk anneal with a bare surface (/gas), Cowern (fit, held-out) is capped with
300 nm CVD oxide (/oxide), and the fits used one Ksurf for both.

### Separate Ksurf for bare and oxide-capped surfaces (2026-12-01, `fit.py --cln 0 --split-ksurf`)

Full fit set (Packan, Stolk, Cowern 2e13 + 3e14), cl.n 0, free D_I C_I* (scale, activation), Ksurf /gas, Ksurf
/oxide (`fit_split.json`): scale 1.01, activation shift -0.60 eV (sd 0.07), Ksurf(gas) 5.3e-4, Ksurf(oxide)
8.5e-2 cm/s (undetermined above ~1e-2: sink-like plateau, ln sd 8.5).  1e17 depths: Stolk 0.423 (0.433), Cowern
2e13 0.279 (0.299), 3e14 0.435 (0.424); Packan 0.16 ln rms.  Held-out 800 C: 0.413 / 0.416 (0.411 / 0.438),
0.28 / 0.45 dec rms (shoulder 0.3-0.35 um 1.5-2x high, no tail growth 15 min -> 4 h); restart / refinement pass.
Caveat found: Packan grew a 30 nm oxide before the implants and does not strip it (C-V profiling); the Packan
decks anneal a bare surface.  With that oxide kept and the split parameters, Packan goes 0.16 -> 0.37 ln rms
(900 / 1000 C 30-40 % short; `ted_joint/packan_oxide.py`), i.e. Packan's Si/SiO2 interface is not the sink Cowern's
needs, unless the Frenkel floor N_F (fitted only to Packan with a bare surface) changes.  Next run:
`--packan-oxide --fit-nf`.

### Packan with its oxide kept, N_F free (2026-12-01, `fit.py --cln 0 --split-ksurf --packan-oxide --fit-nf`)

`fit_split_pkox.json`: D_I C_I* 0.64x at 1000 C, activation shift -1.18 eV, Ksurf(gas) 7e-5, Ksurf(oxide) 4.6e-2
(sink-like, undetermined), N_F 1.2e14 (180 keV Si; was 4.6e13 with a bare surface); scale / activation
correlated -0.96 again.  Fit set: best so far (Packan 0.12 ln rms, Stolk 0.423, Cowern 2e13 0.279, 3e14 0.436).
Held-out 800 C FAILS again: 0.380 / 0.383 um (0.411 / 0.438), 0.76 / 0.92 dec.  Solver checks pass.

Summary of the variants (1e17 depth, um; held-out rms in dec):

| variant | Stolk 0.433 | Cw 2e13 0.299 | Cw 3e14 0.424 | held-out 15 min 0.411 | 4 h 0.438 | held-out rms |
|---|---|---|---|---|---|---|
| joint, cl.n 1.09, one Ksurf | 0.400 | 0.282 | 0.449 | 0.369 | 0.376 | 0.95 / 1.02 |
| cl.n 0, no 3e14 | 0.428 | 0.293 | 0.740 | 0.438 | 0.440 | 0.20 / 0.21 |
| cl.n 0, split Ksurf, Packan bare | 0.423 | 0.279 | 0.435 | 0.413 | 0.416 | 0.28 / 0.45 |
| cl.n 0, split Ksurf, Packan oxide, N_F free | 0.423 | 0.279 | 0.436 | 0.380 | 0.383 | 0.76 / 0.92 |

Reading: the sink-like Si/SiO2 interface is what makes Cowern 900 C / 3e14 work, but at 800 C the same sink takes
too much from the (capped) held-out implant whenever D_I C_I* has the lower activation that Packan-with-oxide
prefers.  The temperature dependence of D_I C_I* and the oxide-interface recombination are not separable with
these data (corr -0.96 / -0.89).  A temperature-activated Ksurf(oxide) would close it, but would be fitted on the
held-out set.  Independent data needed: Lim, Rafferty & Klemens, APL 67, 2302 (1995) (surface recombination
length at 800 C from surface-etch experiments) and Michel et al., APL 50, 416 (1987) (B TED 800-1000 C).
calibrated_2026.mod unchanged.

### Lim, Rafferty & Klemens 1995: the bare surface is a sink (2026-12-01, `ted_lim1995/`)

New independent dataset (PDF from the user): 180 keV Si 2.7e13 damage (the Packan source) above a 200 keV B
marker; the bare surface (TEOS stripped in HF) is etched back 0-0.26 um toward the damage before 2 h at 800 C in Ar.
Fig. 2 digitized (`reference.json`; the text's 430 A at 650 A contradicts the figure and is not used).  The paper
extracts lambda = D_I / k_I ~ 0.1 um: a strong sink.  SUPREM (`suprem_case.py`, Packan-oxide split parameters,
Ksurf(gas) scanned; Dt in nm2, data 2485 ... 445, +-300):

| Ksurf (bare) | unetched Dt | chi (abs.) | chi (shape, normalized at 0) |
|---|---|---|---|
| 1e-5 | 10471 | 24 | 1.92 |
| 7e-5 (split fit) | 4522 | 4.8 | 0.62 |
| 1e-4 | 4141 | 3.7 | 0.55 |
| 1e-3 | 3307 | 1.3 | 0.81 |
| 1e-2 | 3222 | 1.1 | 0.86 |
| 1e-1 | stalls at the first step (known stiffness above ~3e-2) | | |

The etch-depth shape alone excludes only Ksurf <~ 1e-5; the absolute TED of the same damage needs Ksurf >~ 1e-3.
The low bare-surface Ksurf of the split fits is therefore refuted: both surfaces are sinks, as Lim conclude.
Next: Lim added to the joint fit (`fit.py --with-lim`; residual 0.1 x (model - data) / error), one Ksurf, N_F free,
Packan with its oxide, cl.n 0.

### Michel et al. 1987: new BLIND set (2026-12-01, `ted_michel1987/`)

PDF from the user.  60 keV B 2e14, bare surface, N2: 800 C furnace 35-180 min, 900 / 950 C RTA 5-120 s, and RTA
pre-anneals + 800 C 35 min (Fig. 4).  Digitized as depths at 1e17 / 3e16 for 14 anneals (`reference.json`; read
on gridded crops, +-0.01 um; the two 800 C / 35 min runs differ by 0.020 um).  The as-implanted SIMS has a
channeling tail (1e17 at 0.456 um) that SUPREM's analytic 60 keV implant lacks (0.375 um): the measured
peak + tail are used.  Not used in any fit; `suprem_case.py --params <fit file>` is the blind test.
Saturated 1e17 displacement: 800 C +150 nm, 900 C +70, 950 C +60 (paper: 150-200 / 80 / 50 / 40 nm).

Fit-script bug found and fixed: scipy's `diff_step` is relative to |x|; with x = ln N_F (~31.5) each N_F
derivative step multiplied N_F by ~4.8 (Lim Dt jumped 3x).  N_F is now fitted as ln(N_F / 4.6e13).  The
`fit_split_pkox.json` result (N_F 1.2e14) was obtained with the bad step and is suspect.

### Mannino et al. 2000 and the temperature dependence of the surface sink (2026-12-01)

Mannino et al. (PDF from the user): boron-interstitial clusters gain ~1 interstitial per clustered B during TED
(net sink at S > 1e4, weak source afterwards), i.e. cl.n ~ 1 is physical; and D_I C_I* = 0.014 cm-1 s-1 at 600 C.
D_I C_I* of the fitted sets (SUPREM D_I with the charge states, intrinsic):

| set | activation | 600 C | 800 C | 1000 C |
|---|---|---|---|---|
| SUPREM default | 4.80 eV | 0.0075 | 1.3e3 | 5.1e6 |
| joint (fit.json) | 3.77 | 0.29 | 3.8e3 | 2.7e6 |
| cl.n 0 | 4.06 | 0.16 | 4.3e3 | 4.9e6 |
| split Ksurf | 4.20 | 0.093 | 3.5e3 | 5.2e6 |
| split, Packan oxide | 3.62 | 0.67 | 6.0e3 | 3.3e6 |

All fits are 7-50x high at 600 C; 800 C ~4e3 -> 600 C 0.014 implies ~5 eV.  Hypothesis: every fit used a
temperature-independent Ksurf (Ksurf.E = 0).  Lim's T-independent quantity is the recombination length
lambda = D_I / k_I; with SUPREM's D_I and lambda = 0.1 um, Ksurf is ~8e-5 cm/s at 800 C (what the 800 C-dominated
fits found) and 1e-3 ... 2e-2 at 900-1000 C (the sink the 900 C / 3e14 case needs).  A constant Ksurf makes the
surface too weak at high T, which the fits offset by lowering the D_I C_I* activation.  Test: `fit.py --ksurf-act`
(Ksurf at 800 C and its activation E_K free; lambda constant <=> E_K = D_I's activation 3.22 eV in SUPREM).

### Joint fit with Lim, one constant Ksurf (2026-12-01, `fit.py --cln 0 --fit-nf --packan-oxide --with-lim`)

`fit_lim.json`: D_I C_I* 1.19x SUPREM's at 1000 C, activation 4.34 eV (shift -0.46, sd 0.12), Ksurf 7.6e-3 cm/s
(sink-like, as Lim), N_F 4.6e13 (unchanged); scale / activation corr -0.92.  Fit set: Lim 0.06, Packan 0.33 (worse
than the earlier 0.12-0.23), Stolk 0.38 (1e17 at 0.421 vs 0.433), Cowern 2e13 0.280 (0.299), 3e14 0.441 (0.424).
Held-out Cowern 800 C: 0.420 / 0.423 um (0.411 / 0.438), 0.23 / 0.38 dec.  Restart / refinement / conservation pass.
BLIND Michel 1987 (`ted_michel1987/result_fit_lim.json`, 13 of 14 anneals): 1e17 and 3e16 depths 17 nm rms,
mean bias +0.6 nm; saturated depths right at all temperatures (800 C 0.597 vs 0.608-0.620, 900 C 0.521 vs 0.527,
950 C 0.507 vs 0.518, 1000 C + 800 C 0.507 vs 0.506), but the transient ends too early (900 C / 30 s 0.520 vs
0.492, 950 C / 5 s 0.505 vs 0.472; data take ~60 s at 900 C, ~15 s at 950 C, > 35 min at 800 C), consistent with
Mannino's clusters holding and slowly returning interstitials (cl.n 0 here).  950 C 30 s + 800 C 35 min failed at
the restart (temperature step; retry budget exhausted at t = 30 s): the known high-Ksurf restart weakness.

### Solver: point-defect initial layer and L-stable retry (2026-12-01)

Failures seen in the TED work (Michel 950 C 30 s + 800 C 35 min; the documented seg_nokin restart at Ksurf 3e-2;
Lim with Ksurf 0.1 stalling at the first step) have one cause: TR-BDF2's first stage (trapezoidal rule) is A- but
not L-stable.  When the point defects start far from equilibrium at the anneal temperature (a temperature step on
a continued anneal, loaded Frenkel damage) and a sink-like surface makes some modes much faster than dt, the TR
stage maps the excess to a negative interstitial value independently of dt (update -4.0e13 on 3.5e13 at
dt 3.4 s and -3.6e13 on 3.3e13 at 1.7 s), so halving never helps.  (A damped Newton step was tried and removed: the
TR equations themselves have the negative solution.)  Fix (suprem4/src/diffuse):
- solve_time.c: a fresh anneal or a continue at a new temperature whose free I or V is > 2x off equilibrium starts
  from a 1 us step (SUPREM4_TSTEP_RESTART_DT); the controller grows it past the fast modes;
- time.c: a rejected TR-BDF2 step is retried once with backward Euler (L-stable, step-doubling error estimate)
  before the step is halved (SUPREM4_BE_FALLBACK=0 disables); Interst.c / Vacancy.c got the BE time terms.
Verification: the three reproducers run (40 / 52 / 44 steps); result independent of the first step from 1e-7 to
1e-4 s (identical to 4 decimals); seg_nokin in 10 restarts vs one anneal 0.008 dec rms, 1 nm at 1e17; the TED fit
set (fit_lim parameters) bit-identical for Stolk / Cowern, Packan 0.3283 -> 0.3284, Lim 0.0635 -> 0.0632 (ln rms).
Also fixed: implant_total assumed 3-node elements and crashed in mode one.dim (tests/run_diffusion_restart.py
passes again); the be_time / time_stage unit-test stubs lacked act_dt / act_kinetic (TED work).
Pre-existing, not touched: run_implant_tables.sh and run_mesh_memory.sh stubs lack the tilt-implant symbols.

### Thermally activated Ksurf: not supported (2026-12-01, `fit.py --cln 0 --fit-nf --ksurf-act ...`, `fit_lact.json`)

Free Ksurf(800 C) and its activation E_K: E_K = 3.77 +- 4.35 eV (near D_I's 3.22 as lambda = const predicts, but
undetermined; ln Ksurf sd 3.8), D_I C_I* activation 4.03 eV, N_F 7.7e13.  Fit set: Packan 0.23, Lim 0.12, Stolk
0.39, Cowern 0.65.  Held-out 0.34 / 0.51 dec; Michel BLIND 24 nm rms, -12 nm bias (constant Ksurf: 17 nm, +0.6).
The data do not determine a temperature dependence of the surface sink and the blind set gets worse: fit_lim
(constant Ksurf) stays the reference.  Its remaining defect (transient ends too early at all temperatures) points
to interstitials held in boron clusters (cl.n, Mannino 2000).  Next: fit_lim with cl.n free (`--start fit_lim.json`).

### cl.n free on the Lim fit: rejected by both independent sets (2026-12-01, `fit_lim_cln.json`)

`fit.py --packan-oxide --with-lim --start fit_lim.json`: cl.n 1.72 +- 0.36, D_I C_I* 0.79x at 1000 C (activation
4.24 eV), Ksurf 3.4e-3; correlations <= 0.66.  Fit set better (Packan 0.16, Cowern 0.64, Stolk 0.38, Lim 0.15),
but held-out Cowern 800 C 1.35 / 1.35 dec and Michel BLIND 61 nm rms: 800 C 70-90 nm short, 950-1000 C 40-70 nm
deep (the temperature trend inverts).  The clusters do release slowly (800 C 1e17 0.507 -> 0.532 um, 35 -> 180 min),
but a fixed number of interstitials per clustered B takes too much at 800 C / 2e14.  Mannino's BICs are a net sink
only at S > 1e4 and a weak source afterwards: a supersaturation-dependent binding is the physics to build next.

Status: the reference parameter set is `fit_lim.json` (cl.n 0, one constant Ksurf 7.6e-3 cm/s, D_I C_I* 1.19x at
1000 C with activation 4.34 eV, N_F 4.6e13, Packan with its oxide, Lim included): Michel BLIND 17.5 nm rms, -1.1 nm
bias over 14 anneals (800 C furnace to 1000 C RTA, RTA + furnace sequences; fixed solver), held-out Cowern 800 C
0.23 / 0.38 dec; known defect: the transient ends too early (900 C / 30 s, 950 C / 5 s 30 nm deep; 800 C saturates
by 35 min where the data keep moving).

### Interstitials held in boron clusters as a state (BCLI, 2026-12-01)

Model (diffuse/Interst.c, species BCLI = 29; boron card `cl.mmax`, `cl.sh`, `cl.kex`; off by default, verified
bit-identical when off): content cl.mmax S/(S + cl.sh) x BCL, relaxed at rate cl.kex (0 = local equilibrium),
d(I + I311 + BCLI)/dt = flux, exact Jacobian through S and BCL.  Sink at high S, slow source as S falls
(Mannino 2000, Pelaz 1999).  Scan on five Michel anneals (fit_lim parameters, cl.mmax 1; 1e17 depth, um):

| S_h | 800 C 35 min | 800 C 180 min | 900 C 30 s | 900 C 120 s | 950 C 5 s |
|---|---|---|---|---|---|
| data | 0.577 | 0.620 | 0.492 | 0.527 | 0.472 |
| off | 0.596 | 0.598 | 0.520 | 0.521 | 0.505 |
| 1e3 | 0.594 | 0.596 | 0.519 | 0.521 | 0.505 |
| 100 | 0.573 | 0.593 | 0.515 | 0.520 | 0.505 |
| 10 | 0.552 | 0.572 | 0.511 | 0.514 | 0.504 |

At 800 C (clustered B 8e13 cm-2) the buffer delays the transient as needed (S peaks ~100 there, so Mannino's 1e4,
measured at 600 C, never fills it); at 900-950 C (clustered B ~6e12, C_enh ~ n_i higher) it cannot reach the
early-time error, which is the largest.  Michel's own transient time constants (~45 min at 800 C, ~60 s at 900 C,
~15 s at 950 C; activation 4.7 eV in the paper) are 30-60x longer than Stolk's {311} release used for the +1
store (70 s, 2 s, 0.5 s).  The final TED depth does not depend on the release rate (k311 scan above), and the
saturated depths are already right: the B-implant interstitial source releases far more slowly than the {311} of
Si implants, consistent with Mannino (BICs much more stable than silicon interstitial clusters).
Next: the release rate of the B-implant store fitted on time-resolved data from the FIT side (Cowern 1990 time
series, Cowern 800 C 15 min / 4 h), keeping Michel blind.

### Buffer fit: rejected by the blind set (2026-12-01, `fit.py --cln 0 --buffer --with-timing ...`, `fit_buf.json`)

Fit set + Cowern 1990 time series (900 C / 3e14 10 s, 20 s RTA from Fig. 3, digitized: 1e17 at 0.389 / 0.372 um,
15 min 0.424, as-implanted 0.333 -- TED at 900 C is NOT complete in 10-20 s; 800 C / 2e14 15 min / 4 h, formerly
held-out: seen in three diagnoses, so moved to the fit side).  Free D_I C_I*, Ksurf, S_h (cl.mmax 1):
S_h 12 (ln sd 3.2: barely determined), D_I C_I* 1.16x at 1000 C, 4.37 eV, Ksurf 8.8e-3.  Fit set unchanged
(Packan 0.32, Stolk 0.38, Cowern 0.67, Lim 0.07), timing term 0.155 (0.167 without).  Michel BLIND 24.5 nm rms,
-12 nm bias (reference fit_lim 17.5 / -1): the buffer makes 800 C too shallow (buffered interstitials reach the
surface), its 35 -> 180 min growth is half the measured one, 900-950 C barely moves.  A single-S_h buffer is not
the missing physics.  Reference stays fit_lim.json.

### Reversible {311} clusters (single population): physics right at 800 C, blind set worse (2026-12-01)

Model (Stolk 1997 Eq. 15, `interst ... s311.0`, E_311 1.38 eV), fit `fit.py --cln 0 --s311 --with-lim --with-timing`
with the TEM {311} decay (Eaglesham / Stolk, 40 keV Si 5e13, 815 and 737 C) as a dataset: `fit_s311.json`.
- D_I C_I* activation 4.84 eV (Bracht / Gencer-Dunham 4.95 eV; all fixed-rate fits 3.6-4.3), 1.97x at 1000 C;
  s311.0 2.07e-4 (+-9 %); Ksurf 6.9e-3.  TEM decay 0.20 ln rms.  The scaling from Stolk's TEM temperature
  dependence (3.8 eV) + E_311 1.38 eV predicted ~5.2 eV before the fit.
- Fit set: Stolk 0.437 (0.433), Cowern 3e14 0.430 (0.424), 2e13 0.279 (0.299); Packan 0.40, Lim 0.12 (worse).
  Cowern 800 C 15 min / 4 h 0.412 / 0.442 (0.411 / 0.438): the long 800 C tail is reproduced for the first time;
  Cowern 900 C 10 / 20 s 0.345 / 0.354 (0.389 / 0.372): the early release is now too slow.
- Restart: 10 segments vs one anneal 0.012 dec rms, max 0.098 dec (0.026 before): looser, to check.
- Michel BLIND 26.9 nm rms, -6.7 nm bias (reference 17.5): 800 C 65-180 min within 12 nm and growing with time;
  900-950 C RTA 15-40 nm shallow; 1000 C 5 s + 800 C 35 min +58 nm (the store survives the RTA).
Reading: the single cluster population cannot be fast early (many small unstable clusters) and slow late
(ripened stable ones).  That is the Ostwald-ripening behaviour of Gencer & Dunham, JAP 81, 631 (1997)
(literature/AHGencer97.pdf): DG_exc(n) = a0 n^0.5 + a1 n^-0.5 (a0 1.76, a1 1.39 eV), C*_n = C_ss exp((DG(n+1)-DG(n))/kT),
C_ss 7.7e22 exp(-2.22 eV/kT), geometric capture rate, Bracht D_I / C_I*; they also replace the constant surface
recombination by Agarwal-Dunham oxide segregation (a sink weakening with time) and note that constant-Ksurf,
no-ripening models give near-linear instead of exponential {311} decay.
