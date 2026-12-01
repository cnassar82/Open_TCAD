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
