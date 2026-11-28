# M1.4 / M1.5: one conforming pass, one hard check

Status 2026-11-27 (branch `geometry-core`).  Replaces the per-operation
encroachment repairs (exemptions for old faces, interface-layer apexes,
size floor, split budget) with one invariant that has one owner.

## Invariant

Every mesh the core hands SUPREM is **boundary-conforming Delaunay per
region**: every edge inside a region is locally Delaunay (Lawson flips) and
no region-boundary / interface edge is seen from its opposite vertex under
more than `conform_angle` = 90.5 deg.  Consequence: no box-method coupling
below cot(90.5 deg)/2 = -0.0044, so the mesh adds no geometric dose drift.

## Mechanism (`core/src/remesh.cpp`, `conform()`)

- Runs at the end of every core call: `update_mesh` (inside each interface
  zone round and once more after the last one) and `remesh` (regeneration).
- No exemptions: the encroachment may come from the core's own steps,
  SUPREM's motion, or a thin film of the input grid.
- Split at the perpendicular foot of the encroaching apex (inner 60 % of the
  edge), so one split resolves an apex.  Across a thin film the two sides
  therefore get paired vertices.
- Termination at small angles: an edge at a vertex where two boundary edges
  meet below 60 deg is split at a power-of-two distance from that vertex
  (concentric shells, Ruppert/Shewchuk), so both edges of the corner are cut
  at the same radii.
- Splits go down to `min_split_length` = 1 A (no split piece shorter), not
  to `hmin` = 2 A: the old guard (edges < 2 x 2 A never split) left the tips
  of sub-nm wedges after contact events unresolved (rand7_01 call 27: a 3.8 A
  edge with an apex 1.6 A away; one split fixes it).  A 0.1 A floor was tried
  first and produced 0.12 A edges at an etch-back corner: 1 A is the M1.5
  criterion, so it is also the floor.
- Resolution weld (`local_repair.cpp: weld_short_edges`, start of every call,
  after the contact zipper and the flat-triangle collapse): every edge shorter
  than delta/10 = 1 A is collapsed into its more constrained end point
  (junction / corner stays; no point moves; link condition, positive float
  orientation, no duplicate triangles), so no sub-resolution vertex cluster
  reaches the update.  Chosen with the user over exempting sub-1 A residuals
  from the check: the quick tier had 1-2 A edges encroached by a vertex
  0.5-1 A away at poly corners (wedge tips) and 0.55 A etch debris; the
  pass rightly cannot split them, the weld removes them.  The field transfer
  of the update (from the original mesh) keeps the dose.  Corpus:
  `weld_rand7_10`.
- Prevention only (cheap, optional, `SUPREM4_CORE_REJECT_ENCROACHING=0`):
  interior points inside a segment's diametral circle are not inserted;
  chain-vertex removals whose merged segment would be encroached are refused.
- A residual (pass stopped short) is reported with the first offending edge
  (length, apex on a chain / interior, angle, region) in the call message.

## Hard check

- `core_replay` (and `tools/core_corpus.py run`): a written mesh with any
  coupling below -0.01 fails the sequence (`--lenient`: report only).
- `tools/run_geometry_suite.py`: check `conforming` per case, from the
  "(N below -0.01" count of every core call in the log (oxidation,
  regeneration, etch, deposit).

## M1.5: etch and deposit through the core

`src/oxide/geometry_core.c: geometry_core_after_geometry()` is called at the
end of `user_etch` (not for `start` / `continue`, which only collect the
polygon) and `user_deposit` (after poly grain initialisation), for any
oxidation model, when `SUPREM4_GEOMETRY_CORE=1` (`SUPREM4_CORE_ETCH_DEPOSIT=0`:
off).  It calls `suprem_core_geometry_check`: the same call as an oxidation
step (local event repair below delta, Lagrangian update with the conforming
pass, field transfer, SUPREM contract) except that the structure is its own
size reference (nothing coarsened or refined towards an older grid), there is
no look-ahead and no grown-oxide floor (instead a 3 A floor for every
material, so that SUPREM's sub-angstrom etch / deposit debris, chain segments
below 1 A within the 1 A chord tolerance, is removed;
`SUPREM4_CORE_GEOMETRY_FLOOR`), and it becomes the reference of the
oxidations that follow (before: the first oxidation's grid, which had no
poly / spacer regions in the RIT flows).  Dumps mark these calls with
`geometry 1` in the sidecar; `core_replay` dispatches on it.

## Etch / deposit geometry (after M1.7)

Four techniques, all in the etch / deposit call:

1. **Snap to the cut** (`UpdateOptions::cut_snap` = 0.05, `SUPREM4_CORE_CUT_SNAP`):
   a regular chain vertex whose shorter adjacent segment is below 5 % of its
   longer one, and which lies within the 1 A chord tolerance of the merged
   segment, is a cut point that landed next to an existing vertex; it is
   merged away instead of leaving a sliver.  Junctions always stay.  The
   collinearity condition is essential: without it the rule removed a real
   poly corner (short top segment next to the long sidewall) and doubled one
   sidewall oxide in the quick tier (mini rand7_13: 344 vs 163 A).
2. **One region per connected piece of a material**
   (`merge_same_material_regions`, after the update; relabelling only): a film
   deposited onto the same material, or pieces left by an etch, have no
   physical interface between them.  A merge is kept only if the SUPREM
   contract still holds (no holes).  It does not remove SUPREM's per-material
   point copies at diffusion start (those come from the domain-offset build).
3. **Dose-error refinement** (`UpdateOptions::dose_error`,
   `SUPREM4_CORE_DOSE_ERROR`, off by default): at a node the box method stores
   value x box area; the linear profile over the same median-dual box has
   sum area/3 x (22 f_p + 7 f_a + 7 f_b)/36.  Where the difference exceeds
   tol x peak x box area (current profiles), triangles get points down to half
   their size (floors: half the reference's finest spacing, 2 x 1 A).  On
   poly_base it adds 77 % points and 60 % time at tol 1e-2 (1e-3: +80 %); off
   until a reference shows the accuracy is worth it.
4. **Layered film after a deposit** (`film_region / film_layers / film_thick`,
   SUPREM passes `deposit_region/material/layers/thick_um` as call parameters;
   `SUPREM4_CORE_LAYERED_FILM=0`: off): the film's interior points (from SUPREM's
   ear-clipping triangulator) are replaced by layers along the averaged normals
   of its bottom interface, at most aspect 2 per column; a layer point is used
   only inside the film, 0.45 x step from its boundaries and 0.45 x the lateral
   spacing from other layer points, so converging columns at concave corners
   drop out and the regular insertion fills there.  Only for non-flow
   materials (poly, silicon, metal, resist): oxide / nitride layers were
   bisected again by the flow-quality rule (+60 % points); poly film of the
   spacer deck: 12355 -> 9481 points, 70 of 3591 layer points dropped.

## M1.7: suite tiers (core on only)

Decision 2026-11-27 (user): no new core-off reference runs; the RIT PDFs are
the documented truth, and CMOS-flow literature sets the M1.6 tolerances.  The
fast tiers therefore check physical invariants and the core's own properties:

| check | meaning |
|---|---|
| complete, invariants, suprem | run finished; core_str invariants + B-rep; SUPREM contract |
| conforming | no core call produced a coupling below -0.01 |
| min_edge | no edge below 1 A in before.str / after.str (material-domain twins skipped, see below) |
| dose | the core's own conservation: every call's inventory error / box change < 1e-6 |
| ratio | Si consumed / oxide grown = 0.44 +- 5 % on 1D field faces |

The physical dose change (out-diffusion, implant into stripped layers) is
reported, not checked: e.g. the spacer case loses 15-27 % of its As / P in a
10 min 950 C inert anneal through the bare implanted Si surface, with no core
call involved.

Tiers (`run_geometry_suite.py --tier`):
1. Replay corpus, `tools/core_corpus.py run` (~5 min).
2. `--tier quick` (every change): mini poly-line decks (the line + 0.2 um of
   field each side, 0.6 um deep; base, narrow025, five random of seed 7) and
   the cell cases of `tools/m17_decks.py`: spacer (2), narrow trench with liner
   and poly fill (2), LOCOS half cells at pitch 0.8 / 1.6 / 3.2 um, recessed
   LOCOS, and the catalogue's two-line poly pair whose sidewall oxides close
   the gap (plain SUPREM segfaults on it in its own oxide repair).
3. `--tier full` (gates a push): matrix + 50 random + LOCOS viscous / compress
   (these keep their existing core-off references) + the cells.
4. `tools/run_m1_nightly.sh`: corpus + full tier + both SubCmos RIT flows core on
   (compared to the RIT PDF at M1.6).  Not run yet.

## Findings

- SUPREM's domain-offset build duplicates points per material domain at the
  start of a diffusion (6911 -> 9983 points in the trench case); the copies
  sit ~2e-4 A apart.  They are SUPREM's representation, not slivers, and
  explain the "1977 edges < 1 A" counted in the old core-on NMOS flow from
  `poly_doped` on.  The min-edge check skips pairs below 0.1 A (observed offsets 2e-4 .. 0.05 A).

- Sub-angstrom geometry, in the order it was found (each fix replayed on the
  failing call, then corpus):
  1. edges 1-2 A encroached by a vertex 0.5-1 A away (wedge tips, etch
     debris) -> resolution weld (edges < 1 A collapsed at the start of a call);
  2. oxide wedge tips thinner than 1 A between two different materials ->
     the local needle rule also moves border triangles thinner than delta/10
     to the material across their longest border edge (once each: the tip is
     blunted where the wedge reaches 1 A);
  3. a 29 deg junction corner with a 1.93 A edge: the concentric shells cut
     the other corner edge at that edge's length (isosceles corner triangle)
     when it is too short to split;
  4. two new points 0.66 A apart from two splits in one round -> resolution
     re-run: a call whose result still has an edge < 1 A is repeated once
     on its own result (at most twice; dumps and call count unaffected);
  5. attribution (`CORE_SHORT_TRACE=1`: end points of every edge < 1 A in a
     call's output, old / new) found the systematic source: interior insertion
     checked a candidate against its own triangle, the chains and the zone,
     but not against points inserted earlier in the same round; thin
     neighbours each inserted a point, 0.3-0.7 A apart (293 edges in one
     poly_dry1000 call).  The same clearance now applies among a round's
     insertions;
  6. the same trace on the spacer etch-back (geo_spacer_thin, 214 edges):
     candidates of later rounds were checked only against their triangle's
     vertices, and flow-quality points used half their needle's shortest edge
     as clearance.  Now every candidate keeps its clearance from every point
     of the current triangulation, and no clearance is below the 1 A
     resolution.  The re-run then fires in 2 of ~280 corpus calls.

- Found by the M1.6 RIT runs and the full suite (2026-11-27), each replayed
  offline from a dump:
  1. **Orphan points after a layered film** (AdvCmos poly deposit, SubCmos
     photoresist deposit): the point locator clips to the nearest triangle for
     points outside the mesh, so layer columns growing sideways off a film's
     wall at the domain edge were accepted outside the domain; the
     triangulation left them unused and SUPREM's contract rejected the mesh
     ("point has no associated node"), so the call fell back to regeneration.
     Fixes: an exact inside test for layer points, and `update_mesh` drops any
     point the triangulation leaves unused (a general guard).
  2. **Regeneration fallback not conforming** (full suite dry1000_120,
     call 60: four gap-closing events, local repair left an invalid B-rep; the
     regenerated mesh from Clipper-repaired shapes had a 0.001 A edge and a
     coupling of -55.8, and SUPREM's time step collapsed).  The regenerated
     mesh never had the start-of-call weld: below the 1 A resolution or not
     conforming, it now goes once through the regular update path (local
     repair, weld, conforming pass, conserving transfer).  The weld also no
     longer touches points an event created (gap mouths).  dry1000_120
     completes again (91 calls, all conforming).
  3. **Gate-edge asymmetry from the weld** (base 1.3 -> 2.0 %, wide080
     0.3 -> 2.2 %): with both ends of a short edge equally constrained the
     surviving end was chosen by triangle scan order, so mirror-image
     clusters at the two gate edges were collapsed differently.  The tie is
     now broken by geometry: the collapse that leaves the larger minimum
     angle.  Weld off: 0.72 %; blunting had no effect on it.

- **Open (2026-11-27):** RIT AdvCmos NMOS, the P+ source/drain resist strip
  (`etch photoresist all` after the B implant; core call 21): the result keeps
  a 0.498 A edge on the oxide / nitride interface just below a sub-nm
  surface tangle at the spacer top (surface segments of 1.8-3 A, ~60 deg
  turns); both end points are boundary points created by the call, and the
  two resolution re-runs weld one edge each but the update recreates it.
  Conforming, no failure; 1 of 70 core calls in the two AdvCmos flows.
  Replay: `experiments/m17_weld_20261127/advcmos_sd_strip_open/` (one
  geometry call; `CORE_SHORT_TRACE=1 core_replay DIR`).  To fix in the next
  core round (likely: the cut snap or a sub-resolution surface feature that
  the event repair should remove before the update).

## Results

- Replay corpus (11 sequences, ~280 calls): 11/11 with all hard checks
  (no coupling < -0.01, no edge < 1 A, SUPREM contract, invariants).
- Quick tier (`experiments/m17_quick6_20261127`, build native64__ty6wydn +
  core_m15): 16/16.  Mini poly decks 37-137 s (full-size base: ~500 s);
  field Si/oxide ratio 0.446-0.455 everywhere; the core's conservation
  <= 7.5e-15 per call; shortest core edge 1.02 A; the recessed LOCOS cell
  completes in 774 s; the two-line poly pair completes (plain SUPREM
  segfaults in its own oxide repair).  Physical drifts (reported only):
  spacer As/P -27 % (out-diffusion through the bare implanted surface in an
  inert anneal), LOCOS boron -0.4..-0.8 % (segregation into the grown
  oxide).
- Not run (by decision): full tier, RIT flows (nightly script ready).
