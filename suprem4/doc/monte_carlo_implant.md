# Monte Carlo BCA Ion Implantation

Status 2026-12-25: implemented in SUPREM-IV (`suprem4`) with both **amorphous** (TRIM-style)
and **crystalline silicon** (Crystal-TRIM / UT-MARLOWE-style channeling) models, coupled to
SUPREM's `DAM` / `amorph.thr` / SPER (`diffuse/sper.c`) amorphization framework.

## Deck Syntax

```text
# Crystalline silicon (default for Si regions) with channeling & dynamic damage
implant boron dose=2e13 energy=35 angle=7 rotation=30 montecarlo n.ions=20000

# Force amorphous silicon (TRIM-like, no channeling)
implant arsenic dose=1e14 energy=40 montecarlo amorphous n.ions=20000

# Pre-amorphization (Ge or F) followed by crystalline MC implant
implant germanium dose=5e14 energy=50 montecarlo n.ions=10000
implant bf2 dose=5e14 energy=15 angle=7 rotation=30 montecarlo n.ions=20000
```

### Parameters on `implant`

| Parameter | Default | Description |
|---|---|---|
| `montecarlo` | off | Selects the BCA Monte Carlo model (unambiguous prefix `monte` also accepted). |
| `n.ions` | `20000` | Number of simulated ion histories. |
| `amorphous` | `false` | When `true`, treats silicon as amorphous (no crystal channeling). All non-Si materials (`SiO2`, `Si3N4`, `OxNi`, `Poly`, `PhRs`, `Al`, `Ti`, `TiSi2`, `Mo`, `GaAs`) are always amorphous. |
| `mc.seed` | `1` | Base PRNG seed (`SplitMix64` / `xoshiro256**`). Results are deterministic across OpenMP thread counts. |
| `mc.damage` | `true` | Accumulates local damage dynamically in geometric dose batches so channeling saturates with dose. Set `mc.damage=false` to keep a pristine crystal throughout the implant. |
| `mc.split` | `true` | Unbiased depth-based trajectory splitting (up to $8\times$) for smooth low-concentration tails. |
| `mc.temp` | `300.0` | Silicon wafer temperature (K) for Debye thermal vibrations ($T_D = 543\text{ K}$, $u_1(300\text{ K}) \approx 0.076\,\text{\AA}$). |

Standard `implant` options — `angle` (tilt), `rotation` (twist), `mult.rot`, `plus.n`, `i311.thr`, `damage`, and `dam.factor` — work with `montecarlo`.

## Physics Model

### Nuclear Scattering (`src/implant/mc_phys.c`)
- **ZBL Universal Screened Coulomb Potential** with screening length $a_U = 0.8854\,a_0 / (Z_1^{0.23} + Z_2^{0.23})$.
- Exact 8-point **Gauss–Mehler quadrature** for the center-of-mass scattering angle $\theta_{\text{cm}}(\epsilon, s)$ and Robinson–Torrens reduced time integral $\tau(\epsilon, s)$, cached in a $200 \times 180$ log-log lookup table ($< 0.35\%$ max relative error across $\epsilon \in [10^{-6}, 10^4]$).

### Electronic Stopping (`src/implant/mc_phys.c`)
- **Amorphous targets**: LSS velocity-proportional stopping at low velocities smoothly blended into Brandt–Kitagawa heavy-ion effective charge scaling times ZBL proton stopping, combined by Bragg's rule for compound materials (`SiO2`, `Si3N4`, `OxNi`, `PhRs`, `TiSi2`, `GaAs`).
- **Crystalline silicon**: Crystal-TRIM / Oen–Robinson split into a non-local valence fraction $(1 - x_{\text{loc}}) S_e^{\text{am}}(E) L$ and a local impact-parameter-dependent core fraction $x_{\text{loc}} Q_{\text{OR}}(E, p) \propto \exp(-c_{\text{OR}} p / a_U)$, normalized identically so the random-direction average recovers $S_e^{\text{am}}(E)$ exactly.

### Crystalline Silicon Lattice (`src/implant/mc_crystal.c`)
- Full 8-atom diamond-cubic silicon unit cell ($a_0 = 5.431\,\text{\AA}$, $N_{\text{Si}} = 4.994 \times 10^{22}\text{ cm}^{-3}$), oriented by `sub_ornt` (`orient=100`, `110`, or `111`) matching `oxide/mater.c`.
- 3D Gaussian Debye thermal vibrations at `mc.temp`.
- **Simultaneous weak collisions**: all forward lattice atoms within $\Delta s \le 0.30\,\text{\AA}$ of the closest atom are processed simultaneously with vectorial momentum summation to preserve `<100>`, `<110>`, and `<111>` channel symmetry.
- **Dynamic damage & PAI coupling**: NRT Modified Kinchin–Pease vacancies ($E_d = 15\text{ eV}$ in Si) scaled by room-temperature survival `dam_eff(ion) * dam.factor` populate SUPREM's `DAM` field across geometrically spaced dose batches. Local amorphous probability $f_{\text{am}} = 1 - \exp(-2.5\, C_{\text{DAM}} / C_{\text{amorph}})$ (and $f_{\text{am}} = 1$ for $C_{\text{DAM}} \ge C_{\text{amorph}}$) switches collisions to amorphous random scattering, naturally capturing both self-amorphization and prior Ge/Si/F pre-amorphization implants (and restoration of channeling after SPER regrowth in `diffuse/sper.c`).
- **Molecular `BF2`**: dissociated at surface entry into 1 B ($E \cdot 10.811/48.807$) and 2 F ($E \cdot 18.998/48.807$), with both F atoms contributing to `DAM`.

### 1D/2D Mesh Transport & Dose Conservation (`src/implant/mc_mesh.c`)
- Full 3D trajectories tracked across 1D segments (`mode one.dim`) or 2D triangular meshes (`mode two.dim`).
- Exact 2D ray-surface intersection against `EXPOSED` boundaries for geometric shadowing behind gates, spacers, resist masks, and overhangs, including straight-line vacuum flight and sidewall re-entry.
- Semi-infinite horizontal side pads extending the left/right boundary material stacks (matching `surf.c`), preserving beam crystal angles and exact dose conservation at any tilt.
- **Unbiased control-volume tallying**: stopped ions and damage events are tallied into the exact Voronoi/obtuse control-volume polygon of each triangle (matching `imp_cell.c` and `tri[t]->earea[]`), conserving dose strictly on arbitrary meshes.

## Code Map
- `src/implant/mc_impl.h` — internal structures and interfaces
- `src/implant/mc_phys.c` — PRNG, element/material database, ZBL scattering, electronic stopping, NRT damage, amorphous step
- `src/implant/mc_crystal.c` — diamond-cubic Si lattice, orientation transforms, Debye vibrations, simultaneous collisions
- `src/implant/mc_mesh.c` — 1D/2D mesh snapshot, spatial grid, side pads, vacuum re-entry, control-volume tallying
- `src/implant/mc_implant.c` — OpenMP parallel driver, geometric damage batching, trajectory splitting, `BF2`/PAI handling
- `tests/mc_physics.c` & `tests/run_mc_physics.sh` — standalone C physics unit tests (ASan/UBSan)
- `tests/run_implant_mc.py` — end-to-end SUPREM-IV physics, channeling, PAI/SPER, 2D shadowing, and determinism tests
