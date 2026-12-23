# Tilted and rotated implants

Status 2026-11-29: implemented and tested. The tests are in
`tests/implant_tilt/run_implant_tilt.sh` (run as `run_implant_tilt.sh <suprem4 binary>`).

## Deck

    implant arsenic dose=5e15 energy=100 pearson angle=7 rotation=22
    implant boron dose=2e13 energy=30 pearson angle=30 rotation=45
    implant phosphorus dose=1e13 energy=80 dualpearson angle=7 rotation=22

- **`angle`:** the tilt of the beam from the wafer normal.
- **`rotation`:** the azimuth of the beam, measured from the simulation x axis (the
  device cut). Device cuts are conventionally along <110>, so the same angle is the
  twist from the wafer flat that the channeling tables use.
- **Dose:** counted per unit wafer area, as an implanter counts it.

## Model (src/implant/surf.c, pearson.c, imp_setprs.c, imp_tilt.c)

1. **In-plane beam.**
   - The beam's projection on the simulation plane makes the angle
     `p = atan(tan(angle) cos(rotation))` with the normal.
   - The mesh is turned by `p`.
   - The flux per unit beam width is `dose / cos p`, so that a flat wafer gets `dose`
     per unit area.
2. **Beam columns, with occlusion.**
   - The exposed surface is cut into columns along the beam-normal axis `u`, once.
   - Over each interval between surface vertices, the source is the surface piece the
     beam meets first.
   - A surface in a shadow (behind a gate, under an overhang) is not a second source.
     Before this, its column, traced along the whole beam line through the gate,
     counted the gate's flux a second time: 1.8× on the gate top at 30°.
3. **Side pads.**
   - Beyond both sides of the domain, the structure is extended with the edge column's
     layer stack.
   - The surface is extended over each pad by `reach·|sin p| + 8·lateral straggle`.
     The reach is the depth that holds all but 1e-6 of the profile.
   - Each column's layer stack is traced through the padded structure. A column that
     crosses a side wall therefore continues in the pad, and a column that starts on a
     pad enters through the side wall.
4. **Node averages (`imp_cell.c`, 2026-12-23).**
   - A node takes the average, over its control volume, of the profile of its own
     material. `Σ c_i V_i`, the dose as the diffusion solver counts it, is then the
     integral of the profile on every mesh. Before, a node took the profile's value at
     the node, which was right only on a mesh that resolves the straggle.
   - Along the beam the integral is exact (differences of the cumulative profile at the
     ends of the chord through the volume). Across it, two Gauss points per panel, with
     panels no wider than one lateral straggle and no further along the profile than one
     vertical straggle.
   - The control volumes are the polygons with SUPREM's own areas: Voronoi in acute
     triangles, half / quarter / quarter in obtuse ones.
   - The column's stack is moved along the column's surface (slope `m` in the beam
     frame) to the place. The layer is the one of the node's material nearest
     `y' − m (u − u_c)`, and the depth along the beam is measured from that moved
     entry point.
   - Neighbouring columns that give the same profile are joined into one strip.
   - The lateral weight is the Gaussian integral over the column's width in `u`.
   - For layers parallel to the surface, every column gives a place the same depth,
     and the weights sum to one: the dose is conserved exactly at any tilt, through
     any layer stack.
   - Places beyond 8 lateral straggles of a column are skipped.
5. **Moments at tilt (imp_setprs.c).**
   - Moving the stack removes the lateral spread that a tilted beam projects onto the
     vertical. The moments along the in-plane beam therefore carry it, so that a flat
     wafer gets the vertical profile V(t) of a beam at tilt t, and a mask edge gets
     the lateral spread S_x along the cut:

         Rp_e = Rp_v / cos p,   dRp_e = dRp_v / cos p,   lat_e = S_x cos p
         S_x^2 = cos^2(rotation) S_tp^2 + sin^2(rotation) S_n^2

   - V(t), S_tp (in the tilt plane) and S_n (normal to it) come from `data/sup4gs.tilt`
     where it has the ion and material:
     - TRIM at tilts 0, 7, 10 and 30°, for B, BF2, P and As in Si (also used for poly)
       and SiO2;
     - used as ratios to normal incidence (range, straggle and lateral) and as
       differences (skewness, kurtosis);
     - linear in tilt and in log energy;
     - above 30°, continued with the projection below.
   - Otherwise V(t) is the projection for independent depth and lateral spreads:

         Rp_v = Rp cos t,  dRp_v^2 = cos^2 t dRp^2 + sin^2 t lat^2,
         S_tp^2 = sin^2 t dRp^2 + cos^2 t lat^2,  S_n = lat

   - TRIM's vertical straggle at 30° lies between this projection and no lateral
     mixing at all. For 50 keV B: 54.2 nm, against 56.7 nm projected and 47.4 nm
     unmixed. That is why the table is used where it exists.
   - **Dual Pearson:** the silicon table's moments are SIMS fits at the tilt, stored
     along the beam. Their vertical profile is `moments x cos t`, without further
     mixing.
6. **Speed.**
   - The equivalent-depth chain reads a cumulative profile table, integrated once per
     set of constants on the 5 Å grid (imp_qeqv.c).
   - Before this, every column and layer integrated from zero. A dual-Pearson
     implant's heavy channeling tail runs to many µm, so one implant took 11 s on a
     15k-node mesh. It now takes 0.28 s.

`tools/build_tilt_table.py` regenerates `data/sup4gs.tilt` from the TRIM sets
(`tools/srim_tables.py --tilts`).

## Bugs fixed (all in the old code as well)

| case | before | now |
|---|---|---|
| flat Si, tilt t | dose x cos t (0.866 at 30°) | 1.0000 (0–60°) |
| edges of the domain, 30° | outer 0.02 µm at 10–70 % | flat to the edge |
| 10 nm screen oxide, 30° | Si got 41 % (old), 50 % | total 1.0001 |
| gate in a tilted beam | gate top over the shadow counted twice | single |
| 0.2 µm strip, Tasch B 7° | 71 % of the dose | 100.0 % |
| edge pads | 8·straggle in µm added to cm coordinates (~800 µm, one strip) | sized from reach |

## Results (tests/implant_tilt)

- **Bare Si, As 30 keV 1e15:**
  - dose 1.0000 at 0–30°, 0.9995 at 45° and 0.9987 at 60° (the 2 nm surface mesh);
  - flat across the domain, edges included.
- **10 nm screen oxide on a resolved mesh:**
  - oxide plus Si = 1.0001 at 0°, 1.0001 at 30°, 1.0001 at 45° and 0.9997 at 60°;
  - the oxide share follows the equivalent-depth chain.
- **Rotation at 30° tilt:** the vertical Rp and dRp, relative to 0°, are 0.866 and
  0.946 at rotations 0, 45 and 90°. TRIM gives 0.866 and 0.947.
- **Poly gate (0.2 µm wide, 0.2 µm tall) on 10 nm oxide, core mesh:**
  - total 0.993 at 0° (lateral straggle out of the gate sidewalls) and 1.001 at 30°;
  - +30° and −30° agree within 0.2 % and mirror in x;
  - the shadow starts at x = 0.28 µm, against 0.2845 geometrically.
- **Vertical implants against the previous build:** identical within 1.5e-11 of the
  peak.
- **Tasch B 35 keV at 7° / 30° rotation, profile peaks:**

  | dose (cm⁻²) | now | before | Fig. 4 SIMS |
  |---|---|---|---|
  | 2e13 | 1.50e18 | 1.38e18 | about 1.6e18 |
  | 1e14 | 7.63e18 | 7.02e18 | about 8e18 |
  | 1e16 | 7.92e20 | 7.29e20 | about 8e20 |

  The old values were depleted by the edge loss.
- **UCB NMOS reox checkpoint (15k nodes), implant times:**
  - S/D As 100 keV 5e15: 0.11 s at 0° and 0.28 s with dual Pearson at 7°;
  - 30° boron halo: 0.21 s at rotations 0 and 45°.
