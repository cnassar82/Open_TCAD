# m52: PMOS Vt implant shape and an analytic Vt / body-effect model (1D, minutes)

Question: with the Oh & Ward trap the PMOS body effect matches but |Vt| is 0.18 V low (m51).  Which profile
property can give both?

`vtmodel.py`: depletion approximation on the mid-gate net-donor profile of a silicide.str,
Vt = Vfb - 2 phiB - q Q(W) / Cox, W from Poisson at psi = 2 phiB + Vsb, gamma as Table 8.  Vfb fitted once on the m51
base (0.80 V).  Check against Genius: base -> trap dVt -0.154 (Genius -0.177); gamma sits 0.12 / 0.11 above Genius in
both cases (constant offset), so the model ranks variants.

## Screen oxide

The 2D deck grows 142 A of screen oxide (900 C 40 min dry + 15 min N2).  UCB's own TSUPREM4 deck (App. C, step 22):
"simulated 130A measured 200A" -- they deposited 60 A.  Same shortfall here.  In 2D the Vt-implant-only profile
(threshold - screen_oxide) equals the 1D dual Pearson through 142 A; dose in Si 1.90e12 (142 A) vs 1.80e12 (200 A).

| variant (analytic; gamma = Genius-equivalent) | Vt (V) | gamma 1 V / 3 V |
|---|---|---|
| base (m51) | -0.544 | 0.51 / 0.43 |
| base + 200 A screen | -0.561 | 0.48 / 0.41 |
| trap (m51) | -0.390 (Genius -0.367) | 0.38 / 0.34 |
| trap + 200 A screen | -0.399 | 0.34 / 0.32 |
| trap + 200 A screen, no channeling tail (single Pearson) | -0.456 | 0.32 / 0.30 |
| measured | -0.55 / -0.57 | 0.40 / 0.34 (Fig. 15), 0.33 / 0.31 (Table 8) |

- The screen oxide is a measured input (adopted as an experiment option, `CMOS161_SCREEN_MAKEUP=0.0058`; run m53)
  but moves Vt by only ~10-17 mV.
- The dual-Pearson channeling tail survives a 250 A oxide in our implant model (1D: dose deeper than 60 nm
  2.2e11 dual vs 0.6e11 single).  Sentaurus Process (UG Y-2006.06 p. 58, Eq. 28-29) has an "effective channeling
  suppression" for cap layers, on in TSUPREM-4 mode: r = 1 / (0.5 C_head/(C_head + C_tail) + (MinRatio/sigma)^-Exponent),
  sigma = sum t_i / Rp_i.  Defaults for MinRatio / Exponent are not in the manual: not implemented.  Even the full
  suppression limit leaves |Vt| ~0.1 V low with gamma in range.
- So the profile alone cannot give both numbers: ~0.1-0.15 V of |Vt| must come from outside the channel doping.
  The NMOS (m43 calibrated: Vt 0.54 vs 0.67, gamma 0.46 / 0.31 vs Fig. 15 0.46 / 0.31) is also |Vt|-low with its
  body effect right.  Both |Vt| low with opposite flat-band directions rules out a fixed oxide charge (it moves both
  the same way); it points at something that raises |Vt| on both, e.g. quantum confinement of the inversion layer
  (not in the classical Genius model; UCB's own C-V fit used a QM C-V simulator).
- The NMOS C-V (m36, act.poly 1.6e19) vs Fig. 10: the measured depletion edge is 0.15-0.2 V more negative and the
  minimum lower (1.21 vs 1.40), inversion later; doping, charge and QM are mixed, so it does not fix Vfb alone.

## Quantum confinement (van Dort), `vandort.py`

Genius QDDM (density gradient, `METHOD Type=QDDM`, `DG.Hole=true`) diverges on this device (m54: cold start and
seeded from the classical equilibrium, both DIVERGED_FUNCTION_DOMAIN); this Genius build has no van Dort option.
Analytic van Dort (Solid-State Electron. 37, 411 (1994); electron-fitted, holes similar or smaller):

| PMOS variant | Es at Vt (V/cm) | dVt_QM (V) | Vt classical -> with QM (analytic; Genius ~0.02 V less negative) |
|---|---|---|---|
| base | 2.45e5 | 0.127 | -0.544 -> -0.671 |
| trap | 1.82e5 | 0.097 | -0.390 -> -0.488 |
| trap + 200 A screen | 1.85e5 | 0.097 | -0.399 -> -0.496 |
| trap + 200 A screen, no channeling tail | 2.09e5 | 0.104 | -0.456 -> -0.560 |

QM is about the size of both devices' |Vt| shortfall (PMOS trap ~0.18, NMOS m43 0.13 V) and raises |Vt| on both,
as needed; the body effect barely changes.  Published trap + measured screen + QM + (some) channeling suppression
by the screen gives Vt -0.47 to -0.54 with gamma 0.32-0.34: the remaining physics is all literature, nothing fitted.
