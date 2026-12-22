#!/usr/bin/env python3
"""process3d isotropic etch with undercut: exact shapes, selectivity, dose, and a nanosheet release."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from process3d.deck import DeckError, Process3D  # noqa: E402
from process3d.stack import GAS, Layer, Stack  # noqa: E402
from process3d.undercut import etch_undercut  # noqa: E402


def wafer(width=0.06, h=0.0005, depth=0.05):
    return Stack(np.linspace(0, 0.002, 3), np.linspace(0, width, int(round(width / h)) + 1), depth)


def there(stack, y, names, ix=0):
    out = np.zeros((stack.shape[1], len(y)), bool)
    y_if = stack.interfaces()
    for k, l in enumerate(stack.layers):
        if l.material in names:
            out |= (y > y_if[k + 1][ix][:, None]) & (y <= y_if[k][ix][:, None])
    return out


def test_flat():
    s = wafer()
    s.deposit("oxide", 0.02)
    new, _ = etch_undercut(s, "oxide", 0.0073)
    assert np.allclose(new.thickness("oxide"), 0.0127, atol=1e-6) and all(l.material != GAS for l in new.layers)
    new, _ = etch_undercut(s, "oxide", 0.03)
    assert new.thickness("oxide").max() == 0 and np.allclose(new.surface(), 0)
    s.deposit("nitride", 0.01)
    new, cut = etch_undercut(s, "oxide", 0.03)                      # covered everywhere: nothing happens
    assert not cut and np.allclose(new.thickness("oxide"), 0.02)


def test_under_a_mask():
    """A window in a mask over a thick film: the pit is the half plane rounded by circles about the mask edges."""
    s = wafer(depth=0.1)
    s.deposit("oxide", 0.05)
    s.layers.append(Layer("nitride", np.where(np.abs(s.zc - 0.03) < 0.01, 0.0, 0.01) * np.ones(s.shape)))
    t = 0.012
    new, _ = etch_undercut(s, "oxide", t)
    y = np.linspace(-0.05, 0, 401)
    dz = np.maximum(np.abs(s.zc - 0.03) - 0.01, 0)[:, None]
    exact = np.hypot(dz, y[None, :] + 0.05) <= t
    wrong = (there(new, y, {"oxide"}) == exact) & (np.abs(np.hypot(dz, y[None, :] + 0.05) - t) > 0.0007)
    area = (~there(new, y, {"oxide"})).mean() / exact.mean()
    print(f"  pit under a mask: area {area:.3f} of the exact one, {wrong.sum()} points off by more than 0.7 nm")
    assert abs(area - 1) < 0.02 and wrong.sum() == 0
    assert np.allclose(new.thickness("nitride"), s.thickness("nitride"))


def sheets(ge=0.3, width=0.022):
    """Three 7 nm silicon sheets between 8 nm of SiGe, a ridge `width` wide."""
    s = wafer()
    on = np.abs(s.zc - 0.03) < width / 2
    for m, t in 3 * (("sige", 0.008), ("silicon", 0.007)):
        s.layers.append(Layer(m, np.where(on, t, 0.0) * np.ones(s.shape)))
    return s


def test_sides_of_a_stack():
    s = sheets()
    new, _ = etch_undercut(s, "sige", 0.005)
    on = np.abs(s.zc - 0.03)
    for l, old in zip([l for l in new.layers if l.material == "sige"], [l for l in s.layers if l.material == "sige"]):
        assert np.allclose(l.T[0], np.where(on < 0.006, 0.008, 0.0), atol=1e-9)      # 22 - 2 x 5 nm wide, full height
    assert np.allclose(new.thickness("silicon"), s.thickness("silicon"))
    assert np.allclose(new.surface(), s.surface())
    # the grooves fill with a film of half their height or more, and a dry etch leaves the film in them
    for thick in (0.0045, 0.009):
        f = new.copy()
        f.deposit("nitride", thick)
        f.etch_dry("nitride", 0.1)
        assert np.allclose(f.thickness("nitride")[0], np.where((on > 0.006) & (on < 0.011), 0.024, 0.0), atol=2e-5), thick


def test_release():
    """All SiGe out: three free sheets, then a film all around each."""
    s = sheets()
    new, _ = etch_undercut(s, "sige", 0.013)
    assert new.thickness("sige").max() == 0
    y_if, mid = new.interfaces(), new.shape[1] // 2
    si = [(y_if[k + 1][0, mid], y_if[k][0, mid]) for k, l in enumerate(new.layers) if l.material == "silicon" and k]
    assert np.allclose(si, [(-0.015, -0.008), (-0.03, -0.023), (-0.045, -0.038)])
    new.deposit("oxide", 0.001)
    assert np.allclose(new.thickness("oxide")[0, mid], 0.007, atol=2e-5)        # floor, and two faces per sheet
    new.deposit("tungsten", 0.02)
    assert not any(l.material == GAS for l in new.layers)
    assert np.allclose(new.thickness("tungsten")[0, mid], 3 * 0.006 + 0.02 - 0.0, atol=2.1e-3)


def test_not_through_other_material():
    """A layer behind a closed wall stays; with a hole in the wall it is reached around the corner."""
    s = wafer()
    in_z = np.abs(s.zc - 0.03) < 0.01
    wall = (np.abs(s.zc - 0.03) >= 0.01) & (np.abs(s.zc - 0.03) < 0.012)
    s.layers += [Layer("sige", np.where(in_z, 0.01, 0.0) * np.ones(s.shape)),
                 Layer("nitride", np.where(wall, 0.01, 0.0) * np.ones(s.shape)),
                 Layer("nitride", np.where(in_z | wall, 0.004, 0.0) * np.ones(s.shape))]
    new, cut = etch_undercut(s, "sige", 0.05)
    assert not cut
    s.layers[2].T[1, s.zc > 0.03] = 0.0                              # open the wall in one column row
    s.layers.insert(3, Layer(GAS, np.where(wall & (s.zc > 0.03), 0.01, 0.0) * np.array([[0.0], [1.0]])))
    new, cut = etch_undercut(s, "sige", 0.05)
    assert cut and new.thickness("sige").max() == 0


def test_deck():
    """In a deck: the dopant of what is left stays in place; errors."""
    p = Process3D.__new__(Process3D)
    s = sheets()
    from process3d.columns import ColumnMesh
    p.stack, p.log = s, lambda *_: None
    p.mesh = ColumnMesh(s, h_if=0.001, ratio=1.3, h_max=0.01)
    p.mesh.add_field("boron")
    p.mesh.fields["boron"][p.mesh.name == "sige"] = 1e18
    p.mesh.fields["boron"][p.mesh.name == "silicon"] = 1e17
    before = dose(p.mesh, "sige"), dose(p.mesh, "silicon")
    p.do_etch({"isotropic": True, "thick": "0.005", "undercut": True}, ["etch", "sige"], "etch sige")
    after = dose(p.mesh, "sige"), dose(p.mesh, "silicon")
    assert abs(after[0] / before[0] - 12 / 22) < 1e-6 and abs(after[1] / before[1] - 1) < 1e-9
    for bad in ({"undercut": True}, {"undercut": True, "isotropic": True}):
        try:
            p.do_etch(dict(bad), ["etch", "sige"], "etch sige")
        except DeckError:
            continue
        raise AssertionError(bad)


def dose(mesh, material):
    sel = mesh.name == material
    return float((mesh.fields["boron"] * mesh.volume())[sel].sum())


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or name in sys.argv[1:]):
            test()
            print("ok", name)
