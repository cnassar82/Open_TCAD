# UCB CMOS161 calibration benchmark (2026-11-30)

> The deck was recalibrated on 2026-12-23 with OED and TED on: see `docs/validation.md`, section 7, for
> the state and the open points, and `docs/calibration-parameters.md` for the values. The model set and
> the results below are the earlier ones.

The UC Berkeley 0.35 um baseline run CMOS161 (A. Horvath, S. Parsa, H.-Y. Wong, *0.35 um CMOS
process on six-inch wafers, Baseline Report IV*, UCB/ERL M05/15, 2005;
`process_flows/UCB/baselinerptIV.pdf`) is the only data set we have with both measurements and an
industry simulation of the same wafers: SRP profiles, a 100 x 100 um gate C-V, Id-Vg / Id-Vd and the
Table 8 parameters, plus UCB's own TSUPREM4 deck (Appendix C) and MEDICI decks (Appendix D) with
their results.  It checks our flow (SUPREM-IV + geometry core + Genius) against both.

## What was built

| Item | Where |
|---|---|
| Reference data: every vector chart of the report extracted exactly (Figs. 6-12, 15-18) | `decks/ucbcmos161/reference/cmos161_figures.json`, extractor `decks/ucbcmos161/tools/` |
| Table 8 targets (W/L = 2.5/0.4 um, split wafers 1-3) | `decks/ucbcmos161/targets.json` |
| Process decks: App. B run sheet, masks from App. C, NMOS / PMOS transistor cuts and C-V columns | `decks/ucbcmos161/build_decks.py`, `run.py [--layout cv]` |
| Comparison vs SRP / TSUPREM4 / MEDICI / measurement, same Table 8 extraction for all | `decks/ucbcmos161/compare.py [--report --cv DIR]` |
| Gate C-V with a semiconductor (depleting) poly gate, quasi-static | `decks/ucbcmos161/cv.py` |
| Workbench report (deck `#|` notes) | `decks/ucbcmos161/report_notes.py`; rendered by `compare.py --report` |
| Runs | `suprem4/experiments/m34_ucb161_20261130` (first), `m35_ucb161_freeze700_20261130` (final: transistor `tr/`, C-V `cv/`) |

Deck choices where the run sheet and UCB's deck differ (the run sheet is followed): the initial oxide
is included; the gate oxide is grown to the measured 8 nm (42.5 min instead of UCB's 14 A
deposited make-up); 4250 A spacer TEOS (run sheet 4000-4500 A; UCB 3000 A); the 60 min
750-1100 C drive-in ramp as four 15 min steps (SUPREM-IV has no ramp).  The flow ends at the
silicide: PSG, contacts and metal are not simulated (UCB's TSUPREM4 stopped after the contact etch;
the PSG densification moves dopants ~1 nm); the Genius export contacts the source/drain silicide.

## Process: profiles against SRP and UCB's TSUPREM4

| | this work | SRP (measured) | UCB TSUPREM4 | Table 8 |
|---|---|---|---|---|
| NMOS S/D junction depth (um, from the surface incl. silicide) | **0.32** | 0.25 | 0.46 | 0.25 |
| PMOS S/D junction depth | **0.36** | 0.27 | 0.34 | 0.26 |
| NMOS channel doping at 0.1 um (cm-3) | 1.5e17 | 3.6e16 | 2.1e17 | |
| PMOS channel doping at 0.1 um | 2.0e17 | 6.8e16 | 1.8e17 | |
| Gate oxide (nm) | 8.2 / 8.1 | | 6.7 + 1.4 deposited | 8 |

- **Wells and channels overlay UCB's TSUPREM4** for both devices: implants, oxidation, segregation
  and drive-in agree with the industry tool.  Both simulators are 2-4x above the SRP near the
  surface; UCB attributed that to the SRP (their C-V gave 2.1e17 for the channel).  Both fall off
  faster than the SRP in the deep well tail (an SRP p/p- artifact is likely; not tuned).
- **NMOS S/D: much closer to the measurement than TSUPREM4** (70 nm deep vs their 210 nm); the
  high-concentration part matches both.
- **PMOS S/D: the same boron over-diffusion as TSUPREM4** (~90 nm deeper than SRP), which UCB put
  down to the default boron diffusivity.  This is a calibration item.

## Gate C-V: poly depletion (Fig. 10)

A narrow all-gate column through the full flow stands for the middle of the 100 x 100 um device.
The Genius export keeps the poly as a doped semiconductor (PolySi) contacted by its silicide.  The
curve is quasi-static (gate charge from Gauss's law in the oxide, C = dQ/dVg), because Genius's AC
solver fails in this build (even its own MOSCAP example).

| | C at -4 V (fF/um2) | C at +4 V |
|---|---|---|
| measured | 4.15 | 3.48 |
| this work, SUPREM poly doping (1.2e20, all active) | 4.10 | 4.10 |
| this work, total active poly doping capped at 3e19 | 4.11 | 3.65 |
| this work, capped at 2e19 | 4.10 | **3.51** |

- Accumulation matches: the oxide is right.
- SUPREM spreads the 3e15 N+ dose uniformly through the poly (1.2e20) and activates all of it, so
  the gate cannot deplete.  Capping the active poly doping at 2e19 puts inversion on the measured
  curve from 1.8 to 4 V, including its slope.  UCB's quantum-mechanical fit needed the same 2e19, and
  the measured poly sheet resistance (200 ohm/sq, ~3x that of fully active 1.2e20 poly) agrees.
- **This is the one missing physical model the benchmark found: dopant activation in poly**
  (segregation to grain boundaries).  It matters for transistors too: UCB blamed gate depletion for
  their measured on-current being ~47 % below MEDICI.
- Remaining C-V differences: our minimum is 1.40 vs 1.15 (the near-surface channel doping is
  somewhat high), inversion starts ~0.1 V early, and the measured accumulation-to-depletion edge
  is more gradual (quantum confinement and interface traps, neither modelled).

### Poly activation model (added 2026-11-30, run m36)

SUPREM-IV now has an electrically active limit for dopants in polysilicon:
`<impurity> poly act.poly=<cm-3>` (phosphorus, arsenic, boron, antimony; `diffuse/active.c`
`poly_activation`; 0 = off, the default, so other decks are unchanged).  In poly nodes the active
value is capped with the solid-solubility form of the silicon models (continuous value and slope),
during every diffusion step and in the saved structures.  Calibrated on the Fig. 10 C-V over the
inversion branch (1.5-4 V):

| phosphorus act.poly (cm-3) | rms (fF/um2) | mean bias | C at +4 V (measured 3.48) |
|---|---|---|---|
| none | | | 4.10 |
| 1.2e19 | 0.109 | -0.100 | 3.35 |
| 1.5e19 | 0.046 | -0.021 | 3.45 |
| **1.6e19** | **0.043** | **0.000** | **3.48** |
| 2e19 | 0.087 | +0.071 | 3.57 |

1.6e19 leaves ~2.4e19 of the 1.1e20 phosphorus active in the n+ gate (the smooth roll-off sits a
little above the limit); the CMOS161 decks use it (`build_decks.POLY_ACT`).  Boron (p+ gate) and
arsenic have no C-V data and are left as silicon.  The Genius export keeps the poly a semiconductor
with `prepare_electrical.py --poly-gate semiconductor` (or the workbench gate-depletion option).
Figure: `suprem4/experiments/m36_ucb161_polyact_20261130/cv_polyact_calibration.png`.

**Effect on the transistors (m36: act.poly = 1.6e19 and a semiconductor poly gate in Genius,
`--poly-gate semiconductor`), against m35 (ideal metal gate):**

| | m35 | m36 | measured |
|---|---|---|---|
| NMOS Vt, linear extrapolation (V) | 0.68 | 0.73 | 0.64 |
| NMOS Vt, constant current (V) | 0.67 | **0.72** | 0.71 |
| NMOS K (uA/V2) | 134 | 130 | 70 |
| NMOS Ion (uA/um) | 452 | 434 | 298 |
| PMOS (p+ gate, no limit) | unchanged | unchanged | |

Gate depletion is now consistent with the C-V, but it moves the NMOS by only ~50 mV and 3-4 % in
current: it is not the cause of the 2x NMOS gain.  At |Vd| = 50 mV the measured contact resistance
(79 ohm per contact, Table 8) drops ~1 mV, a few percent at most, so the linear gain points at the
electron mobility: K = muCox gives ~300 cm2/Vs here against ~165 measured (Table 8 mu_eff 205 after
UCB's 1.23 depletion correction).  ΔL = 0.048 um would raise, not lower, the measured K.

## Calibration, 2026-11-30 (runs m36-m43)

The goal was a calibration that is physical: every model parameter from literature or from a
measurement *other than* the transistor curves it is then checked against.

### Locked model set (deck default since 4f460fd, `decks/ucbcmos161/build_decks.py`)

The set is one SUPREM model file, `suprem4/data/models/calibrated_2026.mod`: hand-written decks
`source` it after `initialize`, the workbench's *Set up starting structure* wizard writes it into a
new deck (Model set: *Calibrated 2026*), and the Python deck builders read it
(`decks/common/models.py`).  SUPREM's built-in defaults are unchanged.  It is the CMOS161 default;
for other processes it stays opt-in until the CMOS180 blind test (run m44, `CMOS180_MODELS=calibrated`).

| Model | Setting | Source | Independent check |
|---|---|---|---|
| Point defects | `method two.dim`, SUPREM's default interstitial injection (OED) | Carroll & Sturm OED data, extrapolated to 1100 C (supersaturation ~3) | n-well sheet resistance 784 vs measured 770 ohm/sq (fermi: 916) |
| Boron segregation Si/SiO2 | Seg.0 = 875, Seg.E = 0.91 eV: m(1100 C) ~0.40 | Fair & Tsai (near-dry 0.58 at 1200 C, 0.64 eV) | body effect (gamma) within 0-10 %, C-V minimum 1.15 vs 1.17 fF/um2 |
| Poly activation, phosphorus | act.poly 1.6e19 | Fig. 10 C-V (inversion depth and slope) | n+ poly 200 ohm/sq with poly mobility 0.52 x bulk (plausible; full activation would need 0.15 x) |
| Poly activation, boron | act.poly 4e19 | p+ poly 200 ohm/sq with the same poly mobility factor | (PMOS Vt / K in m43) |
| Activation kinetics (new) | tau = 4e-15 s exp(4.0 eV/kT), immediate below 1e20 P / 1e19 B | S/D sheet resistance after the 5 s RTA | CMOS180 S/D (52 / 64 ohm/sq, different RTA): blind test pending |

Boron diffusivity at 1100 C agrees across published references (SUPREM 1.59e-13, literature 1.46e-13, Fair 1.52e-13
cm2/s), so the well calibration is segregation + OED, not diffusivity.  Ruled out for the well
excess: the Vt-implant tail, the drive-in ramp-down.

### Sheet resistance (new target set, `decks/ucbcmos161/tools/sheet_res.py`)

Rs = 1 / (q int (n mu_n + p mu_p) dy) of the active doping on a 1D cut, Caughey-Thomas bulk
mobility (for poly a lower bound: no grain-boundary scattering).  Each layer at the step where UCB
measured it (Table 8).

| Ohm/sq | instant activation, fermi | calibrated set | measured |
|---|---|---|---|
| N+ S/D (after RTA) | 29 | **36** | 40 |
| P+ S/D (after RTA) | 47 | **85** | 80 |
| N+ poly (bulk mu) | 29 (all active) | 105 (act.poly 1.6e19) | 200 |
| P+ poly (bulk mu) | 42 (all active) | 105 (act.poly 4e19) | 200 |
| n-well | 916 | **784** | 770 |
| p-well | (well alone 4300-5100) | | 710 |

The p-well is not a test: it sits on p-substrate, and the wafer (36-63 ohm-cm, 635 um: 570-990
ohm/sq) carries most of the probe current.

### Activation kinetics (`suprem4/src/diffuse/active.c`, `transient_activation`)

SUPREM-IV activates instantly to the solid solubility.  After the 5 s 1050 C RTA that makes the
S/D 1.4-1.7x too conductive.  The new model (cards `act.tau.0`, `act.tau.E`, `act.thresh` on
phosphorus / arsenic / boron / antimony; off by default) relaxes the active concentration in
silicon above act.thresh from the stored active field of the previous step:
a = a_prev + (a_eq - a_prev)(1 - exp(-dt/tau)).  Fresh implant dopant is inactive (the implant does
not raise the stored active field).  tau is 5 s at 1050 C, 1.4 s at 1100 C, 7 min at 900 C, so the
long furnace steps are at equilibrium.  It is a one-relaxation stand-in for cluster kinetics
(modern process simulators: boron-interstitial clusters + {311} defects), which would also give
TED; that is a separate roadmap item.  Limits: same time constant for both dopants (two
measurements, three parameters: the CMOS180 S/D is the check), the TR-BDF2 intermediate stage uses
the full step.  Scan (m42): tau.0 = 1e-15 / 2e-15 / 3e-15 / 4e-15 / 5e-15 gives N+ 30 / 31 / 34 / 36 / 38
and P+ 52 / 58 / 71 / 85 / 97 ohm/sq.

### Mobility (m36): not solved

With depleting poly gates and the measured contact resistance (Table 8: 79 / 16 ohm per contact
on W = 2.5 um, i.e. 198 / 40 ohm um; a few % effect) the NMOS K stays 1.4-1.9x the measurement for
Lucent, HP (UCB's MEDICI model) and Lombardi.  Lombardi's surface roughness (DN.LSM) can match K
but breaks the gm fall-off with gate field: the missing reduction is near field-independent.  The
candidate is Coulomb scattering by interface charge / traps, which the C-V stretch-out also
indicates.

### Junctions and Monte Carlo implant (m41, MDRANGE)

The S/D junctions are set by the implant channelling tails; the RTA barely moves them.  As
implanted, from the silicon surface: single Pearson 0.208 (N) / 0.237 (P) um, dual Pearson (our
tables) 0.322 / 0.370, SRP 0.251 / 0.265.  The 900 C TEOS anneal sits between LDD and S/D
implants, so LDD damage cannot dechannel the S/D implant; the 3e15 implant's own damage can.

MDRANGE (GPL, built at ~/third_party/MDRANGE, not in this repository; its REED method is not used,
US patent) with PENR 3D charge density and a 519 K Debye temperature reproduces the low-dose table
without fitting (P 40 keV, depth at 1e-2 / 1e-3 of peak: 0.236 / 0.348 vs 0.245 / 0.352 um; B 20 keV
within ~5 %).  With damage build-up at 3e15 (60,000 ions): the phosphorus junction is **0.263 um**
against 0.313 um from our table (SRP 0.251): damage dechannelling explains most of the NMOS excess.
For boron MDRANGE dechannels *more* than Tasch's measured high-dose SIMS, so the boron table stays
and the PMOS junction excess remains unexplained.

### Results with the locked set (m43, overnight)

Same extraction as below (`compare.py`), Genius with depleting poly gates on both devices and the
measured contact resistance.  First version (m35: fermi, all poly active, ideal-metal gates) for
reference.  Figures: `suprem4/experiments/m43_ucb161_calibrated_20261130/tr/compare/`.

| | m35 | **m43** | measured |
|---|---|---|---|
| NMOS Vt, linear extrapolation (V) | 0.68 | 0.54 | 0.64 |
| NMOS Vt, constant current (V) | 0.67 | 0.54 | 0.71 |
| NMOS gamma 1 V / 3 V | 0.61 / 0.41 | **0.456 / 0.309** | 0.46 / 0.31 |
| NMOS K (uA/V2) | 134 | 137 | 70 |
| NMOS SS (mV/dec) | 89 | 83 | 91 |
| PMOS \|Vt\|, linear extrapolation (V) | 0.73 | **0.55** | 0.55 |
| PMOS \|Vt\|, constant current (V) | 0.79 | **0.61** | 0.63 |
| PMOS gamma 1 V / 3 V | 0.68 / 0.61 | 0.51 / 0.43 | 0.40 / 0.34 |
| PMOS K (uA/V2) | 37 | 44 | 30 |
| PMOS SS (mV/dec) | 93 | 87 | 90 |
| NMOS C-V: C(min) (fF/um2) | | 1.21 | ~1.17 |
| S/D junction N / P (um, from Si surface) | | 0.343 / 0.381 | 0.251 / 0.265 (SRP) |

- **PMOS threshold fixed** (0.18 V too high before): the n-well calibration (OED) and the p+ gate
  depletion (boron act.poly) together.
- **NMOS body effect exact**: the p-well depletion-region doping is now right (segregation + OED).
- **NMOS threshold 0.1-0.17 V low.**  The measured Vt is flat in L (Fig. 18a, 0.67-0.70 V over
  0.4-2 um), so the question is whether ours is short-channel roll-off from the ~90 nm too-deep
  junctions or a long-channel offset.  Run m45 (L = 1 um, `CMOS161_GATE_L=1.0`), against Fig. 18a
  (Table 8 extraction, Vbs = 0 / 1 / 3 V):

  | NMOS | Vt, L = 0.4 | Vt, L = 1.0 | dVt(Vbs 1 / 3 V), L = 1.0 |
  |---|---|---|---|
  | measured (Fig. 18a) | 0.678 | 0.685 | 0.254 / 0.481 |
  | this work | 0.540 | 0.581 | 0.256 / 0.532 |

  Roll-off is only ~40 mV (measured ~7 mV; the deep junction); the rest is a **long-channel offset of
  ~0.1 V with the body effect right**, so the depletion-region doping is right and the offset is at
  the surface or in the flat band: the near-surface boron (segregation pile-down within ~20 nm,
  which the body effect barely sees), the n+ gate work function / poly Fermi level at act.poly
  1.6e19, or the oxide charge (QF 1e10 is UCB's MEDICI value, not measured).  Next step: the 1D C-V
  flat band (Fig. 10) separates the gate/charge terms from the surface doping.
- **Gain still 2x (NMOS) / 1.5x (PMOS)**: mobility, unchanged by the process calibration, as
  expected.
- PMOS gamma 25 % high: the n-well near-surface shape (the dose is right: sheet resistance).


### CMOS180 blind test (m44, 2026-12-01)

The calibrated set (`CMOS180_MODELS=calibrated`, no refitting) on both CMOS180 splits; electricals
with depleting poly gates.  The PMOS runs failed in the 900 C PSG anneal after silicide (an
integrator inconsistency of the activation kinetics, fixed in f53cf2d: the anneal now completes);
their electricals use the silicide checkpoint (the 10 s anneal moves dopants ~1-2 nm).

| CMOS180 | m33 classic | **m44 calibrated** | Table 6 |
|---|---|---|---|
| NMOS gamma 1 V / 3 V, STI | 0.285 / 0.191 | **0.202 / 0.142** | 0.18 / 0.15 |
| NMOS gamma 1 V / 3 V, LOCOS | 0.276 / 0.190 | **0.179 / 0.128** | 0.18 / 0.15 |
| NMOS SS (mV/dec) | 84 | **80 / 79** | 79 |
| NMOS Vt (V), STI / LOCOS | 0.50 / 0.50 | 0.41 / 0.39 | 0.54 |
| NMOS K (uA/V2) | 150 | 153 / 157 | 74 |
| PMOS Vt (V), STI / LOCOS | -0.68 / -0.69 | **-0.50 / -0.49** | -0.55 |
| PMOS SS (mV/dec) | 85 / 88 | **85 / 85** | 85 |
| PMOS gamma 1 V, STI / LOCOS | 0.58 / 0.60 | 0.41 / 0.39 | 0.14 |
| PMOS K (uA/V2) | 39 / 42 | 49 / 49 | 69 |
| S/D Rs N+ / P+ (ohm/sq) | 29 / 47 | 36 / 86 | 52 / 64 |

- **Transfers:** NMOS body effect (was 55 % high), PMOS threshold (was 0.13 V high), SS on both.
- **Does not transfer:** the NMOS Vt offset (-0.14 V; the same systematic offset as CMOS161: a
  long-channel gate-stack / surface term, not doping), the PMOS body effect (3x Table 6; 25 % high on
  CMOS161: the n-well near-surface shape), mobility (NMOS K 2x high, PMOS 0.7x: not one scale).
- **Activation kinetics inconclusive:** CMOS180 has the same S/D implants and RTA as CMOS161, yet the
  two runs' measured sheet resistances differ by +-25 % (N+ 40 vs 52, P+ 80 vs 64), as large as the
  effect.  The kinetics stay opt-in outside CMOS161.

### Mesh quality after silicide (open)

The silicide step degrades the gate mesh: in the CMOS161 NMOS gate window the triangles below 10
degrees go from 3 to 198 (poly), 0 to 120 (Si), 789 in TiSi2, and the mesh grows 36k -> 71k points;
CMOS180 PMOS similar (Si 1176, TiSi2 1256).  `regrid decades=0.5 hmin=0.005` after the silicide
restores it (1 / 1 / 1 below 10 degrees, dose conserved to 1e-14).  The proper fix is a quality remesh
of the consumed front inside the geometry core's silicide step.

### Validation suite (decks/validation, 2026-12-01)

1D literature cases, seconds each: `oxidation_massoud1985` (SUPREM's default dry constants 5-22 %
too thin; `suprem4/data/models/oxidation_massoud1985.mod` 2.6-3.2 % at 800-950 C; CMOS161 gate oxide
850 C 30 min: 71.5 A vs measured 80 A, defaults 58-65 A) and `ted_eaglesham1994` (the {311} baseline:
inert and free-interstitial runs bracket the SIMS).  See decks/validation/README.md.

## Electrical: Table 8, measurement and MEDICI

Genius drift-diffusion on the final structures: silicide source/drain electrodes, poly + TiSi2 gate as
an ideal n+ / p+ electrode (4.17 / 5.29 eV), QF = 1e10 cm-2, Lucent mobility, Boltzmann statistics.
UCB's MEDICI used concentration + HP mobility, SRH, Auger, band-to-band tunnelling.  Currents are
for the drawn W = 2.5 um.  **One extraction for all** (`compare.py`): the Table 8 method (linear
extrapolation at max gm, K, gamma) needs linear-scale data, so the measured values come from Fig. 15 -
applied there it reproduces Table 8 (NMOS 0.64 V / 70 vs 0.67 / 68; PMOS 0.55 / 30 vs 0.57 / 28),
which validates the method.  Figs. 11-12 are log charts (~0.08 decade per chart point): only
constant-current Vt (0.1 uA x W/L at |Vd| = 50 mV), SS (1e-9 to 1e-7 A), Ion and leakage are read
there, for measured, MEDICI and this work alike.

| NMOS | this work | measured | UCB MEDICI | Table 8 |
|---|---|---|---|---|
| Vt, linear extrapolation (V) | **0.68** | 0.64 | | 0.67 |
| Vt, constant current (V) | **0.67** | 0.71 | 0.42 | |
| K = muCox (uA/V2) | 134 | 70 | | 68 |
| gamma 1 V / 3 V | 0.61 / 0.41 | 0.46 / 0.31 | | 0.37 / 0.27 |
| SS (mV/dec) | **89** | 91 | 86 | 85 |
| Ion at 3.3 V (uA/um) | 452 | 298 | 612 | |
| leakage at 3.3 V (A/um) | 4e-14 | 1.3e-11 | 1.2e-10 | 1.2e-11 |

| PMOS | this work | measured | UCB MEDICI | Table 8 |
|---|---|---|---|---|
| \|Vt\|, linear extrapolation (V) | 0.73 | 0.55 | | 0.57 |
| \|Vt\|, constant current (V) | 0.79 | 0.63 | 0.67 | |
| K (uA/V2) | **37** | 30 | | 28 |
| gamma 1 V / 3 V | 0.68 / 0.61 | 0.40 / 0.34 | | 0.33 / 0.31 |
| SS (mV/dec) | **93** | 90 | 89 | 90 |
| \|Ion\| at 3.3 V (uA/um) | **172** | 186 | 338 | |
| leakage (A/um) | 2e-14 | 1.0e-11 | 1.4e-13 | 7.6e-12 |

- **NMOS threshold and subthreshold match the measurement**; UCB's MEDICI was ~300 mV low (they
  reported ~250 mV).  The NMOS Id-Vg is far closer to the measured curve than MEDICI's.
- **PMOS: on-current and gain close; threshold ~0.17 V too negative.**  MEDICI was within 40 mV
  (constant current); the PMOS n-well near the surface is the suspect, as on CMOS180.
- **Body effect is too strong on both** (gamma ~1.4-1.7x measured): the measured NMOS gamma implies
  ~1.2e17 cm-3 in the depletion region against our ~2e17.  The near-surface channel doping is too
  high, which the C-V minimum also shows.  (TSUPREM4's channel profile is as high as ours.)
- **NMOS gain is 2x the measurement** (as on CMOS180), PMOS 1.25x.  Candidates, in order: gate
  depletion (the ideal-metal gate here; the C-V shows ~12 % less inversion charge), source/drain
  series resistance (contacts at 79 ohm measured for NMOS, Table 8), and mobility.
- **Id-Vd (Fig. 17)**: PMOS output curves match (|Vg| = 2 V almost exactly, 3-4 V within ~10 %);
  NMOS is 1.4-1.5x the measurement at |Vg| = 3-4 V, the same excess as the linear gain.
- **Leakage**: the measured 1e-11 A/um is gate-induced drain leakage / junction leakage (UCB:
  "more GIDL for the measured"); band-to-band tunnelling is not in our Genius setup.

## Fixes made during the benchmark (all in the repository)

- **Low-temperature dopant freeze** (`suprem4/src/include/suprem_options.h`, default
  `SUPREM4_MIN_DIFFUSION_TEMP` 600 -> 700 C): SUPREM-IV sets the active level from the solid
  solubility of each anneal's temperature, so the last anneal of the flow (the 650 C, 15 s silicide
  RTA) 'deactivated' the P+ source/drain from 1.9e20 to 2e19.  Inert anneals below 700 C now leave
  the dopants alone (silicide growth still runs).  Rebuild with `python3 suprem4/tools/build_native64.py`.
- **Silicide electrodes** (`decks/ucbcmos180/prepare_electrical.py --checkpoint silicide`): a
  structure without metal exports its source/drain silicide as the electrodes.
- **Workbench gate depletion** (contact wizard, Device models): "Poly gate as semiconductor (gate
  depletion)" and "Active poly limit"; the TIF writer labels each node's doping with its region's
  material (`suprem_viewer/make_genius_contacts.py`).
- **Electrical scripts** (`decks/ucbcmos180/electrical_run.py`, `electrical_analyze.py`):
  `VBS`, `IDVD_VG`, `GENIUS_JOBS`, `GENIUS_TIMEOUT`, `TARGETS`, `GATE_L`.

## Known issues found

- **Implant dose into coarse poly**: low-energy implants into the 6-division poly keep too little
  dose (BF2 10 keV: 24 %, As 30 keV: 65 % in the C-V column).  SUPREM samples the profile at the
  nodes without conserving the dose; a 12 nm-deep profile on ~40 nm elements loses most of it.
  Here it only affects the LDD dose into the poly (small next to the 3e15 S/D dose).
- **Genius AC solver** fails ("Not for unassembled matrix") on every AC sweep; its `cv` hook
  crashes.  The quasi-static C-V avoids both.

## Next steps

Done since the first version: poly activation (1), sheet-resistance targets (4), activation
kinetics, calibrated model set as the deck default.  Remaining, in order:
1. **CMOS180 blind test**: the CMOS161 set on CMOS180 without refitting (Table 6 Vt, gamma, S/D
   52 / 64 and poly 129 / 211 ohm/sq, Xj).  Decides whether the calibration transfers.
2. **NMOS mobility via interface traps**: fit a Dit to the C-V stretch-out in 1D, add the matching
   Coulomb scattering in Genius, check gm, SS and Vt.
3. **Damage-aware phosphorus implant tail** from MDRANGE (dose-dependent table): ~50 nm of the NMOS
   junction.
4. Cluster kinetics (boron-interstitial clusters + {311}, TED) as a roadmap project; it replaces the
   one-relaxation activation model and is needed below ~0.25 um.
5. Vt vs L (Fig. 18) with gate-length variants; dose-conserving implant onto coarse poly meshes.
