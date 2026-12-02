# m51: CMOS161 PMOS transistor + Genius, baseline vs the Oh & Ward phosphorus interface trap

`run.sh` (detached, build ea98fa1). Measured (UCB ERL M00/61, `decks/ucbcmos161/targets.json`):
Vt -0.57 V, gamma 0.33-0.40 (Vbs 1 V) / 0.31-0.34 (3 V), SS 90 mV/dec.

| case | Vt (V) | gamma1 | gamma2 | SS (mV/dec) | K (uA/V2) | wall time |
|---|---|---|---|---|---|---|
| base (no trap) | -0.544 | 0.507 | 0.426 | 84.6 | 42.6 | process 4.1 h + Genius 31 min |
| trap (Oh & Ward) | -0.367 | 0.390 | 0.340 | 80.3 | 45.5 | process 5.9 h + Genius 21 min |

Baseline: Vt right, gamma 0.10-0.17 too high, as predicted from the analytic 1D gamma (0.64, which
reads 0.13 above Genius).  With the same offset the trap case (analytic 0.50) should give gamma ~0.37.

Oxide charge: the UCB run sheet has a Dit / Qox measurement step (24.6 b), but the report gives no
value; the QF 1e10 cm-2 in our decks is UCB's MEDICI input, not a measurement.  A fixed positive
charge moves both NMOS and PMOS Vt negative, so it cannot fix a PMOS |Vt| drop and the NMOS
0.1 V low offset together.

## Result (2026-12-02 03:38)

The trap brings the body effect onto the measurement (0.39 / 0.34; Fig. 15 0.40 / 0.34, Table 8 0.33 / 0.31) but
|Vt| drops 0.18 V to 0.367 (measured 0.55-0.57).  Channel |net| (mid gate, `channel.py`): 10 / 50 / 100 / 200 nm =
2.8e17 / 2.3e17 / 1.5e17 / 7.8e16 (base) and 1.45e17 / 1.45e17 / 1.2e17 / 7.4e16 (trap).  Leakage 1.3e-11 A/um
(measured 7.6e-12; base 1.5e-13).  Not a match: continued in m52 (Vt implant shape, analytic Vt / gamma) and m53.
