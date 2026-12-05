# Process Modeling (SUPREM-IV)

Open TCAD's process wizards generate standard SUPREM-IV cards. This chapter summarizes the physical models and numerical controls behind those cards. For the exhaustive card-by-card parameter table, see the [SUPREM-IV Command Reference](reference/commands.md).

## Deck Syntax and Shell Built-ins

SUPREM-IV decks are plain text files executed line by line:

- Comments begin with `#`. Report annotations for the workbench report builder begin with `#|`.
- Built-in control statements: `source <file>` (include a model file or sub-deck), `set name value` / `unset name`, `define` / `undef`, and `foreach var (v1 v2 ...) ... end`.
- Parameter expressions may use arithmetic inside parentheses, e.g. `time=(10+5)`.

## Mesh and Geometry Core

- **Initial grid:** `line x loc=... spac=... tag=...`, `line y ...`, and `region silicon xlo=... xhi=... ylo=... yhi=...` create the initial 2D tensor grid.
- **Geometry core:** Enabled by default (`SUPREM4_GEOMETRY_CORE=1`). Deposition, etching, planarization, and oxidation update an exact B-rep material polygon model and rebuild/adapt the solver triangulation with **CDT** and **Mmg2d**.
- **Adaptive remeshing:** `regrid` and `remesh` adapt mesh resolution to doping gradients or material interfaces.
- **Mesh point budget (`method max.points=N` / `method max.nodes=N`):** Limits 2D mesh growth during long CMOS flows via material-aware Mmg2d coarsening, guarded by strict dopant-inventory ($\le 10^{-3}$) and silicon-area ($\le 0.1\%$) conservation checks. Setting `max.points=0` disables the cap.
- **Thin-film layering:** Before each non-oxidizing diffusion, thin dielectric layers (such as gate oxide) are refined to at least `SUPREM4_THIN_FILM_LAYERS` (default `4`) element layers to prevent numerical dopant leakage across the gate dielectric.

## Deposition and Etching

- **`deposit <material> thick=... divisions=...`:** Conformal deposition through the geometry core. Supplying `file=<profile.dat>` performs a planarized deposition to a specified top surface contour.
- **`etch <material> all`:** Removes all regions of the given material.
- **`etch <material> dry thick=...` / `isotropic thick=...`:** Directional (anisotropic) or isotropic timed etch.
- **`etch <material> start x=... y=...` / `continue` / `done`:** Polygon etch (inserted automatically by mask-deck rendering).
- **`etch <material> cmp y=...`:** Planar chemical-mechanical polishing down to depth `y`.

## Ion Implantation

- **Analytical models:** `implant <species> dose=... energy=...` supports Gaussian, Pearson-IV (`pearson`), and dual-Pearson (`dual`) distributions using built-in moment tables (`sup4gs.imp`, `sup4gs.dual`), including calibrated SRIM phosphorus-in-nitride tables.
- **Tilt and rotation:** `tilt=... rot=...` models angled implants (such as halo/pocket or LDD implants) with geometric shadowing by masks and poly gates (`sup4gs.tilt`).
- **Implant damage for TED:** `plus.n` sets excess interstitials per implanted ion and `i311.thr` sets the dose threshold above which interstitials are stored in `{311}` defects.

## Diffusion and Temperature Ramps

- **Isothermal steps:** `diffuse time=<min> temp=<C> <ambient>` (`nitrogen`, `dryo2`, `weto2`, `argon`).
- **Continuous temperature ramps (New):** Specify `t.final=<C>` and `t.rate=<C/min>` (or `time=<min>`) plus optional `max.dtemp=<C>` (default `5.0 °C`) on a single `diffuse` card:
  ```text
  diffuse temp=800 t.final=1000 t.rate=10 max.dtemp=5 dryo2
  ```
  SUPREM-IV integrates diffusivity and oxide growth continuously along the linear ramp without manual step-staircase approximation.
- **Low-temperature skip:** Inert anneals below `SUPREM4_MIN_DIFFUSION_TEMP` (default `700 °C`, configurable in **Settings**) are skipped as negligible so low-temperature sinters do not artificially deactivate S/D dopants.

## Thermal Oxidation

- **Growth kinetics:** Deal–Grove with Massoud thin-oxide enhancement for dry and wet $\text{O}_2$.
- **Mechanical models (`method`):**
  - `vertical` — fast 1D-vertical oxide expansion (used for planar gate/re-ox steps).
  - `compress` / `viscous` — 2D mechanical bird's-beak formation for LOCOS isolation. On nitride-masked LOCOS steps, setting `oxide stress.dep=false` improves viscous finite-element convergence while preserving bird's-beak geometry.
  - `erfc` — analytical approximation only; do not use for masked LOCOS (it ignores nitride masks).

## Point Defects, TED, Activation Kinetics, and Interface Trapping

- **Diffusion models:** `method fermi` (equilibrium point defects) and `method two.dim` / `full.cpl` (coupled interstitial/vacancy diffusion with OED).
- **Reversible `{311}` TED:** Configured on `interstitial` (`s311.0`, `s311.E`, `s311.rc`, or first-order `k311.0`, `k311.E`) paired with `implant plus.n=... i311.thr=...`.
- **Boron-interstitial clustering (`BCL`):** Configured on `boron` (`cl.ac`, `cl.fac`, `cl.n`, `cl.mmax`, `cl.sh`, `cl.kex`).
- **Activation kinetics:** `act.tau.0`, `act.tau.E`, and `act.thresh` on `boron`, `phosphorus`, `arsenic`, and `antimony` relax high-concentration active doping toward solid solubility during short RTAs.
- **Polysilicon active limit:** `act.poly` caps electrically active concentration in polysilicon (grain-boundary segregation), accurately reproducing gate-depletion $C$–$V$ curves.
- **Phosphorus interface trapping:** `trap.max` and related Oh & Ward trapping parameters on `phosphorus` capture dose loss at the $\text{Si}/\text{SiO}_2$ interface.

## Calibrated Model Defaults

- **Built-in `modelrc` defaults** include:
  - Conserved intrinsic boron diffusivity (`boron silicon Dix.0=0.347 Dip.0=0.41 Dix.E=3.46 Dip.E=3.46`).
  - Ghezzo–Brown / TSUPREM-4 phosphorus diffusivity in $\text{SiO}_2$ (`phosphorus oxide Dix.0=7.23 Dix.E=4.44`).
- **`calibrated_2026.mod`** (selectable via **Calibrated 2026** in **Set up starting structure**) activates the full UCB CMOS161-validated calibration set (OED, boron segregation, activation kinetics, and poly activation limits).

## Outputs

Use `structure outfile=<name>.str` at each milestone checkpoint. The workbench automatically indexes every saved `.str` file for viewing, checkpoint comparison, measurements, and Genius contact export.
