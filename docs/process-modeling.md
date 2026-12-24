# Process Modeling (SUPREM-IV)

Open TCAD's process wizards generate standard SUPREM-IV cards. This chapter summarizes the physical models and numerical controls behind those cards. For the exhaustive card-by-card parameter table, see the [SUPREM-IV Command Reference](reference/commands.md); every card also has a `help/` man page (**Card Help** in the editor).

## Deck Syntax and Shell Built-ins

SUPREM-IV decks are plain text files executed line by line:

- Comments begin with `#`. Report annotations begin with `#|` (see [Project Reports](reports.md)).
- Built-in control statements: `source <file>` (include a model file or sub-deck), `set name value` / `unset name`, `define` / `undef`, and `foreach var (v1 v2 ...) ... end`.
- Parameter expressions may use arithmetic inside parentheses, e.g. `time=(10+5)`.
- `{{name=value}}` marks a DOE factor (the Wafer Fab substitutes the value; see [Design of experiments](wafer-fab.md#design-of-experiments)).
- `mask`, `maskgrid` and `etch … mask=` cards make a **mask deck** that the Wafer Fab renders for each device of a GDS layout (see [Mask-Driven Decks](mask-decks.md)).

## Materials

| Material | Deck name | Notes |
|---|---|---|
| Silicon | `silicon` | crystalline substrate or film; `orient=100/110/111` on `initialize` |
| Polysilicon | `poly` | gate electrodes; dopant activation capped by `act.poly` |
| Silicon dioxide | `oxide` | grown (thermal oxidation) or deposited; also models glass substrates |
| Silicon nitride | `nitride` | LOCOS masks, spacers |
| Oxynitride | `oxynitride` | |
| Photoresist | `photoresist` | temporary implant/etch masks; never remeshed into silicon |
| Aluminum | `aluminum` | metallization |
| Titanium, TiSi₂ | `titanium`, `tisi2` | salicide (see [Silicide](#silicide)) |
| Molybdenum | `molybdenum` | sputtered metal gates (new in v0.15) |

## Initial Structure and Mesh

For practical guidance on sizing grids, node budgets, `regrid` vs. `keep.grid`, and how Open TCAD's meshing differs from classic SUPREM-IV.GS, see [Meshing Strategy & Best Practices](meshing.md).

- **Initial grid:** `line x loc=... spac=... tag=...`, `line y ...`, `region <material> xlo=... xhi=... ylo=... yhi=...` and `boundary exposed|backside ...` create the initial 2D tensor grid. Several `region` cards build a stacked starting substrate, such as a silicon film on glass (`decks/rit_siog_tft`). If a deck names no `boundary exposed`, the top line is exposed.
- **Geometry core:** Always on. Deposition, etching, planarization, oxidation and silicidation update an exact boundary model of the material polygons and rebuild or adapt the solver triangulation with **CDT** and **Mmg2d**. One sizing rule covers small and large devices: a domain-wide largest element size from the structure's size, interface spacing owned by the semiconductor side, and an automatic aspect-ratio guard for thin, wide films.
- **Automatic regrid:** Before each diffusion the silicon mesh is refined (never coarsened) where the doping changes faster than the mesh resolves.
- **`regrid` (new):** An explicit, one-time adaptation of the whole mesh: `hmax` (largest element, µm), `decades` (largest dopant change per element, log₁₀), `hmin`, `hgrad`, `scale` (multiplies current sizes) and `coarsen` (growth factor allowed in flat silicon). Typical use: once before the device export, to give Genius a well-conditioned mesh (`regrid` in `decks/rit_siog_tft`), or after shallow implants (`regrid decades=0.5 hmin=0.005` in `decks/ucbcmos161`). `regrid device` instead writes the device copy Genius solves on. It keeps the geometry and adds a structured silicon layer under thin gate dielectrics (`surf.first`, default 1 nm; `surf.depth`, default 25 nm). The Wafer Fab runs it after every process, so a deck needs it only for its own exports ([Device Simulation](device-simulation.md#the-device-mesh)).
- **`remesh silicon|oxide|all`:** Rebuild the mesh of a material through the geometry core.
- **Mesh point budget (`method max.points=N` / `max.nodes=N`):** Caps 2D mesh growth during long CMOS flows with material-aware coarsening, guarded by dopant-inventory ($\le 10^{-3}$) and silicon-area ($\le 0.1\%$) conservation checks. `max.points=0` removes the cap. While photoresist is on the wafer the budget is relaxed, so masked implants do not trigger a remesh of the silicon.
- **`method keep.grid` (new):** Keeps the deck's `line` grid in silicon: no automatic regrid (the point budget still applies). Use it when every column of a device must keep one vertical profile, for example the uniform emitter of a bipolar transistor (`decks/rit_npn1991`), or after the gate oxidation of a MOSFET whose channel doping suffers from repeated rebuilds (`decks/ucbcmos161`). `keep.grid` and `max.points` persist until another `method` card changes them; `method keep.grid=false` switches it off. See [Keep the grid](meshing.md#keep-the-grid-method-keepgrid).
- **Thin-film layering:** Before each non-oxidizing diffusion, thin dielectric layers (such as gate oxide) are refined to at least `SUPREM4_THIN_FILM_LAYERS` (default `4`, **Settings**) element layers, vertex-aligned with the silicon interface, so that dopants cannot leak numerically across the gate dielectric.

## Deposition and Etching

- **`deposit <material> thick=... divisions=... [space=...]`:** Conformal deposition through the geometry core. `divisions` sets the layers through the film. Along the surface the film's grid follows the surface below; `space` only limits the chords on rounded corners. `file=<profile.dat>` deposits up to a given top-surface contour (a planarized resist, as in `decks/rit_advcmos2014/resist_top.dat`). A doped layer takes `<impurity> concentration=...` (doped poly, or an epitaxial silicon layer; thick films in narrow columns are subdivided so the substrate doping does not smear into the new layer).
- **`etch <material> all`:** Removes all regions of the material.
- **`etch <material> dry thick=...`:** Directional (anisotropic) etch straight down from the exposed surface, as used for spacer etch-back.
- **`etch <material> isotropic thick=...` (new):** Isotropic (wet) etch from the exposed surface.
- **`etch <material> left|right p1.x=... p1.y=... p2.x=... p2.y=...`** and **`etch <material> start x=... y=...` / `continue` / `done`:** Line and polygon etches (mask decks generate these automatically).
- **`etch cmp y=...` or `etch <material> cmp [overpolish=...] [selectivity=...]` (new):** Chemical-mechanical planarization: every material above the plane `y`, or above the top of a stop material (lowered by `overpolish / selectivity`; selectivity 0 leaves the stop material untouched), is removed.

## Ion Implantation

- **Distributions:** `implant <species> dose=<cm⁻²> energy=<keV> [gauss | pearson | dualpearson]`. Moment tables `sup4gs.imp` and `sup4gs.dual` (dual Pearson with channeling tails); high-energy B, P and As moments (100–750 keV) and phosphorus in nitride come from SRIM-2013. The species are `boron`, `bf2`, `phosphorus`, `arsenic`, `antimony`, `fluorine` and the other impurities of the command reference. Dual-Pearson implants run for B 10–500 keV, BF₂ 5–80 keV, P 10–750 keV and As 10–300 keV; outside the measured energies the rows are scaled with TRIM and the channeled tail is an estimate (`suprem4/doc/dual_pearson.md`). An implant outside these energies stops the run with `ERROR: implant aborted` (`pearson` stops at the same 10 keV for B, P and As).
- **Dose:** every mesh point takes the average of the implanted profile over its volume, so each layer gets its share of the dose on any mesh. The depth still needs elements thinner than the profile; SUPREM-IV warns when they are not ([meshing guide](meshing.md#when-to-use-explicit-regrid)).
- **Tilt and rotation:** `angle=<deg>` (tilt from vertical) and `rotation=<deg>` (wafer rotation). The dual-Pearson channeling tables are indexed by tilt and rotation, and masks and gate edges shadow tilted implants geometrically. `mult.rot=N` (new) splits the dose evenly over `N` rotations `rotation + k·360°/N` (quad or twin implants), each keeping the channeling of the stated angles.
- **Implant damage and amorphization (new):** Each implant adds its damage (Kinchin–Pease vacancies from SRIM-2013, `data/sup4gs.dam`, times each ion's room-temperature survival; `dam.factor` scales it). Silicon whose damage exceeds `material silicon amorph.thr=` (default 1.15e22 cm⁻³) is amorphous, and dopant in it is inactive. `implant fluorine` adds damage only, as a pre-amorphization implant.
- **Solid-phase epitaxial regrowth (SPER, new):** At the start of every anneal the amorphous layer regrows from the crystal below it at the Olson–Roth velocity ($v = v_0 e^{-E/kT}$, `sper.v0`, `sper.E`; lateral regrowth slowed by `sper.lat`), about 1 nm/s at 600 °C. Regrown silicon keeps its dopant active up to `spe.max` (5e20 cm⁻³ P/As/Sb, 3e20 cm⁻³ B). This activates source/drain implants at temperatures where dopants do not diffuse, as in low-temperature thin-film transistors.
- **Interstitials for TED:** `plus.n` sets the excess interstitials per implanted ion and `i311.thr` the concentration above which they are stored in `{311}` defects.

## Diffusion and Temperature Ramps

- **Isothermal steps:** `diffuse time=<min> temp=<°C> <ambient>` with `nitrogen`, `argon`, `dryo2` or `weto2`; `continue` chains steps of one furnace recipe. When the temperature changes between two chained cards, point defects and trapped interstitials follow it at once, as in a very fast ramp; the excess from an implant or an oxidation is kept.
- **Continuous temperature ramps:** `t.final=<°C>` with `time=<min>` or `t.rate=<°C/min>`, plus optional `max.dtemp=<°C>` (default `5 °C`) on one `diffuse` card:
  ```text
  diffuse time=20 temp=800 t.final=1000 dryo2
  ```
  Diffusivities and oxide growth are integrated along the linear ramp; point defects and trapped interstitials follow their equilibrium during the ramp while the excess from implants is conserved. Spike anneals are short ramps (see the shipped `decks/rit_advcmos100` example).
- **Furnace gas flows (new):** Instead of naming one ambient, give the flows `f.o2=`, `f.h2=`, `f.steam=`, `f.n2=`, `f.ar=` and `f.hcl=` (any consistent unit). The oxidant partial pressure follows from them, including pyrogenic steam ($2\,\text{H}_2 + \text{O}_2 \to 2\,\text{H}_2\text{O}$), and HCl sets the chlorine-enhanced oxidation; `pressure=` is then the total pressure.
- **Solid-source predeposition (new):** `diffuse … boron gas.conc=7.5e19` holds the exposed silicon at a fixed surface concentration during the step, and `diffuse … phosphorus solid.sol` at the dopant's solid solubility: planar boron-nitride and phosphorus sources, or gas-phase predeposition. An oxidizing step after an inert predeposition works as in a real furnace (`decks/rit_npn1991`).
- **Low-temperature skip:** Diffusion is not solved in inert anneals below `SUPREM4_MIN_DIFFUSION_TEMP` (default `700 °C`, **Settings**): the dopants would not move, and the models underflow at sinter temperatures. Time still passes, and solid-phase regrowth and low-temperature activation still run (a 600 °C SPER activation works). Oxidations and predepositions are always solved.
- **Solver:** The coupled diffusion system is solved with UMFPACK (AMD ordering, OpenMP assembly) and log-space concentration transfer between meshes.

## Thermal Oxidation

- **Growth kinetics:** Deal–Grove for dry and wet O₂, with the Massoud thin-oxide enhancement in dry O₂, chlorine enhancement (`f.hcl`), and orientation dependence.
- **Mechanical models (`method`):**
  - `vertical` — fast 1D-vertical oxide expansion (planar gate and re-oxidation steps).
  - `compress` / `viscous` — 2D mechanical flow that forms the LOCOS bird's beak. On nitride-masked LOCOS steps, `oxide stress.dep=false` improves the convergence of the viscous solver while keeping the bird's beak.
  - `erfc` — analytical approximation only; do not use it for masked LOCOS (it ignores nitride masks).
- Polysilicon oxidizes only with `method compress`. With the other models, only silicon grows oxide in a re-oxidation step.

[Diffusion and Oxidation Models](diffusion-oxidation-models.md) compares the models, with their equations and realistic parameter ranges.

## Silicide

Depositing titanium (`deposit titanium thick=0.03`) and annealing (`diffuse time=0.25 temp=650 nitrogen`) forms TiSi₂ wherever titanium touches silicon or poly, with TSUPREM-4's growth law: silicon is consumed and titanium reacts while the anneal lasts. `etch titanium all` then removes the unreacted metal, leaving a self-aligned silicide (salicide) on the source, drain and gate (`decks/ucbcmos161`).

## Point Defects, TED, Activation, and Interface Trapping

- **Diffusion models:** `method fermi` (equilibrium point defects), `method two.dim` / `full.cpl` (coupled interstitial/vacancy diffusion with oxidation-enhanced diffusion) and `method steady` (steady-state point defects, no TED). See [Diffusion and Oxidation Models](diffusion-oxidation-models.md#diffusion-models).
- **Reversible `{311}` TED:** On `interstitial` (`s311.0`, `s311.E`, `s311.rc`, or first-order `k311.0`, `k311.E`), paired with `implant plus.n=... i311.thr=...`. For boron, load the fitted settings in `suprem4/data/models/ted_boron.mod` ([Turning On TED](diffusion-oxidation-models.md#turning-on-ted)).
- **Boron–interstitial clusters (BIC):** On `boron` (`cl.ac`, `cl.fac`, `cl.n`, `cl.mmax`, `cl.sh`, `cl.kex`).
- **Activation kinetics:** `act.tau.0`, `act.tau.E` and `act.thresh` on `boron`, `phosphorus`, `arsenic` and `antimony` relax high-concentration active doping toward solid solubility during short RTAs.
- **Polysilicon active limit:** `act.poly` caps the electrically active concentration in poly (grain-boundary segregation); it reproduces gate depletion in C–V.
- **Interface trapping:** `trap.max` and the Oh–Ward trapping parameters on `phosphorus` capture dose at the Si/SiO₂ interface; `trap.max` on `boron` (new) enables the three-phase boron interface trap model, whose trapped charge can be exported to Genius as a spatially varying interface charge.

## Calibrated Model Defaults

- **Built-in `modelrc` defaults** include the conserved intrinsic boron diffusivity (`boron silicon Dix.0=0.347 Dip.0=0.41 Dix.E=3.46 Dip.E=3.46`), the Ghezzo–Brown / TSUPREM-4 phosphorus diffusivity in SiO₂ (`phosphorus oxide Dix.0=7.23 Dix.E=4.44`), the damage and SPER parameters above, and Fair–Tsai boron segregation.
- **`calibrated_2026.mod`** (selectable as **Calibrated 2026** in **Set up starting structure**) adds the UCB CMOS161-validated set: OED (θ = 0.35), phosphorus pair diffusivities, boron segregation, activation kinetics, and poly activation limits. Several example decks state these cards inline so they read stand-alone.

[Calibration Parameters](calibration-parameters.md) explains each of these cards: what it does, its equation, and the physically realistic range. The model calibration and its validation against literature and measured data are summarized in [Model Validation](validation.md).

## Outputs

- `structure outfile=<name>.str` saves a checkpoint. Saved `.str` files feed the Viewer, measurements, report figures and the Genius export.
- `print.1d`, `plot.1d`, `plot.2d` and `select` print or plot solution values along lines from inside the deck.
