"""process3d hybrid mesh: the box mesh's plane re-triangulated to its data, prisms along y."""
import numpy as np
import pytest

from process3d import hybrid as hy
from process3d.device import DeviceMesh


def _mesh(nx=12, nz=8, poly=None, acceptor=None, contact=None):
    """Flat box mesh: oxide 0..0.01, silicon 0.01..0.5 (y down), optional poly block
    (i0, i1, k0, k1) of boxes on top of the oxide, acceptor(x, y, z) on the nodes."""
    xe = np.linspace(0.0, 1.2, nx + 1)
    ze = np.linspace(0.0, 0.8, nz + 1)
    ye = np.array([-0.05, 0.0, 0.005, 0.01, 0.012, 0.02, 0.05, 0.1, 0.2, 0.5])
    ym = 0.5 * (ye[1:] + ye[:-1])
    mat = np.full((nx, len(ym), nz), "", dtype=object)
    mat[:, ym > 0.01, :] = "silicon"
    mat[:, (ym > 0.0) & (ym < 0.01), :] = "oxide"
    if poly:
        i0, i1, k0, k1 = poly
        mat[i0:i1, ym < 0.0, k0:k1] = "poly"
    X, Y, Z = np.meshgrid(xe, ye, ze, indexing="ij")
    na = np.full(X.shape, 1e17) if acceptor is None else acceptor(X, Y, Z)
    dev = DeviceMesh(xe=xe, ye=ye, ze=ze, material=mat,
                     donor={"silicon": np.zeros_like(na)}, acceptor={"silicon": na})
    if poly:
        dev.donor["poly"] = np.full(X.shape, 1e20)
        dev.acceptor["poly"] = np.zeros(X.shape)
    jsi = int(np.argmax(ym > 0.01))
    if contact:
        i0, i1, k0, k1 = contact
        dev.contacts["source"] = [(i, jsi, k, "top") for i in range(i0, i1) for k in range(k0, k1)]
    dev.contacts["body"] = [(i, len(ym) - 1, k, "bottom") for i in range(nx) for k in range(nz)]
    return dev


def _sig_of_samples(dev, plane):
    """Column signature at interior sample points of every triangle."""
    sig = hy._column_signature(dev)
    P = np.c_[dev.xe[plane.ik[:, 0]], dev.ze[plane.ik[:, 1]]]
    out = []
    for t in plane.tri:
        v = P[t]
        w = np.array([(a, b) for a in range(1, 20) for b in range(1, 20) if a + b < 20]) / 20.0
        pts = v[0] + np.outer(w[:, 0], v[1] - v[0]) + np.outer(w[:, 1], v[2] - v[0])
        ii = np.clip(np.searchsorted(dev.xe, pts[:, 0]) - 1, 0, len(dev.xe) - 2)
        kk = np.clip(np.searchsorted(dev.ze, pts[:, 1]) - 1, 0, len(dev.ze) - 2)
        out.append(set(sig[ii, kk].tolist()))
    return out


def test_uniform_plane_is_two_triangles():
    dev = _mesh()
    plane = hy.coarsen(dev, log=lambda *a: None)
    assert len(plane.ik) == 4 and len(plane.tri) == 2


def test_material_and_contact_edges_are_exact():
    dev = _mesh(poly=(3, 7, 2, 5), contact=(8, 11, 1, 3))
    plane = hy.coarsen(dev, log=lambda *a: None)
    assert all(len(s) == 1 for s in _sig_of_samples(dev, plane))
    assert len(plane.tri) < 2 * 12 * 8


def test_doping_reproduced_within_tolerance():
    gauss = lambda X, Y, Z: 1e16 + 1e19 * np.exp(-((X - 0.6) / 0.15) ** 2)
    dev = _mesh(acceptor=gauss)
    spec = hy.PlaneSpec(tol_log=0.1)
    plane = hy.coarsen(dev, spec, log=lambda *a: None)
    ycols, dop = hy._node_data(dev, spec)
    from scipy.spatial import Delaunay
    nz1 = len(dev.ze)
    kid = plane.ik[:, 0] * nz1 + plane.ik[:, 1]
    P = np.stack(np.meshgrid(dev.xe, dev.ze, indexing="ij"), -1).reshape(-1, 2)
    dl = Delaunay(P[kid])
    s = dl.find_simplex(P)
    Tm = dl.transform[s]
    b2 = np.einsum("nij,nj->ni", Tm[:, :2], P - Tm[:, 2])
    w = np.c_[b2, 1 - b2.sum(1)]
    di = np.einsum("nv,nvl->nl", w, dop[kid[dl.simplices[s]]])
    assert np.nanmax(np.abs(di - dop)) <= 0.1 + 1e-9
    assert 4 < len(plane.ik) < len(P)          # refined, but not back to the lattice


def test_writer_keeps_volume_orientation_and_data(tmp_path):
    gauss = lambda X, Y, Z: 1e16 + 1e19 * np.exp(-((X - 0.6) / 0.15) ** 2)
    dev = _mesh(poly=(3, 7, 2, 5), acceptor=gauss, contact=(8, 11, 1, 3))
    plane = hy.coarsen(dev, log=lambda *a: None)
    info = hy.write_tif3d(dev, plane, tmp_path / "m.tif3d")
    P, pr, reg, faces, dop = {}, [], [], {}, {}
    for line in (tmp_path / "m.tif3d").read_text().splitlines():
        t = line.split()
        if t[0] == "c":
            P[int(t[1])] = [float(v) for v in t[2:5]]
        elif t[0] == "p":
            reg.append(int(t[2]))
            pr.append([int(v) for v in t[3:9]])
        elif t[0] == "f":
            faces.setdefault(int(t[5]), []).append([int(v) for v in t[2:5]])
        elif t[0] == "n":
            dop[(int(t[1]), int(t[2]))] = (float(t[3]), float(t[4]))
    X = np.array([P[i] for i in range(len(P))])
    pr = np.array(pr)
    a, b, c, a1 = X[pr[:, 0]], X[pr[:, 1]], X[pr[:, 2]], X[pr[:, 3]]
    n = np.cross(b - a, c - a)
    assert (np.einsum("ij,ij->i", n, a1 - a) > 0).all()
    vol = 0.5 * np.linalg.norm(n, axis=1) * np.linalg.norm(a1 - a, axis=1)  # flat levels
    for r, m in enumerate(info["regions"]):
        box = (np.diff(dev.xe)[:, None, None] * np.diff(dev.ye)[None, :, None]
               * np.diff(dev.ze)[None, None, :])[dev.material == m].sum()
        assert vol[np.array(reg) == r].sum() == pytest.approx(box, rel=1e-12)
    # contact area: source = 3 x 2 boxes, body = the whole bottom
    area = lambda fs: sum(0.5 * np.linalg.norm(np.cross(X[f[1]] - X[f[0]], X[f[2]] - X[f[0]])) for f in fs)
    assert area(faces[0]) == pytest.approx(3 * 0.1 * 2 * 0.1, rel=1e-12)
    assert area(faces[1]) == pytest.approx(1.2 * 0.8, rel=1e-12)
    # node doping: the box mesh's own value at every kept lattice node
    si = info["regions"].index("silicon")
    for node, (nd, na) in dop.items():
        if node[1] != si:
            continue
        x, y, z = X[node[0]]
        i = int(np.argmin(np.abs(dev.xe - x)))
        j = int(np.argmin(np.abs(dev.ye - y)))
        k = int(np.argmin(np.abs(dev.ze - z)))
        assert na == pytest.approx(dev.acceptor["silicon"][i, j, k], rel=1e-6)


def _constrained_obtuse(dev, plane):
    """Boundary / signature edges with an obtuse opposite angle that a free lattice node
    could have split."""
    from scipy.spatial import Delaunay
    nz1 = len(dev.ze)
    P = np.c_[dev.xe[plane.ik[:, 0]], dev.ze[plane.ik[:, 1]]]
    dl = Delaunay(P)
    sig = hy._column_signature(dev)
    cen = P[dl.simplices].mean(1)
    cs = sig[np.searchsorted(dev.xe, cen[:, 0]) - 1, np.searchsorted(dev.ze, cen[:, 1]) - 1]
    kept = set((plane.ik[:, 0] * nz1 + plane.ik[:, 1]).tolist())
    bad = 0
    for t, s in enumerate(dl.simplices):
        for j in range(3):
            a, b, c = P[s[(j + 1) % 3]], P[s[(j + 2) % 3]], P[s[j]]
            n = dl.neighbors[t, j]
            if n >= 0 and cs[n] == cs[t]:
                continue
            if (a - c) @ (b - c) >= 0:
                continue
            ia, ib = sorted(np.searchsorted(dev.xe, [a[0], b[0]]))
            ka, kb = sorted(np.searchsorted(dev.ze, [a[1], b[1]]))
            inner = {i * nz1 + k for i in range(ia, ib + 1) for k in range(ka, kb + 1)
                     if (ia == ib or ka == kb)} - kept
            bad += bool(inner)
    return bad


def test_constrained_edges_are_not_encroached():
    # a narrow doping ridge near the window edge pulls interior nodes close to long
    # boundary edges; those edges must be split so no prism coupling turns negative
    ridge = lambda X, Y, Z: 1e16 + 1e19 * np.exp(-((Z - 0.07) / 0.03) ** 2
                                                  - ((X - 0.6) / 0.08) ** 2)
    dev = _mesh(nx=24, nz=16, poly=(9, 15, 4, 12), acceptor=ridge)
    plane = hy.coarsen(dev, log=lambda *a: None)
    assert _constrained_obtuse(dev, plane) == 0


def test_surface_following_levels_and_poly_corner(tmp_path):
    """Levels that follow the surface (dev.yn set): the prism nodes sit at yn, every prism
    is positively oriented, and poly doping that varies across a poly corner is reproduced
    at each poly node (region-membership check in coarsen, audit P1.4)."""
    dev = _mesh(nx=16, nz=10, poly=(4, 10, 3, 7))
    X, Y, Z = np.meshgrid(dev.xe, dev.ye, dev.ze, indexing="ij")
    dev.donor["poly"] = 1e18 * np.exp(10 * X)                   # steep across the block
    w = np.clip((0.2 - dev.ye) / 0.2, 0.0, 1.0)                 # fades out at 0.2 um
    s = 0.004 * np.sin(np.pi * dev.xe / 1.2)[:, None] * np.cos(np.pi * dev.ze / 0.8)[None, :]
    dev.yn = dev.ye[None, :, None] + s[:, None, :] * w[None, :, None]
    assert (np.diff(dev.yn, axis=1) > 0).all()
    spec = hy.PlaneSpec(tol_log=0.1)
    plane = hy.coarsen(dev, spec, log=lambda *a: None)
    hy.write_tif3d(dev, plane, tmp_path / "f.tif3d")
    P, pr, dop = {}, [], {}
    regions = {}
    for line in (tmp_path / "f.tif3d").read_text().splitlines():
        t = line.split()
        if t[0] == "c":
            P[int(t[1])] = [float(v) for v in t[2:5]]
        elif t[0] == "p":
            pr.append([int(v) for v in t[3:9]])
        elif t[0] == "r":
            regions[t[3]] = int(t[1])
        elif t[0] == "n":
            dop[(int(t[1]), int(t[2]))] = float(t[3])
    X3 = np.array([P[i] for i in range(len(P))])
    for x, y, z in X3:
        i, k = int(np.argmin(np.abs(dev.xe - x))), int(np.argmin(np.abs(dev.ze - z)))
        assert np.abs(dev.yn[i, :, k] - y).min() < 1e-9
    pr = np.array(pr)
    a, b, c, a1 = X3[pr[:, 0]], X3[pr[:, 1]], X3[pr[:, 2]], X3[pr[:, 3]]
    assert (np.einsum("ij,ij->i", np.cross(b - a, c - a), a1 - a) > 0).all()
    # poly donor at its nodes: the lattice value (kept nodes) to within the plane tolerance
    rp = regions["poly"]
    npoly = 0
    for (node, r), nd in dop.items():
        if r != rp:
            continue
        npoly += 1
        x, _, z = X3[node]
        i, k = int(np.argmin(np.abs(dev.xe - x))), int(np.argmin(np.abs(dev.ze - z)))
        assert abs(np.log10(nd) - np.log10(1e18 * np.exp(10 * dev.xe[i]))) < 1e-6
    assert npoly > 20


def test_joggled_lattice_has_no_degenerate_triangles():
    """qhull QJ on a lattice makes zero-area slivers on the window edge (NaN transforms);
    the plane triangulation drops them and stays a conforming cover (audit MF1)."""
    x, z = np.meshgrid(np.arange(5.0), np.arange(5.0), indexing="ij")
    P = np.c_[x.ravel(), z.ravel()]
    t = hy._Tri(P, qhull_options="QJ")
    assert t.n_degenerate > 0                       # the case exists
    v = P[t.simplices]
    area = 0.5 * np.abs((v[:, 1, 0] - v[:, 0, 0]) * (v[:, 2, 1] - v[:, 0, 1])
                        - (v[:, 1, 1] - v[:, 0, 1]) * (v[:, 2, 0] - v[:, 0, 0]))
    assert area.min() > 0 and abs(area.sum() - 16.0) < 1e-12
    assert np.isfinite(t.transform).all()
    nb = t.neighbors
    assert (nb < 0).sum() == 16                     # the 16 unit edges of the window boundary
    for i in range(len(nb)):
        for j in range(3):
            if nb[i, j] >= 0:
                assert i in nb[nb[i, j]]
    edge = np.c_[np.linspace(0, 4, 33), np.zeros(33)]
    assert (t.find_simplex(np.r_[P, edge]) >= 0).all()
