# Settings & Advanced Options

Users configure simulator behavior inside **Open TCAD Workbench → Settings** without setting shell environment variables. Settings are stored in `$XDG_CONFIG_HOME/open-tcad/settings.json` (typically `~/.config/open-tcad/settings.json`).

## Curated SUPREM-IV Options in Settings

These options map directly to the validated defaults in `suprem4/src/include/suprem_options.h`:

| Setting in Workbench | Internal Option | Default | Effect |
|---|---|---|---|
| **Mesh point limit** | `SUPREM4_MAX_POINTS` | `25000` | Soft point-count limit used by the geometry core (also settable per deck via `method max.points=N`). |
| **Point budget factor** | `SUPREM4_POINT_BUDGET` | `1.5` | Multiplicative node-growth budget before adaptive coarsening triggers. |
| **Thin-film layers** | `SUPREM4_THIN_FILM_LAYERS` | `4` | Minimum number of triangle layers enforced across thin dielectric films before non-oxidizing diffusions. |
| **Skip inert anneals below (°C)** | `SUPREM4_MIN_DIFFUSION_TEMP` | `700` | Diffusion is not solved in inert anneals (or the part of an inert ramp) below this temperature: the dopants would not move, and the diffusion models, calibrated for 700–1200 °C, underflow there (a 400 °C sinter). Solid-phase regrowth and low-temperature activation still run, so a 600 °C SPER activation works. Oxidations and predepositions are always solved. |

## Run Limits

The **Run limits** tab sets the watchdog that stops a runaway SUPREM-IV case and marks it failed with the reason (rerun it from **DOE results → Rerun failed or canceled cases** after changing the deck or the limit):

| Limit | Default |
|---|---|
| Stop when a diffusion is solved on more points than | 50 000 |
| Stop when a mesh event makes more points than | 150 000 |
| Stop when the log is silent for (s) | 1800 |
| Stop when diffusion steps take longer than (s, median; 0 = off) | 0 (off) |
| Diffusion steps in that median | 8 |
| Stop a case after (hours, 0 = no limit) | 0 |

The slow-step rule is off by default: wall time per diffusion step depends on how busy the computer is as much as on the run, so a fixed limit stops healthy runs on a loaded machine. Set it only on a dedicated machine, well above the slowest healthy step you have seen. A step that cannot converge is stopped by SUPREM-IV itself ("diffusion retry budget exhausted"). To cap the time a case may take, use the per-case limit.

## Workbench Paths & Display

- **SUPREM-IV launcher / Genius executable / Genius data folder / Projects folder / Run folder override:** Auto-detected from the installed prefix (`PREFIX/bin/suprem4`, `PREFIX/lib/genius/bin/genius.LINUX`) or source checkout; override only when testing a custom build.
- **Genius CPU cores (MPI processes per run):** splits each Genius run over this many processes with `mpirun` (Open MPI); empty means 1. Results are the same as on one core. It pays off on large 3D devices only, because the sparse solves are limited by memory bandwidth: on a 4-core laptop, 2 cores give about 1.2–1.4× on a 500k-unknown 3D device. Device tests that run side by side share the cores, so fewer of them run at once.
- **UI scale:** Overrides automatic Xft DPI scaling (`1.0` = 96 DPI).

## Additional Built-In SUPREM-IV Defaults (Developer Reference)

The following internal defaults are compiled into `suprem4/src/include/suprem_options.h` and normally never need adjustment:

- `SUPREM4_PROCESS_SURFACE=1`, `SUPREM4_DEPOSITION_GEOMETRY=domain`, `SUPREM4_MATERIAL_DOMAINS=oxide`, `SUPREM4_MESH_PATCH_REMOVAL=1`
- `SUPREM4_POLYGON_ETCH=1`, `SUPREM4_POLYGON_DEPOSIT=1`, `SUPREM4_PLANAR_DEPOSIT=1`, `SUPREM4_NATIVE_DEPOSIT=1`, `SUPREM4_NATIVE_MIN_UM=0.002`
- `SUPREM4_FE_OXIDANT_P1=1`, `SUPREM4_FE_BBAR_P1=1`, `SUPREM4_FE_LINEAR_TRACE=1`, `SUPREM4_FE_EARLY_ACCEPT=1`, `SUPREM4_FE_WARM_ITER=12`
- `SUPREM4_CHARGED_FLUX=sg`, `SUPREM4_OXIDE_REL_STEP=0.05`, `SUPREM4_AUTO_REGRID=1`, `SUPREM4_NATIVE_JOIN_CAP=1`

Setting any switch to `0`, `off`, `no`, `false`, or `legacy` reverts that specific subsystem to legacy behavior for regression debugging.
