"""process3d device mesh: the gate dielectric keeps its thickness across staircase steps."""
import numpy as np

from process3d import device as dv


def _stack(ye, si_top, tox):
    """Columns (nx, nz) of poly / oxide / silicon boxes on the y lines `ye` (y downward)."""
    ym = 0.5 * (ye[1:] + ye[:-1])
    nx, nz = si_top.shape
    mat = np.full((nx, len(ym), nz), "", dtype=object)
    for i in range(nx):
        for k in range(nz):
            mat[i, ym > si_top[i, k], k] = "silicon"
            mat[i, (ym <= si_top[i, k]) & (ym > si_top[i, k] - tox[i, k]), k] = "oxide"
            mat[i, ym <= si_top[i, k] - tox[i, k], k] = "poly"
    return mat


def _min_gap(mat, ye):
    """Smallest vertical distance from a poly box's lower face to silicon in its own or
    any neighbour column (the staircase corner distance)."""
    nx, ny, nz = mat.shape
    best = np.inf
    for i in range(nx):
        for k in range(nz):
            jp = np.nonzero(mat[i, :, k] == "poly")[0]
            if not len(jp):
                continue
            low = ye[jp[-1] + 1]
            for n in range(max(i - 1, 0), min(i + 2, nx)):
                for m in range(max(k - 1, 0), min(k + 2, nz)):
                    js = np.nonzero(mat[n, :, m] == "silicon")[0]
                    if len(js):
                        best = min(best, ye[js[0]] - low)
    return best


def test_step_keeps_gate_oxide():
    ye = np.round(np.arange(0.10, 0.20 + 1e-9, 0.0005), 6)
    # silicon surface steps down by 9 nm between z columns 1 and 2 (LOCOS edge staircase)
    si_top = np.array([[0.140, 0.140, 0.149, 0.149]] * 3)
    tox = np.array([[0.0085, 0.0085, 0.0100, 0.0100]] * 3)
    mat = _stack(ye, si_top, tox)
    assert _min_gap(mat, ye) < 0.002            # the artefact: ~1 nm across the step
    n = dv._gate_clearance(mat, ye, "poly", "silicon", "oxide")
    assert n > 0
    assert _min_gap(mat, ye) >= 0.0085 - 1e-9   # never thinner than the thinner side
    # columns away from the step keep their own gate oxide
    for k, t in ((0, 0.0085), (3, 0.0100)):
        jp = np.nonzero(mat[1, :, k] == "poly")[0]
        assert abs((si_top[1, k] - ye[jp[-1] + 1]) - t) < 1e-9


def test_flat_gate_unchanged():
    ye = np.round(np.arange(0.10, 0.20 + 1e-9, 0.0005), 6)
    si_top = np.full((3, 3), 0.140)
    tox = np.full((3, 3), 0.0080)
    mat = _stack(ye, si_top, tox)
    before = mat.copy()
    assert dv._gate_clearance(mat, ye, "poly", "silicon", "oxide") == 0
    assert (mat == before).all()


def _two_column_state(top0=0.15, top1=0.25, b0=3e17, b1=1e16, ox=(0.05, 0.15)):
    from process3d import masks as mk
    xe = np.array([0.0, 1.0])
    ze = np.array([0.0, 1.0, 2.0])
    y_bottom = 3.0
    T_si = np.array([[y_bottom - top0, y_bottom - top1]])
    T_ox = np.array([list(ox)])
    state = dict(xe=xe, ze=ze, y_bottom=y_bottom, layer_material=["silicon", "oxide"],
                 layer_T=np.stack([T_si, T_ox]))
    col, y0, y1, layer, start, B = [], [], [], [], [0], []
    for c, (top, b) in enumerate(((top0, b0), (top1, b1))):
        edges = np.linspace(top, y_bottom, 60)
        y0 += list(edges[:-1]); y1 += list(edges[1:]); layer += [0] * 59
        col += [c] * 59; B += [b] * 59; start.append(start[-1] + 59)
    state.update(col=np.array(col), y0=np.array(y0), y1=np.array(y1), layer=np.array(layer),
                 start=np.array(start), fields={"boron": np.array(B)})
    lay = mk.Layout3D.__new__(mk.Layout3D)
    lay.polygons = {"ACTIVE": [np.array([[0, 0], [1, 0], [1, 2], [0, 2]], float)]}
    lay.labels = {}
    return state, lay


def test_follow_surface_is_one_level_without_walls():
    """Surface following: the silicon top is a single mesh level in every column, its
    nodes sit at the column heights (shared node column: the mean), no silicon box
    reaches above that level, and the node levels never cross."""
    state, lay = _two_column_state()
    dev = dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05), log=lambda *a: None)
    assert dev.yn is not None
    js = [int(np.argmax(dev.material[0, :, k] == "silicon")) for k in range(2)]
    assert js[0] == js[1]                                   # one level: no wall
    j = js[0]
    Y = dev.yn
    assert np.allclose(Y[:, j, 0], 0.15) and np.allclose(Y[:, j, 2], 0.25)
    assert np.allclose(Y[:, j, 1], 0.20)                    # shared node column: the mean
    assert np.all(np.diff(Y, axis=1) > 0)
    # oxide keeps each column's thickness above its own surface (0.05 / 0.15 um)
    # (physical thickness at the column's own outer node column, to the y-line resolution)
    for k, kn, t in ((0, 0, 0.05), (1, 2, 0.15)):
        jo = np.nonzero(dev.material[0, :, k] == "oxide")[0]
        assert abs((Y[0, j, kn] - Y[0, jo[0], kn]) - t) < 0.021


def test_follow_doping_in_own_surface_frame():
    """Each column's doping is sampled relative to its own surface, so the surface nodes
    of a column interior carry that column's surface doping."""
    state, lay = _two_column_state()
    dev = dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05), log=lambda *a: None)
    j = int(np.argmax(dev.material[0, :, 0] == "silicon"))
    acc = dev.acceptor["silicon"]
    assert np.allclose(acc[:, j, 0], 3e17, rtol=1e-6)
    assert np.allclose(acc[:, j, 2], 1e16, rtol=1e-6)
    assert np.allclose(acc[:, j, 1], 0.5 * (3e17 + 1e16), rtol=1e-6)


def test_step_node_doping_from_own_silicon():
    """At a silicon step, nodes on the wall of the higher column take that column's
    doping only (the lower neighbour has no silicon at that height)."""
    from process3d import masks as mk
    xe = np.array([0.0, 1.0])
    ze = np.array([0.0, 1.0, 2.0])
    # layers bottom-up: silicon, oxide; column 0 silicon top 0.15, column 1 top 0.25 (y down)
    y_bottom = 3.0
    T_si = np.array([[y_bottom - 0.15, y_bottom - 0.25]])
    T_ox = np.array([[0.05, 0.15]])
    state = dict(xe=xe, ze=ze, y_bottom=y_bottom, layer_material=["silicon", "oxide"],
                 layer_T=np.stack([T_si, T_ox]))
    # per-column 1D cells: silicon only, uniform boron 3e17 (col 0) and 1e16 (col 1)
    col, y0, y1, layer, start, B = [], [], [], [], [0], []
    for c, (top, b) in enumerate(((0.15, 3e17), (0.25, 1e16))):
        edges = np.linspace(top, y_bottom, 60)
        y0 += list(edges[:-1]); y1 += list(edges[1:]); layer += [0] * 59
        col += [c] * 59; B += [b] * 59; start.append(start[-1] + 59)
    state.update(col=np.array(col), y0=np.array(y0), y1=np.array(y1), layer=np.array(layer),
                 start=np.array(start), fields={"boron": np.array(B)})
    lay = mk.Layout3D.__new__(mk.Layout3D)
    lay.polygons = {"ACTIVE": [np.array([[0, 0], [1, 0], [1, 2], [0, 2]], float)]}
    lay.labels = {}
    dev = dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05, follow=False),
                   log=lambda *a: None)
    acc = dev.acceptor["silicon"]
    # wall nodes: below column 0's meshed silicon top, above column 1's
    top0 = dev.ye[np.argmax(dev.material[0, :, 0] == "silicon")]
    top1 = dev.ye[np.argmax(dev.material[0, :, 1] == "silicon")]
    j_wall = [j for j, y in enumerate(dev.ye) if top0 + 1e-9 < y < top1 - 1e-9]
    assert j_wall, "y lines on the step wall"
    # middle z node column (k = 1) is shared by both columns: on the wall only column 0 has silicon
    assert np.allclose(acc[:, j_wall, 1], 3e17, rtol=1e-6)


# ------------------------------------------------------------- audit 2026-12-16
def _state_from_columns(cols, xe=(0.0, 1.0), ze=(0.0, 1.0, 2.0), y_bottom=3.0):
    """cols: per z column, list of (material, thickness, {species: conc}) bottom-up."""
    from process3d import masks as mk
    xe, ze = np.array(xe), np.array(ze)
    nl = len(cols[0])
    T = np.zeros((nl, 1, len(cols)))
    for k, c in enumerate(cols):
        for L, (_, t, _) in enumerate(c):
            T[L, 0, k] = t
    mats = [m for m, _, _ in cols[0]]
    species = sorted({s for c in cols for _, _, d in c for s in d})
    col, y0, y1, layer, start = [], [], [], [], [0]
    F = {s: [] for s in species}
    for k, c in enumerate(cols):
        y = y_bottom
        cells = []
        for L, (m, t, d) in enumerate(c):
            if t <= 0:
                continue
            edges = np.linspace(y - t, y, max(3, int(t / 0.01)) + 1)
            cells.append((edges, L, d))
            y -= t
        for edges, L, d in reversed(cells):                   # top first
            n = len(edges) - 1
            y0 += list(edges[:-1]); y1 += list(edges[1:]); layer += [L] * n; col += [k] * n
            for s in species:
                F[s] += [d.get(s, 0.0)] * n
        start.append(len(col))
    state = dict(xe=xe, ze=ze, y_bottom=y_bottom, layer_material=mats, layer_T=T,
                 col=np.array(col), y0=np.array(y0), y1=np.array(y1), layer=np.array(layer),
                 start=np.array(start), fields={s: np.array(v) for s, v in F.items()})
    lay = mk.Layout3D.__new__(mk.Layout3D)
    lay.polygons = {"ACTIVE": [np.array([[0, 0], [1, 0], [1, 2], [0, 2]], float)]}
    lay.labels = {}
    return state, lay


def test_soi_buried_silicon_keeps_its_height():
    """Surface following snaps only the top silicon onto the reference level; the
    substrate under the buried oxide keeps its own height (audit P1.3: it was snapped
    too, collapsing the BOX)."""
    B = {"boron": 1e16}
    cols = [[("silicon", 2.75, B), ("oxide", 0.10, {}), ("silicon", 0.05, B), ("oxide", 0.01, {})],
            [("silicon", 2.75, B), ("oxide", 0.10, {}), ("silicon", 0.06, B), ("oxide", 0.01, {})]]
    state, lay = _state_from_columns(cols)
    dev = dv.build(state, lay, dv.DeviceSpec(depth=0.4, h_bulk=0.02), log=lambda *a: None)
    Y = dev.node_y()
    for k in range(2):
        col = dev.material[0, :, k]
        box = np.nonzero(col == "oxide")[0]
        box = box[box > np.argmax(col == "silicon")]           # the buried oxide
        assert len(box), "buried oxide kept"
        t = Y[0, box[-1] + 1, k] - Y[0, box[0], k]
        assert abs(t - 0.10) < 0.021, t


def test_depth_beyond_wafer_keeps_body_contact():
    """depth larger than the simulated wafer: the mesh stops at the wafer bottom and the
    body contact still has faces (audit P1.5)."""
    state, lay = _two_column_state()
    dev = dv.build(state, lay, dv.DeviceSpec(depth=10.0, h_bulk=0.2), log=lambda *a: None)
    assert dev.ye[-1] <= 3.0 + 1e-9
    assert dev.contacts.get("body")


def test_empty_active_falls_back_to_silicon():
    state, lay = _two_column_state()
    lay.polygons = {"ACTIVE": []}
    dev = dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05), log=lambda *a: None)
    assert (dev.material == "silicon").any()


def test_acceptor_only_equals_with_zero_donor():
    """Node doping must not depend on whether a donor field exists (audit P1.2: without
    donors, NaN acceptor samples were averaged in as 0)."""
    state, lay = _two_column_state()
    spec = dv.DeviceSpec(depth=0.5, h_bulk=0.05)
    a = dv.build(state, lay, spec, log=lambda *a: None).acceptor["silicon"]
    state["fields"]["phosphorus"] = np.zeros_like(state["fields"]["boron"])
    b = dv.build(state, lay, spec, log=lambda *a: None).acceptor["silicon"]
    assert np.allclose(a, b)


def test_tif3d_writer_checks_and_orients(tmp_path):
    from process3d import tif3d as T
    pts = T.tensor_nodes([0.0, 1.0], [0.0, 1.0], [0.0, 1.0])
    prisms = T.box_prisms(1, 1, 1)
    bad = prisms[:, [0, 2, 1, 3, 5, 4]]                       # every prism inverted
    fixed = T.orient_prisms(pts, bad)
    p0, p1, p2, p3 = (pts[fixed[:, k]] for k in range(4))
    assert (np.einsum("ij,ij->i", np.cross(p1 - p0, p2 - p0), p3 - p0) > 0).all()
    import pytest
    with pytest.raises(ValueError):
        T.write_tif3d(tmp_path / "a.tif3d", pts, ["silicon"], prisms=prisms)   # no regions
    with pytest.raises(ValueError):
        T.write_tif3d(tmp_path / "b.tif3d", pts, ["silicon"], tets=T.kuhn_tets(1, 1, 1),
                      tet_region=[0, 0])
    info = T.write_tif3d(tmp_path / "c.tif3d", pts, ["silicon"], prisms=bad,
                         prism_region=np.zeros(len(bad), int))
    assert info["prisms"] == 2
    text = (tmp_path / "c.tif3d").read_text()
    assert sum(line.startswith("p ") for line in text.splitlines()) == 2


def test_genius_deck_truncation_choice(tmp_path):
    for elements, choice, want in (("kuhn", "auto", "Truncation=no"), ("hybrid", "auto", None),
                                   ("prism", "auto", None), ("hybrid", "no", "Truncation=no")):
        dv.write_genius_deck(tmp_path / "d.inp", "d.tif3d", ["silicon", "oxide"], ["gate", "body"],
                             truncation=dv._truncation(choice, elements))
        text = (tmp_path / "d.inp").read_text()
        assert (want in text) if want else ("Truncation" not in text)


def test_export_hexes_have_positive_jacobian(tmp_path):
    """VTK hexahedron: face 0-1-2-3 wound toward face 4-5-6-7 (audit P1.7: inverted)."""
    from process3d import export as ex
    c = ex._CORNERS.astype(float)
    n = np.cross(c[1] - c[0], c[3] - c[0])
    assert np.dot(n, c[4] - c[0]) > 0
    ex.write_hex_vtu(tmp_path / "h.vtu", np.array([[0, 1, 0, 2, 0, 3]]), ["silicon"])


def test_deck_interfaces_body_and_zero_vds(tmp_path):
    mat = np.full((2, 3, 1), "", dtype=object)
    mat[:, 0, :] = "poly"
    mat[:, 1, :] = "oxide"
    mat[:, 2, :] = "silicon"
    pairs = dv.interfaces(mat)
    assert pairs == [("poly", "oxide"), ("silicon", "oxide")]
    dv.write_genius_deck(tmp_path / "d.inp", "d.tif3d", ["silicon", "oxide", "nitride", "poly"],
                         ["gate", "substrate", "drain"], interfaces=pairs, body="substrate",
                         contact_res=100.0, vds=0.0)
    text = (tmp_path / "d.inp").read_text()
    assert "nitride" not in text                              # no interface it does not have
    assert "Model=IALM\n" in text                             # Genius' own scattering charge
    dv.write_genius_deck(tmp_path / "n.inp", "d.tif3d", ["silicon", "oxide"], ["gate", "body"], nint=3e11)
    assert "Model=IALM real<NINT>=3e+11\n" in (tmp_path / "n.inp").read_text()
    assert "ID=substrate Res=0" in text and "ID=drain Res=100" in text
    assert "prebias" not in text                              # vds = 0: no drain step


def test_fill_nearest_by_depth():
    """Graded y lines: the nearest sampled node by depth, not by index (audit P2.14)."""
    ye = np.array([0.0, 0.001, 0.002, 0.003, 0.5])
    arr = np.array([1.0, 0.0, 0.0, 0.0, 5.0]).reshape(1, 5, 1)
    ok = np.array([True, False, False, False, True]).reshape(1, 5, 1)
    dv._fill_nearest_y(arr, ok, ye)
    assert arr.ravel().tolist() == [1.0, 1.0, 1.0, 1.0, 5.0]


def test_undoped_semiconductor_gets_node_records(tmp_path):
    mat = np.full((1, 2, 1), "", dtype=object)
    mat[0, 0, 0] = "poly"
    mat[0, 1, 0] = "silicon"
    z = np.zeros((2, 3, 2))
    dev = dv.DeviceMesh(np.array([0.0, 1.0]), np.array([0.0, 0.1, 0.2]), np.array([0.0, 1.0]),
                        mat, {"silicon": z}, {"silicon": z + 1e16})
    dv.write_tif3d(dev, tmp_path / "u.tif3d")
    recs = [l.split() for l in (tmp_path / "u.tif3d").read_text().splitlines() if l.startswith("n ")]
    regions = {l.split()[3]: l.split()[1] for l in (tmp_path / "u.tif3d").read_text().splitlines()
               if l.startswith("r ")}
    assert any(r[2] == regions["poly"] for r in recs)


# ------------------------------------------------------------- audit 2026-12-17
def test_half_z_symmetric_and_asymmetric():
    """--half-z keeps the lower half of a mirror-symmetric window and refuses an
    asymmetric one (the L=0.4 um UCB device: tilted implants, 1.4 dex at the surface)."""
    import pytest
    B, P = {"boron": 1e16}, {"boron": 1e16, "phosphorus": 1e19}
    sym = [[("silicon", 2.85, B), ("oxide", 0.01, {})],
           [("silicon", 2.85, P), ("oxide", 0.01, {})],
           [("silicon", 2.85, P), ("oxide", 0.01, {})],
           [("silicon", 2.85, B), ("oxide", 0.01, {})]]
    ze = (0.0, 1.0, 2.0, 3.0, 4.0)
    state, lay = _state_from_columns(sym, ze=ze)
    lay.polygons = {"ACTIVE": [np.array([[0, 0], [1, 0], [1, 4], [0, 4]], float)]}
    dev = dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05, half_z=True), log=lambda *a: None)
    assert np.allclose(dev.ze, [0.0, 1.0, 2.0])
    assert any(n.startswith("half device") for n in dev.notes)
    asym = [list(c) for c in sym]
    asym[3] = [("silicon", 2.85, P), ("oxide", 0.01, {})]
    state, lay = _state_from_columns(asym, ze=ze)
    with pytest.raises(ValueError, match="not mirror symmetric"):
        dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05, half_z=True), log=lambda *a: None)


def test_top_cap_cuts_stack():
    """--top-cap removes everything higher than the cap above the active silicon."""
    B = {"boron": 1e16}
    cols = [[("silicon", 2.75, B), ("oxide", 0.3, {})], [("silicon", 2.75, B), ("oxide", 0.3, {})]]
    state, lay = _state_from_columns(cols)
    dev = dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05, top_cap=0.1), log=lambda *a: None)
    Y = dev.node_y()
    filled = dev.material != ""
    top = min(Y[0, np.argmax(filled[0, :, k]), k] for k in range(2))
    assert abs((3.0 - 2.75) - top - 0.1) < 1e-6, top


def _sym4(top=None):
    B, P = {"boron": 1e16}, {"boron": 1e16, "phosphorus": 1e19}
    return [[("silicon", 2.85, B), ("oxide", 0.01, {})],
            [("silicon", 2.85, P), ("oxide", 0.01, {})],
            [("silicon", 2.85, P), ("oxide", 0.01, {})],
            [("silicon", 2.85, B), ("oxide", 0.01, {})]]


def test_half_z_needs_a_centre_edge_and_two_columns():
    """--half-z refuses a window whose centre is not a column edge or that has one column
    (it cut off-centre and still doubled the contact resistance; audit MF2)."""
    import pytest
    c = [("silicon", 2.85, {"boron": 1e16}), ("oxide", 0.01, {})]
    state, lay = _state_from_columns([c, c, c], ze=(0.0, 1.0, 2.0, 3.0))
    with pytest.raises(ValueError, match="not a column edge"):
        dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05, half_z=True), log=lambda *a: None)
    state, lay = _state_from_columns([c], ze=(0.0, 1.0))
    with pytest.raises(ValueError, match="fewer than two"):
        dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05, half_z=True), log=lambda *a: None)


def test_half_z_compares_doping_type():
    """n and p surfaces of the same magnitude are not mirror images (audit MF3)."""
    import pytest
    cols = _sym4()
    cols[0] = [("silicon", 2.85, {"boron": 1e19}), ("oxide", 0.01, {})]
    cols[3] = [("silicon", 2.85, {"phosphorus": 1e19}), ("oxide", 0.01, {})]
    state, lay = _state_from_columns(cols, ze=(0.0, 1.0, 2.0, 3.0, 4.0))
    lay.polygons = {"ACTIVE": [np.array([[0, 0], [1, 0], [1, 4], [0, 4]], float)]}
    with pytest.raises(ValueError, match="not mirror symmetric"):
        dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05, half_z=True), log=lambda *a: None)


def test_half_z_refuses_contact_on_the_cut_half():
    """A contact only on the cut-away half, or not mirrored, is refused (audit MF4)."""
    import pytest
    for zs, msg in (((3.0, 4.0), "cut-away half"), ((0.0, 1.0), "not mirror symmetric")):
        state, lay = _state_from_columns(_sym4(), ze=(0.0, 1.0, 2.0, 3.0, 4.0))
        lay.polygons = {"ACTIVE": [np.array([[0, 0], [1, 0], [1, 4], [0, 4]], float)],
                        "CONTACT": [np.array([[0.2, zs[0]], [0.8, zs[0]], [0.8, zs[1]], [0.2, zs[1]]], float)]}
        lay.labels = {"drain": ("CONTACT", (0.5, 0.5 * (zs[0] + zs[1])))}
        with pytest.raises(ValueError, match=msg):
            dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05, half_z=True), log=lambda *a: None)


def _gate_over_locos():
    """col 0: gate oxide + poly on the channel; col 1: poly on 0.5 um field oxide."""
    B = {"boron": 1e16}
    cols = [[("silicon", 2.79, B), ("oxide", 0.01, {}), ("poly", 0.2, {"phosphorus": 1e20})],
            [("silicon", 2.79, B), ("oxide", 0.5, {}), ("poly", 0.2, {"phosphorus": 1e20})]]
    state, lay = _state_from_columns(cols)
    lay.polygons = {"ACTIVE": [np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)],
                    "POLY": [np.array([[0, 0], [1, 0], [1, 2], [0, 2]], float)],
                    "CONTACT": [np.array([[0.2, 1.2], [0.8, 1.2], [0.8, 1.8], [0.2, 1.8]], float)]}
    lay.labels = {"gate": ("POLY", (0.5, 1.5))}
    return state, lay


def test_top_cap_validation():
    """top_cap must be > 0 and must leave some poly (audit MF5)."""
    import pytest
    state, lay = _gate_over_locos()
    for cap, msg in ((0.0, "must be > 0"), (-0.1, "must be > 0"), (0.005, "removes all the poly")):
        with pytest.raises(ValueError, match=msg):
            dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05, top_cap=cap), log=lambda *a: None)


def test_top_cap_gate_pad_over_locos_falls_back_to_poly():
    """The gate opening sits over field oxide that the cap cuts down to oxide: the gate
    contact goes on the exposed (cut) poly top instead of vanishing (audit MF5)."""
    state, lay = _gate_over_locos()
    dev = dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05, top_cap=0.1), log=lambda *a: None)
    assert "gate" in dev.contacts, dev.notes
    assert all(dev.material[i, j, k] == "poly" and k == 0 for i, j, k, _ in dev.contacts["gate"])
    assert any("exposed top of its conductor" in n for n in dev.notes)
    # without the cap the opening has poly under it: no fallback
    dev = dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05), log=lambda *a: None)
    assert all(k == 1 for _, _, k, _ in dev.contacts["gate"])


def test_top_cap_without_active_or_follow():
    """No active area and follow off: the cap is measured from the silicon surface, not NaN
    (audit MF6)."""
    c = [("silicon", 2.75, {"boron": 1e16}), ("oxide", 0.3, {})]
    state, lay = _state_from_columns([c, c])
    lay.polygons = {}
    dev = dv.build(state, lay, dv.DeviceSpec(depth=0.5, h_bulk=0.05, top_cap=0.1, follow=False),
                   log=lambda *a: None)
    Y = dev.node_y()
    top = Y[0, np.argmax((dev.material != "")[0, :, 0]), 0]
    assert abs((3.0 - 2.75) - top - 0.1) < 1e-6, top


def test_doping_is_not_interpolated_across_a_gap():
    """Silicon at 2e21 over oxide over silicon at 1e15: each side keeps its own doping up to its surface."""
    y = np.arange(0.0, 0.05, 0.001)
    silicon = (y < 0.0199) | (y > 0.0299)
    cell = np.nonzero(silicon)[0]
    state = dict(col=np.zeros(cell.size, int), y0=y[cell], y1=y[cell] + 0.001, start=np.array([0, cell.size]),
                 layer=(y[cell] < 0.025).astype(int), layer_material=["silicon", "silicon"],
                 fields={"phosphorus": np.where(y[cell] < 0.025, 2e21, 1e15)})
    prof = dv._profiles(state)[0][0]["silicon"]
    v = dv._sample(prof, np.array([0.0195, 0.02, 0.024, 0.026, 0.03, 0.0305]), 0.005)["phosphorus"]
    assert np.allclose(v, [2e21] * 3 + [1e15] * 3)


def test_half_z_ignores_rounding_dust():
    """1e8 cm^-3 of boron on one side only is no asymmetry; 1e16 is."""
    import pytest
    for boron in (1e8, 1e16):
        n = {"phosphorus": 2e20, "boron": 0.0}
        cols = [[("silicon", 2.85, {**n, "boron": boron} if k == 3 else n), ("oxide", 0.01, {})] for k in range(4)]
        state, lay = _state_from_columns(cols, ze=(0.0, 1.0, 2.0, 3.0, 4.0))
        lay.polygons = {"ACTIVE": [np.array([[0, 0], [1, 0], [1, 4], [0, 4]], float)]}
        spec = dv.DeviceSpec(depth=0.5, h_bulk=0.05, half_z=True)
        if boron > 1e13:
            with pytest.raises(ValueError, match="not mirror symmetric"):
                dv.build(state, lay, spec, log=lambda *a: None)
        else:
            dv.build(state, lay, spec, log=lambda *a: None)


def test_mesh_ending_in_a_raised_drain_is_reported():
    """A raised 2e20 region beside a 2e18 substrate: a depth that stops inside it warns, a deeper one does not."""
    p, n = {"boron": 2e18, "phosphorus": 0.0}, {"boron": 0.0, "phosphorus": 2e20}
    cols = [[("silicon", 2.0, p), ("silicon", 0.1, n), ("oxide", 0.01, {})],
            [("silicon", 2.0, p), ("silicon", 0.0, n), ("oxide", 0.11, {})]]
    state, lay = _state_from_columns(cols)
    for depth, warned in ((0.05, True), (0.4, False)):
        dev = dv.build(state, lay, dv.DeviceSpec(depth=depth, h_bulk=0.05, follow=False), log=lambda *a: None)
        assert dev.contacts["body"]
        assert any("mesh ends in heavily doped" in x for x in dev.notes) is warned, (depth, dev.notes)
