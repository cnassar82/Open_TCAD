# Mesh and speed audit, 2026-11-28

Final audit of meshing and run time after the polygon etch/deposit, lazy core update and
point-budget work (commits ca1afcd, bf02210).  Four flows from scratch, one build each
(UCB NMOS/PMOS, SubCmos NMOS/PMOS), `SUPREM4_PROFILE=1`, checkpoint timestamps:
`suprem4/experiments/m17_audit_20261128` (`run_audit.sh`, `analyze_audit.py`, `audit.json`).
SubCmos PMOS panicked in `deposit poly` (see R1) and was resumed after `gate_oxide` on
native64_aec8n9g0, which routes poly through the polygon deposit.

Items are ranked by measured cost (speed) or by how often they fail (robustness).  Each
item names the evidence, the cause where known, and the change to make.

## Results by operation

Totals over the five runs in the audit folder (UCB NMOS was still in LOCOS when this was
written; the table is updated when it finishes).

| operation | count | clean | safety net | fallback to SUPREM / failure | notes |
|---|---|---|---|---|---|
| oxidation core call (update) | ~660 updates | lazy skips most steps | - | 0 | 4 % of LOCOS time; ~0.6 s fixed cost per call |
| polygon etch | 44 | 37 | 5 | 2 (legacy mesh cutting) | area check 1, invalid B-rep after stitch 1 |
| polygon deposit | 26 | 9 | 12 | 5 (legacy skeleton gridder) | CDT exception 3, stitch overlap 1, float flip 1 |
| post-etch/deposit geometry pass | 76 | 74 updates | - | 2 regenerations | one with 54 couplings below -0.01 |
| native oxide | 3 | - | - | 3 recovered (cap -> deposit) | panic/setjmp path, works |
| regrid (automatic) | 41 | 41 | - | 0 | |
| inert anneal < 600 C | skipped | | | | |

Point growth: no update exceeded the budget.  Two **regenerations** did (29k -> 60k and
40k -> 118k points); the budget only logs regenerations.  The 118k mesh made the following
poly anneal cost 465 s.

## Where the time goes

| step | time (s) | split | note |
|---|---|---|---|
| UCB LOCOS (950 C, 280 min wet) | 2174 (PMOS), ~4800 (NMOS) | oxide flow 91 %, core 4 %, diffusion 5 % | stress-dependent viscous solve |
| SubCmos LOCOS | 614 / 1350 | oxide flow dominant | was ~45 min this morning, >10 h earlier |
| SubCmos spacers (deposit + etch) | 884 (NMOS) | geometry passes + regeneration | |
| poly anneal after a 118k regeneration | 465-569 | diffusion | mesh size, see S2 |
| threshold / gate oxidation | 150-480 | core and diffusion comparable | small meshes: core fixed cost |
| S/D anneal | ~1.5 h (earlier today) | diffusion | after the lazy update |

## Speed items

**S1. LOCOS viscous flow solve (91 % of LOCOS).**  Stress-dependent Newton with lambda
continuation: ~12 s per step at a 42 s median step (UCB NMOS).  Measured this morning:
`stress.dep=false` is 6.4x faster with the bird's beak 7 % different; the warm start fails
on most steps (residual ~22); Picard was wrong.  Change: freeze the stress-dependent
viscosity per step from the previous step's stress (one linear-viscous solve per step),
with a check of the bird's beak against the full solve on the LOCOS cells; keep the full
Newton as a fallback when the stress changes by more than a tolerance.

**S2. Regeneration is unbounded.**  The core's full regeneration uses the reference mesh's
size field (the grid at the start of the process step), which can be much finer than the
current mesh.  Change: build the regeneration's size field from the *current* mesh
(area-equivalent, as `regrid` does), and apply the point budget to regenerations (coarsen
until within 1.5x).

**S3. Core call fixed cost.**  Each core call writes the mesh, the core parses it, writes
its result, SUPREM reads it and rebuilds its database: ~0.6 s at 5k points, as much as the
diffusion solve in early oxidations.  Change: an in-memory C API (point, triangle, node
arrays in and out) instead of the file round trip; keep the file path for replay/dumps.

**S4. Time step restarts on every `continue` segment.**  The 13 ramp segments of the S/D
anneal each restart with a ~7e-3 s first step, and steps after a fresh implant stay at
0.04-6 s for the first minute (diffusion error control).  Change: carry the last accepted
step across `continue` segments (same ambient family), and start from the error estimate
instead of the fixed first-step guess.

**S5. Diffusion solve.**  TR + BDF2 with 3-4 Newton iterations each, ~0.25 s per iteration at
27k nodes; machine load roughly doubles it.  Change after S2/S4: reuse the symbolic
factorization between steps when the mesh did not change (lazy core skips make this the
common case).

## Robustness items

**R1. Polygon deposit falls back to SUPREM's gridder (5 of 26 deposits).**  Causes: the coat
triangulation throws (CDT `insertEdgeIteration`, near-coincident or crossing outline edges,
3 cases), the stitch overlaps an old triangle (1), a float-coordinate flip the geometry pass
could not repair (1).  The fallback panics on some structures ("Region crosses itself",
SubCmos PMOS poly).  Change: (a) clean the coat outline before triangulation (merge vertices
closer than the resolution, drop spikes, resolve crossings with the same TryResolve mode
used for the band), (b) build the coat's inner boundary from the old mesh's exposed edge
chain directly instead of from the Clipper output, so it is exact by construction, (c)
replace the legacy fallback with a full regeneration of structure + film from shapes.

**R2. Self-touch detection is exact-vertex only.**  A film closing over a narrow gap that
nearly touches (within the float resolution) is not closed and reaches the safety net
("border touches itself").  Change: detect touches within the resolution (distance between
non-adjacent outline edges), then apply the closing.

**R3. Polygon etch fallbacks (2 of 44).**  Area check of an unetched material failed once;
the stitched B-rep was invalid once.  Change: same as R1(b) for the band boundary; replace
the legacy-cutting fallback with a regeneration from shapes.

**R4. Regeneration quality after a local-repair failure.**  One regeneration left 54
couplings below -0.01 (worst -206); one failed with "Intersecting constraint edges".
Change: run the regeneration's output through the conforming pass, and resolve constraint
intersections (TryResolve) in the regeneration's CDT as in the band CDT.

**R5. Region with no triangles after an update** ("region 6 (material 7) has no
triangles", UCB PMOS deposit 26).  Change: drop empty regions and renumber in the update
path, as the polygon etch does (`split_region_components`).

**R6. Native oxide via panic recovery.**  `NativeOxide` panics on some surfaces and is
recovered with setjmp, then an oxide is deposited (3 of 3 flows needing it).  Change: build
the native film with the polygon deposit directly; drop the setjmp path.

**R7. Runner return code.**  The deck runners return 0 when SUPREM panics.  Change: fail on
`panic.str` or a "panic" line in the log.

**R8. Point-budget warnings at t = 0 are false alarms.**  The per-step check compares with
the last step of the previous diffusion, so a deposit's film counts as one step's growth.
Change: reset the reference at the start of each `diffuse`.

## Order of work

1. R1 (deposit fallback) and R7 (runner): the only paths that still end a flow.
2. S2 (bounded regeneration): cheap, removes the 118k meshes.
3. S1 (LOCOS solve): largest single time, needs the bird's-beak check.
4. S3, S4: per-step overheads.
5. R2-R6, R8, S5.

Each change: measure first, replay the captured inputs (core_etch / core_deposit), cell,
then flows; record the result here.

## Progress (2026-11-28 evening)

- **R1 (deposit fallbacks): fixed in the core, being verified in SUPREM.**  Deposit inputs
  are now dumpable (`SUPREM4_DEPOSIT_DUMP=dir`: input + `material thick space layers` for
  `core_deposit`; note the dumped .str is a core input and SUPREM's reader cannot load it).
  Ten inputs from the audit segments replayed; the three that fell back to SUPREM now pass
  every check.  Changes in `polygon_deposit`: outline vertices that are not old points and
  lie within 0.1 A of their neighbours' line are dropped before the triangulation
  (zero-area ears, float-flat triangles); film vertices within 1 A of an old surface point
  take it; a film vertex on an old exposed edge splits the old triangle (tracked surface-edge
  set); repeated cleanup of flat film triangles on open edges and of film pieces below the
  resolution or made of old points only (crumbs from the union's grid rounding); area check by
  the coat's own area (old triangles may be split).  Poly goes through the polygon deposit
  (poly_init is a stub).  Verification: deposit segments of three flows on native64_0yr_to7n
  (`experiments/m17_deposit_verify_20261128`).
- **R7 (runner): fixed.**  UCB runner detects "suprem4 panic:" lines and exits non-zero; the
  SubCmos runner already did (the audit's rc=0 came from the audit wrapper).
- **S2 (regeneration budget): implemented, being tested.**  The regeneration coarsens its size
  field by the excess ratio and rebuilds (at most twice) when above 1.5x the input points
  (`SUPREM4_POINT_BUDGET`).  Test: SubCmos PMOS gate segment (40k -> 118k in the audit),
  `experiments/m17_regen_budget_20261128`.

### Later the same evening (build native64_l36eoiwf)

- **R1 verified in SUPREM:** deposit segments of three flows: 13 of 13 deposits through the
  polygon deposit cleanly (no safety net, no fallback); etches: 3 safety nets, 0 fallbacks.
- **SUPREM's offset ran before the core (new, fixed):** `gen_offset` / domain deposition
  panicked ("cannot represent the requested coating as one simple region") before the
  polygon deposit was asked.  The core hook now runs first; region, surface line, offset and
  skeleton are only the fallback.  UCB PMOS reox -> source_drain: PASS.
- **Silent dose loss (new, fixed):** a safety-net regeneration left a poly film's top surface
  coded BC_OFFSET (the default face code), so a 2e16 P implant found no surface and vanished
  without a message (audit SubCmos PMOS gate undoped; caught only by the runner's n-type
  check).  Two layers: (1) `outer_boundary_by_geometry` on every mesh the core writes (update,
  regeneration, polygon etch/deposit, regrid): outer faces classified by geometry - sides
  within the resolution of xmin/xmax reflecting, bottom backside, else exposed - with gas nodes
  exactly on exposed/backside points.  A first version with a 0.1 A side tolerance broke
  implants after every regrid (ragged sides drift ~1 A; side faces became "exposed", SUPREM
  lost its surface) - caught by the new implant check, tolerance now the 5 A resolution.
  (2) Implant dose check: the gain of the implanted species must be >= 70 % of dose x the
  open (non-resist) surface width, else "ERROR: implant retained ..." (runners fail on it).
  Test matrix (good / broken surface, with and without a core call): all as expected.
- **S2 verified:** SubCmos PMOS gate segment (118k points in the audit) PASS on the budget build.

### Fresh audit on the fixed build (m18) and the full rerun (m19, native64_wt2pp0uj)

- **S1 attempt 1, failed:** floor on the Eyring viscosity factor (`SUPREM4_VISC_FMIN`, off).
  UCB NMOS LOCOS, 15 min each: no floor 20 steps / 590 s process / 27 stalls; floors 0.05-0.2:
  8 steps / 82 s / 47-50 stalls - the cap's kink is worse for Newton than the near-singular
  corner.  On the 1100 C cell the floor never activates (f stays above 0.1).  Diagnosis kept:
  at the stall the Newton update is huge (100-450) with line-search steps of 1e-6 and a flat
  residual (0.02-0.15); about 44 Newton iterations per step; half the steps end in flow
  recovery (step halved).  The bulk tangent is consistent (checked term by term).
- **R5 + split, fixed:** a 10 A native-oxide film (now via the polygon deposit) was welded
  away or into pieces by the update; the contract check rejected the update ("region has no
  triangles", "3 components") and the core regenerated: 11k -> 38k points in SubCmos PMOS.
  Now the update drops empty regions and splits disconnected ones (same rule as the polygon
  etch).  Test segment: 6.6k points where the audit had 38k.
- **Reflecting sides, fixed:** UCB NMOS panicked in LOCOS ("Invalid mesh patch input",
  neumann faces not parallel to an axis): side points had drifted up to 4.5 A off x = xmax and
  the geometric classification called those slanted faces reflecting.  Side faces are now
  snapped exactly onto the side.
- Full rerun from scratch with electricals chained: `experiments/m19_full_20261128`.
- **Re-run regeneration, fixed (m19 finding):** after a 10 A native-oxide deposit the update
  left a sub-resolution edge; the core's resolution re-run (a polish of an already valid
  result) failed its update and fell back to a full regeneration, 8.5k -> 18.6k points even
  after the budget's coarsening.  A re-run may now update but never regenerate; the first
  result stands.  m19 stopped; full rerun with electricals: `experiments/m20_full_20261128`
  (native64_sv0j80lk).
- **Open (m20 finding): thin-film pinch -> regeneration every oxidation step.**  After the
  native oxide (10 A nominal, 5 A at the SubCmos bird's-beak tip, now always through the
  polygon deposit), the oxide region's triangles form two fans meeting at one vertex with
  silicon between them; `resolve_pinches` can neither give the fan away (not tiny: ~200 x 5 A)
  nor close an ambient wedge (there is none), so every call regenerates: 7k <-> 26k points
  step to step (both SubCmos devices).  Inputs: `experiments/m20_pinch_20261128/dump`
  (core_replay).  Tried: give away fans below 100 x tiny when no wedge exists - removes the
  regenerations (stable ~10.5k) but the wedge fills leave edges of 0.0007-0.13 A every call;
  not adopted (in core_m15 source only, NOT in the m20 build).  Candidate root fixes: native
  oxide no thinner than two resolutions; or merge sub-resolution film pieces at a pinch vertex.

### m20 results and the native-oxide root cause (2026-11-29, ~01:30)

- SubCmos PMOS: complete, 70 min (deposits 11/11 clean, etches 25: 3 safety nets, 1 SUPREM
  cut).  UCB PMOS: complete, 89 min (deposits 10/10 clean, etches 24: 3 nets, 0 fallbacks).
  Both marked FAIL by the runners only because the recovered native-oxide panic printed
  "suprem4 panic:"; recoverable conditions now print "[recovered] ..." (panic.c).
- SubCmos NMOS: real panic, "triangle 97489 is flat" in the poly anneal after the mesh went
  24k -> 45k at the start of the diffusion; the oxide was split into 11 point-touching regions.
- Root cause of the pinch regenerations, the fragmentation and the growth: the native oxide
  (modelrc `initial` = 10 A) equals the core's event size (10 A; resolution 5 A) - locally 5 A
  at the bird's-beak tip.  Fix: with the core, the native film (NativeOxide cap and the deposit
  fallback) is at least `SUPREM4_NATIVE_MIN_UM` = 0.002 um (twice the event size).  Being
  verified: gate-oxide thickness effect (cell m16n_pgox, 10 vs 20 A), SubCmos PMOS locos ->
  threshold (pinch segment), SubCmos NMOS locos -> gate (panic segment).  Build native64_ti7vvjmz.
- **Native film >= 20 A verified:** gate oxide 142 -> 146 A (target 150); SubCmos PMOS locos ->
  threshold: 0 regenerations, 0 pinch failures, peak 8.0k points (was 26k); SubCmos NMOS
  locos -> gate (the flat-triangle panic): completes.
- **New speed item S6, thin-film layering:** SUPREM's `thin_film_conform` (4 layers,
  `SUPREM4_THIN_FILM_LAYERS`) at the start of every inert anneal adds ~12k points (17.6k ->
  29.3k, SubCmos NMOS poly anneal, core on or off): the 150 A gate oxide is subdivided
  isotropically along its ~10 um length.  Morning study: P into Si 1e9 / 2e7 / 4e5 cm-2 for
  2 / 4 / 8 layers vs channel B 7.8e10 - 2 layers would do; or anisotropic layering (long
  elements along the film).  To measure before changing.
- Full rerun: `experiments/m22_full_20261129` (native64_ti7vvjmz), electricals chained.
- **S1 largely resolved by the native-film fix:** UCB NMOS LOCOS, old build vs native >= 20 A:
  flow solve 93 -> 25 s per step, Newton-stall halvings 28 -> 0, flow recoveries 34 -> 0,
  median step 38 -> 57 s, LOCOS ~8 h (projected) -> ~70 min.  The stalls blamed on the
  singular nitride corner came mostly from the 10 A native film there (a film at the core's
  resolution next to the most sensitive point of the flow).  Remaining S1: 25 s per flow
  solve.  m22: SubCmos PMOS 42 min PASS, SubCmos NMOS 50 min PASS (0 fallbacks, 0 panics,
  0 implant errors); SubCmos electricals: PMOS Vt -0.734 V (target -0.75), NMOS 0.35 V
  (target 0.75, open: calibration).  SRIM/TRIM queue complete (40 tables + tilt sets).

## Final full run (m22, native64_ti7vvjmz, 2026-11-29 01:32 - 03:28)

| flow | wall time | result | deposits (net / fallback) | etches (net / fallback) | implant errors |
|---|---|---|---|---|---|
| SubCmos PMOS | 42 min | PASS | clean | - / 0 | 0 |
| SubCmos NMOS | 50 min | PASS | clean | - / 0 | 0 |
| UCB PMOS | 87 min | PASS | 9/9 clean | 2 / 0 | 0 |
| UCB NMOS | 94 min | PASS | 10/10 clean | 2 / 1 (SUPREM cut, ok) | 0 |

Electricals (automatic): SubCmos (QF 0) NMOS Vt 0.35 V (target 0.75), PMOS -0.734 V (-0.75);
UCB (QF 1e10, App. B extraction) NMOS Vt 0.706 V (0.70), SS 98.4 (99), gamma 0.851/0.575
(0.795/0.591); PMOS Vt -0.442 V (-0.80), SS 123.8 (125), gamma 0.372/0.329 (0.446/0.371).
Open: SubCmos NMOS and UCB PMOS Vt (process calibration), K' definition (~4-8x Table 3),
S6 thin-film layering points, etch stitch hardening (R3), remaining 25 s flow solve (S1).

## AdvCmos2014 (m23, native64_ti7vvjmz, decks as written)

PMOS 23 min, NMOS 32 min, 17/17 checkpoints each, no real failure (runner FAILs were the
case-insensitive "ERROR:" match on recovered etch diagnostics "geometry pass: error: ..." -
three polygon etches whose safety net failed and SUPREM cut the mesh; core wording now
"exception:", native64_1xsz8m9x).  Electricals (dual poly, QF 5e11): NMOS Vt 0.685 V max-gm /
0.639 V at 100 nA (target 0.75; 2026-11-22: 0.781 / 0.729), SS 104, DIBL 7.3; PMOS -0.854 /
-0.860 V (target -0.75; before -0.823 / -0.807), SS 90.5, Ioff 5.7e-14 A/um (before 1.2e-5:
the old PMOS leaked).  All six flows (UCB, SubCmos, AdvCmos x NMOS/PMOS) complete end to end.

## R3 progress (2026-11-29): polygon-etch stitch

Two etch failures from the m24 implant run (7° / 30° implants changed the meshes), both
replayed from captured core inputs (`build/tmp/r3_spacer`, `build/tmp/r3_ldd`):

1. **AdvCmos NMOS spacer etch.**
   - **Failure:** a flat, slightly inverted triangle in the oxide under the cut, and a
     T-junction where a thin nitride wedge's vertex lay on the oxide edge. The stitch
     overlapped, SUPREM cut the mesh, and the run hit "panic: error in chop".
   - **Fix:** after stitching, flat triangles in any material are removed, with the
     neighbour across the long edge split at the middle vertex. Vertices lying on another
     unshared edge (within 0.1 Å) split that edge. Both repairs repeat until nothing
     changes, because removing a flat triangle exposed the T-junction.
2. **AdvCmos PMOS LDD resist etch.**
   - **Failure:** the mask edge lay 2–4 Å off the gate's sidewall oxide.
     `clean_shapes` filled the sub-resolution slit with oxide (first in the fill order):
     "changed the area of an unetched material".
   - **What followed:** SUPREM cut the mesh and the core regenerated it, 16k → 25k
     points. This was inside the per-step budget, but the later films layered on the
     finer surface compounded it to 60k points at metal1, and the flow took 98 min
     instead of about 25.
   - **Fix:** in an etch, a slit goes back to the etched material first.

**Verified:**
- both captured cases pass the full check;
- the unetched oxide changes by under 2e-9 µm²;
- the AdvCmos NMOS rerun had 0 fallbacks (3 the night before);
- the LDD etch replay ends at 15.1k points (24.8k before).

**Open:** the point budget is per step. Several steps inside the budget can still
compound, here after one regeneration, so a regeneration should target the size field
of the mesh before the failure rather than of the current mesh.

### R3 resolved (2026-11-29): the etch band is triangulated exactly

The two repairs above cured symptoms. The rerun then showed a third kind ("edge shared
by 3 triangles"), from the same cause: the band was rebuilt from Clipper outlines
(grid-rounded, simplified, cut separately per material), which can disagree with the
kept triangles by fractions of an ångström.

**Polygon etch, now** (`core/src/etch.cpp`):
- **Geometry:** a constrained triangulation of the old mesh's own vertices and edges.
  The constraints are the band's border and every edge between regions, plus the cutter
  clipped to the triangles it crosses. Each cutter/edge crossing is computed once and
  shared by both sides.
- **Labels:** every new triangle keeps the region of the old triangle that contains its
  centroid. A strict inside test is needed, because the locator returns the nearest
  triangle for ambient points, and the first version labelled ambient pockets as nitride.
- **Clipper's role:** it only decides which etched-material triangles remain (the cut,
  the sub-resolution opening, the slit rule).
- **Guarantees:** unetched materials are unchanged by construction, and the border with
  the kept mesh is exact by construction.

**Verified:**
- the three captured cases (oxide strip, spacer etch, LDD resist etch) pass the full
  check, with unetched materials changed by at most 2e-15 µm²;
- the existing etch and deposit tests pass;
- AdvCmos PMOS from scratch (`experiments/m25_etch_20261129`, `native64_j3lfk81q`)
  ran 24 polygon etches with no fallback and no regeneration, in 17 min. Before:

  | run | time |
  |---|---|
  | m23 | 23 min, 3 fallbacks |
  | m24 | 98 min, 60k points |
  | m24 rerun | 59 min, 49k points |

**Open:** 35.6k points at metal1 against 26.5k in m23 (contact and metal steps).
