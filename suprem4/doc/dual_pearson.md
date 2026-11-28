# Dual-Pearson implants

Status 2026-11-27: model and table reader implemented and tested; the
production table (`data/sup4gs.dual`) is still to be built.

## Model

    C(x) = D * [ r * P1(x) + (1 - r) * P2(x) ]

P1 is the main component, P2 the channeling tail of crystalline silicon. Both
are Pearson-IV distributions, and r is the fraction of the dose in P1. Only
crystalline Si has a channeling component. In every other material (oxide,
nitride, poly, resist) both components use the single-Pearson moments of
`sup4gs.imp`, so there the sum is the ordinary profile.

Each component has its own equivalent-depth chain through a layer stack. A
channeled fraction that crosses a screen oxide enters the silicon with its own
moments.

Code:
- `src/implant/imp_dual.c`: table reader and interpolation;
- `imp_setprs.c`: per-component moments;
- `pearson.c`: component loop inside `do_implant` (one mesh rotation).

## Deck

    implant boron dose=1e13 energy=30 dualpearson angle=7

Overrides (all materials, like the single-Pearson override):

    implant boron dose=1e13 energy=30 dualpearson range=0.114 std.dev=0.041 gamma=-0.5 kurtosis=3.5 \
            ch.range=0.20 ch.std.dev=0.08 ch.gamma=0.5 ch.kurtosis=4.0 ratio=0.7

Parameter names are limited to 11 characters by the key file format
(`check.h`), hence `dualpearson` and `ch.*`. `ch.range` is used rather than
`range2` because `range` would then be an ambiguous abbreviation.

## Table file

Lookup order: `$DUALFILE`, then `$SUP4DUALDATA`, then `sup4gs.dual` beside
`sup4gs.imp`.

    # ion mat tilt_deg E_keV dose_cm2  Rp1 dRp1 gamma1 beta1  Rp2 dRp2 gamma2 beta2  ratio  lat1 lat2
    B   Si  7   30  1e13  ...

- **Units:** moments in µm, measured along the beam direction. SUPREM rotates
  the profile by `angle`; a table built from vertical SIMS at tilt θ is
  divided by cos θ. Ions: B, BF2 (moments of the boron), P, As, Sb.
- **Interpolation:**
  - dose: linear in log(dose) within each energy, clamped to the tabulated
    doses (channeling saturates);
  - energy: linear in log(E), with no extrapolation (outside the table is an
    error);
  - tilt: linear, clamped.

## Data plan

- **P1:** SRIM / TRIM moments, from the `tools/srim_tables.py` grid (tilts 0,
  7, 10, 30°, 5000 ions).
- **P2 and r:** fitted to published SIMS / UT dual-Pearson data:
  - Tasch et al., J. Electrochem. Soc. 136, 810 (1989): B, BF2;
  - Park et al., J. Electron. Mater. (1994): As;
  - Parab et al. (1995-96): B, BF2, As at 1-15 keV, 0-10° tilt;
  - Suzuki et al., Solid-State Electron. 42, 1671 (1998): B, BF2, P, As, Sb,
    In at 7°.

  The PDFs go in `~/Open_TCAD/literature/`, which is excluded from git.

## Tests (build/tmp/dual_test)

- ratio 1 is identical to a single Pearson;
- ratio 0.7 equals 0.7 P1 + 0.3 P2 within 4e-7 of the peak, on bare Si and
  through 20 nm oxide;
- dose is conserved exactly;
- table interpolation in tilt, dose and energy, dose and tilt clamping, and
  the out-of-range energy error behave as specified;
- table implants are byte-identical to before.

Also fixed along the way: the moment override left the lateral straggle
uninitialized, which gave NaN profiles. It now comes from the table, or equals
the vertical straggle.
