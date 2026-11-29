# STI and wet-etch test cells (2026-11-29)

Run with the geometry core (`SUPREM4_GEOMETRY_CORE=1`, `SUPREM4_CORE_TMP=<dir>`).

| deck | content | check |
|---|---|---|
| `c1.in` / `c2.in` / `c3.in` | flat 0.1 µm oxide / oxide under a nitride window / conformal oxide on a Si step (inputs) | `core_isoetch c1.str 1 0.03` gives 0.07 µm; `c2.str 1 0.05` removes 0.013927 µm² (rectangle + two quarter circles); `c3.str 1 0.02` thins uniformly; unetched materials exact |
| `sti.in` | small STI cell: trench, conformal fill, `etch cmp nitride overpolish=0.02 selectivity=4` | plane at the nitride top less 0.005 µm; oxide 0.3325 µm², nitride 0.1075 µm² |
| `sti_visc.in` | CMOS180 STI module: 250 A pad, 2200 A nitride, 1.5 x 1.5 um trench, liner (viscous), 2 um fill, CMP, nitride strip, `etch oxide isotropic thick=0.03` | liner about 255 A bottom and 293 A sidewall, no void, flush after CMP, 0.03 um recess |
