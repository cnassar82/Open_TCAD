#!/usr/bin/env python3
"""process3d epitaxy: growth fronts against exact shapes, gaps under overhangs, alloys, doping, dose."""
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from process3d.deck import DeckError, Process3D, load_state, mesh_from_state  # noqa: E402
from process3d.epitaxy import Front, GrowthShape, deposit_conformal  # noqa: E402
from process3d.masks import Layout3D  # noqa: E402
from process3d.stack import CRYSTALS, GAS, Layer, Stack  # noqa: E402

W = 0.06


def flat(depth=0.1, h=0.001, width=W):
    return Stack(np.linspace(0, 0.004, 3), np.linspace(0, width, int(round(width / h)) + 1), depth)


def fin(height, half=0.0025, isolation="teos"):
    """A fin in the middle of the window standing `height` above the isolation oxide."""
    s = flat(h=0.0005)
    out = np.abs(s.zc - W / 2) > half
    s.layers[0].T[:, out] -= 0.03
    s.layers.append(Layer(isolation, np.where(out, 0.03 - height, 0.0) * np.ones(s.shape)))
    return s


def solid_at(stack, y, names):
    """(nz, ny) bool: `names` at depth y in the first row of columns."""
    out = np.zeros((stack.shape[1], len(y)), bool)
    y_if = stack.interfaces()
    for k, l in enumerate(stack.layers):
        if l.material in names:
            out |= (y > y_if[k + 1][0][:, None]) & (y <= y_if[k][0][:, None])
    return out


def exact(shape, seeds, z, y, thick):
    """Points reached from the seed rectangles [(z0, z1, y0, y1)] within `thick`, no obstacles: inside every
    facet plane that advanced from the rectangle's corners (endless in x: no facet leans that way)."""
    out = np.zeros((len(z), len(y)), bool)
    for z0, z1, y0, y1 in seeds:
        dz, dy = np.maximum(z0 - z, z - z1)[:, None], np.maximum(y0 - y, y - y1)[None, :]
        if shape.normals is None:
            out |= np.hypot(np.maximum(dz, 0), np.maximum(dy, 0)) <= thick
        else:
            out |= np.all([b * dy + c * dz <= thick for a, b, c in shape.normals if a == 0], axis=0)
    return out


def test_shape():
    iso, cube = GrowthShape(), GrowthShape({"100": 1.0})
    assert abs(iso(3.0, 0.0, 4.0) - 5.0) < 1e-12 and abs(cube(0.0, 2.0, 0.0) - 2.0) < 1e-12
    # the {111} plane through a <110> channel stands 54.7 deg from the surface: equal arrival times
    s = GrowthShape({"111": 0.2})
    t = np.degrees(np.arctan(np.sqrt(2.0)))
    a, b = s(0.0, 1.0, 0.0), s(0.0, 0.0, 1.0 / np.tan(np.radians(t)))
    assert abs(a / b - 1) < 1e-9, (a, b)
    # <100> channel: the {100} side walls grow at the (100) rate
    assert abs(GrowthShape({"100": 1.0}, "100")(1.0, 0.0, 0.0) - 1.0) < 1e-12


def test_blanket_is_exact():
    s = flat()
    for thick in (0.002, 0.3):
        for clock in (thick / 4, thick):
            new, where = Front(s, thick, [("silicon", CRYSTALS, GrowthShape({"111": 0.3}))]).at(clock)
            assert np.abs(new.surface() + clock).max() < 1e-9, new.surface()
            assert len(new.layers) == 2 and len(where["silicon"]) == 1


def test_selective_facets_over_oxide():
    """A stripe of silicon flush with the oxide around it: facets, and growth over the oxide."""
    for rates in ({"111": 0.3}, {"111": 0.7}, {"111": 0.5, "311": 0.8}, None):
        s, thick = fin(0.0, half=0.008), 0.012
        shape = GrowthShape(rates)
        new, _ = Front(s, thick, [("sige", CRYSTALS, shape)]).at(thick)
        y = np.linspace(-0.0125, -0.0002, 200)
        got = solid_at(new, y, ("sige",))
        want = exact(shape, [(W / 2 - 0.008, W / 2 + 0.008, 0.0, 0.1)], s.zc, y, thick)
        off = (got != want).sum() / want.sum()
        assert want.any() and off < 0.015, (rates, off)
        assert not any(l.material == GAS for l in new.layers)


def test_fin_overhang():
    """A fin standing above the oxide grows a diamond: its lower facets leave a gap over the oxide."""
    s, thick = fin(0.02), 0.009
    shape = GrowthShape({"111": 0.6})
    new, _ = Front(s, thick, [("silicon", CRYSTALS, shape)]).at(thick)
    y = np.linspace(-0.0095, 0.0199, 400)
    got = solid_at(new, y, ("silicon",))
    want = exact(shape, [(W / 2 - 0.0025, W / 2 + 0.0025, 0.0, 0.02)], s.zc, y, thick)
    off = (got != want).sum() / want.sum()
    assert off < 0.02, off
    # a spacer over the fin's foot: free lower facets
    pillar = Stack(s.xe, s.ze, 0.1)
    away = np.abs(pillar.zc - W / 2) > 0.0025
    pillar.layers[0].T[:, away] -= 0.05
    pillar.layers.append(Layer("teos", np.where(away, 0.03, 0.0) * np.ones(s.shape)))
    pillar.layers.append(Layer("nitride", np.where(away & (np.abs(pillar.zc - W / 2) < 0.0045), 0.012, 0.0)
                               * np.ones(s.shape)))        # a spacer covers the fin's foot
    grown, _ = Front(pillar, thick, [("silicon", CRYSTALS, shape)]).at(thick)
    gas = [l for l in grown.layers if l.material == GAS]
    assert gas and max(l.T.max() for l in gas) > 0.005, [l.material for l in grown.layers]
    assert np.abs(grown.thickness("nitride") - pillar.thickness("nitride")).max() < 1e-12
    y_if = grown.interfaces()
    for k, l in enumerate(grown.layers):              # nothing floats: a gap always has a roof
        if l.material == GAS:
            above = sum(q.T for q in grown.layers[k + 1:])
            assert (above[l.T > 1e-6] > 1e-6).all()
    assert np.isfinite(y_if).all()
    return grown


def test_not_on_dielectrics():
    s = flat()
    s.deposit("oxide", 0.002)
    front = Front(s, 0.01, [("silicon", CRYSTALS, GrowthShape())])
    new, where = front.at(0.01)
    assert not where["silicon"] and np.allclose(new.surface(), s.surface())      # buried: no seed
    # crystal behind a thin wall does not grow through it
    s = fin(0.0, half=0.008)
    wall = (np.abs(s.zc - W / 2) > 0.008) & (np.abs(s.zc - W / 2) < 0.010)
    s.layers.append(Layer("nitride", np.where(wall, 0.02, 0.0) * np.ones(s.shape)))
    new, _ = Front(s, 0.015, [("silicon", CRYSTALS, GrowthShape())]).at(0.015)
    grown = new.thickness("silicon") - s.thickness("silicon")
    assert grown[:, np.abs(s.zc - W / 2) > 0.008].max() < 1e-9
    assert abs(grown[:, np.abs(s.zc - W / 2) < 0.007].min() - 0.015) < 1e-6


def test_trench_spills_over():
    """Out of a deep window the crystal turns the corner: it spreads over the oxide by what is left."""
    s = fin(-0.02, half=0.008)                               # silicon 20 nm below the oxide top
    thick = 0.03
    new, _ = Front(s, thick, [("silicon", CRYSTALS, GrowthShape({"100": 1.0, "111": 1.0}))]).at(thick)
    top = new.surface()[0]
    lip = -0.02
    assert abs(top[np.argmin(np.abs(s.zc - W / 2))] - (lip - 0.01)) < 1e-6
    over = (np.abs(s.zc - W / 2) > 0.008) & (top < lip - 1e-6)
    reach = np.abs(s.zc - W / 2)[over].max() - 0.008
    assert 0.009 < reach < 0.0135, reach                     # {100}/{111}: 10 nm of clock left, sqrt(3/2) at most


def test_merging_fins():
    s = flat(h=0.0005)
    z = s.zc
    out = (np.abs(z - 0.022) > 0.0025) & (np.abs(z - 0.038) > 0.0025)
    s.layers[0].T[:, out] -= 0.03
    # fins on oxide so that only their tops and sides grow
    s.layers.append(Layer("oxide", np.where(out, 0.005, 0.0) * np.ones(s.shape)))
    front = Front(s, 0.012, [("silicon", CRYSTALS, GrowthShape({"111": 0.5}))])
    early, _ = front.at(0.003)
    late, _ = front.at(0.012)
    mid = np.argmin(np.abs(z - 0.03))
    grown = [st.thickness("silicon")[0, mid] - s.thickness("silicon")[0, mid] for st in (early, late)]
    assert grown[0] < 1e-9 and grown[1] > 0.02, grown         # they meet at a clock of 5.5 nm


def test_competition_with_poly():
    """Nonselective: poly on the oxide beside epitaxy on the silicon, one flat film."""
    s = fin(0.0, half=0.012)
    new, where = Front(s, 0.01, [("silicon", CRYSTALS, GrowthShape()), ("poly", ("teos",), GrowthShape())]).at(0.01)
    assert np.abs(new.surface() + 0.01).max() < 2e-4
    d = np.abs(s.zc - W / 2)
    poly = sum(new.layers[i].T for i in where["poly"])
    assert poly[:, d < 0.004].max() < 1e-9 and np.abs(poly[:, d > 0.023] - 0.01).max() < 2e-4


def test_gap_operations():
    """Later steps on a wafer with a gap: a film fills it, an etch opens it, CMP cuts it."""
    grown = test_fin_overhang()
    film = grown.copy()
    film.deposit("psg", 0.02)
    assert not any(l.material == GAS for l in film.layers), [l.material for l in film.layers]
    total = sum(l.T for l in film.layers)
    assert np.abs(total - (film.y_bottom - film.surface())).max() < 1e-12
    slow = deposit_conformal(grown, "psg", 0.02)              # the front solver gives the same film
    assert np.abs(slow.surface() - film.surface()).max() < 6e-4 and slow.thickness("psg").min() > 0
    shut = grown.copy()                                      # a sealed void stays empty
    roof = [i for i, l in enumerate(shut.layers) if l.material == GAS][0]
    hole = Layer(GAS, np.full(shut.shape, 0.002))
    shut.layers.insert(roof + 2, hole)
    shut.layers = [shut.layers[0], hole] + shut.layers[1:roof + 2] + shut.layers[roof + 3:]
    shut.deposit("psg", 0.02)
    assert np.allclose(sum(l.T for l in shut.layers if l.material == GAS), 0.002)
    thin = grown.copy()
    thin.deposit("oxide", 0.001)                            # coats floor and roof, leaves the gap
    assert any(l.material == GAS for l in thin.layers)
    # the film is every point within 1 nm of the solid, floor, roof and top alike
    from scipy.spatial import cKDTree
    y, z = np.arange(-0.0115, 0.03, 0.0001), np.arange(0.00005, W, 0.0001)
    col = np.clip(np.searchsorted(grown.ze, z) - 1, 0, grown.shape[1] - 1)
    names = {l.material for l in thin.layers} - {GAS}
    was, now = (solid_at(q, y, names)[col] for q in (grown, thin))
    zz, yy = np.meshgrid(z, y, indexing="ij")
    far = cKDTree(np.column_stack([zz[was], yy[was]])).query(np.column_stack([zz[~was], yy[~was]]))[0]
    film = far <= 0.001
    off = (now[~was] != film).sum() / film.sum()
    assert off < 0.12, off                                   # columns are 0.5 nm wide, the film 1 nm
    cut = grown.copy()
    cut.etch_dry("silicon", 1.0, where=np.broadcast_to(np.abs(cut.zc - W / 2) > 0.0045, cut.shape))
    d = np.abs(cut.zc - W / 2)
    assert set(cut.top_material()[0, d > 0.0045]) == {"teos"}
    low = grown.copy()
    low.cmp(0.019)
    assert GAS not in set(low.top_material().ravel()) and low.surface().min() >= 0.019 - 1e-12


DECK = """
line y loc=0 spac=0.002 tag=top
line y loc=0.05 spac=0.005
line y loc=0.3 spac=0.05 tag=bottom
maskgrid spac=0.004
mask name=OPEN gds=1/0 edge.spac=0.001
region silicon ylo=top yhi=bottom
initialize boron conc=1e16
"""


def run(cards, folder, half=0.01, spac=0.004):
    box = np.array([[-1, W / 2 - half], [1, W / 2 - half], [1, W / 2 + half], [-1, W / 2 + half]])
    log = []
    p = Process3D(DECK.replace("spac=0.004", f"spac={spac}") + cards, Layout3D(0.012, W, {"OPEN": [box]}), Path(folder), log=log.append)
    p.run()
    return p, "\n".join(log)


def test_deck_embedded_sige():
    """Recess, SiGe with boron: dose, alloy field, selective etch, restart, implant and anneal."""
    with tempfile.TemporaryDirectory() as folder:
        cards = """
deposit nitride thick=0.02
etch nitride mask=OPEN
etch silicon dry thick=0.02 mask=OPEN
epitaxy sige thick=0.028 ge=0.4 boron=2e20 r111=0.5
structure outfile=a.str
"""
        p, log = run(cards, folder)
        m = p.mesh
        sige = m.name == "sige"
        assert sige.any() and set(m.mat[sige]) == {"silicon"}
        assert np.allclose(m.fields["boron"][sige], 2e20) and np.allclose(m.fields["germanium"][sige], 0.4 * 5e22)
        assert np.allclose(m.fields["boron"][m.name == "silicon"], 1e16)
        assert np.abs(m.fields["germanium"][~sige]).max() == 0
        assert "SiGe" in (Path(folder) / "a.vtu").read_text(errors="replace") or "sige" in log
        before = m.total("boron")
        back = mesh_from_state(load_state(Path(folder) / "a.p3d.npz"))
        assert (back.name == m.name).all() and (back.mat == m.mat).all()
        p.do_implant({"dose": "1e13", "energy": "10"}, ["implant", "phosphorus"], "implant phosphorus")
        p.do_diffuse({"time": "0.05", "temp": "1000"}, ["diffuse"], "diffuse")
        lost = 1 - p.mesh.total("boron") / before
        assert -1e-6 < lost < 0.2, lost                      # only out-diffusion at the open surface
        assert p.mesh.fields["boron"][(p.mesh.name == "silicon")].max() > 1e18   # it diffuses into the silicon
        p.do_etch({"sige": True, "all": True}, ["etch", "sige", "all"], "etch sige all")
        assert not (p.mesh.name == "sige").any() and (p.mesh.name == "silicon").any()


def test_deck_blanket_doped_and_updiffusion():
    """Bipolar epi: a buried layer moves up into the film that grows during the hot step."""
    with tempfile.TemporaryDirectory() as folder:
        head = "implant antimony dose=1e15 energy=50\n"
        cold, _ = run(head + "epitaxy silicon thick=0.2 arsenic=1e16\n", folder, half=1.0, spac=0.03)
        hot, _ = run(head + "epitaxy silicon thick=0.2 arsenic=1e16 time=10 temp=1100 steps=4\n", folder, half=1.0, spac=0.03)
        for p in (cold, hot):
            assert np.allclose(p.stack.surface(), -0.2)
        up = [float((p.mesh.fields["antimony"] * p.mesh.volume())[p.mesh.y1 <= 0].sum()) for p in (cold, hot)]
        assert up[0] == 0 and up[1] > 0.05 * hot.mesh.total("antimony"), up
        film = cold.mesh.y1 <= 0
        assert np.allclose(cold.mesh.fields["arsenic"][film], 1e16)
        assert np.allclose(cold.mesh.fields["boron"][film], 0)
        # what is missing left through the thin film early on; the number of steps hardly matters
        fine, _ = run(head + "epitaxy silicon thick=0.2 arsenic=1e16 time=10 temp=1100 steps=8\n", folder, half=1.0, spac=0.03)
        kept = [p.mesh.total("antimony") / cold.mesh.total("antimony") for p in (hot, fine)]
        assert 0.7 < kept[0] < 1 and abs(kept[0] - kept[1]) < 0.03, kept


def test_deck_superlattice():
    with tempfile.TemporaryDirectory() as folder:
        p, _ = run("".join("epitaxy sige thick=0.008 ge=0.3\nepitaxy silicon thick=0.007\n" for _ in range(3)), folder)
        assert [l.material for l in p.stack.layers] == ["silicon"] + ["sige", "silicon"] * 3
        assert np.allclose(p.stack.surface(), -0.045)


def test_deck_masked_window():
    """No crystal exposed (another device's step of the same deck): no film, but the furnace still heats."""
    with tempfile.TemporaryDirectory() as folder:
        head = "implant antimony dose=1e14 energy=50\ndeposit oxide thick=0.01\n"
        base, _ = run(head, folder, spac=0.06)
        cold, _ = run(head + "epitaxy silicon thick=0.05 phosphorus=1e20\n", folder, spac=0.06)
        hot, _ = run(head + "epitaxy silicon thick=0.05 phosphorus=1e20 time=2 temp=1100\n", folder, spac=0.06)
        for p in (cold, hot):
            assert [l.material for l in p.stack.layers] == [l.material for l in base.stack.layers]
            assert "phosphorus" not in p.mesh.fields or p.mesh.total("phosphorus") == 0   # none in the wafer, none grown
        assert np.array_equal(cold.mesh.fields["antimony"], base.mesh.fields["antimony"])
        assert hot.mesh.fields["antimony"].max() < 0.95 * base.mesh.fields["antimony"].max()


def test_deck_stress_once_strained():
    """`stress` on an unstrained wafer solves nothing; SiGe grown after it still brings its misfit."""
    with tempfile.TemporaryDirectory() as folder:
        head = "epitaxy silicon thick=0.01 boron=1e18\nstress\n"
        p, log = run(head, folder)
        assert "stress: none" in log and not p.mesh.fields["stress_xx"].any()
        p, _ = run(head + "epitaxy sige thick=0.01 ge=0.3\nstress\n", folder)
        film = p.mesh.name == "sige"
        assert np.allclose(p.mesh.fields["stress_xx"][film], -1.94e9, rtol=0.01)
        assert abs(p.mesh.fields["stress_xx"][~film]).max() < 1e7
        half, _ = run(head + "epitaxy sige thick=0.01 ge=0.3\nstress relax=0.5\nstress\n", folder)
        assert np.allclose(half.mesh.fields["stress_xx"][film], 0.5 * p.mesh.fields["stress_xx"][film], rtol=1e-3)


def test_deck_errors():
    bad = ("epitaxy oxide thick=0.01", "epitaxy silicon", "epitaxy sige thick=0.01", "epitaxy silicon thick=0.01 ge=0.2",
           "epitaxy silicon thick=0.01 r111=0", "epitaxy silicon thick=0.01 time=1", "epitaxy silicon thick=0.01 born=1e20")
    with tempfile.TemporaryDirectory() as folder:
        for cards in bad:
            try:
                run(cards + "\n", folder)
            except DeckError:
                continue
            raise AssertionError(f"accepted: {cards}")


if __name__ == "__main__":
    import time
    import traceback
    failed = 0
    names = [n for n in list(globals()) if n.startswith("test_") and (len(sys.argv) < 2 or n in sys.argv[1:])]
    for name in names:
        t0 = time.time()
        try:
            globals()[name]()
            print(f"ok   {name}  {time.time() - t0:.1f} s", flush=True)
        except Exception:
            failed += 1
            print(f"FAIL {name}", flush=True)
            traceback.print_exc(limit=-2)
    sys.exit(1 if failed else 0)
