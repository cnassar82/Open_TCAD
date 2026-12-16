#!/usr/bin/env python3
"""process3d modules 3 and 5: diffusion (SUPREM-IV Fermi model) and emulated oxidation.

References are exact solutions where one exists (Deal-Grove, the Grove-Leistiko-Sah
moving boundary with segregation) and SUPREM-IV runs of the same small structures
otherwise (numbers recorded 2026-12-15 from suprem4/bin/suprem4, decks in the docstrings;
SUPREM4_AUTO_REGRID=0 so SUPREM keeps the line grid).
"""
import math
import sys
from pathlib import Path

import numpy as np
from scipy.special import erfc

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from process3d.columns import ColumnMesh  # noqa: E402
from process3d.diffuse import Diffuser  # noqa: E402
from process3d.grid import graded_lines  # noqa: E402
from process3d.implant import implant  # noqa: E402
from process3d.models import Models  # noqa: E402
from process3d.oxidize import SI_RATIO, oxidize, oxidizing_interface  # noqa: E402
from process3d.stack import Layer, Stack  # noqa: E402

QUIET = dict(log=lambda *a: None)
BG = [(0, 0.002), (0.6, 0.005), (3, 0.1)]
T1000 = 1273.0


class State:
    """What oxidize() needs: stack, mesh, models."""

    def __init__(self, stack, models=None, background=BG, h_if=0.002):
        self.stack = stack
        self.models = models or Models()
        self.mesh = ColumnMesh(stack, background, h_if=h_if)


def flat_state(**kw):
    return State(Stack(np.linspace(0, 1, 4), np.linspace(0, 0.2, 3), 3.0), **kw)


def column(m, species, material="silicon", col=4):
    sel = (m.col == col) & (m.mat == material)
    return 0.5 * (m.y0 + m.y1)[sel], m.fields[species][sel], sel


def total(m, species):
    return float((m.fields[species] * m.volume()).sum())


# ----------------------------------------------------------------- diffusion
def test_fermi_boron_matches_suprem():
    """B 5e14 30 keV (pearson), 1000 C 30 min nitrogen, P 1e15 background, `method fermi`.
    SUPREM-IV values at x=0.5 (silicon), tensor line grid as BG."""
    st = flat_state()
    m = st.mesh
    m.add_field("phosphorus")[:] = 1e15
    implant(m, "boron", 5e14, 30, **QUIET)
    Diffuser(m, st.models, **QUIET).anneal(lambda t: T1000, 1800.0)
    y, c, _ = column(m, "boron")
    ref = {0.10: 1.565e19, 0.20: 1.277e19, 0.30: 4.778e18, 0.35: 1.457e18}
    for depth, value in ref.items():
        assert abs(np.interp(depth, y, c) / value - 1) < 0.06, (depth, np.interp(depth, y, c))
    dose = total(m, "boron") * 1e-4 / 0.2
    assert abs(dose / 4.0228e14 - 1) < 0.01, dose      # out-diffusion to the gas as SUPREM


def test_fermi_phosphorus_matches_suprem():
    st = flat_state()
    m = st.mesh
    m.add_field("boron")[:] = 1e15
    implant(m, "phosphorus", 5e14, 30, **QUIET)
    Diffuser(m, st.models, **QUIET).anneal(lambda t: T1000, 1800.0)
    y, c, _ = column(m, "phosphorus")
    ref = {0.0: 6.059e18, 0.10: 1.481e19, 0.20: 5.832e18}
    for depth, value in ref.items():
        assert abs(np.interp(depth, y, c) / value - 1) < 0.12, (depth, np.interp(depth, y, c))
    dose = total(m, "phosphorus") * 1e-4 / 0.2
    assert abs(dose / 2.5839e14 - 1) < 0.02, dose


# ----------------------------------------------------------------- oxidation
def test_flat_deal_grove():
    """Flat wet oxidation is exact Deal-Grove (SUPREM-IV 1D: 0.2546 um)."""
    st = flat_state()
    st.mesh.add_field("boron")[:] = 1e16
    oxidize(st, "weto2", lambda t: T1000, 1800.0, oed=False, **QUIET)
    B, BA, _, _ = st.models.oxide_rates("weto2", 100, T1000)
    A = B / BA
    exact = 0.5 * (-A + math.sqrt(A * A + 4 * B * 1800.0))
    ks, x, top, _ = oxidizing_interface(st.stack)
    assert np.allclose(x, exact, rtol=1e-6), (x.min(), exact)
    assert np.allclose(top, SI_RATIO * exact, rtol=1e-6)
    assert abs(exact / 0.2546 - 1) < 0.01


def gls_exact(models, species, B, t, Cb):
    """Grove-Leistiko-Sah: parabolic growth, immobile oxide, interface equilibrium."""
    D = sum(models.diff_terms(species, "silicon", T1000)[0].values()) * 1e8
    k, _ = models.segregation(species, "silicon", "oxide", T1000)
    lam = SI_RATIO * math.sqrt(B)
    a = k / SI_RATIO - 1
    E = erfc(lam / (2 * math.sqrt(D)))
    G = math.sqrt(D) * math.exp(-lam ** 2 / (4 * D)) / math.sqrt(math.pi)
    K = a * (lam / 2) * Cb / (G + a * (lam / 2) * E)
    return lambda y: Cb - K * erfc(y / (2 * math.sqrt(D * t)))


def test_moving_boundary_segregation_exact():
    """Pile-down (B) and snowplow (P) at a moving Si/SiO2 interface vs the exact solution."""
    for species, depths in (("boron", (0.0, 0.01, 0.03, 0.1)), ("phosphorus", (0.0, 0.01, 0.03, 0.1))):
        M = Models()
        M.card(f"{species} oxide D.0=0 Dix.0=0 Dip.0=0 Dim.0=0 Dimm.0=0")
        seg = M.segregation
        M.segregation = lambda s, a, b, T, seg=seg: (lambda r: (r[0], 1e3) if r[0] else r)(seg(s, a, b, T))
        B = 0.4 / 3600.0
        M.oxide_rates = lambda amb, o, T, material="silicon": (B, 1e3, 0.0, 1.0)
        st = flat_state(models=M)
        st.mesh.add_field(species)[:] = 1e16
        before = total(st.mesh, species)
        oxidize(st, "weto2", lambda t: T1000, 3600.0, oed=False, **QUIET)
        assert abs(total(st.mesh, species) / before - 1) < 1e-5
        exact = gls_exact(M, species, B, 3600.0, 1e16)
        m = st.mesh
        _, c, sel = column(m, species)
        y0, y1 = m.y0[sel], m.y1[sel]
        s = SI_RATIO * math.sqrt(B * 3600.0)
        assert abs(y0[0] - s) < 1e-6                        # interface position
        for d in depths:                                    # cell averages of the exact profile
            i = int(np.searchsorted(y1, s + d))
            yy = np.linspace(y0[i], y1[i], 21)
            want = np.trapezoid(exact(yy), yy) / (y1[i] - y0[i])
            assert abs(c[i] / want - 1) < 0.05, (species, d, c[i], want)


def test_oxidation_dose_converges():
    """Dry 1000 C 60 min, B 1e16: interface mesh and substeps do not change the answer."""
    out = []
    for h_if, mg in ((0.002, 1.0), (0.0005, 0.25)):
        st = flat_state(h_if=h_if)
        st.mesh.add_field("boron")[:] = 1e16
        oxidize(st, "dryo2", lambda t: T1000, 3600.0, oed=False, max_growth=mg, **QUIET)
        _, _, ox = column(st.mesh, "boron", "oxide")
        out.append((st.mesh.fields["boron"][ox] * st.mesh.h[ox]).sum())
    assert abs(out[1] / out[0] - 1) < 0.03, out


def locos_state():
    xe = graded_lines(0.0, 2.0, [(1.0, 0.01)], spac=0.05)
    xc = 0.5 * (xe[1:] + xe[:-1])
    stack = Stack(xe, np.array([0.0, 0.1]), 3.0)
    stack.layers.append(Layer("oxide", np.full(stack.shape, 0.02)))
    stack.layers.append(Layer("nitride", np.where(xc[:, None] < 1.0, 0.1, 0.0) * np.ones((1, 1))))
    st = State(stack, background=[(0, 0.005), (0.5, 0.02), (3, 0.2)])
    st.mesh.add_field("boron")[:] = 1e16
    return st, xc


def test_locos_birds_beak_matches_suprem():
    """20 nm pad, 100 nm nitride on x < 1, wet 1000 C 60 min. SUPREM-IV 2D (default
    oxidation model) oxide thickness along x; the emulation has no fitted parameter."""
    st, xc = locos_state()
    oxidize(st, "weto2", lambda t: T1000, 3600.0, oed=False, **QUIET)
    _, x, _, _ = oxidizing_interface(st.stack)
    x = x[:, 0]
    suprem = {0.6: 0.0512, 0.7: 0.0998, 0.8: 0.1791, 0.9: 0.2773, 1.0: 0.3562, 1.2: 0.4062, 1.4: 0.4172}
    for xv, ref in suprem.items():
        got = np.interp(xv, xc, x)
        tol = 0.13 if xv < 0.65 else 0.10
        assert abs(got / ref - 1) < tol, (xv, got, ref)
    assert np.all(np.diff(x[xc < 1.0]) >= -1e-6)          # beak grows toward the edge


def test_oed_matches_suprem_two_dim():
    """B 1e13 60 keV, dry 1000 C 60 min: OED (theta from the cards) vs SUPREM-IV
    `method two.dim`; without OED it equals `method fermi`."""
    ref = {False: {0.30: 2.293e17, 0.40: 7.378e16, 0.45: 3.097e16},
           True: {0.30: 2.112e17, 0.40: 1.033e17, 0.45: 5.985e16}}
    for oed, tol in ((False, 0.03), (True, 0.15)):
        st = flat_state()
        st.mesh.add_field("phosphorus")[:] = 1e15
        implant(st.mesh, "boron", 1e13, 60, **QUIET)
        oxidize(st, "dryo2", lambda t: T1000, 3600.0, oed=oed, **QUIET)
        y, c, _ = column(st.mesh, "boron")
        for d, value in ref[oed].items():
            assert abs(np.interp(d, y, c) / value - 1) < tol, (oed, d, np.interp(d, y, c))


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
