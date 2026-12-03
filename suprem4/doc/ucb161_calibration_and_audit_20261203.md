# CMOS161 calibration and code audit: work summary (2026-12-01 to 2026-12-03)

Covers the UCB CMOS161 (0.35 um) calibration from the long-channel stage through the short-channel
stage, the numerical defects found along the way, and the external meshing/convergence audit.
Experiments are in `suprem4/experiments/m56`-`m68`; every step is committed (commits listed at the end).

## 1. Status

| Item | State |
|---|---|
| Long channel (L = 2 um) Vt and body effect, NMOS and PMOS | Matched Fig. 18 before the audit (m58/m59/m62) |
| PMOS short channel (L = 0.4 um) at Vbs = 0 | Matched Fig. 18b (-0.572 vs -0.567 V, m62) |
| PMOS short-channel body effect | Too strong: gamma 0.46/0.40 vs 0.43/0.37 at L = 0.4 um |
| Numerical boron leak through the gate oxide | Root cause found and fixed |
| External audit (`code_audit_meshing_convergence.md`) | All items worked; most fixed. Fixes found to be wrong were not applied, and six applied fixes that failed on the CMOS161 flow were reverted after bisection |
| CMOS161 full flow on the final build (m68) | Running since 04:54 on 2026-12-03 (NMOS/PMOS at L = 2.0 and 0.4 um) |
| RIT SubCMOS full flows | Fail with or without today's changes (PMOS "error in chop" panic; NMOS diffusion retry exhaustion). Not yet diagnosed |

The audit changes the device numbers. In particular the corrected van Dort surface field is up to about
2x larger, so the long-channel Vt calibration has to be redone from m68.

## 2. Calibration findings

### Long channel (L = 2 um)
- **Quantum confinement is required.** A van Dort correction was added to Genius (`GENIUS_VANDORT=1`,
  `ddm_solver.cc`). With it, NMOS needs a poly activation cap `phosphorus poly act.poly=9e18`, from a
  C-V fit of the gate. PMOS needs a phosphorus interface trap
  (`trap.max=1e14`, Oh & Ward h/r parameters).
- **NMOS (QM + P cap):** 0.666 / 0.936 / 1.222 V vs 0.671 / 0.932 / 1.173 V measured (Vbs = 0/1/3 V).
- **PMOS (QM + trap):** -0.604 / -0.855 / -1.156 V and gamma 0.549 / 0.516, against -0.602 / -0.856 /
  -1.158 V and 0.556 / 0.519 measured.
- **1D checks (m59):**
  - The implant doses and screens are right.
  - Phosphorus Si/SiO2 segregation (m = 30 vs 10) makes no difference.
  - The trap removes the 2.9e11 cm^-2 of phosphorus that the PMOS channel needs gone.
  - Well OED is too strong, but that isn't the Vt cause.

### Short channel (PMOS, L = 0.4 um)
- **Measured target.** Fig. 18b, from the same wafers as the long-channel data, is the right target:
  -0.567 / -0.765 / -0.960 V, gamma 0.433 / 0.367. Table 8's gamma (0.33/0.31) comes from other wafers.
- **m62:** -0.572 / -0.784 / -0.997 V. Roll-off is 25 mV against 35 mV measured at Vbs = 0.
  - The source/drain channelling tail has no effect on Vt: dual and single Pearson give the same result.
  - The remaining error is a body effect that is too strong at short L.
- **Process findings:**
  - **Spacer etch.** The run sheet and UCB's TSUPREM4 deck use an endpoint spacer etch, so the 8 nm gate
    oxide stays over the S/D during the implant. A 10 nm oxide etch before the Ti silicide is needed.
  - **Activation kinetics.** Turning boron kinetics off (`act.tau.0=0`, an old work-around) made S/D Rs
    49 Ohm/sq against 80 measured. Kinetics back on gives 85-93.
  - **LDD overlap.** The P-LDD reaches about 60 nm under the gate, against about 30 nm for NMOS. This is
    Fermi-enhanced boron diffusion in the 900 C TEOS anneal, not kinetics or point defects.
  - **Junction depth.** The S/D junction is too deep (0.32 vs 0.26 um), because of the dual-Pearson
    channelling tail.

### Analysis tools added
`m60 junction.py / edge.py / strayb.py / oxmesh.py`, `m61 sdprof.py`, `m64 degen.py`, and a
`SUPREM4_TRACE_BOX` diagnostic in `diffuse/solve_time.c`. The diagnostic prints the per-material maximum
of one impurity in a box after every step, and writes a structure at each decade it crosses.

## 3. Defects found and fixed during the calibration

| Defect | Symptom | Fix (commit) |
|---|---|---|
| Activation kinetics re-evaluated inside Newton | Newton stalled in the PMOS TEOS anneal (75 rejections in 4 min) | Relax once per time step with a frozen cap (30f74b3) |
| van Dort applied in degenerate S/D | Outer loop oscillated at a source corner; 4x slower | Skip nodes above 1e19, later replaced by a smooth taper (faff1a4, G1) |
| Thin-film layering split edges ~1e-4 nm from nodes on a level | Near-duplicate points and zero-area triangles (couplings ~1e6) carried boron through the gate oxide: 2.8e17 cm^-3 in the channel. Earlier m59/m56 L = 0.4 um results were affected | No split within 10 % of an edge end (4938f14) |
| Stale CHP couplings (audit M1) | Thin-film barrier test: 16-layer oxide gave 23x the exact P dose | Refresh all edge couplings and cascade the repair (3f6acc9) |

## 4. External audit

The audit lists about 40 findings in four areas. Every claim was checked against the code before
changing anything. Phases 1-2 were done directly; phases 3-4 were done by five agents, each owning
separate files, with compile-only checks.

**Fixed (highlights):**
- Uninitialized doped-deposit concentration under the geometry core (M3). The RIT decks use
  `deposit poly ... phosphorus conc=`.
- T-junction nodes left at zero fields (C1).
- Silent mesh-check passes, and a rollback when the reload fails embedding (C3).
- Potential norm 0/0 (S1).
- Trap/cluster dose created in `init_rhs` (S2).
- FE warm start erased (S6).
- Flow fuse float and reset (S8).
- Jacobian terms, `asinh`, TR-BDF2 error rejection (S4/S5).
- Empty-row out-of-bounds reads (S10).
- Genius `gamma_f` cliff at n/Nc = 76 (G2).
- Failed Genius solves now exit 1, and the analyzers ignore truncated sweeps (G3).
- van Dort: Si-side normal field, distance to the interface, regularization, resettable state (G1).
- Negative CV couplings clamped to zero, plus a TIF mesh-quality gate (G4).
- QF emitted on every interface, plus several export fixes (G5).
- Legacy mesh fixes (M5-M7), core state, snapping, locator and transfer fixes (C2-C8), S3 and S7, and
  thin-film layering that now finishes in one pass.
- Three C unit tests that did not link. All 37 now pass.

**Claims verified wrong (not applied):**
- `diff_alloc` in trial stages: corrupts the step state.
- Clamping negative oxidation Jacobians: corrupts valid elements.
- `GEOMDN` caching in `ehed_tri`: stale geometry.
- `Oboundary` h = 0 and the triox Si-only checks: intended behaviour.
- Several M5/M7 and C5/C8 items, documented in commit 0e64017 and in the code comments.

**Applied, then reverted after they failed on CMOS161 (each found by bisection on a replay):**

| Change | Failure | Commit |
|---|---|---|
| C2 core lazy-update bookkeeping | Core calls went from 1 s to 30-115 s; NMOS crawled in the first oxidation | 61445c2 |
| C6 locator search (fixed, not reverted) | Outside points scanned the whole grid | 61445c2 |
| S9 current-iterate ThinOxideCorr in `triox.c` | "initial finite element solve failed" (PMOS screen oxide) | b0c61bc |
| S10.2 Orthomin rewrite | Iterative solver stopped converging | 8b67eb0 |
| S5 damped Newton update | Slower Newton | 8b67eb0 |
| I-B block for boron clusters (`prepare.c`) | Slower RTA | 8b67eb0 |

**Still open:**
- Thin-film barrier test: the `one_layer` and `grown` cases. The one-pass layering fix is in but not
  yet re-tested.
- PMOS short-channel body effect.
- NMOS short channel, not yet redone after the leak fix.
- RIT SubCMOS flow failures (pre-existing).
- The boron diffusivity choice (Fair Dip 0.41 vs 0.76) and fluorine retardation, both untested.

## 5. Running now

`suprem4/experiments/m68_ucb161_post_audit_20261203/run.sh`: CMOS161 from the start on build 8b67eb0.
- NMOS/PMOS at L = 2.0 and 0.4 um.
- P trap 1e14, P act.poly 9e18, screen oxide 72 min, endpoint spacer etch with a 10 nm pre-Ti etch,
  boron kinetics on, van Dort QM.
- Process, then device sweeps at Vbs = 0/1/3. Results go to `*/elec/analyze.log`.

## 6. Commits

| Commit | Content |
|---|---|
| 3b97ae9, 405ac55, ae54e39, 6848df6 | m56-m59: long channel, van Dort QM, poly cap, 1D well/channel checks, P trap |
| 9661033, fa9cff9, 1c8a535 | m60-m61: short channel, LDD spread, S/D profile |
| 30f74b3 | Activation kinetics stall fix |
| faff1a4 | m62 short channel; van Dort S/D skip |
| 0b4f265, 4938f14 | m63/m64: thin-film leak diagnosis and fix |
| 3f6acc9, 8f16c31, 05490a2 | Audit phases 1-2 |
| 0e64017 | Audit phases 3-4 (agents) |
| 61445c2, b0c61bc, 8b67eb0 | Reverts and fixes of audit regressions |
