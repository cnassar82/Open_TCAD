# UCB CMOS161 calibration benchmark (2026-11-30)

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

See the end of the report; summarized:
1. Poly activation model in SUPREM (grain-boundary segregation / poly solid solubility), calibrated
   to the CMOS161 C-V and poly sheet resistance; use semiconductor poly gates in the transistor
   electricals.
2. Boron S/D diffusion (and phosphorus TED) calibration against the SRP junctions.
3. Dose-conserving implant onto coarse meshes.
4. Sheet-resistance extraction (S/D, poly, well) as targets.
5. Vt vs L (Fig. 18) with gate-length variants; then apply the calibrated set to CMOS180.
