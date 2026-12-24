# Scope of v0.45

Draft of 24 December 2026.

v0.45 makes v0.4's results more dependable and fixes the bugs that show up in daily use. It has four parts:

1. Rerun the two metal-gate examples on the corrected device mesh.
2. Make three results depend less on the mesh.
3. Finish the packaging: the Mac launcher and the manual PDF.
4. Fix small bugs found while using the software, until it is ready to release.

**The calibration does not change.** No fitted or calibrated value is touched: model files in `suprem4/data/models`, segregation, `nint=`, `contact_res`, electrical widths, the NPN's base concentration. Exception: the silicon-on-glass example (part 1). The CMOS161 and CMOS180 mismatches of v0.4 stay as documented.

## 1. Metal-gate examples

Until 24 December the device mesh had no fine silicon rows under aluminum and molybdenum gates. That is fixed (`4fd9937`), but the reports of two examples are older than the fix.

| Example | What is known | To do |
|---|---|---|
| `rit_pmos150` | Full rerun: current 15–20 % too low (before about 40 %), nothing refitted; the earlier "5 % rms" was wrong. VT 0.12 V too negative. | Rerun, compare the output curves, renew the report |
| `rit_siog_tft` | On the fixed mesh the PFET current is 45 % too high. The trap density fits again at 1e12 cm⁻² eV⁻¹. The current error came from the reduced interface scattering in accumulation layers, which had been set on the coarse mesh. | Full scattering and `nint=2e12` in this example only; rerun, renew the report |
| `rit_advcmos2014` | Its gate edges may have moved slightly. | Compare the device meshes; rerun only if they differ |

**Done when** both reports come from the fixed mesh and the "out of date" notes are gone.

**Exception to "no refits" (24 December):** the silicon-on-glass traps and interface charge are fitted again, on the VD = −0.1 V curve only. The defaults of the mobility model and the other decks stay.

## 2. Results that depend on the mesh

Up to three runs of the same decks on slightly different meshes (24 December) showed how much each result moves. The full table is in `docs/validation.md`, section 9.

| Result | Problem today | Target (proposed) |
|---|---|---|
| Sub-CMOS PMOS threshold | Moves 125 mV at 1 µm and 27 mV at 2 µm | 25 mV or less at both lengths |
| 100 nm CMOS drive current | Moves 6 % (NMOS) and 20 % (PMOS) | 5 % or less |
| 2.5D transistor of `ucbcmos161_3d` | Threshold 0.51 V where the 2D cut gives 0.67 V; leaks 73 pA/µm at 0 V | Halving the mesh spacing across the width moves the threshold by less than 20 mV |

**Sub-CMOS PMOS.** The implanted boron is the same in every run (within 0.2 %), and so is the depth of the silicon surface (within 0.1 nm). After gate oxidation and the poly anneal, the boron left in the channel varies along the gate: 2.15 to 2.22e12 cm⁻² in one run, 2.01 to 2.25e12 in another. This channel is buried, so 1e11 cm⁻² moves the threshold by at least 70 mV. The suspect is the exchange of boron between silicon and oxide on an uneven surface mesh; that is not proven. The first step is a small channel-only deck that shows the effect in about a minute. The target corresponds to a boron dose that repeats within about 1 %.

**100 nm CMOS.** The device mesh keeps some extra points of the process mesh on the gate interface, without the 1 nm silicon row beneath them (`suprem4/core/src/remesh.cpp`). Under a 3 nm dielectric that changes the current. This does not explain why the currents are far below RIT's Atlas curves; that gap stays open.

**2.5D.** Between 0.498 and 0.574 µm across the width the joined mesh had 8 nm of gate oxide where the width cut has about 30. The layers were not the main reason, as this plan first said. At the tip of the bird's beak the gate dips below the old silicon surface, and the carving left the silicon there, a skin of 1 to 4 nm right under the gate oxide. The gate was also never lifted, so the field had half of its oxide. Both are corrected (`workbench/extrude_3d.py`); what the threshold does is being tested. One curve takes about 3 hours on a GitHub runner.

These fixes can also move the calibrated examples. The limit is their spread today: 20 mV and 3 % for CMOS161, 10 mV and 6 % for CMOS180. If a fix moves them further, it waits until we have decided together what to do.

**Decided on 24 December: the device-mesh fix goes in for every example.** It moves the thresholds of the examples that solve the poly gate (`poly_depletion=on`) past that limit, without a refit:

| Transistor | Threshold | Current at 50 mV drain | Current at full drain voltage |
|---|---|---|---|
| CMOS161 NMOS, 0.4 µm | +19 mV | −1.5 % | −5.1 % |
| CMOS161 PMOS, 0.4 µm | 20 mV more negative | −3.2 % | −4.7 % |
| CMOS180 NMOS, `nmos_l03` | +20 mV | −1.1 % | −5.4 % |
| CMOS180 PMOS, `pmos_l03` | 15 mV more negative | −2.3 % | −3.6 % |

**Corrected in the evening of 24 December.** This table first said −36, 40, −32 and 39 mV, the other way round. Those numbers came from a local test that ran Genius without the van Dort correction (`GENIUS_VANDORT=1`, which Wafer Fab sets for `vandort=on`) and compared it with runs that had it. The numbers above are complete Wafer Fab runs; the CMOS180 wafers of both runs are byte-identical, so there the shift is the device mesh alone.

The cause is the poly: it had no fine rows next to the oxide, so its depletion layer was not resolved. The CMOS161 NMOS now misses its measured threshold by about 0.04 V instead of 0.06 V.

**Still open for the 100 nm CMOS:** the currents now repeat between process meshes (within 3 %), but they are not converged into the depth. With a first row of 0.5 instead of 1 nm the NMOS current is 7 to 9 % lower and its threshold 15 mV higher.

## 3. Packaging

- **Mac launcher** (`packaging/macos/run-docker.command`): **done on 24 December for Intel.** GitHub's Intel Mac (macOS 15, Docker Engine in a small Linux machine) starts it, opens the page and runs one CMOS161 capacitor wafer to the finished report without a problem (`.github/workflows/macos.yml`, started by hand, about 27 minutes). GitHub's Apple Silicon Macs cannot run Docker, and Docker Desktop is not available there: the manual says neither is tested.
- **Manual PDF:** built by hand today (`docs/tools/build_manual_pdf.py`) and not kept in git. GitHub should build it with every release and attach it, and the build should fail if a formula or a page is missing.

## 4. Bugs found in use

You use the software and tell me what goes wrong. For each bug I reproduce it first, fix it with a test and a changelog line, and push it to `release/v0.45` as its own commit. This starts after parts 1 to 3.

A bug that would change simulation results, or that turns into a larger rebuild, is not fixed on the side. We decide first whether it belongs in v0.45.

Known at the start:

| # | Bug | Status |
|---|---|---|
| 1 | Example reports: the table of process checks is wider than a narrow window | Fixed on 24 December |
| 2 | `run_rit_locos_strip.py --case pmos_ild_boundary` fails: one region's area grows by 5.4 µm². Not part of the GitHub check | Open, not investigated |
| 3 | `run_thin_film_barrier.py`: its control case fails. Not part of the GitHub check | Open, not investigated |
| 4 | Curves opened from the file list are named by a counter, not by their gate or drain voltage | Fixed on 24 December |
| 5 | All Genius tests of a wafer start at once, whatever Workers says | Fixed on 24 December |
| 6 | Projects and stale runs cannot be deleted in the page | Fixed on 24 December |
| 7 | Reports: some PMOS currents are drawn as magnitudes, others with their sign | Fixed on 24 December |

## Not in v0.45

- Any new fit: the CMOS161 NMOS current at low gate voltage, the CMOS180 thresholds, the NPN base resistances.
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
