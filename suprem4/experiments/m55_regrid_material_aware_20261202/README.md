# m55/m56: material-aware deck regrid (geometry core), validated on the CMOS161 NMOS

Old regrid: sizes from the current mesh, only silicon regenerated, interfaces / films keep their discretization ->
the LOCOS oxide and poly stay as fine as earlier steps left them; the LDD regrid took the PMOS 16.7k -> 29.7k points
(15k of them oxide).  New (deck `regrid` command only; SUPREM4_REGRID_MATERIAL_AWARE=0 restores the old):
silicon by dopant gradients (decades per element, hmin floor, 5 nm at interfaces / exposed surface so implants land on
a resolved surface), oxide / nitride / poly by local thickness (2.5 elements across thick layers, one across films
< 20 nm), chains re-spaced (curved interfaces move <= 1 % of the local size; inventories restored).
Automatic regrids (after initialize / long diffusions) unchanged: the material-aware field there broke the first
oxidation and coarsened surfaces before implants (dose lost) -- tried and reverted (failed_dirty2/, check_dirty3/).
Picture: regrid_old_vs_new.png.

| NMOS L = 0.4 um, 200 A screen | old mesh (m55) | new mesh (m56) |
|---|---|---|
| deck regrid points | 28855 | 14711 |
| Vt / gamma1 / gamma2 | 0.540 / 0.442 / 0.290 | 0.537 / 0.440 / 0.288 |
| SS / K | 83.0 / 122.5 | 83.0 / 129.2 |

The slow PMOS anneals were NOT the mesh: boron activation kinetics (act.tau, act.thresh 1e19) stall Newton where the
BF2-LDD boron sits at ~1e19 (m56 teos_test: 4 min anneal 165 s without, > 10 min and stalling with).  Open.
