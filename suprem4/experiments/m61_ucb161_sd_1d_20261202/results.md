# m61 PMOS P+ S/D boron, 1D sd column (2026-12-02); sdprof.py, centre of the column

| case | as implanted xj (total) | final xj (silicide.str) | Rs (rta / final) |
|---|---|---|---|
| Table 8 measured | | 0.26 | 80 |
| dual Pearson, kinetics off (m59 setup) | 0.335 | 0.319 | 43 / 49 |
| single Pearson, kinetics off | 0.169 | 0.262 | 46 / 53 |
| dual, kinetics on (new active.c) | 0.335 | 0.322 | 85 / 93 |
| single, kinetics on | 0.169 | 0.189 | 101 / 116 |
| dual, kinetics on, endpoint spacer etch (8 nm gate oxide kept) | 0.318 | 0.332 | 87 |
| single, kinetics on, endpoint etch | 0.162 | 0.204 | 104 |

- Kinetics off (act.tau.0=0, used since m56 for the Newton stall) makes S/D Rs 49 vs 80: the calibrated
  kinetics must be back on (stall fixed in active.c).
- With kinetics the tail hardly diffuses: the 0.32 um xj is the as-implanted dual-Pearson channelling tail;
  no-channelling gives 0.19-0.20. Truth in between.
- Run sheet 35.1: spacer etch to manual endpoint, no overetch; UCB's TSUPREM4 deck deposits 0.30 and etches
  0.30 -> the 8 nm gate oxide stays over S/D as a screen.  Our dual-Pearson lookup has no screen-oxide
  dependence of the channelling fraction, so the screen barely changes the tail (0.335 -> 0.318).
