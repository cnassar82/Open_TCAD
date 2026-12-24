# Settings & Advanced Options

**Settings…** in the Design section of the Wafer Fab's DOE panel sets the SUPREM-IV options and run limits, without shell environment variables. Settings are stored in `$XDG_CONFIG_HOME/open-tcad/settings.json` (typically `~/.config/open-tcad/settings.json`).

## Curated SUPREM-IV Options in Settings

These options map directly to the validated defaults in `suprem4/src/include/suprem_options.h`:

| Setting | Internal Option | Default | Effect |
|---|---|---|---|
| **Mesh point limit** | `SUPREM4_MAX_POINTS` | `25000` | Soft point-count limit used by the geometry core (also settable per deck via `method max.points=N`). |
| **Point budget factor** | `SUPREM4_POINT_BUDGET` | `1.5` | Multiplicative node-growth budget before adaptive coarsening triggers. |
| **Thin-film layers** | `SUPREM4_THIN_FILM_LAYERS` | `4` | Minimum number of triangle layers enforced across thin dielectric films before non-oxidizing diffusions. |
| **Skip inert anneals below (°C)** | `SUPREM4_MIN_DIFFUSION_TEMP` | `700` | Diffusion is not solved in inert anneals (or the part of an inert ramp) below this temperature: the dopants would not move, and the diffusion models, calibrated for 700–1200 °C, underflow there (a 400 °C sinter). Solid-phase regrowth and low-temperature activation still run, so a 600 °C SPER activation works. Oxidations and predepositions are always solved. |
| **Device mesh: thickest gate oxide (µm)** | `SUPREM4_DEVICE_GATE_OXIDE_MAX_UM` | `0.1` | `regrid device`, which makes the mesh Genius solves on, puts its 1 nm silicon rows under every gate (poly or metal) on an oxide up to this thick. Raise it for a gate on a thicker oxide. The process mesh does not use it. |

## Run Limits

**Run limits** in the same dialog sets the watchdog that stops a runaway SUPREM-IV run and marks its wafers failed with the reason (run them again after changing the deck or the limit):

| Limit | Default |
|---|---|
| Stop when a diffusion is solved on more points than | 50 000 |
| Stop when a mesh event makes more points than | 150 000 |
| Stop when the log is silent for (s) | 1800 |
| Stop when diffusion steps take longer than (s, median; 0 = off) | 0 (off) |
| Diffusion steps in that median | 8 |
| Stop a case after (hours, 0 = no limit) | 0 |

The slow-step rule is off by default: wall time per diffusion step depends on how busy the computer is as much as on the run, so a fixed limit stops healthy runs on a loaded machine. Set it only on a dedicated machine, well above the slowest healthy step you have seen. A step that cannot converge is stopped by SUPREM-IV itself ("diffusion retry budget exhausted"). To cap the time a case may take, use the per-case limit.

## Simulators, Folders and Cores

- **SUPREM-IV, Genius and projects folder:** auto-detected from the installed prefix (`PREFIX/bin/suprem4`, `PREFIX/lib/genius/bin/genius.LINUX`, the `--projects` folder of `install.sh`) or the source checkout; the Settings dialog shows which are in use. To test a custom build, set `TCAD_SUPREM4`, `TCAD_GENIUS` and `TCAD_GENIUS_DIR` before starting `tcad-fab`, or the keys `suprem4`, `genius`, `genius_dir` and `projects` in `settings.json`.
- **Genius CPU cores (MPI processes per run, under **Runs in parallel** in the DOE panel):** splits each Genius run over this many processes with `mpirun` (Open MPI); empty means 1. Results are the same as on one core. It pays off on large 3D devices only, because the sparse solves are limited by memory bandwidth: on a 4-core laptop, 2 cores give about 1.2–1.4× on a 500k-unknown 3D device. Device tests that run side by side share the cores, so fewer of them run at once.

## Additional Built-In SUPREM-IV Defaults (Developer Reference)

The following internal defaults are compiled into `suprem4/src/include/suprem_options.h` and normally never need adjustment:

- `SUPREM4_PROCESS_SURFACE=1`, `SUPREM4_DEPOSITION_GEOMETRY=domain`, `SUPREM4_MATERIAL_DOMAINS=oxide`, `SUPREM4_MESH_PATCH_REMOVAL=1`
- `SUPREM4_POLYGON_ETCH=1`, `SUPREM4_POLYGON_DEPOSIT=1`, `SUPREM4_PLANAR_DEPOSIT=1`, `SUPREM4_NATIVE_DEPOSIT=1`, `SUPREM4_NATIVE_MIN_UM=0.002`
- `SUPREM4_FE_OXIDANT_P1=1`, `SUPREM4_FE_BBAR_P1=1`, `SUPREM4_FE_LINEAR_TRACE=1`, `SUPREM4_FE_EARLY_ACCEPT=1`, `SUPREM4_FE_WARM_ITER=12`
- `SUPREM4_CHARGED_FLUX=sg`, `SUPREM4_OXIDE_REL_STEP=0.05`, `SUPREM4_AUTO_REGRID=1`, `SUPREM4_NATIVE_JOIN_CAP=1`

The `suprem4` launcher also sets `OPENBLAS_CORETYPE=Haswell` on processors with AVX2 and FMA (nearly every PC since 2013). OpenBLAS would otherwise choose its code by processor; the last digit then differs, and an adaptive mesh turns that into a slightly different mesh and result. Set the variable yourself to use another variant. On older processors a deck still runs, but its numbers can differ slightly from the shipped reports.

Setting any switch to `0`, `off`, `no`, `false`, or `legacy` reverts that specific subsystem to legacy behavior for regression debugging.
