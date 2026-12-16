# Code Audit & Fix Plan: New 3D/2D Web Viewer (`suprem_viewer/webapp/`, `webgl_3d.py`, `suprem_viewer.py`)

**Date:** 2026-12-16
**Scope audited:**
- Backend: `suprem_viewer/webapp/model.py`, `suprem_viewer/webapp/server.py`, `suprem_viewer/webgl_3d.py`, `suprem_viewer/suprem_viewer.py` (CLI launch diff)
- WebGL & Rendering: `view3d.js`, `view2d.js`, `glutil.js`, `contour.js`, `overlay.js`, `colormaps.js`, `chart.js`, `util.js`
- UI, Panes & App Shell: `index.html`, `css/app.css`, `main.js`, `api.js`, `files.js`, `ui.js`, `workspace.js`, `panes/{common,structure3d,structure2d,curves,profile,thickness}.js`
- Reference: `suprem4/doc/viewer_catalog.md`, `suprem4/tests/test_viewer_web.py`

**Test baseline:** `python -m pytest suprem4/tests/test_viewer_web.py` passes **12 / 12** tests.

---

## Priority 0 — Critical Security, Thread-Safety & Rendering Correctness Bugs

- [x] **P0.1 — DNS rebinding & unauthenticated arbitrary filesystem access in `server.py`**
  - **Files:** `suprem_viewer/webapp/server.py:44, 148-169, 234-243, 272-275, 320`
  - **Root cause:** `/api/ls`, `/api/open`, `/api/curves`, `/api/extract`, and `/api/overlay` accept arbitrary paths with no root allowlist, and `X-OTV: 1` is the sole guard. `Host` and `Origin` headers are never validated (vulnerable to DNS rebinding from any website), and Docker mode (`OPEN_TCAD_WEBGL_HOST=0.0.0.0`) exposes the container filesystem to any reachable client.
  - **Fix:** Validate `Host` against `localhost`/`127.0.0.1`/`[::1]` on `real_port` (reject others with `403`); validate `Origin` when present; use a per-launch random token (`secrets.token_urlsafe(16)`) for `X-OTV` (especially when binding to `0.0.0.0`); optionally restrict browsing to configured root directories.

- [x] **P0.2 — `Doc3D._cache` has no lock — thread-safety crash under `ThreadingMixIn`**
  - **Files:** `suprem_viewer/webapp/model.py:509-516, 537-553, 575-599, 632-655, 679-681`, `suprem_viewer/webapp/server.py:313`
  - **Root cause:** `Doc3D` has no `RLock` (and `Doc2D.depletion()` at `model.py:174-191` forgets to acquire `self._lock`). Concurrent slider drags (`/api/section`) or parallel initial loads (`/api/scene`, `/api/field`, `/api/iso`) race on `self._cache`, causing `RuntimeError: dictionary changed size during iteration` / `KeyError` during eviction (`model.py:651-653`) and duplicate large allocations.
  - **Fix:** Add `_lock: threading.RLock` to `Doc3D`, guard all `_cache` reads/writes/evictions, and guard `Doc2D.depletion()` with `self._lock`.

- [x] **P0.3 — `NaN` in 3D fragment shader on `gl.LINES` and edge-on triangles (even when `u_shade == 0`)**
  - **File:** `suprem_viewer/webapp/static/js/view3d.js:31-34, 394-397, 485`
  - **Root cause:** `normalize(cross(dFdx(v_eye), dFdy(v_eye)))` yields `vec3(NaN)` on `gl.LINES` (wireframe edges) and degenerate/edge-on triangles. `mix(1.0, 0.45 + 0.55 * abs(n.z), 0.0)` still evaluates `NaN * 0.0 = NaN` in IEEE-754/GLSL, producing black edges or framebuffer artifacts on strict GL/ANGLE/Metal/Vulkan drivers.
  - **Fix:**
    ```glsl
    float light = 1.0;
    if (u_shade > 0.0) {
      vec3 g = cross(dFdx(v_eye), dFdy(v_eye));
      float l2 = dot(g, g);
      float nz = l2 > 0.0 ? abs(g.z) * inversesqrt(l2) : 1.0;
      light = mix(1.0, 0.45 + 0.55 * nz, u_shade);
    }
    ```

- [x] **P0.4 — `Doc3D.field()` corrupts `cell_fields` on mixed-cell / boundary-cell VTU meshes & drops them on 2D slices**
  - **Files:** `suprem_viewer/webapp/model.py:584-598, 620-627`
  - **Root cause:** `read_vtu_3d()` stores `cell_fields[name]` in original VTU cell order (including boundary tris/quads and interleaved cell types), whereas `Doc3D.field()` assumes `[tets, prisms, hexes]` contiguous layout, weights vertices unevenly by sub-tet count (6x vs 2x in Kuhn hexes), lets single `NaN` cells poison adjacent finite nodes, and `Doc3D.slice()` drops all `cell_fields`.
  - **Fix:** Track original VTU cell indices per element type in `Structure3D`, average cell values over original cells' unique vertices ignoring `NaN`s, and carry/project `cell_fields` into `Doc3D.slice()`.

- [x] **P0.5 — `NetDoping` alias mismatch breaks smooth shading on 2D cuts of 3D structures**
  - **Files:** `suprem_viewer/webapp/model.py:58, 111-116, 156-166`, `suprem_viewer/suprem_viewer.py:703, 942`
  - **Root cause:** `viewer_3d.py` synthesizes `"Net Doping"` (with space), `Doc2D.fields()` exposes `"NetDoping"`, but neither `sv.node_field_values()` nor `sv.scalar_values()` includes `"Net Doping"` in its `"NetDoping"` alias tuple—degrading 2D cuts of 3D structures to flat cell-constant averages (or all-`NaN`).
  - **Fix:** Add `"Net Doping"` to the `"NetDoping"` alias tuple in `suprem_viewer.py:703, 942` (or normalize `"Net Doping"` -> `"NetDoping"` in `Doc3D.slice()`).

- [x] **P0.6 — `region_faces()` lacks column-surface extraction for non-conforming `process3d` hex meshes**
  - **Files:** `suprem_viewer/webapp/model.py:395-455` vs `suprem_viewer/webgl_3d.py:36-135`
  - **Root cause:** `region_faces()` only does exact vertex-ID face matching, so every internal vertical wall between adjacent non-conforming `process3d` hex columns is emitted as an `outer` face (causing dense internal grid curtains in translucent oxide/cutaways and inflated triangle counts—a regression vs `webgl_3d.py` and `viewer_catalog.md:20`).
  - **Fix:** Port `_box_column_surface()` from `webgl_3d.py` into `model.py:region_faces()` (also fixing `i1 = np.searchsorted(ys, y1 + 1, side="right")` in `webgl_3d.py:107-110`).

---

## Priority 1 — High-Severity Rendering, Data & UI State Bugs

### WebGL & Rendering
- [x] **P1.1 — Interpolating `NAN_T = -1e6` creates false minimum-colour fringes along NaN boundaries**
  - **Files:** `glutil.js:66-70`, `colormaps.js:51, 104-106`, `view2d.js:17, 29`, `view3d.js:18, 33`
  - **Issue:** Linearly interpolating `a_t = -1e6` across a triangle mixing valid and NaN vertices produces `-1e5 <= v_t < 0` on ~10% of the triangle width, clamping to minimum colour instead of `u_nan` (and extreme valid values below a tight `min` can falsely render as `u_nan`).
  - **Fix:** Pass a separate per-vertex `a_valid` attribute (`1.0` valid, `0.0` NaN) and test `v_valid < 0.99` in the fragment shader.

- [x] **P1.2 — `View3D.pick()` misses clip-plane caps, lacks `_clipTol()` on outer walls, and tests unrendered `inner` faces**
  - **File:** `suprem_viewer/webapp/static/js/view3d.js:536-584`
  - **Fix:** Guard `if (!W || !H) return null;`; use `this._clipTol()`; test `r.inner` and `this.caps` when `this._cutting()`.

- [x] **P1.3 — 3D wireframe z-fighting, translucent cap shading mismatch, and unsorted alpha blending**
  - **File:** `suprem_viewer/webapp/static/js/view3d.js:364-421`
  - **Fix:** Apply `gl.polygonOffset(1, 1)` on opaque outer faces when `showEdges` is on; set `u_shade = 0.35` for `_drawCaps(true)` to match opaque caps; render translucent regions in two passes (back faces then front faces via `CULL_FACE`, flipping for `mz === -1`).

- [x] **P1.4 — `colormaps.js`: inverted `min > max`, asymmetric signed doping shifts junction off green, and `±Infinity` unguarded**
  - **File:** `suprem_viewer/webapp/static/js/colormaps.js:98-120, 144`
  - **Fix:** Swap `[lo, hi]` if `hi < lo`; enforce symmetry around `0` (or piecewise map `0 -> 0.5`) in `signed` doping mode; guard with `!Number.isFinite(v)` in `toT`.

- [x] **P1.5 — Unclamped wheel zoom (`0`/`Infinity`), `Chart` X-log/init bugs, `View2D.locate()` boundary miss, `contour.js` Inf/zero-length segments, and 2M-vertex edge-key overflow**
  - `view3d.js:303, 622-627` & `chart.js:319-332`: Clamp `cam.dist` relative to model radius and enforce finite min/max spans in `Chart`.
  - `chart.js:53-54, 98-100, 294`: Clamp `xlog` band start when `b.x0 <= 0 && b.x1 > 0`; guard `xFixed[0] <= 0` in `xlog`; guard `if (!this.view) return;` in `pointerdown`.
  - `view2d.js:244, 269-270`: Clamp `x === x1` / `y === y1` into `gw - 1` / `gh - 1` in `locate()`.
  - `contour.js:21, 28-35`: Check `Number.isFinite(...)` and skip zero-length segments (`px[0] === px[1] && py[0] === py[1]`).
  - `view2d.js:117` & `view3d.js:266`: Replace `a * 4294967296 + b` (overflows `MAX_SAFE_INTEGER` above 2,097,152 vertices) with `a * nVerts + b`.

### UI State, Async Races & Lifecycle
- [x] **P1.6 — Async fetch races across panes & `FileBrowser` (plus premature server-doc close in `moveCut`)**
  - **Files:** `structure2d.js:78-142, 195-214`, `structure3d.js:94-131`, `files.js:29-48`, `profile.js:37-55`, `thickness.js:22-31`
  - **Issues:**
    - Missing monotonic sequence tokens in `Structure2DPane.apply()`, `Structure3DPane.apply()`, `Structure3DPane.updateIsos()`, `Structure2DPane.moveCut()`, `FileBrowser.go()`, `ThicknessPane.fetch()`, and after the second `await` in `ProfilePane.fetch()`.
    - In `moveCut()`, an overlapping older cut can close the *newer* cut's server doc ID.
    - `FileBrowser` leaves `this.entries` undefined before first `ls`, crashing on early filter/toggle (`TypeError`).
  - **Fix:** Add monotonic request tokens (closing superseded cut IDs in `moveCut()`), initialize `this.entries = []` in `FileBrowser`, and guard `Up`/`Home`/`Reload` until loaded.

- [x] **P1.7 — Server document lifecycle bug on pane close**
  - **Files:** `structure2d.js:332-336`, `structure3d.js:278-281`
  - **Issue:** `Structure2DPane.destroy()` closes `this.doc.id` whenever `this.doc.parent` is truthy even if a `ProfilePane`/`ThicknessPane`/clone still uses it; conversely, top-level 2D/3D docs are never closed when their last pane closes (leaking server RAM).
  - **Fix:** Close `this.doc.id` when no *other* pane (`p !== this`) in `this.ws.panes` references it.

- [x] **P1.8 — Post-destroy debounced timers, unhandled rejections & WebGL/observer leaks**
  - **Files:** `util.js:21-26`, `structure3d.js:140, 178, 188, 278-281`, `structure2d.js:181-192, 218, 232, 332-336`, `chart.js:29`, `curves.js`, `profile.js:257-260`, `glutil.js:11-15`, `view3d.js:129-158`, `view2d.js:201-213`
  - **Fix:** Add `.cancel()` to `debounce()`, cancel pending timers and set `this._destroyed = true` in `destroy()`; attach `.catch((e) => this.error(e))` in `set()`/overlay refreshes; delete shaders after linking, delete programs in `destroy()`, free `caps`/`isos` in `View3D.setMesh()`; store `this.ro` in `Chart` and disconnect it in `Chart.destroy()` (called from `CurvesPane` and `ProfilePane`).

---

## Priority 2 — Medium-Severity Backend, Functional & UX Bugs

### Backend (`model.py`, `server.py`, `webgl_3d.py`, `suprem_viewer.py`)
- [x] **P2.1 — `server.py` request validation & robustness (`server.py:124-128, 179-232, 277-293, 329, 401`)**
  - Parse `Content-Length` inside `try/except`, reject `< 0` (`400`) and `> 16 MB` (`413`), and verify `isinstance(body, dict)`.
  - Cap `/api/thickness` `samples` (e.g. `<= 10000`).
  - Check `isinstance(doc, Doc2D/Doc3D)` on doc-specific endpoints so wrong doc kind returns `400` instead of `500`.
  - Add `.expanduser()` in `launch()` (`L401`), fix `url` for non-`0.0.0.0` custom hosts (`L329`), write `STATE_FILE` atomically, and catch `BrokenPipeError`/`ConnectionResetError` in `_send()`.
- [x] **P2.2 — `Store.open()` serves stale cached files after modification on disk (`model.py:751-765`)**
  - Record `(st_mtime_ns, st_size)` per doc and reload if the file changed on disk.
- [x] **P2.3 — `Doc3D.probe()` misses high-aspect-ratio TCAD tets (`model.py:674-699`)**
  - Replace nearest-64-centroids heuristic (`np.argsort`) with cached per-tet AABB filtering (or 3D uniform grid).
- [x] **P2.4 — `Doc3D.iso()` unimplemented `mode="signed"` & degenerate zero-area triangles (`model.py:458-506, 657-673`)**
  - Implement `mode == "signed"` (`sign(v)*log10(max(|v|, 1)) - level`), reject unknown modes with `ValueError`, and filter zero-area triangles / perturb `s == 0`.
- [x] **P2.5 — `server.pack()` crashes on `NaN`/`Inf` floats in `header` & empty-mesh crashes (`server.py:65, 70-79`, `model.py:121, 545, 555, 564-565`)**
  - Run `_clean(header)` in `pack()`; use `np.nanmin`/`np.nanmax` in `Doc3D.scene()`; guard 0-point/0-cell meshes.
- [x] **P2.6 — Minor backend edge cases:**
  - `model.py:605-611`: `Doc3D.slice()` fails at `value == min` while succeeding at `max` (nudge inward from `lo`).
  - `model.py:294-313`: Cap `GridFinder` grid size `n <= 256` and exclude non-finite triangles.
  - `webgl_3d.py:984, 1005-1026`: Move query parsing inside `try:`, sanitize `NaN`/`Inf` before `json.dumps`, add `Host` check.
  - `suprem_viewer.py:3226-3230`: Forward interactive CLI flags (`--field`, `--log10`, `--abs`, `--mesh`, etc.) or document them when launching webapp.

### Frontend Functional & UX Bugs
- [x] **P2.7 — Inspector scroll preservation broken (`workspace.js:122-131`, `app.css:108`, `index.html:34`):** `#inspector` scrolls, not `#inspector-body`. Save/restore `this.inspectorEl.parentElement.scrollTop`.
- [x] **P2.8 — Keyboard shortcuts hijack `Ctrl+P/Z/L/T/F/M` & `Ctrl+O` fails when sidebar is hidden (`main.js:60-72`):** Guard single-key shortcuts with `if (e.ctrlKey || e.metaKey || e.altKey) return;`; unhide sidebar on `Ctrl+O`; handle `p.chart?.resetView()` on `f`.
- [x] **P2.9 — Slider/input UI bugs (`ui.js:42-50, 60-83`, `structure3d.js:236-237`, `structure2d.js:295-296`):**
  - `ui.number()` fires `onChange` twice on Enter + blur (call `el.blur()` on Enter instead).
  - `ui.slider()` jumps to `0` on empty input and allows out-of-range values; `ui.rangePair()` does not sync slider thumbs when clamping `a`/`b`.
  - 3D/2D cut sliders set `show = true` without updating the adjacent checkbox `.checked` state.
- [x] **P2.10 — Pane state, sync & edge-case fixes:**
  - `workspace.js:27-32, 103-111`: Call `this.ws.updateDocs()` in `Pane.setTitle()`; clear `this.status("")` when closing last pane.
  - `structure2d.js:195-214, 312-325`: Keep inspector DOM alive during `moveCut()` slider drag and sync back to `linked3d`; persist `L`/`xr` on `this.st` and respect `meta.y_down` in `_profileSection()`.
  - `structure3d.js:30-54, 268-270`: Call `this.view.setEdges(this.st.edges)` in `load()`; serialize `clip` & `regionStyles` in `spec()`; guard `+ Junction` / `+ |N| = 1e17` / `+ Other` when `NetDoping` or `fields` are absent.
  - `thickness.js:24, 50-61` & `profile.js:221-222, 250`: Use `Math.abs(x1 - x0) < 1e-12`, guard `v !== null` and `!this.rows`/`!this.data` in `saveCsv()`, use `segmented()` for `nm`/`um`.
  - `curves.js:45, 90, 133-136`: Default `st.logY` to `null` (not `false`), guard `main.sources[0]?.y`, refresh inspector when Extract `Method` changes, clarify/pass `st.width` to `/api/extract`.
  - `view3d.js:288-289, 460-473`: Fix `mirror` mode bounding radius in `fit()` and full mirrored cut-plane extent in `_drawPlane()`.
  - `view2d.js:156-166, 288-292`, `view3d.js:316-320`, `chart.js:29, 89`: Re-fit `View2D` when toggling material/field colorbar if `!userView`; call `fitCanvas()` at start of `_draw()` for `devicePixelRatio` changes; add `pointercancel` handlers to `View2D`, `View3D`, and `Chart`.
  - `main.js:46, 91-107`, `api.js:32-47`, `files.js:88`, `toBlob()` callers: Wrap `localStorage` JSON parse in `try/catch`; prevent overlapping `ping()` calls; validate `buf.byteLength >= 8` and `a.dtype` in `api.unpack()`; avoid dotted-directory regex bug in `pickFile()`; guard `if (b)` in `toBlob()` PNG exports; guard empty `points` in `View2D`, negative `drawColorbar` height, and 3-digit hex in `hexToRgb()`.

---

## Priority 3 — Performance & Feature Parity Polish

- [x] **P3.1 — `View3D._drawPlane()` GPU buffer churn (`view3d.js:471-488`):** Reuse persistent `planePosBuf`/`planeIdxBuf` via `bufferSubData` instead of creating/deleting 2 GPU buffers every frame.
- [x] **P3.2 — Per-vertex layout reads & unnecessary renders (`view2d.js:428-433`, `chart.js:157-174, 307`):** Hoist `plotRect()` outside contour/chart draw loops; skip `chart.render()` on `pointermove` when `!drag && !hadHover && !hover`.
- [x] **P3.3 — `View3D.pick()` per-triangle allocations (`view3d.js:557-581`):** Add per-region AABB rejection and use scalar locals instead of allocating 5–6 JS arrays per triangle.
- [x] **P3.4 — Cache attribute locations & computed theme (`glutil.js:34`, `overlay.js:6-17`, `view2d.js:313`, `view3d.js:326`):** Cache `getAttribLocation()` in `program()` and cache `theme()` CSS variables (invalidating on theme switch).
- [x] **P3.5 — Feature parity vs `viewer_catalog.md`:** Auto-discover `reference_dir` in `ProfilePane.addOverlay()`; add one-click "Fade oxide" / "Reset opacity" in `Structure3DPane`; consider drag-to-resize splitters for sidebar/inspector/panes.

---

## Suggested Test Additions (`suprem4/tests/test_viewer_web.py`)

- [x] `Doc3D.field()` on mixed-cell / boundary-cell VTU `cell_fields` and `Doc3D.slice()` carrying `cell_fields`.
- [x] `Doc3D.slice()` + `Doc2D.field("NetDoping")` on `.tif3d` / VTU with `"Net Doping"` (verify smooth nodal values).
- [x] `region_faces()` on non-conforming `process3d` hex-column meshes (no internal column walls).
- [x] `Doc3D.probe()` on high-aspect-ratio TCAD tets and `Doc3D.iso()` with `mode="signed"` and exact-zero values.
- [x] `Store` mtime reload, `Doc2D.depletion()`, and concurrent threaded `/api/section` requests (no `RuntimeError`/`KeyError`).
- [x] Server security & error handling: `Host`/`Origin` rejection, invalid/negative/oversized `Content-Length`, non-dict JSON body, wrong-doc-kind endpoint (`400` not `500`), and curve API endpoints (`/api/curves`, `/api/extract`, `/api/overlay`).

---

## Results (2026-12-16)

All P0–P2 items, P3.1–P3.4 and the suggested tests are done. `suprem4/tests/test_viewer_web.py`: 24 passed. Headless Chrome check (CDP) on `spacers.vtu` (process3d, non-conforming columns), its z cut, a profile, and a Genius `idvg.dat`: no console exceptions, no server errors.

Departures from the plan:

- **P0.1** Besides the Host/Origin checks, the API needs a per-user token (`~/.cache/open_tcad/viewer_token`, mode 600) in the `X-OTV` header. The launcher puts it in the page URL as `?t=`; the page moves it to localStorage and strips it from the address bar. Scripts and browser tests must pass it (`App(token=...)` in the tests).
- **P1.1** The fringe is fixed by clamping valid `t` to [-100, 101] and treating `t < -1e3` as no value in the shader, not by a separate `a_valid` attribute. An interpolated value between a valid node and `NAN_T` lies far below -1e3, so the whole NaN triangle stays grey.
- **P0.6** Done with `_box_column_surface`. During the browser check a further bug in it showed up: column walls took the nodes of whichever region lay on the vertical corner line. At an interface (one node per region) an oxide or poly wall could pick the silicon node and show silicon doping. Corner lines are now built per region (`webgl_3d.py`). The test `test_column_walls_use_their_own_region_nodes` fails on the old code. On `spacers.vtu` the outer triangles went from 357 736 to 86 644 and the poly sides are uniform.
- **P1.7** Pane close releases its server doc only when no other window has held it in the last 30 s (`/api/ping` carries `win` and `docs`).
- **P2.3** The probe bucket grid has an entry budget (3 × cells, at least 1 M) with int32 arrays. On 1 M hexes the first probe takes 5.7 s with no memory peak; later probes take about 0.2 ms.
- **P3.5** Fade/Hide insulators, Reset and the reference_dir auto-discovery are done. Drag-to-resize splitters are not done; they are optional.
- Also fixed: a keydown handler crash (`e.target.closest`) when the event target is `window`.


---

## Re-Audit Follow-Up (2026-12-16, post-`3746d03`)

Verified P0–P3 fixes and new tests (`test_viewer_web.py`: 24/24 passed). New regressions and remaining edge-case items to address:

- [x] **F1 (HIGH) — Translucent depth pre-pass corrupts the shared depth buffer (`suprem_viewer/webapp/static/js/view3d.js:433-466`)**
  - Writing translucent regions into the main depth buffer (`gl.depthMask(true)`) without restoring the opaque-only depth buffer occludes `_drawPlane()` (cut-plane preview), `_drawCaps(true)` (translucent clip caps), mirrored `mz = -1` translucent copies behind `mz = 1`, and overlapping/nested translucent regions (e.g., nitride/metal inside oxide).
  - **Fix:** Keep `gl.depthMask(false)` throughout the translucent pass and sort `(mz, region)` pairs back-to-front instead of writing translucent depths into the shared depth buffer.
- [x] **F2 (MEDIUM) — Overlapping `Structure2DPane.moveCut()` calls leak server docs and orphan child Profile/Thickness panes (`suprem_viewer/webapp/static/js/panes/structure2d.js:211-242`)**
  - If an earlier `moveCut()`'s `load()` returns `false`, it returns without calling `this.ws.releaseDoc(old)`; the later `moveCut()` then fails `p.doc.id === old.id` and permanently detaches child panes still on the original doc.
  - **Fix:** Call `this.ws.releaseDoc(old)` when `load()` returns `false`; match child panes by `p.source === this && p.fetch`, updating `p.doc = this.doc` and releasing each child's previous doc.
- [x] **F3 (MEDIUM) — `Doc3D._plane()` clamps all out-of-bounds positions into the mesh (`suprem_viewer/webapp/model.py:678-680`)**
  - `min(max(float(value), lo + 2*eps), hi - 2*eps)` silently slices out-of-bounds positions (`-100`, `999`) at the boundary, and lets `value = Infinity` reach `json.dumps(..., allow_nan=False)` (HTTP 500).
  - **Fix:** Raise `ValueError` on non-finite `value` and only nudge inward when `abs(v - lo) <= 2*eps` or `abs(v - hi) <= 2*eps`.
- [x] **F4 (MEDIUM) — `Store._new_id()` race without `self.lock` (`suprem_viewer/webapp/model.py:876-878, 923-950`)**
  - Acquire `self.lock` inside `_new_id()` so concurrent `/api/open` or `/api/cut` requests cannot generate duplicate doc IDs.
- [x] **F5 (MEDIUM) — `user_token()` mismatch when `TOKEN_FILE` is unwritable (`suprem_viewer/webapp/server.py:59-77, 437, 486-494`)**
  - If `~/.cache/open_tcad` is unwritable (e.g., read-only `$HOME` in Docker), each `user_token()` call generates a new random token so `App.token` and `page_url()` disagree (all API calls `403`).
  - **Fix:** Cache the in-process token in a module global, create `TOKEN_FILE` with `O_CREAT | O_EXCL` (re-reading on `FileExistsError`), and pass `app.token` into `page_url()`.
- [x] **F6 (LOW–MEDIUM) — Remaining frontend lifecycle / input guards:**
  - `structure3d.js:37-70`: Add `if (this._destroyed) return;` after `await api.bin("scene", ...)` and before `_applyClip()`.
  - `structure2d.js:54-58`: Re-check `seq !== this._loadSeq || this._destroyed` after `await this.apply()`.
  - `chart.js:114-120`: Add `if (this.destroyed) return;` and `if (W && H) fitCanvas(this.c, W, H);` at the start of `_draw()`.
  - `view2d.js:496-497`: Clamp wheel zoom exponent to `[-2, 2]` (matching `view3d.js:706`).
- [x] **F7 (LOW) — Minor backend & security hardening:**
  - `server.py:368`: Reject `Origin: null` (remove `origin != "null"`).
  - `server.py:487` & `api.js:6-15`: Prefer `#t=<token>` (URL fragment) over `?t=<token>` so the token is never logged in HTTP request lines (`OPEN_TCAD_VIEWER_LOG=1`).
  - `server.py:329-331` & `webgl_3d.py:1003-1005`: Verify `u.netloc == host_header and u.username is None and not u.path and not u.query and not u.fragment` in `_host_ok` / `_loopback_host_ok`.
  - `server.py:125-139`: Convert `np.bool_` in `_clean()` / `_json_default()`; guard `not np.isfinite(p).all()` in `Doc3D.probe()` (`model.py:827`); capture `_stamp(path)` before `_read(path)` in `Store.open()` (`model.py:920-924`).

### Re-audit results (2026-12-16)

All F1–F7 done. `test_viewer_web.py`: 30 passed (6 new tests; 5 of them fail on `3746d03`). Headless Chrome: full pane run, no console exceptions, no WebGL errors.

- **F1** Implemented differently from the suggested fix, to keep "nearest surface only". Each see-through region writes its nearest-surface depth into its own offscreen `DEPTH_COMPONENT32F` texture. The colour pass discards fragments behind that depth and tests against the opaque-only main depth buffer. Regions × mirror copies are sorted back to front together; caps are drawn per copy. Screenshot check: with oxide and poly see-through and mirror on, the cut plane at x = 5 is hidden behind the oxide in `3746d03` and shows through after the fix. A first version raised INVALID_OPERATION on its first frame: the depth texture had been created on texture unit 0, which replaced the colour map and formed a feedback loop. It is now created on unit 1.
- **F2** Superseded or failed loads release their old doc. Child panes are matched by `source` and moved from whichever earlier cut they were on. A superseded load no longer reports "document … is not open". CDP check with a delayed first `/api/scene`: in `3746d03` the profile stays on d5, which is never closed; after the fix it follows d10, and d8 and d9 are closed.
- **F3** Non-finite positions raise an error. Positions more than 1e-6 × extent outside the structure raise "outside the structure" (HTTP 400). Positions on an end face are moved just inside.
- **F4** `_new_id` takes the store lock. The thread test passes on the old code as well (the GIL makes the race rare), so it does not prove the fix.
- **F5** The token is cached per process and the file is created with `O_EXCL`; the winner's token is read back. `launch()` passes `app.token` to `page_url`.
- **F6** As suggested. Also: the 3D pane no longer reports errors after it is closed.
- **F7** `Origin: null` is rejected. The token now goes in the URL fragment (`#t=`); the page still accepts `?t=` from older launchers. With `OPEN_TCAD_VIEWER_LOG=1`, the request log shows `GET /` without the token. Host checks are strict (`_authority_ok`), and the same rule is in `webgl_3d._loopback_host_ok`. `np.bool_` is handled in JSON, the probe returns nothing for NaN, and the file stamp is taken before the read.
