# Troubleshooting, FAQ, and Known Limitations

## Troubleshooting in the Workbench

### A case failed — where do I see why?
Open **Run results**, select the failed case, and inspect the **Log** pane. For multi-step process runs, click **Inspect process** to see the last completed checkpoint and its step log.

### The run watchdog stopped a simulation early
Open TCAD Workbench automatically guards against runaway mesh growth, solver stalls, and excessive runtime:

- **Point blow-up:** Add `method max.points=20000` to your process deck (or adjust **Mesh point limit** in **Settings**).
- **Timeout on a long 2D CMOS flow:** Full 2D twin-well CMOS runs (such as UCB CMOS 161 PMOS or RIT Sub-CMOS 2014) can take 30 minutes to several hours depending on mesh density and CPU speed. Increase the project's per-case timeout or enable `method max.points=20000`.
- **Retrying:** In **DOE results**, click **Rerun failed or canceled cases** to retry only the failed cases while reusing completed process checkpoints.

### A LOCOS viscous oxidation step fails to converge
In `process.in`, set `oxide stress.dep=false` before a viscous LOCOS step. Stress-dependent viscosity can stall the finite-element flow Newton solver near sharp nitride corners; disabling stress dependence preserves the bird's beak while converging reliably. Avoid `method erfc` for masked LOCOS, as SUPREM-IV's analytical `erfc` model ignores nitride masks.

### Genius reports missing contacts or mesh warnings
- Ensure GDS contact labels (`source`, `drain`, `gate`, `body`) lie inside the device's cut interval on the contact layer in **Devices**.
- Occasional obtuse-angle mesh warnings from contact export are informational; if a Genius sweep fails to converge, inspect the final `.str` structure in the built-in viewer to verify that the gate oxide is intact and that metal contacts touch the intended silicon/poly regions.

### Fonts are too small or too large on HiDPI monitors
Open **Settings**, adjust **UI scale** (e.g., `1.25` or `1.5`), and restart the workbench.

---

## Known Limitations (v0.1)

1. **Silicide in RIT Adv-CMOS 2014:** The Adv-CMOS 2014 deck omits the optional $\text{TiSi}_2$ salicide step; extrinsic series resistance can instead be modeled via per-contact series resistance in Genius (see UCB CMOS 161 for an example with titanium silicide enabled).
2. **$\text{N}_2\text{O}$ gate anneals:** SUPREM-IV has no $\text{N}_2\text{O}$ ambient model; $\text{N}_2\text{O}$ segments are run in $\text{N}_2$ with final $\text{O}_2$ soak calibrated to target $t_{\text{ox}}$.
3. **Oxidizing diffusion thin-film layers:** Automatic `SUPREM4_THIN_FILM_LAYERS` refinement runs before non-oxidizing diffusions. During oxidizing S/D anneals over a thin gate oxide (as in Sub-CMOS 2014 NMOS), keep sufficient vertical oxide resolution across the gate dielectric.
4. **Genius AC small-signal solver:** Upstream Genius's AC solver is unreliable on arbitrary unstructured process meshes; Open TCAD therefore implements gate $C$–$V$ via quasi-static DC sweeps and Gauss's-law oxide charge integration.
5. **Reading `.vtu` into Genius (`IMPORT VTKFile`):** The default no-VTK build of Genius writes standard XML `.vtu` files natively (`vtk_native.h`) for the workbench, C–V extraction, and ParaView, but reading `.vtu` back into Genius requires building with `--with-vtk DIR`.
6. **Raster-digitized RIT reference plots:** Several RIT reference curves (such as PMOS150 p. 76 and AdvCmos pp. 47–48) were digitized from raster slide images and carry pixel-level reading uncertainty (noted in each HTML report).
