# m56: long channel first (CMOS161, L = 2 um vs Fig. 18) -- 2026-12-02

Build dirty_5 / dirty_7 (material-aware deck regrid), screen oxide grown to the measured 200 A (72 min), calibrated
model set.  PMOS runs resumed after ldd.str with boron activation kinetics off (`boron silicon act.tau.0=0`): the
kinetics stall Newton at boron ~ act.thresh = 1e19 (BF2 LDD) in the TEOS anneal (teos_test/); long-channel Vt / gamma
do not depend on S/D activation.  Comparison: `compare_fig18.py` (same gamma extraction for measured and simulated).

| L = 2 um | Vt(0) | Vt(1) | Vt(3) | gamma 1 V / 3 V |
|---|---|---|---|---|
| NMOS measured | 0.671 | 0.932 | 1.173 | 0.56 / 0.39 |
| NMOS simulated | 0.583 | 0.836 | 1.105 | 0.55 / 0.44 |
| PMOS measured | -0.602 | -0.856 | -1.158 | 0.56 / 0.49 |
| **PMOS, no P trap** | **-0.591** | **-0.854** | **-1.169** | **0.58 / 0.51** |
| PMOS, Oh & Ward P trap | -0.411 | -0.621 | -0.883 | 0.46 / 0.43 |

- **The long-channel PMOS matches without the phosphorus interface trap** (Vt within 11 mV at every Vbs, gamma
  within 0.02).  The trap (m50-m53) was fitted to L = 0.4 um gamma, where charge sharing lowers gamma ~0.12, and is
  wrong at long channel (Vt 190 mV low).  The m50 conclusion "Vt phosphorus >= 75 % missing" is withdrawn.
- No PMOS flat-band gap at long channel: no room for an extra QM or p+-gate-depletion shift.
- **NMOS: near-rigid -70..-95 mV Vt offset with gamma1 right** (gamma2 0.05 high).  NMOS-specific flat-band /
  surface term: n+ poly gate (act.poly P 1.6e19), near-surface boron (segregation), oxide charge.
- The short-channel PMOS gamma (0.51 sim vs 0.43 measured at 0.4 um) is now a short-channel item.
- Mesh check: NMOS L = 0.4 um on the new mesh (`nmos_L0.4`) reproduces the old mesh (m55) within 3 mV.
