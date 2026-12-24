# Troubleshooting, FAQ, and Known Limitations

## Troubleshooting in Wafer Fab

### Browser says "missing or wrong viewer token" (Wafer Fab / Docker)
Every API call to `tcad-fab` requires the secret token in the URL fragment (`#t=...`). Always open the full `http://localhost:8765/fab.html#t=...` URL printed by `tcad-fab` or Docker (or use the OS Docker launcher script, which opens the tokenized URL automatically). If you restart the container with a new random token, reload using the newly printed URL or set `OPEN_TCAD_VIEWER_TOKEN` to a fixed 16+ character secret.

### A case failed — where do I see why?
In **Wafer Fab**, click the red failed node in the wafer tree to read the end of its run log and open the case folder.

A process that ends within seconds with `suprem4: stopped: this … command was rejected` has a card SUPREM-IV cannot read, and the message quotes it; the line above gives the reason, such as `parameter # does not exist for this command`. Comments must be on lines of their own: a `#` after a card is read as a parameter. A misspelt command name stops the run with `"…" is not a SUPREM-IV command`. Before v0.15 such a card was skipped and the run went on. In an interactive SUPREM-IV session the error is reported and the session waits for the next command.

### The run watchdog stopped a simulation early
The Wafer Fab automatically guards against runaway mesh growth, solver stalls, and excessive runtime:

- **Point blow-up:** Add `method max.points=20000` to your process deck (or adjust **Mesh point limit** in **Settings**).
- **Timeout on a long 2D CMOS flow:** Full 2D twin-well CMOS runs (such as UCB CMOS 161 PMOS or RIT Sub-CMOS 2014) can take 30 minutes to several hours depending on mesh density and CPU speed. Raise the time limit in **Settings… → Run limits** if you set one, or enable `method max.points=20000`.
- **"crawl: median … s per diffusion step":** you have set the slow-step limit in **Settings → Run limits**. It measures wall time, so a busy computer can trip it on a healthy run; raise it or set it to 0 (the default, off).
- **Retrying:** Click **▶ Run wafers** again: finished nodes are reused and only the failed or stopped ones run.

### A LOCOS viscous oxidation step fails to converge
In `process.in`, set `oxide stress.dep=false` before a viscous LOCOS step. Stress-dependent viscosity can stall the finite-element flow Newton solver near sharp nitride corners; disabling stress dependence preserves the bird's beak while converging reliably. Avoid `method erfc` for masked LOCOS, as SUPREM-IV's analytical `erfc` model ignores nitride masks.

### Genius reports missing contacts or mesh warnings
- Ensure GDS contact labels (`source`, `drain`, `gate`, `body`) lie inside the device's cut interval on the contact layer in **Devices**.
- Occasional obtuse-angle mesh warnings from contact export are informational; if a Genius sweep fails to converge, inspect the final `.str` structure in the built-in viewer to verify that the gate oxide is intact and that metal contacts touch the intended silicon/poly regions.

### Text is too small or too large
Use the browser's zoom (Ctrl + / Ctrl −).

---

## Known Limitations (v0.4)

1. **Silicide in RIT Adv-CMOS 2014:** The Adv-CMOS 2014 deck omits the optional $\text{TiSi}_2$ salicide step; extrinsic series resistance can instead be modeled via per-contact series resistance in Genius (see UCB CMOS 161 for an example with titanium silicide enabled).
2. **$\text{N}_2\text{O}$ gate anneals:** SUPREM-IV has no $\text{N}_2\text{O}$ ambient model; $\text{N}_2\text{O}$ segments are run in $\text{N}_2$ with final $\text{O}_2$ soak calibrated to target $t_{\text{ox}}$.
3. **Genius AC small-signal solver:** Upstream Genius's AC solver is unreliable on arbitrary unstructured process meshes; Open TCAD therefore implements gate $C$–$V$ via quasi-static DC sweeps and Gauss's-law oxide charge integration.
4. **Reading `.vtu` into Genius (`IMPORT VTKFile`):** The default no-VTK build of Genius writes standard XML `.vtu` files natively (`vtk_native.h`) for the viewer, C–V extraction, and ParaView, but reading `.vtu` back into Genius requires building with `--with-vtk DIR`.
5. **Polysilicon oxidation:** SUPREM-IV.GS does not oxidize poly by default; in a poly re-oxidation only the silicon grows oxide and the gate keeps its etched length (the RIT Advanced CMOS examples include the re-oxidized lengths as separate devices).
6. **2.5D & 3D run time *(experimental)*:** While 2D devices run in parallel across **Workers** in Wafer Fab, experimental 3D `process3d` and 3D Genius runs are compute- and memory-intensive (minutes to hours) and default to one job at a time (`fab_slots_3d = 1`). Run a subset of devices (**Devices**) for quick iterations.
7. **2.5D threshold and leakage with a bird's beak *(experimental)*:** the joined mesh carves the oxide layer by layer across the width. Where the gate oxide thickens within one layer, thin oxide stays over lightly doped silicon and turns on early. In `ucbcmos161_3d` the 2.5D transistor's threshold is 0.51 V against 0.67 V in 2D. Its strong-inversion current is not affected as much.
8. **Raster-digitized RIT reference plots:** Several RIT reference curves (such as PMOS150 p. 76 and AdvCmos pp. 47–48) were digitized from raster slide images and carry pixel-level reading uncertainty (noted in each HTML report).
9. **UCB CMOS 161 is not fully matched:** at $L = 0.4\,\mu$m both transistors turn on about 30 mV early, the NMOS carries 50 to 90 % too much current at a 1 V gate (within 11 % from 2 V on in the output curves), its threshold falls by 38 mV from 2 to 0.4 µm where the wafers stay flat, and the gate $C$–$V$ rises 0.2 to 0.3 V early and ends 12 % too high. [Model Validation](validation.md) has the numbers.
10. **Off-state leakage:** the device simulation has no defect-assisted junction generation, so simulated off-state currents are orders of magnitude below measured junction leakage (UCB CMOS 161 NMOS: 8e-14 against 1.2e-11 A/µm).
11. **`method keep.grid`:** keeps the starting silicon columns, so a growing oxide over wide columns can stay one element thick and dopant segregation into it depends on the mesh (used by the 1991 NPN from the start and by UCB CMOS161 after the gate oxide). See [Keep the grid](meshing.md#keep-the-grid-method-keepgrid).
12. **Silicon-on-glass depth:** the SiOG example's glass is 10 µm deep; the floating-body and field-induced effects of the dissertation's Ch. 5 need a glass depth of about the channel length.
13. **1991 NPN calibration:** the gain is fitted and the Early voltage is within the measured spread; the base sheet resistance (313 Ω/sq against 225), pinch resistor (6.4 kΩ/sq against 23.4), emitter sheet resistance (5.7 against 7 Ω/sq) and saturation current (about 70× low) are not reproduced. The Fermi diffusion model stands in for point defects, which fail at the emitter drive.
