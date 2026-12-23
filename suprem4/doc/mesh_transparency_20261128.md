# Mesh and step control without user settings (2026-11-28)

Goal (user): a deck describes the process, not the mesh; results stay good.  This records
what was found, what was changed, what failed, and the evidence.  Cells are in
`build/tmp/m16*`; flows in `experiments/m16g_flows_20261128` (SubCmos) and
`experiments/ucb_flows2_20261128` (UCB, `decks/ucbcmos2000`).

## Where the points and the time went

| finding | evidence | change |
|---|---|---|
| Deposit `space` enforced as max edge in the whole film (poly 94k triangles) | manual: `space` = outer-edge spacing, `divisions` = layers | `deposition_spacing` opt-in (`SUPREM4_DEPOSITION_INTERIOR_SPACING=1`) |
| Gate-oxide layering (8 layers + Delaunay) ~2 nm isotropic over the whole gate oxide; triangles ~ L^2 | gate cell: P into Si 1e9 / 2e7 / 4e5 cm-2 for 2 / 4 / 8 layers vs channel B 7.8e10 | default 4 layers |
| Layering left obtuse film angles at interface edges (16 couplings < -0.01) | gate cell | `thin_film_encroached`: bisect such interface edges |
| 2 nm deck surface grid kept by NMOS (nitride masks the n-well oxidation) | LOCOS cell 1610 s vs 49 s, field ox +0.7 %, beak +1.7 % | coarse deck grid + regrid |
| `line` grid is a tensor product: fine columns run 8 um deep | images | `regrid` (core), automatic after `initialize` and diffusions >= 30 min |
| Deposit arc chords 0.5 A (cap thick*1e-4) | spacer arc split in nm pieces | sagitta of a `space` chord, <= 0.1 x thickness |
| Blunting skipped tips between 1.25 and 5 A after the 5 A resolution change | mini_base / mini_narrow025 conforming fails, replay | candidates below max(delta/8, resolution) |
| `oxide.gdt=0.002` (0.8 A/step) throttled thick oxidations (thousands of steps) | UCB cover oxidation 2845 steps | removed from decks |
| Gate oxidation failed without the cap: vertical model slivered the graded Si mesh (51 -> 826 < 5 deg), P diverged | repro `m16n_pgox` | core active in all oxidation models: 11 slivers, 142.6 vs 141.2 A |
| NativeOxide cap self-intersects at bird's-beak tips after an oxide strip (panic) | repro `m16p_cap` | hybrid: NativeOxide, on panic restore snapshot and deposit |
| LOCOS: viscous stress-dependent flow solve = 84 % of time, ~14 Newton / 44 assemblies per step | profile `m16m_nlocos` | open (see below) |

## Things that did not work (keep in mind)

- **Native oxide by deposit everywhere**: coats old oxide too -> oxidation ratio fails (3 cells)
  and "Region crosses itself" (cat_locos_gate_ox).  Replaced by the hybrid.
- **Relative oxidation step limit** alone did not fix the gate oxidation: the cause was mesh
  quality, not step size (the passing 0.002 run actually took 34-43 s steps).
- **Etched-sidewall refinement** for the mini cells: wrong premise (sidewalls already graded);
  the cause was the blunting threshold.  Reverted.
- **Picard (secant) Jacobian** for stress-dependent viscosity: 1.5x faster but WRONG (field
  oxide 414 vs 1928 A).  Off.
- **My dose script**: .str node records are 0-based point ids (c/t 1-based) -> a fake 42 % loss.

## LOCOS flow solve (open)

8 min repro: stress-dependent 1428 s (460 Newton), `stress.dep=false` 223 s (17 Newton),
field oxide identical, bird's beak 7 % thicker without stress.  Early accept on residual:
~20 %.  The warm start (Newton at lambda=1 from the previous velocities) fails on most steps
within 12 iterations (residual 22 -> 0.075) and falls back to the full lambda continuation.
Warm budget 40 (`SUPREM4_FE_WARM_ITER`): more warm successes (9 vs 3 of ~30 steps) but MORE
Newton iterations in total (593 in 27 steps vs 460 in 33): not a win; the warm start is far
from the solution (residual ~22) because the time step and mesh change between steps.
Remaining candidate: viscosity frozen per step (needs per-element storage across the core's
remesh) - only with a bird's-beak check.  For now LOCOS runs correct but slow (30-60 min).

Gate oxidation in the SubCmos PMOS flow (core in all models, no step cap): 142.7 A
(converged 141.2 A, RIT target 150 A); passed where all earlier runs failed.

## Spacer etch hang (SubCmos PMOS, after `ldd`)

`etch oxide dry thick=0.5` after `deposit oxide thick=0.5` hung for > 1 h in the core's etch
call (stack samples under gdb; repro `build/tmp/m16r_spetch`, dumped call input replayable):

| cost | measurement | change |
|---|---|---|
| material outline union: Clipper union of every triangle | 4.5 s (40k tri), 22 s (spacer etch input) | union of the region outlines when the B-rep is valid: identical shapes/areas/vertices on all corpus inputs, 0.01-0.02 s |
| weld of sub-resolution edges: global rebuild per weld, 2000 cap | 3078 edges < 5 A in the etch input | batched weld (same rules, one rebuild per batch) |
| SUPREM split snap 2.5 A < core resolution 5 A | edges between 2.5 and 5 A | MIN_GRID_SPACE = 5 A |
| local repair pinch -> full regeneration of the 54k-point mesh | 782 s for the call (correct, coupling -0.004) | open |

Root cause: the spacer oxide is deposited as a separate region on the gate oxide; the etch
(exactly the film thickness) cuts along that same-material internal interface and leaves
sub-resolution slivers.  Any etch that stops on a same-material layer does this.  The cure is
structural: etch as a polygon operation on the material outlines (material minus cutter),
then remesh only the changed band and transfer conservatively - the deposit path already works
this way.  Mesh cutting followed by repair pays twice and stays fragile.

## Process lessons

1. Measure before changing (profile phases, count iterations); my first two LOCOS guesses
   (step size, stall acceptance) were mostly wrong.
2. Check correctness, not only speed, for every speed-up (Picard looked good until the shape).
3. One change at a time: cell -> quick tier -> flows.  Stacking changes produced a regression
   that cost a flow restart.
4. Every full-flow failure becomes a seconds-long repro from the last checkpoint.
5. Watch for slow steps (watchdog) and question them.

## Polygon etch (implemented 2026-11-28, `SUPREM4_POLYGON_ETCH`, default on with the core)

`core/src/etch.cpp`, C API `suprem_core_etch`, hook at the top of SUPREM's `etch()`
(`geometry_core_polygon_etch`), SUPREM's mesh cutting kept as the fallback when the core
refuses.  Steps: classify the etched material's triangles against the cutter (removed,
crossing, untouched); band = crossing triangles + their vertex neighbours; per material, the
union of the band triangles (etched material minus the cutter, thin parts the cut created
removed by an opening at the resolution near the cutter); constrained Delaunay of the band
outlines (existing points keep their exact coordinates, sub-resolution crossings resolved);
stitch with the untouched triangles (new points within 1 A merge); transfer WITHOUT
inventory restoration (the removed material takes its dopant); validity (SUPREM contract,
invariants, gas nodes, area: unetched materials unchanged); if float repair is not enough,
the regular geometry pass (weld, needles, conforming update) follows inside the same call.

Spacer etch (SubCmos PMOS after `ldd`): 870 s / hang -> 77 s; material areas and the spacer
profile identical to the old path; Si and poly doses identical; oxide P 2.52e13 vs 2.36e13.
Offline replay: `core_etch IN.str CUTTER` (cutter dumped with SUPREM4_ETCH_DUMP).

Bugs found on the way: restoring the inventory after an etch put the removed oxide's P back
into the rest (5.5x); the spacer oxide DEPOSIT adds 1.27e14 P to the oxide (3.4e12 ->
1.30e14) - fixed 2026-12-22 (`deposit_share_dose`, test `run_deposit_dose.py`).  Local repair's contact/flat closing rebuilds globally per operation (same
pattern as the old weld) - open; the polygon etch avoids most of it.

## Slow S/D activation anneal (SubCmos, after `source_drain`)

Measured (repro `build/tmp/m17_sd`, 925 C dry O2 from `source_drain.str`, `SUPREM4_PROFILE=1`):
the core's oxidation update ran on every step and re-meshed a ~5k-point band (5.8 s of each
step) although the interface moved < 1 A per step; the diffusion solve (TR + BDF2, 3-4 Newton
iterations each, ~0.25 s per iteration at 27k nodes) is ~3 s of solver work per step, more under
machine load.  The step size (0.04-6 s in the first minute) is the diffusion error control after
the fresh S/D implant - not the oxide relative step limit (identical step sequence with
`SUPREM4_OXIDE_REL_STEP=0`).

Change: lazy update (`SUPREM4_CORE_LAZY`, default on).  The core skips the update when the mesh
is still healthy relative to what it last wrote: no events, valid B-rep, no box coupling below
-0.01, no edge below 0.8 x resolution, at most max(5, 1 %) extra triangles below 10 deg; forced
update after 50 skips.  Judged without triangle identity: SUPREM renumbers the mesh between
calls (vertical-model grid steps), so an index-keyed area check never matched (first attempt).
Result, 1 min at 925 C: 1 update in 28 steps, core 0.9 s/step (was 5.8 s); B -0.04 %, P -0.45 %;
gate-region oxide 142.7 -> 145.2 A (Deal-Grove estimate ~3.6 A/min), field oxide unchanged;
sliver count fell during the skips (1052 -> 1022).

Lesson: verification of a mesh-only speed-up needs physical invariants (dose, oxide growth,
mesh health), not necessarily a slow baseline run.

## Point budget (2026-11-28)

Scan of today's logs: one blow-up, 21.9k -> 175k points (x8) - the core's update after the
outline-only polygon deposit (sliver film; fixed by interior film points).  Deposits otherwise
grow the mesh by the film (x1.4, legitimate).  Guards so it cannot recur silently:
- core (`SUPREM4_POINT_BUDGET`, factor, default 1.5, +2000 points; 0 = off): an update above
  the budget is set aside and the regeneration (bounded by the reference size field) is tried;
  the smaller valid mesh is kept; every case logs `[point-budget]`.
- SUPREM: `[point-budget] points a -> b in one step` when one time step grows the mesh > 30 %.
Forced test (budget 1.01, NMOS spacer deposit): guard fired; the regeneration failed
("Intersecting constraint edges" - open: regeneration robustness after deposits) and the valid
update was kept.
