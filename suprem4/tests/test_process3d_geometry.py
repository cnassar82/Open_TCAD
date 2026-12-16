#!/usr/bin/env python3
"""process3d module 1: layer-stack deposit / etch / CMP against analytic geometry."""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from process3d.grid import graded_lines  # noqa: E402
from process3d.masks import coverage  # noqa: E402
from process3d.stack import Stack  # noqa: E402


def gate_stack(t_ox=0.2):
    xe = graded_lines(0, 2, [(1.0, 0.005)], spac=0.05, ratio=1.2)
    s = Stack(xe, [0.0, 0.1], 3.0)
    s.deposit("poly", 0.25)
    s.etch_dry("poly", 1.0, where=(s.xc >= 1.0)[:, None])
    return s


def test_grid():
    xe = graded_lines(0, 2, [(1.0, 0.005), (1.3, 0.01)], spac=0.05, ratio=1.2)
    assert np.all(np.diff(xe) > 0)
    for p in (0.0, 1.0, 1.3, 2.0):
        assert np.min(np.abs(xe - p)) < 1e-12, p
    h = np.diff(xe)
    assert h.max() <= 0.05 * 1.5 and h[np.searchsorted(xe, 1.0)] <= 0.0051
    assert np.all(h[1:] / h[:-1] < 1.21 * 1.5) and np.all(h[:-1] / h[1:] < 1.21 * 1.5)


def test_conformal_deposit_exact():
    s = gate_stack()
    s.deposit("oxide", 0.2)
    H = s.surface()[:, 0]
    for x, h in zip(s.xc, H):
        exact = -0.45 if x < 1 else min(-0.2, -0.25 - np.sqrt(max(0.04 - (x - 1) ** 2, 0)) if x - 1 < 0.2 else -0.2)
        assert abs(h - exact) < 1e-12, (x, h, exact)


def test_spacer():
    s = gate_stack()
    s.deposit("oxide", 0.2)
    s.etch_dry("oxide", 0.2)
    T = s.thickness("oxide")[:, 0]
    assert T[s.xc < 0.99].max() < 1e-9           # cleared off the gate top
    assert T[s.xc > 1.25].max() < 1e-9            # and off the flat
    foot = s.xc[(T > 1e-3) & (s.xc > 1)].max() - 1
    assert 0.15 < foot <= 0.2, foot
    assert abs(T[np.argmax(s.xc > 1)] - 0.25) < 0.01  # full gate height at the wall


def test_etch_stops_on_other_material():
    s = gate_stack()
    s.deposit("nitride", 0.05)
    removed = s.etch_dry("poly", 1.0)
    assert removed.max() == 0.0                    # nitride on top protects poly
    s.etch_all("nitride")
    assert s.thickness("nitride").max() == 0.0
    s.etch_dry("poly", 0.1)
    assert abs(s.thickness("poly").max() - 0.15) < 1e-12


def test_isotropic_and_cmp():
    xe = graded_lines(0, 1, [], spac=0.02)
    s = Stack(xe, [0, 0.1], 2.0)
    s.deposit("oxide", 0.1)
    s.etch_isotropic("oxide", 0.05)
    assert np.allclose(s.thickness("oxide"), 0.05)
    s.deposit("nitride", 0.3)
    s.cmp(-0.1)
    assert np.allclose(s.surface(), -0.1)
    assert np.allclose(s.thickness("nitride"), 0.05)


def test_mask_coverage():
    xc = np.array([0.5, 1.5, 2.5])
    zc = np.array([0.5, 1.5])
    square = np.array([[1, 0], [2, 0], [2, 2], [1, 2]], float)
    cov = coverage([square], xc, zc)
    assert cov.tolist() == [[False, False], [True, True], [False, False]]


# ------------------------------------------------------------- audit 2026-12-16
def test_grid_ends_exact_and_guards():
    """An anchor within TOL of an end must not move the end (audit P1.10)."""
    import pytest
    xe = graded_lines(0.0, 1.0, [(1.0 - 5e-7, 0.01), (5e-7, 0.01)], spac=0.1)
    assert xe[0] == 0.0 and xe[-1] == 1.0 and np.all(np.diff(xe) > 0)
    assert graded_lines(0.0, 5e-7).tolist() == [0.0, 5e-7]
    with pytest.raises(ValueError):
        graded_lines(0.0, 1.0, spac=0.0)
    lo_hi = graded_lines(0.0, 1.0, spac=0.1, end_spac=0.01, end_spac_hi=0.05)
    assert abs(np.diff(lo_hi)[0] - 0.01) < 2e-3 and abs(np.diff(lo_hi)[-1] - 0.05) < 1e-2


def test_shrink_unites_touching_shapes():
    import pytest
    pytest.importorskip("gdstk")
    from process3d.masks import transformed
    a = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)
    b = a + (1.0, 0.0)                                       # touches a along x = 1
    polys = transformed([a, b], shrink=0.1)
    cov = coverage(polys, np.array([1.0]), np.array([0.5]))
    assert cov[0, 0]                                         # no slit at the shared edge


def _layout_gds(tmp_path):
    import json
    import gdstk
    lib = gdstk.Library(unit=1e-6)
    cell = lib.new_cell("TOP")
    cell.add(gdstk.rectangle((-1.0, 0.0), (2.0, 4.0), layer=1))   # crosses the left border
    cell.add(gdstk.rectangle((5.05, 0.0), (6.0, 4.0), layer=2))   # just right of the window
    lib.write_gds(str(tmp_path / "t.gds"))
    (tmp_path / "dev.json").write_text(json.dumps(
        {"gds": "t.gds", "devices": {"d": {"cell": "TOP", "window": [[0, 0], [5, 4]]}}}))
    from process3d import masks as mk
    return mk.load_layout3d(tmp_path / "dev.json", "d", {"A": (1, 0), "B": (2, 0)})


def test_mask_transform_before_window_clip(tmp_path):
    """grow/shrink act on the drawn shapes, not on shapes cut at the window (audit P1.8):
    a shrink does not notch a shape at the window border, a grow brings in a shape that
    lies just outside."""
    import pytest
    pytest.importorskip("gdstk")
    from process3d import masks as mk
    lay = _layout_gds(tmp_path)
    xc, zc = np.array([0.05, 1.0, 4.97]), np.array([2.0])
    shr = mk.coverage(mk.transformed(lay.polygons["A"], shrink=0.2), xc, zc)
    assert shr[0, 0] and shr[1, 0]                           # x = 0.05 stays covered
    grown = mk.coverage(mk.transformed(lay.polygons["B"], grow=0.1), xc, zc)
    assert grown[2, 0]                                       # 5.05 - 0.1 < 4.97


def _deck_run(deck, tmp_path):
    from process3d import masks as mk
    from process3d.deck import Process3D
    lay = mk.Layout3D(1.0, 0.4, polygons={}, labels={})
    p = Process3D(deck, lay, tmp_path, log=lambda *a: None)
    p.run()
    return p


def test_deck_continuation_cmp_and_implant_order(tmp_path):
    """Backslash continuations join; `etch cmp y=` works without a material; the implant
    species may stand anywhere on the card (audit P2.12)."""
    deck = """maskgrid spac=0.2
line y loc=0 spac=0.005
line y loc=2 \\
     spac=0.2
initialize boron conc=1e15
deposit oxide thick=0.3
etch cmp y=-0.1
implant dose=1e13 energy=20 boron
"""
    p = _deck_run(deck, tmp_path)
    assert np.allclose(p.stack.thickness("oxide"), 0.1)
    dose = (p.mesh.fields["boron"] * p.mesh.volume()).sum() * 1e-4 / 0.4
    assert dose > 0.99e13


def test_view_cells_many_layers():
    """Viewing cells split at every layer change, whatever the layer count (audit P1.10:
    the key packing wrapped at 64 layers)."""
    from process3d.columns import ColumnMesh
    from process3d.deck import view_cells
    s = Stack(np.array([0.0, 1.0]), np.array([0.0, 1.0]), 1.0)
    for k in range(70):
        s.deposit("oxide" if k % 2 else "nitride", 0.001)
    m = ColumnMesh(s, [(0, 0.01), (1, 0.1)], h_if=0.0005)
    first, last, _ = view_cells(m)
    assert all(len(set(m.layer[a:b + 1])) == 1 for a, b in zip(first, last))
    assert len(set(m.layer[first])) == len(s.layers)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)


def test_transformed_without_gdstk(monkeypatch):
    """Re-audit F4: a plain (or shifted) mask needs no gdstk; only a grow or shrink does."""
    from process3d import masks as mk
    monkeypatch.setitem(sys.modules, "gdstk", None)          # import gdstk -> ImportError
    sq = [np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)]
    out = mk.transformed(sq, shift_x=0.5)
    np.testing.assert_allclose(out[0][:, 0], [0.5, 1.5, 1.5, 0.5])
    assert len(mk.transformed(sq)) == 1
    try:
        mk.transformed(sq, grow=0.1)
    except ImportError:
        pass
    else:
        raise AssertionError("a grow needs gdstk")
