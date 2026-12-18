# Genius 3D speed plan (2026-12-17)

Target: the UCB CMOS161 NMOS L=0.4 W=2.5 um 3D device (process3d hybrid
prisms, 297k nodes, DDML1 + IALM + van Dort, 2 MPI ranks on the i5-1135G7).
Baseline Id-Vg at Vd=0.05 V took ~10 min per 0.1 V gate step (34 points,
~6 h), Id-Vd would take ~2 days. Goal: at least 3x faster per bias point
with terminal currents unchanged to < 0.1 % (and < 1 % in deep
subthreshold, below 1 nA).

## Baseline facts (idvg005 log)

| item | value |
|---|---|
| converged solves (incl. van Dort re-solves) | 43 + 8 broken |
| Newton iterations | 561 (~13 per bias point) |
| Newton iterations moving potential < 1e-3 (relative) | 237 (42 %) |
| GMRES iterations | 81 318 (~1 900 per solve, ~145 per Newton iteration) |
| van Dort updates | 68 over 43 solves (0.6 extra Newton solves per point) |
| DIVERGED_BREAKDOWN recoveries | 8, all at Vg >= 2.6 V, each = halved step + full re-solve |
| all 43 solves ended by | CONVERGED_SNORM_RELATIVE (update < relative.tol 1e-5) |

Code facts:
- `petsc_ksp_convergence_test` (ddm_solver.cc) forces rtol = ksp.rtol = 1e-8
  for every linear solve, every Newton iteration. An inexact Newton method
  needs only ~1e-2..1e-4 early on (Eisenstat-Walker); the custom test would
  also overwrite any PETSc -snes_ksp_ew choice.
- The Newton test needs residuals below toler.relax (1e5) x abs tol AND an
  update below relative.tol 1e-5.
- A linear solve that fails (breakdown) aborts the Newton solve; the DC sweep
  halves the step and starts over.
- `IMPORT CGNSFile` restores a solution, so benchmarks can start mid-sweep.

## Steps (one change at a time, each measured on the same benchmark)

### S0. Benchmark harness
- One-time run: equilibrium, Vd=0.05, Vg 0 -> 1.0 (0.25 steps), EXPORT CGNS
  `bench_vg1.cgns`; continue to Vg 2.6, EXPORT `bench_vg26.cgns`.
- Benchmark A (moderate inversion): IMPORT bench_vg1.cgns, gate 1.0 -> 1.3
  in 0.1 V steps (3 points). Benchmark B (where breakdowns happen): IMPORT
  bench_vg26.cgns, gate 2.6 -> 2.9.
- Metric: wall time per point, Newton and GMRES counts, Id at each point vs
  the baseline sweep (idvg005/idvg.dat) and vs the S0 reference rerun.
- Check first that a restarted reference reproduces idvg005 Id to < 1e-4.

### S1. Inexact Newton linear tolerance (Eisenstat-Walker)
- Make `petsc_ksp_convergence_test` respect the per-solve rtol chosen by
  PETSc's EW (`SNESKSPSetUseEW`), with ksp.rtol as the floor once the
  Newton residuals are converged; a new METHOD option `ksp.ew` (default
  off at first, on once validated).
- Expected: GMRES iterations per Newton iteration 145 -> ~40-60, Newton
  iterations +0..2. Biggest single lever.

### S2. Linear breakdown is not a Newton failure
- When GMRES breaks down, use the partial solution as an inexact Newton
  step if it reduced the linear residual (PETSc max linear solve failures
  > 1 / own handling), instead of aborting the bias point.
- Expected: removes the 8 halved re-solves (~1 h of the baseline).

### S3. Newton stopping test
- Measure Id vs Newton iteration on benchmarks A and B: how many of the
  "update < 1e-5" tail iterations change Id by more than 1e-4 relative?
- If none, stop on: all residuals within toler.relax AND update < 1e-3
  (or terminal current change < 1e-5 relative) — decided by the data,
  not guessed. Expected: ~3 fewer Newton iterations per solve (-25 %).

### S4. van Dort inside the Newton loop
- Today: converge Newton, update the van Dort shift, re-converge Newton
  (0.6 extra solves per point). Instead update the shift during Newton
  once the update is small (e.g. < 1e-3), and only re-solve if the final
  shift change exceeds GENIUS_VANDORT_TOL.
- Expected: -20..35 % Newton iterations per point. Validate against the
  outer-loop result (same tolerance).

### S5. Preconditioner (only if S1-S4 leave the linear solve dominant)
- Compare ASM-ILU(1)/(2) with RCM / nested-dissection ordering, GMRES
  restart 60 vs 120, and block-Jacobi(ILU) vs ASM at np=2, on benchmark A.
- Not pursued: direct LU (memory, ruled out earlier), larger ASM overlap
  (measured slower).

### S6. Mesh (process3d, separate from the solver)
- Per-region edge spacing: poly 0.1 um except within ~0.1 um of the gate
  edge over active; expected 297k -> ~200k nodes. Needs a new device run
  and a fresh baseline, so last.

## Acceptance
- Each step: benchmark A and B currents within tolerance of the reference,
  time and iteration counts recorded below.
- Final: rerun the full Id-Vg Vd=0.05 V sweep with all accepted steps and
  compare to idvg005 point by point.

## Findings

(filled in as steps are run)

### F1. Eisenstat-Walker in the equilibrium solve (2026-12-17)
- `ksp.ew=true` (PETSc EW defaults) on the 3D equilibrium solve from zero bias: Newton stalls
  (Eq(n) ~5e-2 after 29 iterations; baseline converges in 23). The large damped first steps need
  accurate linear solves.
- Change: EW applies only after a Newton step with update norm below `ksp.ew.gate` (0.1), i.e. in the
  local phase; earlier steps keep ksp.rtol.

### F2. 2D NMOS example (van Dort on, np 1), quick correctness check
| variant | Newton | GMRES | max rel. Id change vs ref |
|---|---|---|---|
| reference | 67 | 1660 | - |
| ksp.ew (gated) | 70 | 1383 | 1e-9 (5e-5 at the 3e-11 A point) |
| GENIUS_VANDORT_INNER=1e-2 | 69 | 2431 | 1.3e-5 |
| both | 99 | 2037 | 5e-4 |
| relative.tol 1e-3 | 64 | 1577 | 1e-9 |
- 2D Newton converges quadratically, so tail and inner-update effects are small; decided on 3D.
- The inner update triggers only near the end and the next step is wasted (update ~1e-8: the KSP
  apparently still used the pre-update residual). Kept off unless 3D shows a gain.
- The van Dort tolerance (1 meV) itself moves Id by ~1e-3 near threshold: acceptance for
  van Dort-related changes is 1e-3, not 1e-4.

### F3. Solver tuning stopped; mesh reduction instead (user decision 2026-12-17)
- The extruded 2.5D 2x2 NMOS (51k nodes) ran a full Id-Vg in ~7 min: small enough for MUMPS LU
  (1 linear iteration per Newton step). The 222k/297k process3d meshes cannot use MUMPS (15-47 GB).
- process3d/device.py: bottom end of the y lines now uses h_bulk (was refined back to h_field
  at the body contact, ~10 wasted levels); new CLI options --h-field and --ratio.
- L=0.4 device, same process state:
| mesh | nodes |
|---|---|
| crop x 1.0-7.55, z 0.2-5.6, depth 2.5 (previous) | 297 192 |
| crop x 2.0-6.5 (both S/D contacts whole), z 0.2-3.5 (active + 0.4 um field, no gate pad), depth 1.5 | 167 767 |
| + bulk spacing at the bottom | 149 868 |
| + --h-field 0.05 | 131 062 |
| + --ratio 1.4 | 103 939 |
- Run: scratch nmosL04/small_idvg005, baseline solver settings (installed binary).
- Speed-plan steps S1-S4 are implemented in Genius (ksp.ew/ksp.ew.gate, GENIUS_VANDORT_INNER)
  but not validated on 3D; ksp.ew without the gate stalls the equilibrium solve.

### F4. Result on the 104k-node mesh (installed binary, baseline solver settings)
- Genius fix: a linear breakdown at an iterate that already meets every residual tolerance with update
  < 100 x relative.tol is accepted (was: step halving until "too many failed steps"; the first 104k run
  died at Vg 2.883 V after 12 halvings). 2D example bit-identical; 5 such acceptances in the sweep.
- Full Id-Vg Vd=0.05 (34 points): 43 min wall (vs ~6.5 h on 297k nodes), 1.1 GB per rank.
- Id vs 297k mesh: -3 % at 0.5 V, -0.4 % at 1.0 V, +0.1 % from 2 to 3.3 V; Vt_cc 0.692 vs 0.690 V;
  SS 90 vs 95 mV/dec (the 297k excess below 0.3 V came from the cropped-away region).
- Measured: Vt_cc 0.714 V, SS 80 mV/dec, strong inversion ~17 % above the simulation.

### F5. S1 + S4 on the 104k mesh (ksp.ew=true, GENIUS_VANDORT_INNER=1e-2) - rejected
- Equilibrium to Vg 0.8 V: 302 Newton / 10 615 GMRES / ~29 min vs reference 161 / 8 291 / ~16 min;
  2 bias steps failed (DIVERGED_MAX_IT) and were halved; Id +2 % at 0.4-0.5 V, +5e-3 at 0.6 V.
- Mechanism: the inner update kicks a nearly converged iterate (0.05 meV shift change raises Eq(n)
  2e-11 -> 2e-6, carriers depend exponentially on the shift); with EW's loose linear solves Newton then
  recovers only linearly and stalls at the 30-iteration limit. Converge-then-update (outer loop) is the
  right order here. Both stay in the code, default off; production runs use the reference settings.

### F6. Vd=3.3 Id-Vg on the 104k mesh; linear-failure handling replaced (2026-12-17)
- Run (baseline settings, F4 rule): 1 h 52 min, stopped at Vg 3.0 V. A GMRES breakdown on the first
  Newton step after a bias step (residuals in tolerance, update 1.5e-3 > the F4 limit 1e-3) halved the
  step until "too many failed steps".
- Result to 3.0 V: Vt_cc 0.581 V (meas 0.649), DIBL 34 mV/V (meas 19), SS 92 mV/dec (meas 85, fit
  1 nA-100 nA), Id(3.0 V) 595 uA (meas 664, -10 %), gm_max 323 uS (meas 411).
- Change: the F4 acceptance rule is removed. SNESSetMaxLinearSolveFailures(snes, 3): a failed linear
  solve gives Newton the best linear iterate as its step and the residual/update test decides; the 3rd
  failure in one solve is a divergence (bias-step recovery as before). -ddm_snes_max_linear_solve_fail
  overrides it (PETSc options for the DDM solvers take the ddm_ prefix).
- 2D example (van Dort on, np 1): data identical to the previous reference. Not yet rerun in 3D (user:
  make the change, don't rerun).
