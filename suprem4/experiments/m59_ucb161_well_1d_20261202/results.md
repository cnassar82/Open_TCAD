# m59 results (2026-12-02)

## P segregation / pile-up (1D PMOS column, net donors in top 0.3 um)
| case | donors cm^-2 | loss vs default |
|---|---|---|
| Seg.0 = 30 (default) | 4.018e12 | 0 |
| Seg.0 = 10 (Grove/Leistiko/Sah) | 4.067e12 | -4.9e10 |
| Seg.0 = 3 (extreme) | 3.866e12 | 1.5e11 |
| Seg.0 = 30 + trap.max 1e14 | 3.724e12 | 2.9e11 (needed) |

Segregation is insensitive; the missing P is interface pile-up/trapping.

## PMOS with QM (GENIUS_VANDORT=1) + P trap.max 1e14 (run_pmos_trap.sh, vt.py)
| | Vt(0) | Vt(1) | Vt(3) | g1 | g2 |
|---|---|---|---|---|---|
| L=2 measured (Fig. 18) | -0.602 | -0.856 | -1.158 | 0.556 | 0.519 |
| L=2 QM, no trap (m58) | -0.660 | -0.936 | -1.263 | | |
| L=2 QM + trap | -0.604 | -0.855 | -1.156 | 0.549 | 0.516 |
| L=0.4 measured (Table 8) | -0.57 | | | 0.33 | 0.31 |
| L=0.4 QM + trap | -0.533 | -0.739 | -0.942 | 0.451 | 0.382 |

(gamma: dVt / (sqrt(2phiB+Vsb) - sqrt(2phiB)), phiB from Nsub 2e16.)

Long channel: matched within 2 mV at all Vbs. Short channel: Vt roll-off 71 mV (meas. 32 mV)
while gamma falls only 18 % (meas. 40 %) -- a lateral/2D mismatch (S/D lateral junction, dL, LDD),
not vertical channel doping. Trap kept as the long-channel calibration; L=0.4 does not confirm or
reject it (it shifts both lengths ~55 mV). Note Table 8 (w#1-3) and Fig. 18 may be different wafers.
Next: short-channel stage, PMOS S/D lateral junction / Leff vs Table 8 (dL 0.05 um, xj 0.26 um).
