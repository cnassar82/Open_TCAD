# m50: does TED (fit_lim) explain the CMOS161 PMOS mismatch?  No.

Variants (run_variants.py; restart from the baseline's screen_oxide): A calibrated baseline; D fit_lim
interstitial cards only; C + plus.n=1 on the boron implants (BF2 LDD, B S/D); B + plus.n on the P Vt implant.

S/D column (layout sd), junction from the silicide top: A 0.385, D 0.393, **C 0.904, B 0.922 um**
(SRP 0.265, UCB TSUPREM4 0.34).  The junction is already too deep without TED; the +1 store on the 3e15 S/D
implant (10x the calibrated dose range, no saturation physics, cl.n 0) drives it to 0.9 um.  => fit_lim must
not be adopted with plus.n on high-dose implants (Cowern 1990: TED saturates above ~3e14).

C-V column (layout cv), channel |net| at 10 nm / 0.1 um / 0.3 um:
A 2.84e17 / 1.68e17 / 7.5e16; D 3.56e17 / 1.43e17 / 7.3e16; C 3.56e17 / 1.36e17; B 3.57e17 / 1.42e17
(SRP 6.8e16 at 0.1 um, TSUPREM4 1.8e17).  The store changes the channel by < 5 %; the new interstitial
parameters by 15 % (OED during the gate oxidation).  Not the cause of the gamma mismatch (0.51 vs 0.40).

Transistor runs stopped (1.5 h each; the S/D and channel answers made them moot).
Run sheet (process_flows/UCB/baselinerptIV.pdf App. B): step 37 "B11, 20 keV, 3E15" with no tilt/rotation (the
deck's 7 / 30 deg is the table's condition, an assumption); step 35 spacer etch to manual endpoint, then photo
and piranha: implant into ~bare Si.  No process fact explains a shallower S/D tail; suspect the high-dose
channelling tail of the boron table (MDRANGE with damage dechannels more than Tasch, see
suprem4/doc/ucb_cmos161_benchmark.md m41).

## What it is instead: the PMOS Vt phosphorus is electrically missing (2026-12-01)

Analytic body effect from 1D channel profiles (gamma = dVt / d sqrt(2phi + Vsb), Tox 8.1 nm):
ours 0.64 / 0.60, UCB TSUPREM4 0.51 / 0.58, SRP profile 0.35 / 0.36; measured 0.33 / 0.31 (Table 8; 0.40 / 0.34 from
the transfer curves).  The measured gamma agrees with the SRP profile, not with either simulator.

C-V column variants (|net| at 0.02 / 0.05 / 0.1 / 0.2 / 0.3 um; gamma 1 V / 3 V):
| variant | profile | gamma |
|---|---|---|
| baseline (n-well + P Vt 2e12 30 keV) | 2.8e17 2.4e17 1.7e17 8.8e16 7.5e16 | 0.64 / 0.60 |
| screen oxide 200 A (UCB measured; ours 144 A) | 2.7e17 2.3e17 1.6e17 8.6e16 7.4e16 | 0.62 / 0.58 |
| Vt dose x 0.5 | 1.8e17 1.6e17 1.2e17 8.3e16 7.4e16 | 0.51 / 0.48 |
| Vt dose x 0.25 | 1.3e17 1.2e17 1.0e17 7.9e16 7.3e16 | 0.44 / 0.43 |
| no Vt implant (n-well only) | 8.4e16 8.3e16 8.0e16 7.6e16 7.2e16 | 0.38 / 0.38 |
| SRP | 3.6e16 5.7e16 6.8e16 7.5e16 5.2e16 | 0.35 / 0.36 |

The n-well alone matches the SRP from 0.1 to 0.8 um (and the measured well sheet resistance, 784 vs 770 ohm/sq).
The entire excess is the PMOS Vt phosphorus: >= 75 % of the 2e12 dose is electrically absent in the device;
the screen oxide accounts for 3 %.  Both simulators keep all of it.  The NMOS (boron channel) gamma matches
(0.456 / 0.309 vs 0.46 / 0.31): a phosphorus-specific loss.  Missing physics: dopant trapping at the Si/SiO2
interface (three-phase segregation; Lau et al., Appl. Phys. A 49, 671 (1989); Oh & Ward, IEDM 1998, 509;
Sentaurus Process 'ThreePhaseSegregation').  SUPREM-IV has only two-phase segregation (Seg, Trn) for P at
Si/SiO2.  Note: our PMOS |Vt| matches (0.55 V) with the full Vt dose, so its agreement is likely two errors
cancelling (UCB measured Qox / Dit at step 27.5).

## Phosphorus interface trapping model, first version (2026-12-01)

Model (suprem4/src/diffuse/Phosphorus.c P_trap_time, species PTRP = 30, cards `phosphorus silicon trap.max
trap.ch.0 trap.ch.E trap.k`, off by default; identical results when off): trapped areal density sigma on the
Si interface nodes, Langmuir equilibrium trap.max C/(C + C_h), relaxed at rate trap.k; the stored dose L sigma
enters the phosphorus balance with the stage's time weights (TR / BDF2 / BE) and its Jacobian.
- The equilibrium form (trap.k = 0) is too stiff: the interface node holds ~1e-3 of the trap's demand, Newton
  overshoots negative and the trap barely fills.  Use the kinetic form.
- 1D check (P 1e17 under oxide, 900 C 10 min, trap.k 1e-3 ... 1e-1): the trap acts as a perfect sink limited
  by phosphorus diffusion: 8.8e10 cm-2 trapped vs 2 C sqrt(D t / pi) = 8.7e10; inventory balances.
- CMOS161 PMOS C-V column, trap from the screen oxide on (trap.max 1e14, C_h 1e17, trap.k 0.1; restart from the
  screen_oxide checkpoint): |net| 2.9e16 / 5.5e16 / 1.1e17 / 1.2e17 at 10 / 20 / 50 / 100 nm (SRP 2.8e16 /
  3.6e16 / 5.7e16 / 6.8e16), gamma 0.64 -> 0.46 (measured 0.33-0.40).  With the Vt implant's own TED (plus.n)
  added: worse (0.55), the store pushes the phosphorus away from the sink.
- Open: (1) the trap from the start of the flow fails at the first n-well oxidation (retry budget at t = 105 s):
  the moving, oxidizing interface (consumed interface nodes, their trapped dose, new interface nodes) is not
  handled; (2) parameters are placeholders until Lau 1989 / Oh & Ward 1998; (3) the n-well sheet resistance
  (784 vs 770 ohm/sq) must stay right with the trap on from the start: that bounds trap.max (a sink this strong
  during the 150 min 1100 C drive would take a large part of the 1e13 n-well dose); (4) the trapped-density
  readout in trap_scan.py takes oxide-side nodes.

## Trap from the start of the flow: temperature dependence is required (2026-12-01)

The first full run failed at the n-well oxidation: a mesh sliver (the oxidizing interface 0.1 nm from a silicon
node at the column edge, motion rejected for every dt; SUPREM4_MOTION_TRACE) -- a geometry-core robustness
issue exposed by a solution-dependent regrid, not the trap: C_h 1e18 passes the same steps.  Reproducer:
scratchpad trapox/t.in (trap.max 1e14, trap.ch.0 1e17, trap.k 0.1, PMOS C-V column through the wells).

Full PMOS C-V column (decks/ucbcmos161/run.py --layout cv, CMOS161_EXTRA), gamma and n-well sheet resistance
(tools/sheet_res.py at the column centre):
| trap | gamma 1 V / 3 V | n-well Rs | |net| 0.1 / 0.2 / 0.3 um |
|---|---|---|---|
| none | 0.64 / 0.60 | 716 | 1.7e17 / 8.8e16 / 7.5e16 |
| trap.max 1e14, C_h 1e18, no T dependence | 0.42 / 0.39 | 1163 (fails) | 9.8e16 / 5.6e16 / 4.3e16 |
| trap.max 3e12 (capacity-limited) | 0.59 / 0.55 (fails) | 737 | 1.5e17 / 8.9e16 / 7.4e16 |
| trap.max 1e14, trap.ch.0 5.4e24, trap.ch.E 1.5 eV (C_h 1e18 at 850 C, 1.7e19 at 1100 C) | 0.43 / 0.41 | 795 | 1.0e17 / 7.2e16 / 6.5e16 |
| measured / SRP | 0.33-0.40 / 0.31-0.34 | 770 | 6.8e16 / 7.5e16 / 5.2e16 |
A trap that binds strongly at 850-900 C and weakly at the 1000-1100 C well drives satisfies both the PMOS body
effect and the well sheet resistance; a constant sink drains the well, a small capacity cannot take the Vt dose.
The 1.5 eV and C_h(850 C) are guesses, not fits: to be replaced by Lau 1989 / Oh & Ward 1998, then checked on the
NMOS (P S/D sheet resistance), CMOS180 (blind) and the transistor electricals (PMOS Vt with the measured Qox).

## Oh & Ward 1998 parameters, no tuning (2026-12-01)

Model: Eq. 2 of Oh & Ward (IEDM 1998, 509; literature/ohward1998.pdf, git-excluded), Si side, one species:
d sigma/dt = h [C (1 - (1 - e/a) sigma/smax) - (e/a)(Cmax/smax) sigma], integrated exactly over each stage at the new
C, with its Jacobian.  Table 1, phosphorus: h = 0.715 exp(-1.75/kT) cm/s, e/a = 4e-3 exp(0.37/kT), smax = 6.8e14
cm-2; Cmax = P solid solubility, here an Arrhenius fit 4.8e23 exp(-0.73/kT) (~3.5e20 at 900 C, 1e21 at 1100 C).
Cards: `phosphorus silicon trap.max=6.8e14 trap.h.0=0.715 trap.h.E=1.75 trap.r.0=4e-3 trap.r.E=0.37`.
1D dose balance: 8.0e10 cm-2 trapped vs 6.8e10 lost from the profile integral.
Full PMOS C-V column from the start: n-well Rs 775 ohm/sq (measured 770; no trap 716); analytic gamma 0.50 / 0.48
(no trap 0.64 / 0.60; SRP profile 0.35 / 0.36; note the analytic gamma reads ~0.13 high vs Genius for the same
profile, so compare to the SRP value); |net| 0.05 / 0.1 / 0.2 um 1.5e17 / 1.3e17 / 8.3e16 (SRP 5.7e16 / 6.8e16 /
7.5e16).  The published trap fixes the well and removes about half of the Vt excess.  Not yet implemented from the
paper: trapped dopant following the oxidizing interface, the oxide-side flux (P in the screen oxide), a measured
Cmax; next also the Genius device check (gamma, |Vt| with Qox), NMOS P S/D Rs, CMOS180 blind.

## Lau et al. 1989 cross-check (literature/lau1989.pdf, git-excluded)

Equilibrium pile-up dose (Eq. 14): T_d = T X / (X + beta), X = alpha C_Si + C_ox, T = 7e14 cm-2, alpha = 1/10,
beta = 2.1e19 cm-3, temperature- and ambient-independent (900-1100 C, SIMS and Auger pile-up doses).  Si side only:
T_d = 7e14 C / (C + 2.1e20).  Oh & Ward's equilibrium half-filling (e/a) Cmax / (1 - e/a) ~ 7e19 at 850 C and their
6.8e14 sites agree within ~3x.  The earlier "1.5 eV" guess (C_h 1e18 at 850 C) was ~100x too strong: its better
gamma is not physical.  Published physics: n-well Rs right, about half of the PMOS Vt excess removed; the rest is
still open (trapped dose following the oxidizing interface, the SRP / electrical extraction, or the Vt implant).

## Trapped dose and the oxidizing interface (checked, no code change)

1D, P 1e17 under 5 nm oxide, Oh & Ward parameters, 30 min N2 + 60 min dry O2 at 1000 C (scratchpad trapox1d):
the trapped dose grows smoothly through the oxidation and across five geometry-core mesh replacements and node
removals (3.73e6 -> 3.85e6 per cm across the largest remesh): SUPREM moves the interface node pairs with the
oxide, so the trapped dopant follows the interface as Oh & Ward assume.  Model choice, documented: when an oxide
is stripped (Si node no longer faces SiO2) the trapped dose of that node is set to zero, i.e. counted as lost
with the stripped interface layer.
