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
