# m58: NMOS long-channel Vt offset -> C-V split, quantum confinement (van Dort in Genius), poly refit

Starting point (m56, L = 2 um): PMOS Vt matched Fig. 18, NMOS -88 mV with gamma right.

## C-V (Fig. 10), `run.sh`, `compare.py`, `cv_compare.png`
- Depletion branch (majority carriers): simulation on the measurement within ~25 mV (wrong sign to explain a low
  Vt) -> flat band, oxide charge and channel boron are right.
- Measured accumulation edge softer and inversion plateau ~7 % lower than classical: quantum-confinement signature
  (UCB's QMCV fit reproduces both).
- Measured inversion rise starts ~0.25 V after the measured transistor Vt: frequency-limited response of the
  100 um channel near threshold, so the inversion onset cannot set Vt.

## Interface traps (rejected as a fudge), `run_tr.sh`
Acceptor Dit uniform Ei..Ei+0.5 eV (`--dit-acceptor` in cv.py / prepare_electrical.py):
5e11 cm-2 eV-1 gives NMOS Vt 0.674/0.927/1.196 (measured 0.671/0.932/1.173), SS 83 -> 88.7 mV/dec; 1e12 ruled out
by SS.  Fits only because the density is chosen; the run sheet has a 400 C H2 sinter (step 49).  Not adopted.

## van Dort QM in Genius (source: rit_electrical_20261116/genius_source, `ddm_common/ddm_solver.cc`)
`GENIUS_VANDORT=1`: dEg = 13/9 beta (eps/(4 q kT))^(1/3) |Es|^(2/3) G(d/2.5 nm), beta = 4.1e-8 eV cm, Es = silicon
field at the nearest Si/insulator interface node; Ec raised / Ev lowered through the existing per-node band offsets
(dEcStrain/dEvStrain), self-consistent outer loop around each Newton solve (tol 1 meV, relaxation 0.5 after the first
update, max 8).  Off = identical to the old binary (C-V max |dC| = 0).  First version (tol 0.1 meV, no relaxation)
wandered at ~1 meV on the NMOS transistor (20 re-solves per bias) -> fixed.
C-V: inversion onset +70 mV later (toward the measurement), accumulation edge softer, depletion unchanged.

## Poly regression and refit, `run_polyfit.sh`, `polyprof.py`
The current deck has P uniform in the poly (1.1e20) -> 2.25e19 active at the gate oxide (m36 calibration: graded,
1.8e19), and the S/D arsenic reaches the poly/oxide interface (~6e18, uncapped): C(+4 V) 3.69 vs 3.48 measured.
Total active donors at the oxide fitted with QM (2.5-4 V): ~1.7e19.  Capping arsenic in SUPREM makes the capped
part immobile (it stops reaching the oxide: artefact), so only phosphorus is capped: **P act.poly 9e18** (zero bias
between 8.5e18 (1.5-4 V) and 9.3e18 (2.5-4 V)).

## Transistors with QM (L = 2 um), `run_qm.sh`, `run_qm_nmos.sh`, `vtnow.py`
See summary.txt / vtnow.py for final values.  PMOS with QM overshoots |Vt| by 58/80/105 mV at Vbs 0/1/3 (grows with
body bias -> too much n-well donor in the depletion depth; gamma was already +0.02 without QM).
Measured n-well Rs (Table 8, 4-point probe during processing) 770 ohm/sq vs SUPREM 717 after the drive-in (`wellrs.py`)
-> n-well dose calibrated to 9.3e12 (`CMOS161_NWELL_DOSE`), `run_final_pmos.sh`.
NMOS with QM + P act.poly 9e18: `run_final_nmos.sh`.
