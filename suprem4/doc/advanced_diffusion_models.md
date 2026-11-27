# Advanced dopant / defect diffusion: what we need for 25 nm, and a design

Status: design notes, 2026-11-27.  Nothing implemented yet.  Written for the
roadmap step after M1 (2D Si CMOS to 25 nm).

## 1. What SUPREM-IV.GS has today

- Dopant diffusion: constant, Fermi (charge-state weighted diffusivity,
  D = D0 + D- n/ni + D= (n/ni)^2 + D+ p/ni ...), and the pair models
  `two.dim` / `full.cpl` (dopant diffuses as dopant-interstitial and
  dopant-vacancy pairs coupled to the I and V equations).
- Point defects I and V with charge-state weighted equilibria, bulk I-V
  recombination, one interstitial trap level (`Trap.c`).
- Surface boundary conditions for I/V at an oxidizing interface: injection
  proportional to the interface velocity, recombination velocity enhanced by
  oxidation (the classic Hu-type boundary condition).
- Electrostatics: local charge neutrality (Fermi level from the net doping);
  segregation / transport at material interfaces.

## 2. What is missing for sub-100 nm junctions

At 25 nm the junction is set by **transient enhanced diffusion (TED)** after
implants: the implant damage releases a large interstitial excess, which is
stored in extended defects and released over seconds to minutes, while boron
is immobilized in clusters.  The required pieces, in the order they matter:

1. **Implant damage as an initial condition ("+n" model).**  After an implant,
   the net interstitial excess is ~n x the implanted dose (n ~ 1 for light
   ions, larger for heavy / amorphizing), located near the projected range;
   vacancies near the surface.  Initial I and V profiles come from the implant
   (analytic "+1", or Monte Carlo damage profiles: Frenkel pairs recombine,
   the excess is what remains).
2. **{311} interstitial clusters.**  Interstitials condense into rod-like
   {311} defects (a population of clusters, carried as two moments: the
   number of clusters D311 and the number of trapped interstitials C311).
   Growth by capture of I (and I2), dissolution by emission at a rate that
   depends on cluster size (small clusters dissolve fast), a decay term.
   This sets the TED time constant (Rafferty / Eaglesham model).
3. **Small interstitial clusters and di-interstitials (I2, "smic").**  The
   nucleation stage before {311}s: I + I <-> I2, I2 + I <-> small clusters,
   which then feed the {311} population.
4. **Boron-interstitial clusters (BICs).**  B and I form a network of
   clusters (BI2, B2I, B3I2, B4I, ...): boron above ~1e19 is immobilized and
   electrically inactive during TED, and re-released later.  This explains
   the immobile peak and the "kink" of boron profiles after low-temperature
   anneals (Pelaz et al.).
5. **Dislocation loops.**  At high doses {311}s unfault into loops, which are
   stable sinks at end of range; a loop population with a size distribution
   (number and density moments, emission rate from the loop's line energy)
   and capture / emission of I and V.
6. **Carbon co-implant.**  C traps interstitials (C + I <-> CI, Frank-Turnbull
   with V) and suppresses TED; used in modern flows.
7. **Stress-dependent point defects.**  Equilibrium concentration scaled by
   exp(-p V_a / kT) with p the hydrostatic pressure and V_a the defect's
   activation volume.  This couples to the LOCOS / STI stress SUPREM already
   computes.
8. **Dopant-defect reaction model ("react").**  Instead of assuming pairs
   in local equilibrium with substitutional dopant (two.dim / full.cpl), the
   pair concentration is its own solution variable with a forward reaction
   k_f [A_s][I] and a reverse k_f [AI]/B (binding B): needed when the pair
   formation is slower than the time step (spike / flash anneals).
9. **Electrostatics.**  Full Poisson in place of charge neutrality where
   junctions are abrupt at the Debye-length scale (it changes the
   field-enhanced flux in the last few nm).

## 3. Design idea: reactions as data

The cluster models (BICs especially) are many small ODEs of the same shape.
Writing each as code does not scale.  The design that does:

- A **species table**: name, mobile or not, charge state, diffusivity (an
  Arrhenius expression, optionally Fermi-weighted), which materials.
- A **reaction table**: each reaction is a line
  `reactants -> products, k_forward, k_reverse`, with
  - forward rates diffusion-limited by default:
    k_f = 4 pi a (D_A + D_B) (capture radius a ~ lattice spacing),
  - reverse rates from a binding / dissociation energy:
    k_r = k_f * C_s * exp(-E_b / kT) style detailed balance,
  - stoichiometric coefficients, so a cluster A2B entering an equation counts
    twice.
- The solver assembles, for every species, ddt(C) - div(D grad C) + sum of
  reaction terms; the Jacobian of each reaction term follows mechanically
  from its rate law.  Boundary conditions likewise from a small table
  (surface recombination velocity, segregation, injection ~ interface
  velocity).
- Model choice per anneal becomes a choice of tables (e.g. "BIC" adds eight
  reactions and seven immobile species), and calibration changes numbers in
  the tables, not code.

Cluster populations with a size distribution ({311}, loops) do not fit a
fixed list of species; they are carried as **moments** (number of clusters,
number of trapped atoms, optionally a width), with closure assumptions for
the size-dependent emission rate.  These are a small set of hand-written
terms on top of the table machinery.

## 4. How it would fit SUPREM here

- SUPREM's FE/box diffusion solver already handles coupled species with
  Newton; `diffuse/defect.c`, `Interst.c`, `Vacancy.c`, `Trap.c` are
  hand-coded per species.  A generic "table species" type with an assembled
  reaction term (value + Jacobian) would sit next to them, using the same
  block-matrix assembly.
- The geometry core matters here: TED needs fine meshes near the surface and
  junctions (nm spacing), conserved inventories under mesh changes (M1.4 /
  M1.5: done), and the dose-error refinement indicator (M1.5, off by
  default) becomes useful once profiles are this steep.
- Validation data: the classic TED / BIC experiments (boron marker layers,
  low-energy B implants with RTA, Si self-implant + anneal for {311}
  dissolution time constants) are the calibration set; for the RIT flows the
  junction depths and sheet resistances in the PDFs.

## 4b. Details worth keeping

- **Capture rates.**  Bulk reactions between mobile species: Smoluchowski,
  k = 4 pi a (D_1 + D_2) exp(-E_barrier / kT), a = lattice spacing (~2.35 A),
  E_barrier = 0 for diffusion-limited reactions.  At a surface (point defect
  meeting an interface): k_s = pi a D rho_kink exp(-E / kT), with rho_kink the
  fraction of interface sites that absorb (kink sites).
- **Reverse rates** from detailed balance: at equilibrium the forward and
  reverse terms cancel, so k_r = k_f * C*_A C*_B / C*_AB (or with a binding
  energy, k_r = k_f / B with B ~ exp(E_b / kT) / N_Si).  Writing reactions in
  the form k_f (C_A C_B - C*_A C*_B C_AB / C*_AB) keeps equilibrium exact
  numerically.
- **Point-defect equilibria with charge states.**
  C* = C*_0 (w_0 + w_- (n/ni) + w_= (n/ni)^2 + w_+ (p/ni) + w_++ (p/ni)^2) /
  (w_0 + w_- + w_= + w_+ + w_++), times the pressure factor
  exp(-+ p V_a / kT) (sign: interstitials vs. vacancies); the diffusing
  quantity is C / C* ("scaled" concentration), flux D C* grad(C / C*).
- **Moving oxidizing interface.**  Injection = theta x (Si lattice density) x
  |v_interface|; recombination k_s (C - C*), with k_s enhanced by
  (1 + K_rat |v| / v_ref); optionally vacancy trapping at the interface.
- **{311} two-moment closure.**  D311 = number of clusters, C311 = trapped
  interstitials, mean size C311 / D311.  Growth ~ k_f D311 x (cluster
  perimeter factor) x (C_I - C_I,bound); dissolution as a decay rate times
  C311; nucleation from di-interstitials / small clusters with a
  supersaturation factor log(C_I2 / C*_I2).
- **Dislocation loops** as a log-normal size distribution described by
  number and density moments; capture / emission of I and V integrated over
  the distribution with a size-dependent emission term exp(mu b Omega /
  (4 pi (1 - nu) kT r) ln(8 r / b)) (line energy); {311}s unfault into loops
  above a size.
- **Implant damage initialization.**  Smooth the Monte-Carlo vacancy /
  interstitial damage (Frenkel pairs) and the "+1" (excess, ~ the implanted
  ions) profiles onto the mesh; add the damage to both I and V (they
  recombine within the first time steps), the excess to I; then split each
  dopant into substitutional and dopant-defect pairs in local equilibrium
  with the binding constants, subtract the paired defects from I / V, and
  clamp I, V >= their equilibrium.
- **Time integration.**  TR-BDF2 with a Milne-type local truncation error
  estimate (SUPREM-IV already uses this composite scheme); stiff cluster
  networks need the step-growth factor damped (logarithmic above 1, cap ~2x)
  so a step does not jump past fast transients.

## 5. Suggested order

1. Implant damage "+n" initial condition for I (and V) - smallest piece, big
   effect on any post-implant anneal.
2. {311} two-moment model, coupled to I.  Check: Si self-implant
   (40 keV, 5e13) {311} dissolution vs. temperature.
3. Reaction-table machinery, then BICs as its first user.  Check: boron
   marker-layer TED.
4. Carbon trapping (via the table).
5. Stress-dependent equilibria; loops; full Poisson as needed.

## References (literature)

- S. M. Hu, point-defect boundary conditions at oxidizing interfaces.
- P. A. Stolk et al., J. Appl. Phys. 81, 6031 (1997): TED physics.
- C. S. Rafferty et al., {311} defect model and TED.
- L. Pelaz et al., boron-interstitial clusters.
- M. D. Giles, "+1" implant damage model.
- P. M. Fahey, P. B. Griffin, J. D. Plummer, Rev. Mod. Phys. 61, 289 (1989):
  point defects and dopant diffusion in silicon.
