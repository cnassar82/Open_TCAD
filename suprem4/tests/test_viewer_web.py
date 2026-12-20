#!/usr/bin/env python3
"""Browser viewer (suprem_viewer/webapp): data model, 3D cuts and iso-surfaces, and the HTTP API."""
import json
import struct
import sys
import threading
import urllib.request
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "suprem_viewer" / "webapp"), str(ROOT / "suprem_viewer"), str(ROOT / "workbench")]
import model  # noqa: E402
import server  # noqa: E402
import suprem_viewer as sv  # noqa: E402
import viewer_3d as v3d  # noqa: E402


def hex_grid(n=2, regions=None, field=None):
    """n x n x n unit-cube hexes over [0, 1]^3 (VTK node order); regions(i, j, k) -> region id."""
    g = np.linspace(0, 1, n + 1)
    X, Y, Z = np.meshgrid(g, g, g, indexing="ij")
    pts = np.c_[X.ravel(), Y.ravel(), Z.ravel()]
    nid = lambda i, j, k: (i * (n + 1) + j) * (n + 1) + k
    hexes, regs = [], []
    for i in range(n):
        for j in range(n):
            for k in range(n):
                hexes.append([nid(i, j, k), nid(i + 1, j, k), nid(i + 1, j + 1, k), nid(i, j + 1, k),
                              nid(i, j, k + 1), nid(i + 1, j, k + 1), nid(i + 1, j + 1, k + 1), nid(i, j + 1, k + 1)])
                regs.append(regions(i, j, k) if regions else 0)
    rid = sorted(set(regs))
    s3d = v3d.Structure3D(path=Path("grid.vtu"), points=pts.astype(float),
                          tets=np.zeros((0, 4), np.int32), tet_regions=np.zeros(0, np.int32),
                          prisms=np.zeros((0, 6), np.int32), prism_regions=np.zeros(0, np.int32),
                          hexes=np.array(hexes, np.int32), hex_regions=np.array(regs, np.int32),
                          regions={r: sv.Region(r, 3 if r == 0 else 1, "Si" if r == 0 else "SiO2") for r in rid},
                          point_fields={"f": field(pts) if field else pts[:, 0] + 2 * pts[:, 1]}, cell_fields={})
    return model.Doc3D("d0", Path("grid.vtu"), s3d, "grid")


def tri_area(points, tris):
    P = points[tris]
    if P.shape[-1] == 2:
        return 0.5 * np.abs((P[:, 1, 0] - P[:, 0, 0]) * (P[:, 2, 1] - P[:, 0, 1])
                            - (P[:, 2, 0] - P[:, 0, 0]) * (P[:, 1, 1] - P[:, 0, 1])).sum()
    return 0.5 * np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1).sum()


@pytest.mark.parametrize("axis,value", [("x", 0.37), ("y", 0.5), ("z", 0.81)])
def test_cut_is_exact_and_interpolates_linear_fields(axis, value):
    doc = hex_grid(3)
    s2 = doc.slice(axis, value)
    assert tri_area(s2.points, s2.triangles) == pytest.approx(1.0, abs=1e-12)
    # the cut's own coordinates: x-cut -> (z, y), y-cut -> (x, z), z-cut -> (x, y)
    u, w = {"x": (2, 1), "y": (0, 2), "z": (0, 1)}[axis]
    xyz = np.zeros((len(s2.points), 3))
    xyz[:, {"x": 0, "y": 1, "z": 2}[axis]] = value
    xyz[:, u], xyz[:, w] = s2.points[:, 0], s2.points[:, 1]
    np.testing.assert_allclose(s2.point_fields["f"], xyz[:, 0] + 2 * xyz[:, 1], atol=1e-12)


def test_cut_matches_previous_slicer():
    doc = hex_grid(3, regions=lambda i, j, k: int(j == 2))
    old, _ = v3d.slice_plane(doc.s3d, "z", 0.42, sv.SupremStructure)
    new = doc.slice("z", 0.42)
    assert tri_area(new.points, new.triangles) == pytest.approx(tri_area(old.points, old.triangles), abs=1e-12)
    for r in (0, 1):
        a_new = tri_area(new.points, new.triangles[new.triangle_regions == r])
        a_old = tri_area(old.points, old.triangles[old.triangle_regions == r])
        assert a_new == pytest.approx(a_old, abs=1e-12)


def test_prism_split_conforms_across_shared_faces():
    rng = np.random.default_rng(3)
    # two right prisms on the triangles (0,1,2) and (1,3,2) of a unit square, random global numbering
    base = np.array([[0, 0], [1, 0], [0, 1], [1, 1]], float)
    perm = rng.permutation(8)
    pts = np.zeros((8, 3))
    for k in range(4):
        pts[perm[k]] = [base[k, 0], 0, base[k, 1]]
        pts[perm[k + 4]] = [base[k, 0], 1, base[k, 1]]
    prisms = np.array([[perm[0], perm[1], perm[2], perm[4], perm[5], perm[6]],
                       [perm[1], perm[3], perm[2], perm[5], perm[7], perm[6]]])
    tets = model.prism_tets(prisms).reshape(2, 3, 4)
    vol = lambda t: abs(np.linalg.det(np.c_[pts[t[1]] - pts[t[0]], pts[t[2]] - pts[t[0]], pts[t[3]] - pts[t[0]]])) / 6
    for p in range(2):
        assert sum(vol(t) for t in tets[p]) == pytest.approx(0.5, abs=1e-12)
    shared = {perm[1], perm[2], perm[5], perm[6]}
    faces = []
    for p in range(2):
        f = set()
        for t in tets[p]:
            for drop in range(4):
                tri = tuple(sorted(np.delete(t, drop)))
                if set(tri) <= shared:
                    f.add(tri)
        faces.append(f)
    assert faces[0] == faces[1] and len(faces[0]) == 2


def test_region_faces_outer_and_inner():
    doc = hex_grid(2)
    f = model.region_faces(doc.s3d)[0]
    assert len(f["outer"]) == 6 * 4 * 2          # 24 boundary quads
    assert len(f["inner"]) == 12 * 2             # 12 faces between cells
    two = hex_grid(2, regions=lambda i, j, k: int(i == 1))
    f2 = model.region_faces(two.s3d)
    # each half is 1 x 2 x 2 cells: 2*4 + 2*2 + 2*2 = 16 boundary quads (the shared interface counts for both)
    assert len(f2[0]["outer"]) == len(f2[1]["outer"]) == 16 * 2
    assert len(f2[0]["inner"]) == len(f2[1]["inner"]) == 4 * 2


def test_iso_surface_area():
    doc = hex_grid(3, field=lambda p: p[:, 0] - 0.4)
    out = doc.iso("f", 0.0, None)
    assert tri_area(out["positions"].astype(float), out["triangles"]) == pytest.approx(1.0, abs=1e-6)
    out = doc.iso("f", 0.3, None, "abs")         # |x - 0.4| = 0.3 -> x = 0.1 and x = 0.7
    assert tri_area(out["positions"].astype(float), out["triangles"]) == pytest.approx(2.0, abs=1e-6)


def two_material_2d():
    """Unit square: silicon below y = 0.5, oxide above (y down); SUPREM-style solutions per
    (node, material), with a jump of boron across the interface."""
    xs = np.linspace(0, 1, 5)
    ys = np.linspace(0, 1, 5)
    X, Y = np.meshgrid(xs, ys, indexing="ij")
    pts = np.c_[X.ravel(), Y.ravel()]
    nid = lambda i, j: i * 5 + j
    tris, regs = [], []
    for i in range(4):
        for j in range(4):
            a, b, c, d = nid(i, j), nid(i + 1, j), nid(i + 1, j + 1), nid(i, j + 1)
            r = 1 if ys[j] < 0.5 else 0
            tris += [[a, b, c], [a, c, d]]
            regs += [r, r]
    regions = {0: sv.Region(0, 3, "Silicon"), 1: sv.Region(1, 1, "Oxide")}
    sols = {}
    for n, (x, y) in enumerate(pts):
        if y >= 0.5 - 1e-12:
            sols[(n, 3)] = np.array([1e17 * (1 + x)])
        if y <= 0.5 + 1e-12:
            sols[(n, 1)] = np.array([1e15])
    s = sv.SupremStructure(path=Path("t.str"), points=pts, triangles=np.array(tris, np.int32),
                           triangle_regions=np.array(regs, np.int32), regions=regions,
                           solution_ids=[23], solution_names=["Boron"], solutions=sols)
    return model.Doc2D("d1", Path("t.str"), s, "t.str")


def test_corner_values_keep_each_material():
    doc = two_material_2d()
    corner, flat = doc.field("Boron")
    tri = doc.structure.triangles
    regs = doc.structure.triangle_regions
    on_interface = np.isclose(doc.structure.points[tri][..., 1], 0.5)
    assert (corner[(regs == 1)[:, None] & on_interface] == np.float32(1e15)).all()
    assert (corner[(regs == 0)[:, None] & on_interface] >= np.float32(1e17)).all()
    np.testing.assert_allclose(flat, corner.mean(1), rtol=1e-6)


def test_net_doping_counts_all_dopant_net_active_only_active():
    """An implant before its anneal: total phosphorus is there, almost none of it active.
    NetDoping (all dopant) shows it, NetActive (active dopant) does not."""
    doc = two_material_2d()
    s = doc.structure
    s.solution_names = ["Boron", "BoronActive", "Phosphorus", "PhosphorusActive"]
    s.solution_ids = [23, 24, 25, 26]
    s.solutions = {key: np.array([v[0], v[0], 1e18, 1e13]) for key, v in s.solutions.items()}
    assert "NetDoping" in s.fields and "NetActive" in s.fields
    silicon = s.triangle_regions == 0
    net = sv.scalar_values(s, "NetDoping")[silicon]
    active = sv.scalar_values(s, "NetActive")[silicon]
    assert (net > 7e17).all() and (active < 0).all()
    corner, _ = doc.field("NetDoping")
    assert (corner[silicon] > 7e17).all()
    corner, _ = doc.field("NetActive")
    assert (corner[silicon] < 0).all()
    kinds = {k["name"]: k for k in map(model.field_kind, ("NetDoping", "NetActive"))}
    assert kinds["NetDoping"]["signed"] and kinds["NetActive"]["signed"]
    assert kinds["NetActive"]["label"] == "Net active doping"
    # no active concentrations (an older or Genius-style file): no NetActive field
    plain = two_material_2d().structure
    assert "NetActive" not in plain.fields


def test_profile_and_thickness():
    doc = two_material_2d()
    pr = doc.profile(["Boron"], 0.3, 0.6, 0.3, 1.0, 9)
    np.testing.assert_allclose(pr["series"]["Boron"], 1.3e17, rtol=1e-6)
    pr = doc.profile(["Boron"], 0.3, 0.0, 0.3, 1.0, 11)
    assert pr["silicon_start"] == pytest.approx(0.5, abs=0.11)
    xs = np.array([0.0, 0.3, 1.0])
    new = sorted((r["x_um"], r["region"], r["top_y_um"], r["thickness_um"]) for r in doc.thickness(xs))
    old = sorted((r["x_um"], r["region"], r["top_y_um"], r["thickness_um"]) for r in sv.material_thickness_rows(doc.structure, xs))
    assert len(new) == len(old) == 6
    np.testing.assert_allclose(np.array(new), np.array(old), atol=1e-12)


def test_pack_unpack_layout():
    blob = server.pack({"a": 1}, {"x": np.arange(5, dtype=np.float64), "i": np.array([[1, 2, 3]], np.int64)})
    assert blob[:4] == b"OTV1"
    n = struct.unpack("<I", blob[4:8])[0]
    head = json.loads(blob[8:8 + n])
    assert (8 + n) % 8 == 0 and head["a"] == 1
    x = next(e for e in head["arrays"] if e["name"] == "x")
    assert x["dtype"] == "f32" and x["offset"] % 8 == 0
    vals = np.frombuffer(blob, np.float32, 5, 8 + n + x["offset"])
    np.testing.assert_array_equal(vals, np.arange(5))


@pytest.fixture()
def api():
    app = server.App(token="test-token-0123456789")
    doc3 = hex_grid(3, regions=lambda i, j, k: int(j == 2))
    doc3.id = "t3"
    app.store.docs["t3"] = doc3
    doc2 = two_material_2d()
    doc2.id = "t2"                                   # store-made ids are d1, d2, ...
    app.store.docs["t2"] = doc2
    httpd = server._Server(("127.0.0.1", 0), server.make_handler(app))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}/"

    def call(route, body=None, header=True, extra=None, raw=None):
        hdr = {"X-OTV": app.token} if header else {}
        hdr.update(extra or {})
        data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        req = urllib.request.Request(base + "api/" + route, data=data, headers=hdr,
                                     method="GET" if data is None else "POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            data = r.read()
            return json.loads(data) if r.headers.get("Content-Type") == "application/json" else data
    call.base = base
    yield call
    httpd.shutdown()
    httpd.server_close()


def test_api_end_to_end(api):
    with pytest.raises(urllib.error.HTTPError) as e:
        api("ping", header=False)
    assert e.value.code == 403
    assert b"Open TCAD Viewer" in urllib.request.urlopen(api.base, timeout=5).read()
    scene = api("scene?id=t3")
    assert scene[:4] == b"OTV1"
    cut = api("cut", {"id": "t3", "axis": "x", "value": 0.5})
    assert cut["kind"] == "2d" and cut["parent"] == "t3" and cut["cut"] == {"axis": "x", "value": 0.5}
    field = api(f"field?id={cut['id']}&name=f")
    n = struct.unpack("<I", field[4:8])[0]
    head = json.loads(field[8:8 + n])
    assert {a["name"] for a in head["arrays"]} == {"corner", "flat"}
    prof = api("profile", {"id": "t2", "fields": ["Boron"], "x0": 0.3, "y0": 0.6, "x1": 0.3, "y1": 1.0, "samples": 5})
    assert prof["series"]["Boron"] == pytest.approx([1.3e17] * 5, rel=1e-6)
    rows = api("thickness", {"id": "t2", "x0": 0.5, "x1": 0.5, "samples": 1})["rows"]
    assert sorted(r["thickness_um"] for r in rows) == pytest.approx([0.5, 0.5])
    sec = api("section?id=t3&axis=z&value=0.5")
    assert sec[:4] == b"OTV1"
    err = None
    try:
        api("scene?id=nope")
    except urllib.error.HTTPError as e:
        err = json.loads(e.read())
    assert "not open" in err["error"]


def test_cli_keeps_batch_options_and_tk():
    args = sv.parse_args(["x.str", "--tk"])
    assert args.tk and not args.no_browser


def http_error(fn):
    try:
        fn()
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")
    raise AssertionError("no HTTP error")


def test_api_security_and_validation(api):
    assert http_error(lambda: api("ping", header=False))[0] == 403
    assert http_error(lambda: api("ping", extra={"X-OTV": "1"}))[0] == 403            # the old fixed header
    assert http_error(lambda: api("ping", extra={"Host": "evil.example:80"}))[0] == 403  # DNS rebinding
    assert http_error(lambda: api("ping", extra={"Origin": "http://evil.example"}))[0] == 403
    assert api("ping", extra={"Origin": api.base.rstrip("/")})["ok"]
    assert http_error(lambda: api("profile", raw=b"[1, 2]",
                                  extra={"Content-Type": "application/json"}))[0] == 400   # not an object
    assert http_error(lambda: api("profile", raw=b"{", extra={"Content-Type": "application/json"}))[0] == 400
    code, err = http_error(lambda: api("iso?id=t2&name=Boron&level=0"))                # 2D doc for a 3D API
    assert code == 400 and "2d" in err["error"]
    code, err = http_error(lambda: api("profile", {"id": "t3", "fields": ["f"], "x0": 0, "y0": 0, "x1": 1, "y1": 1}))
    assert code == 400


def test_api_rejects_bad_content_length(api):
    import http.client
    host, port = api.base[len("http://"):].rstrip("/").split(":")
    for n, code in (("-5", 400), ("abc", 400), (str(64 << 20), 413)):
        c = http.client.HTTPConnection(host, int(port), timeout=5)
        c.putrequest("POST", "/api/profile")
        c.putheader("X-OTV", "test-token-0123456789")
        c.putheader("Content-Length", n)
        c.endheaders()
        r = c.getresponse()
        assert r.status == code, n
        c.close()


def test_api_curves_extract_overlay(api, tmp_path):
    f = tmp_path / "iv.csv"
    f.write_text("Vg,Id\n0,1e-12\n0.5,1e-9\n1.0,1e-6\n1.5,1e-5\n")
    cur = api(f"curves?path={f}")
    assert cur["names"] and cur["sources"]
    ov = api(f"overlay?path={f}")
    assert isinstance(ov["series"], list)


def test_pack_cleans_non_finite_header():
    blob = server.pack({"range": [float("nan"), float("inf")], "v": np.float32(np.nan)}, {})
    n = struct.unpack("<I", blob[4:8])[0]
    head = json.loads(blob[8:8 + n])
    assert head["range"] == [None, None] and head["v"] is None


def mixed_vtu_doc():
    """A tet and a hex in one file, with a boundary triangle between them in file order: cell data
    in file order must map to the right cells."""
    pts = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1],
                    [2, 0, 0], [2, 1, 0], [2, 0, 1]], float)
    hexes = np.array([[0, 1, 2, 3, 4, 5, 6, 7]])
    tets = np.array([[1, 8, 9, 10]])
    # file order: hex (cell 0), boundary triangle (cell 1), tet (cell 2)
    s3d = v3d.Structure3D(path=Path("m.vtu"), points=pts, tets=tets.astype(np.int32), tet_regions=np.zeros(1, np.int32),
                          prisms=np.zeros((0, 6), np.int32), prism_regions=np.zeros(0, np.int32),
                          hexes=hexes.astype(np.int32), hex_regions=np.zeros(1, np.int32),
                          regions={0: sv.Region(0, 3, "Si")}, point_fields={},
                          cell_fields={"c": np.array([1.0, 99.0, 5.0]), "g": np.array([np.nan, 0.0, 2.0])},
                          cell_index={"tets": np.array([2]), "prisms": np.zeros(0, int), "hexes": np.array([0])})
    return model.Doc3D("m", Path("m.vtu"), s3d, "m")


def test_cell_fields_follow_file_order_and_ignore_nan():
    doc = mixed_vtu_doc()
    v = doc.field("c")
    assert v[0] == 1.0 and v[8] == 5.0                     # hex-only node, tet-only node
    assert v[1] == pytest.approx(3.0)                       # shared by both cells: one vote each
    g = doc.field("g")
    assert g[1] == pytest.approx(2.0) and np.isnan(g[0])    # a NaN cell does not poison its nodes
    s2 = doc.slice("z", 0.5)
    assert "c" in s2.cell_fields and len(s2.cell_fields["c"]) == len(s2.triangles)
    xs = s2.points[s2.triangles].mean(1)[:, 0]
    np.testing.assert_array_equal(s2.cell_fields["c"], np.where(xs < 1, 1.0, 5.0))


def test_cut_net_doping_is_smooth():
    doc = hex_grid(2)
    doc.s3d.point_fields["Net Doping"] = doc.s3d.points[:, 0] * 1e17
    s2 = doc.slice("z", 0.5)
    d2 = model.Doc2D("c", Path("c"), s2, "c")
    assert "NetDoping" in d2.fields()
    corner, _ = d2.field("NetDoping")
    xc = s2.points[s2.triangles][..., 0]
    np.testing.assert_allclose(corner, xc * 1e17, rtol=1e-5, atol=1e10)   # nodal, not per triangle


def test_slice_at_both_ends():
    doc = hex_grid(2)
    for v in (0.0, 1.0):
        s2 = doc.slice("x", v)
        assert tri_area(s2.points, s2.triangles) == pytest.approx(1.0, abs=1e-9)


def column_mesh():
    """Two box columns of one region side by side with different depth cells (process3d)."""
    pts, hexes = [], []
    def box(x0, x1, y0, y1):
        base = len(pts)
        for (x, y, z) in ((x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0), (x0, y0, 1), (x1, y0, 1), (x1, y1, 1), (x0, y1, 1)):
            pts.append([x, y, z])
        hexes.append([base + k for k in range(8)])
    for y0, y1 in ((0, 0.5), (0.5, 1)):
        box(0, 1, y0, y1)
    for y0, y1 in ((0, 0.3), (0.3, 0.7), (0.7, 1)):
        box(1, 2, y0, y1)
    pts = np.array(pts, float)
    # merge coincident points (columns share their corner lines where the depths agree)
    key = np.round(pts * 1e6).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    hexes = inv.ravel()[np.array(hexes)]
    pts = pts[first]
    return v3d.Structure3D(path=Path("c.vtu"), points=pts, tets=np.zeros((0, 4), np.int32), tet_regions=np.zeros(0, np.int32),
                           prisms=np.zeros((0, 6), np.int32), prism_regions=np.zeros(0, np.int32),
                           hexes=hexes.astype(np.int32), hex_regions=np.zeros(len(hexes), np.int32),
                           regions={0: sv.Region(0, 3, "Si")}, point_fields={}, cell_fields={})


def test_region_faces_skip_walls_between_columns():
    s3d = column_mesh()
    f = model.region_faces(s3d)[0]
    P = s3d.points[f["outer"]]
    on_wall = (np.abs(P[:, :, 0] - 1) < 1e-9).all(1)        # the plane x = 1 between the columns
    assert not on_wall.any()
    assert tri_area(s3d.points, f["outer"]) == pytest.approx(2 * (2 * 1 + 2 * 1 + 1 * 1), abs=1e-9)


def test_probe_finds_thin_tets_and_signed_iso():
    # one long thin tet: its centroid is far from most of its volume
    pts = np.array([[0, 0, 0], [100, 0, 0], [0, 0.01, 0], [0, 0, 0.01]], float)
    s3d = v3d.Structure3D(path=Path("t.vtu"), points=pts, tets=np.array([[0, 1, 2, 3]], np.int32), tet_regions=np.zeros(1, np.int32),
                          prisms=np.zeros((0, 6), np.int32), prism_regions=np.zeros(0, np.int32),
                          hexes=np.zeros((0, 8), np.int32), hex_regions=np.zeros(0, np.int32),
                          regions={0: sv.Region(0, 3, "Si")}, point_fields={"f": pts[:, 0]}, cell_fields={})
    doc = model.Doc3D("t", Path("t.vtu"), s3d, "t")
    hit = doc.probe(90.0, 0.0005, 0.0005)
    assert hit is not None and hit["values"]["f"] == pytest.approx(90.0, rel=1e-6)
    assert doc.probe(90.0, 0.5, 0.5) is None
    g = hex_grid(3, field=lambda p: (p[:, 0] - 0.5) * 2e17)
    out = g.iso("f", 16.0, None, "signed")                  # f = +1e16 -> x = 0.55
    assert tri_area(out["positions"].astype(float), out["triangles"]) == pytest.approx(1.0, abs=1e-6)
    with pytest.raises(ValueError):
        g.iso("f", 0.0, None, "nope")
    z = hex_grid(2, field=lambda p: p[:, 0] - 0.5)          # nodes exactly on the level
    out = z.iso("f", 0.0, None)
    A = out["positions"][out["triangles"]].astype(float)
    assert (np.linalg.norm(np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]), axis=1) > 0).all()
    assert tri_area(out["positions"].astype(float), out["triangles"]) == pytest.approx(1.0, abs=1e-5)


def test_store_reloads_changed_file(tmp_path):
    f = tmp_path / "a.csv"
    f.write_text("V,I\n0,1\n")
    st = model.Store()
    a = st.open(f)
    assert st.open(f) is a
    import os, time
    f.write_text("V,I\n0,1\n1,2\n")
    os.utime(f, ns=(time.time_ns(), time.time_ns() + 10**9))
    b = st.open(f)
    assert b is not a and b.id != a.id


def test_concurrent_sections_and_depletion():
    doc = hex_grid(6)
    errs = []
    def work(i):
        try:
            for k in range(30):
                doc.section("xyz"[k % 3], ((i * 7 + k) % 50) / 50 + 0.01)
        except Exception as e:      # noqa: BLE001
            errs.append(e)
    ts = [threading.Thread(target=work, args=(i,)) for i in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert not errs
    assert sum(isinstance(k, tuple) for k in doc._cache) <= 48


def test_column_walls_use_their_own_region_nodes():
    """Genius / process3d keep one node per region at an interface: a wall of the oxide must not
    pick the silicon's node (it would show silicon values on the oxide)."""
    pts, hexes, regs = [], [], []
    def box(x0, x1, y0, y1, r):
        base = len(pts)
        for (x, y, z) in ((x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0), (x0, y0, 1), (x1, y0, 1), (x1, y1, 1), (x0, y1, 1)):
            pts.append([x, y, z, r])
        hexes.append([base + k for k in range(8)])
        regs.append(r)
    box(0, 1, 0, 0.5, 1); box(0, 1, 0.5, 1, 0)                  # column A: oxide on silicon
    box(1, 2, 0, 0.3, 1); box(1, 2, 0.3, 0.6, 0); box(1, 2, 0.6, 1, 0)   # column B, other depths
    P = np.array(pts, float)
    key = np.round(P * 1e6).astype(np.int64)                      # merge within a region only
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    hexes = inv.ravel()[np.array(hexes)]
    s3d = v3d.Structure3D(path=Path("c.vtu"), points=P[first, :3], tets=np.zeros((0, 4), np.int32), tet_regions=np.zeros(0, np.int32),
                          prisms=np.zeros((0, 6), np.int32), prism_regions=np.zeros(0, np.int32),
                          hexes=hexes.astype(np.int32), hex_regions=np.array(regs, np.int32),
                          regions={0: sv.Region(0, 3, "Si"), 1: sv.Region(1, 1, "SiO2")}, point_fields={}, cell_fields={})
    faces = model.region_faces(s3d)
    for r, f in faces.items():
        own = set(np.unique(s3d.hexes[s3d.hex_regions == r]).tolist())
        assert set(np.unique(f["outer"]).tolist()) <= own


def test_plane_outside_or_not_finite_is_an_error(api):
    doc = hex_grid(2)
    for v in (-100.0, 999.0, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            doc.slice("x", v)
    s2 = doc.slice("x", 1.0 + 1e-8)                  # a slider rounding past the end face still cuts
    assert tri_area(s2.points, s2.triangles) == pytest.approx(1.0, abs=1e-9)
    code, err = http_error(lambda: api("cut", {"id": "t3", "axis": "x", "value": -100}))
    assert code == 400 and "outside" in err["error"]
    code, _ = http_error(lambda: api("section?id=t3&axis=x&value=inf"))
    assert code == 400


def test_store_ids_unique_under_threads():
    store = model.Store()
    ids, lock = [], threading.Lock()
    def grab():
        got = [store._new_id() for _ in range(2000)]
        with lock:
            ids.extend(got)
    th = [threading.Thread(target=grab) for _ in range(8)]
    for t in th:
        t.start()
    for t in th:
        t.join()
    assert len(set(ids)) == len(ids) == 16000


def test_token_stable_when_unwritable(monkeypatch, tmp_path):
    ro = tmp_path / "ro"
    ro.mkdir()
    ro.chmod(0o500)
    try:
        monkeypatch.setattr(server, "TOKEN_FILE", ro / "sub" / "viewer_token")
        monkeypatch.setattr(server, "_TOKEN", None)
        t1 = server.user_token()
        assert len(t1) >= 16 and server.user_token() == t1
        url = server.page_url("http://127.0.0.1:1/", None)
        assert url.endswith("#t=" + t1) and "?" not in url     # token in the fragment, not the query
    finally:
        ro.chmod(0o700)


def test_token_file_shared_between_processes(monkeypatch, tmp_path):
    f = tmp_path / "viewer_token"
    monkeypatch.setattr(server, "TOKEN_FILE", f)
    monkeypatch.setattr(server, "_TOKEN", None)
    t1 = server.user_token()
    assert f.read_text().strip() == t1 and (f.stat().st_mode & 0o777) == 0o600
    monkeypatch.setattr(server, "_TOKEN", None)              # another process reads the same token
    assert server.user_token() == t1


def test_api_rejects_null_origin_and_odd_hosts(api):
    port = api.base.rstrip("/").rsplit(":", 1)[1]
    assert http_error(lambda: api("ping", extra={"Origin": "null"}))[0] == 403
    for host in (f"user@127.0.0.1:{port}", f"127.0.0.1:{port}/x", f"127.0.0.1:{port}?a", f"127.0.0.1:{port}#f"):
        assert not server._host_ok(host, "127.0.0.1", int(port)), host
    assert server._host_ok(f"127.0.0.1:{port}", "127.0.0.1", int(port))
    assert server._host_ok(f"localhost:{port}", "127.0.0.1", int(port))


def test_json_handles_numpy_bool_and_probe_nan():
    blob = server.pack({"flag": np.bool_(True), "arr": np.array([True, False])}, {})
    n = struct.unpack("<I", blob[4:8])[0]
    head = json.loads(blob[8:8 + n])
    assert head["flag"] is True and head["arr"] == [True, False]
    doc = hex_grid(2)
    assert doc.probe(float("nan"), 0.5, 0.5) is None
    assert doc.probe(0.5, 0.5, 0.5) is not None


DIODE_VTU = Path(__file__).resolve().parents[2] / "Genius-TCAD-Open/examples/PN_Diode/2D/diode2d_iv7.vtu"


def _unpack(blob):
    assert blob[:4] == b"OTV1"
    n = struct.unpack("<I", blob[4:8])[0]
    head = json.loads(blob[8:8 + n])
    pos = (8 + n + 3) & ~3
    arrays = {}
    dtypes = {"f32": np.float32, "i32": np.int32, "u8": np.uint8}
    for a in head["arrays"]:
        dt = dtypes[a["dtype"]]
        count = int(np.prod(a["shape"]))
        size = count * np.dtype(dt).itemsize
        arrays[a["name"]] = np.frombuffer(blob[pos:pos + size], dtype=dt).reshape(a["shape"])
        pos = (pos + size + 3) & ~3
    return head, arrays


@pytest.mark.skipif(not DIODE_VTU.is_file(), reason="sample Genius 2D VTU not present")
def test_vtu_vectors_and_depletion_api(api):
    doc = api("open", {"path": str(DIODE_VTU)})
    meta, arrays = _unpack(api(f"scene?id={doc['id']}"))
    assert meta["has_carriers"] is True
    vec_names = [v["name"] for v in meta["vectors"]]
    assert "Current" in vec_names and "E-field" in vec_names
    assert "Electron current" in vec_names and "Hole current" in vec_names

    # Depletion region edges are present and span the depletion threshold
    dh, da = _unpack(api(f"depletion?id={doc['id']}"))
    fin = da["corner"][np.isfinite(da["corner"])]
    assert fin.size > 0 and fin.min() < dh["level"] < fin.max()

    # Current and E-field vectors through /api/vector
    m = meta["n_triangles"]
    ch, ca = _unpack(api(f"vector?id={doc['id']}&name=Current"))
    eh, ea = _unpack(api(f"vector?id={doc['id']}&name=E-field"))
    assert ch["unit"] == "A/cm²" and ch["max_mag"] > 0
    assert eh["unit"] == "V/cm" and eh["max_mag"] > 0
    assert ca["vectors"].shape == (m, 2) and ea["vectors"].shape == (m, 2)

    # Conventional total current flows P (top, y=0) -> N (bottom, y=3) everywhere in forward bias
    pts = arrays["points"]
    tris = arrays["triangles"]
    cy = pts[tris, 1].mean(axis=1)
    assert ca["vectors"][cy < 0.5, 1].mean() > 0
    assert ca["vectors"][cy > 2.0, 1].mean() > 0


def test_3d_slice_projects_cell_vectors():
    doc = mixed_vtu_doc()
    # file order: hex (cell 0), boundary tri (cell 1), tet (cell 2)
    doc.s3d.vector_cell_fields = {
        "electrical_field[V/cm]": np.array([[10.0, 20.0, 30.0], [0.0, 0.0, 0.0], [40.0, 50.0, 60.0]]),
        "elec_current[A/cm^2]": np.array([[-1.0, 0.0, 0.0], [0.0, 0.0, 0.0], [-2.0, 0.0, 0.0]]),
        "hole_current[A/cm^2]": np.array([[0.5, 0.0, 0.0], [0.0, 0.0, 0.0], [0.5, 0.0, 0.0]]),
    }
    s2 = doc.slice("z", 0.5)
    d2 = model.Doc2D("s", Path("s"), s2, "s")
    xs = s2.points[s2.triangles].mean(1)[:, 0]
    ef, ef_max, _ = d2.vector("E-field")
    assert ef_max == pytest.approx(np.hypot(40.0, 50.0), rel=1e-5)
    np.testing.assert_allclose(ef[xs < 1, 0], 10.0)
    np.testing.assert_allclose(ef[xs > 1, 0], 40.0)
    cur, _, _ = d2.vector("Current")
    # hole_current - elec_current = 0.5 - (-1.0) = 1.5 in hex, 0.5 - (-2.0) = 2.5 in tet
    np.testing.assert_allclose(cur[xs < 1, 0], 1.5)
    np.testing.assert_allclose(cur[xs > 1, 0], 2.5)


@pytest.mark.skipif(not DIODE_VTU.is_file(), reason="sample Genius 2D VTU not present")
def test_matplotlib_overlay_vectors_scalable(tmp_path):
    s = sv.read_vtu(DIODE_VTU)
    out = tmp_path / "diode_vec.png"
    sv.plot_structure(
        s, field="potential[V]", output=str(out), show=False,
        depletion=True, current_vectors=True, efield_vectors=True, vector_scale=1.5,
    )
    assert out.is_file() and out.stat().st_size > 1000
