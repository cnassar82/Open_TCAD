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
    `method two.dim`; without OED it equals `method fermi`. The OED reference is SUPREM-IV with the
    defaults of 2026-12-25 (theta 5.711 / 0.70 eV; the earlier 0.35 / 0.5481 eV gave 2.112e17,
    1.033e17 and 5.985e16)."""
    ref = {False: {0.30: 2.293e17, 0.40: 7.378e16, 0.45: 3.097e16},
           True: {0.30: 1.646e17, 0.40: 1.194e17, 0.45: 9.463e16}}
    for oed, tol in ((False, 0.03), (True, 0.15)):
        st = flat_state()
        st.mesh.add_field("phosphorus")[:] = 1e15
        implant(st.mesh, "boron", 1e13, 60, **QUIET)
        oxidize(st, "dryo2", lambda t: T1000, 3600.0, oed=oed, **QUIET)
        y, c, _ = column(st.mesh, "boron")
        for d, value in ref[oed].items():
            assert abs(np.interp(d, y, c) / value - 1) < tol, (oed, d, np.interp(d, y, c))


# ------------------------------------------------------------- audit 2026-12-16
def test_no_oed_under_poly_gate():
    """Re-oxidising a poly gate injects no interstitials into the channel under the gate
    oxide (audit P0.2): with OED on, the channel boron equals the OED-off run."""
    out = {}
    for oed in (False, True):
        stack = Stack(np.linspace(0, 1, 4), np.linspace(0, 0.2, 3), 3.0)
        stack.deposit("oxide", 0.01)
        stack.deposit("poly", 0.2)
        st = State(stack)
        st.mesh.add_field("boron")[:] = 1e15
        implant(st.mesh, "boron", 1e13, 30, **QUIET)
        oxidize(st, "dryo2", lambda t: T1000, 1800.0, oed=oed, **QUIET)
        out[oed] = column(st.mesh, "boron")[1]
    assert np.allclose(out[True], out[False], rtol=1e-6), np.abs(out[True] / out[False] - 1).max()


def test_dry_oxidation_masked_by_nitride():
    """Dry oxidation does not grow the pad oxide far under the nitride (audit P0.3: the
    thin-oxide term grew 5.8 nm everywhere under the mask)."""
    st, xc = locos_state()
    oxidize(st, "dryo2", lambda t: T1000, 3600.0, oed=False, **QUIET)
    _, x, _, _ = oxidizing_interface(st.stack)
    assert abs(np.interp(0.3, xc, x[:, 0]) - 0.02) < 2e-4
    assert np.interp(1.8, xc, x[:, 0]) > 0.05                # open: grows


def test_heavy_ptype_low_temperature_finite():
    """n/ni = h + sqrt(h^2 + 1) cancels to 0 for p-type with |net| >> ni (audit P0.4: 0,
    then inf/NaN in D and the field). The solid-solubility clamp keeps real anneals away
    from it, so force the ratio: ni 1e10, no clamp, B 1e20."""
    from process3d.diffuse import electrons
    st = flat_state()
    st.models.ni = lambda mat, T: 1e10
    st.models.solid_solubility = lambda sp_, T: None
    st.mesh.add_field("boron")[:] = 1e20
    eta = electrons(st.models, st.mesh.fields, st.mesh, 623.0)
    si = st.mesh.mat == "silicon"
    assert np.all(np.isfinite(eta)) and np.allclose(eta[si], 1e10 / 1e20, rtol=1e-9, atol=0)
    st.mesh.fields["boron"][:] = 0.0
    st.mesh.add_field("phosphorus")[:] = 1e20
    eta = electrons(st.models, st.mesh.fields, st.mesh, 623.0)
    assert np.allclose(eta[si], 1e20 / 1e10, rtol=1e-9, atol=0)


def test_slow_diffuser_no_top_cell_pileup():
    """Arsenic at 900 C under fast oxidation (Peclet 5 in the top half cell): the uptake
    carries the lattice flow, no artificial top-cell pile-up (audit P0.5: 4.5x the exact
    Grove-Leistiko-Sah value)."""
    T = 1173.0
    M = Models()
    M.card("arsenic oxide D.0=0 Dix.0=0 Dip.0=0 Dim.0=0 Dimm.0=0")
    seg = M.segregation
    M.segregation = lambda s, a, b, T, seg=seg: (lambda r: (r[0], 1e3) if r[0] else r)(seg(s, a, b, T))
    B = 0.4 / 3600.0
    M.oxide_rates = lambda amb, o, T, material="silicon": (B, 1e3, 0.0, 1.0)
    st = flat_state(models=M)
    st.mesh.add_field("arsenic")[:] = 1e16
    before = total(st.mesh, "arsenic")
    oxidize(st, "weto2", lambda t: T, 3600.0, oed=False, **QUIET)
    assert abs(total(st.mesh, "arsenic") / before - 1) < 1e-5
    _, c, _ = column(st.mesh, "arsenic")
    # exact: interface 3.5e16 in a boundary layer thinner than the cell (average 3.48e16)
    assert c[0] < 4e16 and c[1] < 1.3e16, c[:3]


def test_oed_retards_vacancy_phosphorus():
    """Phosphorus has no Fi card: its neutral part is interstitial (Dix), its n/ni and
    (n/ni)^2 parts vacancy (Dvm, Dvmm). Interstitial supersaturation must enhance intrinsic
    P and retard n+ P (audit P1.9: one intrinsic Fi enhanced both)."""
    st = flat_state()
    m = st.mesh
    d = Diffuser(m, st.models, **QUIET)
    si = m.mat == "silicon"
    for conc, enhanced in ((1e15, True), (2e20, False)):
        m.fields.clear()
        m.add_field("phosphorus")[:] = conc
        from process3d.diffuse import electrons
        eta = electrons(st.models, m.fields, m, T1000)
        d.supersat = None
        D0 = d.diffusivity("phosphorus", T1000, eta)[si]
        d.supersat = np.where(si, 1.0, 0.0)                  # C_I = 2 C_I*
        D1 = d.diffusivity("phosphorus", T1000, eta)[si]
        assert (D1 > D0).all() if enhanced else (D1 < D0).all(), (conc, D1[0] / D0[0])
    # boron keeps its card Fi = 0.94
    m.fields.clear()
    m.add_field("boron")[:] = 1e15
    eta = electrons(st.models, m.fields, m, T1000)
    d.supersat = None
    D0 = d.diffusivity("boron", T1000, eta)[si]
    d.supersat = np.where(si, 1.0, 0.0)
    D1 = d.diffusivity("boron", T1000, eta)[si]
    assert np.allclose(D1 / D0, 0.94 * 2 + 0.06 / 2)


def test_oed_reaches_under_mask_on_coarse_columns():
    """Columns wider than the 0.2 um OED blocks: no empty block may cut the lateral
    interstitial flow under a nitride mask (audit P1.9: s was exactly 0 there)."""
    from process3d.oxidize import supersaturation

    def edge_s(n):
        xe = np.linspace(0, 3.9, n + 1)
        stack = Stack(xe, np.array([0.0, 0.1]), 3.0)
        xc = stack.xc
        stack.layers.append(Layer("oxide", np.full(stack.shape, 0.02)))
        stack.layers.append(Layer("nitride", np.where(xc[:, None] < 1.95, 0.1, 0.0) * np.ones((1, 1))))
        m = ColumnMesh(stack, [(0, 0.005), (0.5, 0.02), (3, 0.2)])
        v = np.where(xc[:, None] < 1.95, 0.0, 1e-5) * np.ones((1, 1))
        s = supersaturation(m, Models(), T1000, v, 1e-5)
        nz = stack.shape[1]
        top = [s[np.nonzero((m.col == i * nz) & (m.mat == "silicon"))[0][0]] for i in range(len(xc))]
        return np.interp([0.45, 1.05, 1.65], xc, top)
    fine, coarse = edge_s(78), edge_s(13)                     # 0.05 and 0.3 um columns
    assert (fine > 0.05).all()
    assert np.allclose(coarse, fine, rtol=0.05), (fine, coarse)


def test_segregation_split_cards():
    """Seg on `A /B`, Trn on `B /A`: both used (audit P2.9: Trn read as 0)."""
    M = Models()
    M.card("boron silicon /oxide Seg.0=1126 Seg.E=0.91 Trn.0=0")
    M.card("boron oxide /silicon Trn.0=7.4e-7 Trn.E=0")
    m, h = M.segregation("boron", "silicon", "oxide", T1000)
    assert m is not None and h > 0
    assert abs(h / (math.sqrt(m) * 7.4e-7) - 1) < 1e-12


def test_above_solubility_matches_suprem():
    """Boron and arsenic diffuse as their active part (SUPREM BAsblock_set), arsenic with
    its clusters C / (1 + (Ctn n)^2), and implanted boron above act.thresh activates with
    act.tau (SUPREM activation kinetics: about 5 min at 900 C). Audit P2.8: the inactive
    part diffused (B tail 680x at 0.16 um). SUPREM-IV `method fermi` 2026-12-16, line grid
    as BG, P / B 1e15 background, 30 min N2. Boron: SUPREM with formula="0.5" (0.5 s
    steps): its default ~100 s steps against tau ~300 s leave a split error (B at 0.16 um
    1.1e17 instead of 6.7e17). Arsenic (no kinetics): SUPREM's default steps."""
    cases = (("boron", "phosphorus", 10, 1173.0,
              {0.02: 6.932e20, 0.06: 3.246e20, 0.08: 9.255e19, 0.10: 6.372e19, 0.12: 4.887e19,
               0.15: 5.627e18, 0.17: 3.142e16, 0.18: 1.397e15}, 4.782e15,
              {0.02: 0.03, 0.15: 0.2, 0.17: 0.3, 0.18: 0.3}, (0.1811, 0.002)),
             ("arsenic", "boron", 50, 1273.0, {0.02: 6.268e19, 0.05: 9.226e19, 0.08: 1.051e20,
                                                0.12: 1.044e20, 0.16: 8.741e19, 0.20: 5.802e19,
                                                0.25: 1.24e19}, 1.9228e15, {}, None))
    for sp_, bg, E, T, ref, dose_ref, tols, xj in cases:
        st = flat_state()
        m = st.mesh
        m.add_field(bg)[:] = 1e15
        implant(m, sp_, 5e15, E, **QUIET)
        Diffuser(m, st.models, **QUIET).anneal(lambda t: T, 1800.0)
        y, c, _ = column(m, sp_)
        tol = 0.03
        for d, v in ref.items():
            tol = tols.get(d, tol)
            assert abs(np.interp(d, y, c) / v - 1) < tol, (sp_, d, np.interp(d, y, c), v)
        assert abs(total(m, sp_) * 1e-4 / 0.2 / dose_ref - 1) < 0.02
        if xj:
            i = int(np.nonzero(c < 1e15)[0][0])
            got = np.interp(1e15, [c[i], c[i - 1]], [y[i], y[i - 1]])
            assert abs(got - xj[0]) < xj[1], (got, xj)

def test_consumed_poly_keeps_dose():
    """A 20 nm doped poly film oxidised away in wet O2 keeps its dose (audit P2.5: the
    slab keeper lost the dose of a vanished layer, 14 % was kept). The remainder is
    phosphorus leaving through the oxide to the gas (~0.5 %)."""
    stack = Stack(np.linspace(0, 1, 4), np.linspace(0, 0.2, 3), 3.0)
    stack.deposit("oxide", 0.01)
    stack.deposit("poly", 0.02)
    st = State(stack)
    m = st.mesh
    f = m.add_field("phosphorus")
    f[m.mat == "poly"] = 1e20
    b0 = total(m, "phosphorus")
    oxidize(st, "weto2", lambda t: T1000, 1800.0, oed=False, **QUIET)
    assert st.stack.thickness("poly").max() < 1e-6
    assert total(st.mesh, "phosphorus") / b0 > 0.99


def test_used_up_poly_does_not_oxidise_the_substrate():
    """Re-audit F1: a poly film used up within a substep stops the growth there, and the
    interface coupling stays with the poly; the substrate under the gate oxide keeps its
    lattice and dose (it used to take the poly's whole substep growth)."""
    from process3d.oxidize import grow, moving_interface, slab_keeper
    stack = Stack(np.linspace(0, 1, 4), np.linspace(0, 0.2, 3), 3.0)
    stack.deposit("oxide", 0.01)
    stack.deposit("poly", 0.002)
    st = State(stack)
    st.mesh.add_field("boron")[st.mesh.mat == "silicon"] = 1e17
    ks, *_ = oxidizing_interface(stack)
    assert (ks == 2).all()
    dx = np.full(ks.shape, 0.01)                         # far more than 2 nm of poly can give
    new = stack.copy()
    grown, ks_g = grow(new, dx, ks)
    np.testing.assert_array_equal(ks_g, ks)              # the oxide above the poly existed already
    np.testing.assert_allclose(grown, 0.002 / SI_RATIO, rtol=1e-12)
    assert new.thickness("poly").max() < 1e-12
    follow = stack.layers[2].uids
    mesh = st.mesh.remapped(new, transfer=slab_keeper(follow), follow_top=follow)
    sinks = moving_interface(mesh, grown / 10.0, lambda n, m: (None, 0.0), ["boron"], ks=ks_g)
    touched = set()
    for a, b_, *_ in sinks[None] + sinks.get("boron", []):
        touched |= set(np.asarray(a).tolist()) | set(np.asarray(b_).tolist())
    touched.discard(-1)
    assert not (mesh.mat[sorted(touched)] == "silicon").any() if touched else True


def test_grow_reports_shifted_layer_indices():
    """Re-audit F6: bare silicon in some columns and bare poly over nitride in others oxidise
    in one substep. The oxide inserted above the silicon moves the poly up one index; grow()
    reports the new indices. With the old indices the poly columns lost their interface
    coupling: 27 % less phosphorus in their oxide than the same poly stack everywhere."""
    from process3d.oxidize import grow
    def stack(cols):
        st = Stack(np.linspace(0, 1, 4), np.linspace(0, 0.2, 3), 3.0)
        mask = np.zeros(st.shape, bool)
        mask[cols] = True
        st.layers.append(Layer("nitride", np.where(mask, 0.01, 0.0)))
        st.layers.append(Layer("poly", np.where(mask, 0.1, 0.0)))
        return st, mask
    st, mask = stack(slice(0, 2))
    ks, *_ = oxidizing_interface(st)
    new = st.copy()
    _, ks_g = grow(new, np.full(ks.shape, 0.005), ks)
    assert {new.layers[k].material for k in ks_g[mask]} == {"poly"}
    assert {new.layers[k].material for k in ks_g[~mask]} == {"silicon"}

    def p_in_oxide(cols):
        st, _ = stack(cols)
        s_ = State(st)
        s_.mesh.add_field("phosphorus")[s_.mesh.mat == "poly"] = 1e20
        oxidize(s_, "dryo2", lambda t: 1173.0, 600.0, oed=False, **QUIET)
        m = s_.mesh
        sel = (m.col == 0) & (m.mat == "oxide")
        return float((m.fields["phosphorus"] * m.h)[sel].sum())
    ref = p_in_oxide(slice(None))                         # poly everywhere: no index shift
    assert abs(p_in_oxide(slice(0, 2)) / ref - 1) < 1e-3


def test_poly_oxidises_like_111_silicon():
    """Re-audit F3: poly takes SUPREM's <111> oxide parameters, the thin-oxide C and L as
    well as B/A, on any wafer orientation (with the silicon C, L it grew 13 % too little in
    dry O2 at 900 C, 30 min)."""
    def run(poly, orient):
        stack = Stack(np.linspace(0, 1, 4), np.linspace(0, 0.2, 3), 3.0)
        if poly:
            stack.deposit("poly", 0.2)
        st = State(stack)
        oxidize(st, "dryo2", lambda t: 1173.0, 1800.0, orient=orient, oed=False, **QUIET)
        return st.stack.thickness("oxide").mean()
    si111 = run(False, 111)
    assert abs(run(True, 100) / si111 - 1) < 1e-9
    assert run(False, 100) < 0.8 * si111


def test_boron_activation_transient_matches_suprem():
    """Implanted boron above act.thresh starts inactive and activates with act.tau (about
    5 min at 900 C), so it hardly moves at first. B 5e15 10 keV, 5 min 900 C N2 against
    SUPREM-IV `method fermi formula="0.25"` (converged steps) 2026-12-16; without the
    kinetics 3D had 3.8e19 at 0.10 um (SUPREM 5.0e18)."""
    ref = {0.06: 4.556e20, 0.08: 6.333e19, 0.09: 3.874e19, 0.10: 4.986e18, 0.11: 7.850e17,
           0.12: 3.966e16}
    st = flat_state()
    m = st.mesh
    m.add_field("phosphorus")[:] = 1e15
    implant(m, "boron", 5e15, 10, **QUIET)
    Diffuser(m, st.models, **QUIET).anneal(lambda t: 1173.0, 300.0)
    y, c, _ = column(m, "boron")
    for d, v in ref.items():
        assert abs(np.interp(d, y, c) / v - 1) < 0.05, (d, np.interp(d, y, c), v)
    # the stored active state: at most the boron, and below it in the plateau
    a = m.fields["active_boron"]
    assert (a <= m.fields["boron"] * (1 + 1e-9)).all()
    assert np.interp(0.04, y, column(m, "active_boron")[1]) < 0.5 * np.interp(0.04, y, c)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
