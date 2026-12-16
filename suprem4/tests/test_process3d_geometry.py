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


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
