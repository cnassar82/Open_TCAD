# Genius 3D Solver & Device Meshing Audit Plan

**Date:** 2026-12-17
**Context:** Audit of uncommitted Genius MPI/PETSc/SNES/DDM changes (`Genius-TCAD-Open/`), `suprem4/doc/genius_3d_speed_plan.md`, and 3D device meshing (`process3d/device.py`, `process3d/hybrid.py`, `process3d/tif3d.py`).
**Verified build environment:** PETSc 3.24 (OpenMPI, 32-bit `PetscInt`) with `PETSC_HAVE_MUMPS`, `PETSC_HAVE_SUPERLU`, `PETSC_HAVE_SUPERLU_DIST`, `PETSC_HAVE_HYPRE`, `PETSC_HAVE_SUITESPARSE`, `PETSC_HAVE_PTSCOTCH`, `PETSC_HAVE_SCALAPACK`.

---

## Priority 0 — Bugs in Current Uncommitted Changes (Fix Before Committing)

- [ ] **G0.1 [HIGH — Silent wrong physics in MPI] `vandort_update()` scrambles face-to-field mapping with >= 2 semiconductor regions**
  - **Files:** `Genius-TCAD-Open/src/solver/ddm_common/ddm_solver.cc:398-466, 569-597`
  - **Root cause:** `vandort_init` calls `Parallel::allgather(rec)` *inside* the per-region loop (`[R0_r0, R0_r1, R1_r0, R1_r1]`), whereas `vandort_update` calls `Parallel::allgather(En)` *once* (`[R0_r0, R1_r0, R0_r1, R1_r1]`). With >= 2 matching semiconductor regions and `np > 1`, `En[k]` is silently paired with the wrong `s.gfaces[k]`. Also `nskip` (`L502, 526`) double-counts ghost nodes and `nwarm` is not summed across ranks.
  - **Fix:** Either build `s.gfaces` with a single `Parallel::allgather(rec)` after the region loop (recording region index per face so nearest-face search still filters by region), or store per-region face ranges and `allgather` `En` per region. Count `nskip` only on owned nodes and sum `nwarm`.

- [ ] **G0.2 [HIGH — Crash/UB in MPI] `FEM_PDESolver::set_parallel_dof_map()` mixes incompatible iterators & miscomputes ghost DOFs**
  - **File:** `Genius-TCAD-Open/src/solver/fem_pde_solver.cc:48-110` (reachable via diff at `L266-269`)
  - **Root cause:** `L49` sets `nd_end = mesh.local_nodes_end()`, then `L98` loops `for (nd = mesh.active_nodes_begin(); nd != nd_end; ++nd)` (different predicates), and remote nodes are deleted on `_distributed_mesh = true` so `global_dof_id()` for ghost nodes is wrong.
  - **Fix:** Replace `L96-110` with the `owned_offsets` + `Parallel::allgather` pattern from `fvm_parallel_dof_map.h:77-104`.

- [ ] **G0.3 [MEDIUM — Crash/UB] `MetisPartitioner::_do_partition()` unguarded on `n_elem == 0` or `n_elem < n_pieces`**
  - **Files:** `Genius-TCAD-Open/src/partition/metis_partitioner.cc:72-158`, `src/contrib/metis/pmetis.c:111-114`
  - **Root cause:** `n_elem == 0` indexes `&vwgt[0]`/`&part[0]` out of bounds; `n_elem < n_pieces` causes METIS 4.0 to return early leaving `part[]` uninitialized; METIS 4.0 returns `void`, making the linear fallback at `L186-198` unreachable.
  - **Fix:** Skip `n_elem == 0` (`continue`), and fall back to linear partitioning whenever `n_elem <= n_pieces`.

- [ ] **G0.4 [MEDIUM — Preexisting UB affecting `ksp.ew`] `KSPDefaultConverged(..., this)` type-puns `DDMSolverBase*` as `KSPConvergedDefaultCtx*`**
  - **File:** `Genius-TCAD-Open/src/solver/ddm_common/ddm_solver.cc:2505-2539`
  - **Root cause:** `KSPConvergedDefault` expects a `KSPConvergedDefaultCtx*` from `KSPConvergedDefaultCreate`, not `DDMSolverBase*`; PETSc reads the vtable pointer as `cctx->initialrtol` etc. Also `L2531` hardcodes `kspit = min(1000, n_global_dofs/10)` on every iteration, overriding `-ksp_max_it`.
  - **Fix:** Allocate/destroy a real `KSPConvergedDefaultCtx` (or write the convergence check directly from `rnorm`, `rnorm0`, `rtol`, `abstol`, `dtol`, `maxits`) and stop overwriting `-ksp_max_it`.

- [ ] **G0.5 [MEDIUM] `GENIUS_VANDORT_INNER` leaves `snes->norm` & `function_norm` stale; `SNESSetMaxLinearSolveFailures(3)` accepts `NANORINF`/`PC_FAILED`**
  - **File:** `Genius-TCAD-Open/src/solver/ddm_common/ddm_solver.cc:96, 698-722, 2468-2495`
  - **Fix:** If keeping `GENIUS_VANDORT_INNER`, recompute `VecNorm(F, NORM_2, &fnorm)` and update `snes->norm` + `function_norm` after `SNESComputeFunction`. For linear-solve failure tolerance, abort immediately on `KSP_DIVERGED_NANORINF` / `KSP_DIVERGED_PC_FAILED` / `KSP_DIVERGED_INDEFINITE_PC` and only pass through partial iterates on `DIVERGED_BREAKDOWN` / `DIVERGED_ITS` when the linear residual decreased.

- [ ] **M0.1 [MEDIUM] Wafer-bottom anchor (`k = 0`) overrides the new `end_spac_hi=spec.h_bulk` fix**
  - **File:** `process3d/device.py:150-163`
  - **Root cause:** `for k in range(nl + 1)` includes `k = 0` (`y_if[0]`) with `h_surface = 0.001` um. Whenever `y_bot == y_if[0]`, `grid.py:34` picks `min(h_bulk, 0.001) = 0.001`, silently undoing `end_spac_hi`.
  - **Fix:** Skip `k == 0` in the anchor loop. Also guard `min_y_gap` merging (`device.py:172-179`) so `y_bot` is never dropped, pass `qhull_options="QJ"` in `hybrid.py:169-171` to avoid `dl.coplanar` crashes on rectilinear lattices, and avoid bbox-dumping all free nodes in `hybrid.py:231`.

---

## Priority 1 — Genius 3D Solver Speed & Robustness Improvements

- [ ] **G1.1 [Quick Win] Fix two broken PETSc 3.24 preconditioner hooks (unlocks already-linked SuperLU ILUT, ASM-MUMPS, Hypre)**
  - **Files:** `Genius-TCAD-Open/src/solver/fvm_flex_nonlinear_solver.cc:865, 881, 937, 1060, 1090` (and matching sites in `fvm_nonlinear_solver.cc`, `fvm_linear_solver.cc`, `fem_linear_solver.cc`)
  - **Fix:**
    1. Rename `-sub_pc_factor_mat_solver_package` -> **`-sub_pc_factor_mat_solver_type`** (PETSc 3.9+ name), unlocking **ASM + SuperLU ILUT** (MC64 `LargeDiag` + threshold dropping) and **ASM + MUMPS**.
    2. Change `#ifdef PETSC_HAVE_LIBHYPRE` -> **`#if defined(PETSC_HAVE_HYPRE) || defined(PETSC_HAVE_LIBHYPRE)`** (PETSc 3.24 macro), unlocking Hypre `Euclid` / `BoomerAMG`.

- [ ] **G1.2 [Highest Impact — Root Cause of Breakdowns & 145 GMRES Iters] Add Column Scaling / Ruiz Equilibration**
  - **Files:** `Genius-TCAD-Open/src/solver/ddm1/ddm1_semiconductor.cc:67-79`, `src/solver/ddm1/ddm1.cc:1038`, `src/solver/fvm_flex_nonlinear_solver.cc`
  - **Root cause:** DDML1 applies only static left (row) scaling; `psi ~ 1 V` vs `n, p ~ 1e-10..1e20 cm^-3` creates 15-20+ orders of magnitude column scaling mismatch inside every 3x3 nodal block.
  - **Fix:** Apply 3-5 passes of Ruiz row+column equilibration ($J \leftarrow D_r J D_c$ using `MatGetRowMaxAbs` + `MatGetColumnNorms(..., NORM_INFINITY)`), or scale carrier columns by `max(|n|, n_floor)` / `max(|p|, p_floor)` around `KSPSolve`, leaving Newton variables and convergence criteria unchanged.

- [ ] **G1.3 [CLI-Testable Now] Benchmark MUMPS BLR + Lagged LU (`LU_PRECOND`) and ASM-ILU Tuning**
  - **Files:** `Genius-TCAD-Open/src/solver/fvm_flex_nonlinear_solver.cc:640, 849, 894-895, 955-1030`
  - **Tests on the 104k-node benchmark (`bench_vg1` / `bench_vg26`):**
    1. `LU_PRECOND` (`pclu.lag=5..10`) + MUMPS Block Low-Rank (`-mat_mumps_icntl_35 1 -mat_mumps_cntl_7 1e-4`) — cuts 3D MUMPS memory & factor time 2-4x.
    2. ASM-ILU tuning: `-ksp_pc_side right`, `-sub_pc_factor_mat_ordering_type rcm` (currently `NATURAL`), `-ksp_gmres_restart 100`, `-snes_lag_preconditioner 2` or `3` (currently hardcoded to `1` at `L849`), and ASM + SuperLU ILUT after G1.1.

- [ ] **G1.4 [Medium-High Impact] Log-Density (Quasi-Fermi) DC-Sweep Predictor**
  - **File:** `Genius-TCAD-Open/src/solver/ddm_common/ddm_solver.cc:1062-1088`
  - **Root cause:** `Predict=true` extrapolates `n, p` linearly, wildly overshooting or going negative across subthreshold/weak inversion.
  - **Fix:** Extrapolate `psi` linearly/quadratically and `log(n), log(p)` linearly/quadratically (clamping `delta_ln` to `+/- 10`). Expected: 20-40% fewer Newton iterations across turn-on.

- [ ] **G1.5 [Medium Impact] Reduce Assembly Overhead in 3D `DDM1_Jacobian`**
  - **Files:** `Genius-TCAD-Open/src/solver/ddm1/ddm1_semiconductor.cc:1124-1247`, `src/solver/ddm1/ddm1.cc:1004-1038`, `src/solver/fvm_flex_nonlinear_solver.cc:849, 967`
  - **Fix:** Precompute/cache nodal low-field mobility + `(psi, n, p)` derivatives once per node instead of evaluating 24-derivative `AutoDScalar` mobility twice per edge per element (~12-24x redundant in 3D). Also allow `NSLagJacobian` during tail Newton iterations (`pnorm < 1e-2`) for ASM-ILU.

---

## Priority 2 — 3D Device Meshing Reduction & Conditioning (Target: <= 50k Nodes -> MUMPS Direct LU)

Crossing **<= 50k nodes** lets Genius use MUMPS direct LU (~5-7 min/sweep, 1 linear iter/Newton, zero GMRES breakdowns).

- [ ] **M2.1 [~25-35% fewer Y-levels] Restrict `h_surface` (1 nm) strictly to the active Si channel & gate-oxide top**
  - **File:** `process3d/device.py:150-164`
  - **Fix:** Apply `h_surface` only to `y_ref` (active Si surface) and poly-bottom (gate-oxide top). Give poly-top and upper S/D dielectric interfaces `h_field` (0.05-0.1 um).

- [ ] **M2.2 [~35-50% fewer X-Z nodes & fewer slivers] Replace 3-node-wide mandatory ribbons in `hybrid.py`**
  - **File:** `process3d/hybrid.py:55-67, 149-162`
  - **Root cause:** `_column_signature()` hashes all `ny` levels (including inert LOCOS/nitride top staircases) and `diff` locks all 4 corners of both bordering columns along every signature change, turning every straight edge into a 3-node-wide dense ribbon at full tensor-grid density.
  - **Fix:** Ignore upper-dielectric staircase steps above a cutoff in `_column_signature`; extract boundary polylines between distinct signatures and mark only **corner vertices** (direction changes / junctions) as mandatory.

- [ ] **M2.3 Expose & relax region-aware `PlaneSpec` tolerances**
  - **Files:** `process3d/hybrid.py:38-43, 70-84, 181-194`, `process3d/device.py:744`
  - **Fix:** Expose `--tol-log`, `--tol-y`, `--dop-floor` on the CLI; use region-aware `tol_y` (e.g. `0.001` um in ACTIVE, `0.005-0.01` um in field), `floor = 1e15` cm^-3, and skip `poly` doping gradients in `_node_data()` when poly is degenerately doped (`> 1e19`).

- [ ] **M2.4 [~15-25% fewer DOFs] Trim electrically inert poly & dielectric height**
  - **File:** `process3d/device.py:240-256`
  - **Fix:** Add `--poly-thickness` (e.g., `0.05` um above gate oxide, keeping poly-depletion physics while removing 3 DOFs/node across 15-25 upper poly Y-levels) and cap non-gate field-oxide/nitride height above `y_si_act`.

- [ ] **M2.5 [Immediate 2x reduction] Add Z-symmetry half-device option (`--half-z`)**
  - **File:** `process3d/device.py`
  - **Fix:** Crop at channel width midpoint `z_mid` (Genius' outer Neumann BC is an exact symmetry plane; double terminal currents in post-processing). Combined with M2.1-M2.4, brings the UCB CMOS161 device to **~20k-30k nodes** (well inside MUMPS LU).

- [ ] **M2.6 [Medium/Long-term Conditioning & Full-3D Scaling]**
  - Replace lattice-subset `scipy.spatial.Delaunay` in `hybrid.py` with a quality **Constrained Delaunay Triangulation** (`min_angle >= 20 deg`) to eliminate near-180 deg slivers that hurt `ASMILU2` and `prepare_for_vector_reconstruct()`.
  - Smooth `s_node` outside ACTIVE to keep LOCOS prism tilt `theta <= 15 deg`.
  - Long-term (FinFET/FDSOI / full 3D without symmetry): true 3D graded `TET4_FVM` meshing (TetGen/Gmsh + `Truncation=no`) to coarsen bulk/field in all 3 dimensions and eliminate 500:1 extruded aspect ratios.

---

## Verification Plan

- [ ] **MPI correctness tests:** Run `vandort` with >= 2 semiconductor regions on `np=1` vs `np=2` (verify bit-close / `< 1e-6` agreement); run `MetisPartitioner` on a small cluster (`n_elem < np`) without crash.
- [ ] **Solver benchmark (`genius_3d_speed_plan.md` S0):** Measure wall time, Newton iters, GMRES iters, peak RAM, and max relative `Id` error (`< 1e-3`) on `bench_vg1` and `bench_vg26` for G1.1 (SuperLU ILUT), G1.2 (Ruiz scaling), G1.3 (MUMPS BLR + lagged LU / ASM-ILU RCM+right), and G1.4 (log-density predictor).
- [ ] **Mesh reduction benchmark:** Rebuild UCB CMOS161 L=0.4 with M0.1 + M2.1-M2.5, verify node count (`104k -> ~25k-45k`), check `Vt_cc` / `SS` / `Id(Vd=0.05, 3.3)` against the 104k/297k reference, and confirm MUMPS LU solves cleanly in minutes.

---

## Status 2026-12-17 (worked through; uncommitted)

Benchmark: L=0.4 um UCB NMOS, `--top-cap 0.1 --half-z` mesh (42 358 nodes), equilibrium + Vd=0.05 +
Vg 0..0.6 V (step 0.1), DDML1 + van Dort, GMRES/ASMILU2, 2 MPI ranks. Reference "A" = all P0 fixes + G1.4:
304 s, 125 Newton, 3199 GMRES. Scratch: nmosL04/bench42.

| item | result |
|---|---|
| G0.1 | Fixed: per-region face ranges, En gathered region by region; nskip/nwarm count owned nodes, nwarm summed. Two-Si-region 2D deck: np1 vs np2/np4 Id within 4e-12. |
| G0.2 | Fixed: owned node global dofs from the block offset, ghosts from the owner by node id (allgather). FEM path not exercised by the DDM runs. |
| G0.3 | Fixed: empty clusters skipped; n_elem <= n_pieces takes the linear partition (METIS not called). |
| G0.4 | Fixed: `include/solver/ksp_default_converged.h` (PETSc default rules with own rnorm0), used by all solvers instead of `KSPConvergedDefault(..., this)`; DDM no longer resets the KSP iteration limit (set once in create_solver, `-ddm_ksp_max_it` overrides). 2D: identical Newton/GMRES counts and currents. |
| G0.5 | GENIUS_VANDORT_INNER removed (rejected in speed plan F5). Linear failures: KSP post-solve hook passes a failed solve to Newton only for DIVERGED_BREAKDOWN / DIVERGED_ITS with a reduced residual; anything else ends the solve at once (NaN already did). Note: PETSc options of the DDM solvers take the `ddm_` prefix. |
| M0.1 | Fixed: k=0 (wafer bottom) no longer an anchor; the bottom line survives min_y_gap merging; Delaunay retries with QJ when qhull drops a node; a straddling triangle with no free node inside adds only the free node nearest its centroid (was every node of its bbox). The 104k mesh is bit-identical (none of these cases occurred there). |
| G1.1 | Fixed: `-sub_pc_factor_mat_solver_type`; `PETSC_HAVE_HYPRE` accepted. PC=ILU now runs Hypre/Euclid (2D np1/np2 currents within 2e-10 of ASM). |
| G1.2 | Rejected: `-ddm_ksp_diagonal_scale(_fix)` 331 s / 3734 GMRES vs 304 s / 3199 (ILU is invariant to diagonal scaling; the scaling only changes the GMRES norm). Full Ruiz not implemented for the same reason. |
| G1.3 | MUMPS LU serial at 42k nodes: ~6.5 s per Newton step vs 2.4 s for GMRES/ASMILU2 np2 (3D fill-in); stopped. RCM sub-ordering alone: 327 s (worse), reverted. GMRES restart 100 (code: 60): see below. |
| G1.4 | Done: log-density projection of n, p (DDM1) and projection of the van Dort shifts with the same weights; `GENIUS_PREDICT_LEGACY=1` restores the old predictor. 3D: 304 s / 3199 GMRES vs legacy 357 s / 4734 (-15 % wall). 2D subthreshold Id vs a tight van Dort tolerance: within 0.24 % (legacy 2.2 %). The outer van Dort loop still re-solves most points: the largest shift change is at the spacer-edge corner (x 4.41 um), 3-10 meV per 0.1 V. |
| G1.5 | Not done. Profile (52k nodes, np2): KSPSolve 42 % (PCApply 32 %, ILU factor 12 %), Jacobian 30 %, residual 12 %. Caching mobility per node could save up to ~25 % of the run; a large AD refactor, left for a separate step. |
| M2.1 | No change needed: only the Si surface and the gate-oxide top are h_surface anchors already (checked on the L=0.4 mesh). |
| M2.2 | Deferred: on the capped mesh the plane keeps 1123 of 1416 lattice nodes (518 ribbon-mandatory); at most ~20-30 % fewer. |
| M2.3 | CLI `--tol-log --tol-y --dop-floor`. tol_y 0.002: 42k -> 35k nodes; floor 1e15: no change; defaults kept (accuracy). |
| M2.4 | `--top-cap` (um above the active Si surface; the cut poly top is the gate electrode): 104k -> 80k nodes. |
| M2.5 | `--half-z` implemented with a mirror-symmetry check that refuses asymmetric structures. The UCB L=0.4 device is NOT symmetric (tilted implants: up to 1.4 dex surface doping, 240 nm layer thickness at mirrored columns): lower half x2 = +25 % subthreshold current, lower + upper = 0.97 x full. |
| M2.6 | Deferred (long-term). |
| Deck writer | device.py now writes the tuned METHOD (tol 1e-14, MaxIteration 30). |

### Rerun after the fixes (2026-12-17)

Mesh `--top-cap 0.1` (whole width; half-z refused): 80 284 nodes (was 103 939). Solver: all fixes above, GMRES
restart 100, new predictor, ASMILU2, 2 ranks; the two sweeps ran at the same time (4 ranks on 4 cores).

| | 104k mesh, before | 80k mesh, after | measured |
|---|---|---|---|
| Vd=0.05 wall | 43.2 min (alone) | 30.2 min (sharing the machine) | |
| Vd=3.3 wall | died at Vg 3.0 V after 112 min (breakdown halvings) | 51.4 min, complete, 1 tolerated linear failure, 0 recoveries | |
| Vt (0.1 uA x W/L), Vd=0.05 / 3.3 | 0.692 / 0.581 V | 0.692 / 0.582 V | 0.710 / 0.650 V |
| DIBL | 34 mV/V | 34 mV/V | 19 mV/V |
| SS (1-100 nA), Vd=3.3 | 92 mV/dec | 92 mV/dec | 83 mV/dec |
| Id(Vg=3.3), Vd=0.05 / 3.3 | 30.0 uA / (n/a) | 29.9 / 688 uA | 35 / 744 uA |

80k vs 104k Id: -3.4 % at 0.5 V (Vd=3.3), -0.9 % at 0.7 V, -0.3 % from 1 to 3.3 V. The physics gaps to the
measurement (DIBL 1.8x, strong inversion ~8-10 % low) are unchanged: process/mobility, not the solver.


---

## Re-Audit Follow-Up (2026-12-18, pre-commit)

Core Genius fixes (`G0.1`–`G0.4`, `G1.4`) verified clean and `test_process3d_device`/`hybrid`/`genius_tet4_fvm` pass (24/24). Remaining edge-case bugs found in the uncommitted diff to fix before committing:

### Genius C++
- [x] **GF1 [HIGH] `KSPSetPostSolve` (`G0.5`) is overwritten when `ksp.ew` is enabled (`Genius-TCAD-Open/src/solver/ddm_common/ddm_solver.cc:103-116, 660-684`)**
  - When `SNESKSPSetUseEW` is active, PETSc's `SNESSetUp()` installs `KSPPostSolve_SNESEW` in the single `ksp->postsolve` slot, overwriting `__ddm_ksp_post_solve`.
  - **Fix:** After `SNESSetUp`, save any existing `ksp->postsolve`/`ksp->postctx`, install `__ddm_ksp_post_solve`, and chain to the saved callback before calling `ksp_post_solve()`.
- [x] **GF2 [LOW — Behavioral] `PETSC_HAVE_HYPRE` (`G1.1`) switches serial `ILU_PRECOND` from PETSc `PCILU` to Hypre/Euclid (`fvm_flex_nonlinear_solver.cc:878`, `fvm_nonlinear_solver.cc:924`, `fvm_linear_solver.cc:608`, `fem_linear_solver.cc:465`)**
  - Hypre/Euclid lacks `MAT_SHIFT_NONZERO` and `PCFactorSetAllowDiagonalFill` that serial `PCILU` had. If native `PCILU` is desired on `np=1` (keeping Hypre for parallel `ILU_PRECOND` and `BOOMERAMG`), remove the `#if defined(PETSC_HAVE_HYPRE)` branch in the `n_processors() == 1` `else` block.
- [x] **GF3 [MINOR] `ddm_solver.cc:683`:** Move `RECORD()` inside `if(usable)` (or also log the aborted failure reason in the `else` branch).

### `process3d` Meshing
- [x] **MF1 [HIGH] `Delaunay(..., qhull_options="QJ")` emits zero-area collinear boundary triangles and `NaN` transforms (`process3d/hybrid.py:169-175, 232-235, 250-251`)**
  - On rectilinear lattices, `QJ` creates degenerate zero-area boundary triangles (e.g., 8/40 on a 5x5 grid with `dl.transform == NaN`) that are not filtered out before `write_tif3d()`.
  - **Fix:** Compute unjoggled triangle areas in `Pall[kid]` and filter out degenerate triangles (`|area| <= 1e-12 * bbox_area`) in `_encroached_splits`, the straddle loop, and the returned `Plane`.
- [x] **MF2 [HIGH] `--half-z` silently cuts off-center on odd/non-aligned grids and crashes on `nz == 1` (`process3d/device.py:278-286`)**
  - `argmin(|ze_all - 0.5*(z0+z1)|)` picks the nearest edge without verifying it is at the midpoint (e.g., 3-column grid silently produces a 1/3-width device while doubling `contact_res`).
  - **Fix:** Require `len(iz_sel) >= 2` and `abs(z_sym - 0.5*(z0 + z1)) <= 1e-6`, raising `ValueError` otherwise.
- [x] **MF3 [MEDIUM] `_check_mirror` ignores doping sign (`process3d/device.py:241-242`)**
  - Uses `log10(mean(abs(net)) + 1.0)`, so opposite-type doping (`1e16` B vs `1e16` P) passes as symmetric. Compare donor and acceptor surface concentrations separately.
- [x] **MF4 [MEDIUM] `--half-z` silently drops contacts located only on the cut-away upper half (`process3d/device.py:283-292`)**
  - Compute/check full-window contact openings before cropping `iz_sel` and raise `ValueError` if any contact loses all columns in the lower half (or is asymmetric).
- [x] **MF5 [MEDIUM] `--top-cap` edge cases for `gate` contact (`process3d/device.py:336-354, 464-476`)**
  - Validate `spec.top_cap > 0` (`<= 0` places `gate` directly on channel silicon, shorting gate to Si).
  - Raise `ValueError` if `poly` existed before capping and `top_cap <= tox` removes all poly.
  - When a `gate` `CONTACT` opening sits over thick LOCOS (cut down to oxide by `top_cap`), fall back to the exposed `POLY` columns so `gate` is not dropped.
- [x] **MF6 [LOW] `--top-cap` with `follow=False` and empty `ACTIVE` produces `y_cap = NaN` (`process3d/device.py:338`)**
  - Fall back to `si_top` when `active` has no finite entries.

### Status of the follow-up (2026-12-18)

All nine items are fixed. Genius rebuilt and installed; 71 process3d/tet4/parallel tests pass (2 skipped),
7 of them new (one per MF item).

| Item | Fix | Check |
|---|---|---|
| GF1 | The audit's mechanism is reversed for PETSc 3.24: `SNESGetKSP` installs `KSPPreSolve_SNESEW`/`KSPPostSolve_SNESEW` when it creates the KSP (gdb trace), and *our* `KSPSetPostSolve` in `create_solver` overwrote the EW post-solve. Now `hook_ksp_post_solve()` saves whatever post-solve is installed and chains to it (EW first, then ours); a `SNESSetUpdate` hook repeats this at every Newton iteration for PETSc versions that install it in `SNESSetUp`. | 2D deck, EW off: drain current and linear iterations (1660) bit-identical to the reference. EW on: the equilibrium solve diverged before (MAX_IT at 30 Newton steps, with and without the fix's hook disabled in an A/B build) and now converges; the sweep takes 838 linear iterations instead of 1660, Id within 5e-4 of the reference above Vg = 0. Forced linear failures (`-ddm_ksp_max_it 3`) with EW on still print the "step taken" decisions. |
| GF2 | Serial `ILU_PRECOND` is PETSc `PCILU` again (shift NONZERO, diagonal fill); Hypre/Euclid only for np > 1. | 2D deck PC=ILU np1: no Euclid in the log, Id within 5e-4 of the reference. |
| GF3 | The aborted case logs "no usable step" with the residuals. | — |
| MF1 | `hybrid._Tri`: Delaunay without zero-area triangles; neighbours, transforms (exact coordinates) and point location recomputed on the remaining triangles, so refinement, straddle check, encroachment and the returned plane all use the same clean mesh. | 5x5 lattice with QJ: 8 slivers removed, area exact, 16 boundary edges, neighbours symmetric, every lattice/edge point located. The L=0.4 mesh did not hit QJ: remesh byte-identical. |
| MF2 | `--half-z` needs >= 2 z columns and a column edge at the window centre (1e-6 relative). | tests |
| MF3 | `_check_mirror` compares surface donor and acceptor concentrations separately. | test (1e19 B vs 1e19 P refused) |
| MF4 | `_check_contacts_mirror`: on the full window, every contact must have columns in the kept half and the same width on both sides per x row. | tests (contact only on the cut half; one-sided contact) |
| MF5 | `top_cap` must be > 0; a cap that removes all the stack's poly is refused; a contact whose opening has no semiconductor left (gate pad over cut-away LOCOS poly) falls back to its labelled conductor's exposed top, with a note. | tests |
| MF6 | No finite active silicon (follow off): the cap is measured from the highest silicon surface; no silicon at all raises. | test |

Note on S1 (Eisenstat-Walker, rejected earlier as slower/unstable): those measurements ran with the EW
post-solve missing (GF1). With it restored, EW halves the 2D linear iterations. Re-measure S1 on the 3D
device before deciding; it stays off by default here (one change at a time).

**NMOS rerun after the follow-up fixes (2026-12-18).** Remeshed with the fixed process3d (byte-identical
80,004-node mesh), both Id-Vg sweeps on 2 ranks each, run together: Vd = 0.05 V 29 min, Vd = 3.3 V 51 min
(2 tolerated GMRES breakdowns at converged iterates, 0 recoveries; 14,855 vs 14,941 linear iterations).
Id matches the previous run to < 3e-6 from Vg = 0.3 V up at both drains (Id(3.3 V) 29.87 uA and
688.5 uA); below 1e-12 A (Vg <= 0.2 V, Vd = 0.05 V) it moves by up to 46 %, the solver-tolerance floor
seen before. Vt, SS, DIBL and the website figures are unchanged.

## External review of 64b30ff/5f960d5 (2026-12-18)

| # | Finding | Verdict | Action and check |
|---|---|---|---|
| 1 | Workbench Genius runs lack `OPENBLAS_NUM_THREADS=1` | Not reproduced: the Ubuntu pthread OpenBLAS falls back to `OMP_NUM_THREADS=1`, which the runner sets (3 threads per rank with or without it, np 2) | Set it anyway in `workbench/runner.py`, so the limit doesn't depend on the BLAS build |
| 2 | Missing input file deadlocks MPI (rank 0 exits, others wait in a broadcast) | Reproduced: np 2 hung until killed | `main.cc`: rank 0 checks, broadcasts the result, all ranks stop together. Every error exit in `main` now returns 1 (was 0, so the workbench recorded "Completed"). np 2 now exits 1 in 1 s |
| 3 | `&v[0]` on an empty vector when a rank owns no DOFs | Valid (undefined behaviour) | `v.data()` in the fvm/fem/explicit/AC solvers and `petsc_matrix.cc` |
| 4 | `GENIUS_VANDORT_FIELD=lsq` not gathered across ranks | Already handled: `lsq` is switched off for np > 1, with a log message | None |
| 5 | Private PETSc struct use not guarded before 3.6 | Valid (older builds only) | Header paths for PETSc ≤ 3.2 and 3.3–3.5, the same pattern as mix_solver.cc |

Check: the base deck on 1 rank gives bit-identical I–V before and after (normal and legacy predictor). On 2 ranks the committed and fixed binaries agree to 4.5e-15 relative, which is ordinary run-to-run round-off. The runner tests (run_guard, run_status, deck_points) pass.
