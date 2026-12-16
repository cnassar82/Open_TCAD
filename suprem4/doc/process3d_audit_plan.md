# Code Audit & Fix Plan: 3D Process (`process3d/`) and 3D Device (`Genius-TCAD-Open`)

**Date:** 2026-12-16
**Scope audited:**
- `process3d/`: `grid.py`, `masks.py`, `columns.py`, `stack.py`, `deck.py`, `export.py`, `models.py`, `implant.py`, `diffuse.py`, `oxidize.py`, `device.py`, `hybrid.py`, `tif3d.py`
- `Genius-TCAD-Open/`: `src/geom/elem.cc`, `src/solution/tif3d_io.cc`, `include/geom/cell_tet4{,_fvm}.h`, `src/geom/cell_tet4{,_fvm}.cc`
- `suprem4/tests/test_process3d_*.py`

**Test baseline:** `python -m pytest suprem4/tests/test_process3d_*.py` passes **28 / 28** tests (note: plain `pytest` without `PYTHONPATH=.` fails to import `process3d`).

---

## Priority 0 — Critical Correctness & Physics Bugs (Fix First)

- [x] **P0.1 — Negative truncated control volumes (`vt[i] < 0`) and inflated edge volumes (`dt[e]`) on obtuse tetrahedra**
  - **Files:** `Genius-TCAD-Open/src/geom/cell_tet4_fvm.cc:93-104`, `Genius-TCAD-Open/include/geom/cell_tet4_fvm.h:20-21`
  - **Root cause:** For any tet, `sum_e (d[e] * l[e] / 3.0) == vol` identically. On obtuse/cap/sliver tets, large negative `d[e]` cancel large positive `d[e]`. Clipping only negative `d[e]` (`dt[e] = d[e] > 0.0 ? d[e] : 0.0`) leaves `vsum = sum(dt[e] * l[e] / 3.0)` **strictly larger than `vol`** (30x–165x on flat/cap tets), making `rest = (vol - vsum) / 4.0 < 0` and driving `vt[i]` **negative** for nodes incident to clipped edges.
  - **Impact:** `SimulationSystem::build_simulation_system()` assigns `fvm_node->set_control_volume(elem->partial_volume_truncated(n))`. Negative `vt[i]` inverts charge/recombination/capacitance signs and breaks Newton convergence; unscaled `dt[e]` also overestimates BBT/impact-ionization integrals (`partial_volume_with_edge_truncated`) by 30x–100x.
  - **Fix:** When `vsum > vol`, rescale `dt[e] *= (vol / vsum)` and recompute `vt[i]` from the rescaled `dt[e]` (falling back to barycentric `vt[i] = vol / 4.0` if `vsum <= 0` or if any `vt[i] <= 0`). Even better, when the circumcenter lies outside the tet (any `hC[s] < 0` or `d[e] < 0`), clip the Voronoi dual to the tet or use barycentric dual volumes/areas so `vt[i] > 0` and `sum(dt[e] * l[e] / 3.0) == vol`.

- [x] **P0.2 — OED injects interstitials into the non-oxidizing silicon channel under poly gates**
  - **Files:** `process3d/oxidize.py:259-262, 316-323, 404`
  - **Root cause:** `supersaturation()` sets `under_ox = (mesh.mat[first - 1] == "oxide")` (which is `True` under gate oxide) and computes interstitial injection using `v = v_ox.ravel()` — which in poly-gate columns is the oxidation rate of the **top of the poly gate** (`<111>`, 1.68x faster than `<100>` Si).
  - **Impact:** Post-gate oxidations (poly re-ox, spacer ox, S/D re-ox) inject massive spurious interstitial flux directly into the channel beneath the gate oxide, distorting channel/halo/Vt-adjust profiles.
  - **Fix:** Pass `v_si_ox = np.where(mat == "silicon", rate, 0.0)` into `supersaturation()` so interstitial injection occurs **only** where the silicon substrate itself is oxidizing (while keeping passive surface recombination `K = ks_ox` with `v = 0` at the non-oxidizing Si/gate-oxide interface).

- [x] **P0.3 — Unmasked dry thin-oxide growth occurs everywhere under nitride masks**
  - **File:** `process3d/oxidize.py:371`
  - **Root cause:** `thin = np.where((ks >= 0) & (u > 0), C * np.exp(-x / L), 0.0)` applies full dry thin-oxide enhancement wherever `u > 0`. Under a nitride mask with connected pad oxide, `u` decays exponentially (`1e-6`, `1e-15`, ...) but stays strictly `> 0` everywhere.
  - **Impact:** Dry oxidation of a nitride-masked wafer grows oxide uniformly under the entire nitride mask as if unmasked.
  - **Fix:** Weight the thin-oxide term by local oxidant concentration `u`: `u * C * np.exp(-x / L)`.

- [x] **P0.4 — Catastrophic cancellation (`eta = 0 -> Inf/NaN`) in `electrons()` for p-type silicon**
  - **File:** `process3d/diffuse.py:131-133`
  - **Root cause:** `n = half + np.sqrt(half * half + ni * ni)` cancels to `0.0` in float64 when `net < 0` (p-type, e.g. B `1e20`) and `|half| >> ni` (especially on low-T ramps `<= 400 C`), yielding `eta = 0.0`, `0.0**(-1) = inf` in `diffusivity()`, and `np.log(0.0) = -inf -> NaN` in `matrix()`.
  - **Fix:** Use the cancellation-free dimensionless form:
    ```python
    h = 0.5 * net / ni
    r = np.hypot(h, 1.0)
    eta_semi = np.where(h >= 0.0, h + r, 1.0 / (r - h))
    ```

- [x] **P0.5 — Half-cell diffusion resistance chokes moving-interface uptake when `Pe = v_Si * h / (2 D) >= 1`**
  - **Files:** `process3d/diffuse.py:235-240`, `process3d/oxidize.py:201`
  - **Root cause:** `matrix()` puts pure diffusive resistance `0.5 * h / (D * area)` in series with `sg = m_eff * v_ox * area`, neglecting advection `v_Si` across the half-cell. When `2 D / h <= v_Si` (common for As/Sb or low-T wet oxidation), `sg` is capped at `2 D A / h << v_Si A` while `moving_interface` still pumps `v_Si A C` into the top silicon cell.
  - **Impact:** Severe unphysical pile-up in the top silicon cell (even for boron, which should pile down).
  - **Fix:** Replace the pure-diffusion series resistance with the exact half-cell advection-diffusion (Scharfetter-Gummel / exponential-fitting) relation in `Pe = v_Si * h / (2 D)`, which reduces to `v_Si * A` as `D -> 0` and to the existing formula as `Pe -> 0`.

- [x] **P0.6 — `implant.py` physics & conservation bugs**
  - **File:** `process3d/implant.py`
  1. **Stripped tilt sign (`L421-L422`):** `math.radians(abs(tilt))` discards negative `angle=` (used for symmetric halo/LDD pockets). Use signed `tilt` for `tx, tz` (keep `abs(tilt)` only for `moments()` and `dechannel_survival()`, and validate `abs(tilt) < 90`).
  2. **Lateral spill dumped into top cell (`L566-L582`):** `cum = np.cumsum(prof) * dy` integrates lateral-blur spill into air/other materials above material `m`, and filtering `keep = np.diff(o_lev) > 1e-12` leaves that entire upper integral inside the topmost cell of `m`, creating an artificial surface spike. Zero/weight `prof` by level occupancy *before* `np.cumsum`.
  3. **Global cross-material mass rescaling (`L531-L532, L583-L586`):** `added *= total_sheared / got` rescales **all materials** to compensate for dose that blurred laterally out of finite-width gates/spacers into air, inflating silicon doping far from the gate. Remove cross-material global rescaling; normalize only per-material unshear interpolation error on valid occupancy.
  4. **Dual-Pearson lateral blur ignores channeling straggle (`L443-L449, L520-L530`):** All 3 components are blurred with `sets[0][1][m]`; channeling (`sets[1]`) and dechanneled (`sets[2]`) lateral straggles are never used. Blur each component `ci` with its own `S[m]` before summing.
  5. **Tilted rays exiting sidewall into gas terminate early (`L495-L500`):** `break` stops a tilted ray that clips a raised gate/resist corner instead of skipping the gas gap (`continue`) with accumulated equivalent depth.

---

## Priority 1 — High-Severity Geometry, Meshing & Solver Bugs

- [x] **P1.1 — CLI `device.py` omits `Truncation=no` for `hybrid` meshes**
  - **File:** `process3d/device.py:666-674` (contradicts `process3d/hybrid.py:20`)
  - **Issue:** Passes `truncation="no" if a.elements == "kuhn" else None`, leaving `Truncation=always` on for `hybrid` meshes, which breaks FVM flux conservation on obtuse interior Delaunay triangles.
  - **Fix:** `truncation="no" if a.elements in ("kuhn", "hybrid") else None`.

- [x] **P1.2 — Acceptor-only doping silently diluted with `0.0` in `device.py`**
  - **File:** `process3d/device.py:315-332`
  - **Issue:** `okv = ~np.isnan(d)` misses `NaN` in `a` when there are no donor species, averaging `0.0` into `acc_a` instead of delegating to `_fill_nearest_y`.
  - **Fix:** `okv = ~(np.isnan(d) | np.isnan(a))`.

- [x] **P1.3 — Surface-following snaps all silicon layers (corrupting SOI / epi stacks)**
  - **File:** `process3d/device.py:253-256, 268-270`
  - **Issue:** Snaps `yi[k + 1] = y_ref` for *every* layer with `mats[k] == "silicon"`, not just the topmost silicon layer.
  - **Fix:** Track `top_si = np.full((nx, nz), -1)` and snap only where `(Tl[k] > 1e-9) & (top_si == k)`.

- [x] **P1.4 — Incorrect `NaN` region-membership check in `hybrid.coarsen()`**
  - **File:** `process3d/hybrid.py:178-185`
  - **Issue:** `miss = (np.isnan(dop[free]) != np.isnan(dop[verts]).all(1)).any(1)` triggers spurious refinement outside a region near convex corners and silently skips doping error inside a region when 1–2 triangle vertices are `NaN`.
  - **Fix:** `miss = ((~np.isnan(dop[free])) & np.isnan(dop[verts]).any(1)).any(1)`.

- [x] **P1.5 — `_y_lines()` crashes when `active` is empty; unclamped `y_bot` causes missing `body` contact**
  - **File:** `process3d/device.py:139-141, 510-511`
  - **Issue:** `np.nanmin(np.where(active, si_top, np.nan))` returns `NaN` when `active` is empty; `y_bot = y_si_act + spec.depth` is not clamped to `y_if[0]`, producing 0 bottom faces while still emitting a `body` contact in `device.inp` that `hybrid.write_tif3d` omits from the mesh.
  - **Fix:** Fall back to `si_top` when `not active.any()`; clamp `y_bot = min(y_si_act + spec.depth, float(np.min(y_if[0])))`; only add `dev.contacts[spec.body]` when `faces` is non-empty.

- [x] **P1.6 — `tif3d.write_tif3d()` silently drops elements when region array is `None`, and never orients prisms**
  - **File:** `process3d/tif3d.py:39-42, 60-63`
  - **Issue:** Passing `tets`/`prisms` without `tet_region`/`prism_region` writes 0 elements while returning the full count; prisms are never checked for positive orientation `((p1-p0) x (p2-p0)) . (p3-p0) > 0`.
  - **Fix:** Raise `ValueError` if `len(tets) != len(tet_region)` or `len(prisms) != len(prism_region)`; add `orient_prisms()`.

- [x] **P1.7 — Inverted VTK hexahedra in `export.py`**
  - **File:** `process3d/export.py:15-18, 39-41`
  - **Issue:** `_CORNERS` winding produces negative Jacobian (`-dx*dy*dz < 0`) for every exported `VTK_HEXAHEDRON`.
  - **Fix:** Reverse both face windings:
    ```python
    _CORNERS = np.array([[0, 0, 0], [0, 0, 1], [1, 0, 1], [1, 0, 0],
                         [0, 1, 0], [0, 1, 1], [1, 1, 1], [1, 1, 0]])
    ```

- [x] **P1.8 — Premature GDS window clipping before `grow`/`shrink`/`shift`/`bias`**
  - **Files:** `process3d/masks.py:67-90`, `process3d/deck.py:140, 206-207`
  - **Issue:** `load_layout3d()` clips polygons to the window before `transformed()` applies `grow`/`shrink`/`bias`/`shift`, creating artificial shrink notches along window borders and dropping polygons just outside the window that `grow`/`shift` should bring in. `gdstk.offset()` also uses `use_union=False`, splitting touching polygons on shrink.
  - **Fix:** Clip to the window *after* `transformed()` (or store padded polygons) and pass `use_union=True` to `gdstk.offset()`.

- [x] **P1.9 — OED uses single intrinsic `Fi` instead of per-charge-state I/V split, and coarse OED grid creates dead walls on graded meshes**
  - **Files:** `process3d/models.py:95-124`, `process3d/oxidize.py:264-309, 350-351`
  - **Issues:**
    1. Heavily doped n+ phosphorus (`Dvm`, `Dvmm` vacancy-mediated) gets enhanced by `Fi ~ 0.935 * (1+s)` instead of retarded by `1/(1+s)`. Keep `Di` and `Dv` terms separate in `models.diff_terms()` and apply `(1+s)` vs `1/(1+s)` in `Diffuser.diffusivity()`.
    2. Uniform `0.2 um` `blocks()` bins leave empty (`live == False`) dead walls wherever lateral column spacing `> 0.2 um`, severing 2D/3D OED roll-off. Build coarse blocks by merging contiguous column ranges until width `>= block`.

- [x] **P1.10 — `grid.py`, `columns.py`, and `deck.py` key-packing / boundary edge cases**
  - `process3d/grid.py:23-46`: `graded_lines` drops `hi` when an anchor is within `TOL` of `hi` (common since `edge_anchors` uses `1e-9` vs `TOL=1e-6`), returns 1 point if `hi - lo <= TOL`, and infinite-loops on `spac <= 0`. Pin endpoints `lo`/`hi` after merge and validate `spac > 0`.
  - `process3d/deck.py:347`: `view_cells` packs `mesh.layer` with radix `64`, corrupting VTU output once a stack reaches 64 layers. Replace with direct boolean boundary comparisons.
  - `process3d/columns.py:17, 36, 134-171` (and `process3d/diffuse.py:61-62`): Hardcoded `KEY = 1000.0` corrupts cross-column interpolation if depth span `>= 1000 um`; cache rounding `1e-7` is coarser than `same_bottom` (`1e-9`); non-contiguous merged `group` steals intervening layer dopant; empty columns crash with `IndexError`. Compute stride dynamically, round cache keys to `>= 9`-`10` decimals, remap per-layer, and guard empty columns.

---

## Priority 2 — Medium-Severity Bugs, Deck Gaps & Robustness

### Genius C++
- [x] **P2.1 — NULL dereference on degenerate tets (`Genius-TCAD-Open/src/geom/cell_tet4_fvm.cc:128-138`):** Check `lu.isNonsingular()` before indexing `invAtA` (matching `Tri3_FVM`), zeroing the matrix if singular.
- [x] **P2.2 — `Tet4::connectivity()` ignores `IOPackage` (`Genius-TCAD-Open/src/geom/cell_tet4.cc:109-116`):** Add `switch (iop)` for `TECPLOT` (1-based 8-node `FEBRICK`) vs `VTK`.
- [x] **P2.3 — Uninitialized members in `Tet4_FVM` constructors (`Genius-TCAD-Open/include/geom/cell_tet4_fvm.h:25-33`):** Zero-initialize `vol`, `d`, `dt`, `l`, `v`, `vt`, and `least_squares_vector_reconstruct_matrix`.
- [x] **P2.4 — Sheared/tilted `PRISM6` FVM volume inflation on sloped surface-following meshes (`process3d/device.py:576-587`, `process3d/hybrid.py:259-268`):** `Prism6_FVM` uses bottom-triangle area x edge length, inflating volume/coupling by `1/cos(theta)` on tilted triangles. Document or use `elements="kuhn"` (`Truncation=no`) on steep slopes / project onto perpendicular plane in `Prism6_FVM`.

### Physics & Models
- [x] **P2.5 — Complete consumption of a poly/SOI layer during oxidation (`process3d/oxidize.py:125-160, 389`):** Drops `ks` to substrate underneath, applying poly `dx` to silicon/gate-oxide and losing remaining poly dopant. Track consumed layer per column and transfer its dopant to the grown oxide.
- [x] **P2.6 — CSR pattern cache key collision (`process3d/diffuse.py:250-264`):** Key `_patterns` on sink identity/species, not just `len(rows)`.
- [x] **P2.7 — TR-BDF2 positivity clamping & unconverged Picard/BiCGSTAB (`process3d/diffuse.py:298-314, 344-361`):** Halve `dt` on Picard non-convergence, `bicgstab` `RuntimeError`, or significant negative undershoot; evaluate `T(t)` at each stage time rather than only `t + dt`.
- [x] **P2.8 — Inactive/precipitated dopant & As clustering (`process3d/diffuse.py:107-120, 179-194`):** Scale flux by `C_active / C` so precipitated dopant stays immobile; add SUPREM `Ctn` clustering for Arsenic.
- [x] **P2.9 — Model card parsing edge cases (`process3d/models.py:30, 84-86, 131-159, 222-224`):**
  - Look up `seg` and `trn` independently across `(a, b)` and `(b, a)` so split-order deck overrides don't zero out `trn.0`.
  - Merge orientation-independent `gen` into `thin` in `oxide_rates()`, and use `<111>` thin-oxide params for poly in `oxidize.py`.
  - Require `len(w) >= 2` in `_mat()` and deduplicate `ss.temp` in `solid_solubility()`.
- [x] **P2.10 — `mult_rot` dual-Pearson dose lookup (`process3d/implant.py:413, 440`):** Pass `total_dose` to `dual_lookup()` instead of `dose / len(rots)`.
- [x] **P2.11 — Minor numerical guards:** Guard `B == 0` (`process3d/oxidize.py:384`), `Cs == 0` / empty `vals` (`process3d/oxidize.py:323, 329`), negative concentration in `spread_grown()` (`process3d/oxidize.py:218`), and Pearson boundary `ca == 0` / `p.area == 0` (`process3d/implant.py:243, 625`).

### Deck, Stack & Device Edge Cases
- [x] **P2.12 — Deck parser gaps (`process3d/deck.py`):**
  - Join trailing `\` line continuations (`L66-L71`).
  - Fix unreachable `etch cmp y=...` branch and reject/handle `etch ... all mask=...` (`L211-L238`).
  - Honor `shift`/`shift.left`/`shift.right` and transformed polygons for halos (`L140-L145, L202-L207`), `maskgrid right.spac=` (`L151-L152`), unordered `implant` species token (`L257`), and warn on ignored in-situ `deposit` doping (`L187-L193`) or `region xlo/xhi` (`L163-L174`).
- [x] **P2.13 — `Stack.cmp` sub-`EPS` slivers (`process3d/stack.py:226-233`):** Zero `layer.T[layer.T <= EPS] = 0.0` before `_drop_empty()`.
- [x] **P2.14 — Device contacts & Genius deck edge cases (`process3d/device.py:375-397, 499-511, 614-636`):**
  - Prevent duplicate face ownership between two contacts (silently dropped by Genius `std::map::insert`).
  - Fix `_contact_columns()` skipping its non-`CONTACT` fallback when `hits` is empty.
  - Emit `InsulatorInterface` only for `(semiconductor, insulator)` pairs that actually share faces; pass `spec.body` instead of hardcoded `"body"`; guard `vds == 0`.
  - Ensure every `SemiconductorRegion` in `material` has `n` records in TIF3D (otherwise Genius hits `genius_assert` at `tif3d_io.cc:470`); pick nearest valid node in `_fill_nearest_y()` by physical `ye` distance rather than index distance.

---

## Priority 3 — Performance Bottlenecks & Cleanup

- [x] **P3.1 — `tif3d.py` O(N^2) mesh assembly (`process3d/tif3d.py:90-120`):** `box_corners()` reallocates `_nid(shape_nodes)` on every box inside `kuhn_tets()` and `box_prisms()`. Hoist `nid = _nid(shape)` outside the loops.
- [x] **P3.2 — `diffuse.py` CSR fancy-indexing inside `_precond` (`process3d/diffuse.py:285-286`):** Precompute diagonal/subdiagonal/superdiagonal flat indices into `A.data` once per cached sparsity pattern.
- [x] **P3.3 — `stack.py` `_ball` fast path (`process3d/stack.py:111-163`):** Short-circuit flat surfaces (`H.max() - H.min() <= 1e-12`) and check `dx.min()**2 + dz.min()**2 > t*t` before allocating `d2`.
- [x] **P3.4 — `implant.py` Python loops (`process3d/implant.py:486-582`):** Deduplicate `Lk` rows and vectorize unshear/occupancy projection.
- [x] **P3.5 — `deck.py` `_native_oxide` no-op remesh (`process3d/deck.py:311-318`):** Return early when no silicon/poly is exposed instead of rebuilding `ColumnMesh`.
- [x] **P3.6 — `masks.py` ray-casting (`process3d/masks.py:93-113`):** Add bbox pre-filtering or use `gdstk.inside`.
- [x] **P3.7 — `export.py` memory peak (`process3d/export.py:59-67`):** Stream XML/base64 chunks to file rather than concatenating full strings in RAM.
- [x] **P3.8 — Minor cleanups:** Fix `"prisms"` key/log label for `elements="kuhn"` (`process3d/device.py:598, 676`); remove dead `_not_wrapped()` and unused `poly_top` arg; remove redundant `Delaunay(Pall[kid])` (`process3d/hybrid.py:233`); use precomputed `l[e]` in `tet4_grad()` (`Genius-TCAD-Open/src/geom/cell_tet4_fvm.cc:169`); scale `eps` by `hmax()` in `Tet4::contains_point()` (`Genius-TCAD-Open/src/geom/cell_tet4.cc:150`).

---

## Verification & Test Additions

- [x] **Genius `TET4_FVM` tests:** Verify `vt[i] > 0`, `sum(vt) == vol`, and `sum(dt[e]*l[e]/3) == vol` on obtuse, cap, and sliver tets; verify degenerate tet does not segfault `prepare_for_vector_reconstruct()`.
- [x] **Implant tests:** Negative `angle=-30` vs `+30` symmetry; dose conservation & absence of surface spike next to a gate/mask step; narrow poly gate does not inflate far-field silicon dose; dual-Pearson channeling lateral straggle; tilted ray passing through a raised corner and re-entering silicon.
- [x] **Diffusion & Oxidation tests:** High-dose p-type (`1e20` B) at `350-400 C` (no `NaN`/`Inf`); slow diffuser (As at `850-900 C`) during wet oxidation (no artificial top-cell pile-up); post-gate oxidation produces zero OED injection under the poly gate; dry oxidation under a nitride mask with thin pad oxide does not grow unmasked oxide; graded mesh with spacing `> 0.2 um` preserves lateral OED decay.
- [x] **Device / Hybrid / TIF3D / Export tests:** `test_process3d_device.py` coverage for acceptor-only doping, multi-silicon (SOI) stacks, `depth > y_bottom`, empty `ACTIVE`, `write_tif3d` (`prism` & `kuhn`), `write_genius_deck` (`Truncation=no` for `hybrid` and `kuhn`); `test_process3d_hybrid.py` coverage for `yn != None` and `coarsen()` near region corners; `tif3d.py` unit tests (`orient_tets`, `orient_prisms`, mismatched region length errors); `export.py` positive Jacobian check on exported VTK hexes.

---

## Results (worked through 2026-12-16)

Every item was checked against the code first and measured before and after its fix where
it has a measurable effect. Old-code numbers come from a copy of the tree before the
fixes. Tests: `PYTHONPATH=. python -m pytest -q suprem4/tests/test_process3d_*.py
suprem4/tests/test_genius_tet4_fvm.py` (the gdstk mask tests need a Python with gdstk).
Each new regression test was checked to fail on the old code, except the invariance /
coverage ones (acceptor-only doping, view_cells, hybrid surface-following).

### P0 — measured effect
| Item | Before | After |
|---|---|---|
| P0.1 TET4_FVM truncated volumes | min vt/vol −74.7 (flat tet), −10.7 (cap) | all vt > 0, Σvt = vol, Σ d l/3 = vol (new C++ check, `test_genius_tet4_fvm.py`) |
| P0.2 OED under the poly gate | injection under the gate | none (`ks_si` mask) |
| P0.3 dry thin-oxide under nitride | 5.8 nm grown under the nitride (pad 25.8 → 20.0 nm per test) | 0; open area 56.16 → 55.84 nm |
| P0.4 electrons in heavy p-type | `eta = 0` → Inf/NaN | stable form h = net/2ni |
| P0.5 moving-interface uptake | As top cell 4.5× / 6.2× exact (h_if 2 / 10 nm) | 0.58× / 0.48×, 0.92 at 0.5 nm; B top 1.29 → 1.05 |
| P0.6 implant | ±7° identical; gate far field 1.024; step spike 3×; thin fin 7e5 dose | exact mirror; 0.999; ~1.0; ~0.67 dose |

### P1 / P2 — notes
- P1.1 `--truncation {auto,no,always}`: auto = `no` for kuhn, Genius default for prisms.
  Follow-up: the GMRES divergence with `Truncation=no` on hybrid meshes came from tiny
  negative element couplings of tilted triangles (2689 in a surface-following MOSFET slice,
  0 with the projected Voronoi). With the new PRISM6 that slice converges with GMRES and
  `no` equals the default to 4 digits (Id at Vg 1.2 V: 1.557e-7; box mesh 1.550e-7, Kuhn
  tets 1.554e-7). Of two coupling choices for tilted end edges, the one scaled by
  l / l_proj (exact for horizontal fields) read 1–4 % high there against Kuhn and box; the
  unscaled one was kept.
- P1.9 OED: per charge-state I/V split; coarse OED grid built from whole columns. Coarse
  columns under a mask: OED 0 → within 2 % of the fine grid.
- P1.10 view_cells radix: false positive (adjacent-only comparison); clearer code kept.
  Non-contiguous merge groups cannot occur with the current stack ops; guarded anyway.
- P2.4 (follow-up, Genius `cell_prism6_fvm.cc`): the 2D Voronoi split now uses the end
  triangle projected across the extrusion axis.
  Node volumes now sum to the exact volume at any tilt (before: 1.035 / 1.155 / 1.29 ×
  at 15° / 30° / combined); right prisms are unchanged
  (`test_genius_3d_prism.py` script: identical currents). The tilted end faces stay
  non-orthogonal: conduction is off by O(sin θ) for some field directions (at 15°:
  horizontal −3 %, vertical +8 %), which no two-point weights avoid; device.py notes
  tilts > 15°.
- P2.5 A doped 20 nm poly film fully oxidised: dose kept 0.139 → 0.995 (the 0.5 % left is
  P leaving through the oxide; 0.995 / 0.998 / 0.9997 for thicker oxide series).
- P2.7 Picard: strict convergence doubled the steps for ≤ 0.1 % change, so a step is only
  rejected when the last Picard change exceeds 1e-3 or the undershoot is > 1e-3·max.
- P2.8 B and As now diffuse as their active part (SUPREM `BAsblock_set`); As clustering
  C / (1 + (Ctn n)²) inside the neutrality solve (Illinois regula falsi, ~9 evaluations).
  Versus SUPREM-IV `method fermi` (30 min N2, 1e15 background):
  | case | before | after |
  |---|---|---|
  | B 5e15 10 keV, 900 C: plateau 20–50 nm | 0.53–0.56× SUPREM | 0.98–0.99× |
  | B: 0.16 / 0.20 µm | 683× / 1.1e7× | 177× / 1e4× (front still shallower in SUPREM) |
  | B dose | 0.934 | 0.993 |
  | As 5e15 50 keV, 1000 C: 20–200 nm | 0.91–1.11× | 1.00–1.03× |
  | As 0.25 µm | 1.95× | 1.00× |
  Cost: As anneal 1.9 → 4.0 s (test mesh).
  **Follow-up (same day): the "remaining B gap" was two things.** (1) process3d lacked
  SUPREM's activation kinetics (modelrc `act.tau.0=2e-15 act.tau.E=4.0 act.thresh=1e19`
  for B, `1e20` for P): implanted dopant above the threshold starts inactive and
  activates with τ ≈ 300 s at 900 C. Added (`diffuse.Activation`, stored state in the mesh
  field `active_<species>`, implants do not raise it), integrated exactly with s_eq linear
  over the step (second order; SUPREM's frozen cap is first order). (2) SUPREM's own
  default steps (~100 s vs τ ≈ 300 s) leave a large split error: with `formula="0.5"` its
  profile moves to ours. B 5e15 10 keV 900 C 30 min vs SUPREM 0.5 s steps: 0.02–0.12 µm
  within 3 %, junction depth 0.1804 vs 0.1811 µm; 5 min: within 2 % to 1e16. Steps
  46 → 130 for this anneal (activation change counts toward the step size, 4× looser).
- P2.14 contacts: overlapping contact columns stay with the first contact (note); the
  label fallback runs when an opening has no hits; InsulatorInterface only for touching
  pairs; `body` from spec; no prebias step at vds = 0; undoped semiconductor regions get
  zero node records; `_fill_nearest_y` by depth.

### P3 — measured
- P3.1 tif3d `nid` hoisted (done). P3.5 native oxide early return (done). P3.6 bbox
  prefilter (done). P3.8 cleanups (done).
- P3.3 `_ball`: flat deposit on 300×200 columns 0.99 s → 0.001 s; per-offset reach skip.
  Stepped surfaces unchanged (0.99 s).
- P3.7 export: 1 M boxes peak 1096 → 400 MB, 5.1 → 3.6 s, byte-identical file (node ids from
  per-axis plane ranks, no (n, 8, 3) corner array; base64 streamed).
- P3.2 (follow-up): the preconditioner was not the cost (0.07 s); matrix assembly was
  (17.5 of 22.7 s per step on 1.3 M cells). Face data split once into same-material and
  interface subsets, one Bernoulli evaluation instead of four, fixed triplet layout with only
  the one-way couplings compared, memoised semiconductor mask: step 22.7 → 11.8 s, matrices
  equal to round-off (≤ 3e-16).
- P3.4 (follow-up): with dual Pearson the lateral blur dominated (5.3 of 12.7 s). Blur and
  unshear restricted to each channel's nonzero level band, blur in float32, unshear as two
  separable 1D passes: 15.2 → 6.9 s, same result to 1.5e-6.


---

## Re-Audit Follow-Up (2026-12-16, post-`78102cf`)

Verified P0–P3 fixes and new tests (`test_process3d_*.py` + `test_genius_tet4_fvm.py` all pass). Remaining partial items and new edge-case bugs to address:

- [x] **F1 (HIGH) — Full consumption of poly/SOI over a silicon substrate still corrupts the substrate (`process3d/oxidize.py:123-136, 189, 420-455`)**
  - `grow()` caps consumption at `eat = min(SI_RATIO * dx, semi.T)` but does not return the actual `grown = eat / SI_RATIO`. Once the poly/SOI layer reaches `T <= EPS`, `oxidizing_interface(new)` drops `ks` down to the silicon substrate underneath, so `moving_interface()` and `spread_grown()` apply the poly's uncapped `dx` to the substrate and gate/buried oxide.
  - **Fix:** Return `grown` from `grow()`, pass the pre-`grow` `ks` into `moving_interface(state.mesh, grown / dt, seg, species, ks=ks)`, and compute `semi_top_new` from `new.interfaces()` using the original `ks`.
- [x] **F2 (MEDIUM) — Zero-uptake sink (`sg == 0`) becomes `area * w` when `P >= 690` (`process3d/diffuse.py:483-489`)**
  - `eP = np.exp(-np.minimum(P, 700.0))` drops below `tiny = 1e-300` for `P >= 690.8`, so `eP * area / np.maximum(0.0, tiny)` evaluates to `~1e-4 * area` instead of `+inf`.
  - **Fix:** `sg = np.where(sg > 0, area / (lead + eP * area / np.maximum(sg, tiny)), 0.0)`.
- [x] **F3 (MEDIUM) — Poly thin-oxide growth still uses silicon `(C, L)` (`process3d/oxidize.py:393-401, 417`)**
  - `models.oxide_rates(..., material="poly")` computes `<111>` `(C_poly, L_poly)`, but `oxidize.py:394` only unpacks `BA_poly`. Unpack `C_poly, L_poly` and select per-column `(C_col, L_col)` for poly vs silicon.
- [x] **F4 (MEDIUM) — `masks.transformed()` unconditionally imports `gdstk` (`process3d/masks.py:90`)**
  - `deck.py:_column_grid()` now calls `mk.transformed()` even when `grow == shrink == 0`, breaking synthetic `Layout3D` runs without `gdstk`. Move `import gdstk` inside `if abs(d) > 1e-12 and polys:`.
- [x] **F5 (LOW) — Minor robustness guards:**
  - `process3d/diffuse.py:562, 572`: Reset `under = False` at the start of each Picard iteration so a transient iteration-0 undershoot does not reject a converged non-negative step.
  - `Genius-TCAD-Open/src/geom/cell_prism6_fvm.cc:53-55, 195`: Guard `axis.size() > 0` before `axis.unit()`, and add `lu.isNonsingular()` guard in `Prism6_FVM::prepare_for_vector_reconstruct()` (matching `Tet4_FVM`).

### Re-audit results (2026-12-16)

All F1–F5 done. `test_process3d_*` + `test_genius_tet4_fvm.py`: 61 passed, 2 skipped (gdstk not installed); 3 new tests.

- **F1** Measured on 20 nm poly over 10 nm oxide on 1e17 boron silicon, wet O2 at 1000 °C, 200 s. The poly is used up in substep 6. That substep coupled the substrate to the poly's 13.4 nm growth, and 0.245 % of the substrate boron dose went into the oxide; after the fix the loss is 0.110 %. What remains is the substrate's own oxidation in substep 7 (0.76 nm of silicon consumed) plus segregation. `grow()` returns the growth it actually made. `moving_interface(..., ks=)` and `semi_top_new` use the layer that oxidised. An empty oxidising layer (every column used up) no longer crashes. Test: `test_used_up_poly_does_not_oxidise_the_substrate`; with the old behaviour the flows touch 2184 substrate cells.
- **F2** `sg == 0` stays 0. For P = 695 the old expression gave 0.986 × area × w.
- **F3** Each column uses its oxidising layer's thin-oxide C and L (poly: `<111>`). Poly in dry O2 at 900 °C for 30 min now grows exactly the `<111>` silicon oxide; before it grew 13 % too little. Test: `test_poly_oxidises_like_111_silicon`.
- **F4** gdstk is imported only for a grow or shrink. Test: `test_transformed_without_gdstk`.
- **F5** The Picard undershoot flag is judged on the last iterate. In `Prism6_FVM`, a zero axis falls back to the end-triangle normal, and a singular LU zeroes the reconstruction (as in Tet4). Edge directions in both cells use `unit(true)`, because zero-length edges hit `unit()`'s assert before the LU guard.


### Remaining Edge Case (post-`e76c4a0`)

- [x] **F6 (LOW) — `grow()` inserting a new oxide below a higher oxidizing layer shifts its index relative to pre-`grow` `ks` (`process3d/oxidize.py:144-160, 428-460`)**
  - If a single substep oxidizes two different layer indices (e.g. `k = 0` and `k = 2`) **and** the lower layer (`k = 0`) has no oxide layer directly above it (`stack.layers[1].material != "oxide"`, e.g. bare silicon next to a bare poly/nitride layer with no gate/pad oxide), `stack.layers.insert(k + 1, Layer("oxide", add))` shifts higher layer indices (`2 -> 3`). The pre-`grow` `ks` passed to `semi_top_new` and `moving_interface(..., ks=ks)` would then be off by 1 for those upper columns.
  - **Fix:** Have `grow()` return `(grown, ks_new)` where `ks_new = ks.copy()` increments `ks_new[ks_new > k] += 1` whenever a new oxide layer is inserted at `k + 1` (and use `ks_new` for `semi_top_new` and `moving_interface()`).

F6 result (2026-12-16): confirmed and fixed as suggested. `grow()` returns `(grown, ks_new)`; `semi_top_new` and `moving_interface` use `ks_new`. The remap's followed layers and OED keep the pre-growth `ks`, because they read the old stack. Reproduced with bare silicon next to nitride + bare poly: the oxide inserted above the silicon made the poly columns point at the nitride. The nitride holds no dopant and has no oxide above it, so doses and oxide thicknesses did not change. What was lost is the poly's interface coupling: 1.68e16 cm⁻² of phosphorus in the poly-column oxide, against 2.306e16 for the same poly stack in every column (−27 %). The fix reproduces the reference exactly. Test: `test_grow_reports_shifted_layer_indices`. `test_process3d_*` + `test_genius_tet4_fvm.py`: 62 passed, 2 skipped (gdstk).
