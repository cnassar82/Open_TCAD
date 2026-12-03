# m63 boron poly -> 8 nm oxide -> Si, 1D, 30 min 900 C (2026-12-02)
make.sh; prof.py. Literature oxide D_B 2.1e-19 cm2/s (sqrt(Dt) 0.2 nm).
| case | Si surface B |
|---|---|
| 2 divisions, layering off | 8.4e12 |
| 16 divisions, layering off | 8.8e4 |
| 2 divisions, layering on (4) | 5.4e7 |
| 16 divisions, layering on | 8.8e4 |
Oxide profile 3.6e19 (poly side) -> ~1e17 at 1.7 nm: a few x the literature spread, no leak.
=> oxide transport physics is fine; the 2D CMOS161 leak (2.8e17, m56 teos_test full_kin) is specific
to the 2D flow mesh with layering.  Also ruled out (teos_test): auto regrid after the anneal (full_norg,
same leak), corner-only refinement and interface bisection (m60/patches, reverted).  Leak forms between
10 and 30 min of the anneal (stepwise), 0.1-0.4 um inside the gate edges.
