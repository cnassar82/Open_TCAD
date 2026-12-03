# m64 thin-film layering leak: root cause and fix (2026-12-02)

Repro: m56 teos_test (CMOS161 PMOS, LDD boron in poly, 30 min 900 C N2). Channel Si boron 2.8e17 with
layering (SUPREM4_THIN_FILM_LAYERS=4), 1.4e14 without.

Trace (SUPREM4_TRACE_BOX, new diagnostic in diffuse/solve_time.c): one Si surface node (5.48942, 0.14422)
gains boron from t ~ 50 s in step with the poly-side oxide, the oxide between staying ~1e15. The oxide
nodes along a straight line from that node to the poly side all held the same 1e17: zero-area triangles
(0/0/180 deg, couplings ~1e6) and a duplicate point short-circuited the film (degen.py).

Cause: thin_film_round splits an edge at each level crossing with 1e-6 < t < 1-1e-6. A node on the
oxide's middle row has s = 0.49999 against level 3/6 = 0.5: the crossing lies ~1e-4 nm from the node,
rounds to (nearly) its stored coordinates, and creates near-duplicate points and zero-area triangles.
sw_0.5 (after layering): 51 degenerate triangles, 93 duplicate points; before: none.

Fix (dbase/thin_film.c): crossings within TF_TMIN = 0.1 of an endpoint are not split (that endpoint lies
on the level to a fraction of a level and is the layer node).
| | channel Si B | degenerate tris | duplicate pts | refused splits |
|---|---|---|---|---|
| before | 2.8e17 | 51 | 93 | 164/404/284 |
| after (auto regrid off: layered mesh kept) | 1.2e14 | 0 | 0 | 0 |
| layering off | 1.4e14 | - | - | - |
tests/run_thin_film_barrier.py: identical numbers before and after the fix; it FAILS on both (pre-existing:
reference_16 2.2x and layered cases 13-30x the rectangular reference) -- separate issue.
