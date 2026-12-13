# v0.15 example issues

Complete list after every run finished (2026-12-12 06:04). Tracker for making all seven shipped examples
work; we tackle them one at a time.

**Evidence.**
- **Runs:** full workbench runs in `tmp/v015_runs/<example>/`, shipped decks and default settings.
- **First round** (2026-12-11 18:11 → 2026-12-12 03:12): all seven examples at once on 8 cores, using the scheduling from before the overlap change.
- **Reruns** (03:12 → 06:04): the devices the watchdog had stopped, on an otherwise idle machine, with the new overlap code.
- **Reports:** built from all runs of each example; scorecards compared with the v0.1 reports in `docs/examples/`. "v0.1" = the shipped report.

## Outcome by example

| Example | Devices completed | Report | State |
|---|---|---|---|
| SiOG TFT | 8 / 8 | 0 warnings | **works**; PFET back within 1–8 % of measured |
| PMOS150 | 3 / 3 | 0 warnings | **works**; all six scorecard rows agree |
| Advanced CMOS 2014 | 6 / 6 | 0 warnings | works; NMOS VT high (B3) |
| Sub-CMOS 2014 | 4 / 4 (NMOS on rerun) | 0 warnings | runs; B4 resolved (gate-oxide leak fixed; NMOS reference is the old p-well process); rerun needed |
| UCB CMOS161 | 9 / 9 (`pmos_l04`, `nmos_l04` rerun on the A3 build) | 0 warnings, 32 figures | NMOS regression / mesh noise (B2, C3) |
| NPN 1991 (WIP) | 1 / 1 (after A4 fix) | 0 warnings | runs; calibration limits (B6) |
| 100 nm CMOS | — | — | **not shipped in v0.15** (working deck; A2, A5, B1) |

## A. Runs that fail

| # | Example / device | What happens | Evidence |
|---|---|---|---|
| A1 | NPN `npn`; Sub-CMOS 2014 `nmos`, `nmos_l2`; 100 nm `pmos` | The watchdog's "crawl" rule stopped healthy runs because the machine was loaded (median wall time per diffusion step 130, 97, 90 and 97 s ≥ 90 s; load 8–12 on 8 cores; time steps still growing). On the idle machine the same four processes completed: 98, 69, 77 and 55 min. The rule measures wall time, so it stops good runs on a slow or busy computer. | first-round `batch.json` errors; reruns `tmp/v015_runs/*/20261212-*` |
| A2 | 100 nm `nmos_l1`, `pmos_l1` | SUPREM fails with "diffusion retry budget exhausted" 0.05 s into the poly re-oxidation (`process.in` line 171, `diffuse time=20 temp=800 t.final=1000 dryo2`). This is a real failure. | `case-003/run.log`, `step_failure.str` |
| A3 | UCB CMOS161 `pmos_l04` | The geometry core refuses the 30 nm pad-oxide etch after the nitride strip (`process.in` line 187, `etch oxide isotropic thick=0.03`): "polygon etch changed the area of an unetched material", right after "outer boundary: 1 faces recoded". The pad oxide stays, the rest of the flow runs on a wrong structure and the case fails. Every PMOS row of the UCB scorecard and the PMOS Fig. 11/15/17 plots are empty. The NMOS cut etches the same step fine. **Reproduces in 9 s** from `case-005/locos.str` (load, `etch oxide isotropic thick=0.023`, `etch nitride all`, `etch oxide isotropic thick=0.03`). | `case-005/run.log` line 653 |
| A4 | NPN `npn` | **False failure.** Both Genius tests (Gummel 25 min, IC–VCE 73 min) reached VSTOP and exited 0, but the workbench's log check (`runner.FAILURE`) matches any `DIVERGED_` line. Genius printed "nonlinear solver DIVERGED_MAX_IT, do recovery..." on steps it then recovered. The tests are marked Failed, `simulator_status: Failed` makes the report drop the curves, and the NPN has no report. The pattern came with 8f16c31 (2026-12-02), which also made a failed SOLVE stop Genius with exit 1 and print "SOLVE failed"; those two already catch real failures. | `case-001/electrical/gummel/case-001/run.log` lines 900, 1004 |
| A5 | 100 nm `pmos` | Genius equilibrium does not converge (DDML1, 80 Newton iterations; carrier residuals stay at 1e-3–1e-2), so both tests fail in 66 s. Structure handed off normally (5561 Si nodes). | rerun `case-001/electrical/transfer/case-001/run.log` |
| A6 | any deck | **A rejected command does not stop the run.** SUPREM prints "parameter … does not exist for this command" / "errors detected on command input", skips the card and continues; the workbench marks the run Completed. Found 2026-12-12: an inline `# comment` on an `implant` line dropped a 2e13 p-well implant silently. A typo can remove a process step without any warning in the report. | `tmp/v015_runs_models/subcmos_2d_oldpw` (deleted), `run.log` line 470 |

## B. Devices that run but give wrong results

| # | Example | Problem | Now | Reference | v0.1 |
|---|---|---|---|---|---|
| B1 | 100 nm (WIP) | NMOS does not turn on: 4e-14 A at VG = VD = 1.5 V. The 3 nm gate oxide grows to 5.9 nm in the poly re-oxidation; channel 4.5e18 vs 2.9e18 at 10 nm. | VT 1.35 V | 0.567 V | — |
| B2 | UCB CMOS161 | **Regression since v0.1** (NMOS L = 0.4): S/D sheet resistance, K and γ moved; VT (0.651 V) and swing unchanged. Suspected: v0.15 meshing (align_films moved the first channel row 4.8 → 2.7 nm); not checked. | Rs 32.2 Ω/sq, K 58.7, γ(1 V) 0.52, γ(3 V) 0.39 | 40, 68, 0.37, 0.27 | 39.4, 64.0, 0.47, 0.32 |
| B3 | AdvCMOS 2014 | NMOS VT too high; PMOS and all five film rows agree. Unchanged from v0.1. | 0.99 V | 0.73 V | 1.03 V |
| B4 | Sub-CMOS 2014 | **Resolved 2026-12-12 (no model error).** Two causes. (1) Gate-oxide leak, fixed in the core (below). (2) The NMOS reference belongs to the *old* p-well implant (B 2e13 35 keV, p.54), which RIT replaced with BF₂ 8e12 110 keV; the 2014 recipe gives ~0.5 V by RIT's own hand method, and only the PMOS adjust is sized for ±0.75 V. Old implant → p-well 1.42e17 (SPICE NCH 1.45e17); **confirmed by run** (`tmp/v015_runs_models/subcmos_oldpw`, `fermi`, device mesh): VT_lin 0.721 V vs measured 0.75 V, SS 96 vs 120 mV/dec, K′ 60 vs 43.4 µA/V² (C6). 2014 recipe on the device mesh: 0.470 V. Ruled out: implant tilt (<2 mV), gate doping, fixed charge (`qf=1e10`), D_it (would move the matching PMOS off target), `two.dim` (lowers the NMOS channel boron ~2× at 30 nm). Segregation removes ~0.5e12 from the channel top; switched off entirely (an unphysical upper bound) the 2014 recipe reaches 0.668 V (Genius, `tmp/v015_runs_models/seg_off`). Deck notes updated (*Threshold voltages*). PMOS −0.72 V vs −0.75 target. Earlier: **Cause found 2026-12-12:** the oxidation mesh update applied `grid.oxide` (0.04 µm) as a floor to all oxide, collapsing the 15 nm gate oxide from 7 to 2–3 rows in the post-poly dry O₂, and S/D phosphorus crossed into the channel (surface P 5.8e16 > B 3.5e16: n-type surface). Fixed in the core (thin barrier exempt from the floor): P 9.5e14, surface net −3.5e16. Measured (John Galt, L = 2 µm): VT 0.75, K 43.4 µA/V², SS 120. Rerun pending. Previously: NMOS VT too low; wells 2–5× too heavily doped and the N-well too deep. Unchanged from v0.1. PMOS VT improved (−0.70 vs −0.84 V in v0.1, reference −0.75). | VT 0.30 V; P-well 5.3e16, N-well 6.4e16; xj 3.13 µm | 0.75 V; 1e16, 3e16; 2.5 µm | 0.31 V; 5.2e16, 6.3e16; 3.15 µm |
| B5 | UCB CMOS161 | Long-standing: body effect γ high (PMOS +34–54 % in v0.1; the P Vt implant is mostly electrically absent), N-well Rs 1080 vs 770 Ω/sq, PMOS VT −16 %, off-state leakage 3e-14 vs 1.2e-11 A/µm (the device model has no junction-leakage mechanism). PMOS rows not measured this run (A3). | | | same |
| B6 | NPN | Calibration gives up pinch resistance (8.6k vs 23.4k Ω/sq), emitter Rs (5.6 vs 7 Ω/sq) and IS (~20× low). The Fermi model stands in for point defects; `two.d` fails at the emitter drive. Not re-checked this run (A4). | | | no report |

**Resolved in this run:**
- **SiOG PFET** (was −40 % since 426bef2): output now within +1 … +8 % of measured at VG = −2 … −5 V. Why it recovered is not checked yet; the deck now has `max.points=12000`.
- **PMOS150 S/D junction:** xj 2.04 vs 2.0 µm (v0.1: 2.72 µm).

## C. Model and mesh gaps behind several of these

| # | Gap | Affects |
|---|---|---|
| C1 | Polysilicon is not oxidized: the re-oxidation grows oxide only on silicon. | B1, A2 |
| C2 | `method keep.grid` leaves a growing oxide one element thick over wide silicon columns, so dopant segregation into it depends on the mesh. | B6 |
| C3 | No channel mesh rule: results are sensitive to the first silicon row under the gate and to the lateral channel spacing. **Measured 2026-12-12 (A3 check):** the A3 fix changes the classification of one 2.75 Å face at the right corner of the AdvCMOS 2014 spacer nitride, about 4 µm from the gate. The meshes differ from there on, every later automatic regrid follows, and the L = 0.4 µm `nmos_l040` comes out with 3–7 % more channel doping and its junction edges (5 nm deep) moved by 30–110 nm. Electrical: Ion +13 %, Ioff −32 %, DIBL −24 %, beta +6.5 %, VT +1 %. Gate oxide and silicon surface identical. So the short-channel process result is not mesh-converged; a tiny mesh perturbation moves it by several %. **Root cause measured 2026-12-12 (UCB `nmos_l04`, max.points 5950/6000/6050/9000/12000/18000):** the process result is converged (channel boron ±7 %, junctions ±2 nm, LDD under the spacer ±20 %, silicide 26 nm and contact extents identical), yet Ion spans 2.28–3.54e-4 A/µm and the 9000-point run has 2× the linear-region current. Genius solves on the process mesh unchanged (TIF node count = structure node count; the core's `device_dpsi` device size rule is not called): the first row under the gate is 2–6 nm deep (5950: no surface node), 180–390 obtuse triangles in channel + LDD, worst 135–172°. VT/SS/γ hold to ~40 mV; Ion/K follow the device discretization. Fix: a device mesh at export (anisotropic surface layer under the gate, junction refinement, no obtuse silicon triangles) — option A. **Implemented 2026-12-12:** `regrid device` (core `suprem_core_device_mesh`: keep chains, film layering, structured Si layer under thin gate dielectrics, first row 1 nm × 1.3 to 25 nm), written by the workbench as `study-device-mesh.str` for Genius. Same four UCB `nmos_l04` structures re-solved: K 1.47/1.37/1.40/3.61e-4 → 2.25/2.24/2.23/2.21e-4 (spread 114 % → 2.0 %), linear Id(3.3 V) spread 76 % → 0.7 %; VT spread stays 40 mV (real: channel boron differs). Convergence: first row 0.5 nm, growth 1.2, 40 nm → K +1.3 %, VT +3.8 mV. K is ~55 % higher than on the process mesh, so the mobility calibration (IALM, contact_res) needs a second look. End-to-end workbench run pending. | B2, AdvCMOS/UCB short channels |
| C4 | Oxynitride has no Genius material (it would need mapping to oxide). | B1 if the oxynitride gate is used |
| C5 | SiOG glass is only 10 µm deep; the floating-body and field-induced effects of the dissertation's Ch. 5 need roughly L of glass. | SiOG (beyond the shipped figures) |
| C6 | **Mobility calibration was made on under-resolved meshes.** On the device mesh (C3) K rises 54–55 % (UCB `nmos_l04` 1.4→2.24e-4 A/V²; Sub-CMOS `nmos_l2` K′ 45→69 µA/V² vs measured 43.4). IALM and `contact_res` were fitted against process-mesh currents; refit on device-mesh results, long channel first. | every MOSFET example |

## D. Usability and release

| # | Issue |
|---|---|
| D1 | **Report: one failed device removes whole step figures.** A `@step … device=nmos_l04,pmos_l04` figure becomes a "No finished case" note if either device is missing, so the UCB report lost all 16 step figures for the NMOS side too. It should draw the devices that finished and note the missing one. |
| D2 | **Run time** (first round, seven examples sharing 8 cores, devices one after another): SiOG 6.3 h, UCB 8.0 h, Sub-CMOS 8.6 h, PMOS150 8.8 h, AdvCMOS 2014 8.8 h. On the idle machine one device's process takes 55–146 min. Genius output curves can take over an hour (PMOS150 `pmos_l10`, van Dort QM). **Overlap verified:** in the Sub-CMOS rerun, `nmos_l2`'s process started at 04:21:48 while `nmos`'s tests ran (04:21–04:56); two devices took 172 min instead of 206 min run one after another (−16 %). |
| D3 | `docs/examples.md` still has the placeholder run-time sentence; replace it with the D2 numbers. |
| D4 | Reports to ship: rebuild all seven into `docs/examples/` with the step-by-step sections. `rit_advcmos100.html` and `rit_npn1991.html` are new; `RIT_SiOG.html` becomes `rit_siog_tft.html`. Blocked on A3/D1 (UCB), A4 (NPN) and the 100 nm items. |
| D5 | **SUPREM uses about 1.5 of 8 cores.** UMFPACK does every linear solve (diffusion, `src/math/solblk.c`; oxide flow, `src/finel/FEsolve.c`, `src/oxide/`) and is serial; its dense kernels call the *reference* netlib BLAS (`/usr/lib/x86_64-linux-gnu/blas/libblas.so.3.12.1`, unoptimized, single-threaded). OpenMP covers one loop in all of SUPREM (row sort, `solblk.c:160`); the remaining ~0.5 core is mostly idle threads spinning (default OpenMP wait policy), which takes cores from parallel jobs. To measure after A3, one change at a time, on the timed Sub-CMOS anneal replay (idle: 166 steps, 33 min) with results compared to rounding: (1) OpenBLAS instead of the reference BLAS; (2) `OMP_WAIT_POLICY=passive` for SUPREM jobs (runner environment). |

## Suggested order

1. **A4** NPN false failure. One-line principled fix (drop the `DIVERGED_` patterns; exit code and "SOLVE failed" catch real failures). It unblocks the NPN report without a rerun: re-evaluating the existing results is enough.
2. **A1** watchdog: replace the wall-clock crawl rule with a solver-progress rule (shrinking time steps or retries), checked against the four stopped logs and the healthy reruns.
3. **D1** report: draw the available devices in multi-device step figures.
4. **A3** UCB pad-oxide etch: geometry core, 9 s repro.
5. **B2** UCB NMOS regression: bisect the meshing change.
6. **B3/B4** NMOS VT calibration in AdvCMOS 2014 and Sub-CMOS 2014 (long channel first).
7. 100 nm work-in-progress items **A2, A5, B1** (poly oxidation C1), or ship it clearly marked as WIP.
8. **D3/D4** docs and shipped reports.

## Status

| # | Status |
|---|---|
| A4 | **fixed** 2026-12-12: `runner.FAILURE` no longer matches `DIVERGED_`; test `suprem4/tests/test_run_status.py`. All 59 Genius logs of this release's runs classified correctly (2 real failures still caught). NPN rerun re-evaluated from its logs: both tests Completed; report 0 warnings, 12 figures. Scorecard: gain 88.4 vs 83.3, VA −67.4 vs −72.7, base Rs 239 vs 225, xj 7.5 vs 7.3 µm agree; N-well oxide +18 %, drive oxide −14 %, emitter Rs −20 % close; pinch 8.8k vs 23.4k differs (B6). |
| A1 | **fixed** 2026-12-12 (option A, chosen by the user): crawl rule off by default (`run_guard.DEFAULTS['step_s'] = 0`, label "0 = off"), still available in Settings. Evidence: timed idle replay of the Sub-CMOS `nmos` anneal stretch, worst 8-step median 37 s in the oxidizing ramp (single worst step 65 s; 166 steps, 33 min) vs 90–97 s in the first round; no wall-clock limit separates healthy busy runs (≤130 s) from the motivating incident (~180 s). All 39 SUPREM logs of this round stay far below the remaining limits (largest diffusion 26 080 points, largest mesh event 30 732). Test `test_run_guard.py` (20 steps of 200 s pass with defaults). Docs: settings reference, troubleshooting, CHANGELOG. |
| D1 | **fixed** 2026-12-12: `ProjectReportRenderer.devices()` returns the listed devices that have a finished case; `directive()` adds a "Not drawn: … (no finished case)" note and warning; fails only when none finished. `@step` uses the same path (`deck_report.step_figure`; panels always titled). Single-device directives for a missing device still fail. UCB report rebuilt: 27 figures (was 10; all 16 step figures and the PMOS VT trend back), 17 "Not drawn" notes + 13 single-device warnings for `pmos_l04` (A3). Test `test_project_report.py` (partial project: step + curve drawn, single and all-missing fail); fails without the fix. Docs: workbench directive table intro, CHANGELOG; stale "DOE results → Build project report" messages corrected. |
| A3 | **fixed** 2026-12-12: `outer_boundary_by_geometry` (`suprem4/core/src/capi.cpp`) classed any boundary face with both ends within 5 Å of a side as side wall; a 4.6 Å piece of the etch front was relabelled and snapped, its triangle collapsed, and the repair moved silicon. Now a side face must also run along the side (|dx| ≤ |dy|), a backside face along y = ymax. (A first attempt, mirroring the surface across the sides in the isotropic etch, did not address the cause and was reverted.) Repro (9 s) passes; quick suite passes on the scratch and production builds. A/B with the fixed build: UCB `pmos_l04` completes (VT_lin −0.666 V, SS 87 mV/dec); SiOG `nfet_l4` bit-for-bit identical; AdvCMOS `nmos_l040` and UCB `nmos_l04` shift within mesh noise (Ion +13 % / −16 %, VT ±1 %), recorded under C3. `build/latest` → `native64_20261212_549c978-dirty_2` (previous: `native64_20261211_d8e3f26-dirty`). UCB report from the merged runs: 0 warnings, 32 figures, full 16-row scorecard. |
| B4 | **resolved** 2026-12-12: gate-oxide barrier exemption in the core update (`UpdateOptions::barrier_thick`), and one thin-barrier layering helper (`thin_barrier_layers`, capi.cpp) for every material-aware regeneration — the etch fallback used 2 layers and the old-p-well run's spacer etch (local repair failed at x = 9.1) left the gate oxide 3 rows thick (replay from `ldd.str`: 3 → 7 rows; build `native64_20261212_549c978-dirty_4`); NMOS reference is the old p-well process (see B4); confirmed: 0.721 V vs 0.75 V measured. |
| C3 | **implemented** 2026-12-12: `regrid device` / `study-device-mesh.str`; spread of K across meshes 114 % → 2 %; converged (0.5 nm first row: K +1.3 %). Build `native64_20261212_549c978-dirty_5` (not yet `build/latest`). End-to-end workbench run stopped before its tests; to redo. |
| A2, A5, B1, C1, C4 | **deferred** 2026-12-12 (user): the 100 nm flow is taken out of `decks/examples.json` for v0.15 and stays in the repository as a working deck; fix later (poly oxidation, C1). |
| D5 | **skipped** for v0.15 (user). |
| A6 | **fixed** 2026-12-12: `src/shell/do_action.c` — with input not a terminal, a card `check()` rejects or an unknown command (shell exit 127) stops SUPREM with exit 1 and `suprem4: stopped: …` quoting the card; output flushed so the reason sits just above. Interactive sessions unchanged. Test `suprem4/tests/run_input_errors.py` (quick suite; fails on the old build). No process log of this round's runs (59, all examples) had a rejected card. |
| (others) | open |
