# process3d: real 3D process simulation (design)

Status: started 2026-12-15. Package: `process3d/` (repo root, numpy + scipy only, the
workbench venv's packages). It runs the **same SUPREM-IV process deck** (`process.in` with
`mask name=… gds=…` cards) on the **full 2D GDS layout** of a device instead of a 1D cut.

| Module | Status | Approach |
|---|---|---|
| 1. Deposit / etch / CMP | done (tests) | layer-stack (dexel) geometry on a graded column grid snapped to GDS mask edges |
| 2. Ion implant | done (tests) | per-column overburden along tilted rays + `sup4gs.imp` Pearson-IV + lateral Gaussian |
| 3. Diffusion / anneal | done, Fermi (tests) | column FVM, TR-BDF2 + Picard, SUPREM-IV Fermi model cards (`modelrc`, deck cards) |
| Oxidation | done (tests) | emulated: linear two-node oxidant film problem + moving-interface dopant frame + linear OED |
| 4. Genius coupling | planned | tensor device mesh, each hex split into two right prisms → existing `PRISM6_FVM` + TIF3D |

## Coordinates and units

µm, cm⁻³. `x` = GDS x, `z` = GDS y, `y` = depth, positive down (SUPREM-IV convention; the
2.5D extruder and the WebGL viewer use the same X / Y-depth / Z-width axes).

## Why a layer stack, not a level-set grid

The roadmap needs 2–8 nm gate oxides next to 0.5 µm LOCOS. A level set resolves films only
down to ~2 grid spacings, so an 8 nm oxide needs ~2 nm voxels everywhere the surface moves:
10⁷–10⁸ nodes per material. The stack represents the wafer as an ordered list of layers from
the substrate up, each a material plus a thickness map `T_k(x, z) ≥ 0` on the column grid
(cells of a graded tensor grid in x and z). Then:

- films of any thickness are exact (interfaces are continuous numbers, not grid lines);
- column lines are placed **on the GDS mask edges** (as `maskgrid` does in 2D), so masked
  etches have exact vertical edges;
- the structure cannot tangle or self-intersect; a layer can only become thinner or thicker;
- oxidation volume expansion is automatic: layer tops are cumulative sums from a fixed
  substrate bottom, so consuming 0.44 t of silicon and adding t of oxide lifts the nitride.

The price: overhangs only as `gas` layers left by epitaxy (below). Undercut of a buried
layer (pad oxide under a nitride edge) is not represented; `etch … all` removes only the
exposed runs of a material and warns when some stays buried.

## Geometry operations (module 1)

The top surface `H(x, z)` is piecewise flat per column. With `d(c, n)` the distance from the
centre of column c to the rectangle of column n:

- **conformal deposit** t: `H'(c) = min_n H(n) − sqrt(t² − d²)` over `d ≤ t` (exact
  Minkowski sum of the solid with a ball, sampled at column centres);
- **isotropic etch** t of material m: gas front `F(c) = max_n H(n) + sqrt(t² − d²)`,
  removal limited to the contiguous top run of m (substeps give geodesic fronts);
- **isotropic etch with `undercut`** (`undercut.py`): arrival times of the etchant from every open face of m,
  carried through m alone with the epitaxy front's relaxation; removed where the time is within t. Exact for
  straight faces, up to 5 % of t long on the diagonals. Space under what is left becomes a `gas` layer;
- **dry (directional) etch** t, optionally through a mask: removes up to t of the top run of m;
- **masked etch** (`etch MAT mask=NAME [invert]`): removes the top run of m in the openings;
- **CMP** at a plane: clips every layer above it.

## Epitaxy (`epitaxy.py`, card `epitaxy`)

One solver for every use: blanket and buried-layer epi, raised or recessed source/drain, SiGe / Si:C
stressors, Si/SiGe stacks, and poly beside crystal in nonselective growth.

```
epitaxy silicon thick=2 phosphorus=1e16 time=20 temp=1050      # blanket, with up-diffusion
epitaxy sige thick=0.03 ge=0.75 boron=2e20 r111=0.4            # selective, faceted, doped
```

- **Seeds:** exposed `silicon`, `sige`, `sic` (tops, side walls, undersides). Dielectrics stay bare unless
  `nonselective`; exposed poly takes poly unless `nopoly`.
- **Front:** T(p) = max over facet planes n of (n·p − max over the terrace of n·s) / R_n. Rates are relative
  to (100): `r110=` (1), `r111=`, `r311=`. Without them the film is conformal. No reactor model: `thick=`
  is what a flat (100) wafer would get, and loading effects are not included. (100) wafers only with facets.
- **Overhangs:** the space under a lower facet is a `gas` layer of the stack. Conformal films then use the
  same front solver, so they coat it; dry etches and CMP open it. Isotropic etches still see the open
  surface only, and oxidation does not work inside gaps.
- **Alloys:** `sige` and `sic` have their own names for etches and display and silicon's physics elsewhere;
  the composition is the `germanium` / `carbon` field (5e22 cm⁻³ × mole fraction). `teos`, `psg` (oxide) and
  `sicn` (nitride) work the same way. Not modelled: Ge interdiffusion, dopant diffusion and segregation in
  SiGe, oxidation of SiGe. Strain: next section.
- **Growth at temperature:** `time=` and `temp=` anneal the wafer in `steps=` parts at the mean thickness of
  each, shorter at the start. Antimony kept (buried layer, 0.2 µm in 10 min at 1100 °C): 72 % with 4 steps,
  74 % with 8.

Tests: `suprem4/tests/test_process3d_epitaxy.py`.

## Mechanical stress (`stress.py`, card `stress`)

Linear elasticity with a history. The stress is six cell fields (`stress_xx` …, Pa, tension positive) that move
with their material through etches, films and remaps; a card solves div(σ + C:∇u) = 0 on the present geometry.

- **Sources:** the misfit of SiGe (Dismukes) and Si:C (Kelires) relative to silicon, and `stress nitride=1e9`
  for films. Each is added once, by the first card after the material appears (`stress_done`).
- **History:** removed material lets go of its load at the next card. In a 25 nm gate with 75 % SiGe source/drain
  the mid-channel stress goes from −0.5 GPa under the dummy gate to −1.2 GPa once it is gone.
- **Solver:** trilinear hexahedra on a tensor grid, mean strain per element plus 0.5 % hourglass stiffness, so
  the stored cell stress is itself in balance (a second card changes nothing); conjugate gradients with a
  vertical-line preconditioner. Limit 250 000 nodes.
- **Boundaries:** mirror planes at the window's sides, clamped bottom, free top.
- **Materials:** cubic Si and Ge (in between linear), the rest isotropic with handbook constants.
- **To Genius:** node columns `stress_xx` … in the TIF3D file, and the crystal axes on the `GLOBAL` card.
- **Not modelled:** plasticity, viscous flow of oxides, thermal mismatch, dislocations (`relax=` scales the misfit).

Tests: `suprem4/tests/test_process3d_stress.py`, `suprem4/tests/test_genius_stress.py`.

## Oxidation emulation (no moving-mesh solve, nothing that can fail to converge)

Code: `process3d/oxidize.py`. Every substep is explicit geometry plus *linear* solves:

1. **Growth and LOCOS: one linear oxidant problem on the column grid.** Each column's
   oxide film carries two oxidant nodes, its top t and its bottom u (normalised by C*).
   Vertical conduction G = B/2x links them; the interface reacts k u (k = B/A from
   SUPREM's `oxide` cards: ambient, orientation, temperature break points); open columns
   hold t = 1, columns under nitride leave t free (no flux through the mask); neighbouring
   films that touch exchange oxidant through half their mean thickness each,
   (B/2)(x̄/2)·side/dist. A flat open region is exactly Deal–Grove; under the nitride the
   oxidant arrives laterally through the pad oxide and the growing beak, so bird's beak
   length, pad-oxide dependence and 3D active-corner rounding come from one equation. No
   node can exceed C* (maximum principle). Over a substep each column advances by the
   exact Deal–Grove step with its own effective A (A_eff = B/rate − 2x) plus the exact
   integral of the thin-oxide term, so flat regions do not depend on the step size.
   *A single film-mean unknown was tried first: it lets a masked column's interface
   oxidant exceed its open neighbour's and leaves an unphysical dip at the mask edge.*
2. **Geometry**: each column consumes 0.44 Δx of its top silicon/poly and gains Δx of oxide;
   everything above (pad oxide, nitride) is lifted by the cumulative interfaces. No nitride
   stiffness factor was needed (the `stiff` argument exists, default 1).
3. **Dopants: the moving-interface frame.** The oxidising semiconductor's profile moves
   rigidly with its top (remap `follow_top`), and during the substep's diffusion solve the
   lattice flows toward the interface by implicit upwind advection at v_Si (substrate bottom:
   bulk inflow; a poly layer keeps the dropped slab in its bottom cell). The top cell
   loses m_eff·v_ox·C_s to the oxide cell above, m_eff = (v_Si + h)/(v_ox + h/m) (SUPREM's
   Seg/Trn), in series with the half cell; the static segregation face of that column is
   switched off for the substep (its transport is inside m_eff). The uptake is then laid
   uniformly over the grown slice (D_ox ≈ 0). Pile-down and snowplow are the same term, all
   implicit and conservative. *Moving the consumed slab's content into the oxide
   explicitly (operator splitting) was tried first: it is a CFL ≈ 4 explicit advection and
   doubles the interface ratio.*
4. **OED**: a linear steady interstitial supersaturation s = C_I/C_I* − 1 in silicon,
   D_I ∇²s − K_r C_V* s = 0, injection θ·vmole·v_Si at the Si/SiO₂ face and recombination
   Ksurf (1 + Krat (v/v_max)^Kpow) (SUPREM's `interst` cards). D is scaled by
   f_I (1 + s) + (1 − f_I)/(1 + s).

**Validation** (`suprem4/tests/test_process3d_diffusion.py`, 2026-12-15):

| check | result |
|---|---|
| flat wet 1000 °C 30 min | exact Deal–Grove, 0.2528 µm (SUPREM-IV 1D 0.2546) |
| flat dry 1000 °C 60 min | 0.0492 µm (SUPREM-IV 1D 0.0482) |
| moving boundary, B pile-down / P snowplow | Grove–Leistiko–Sah exact within 5 % (cell averages), dose to 1e-5 |
| dry B 1e16 pile-down vs mesh/substeps | oxide dose 7.0–7.2e10 for h_if 0.1–2 nm, 8–19 substeps |
| LOCOS, 20 nm pad, 100 nm nitride, wet 1000 °C 60 min | oxide thickness 0.6–1.4 µm within 2–10 % of SUPREM-IV 2D; edge 0.39 vs 0.36 µm (no stress retardation) |
| OED, B 1e13 60 keV, dry 1000 °C 60 min | no OED = SUPREM `fermi` within 1 %; OED vs `two.dim` peak +6 %, tail −7…−13 % |

Open: the SUPREM-IV dry pile-down reference itself moves 45 % with its oxide mesh (2 vs
9 nodes; 3D C_s 2.9e15 vs SUPREM 4.5–5.1e15); SUPREM's wet run with auto regrid on a
flat wafer returns boron 3e21 (2D engine bug, not touched here).

Performance (2026-12-15, measured): OED is solved on its own coarse grid (0.2 um blocks,
geometric depth bins; 87 s -> 1.6 s at 445k cells, profile unchanged within 0.5 %); the
interface uptake cells no longer limit the diffusion step (232 -> 36 steps); the sparse
pattern is assembled once per substep. UCB CMOS161 NMOS window to LOCOS on a coarse lateral
grid (2772 columns, 0.27-0.39 M cells): 19 min, peak 1.06 GB; peak memory scales about
linearly (~1.7 KB per cell during diffusion).

## Volume discretisation for implant and diffusion (modules 2, 3)

Each column gets its own 1D cell list whose boundaries include every layer interface of that
column (graded within each layer). Lateral coupling between neighbouring columns uses the
overlap of their y intervals as face area (two-point flux, conservative, positive weights),
so interfaces are exact everywhere — the gate oxide under the bird's beak keeps its true
thickness and segregation acts at the true interface. Doping is remapped after each
geometry change per column and per layer, anchored at the layer edge that did not move.

## Genius (module 4)

The open Genius tree has no `Hex8_FVM` (commercial `#ifdef`). A tensor device mesh is built
with y-lines at the channel's interfaces; each hex is split into two right-triangle prisms
(triangles in X–Y, extruded along Z). The diagonal coupling of a right triangle is exactly
zero and all others are positive, so the existing `PRISM6_FVM` / TIF3D path is used with no
Genius change.

## Verification plan

Each module is checked against the 2D engine on the same deck: a 3D run on a layout that
is uniform in z must reproduce the SUPREM-IV cut (geometry exactly; implant and diffusion
profiles within the discretisation error), and dose must be conserved to round-off.
