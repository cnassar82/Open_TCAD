# Scope of v0.45

Draft of 24 December 2026.

v0.45 makes v0.4's results more dependable and fixes the bugs that show up in daily use. It has four parts:

1. Rerun the two metal-gate examples on the corrected device mesh.
2. Make three results depend less on the mesh.
3. Finish the packaging: the Mac launcher and the manual PDF.
4. Fix small bugs found while using the software, until it is ready to release.

**The calibration does not change.** No fitted or calibrated value is touched: model files in `suprem4/data/models`, segregation, `nint=`, `contact_res`, electrical widths, the silicon-on-glass trap density, the NPN's base concentration. The CMOS161 and CMOS180 mismatches of v0.4 stay as documented.

## 1. Metal-gate examples

Until 24 December the device mesh had no fine silicon rows under aluminum and molybdenum gates. That is fixed (`4fd9937`), but the reports of two examples are older than the fix.

| Example | What is known | To do |
|---|---|---|
| `rit_pmos150` | Transfer curve at −0.1 V drain: error against RIT's measurement 31 % → 5 % rms, nothing refitted. VT still 0.09 V too negative. | Rerun, compare the output curves, renew the report |
| `rit_siog_tft` | Not rerun. Its trap density (1e12 cm⁻² eV⁻¹) was fitted on the coarse mesh. | Rerun, compare with the measured PFET, renew the report |
| `rit_advcmos2014` | Its gate edges may have moved slightly. | Compare the device meshes; rerun only if they differ |

**Done when** both reports come from the fixed mesh and the "out of date" notes are gone.

The trap density stays at 1e12 even if the silicon-on-glass curves then fit worse. The report will say how far off they are and that the fit belongs to the old mesh.

## 2. Results that depend on the mesh

Up to three runs of the same decks on slightly different meshes (24 December) showed how much each result moves. The full table is in `docs/validation.md`, section 9.

| Result | Problem today | Target (proposed) |
|---|---|---|
| Sub-CMOS PMOS threshold | Moves 125 mV at 1 µm and 27 mV at 2 µm | 25 mV or less at both lengths |
| 100 nm CMOS drive current | Moves 6 % (NMOS) and 20 % (PMOS) | 5 % or less |
| 2.5D transistor of `ucbcmos161_3d` | Threshold 0.51 V where the 2D cut gives 0.67 V; leaks 73 pA/µm at 0 V | Halving the mesh spacing across the width moves the threshold by less than 20 mV |

**Sub-CMOS PMOS.** The implanted boron is the same in every run (within 0.2 %), and so is the depth of the silicon surface (within 0.1 nm). After gate oxidation and the poly anneal, the boron left in the channel varies along the gate: 2.15 to 2.22e12 cm⁻² in one run, 2.01 to 2.25e12 in another. This channel is buried, so 1e11 cm⁻² moves the threshold by at least 70 mV. The suspect is the exchange of boron between silicon and oxide on an uneven surface mesh; that is not proven. The first step is a small channel-only deck that shows the effect in about a minute. The target corresponds to a boron dose that repeats within about 1 %.

**100 nm CMOS.** The device mesh keeps some extra points of the process mesh on the gate interface, without the 1 nm silicon row beneath them (`suprem4/core/src/remesh.cpp`). Under a 3 nm dielectric that changes the current. This does not explain why the currents are far below RIT's Atlas curves; that gap stays open.

**2.5D.** One mesh layer reaches from 0.498 to 0.574 µm across the width. It keeps 8 nm of gate oxide over silicon that already has the light doping of the bird's beak, and that strip turns on early. The layers are placed in `z_planes` (`workbench/fab_25d.py`), which follows the silicon surface; it should also follow the oxide thickness. One curve takes about 3 hours on a GitHub runner.

These fixes can also move the calibrated examples. The limit is their spread today: 20 mV and 3 % for CMOS161, 10 mV and 6 % for CMOS180. If a fix moves them further, it waits until we have decided together what to do.

## 3. Packaging

- **Mac launcher** (`packaging/macos/run-docker.command`): never run on a Mac. It needs one test each on Intel and Apple Silicon, where the image runs emulated: start, open the page, run one example. There is no Mac at hand, so the test has to run on GitHub's Mac machines. If those cannot run Docker, the launcher ships marked as untested.
- **Manual PDF:** built by hand today (`docs/tools/build_manual_pdf.py`) and not kept in git. GitHub should build it with every release and attach it, and the build should fail if a formula or a page is missing.

## 4. Bugs found in use

You use the software and tell me what goes wrong. For each bug I reproduce it first, fix it with a test and a changelog line, and push it to `release/v0.45` as its own commit. This starts after parts 1 to 3.

A bug that would change simulation results, or that turns into a larger rebuild, is not fixed on the side. We decide first whether it belongs in v0.45.

Known at the start:

| # | Bug | Status |
|---|---|---|
| 1 | Example reports: the table of process checks is wider than a narrow window | Open |
| 2 | `run_rit_locos_strip.py --case pmos_ild_boundary` fails: one region's area grows by 5.4 µm². Not part of the GitHub check | Open, not investigated |
| 3 | `run_thin_film_barrier.py`: its control case fails. Not part of the GitHub check | Open, not investigated |

## Not in v0.45

- Any new fit: the CMOS161 NMOS current at low gate voltage, the CMOS180 thresholds, the NPN base resistances, the silicon-on-glass traps.
- The low currents of the 100 nm CMOS and of the 5 nm FinFET example.
- New examples and new physics models.

## Order

1. Part 1, because two shipped reports are out of date.
2. Part 2: Sub-CMOS PMOS, then 100 nm CMOS, then 2.5D.
3. Part 3, whenever part 2 is waiting for long runs.
4. Part 4: you use the software, and we fix what you find.

Long runs go to GitHub, not to your computer.

## Ready to release when

- parts 1 to 3 are done, or moved to a later version by your decision;
- no bug you want fixed is open;
- all 13 examples have run through the Wafer Fab page on the final version, and their reports, the manual and the website show those numbers;
- GitHub's check is green, including Windows;
- you say so.

## Left over from v0.4

- There is no GitHub Release for v0.4. The tag `v0.4.0` exists, but points to a commit of 21 December. Either move it or tag the final state as `v0.4.1`.
- The CMOS161 report comes from the first run, in the night of 23 to 24 December, before the last SUPREM-IV fixes. The final run of v0.45 replaces it.
