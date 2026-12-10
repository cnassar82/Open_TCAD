# Open TCAD handoff for Claude

Workbench can now inspect process checkpoints, reuse measurements, and run a SUPREM4-to-Genius DOE. The next simulator deliverables are a validated remeshing entry point, real RIT contact-mask checkpoints, and a repeatable electrical acceptance test. Continue the geometry work under the existing [M1 plan](plan_m1_geometry_core.md).

## 1. Give Workbench a validated remeshing entry point

- [ ] Choose the supported backend for refining a saved 2D process structure before Genius export. Compare the existing core, layered remesher, and Gmsh paths against one compact MOS fixture and the saved RIT 0.5 µm NMOS and PMOS first-metal structures. Pick the backend based on the paired mesh and electrical checks.
- [ ] Provide one documented command that takes a source `.str`, an output path, and validated refinement settings. Start with gate oxide interfaces and silicon junctions. Return a machine-readable summary with settings and units, mesh counts and quality, material and boundary checks, dopant transfer checks, and any failure reason.
- [ ] Acceptance. An output passes the relevant mesh checks, a contact map saved from the original structure resolves on it, and Genius completes equilibrium and a low-drain transfer sweep. Include paired before/after oxide thickness, junction depth, and VT using the same contact map, electrical deck settings, and extraction criterion. Agree on tolerances for this handoff and report the measured deltas.

See [geometry core](../core/README.md), [Gmsh remesher](../tools/gmsh_remesh_str.py), [layered remesh smoke test](../tools/run_layered_remesh_smoke.py), [Workbench guide](../../workbench/README.md).

## 2. Capture the actual RIT contact masks

- [ ] For each Sub-CMOS 0.5 µm deck, save the process structure after the last contact-opening `etch done` and before `etch oxide dry thick=1.5`. Retain the existing post-strip and first-metal outputs from the same run.
- [ ] Try a replay from `annealed.str` with the applicable model state and `resist_top.dat` staged. A previous short replay timed out. Record the last command reached and its timing if it stalls again. Compare the resumed flow with a known-good deck run before accepting it as a report source.
- [ ] Acceptance. Both NMOS and PMOS have a readable cross-section containing photoresist with the four intended openings. Return the checkpoint and log paths, deck and runtime identifiers, and the stage names so the report can show simulated resist alongside first metal.

See [RIT NMOS deck](../../decks/rit_subcmos2014/nmos.in), [RIT PMOS deck](../../decks/rit_subcmos2014/pmos.in), [saved reference runs](../../decks/rit_subcmos2014/results/m0_reference_20261122/results.json).

## 3. Make process-to-device regression repeatable

- [ ] Add a documented headless acceptance command with a fast MOS smoke case and a separate full RIT run. Record the starting checkpoint and simulator build, contact mapping outcome, convergence status, curve files, extraction criteria, values, and units in a manifest.
- [ ] Exercise ID–VGS/VT and ID–VDS. Add a breakdown fixture with a bracketed BVDSS crossing and cover a sweep that ends before reaching the criterion. Save the last converged bias and leave BVDSS blank for the latter.
- [ ] Acceptance. The smoke test can run without Tk and produces the expected artifacts and extraction statuses. The RIT run publishes both polarities and uses the agreed M1 criteria when comparing core-on and core-off results. Report any open tolerance failures with their first divergent checkpoint.

See [geometry suite runner](../tools/run_geometry_suite.py), [Workbench electrical extraction](../../workbench/electrical.py), [M1 acceptance criteria](plan_m1_geometry_core.md#4-acceptance-criteria).

## 4. Close the outstanding M1 geometry checks

- [ ] Review the latest cavity, sanitizer, and coarse-grid runs before starting new experiments. Pick up the first unresolved M1 gate. The current speed and robustness note records remaining negative couplings, the attempted final cleanup call, and the outstanding runtime measurement for the 2 nm interface layer.
- [ ] Report reproducible results for the remaining boundary-quality and etch/deposit audits. Use the M1 default-enable decision gate with paired process and electrical results. Record the first failing case and the reproducer for each open gate.

See [M1 speed and robustness results](m1_2_speed_robustness.md#open).

For each completed item, send back the exact command, runtime or build identity, result paths, and one sentence on what passed or remains blocked. Workbench integration can start as soon as the remeshing command and its result format are ready.
