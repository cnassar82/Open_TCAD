#!/usr/bin/env python3
"""process3d module 2: 3D implant against SUPREM-IV's model and basic invariants."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from process3d.columns import ColumnMesh  # noqa: E402
from process3d.grid import graded_lines  # noqa: E402
from process3d.implant import Pearson, fgtmom, implant  # noqa: E402
from process3d.stack import Stack  # noqa: E402

QUIET = dict(log=lambda *a: None)
BG = [(0, 0.0005), (0.5, 0.002), (2, 0.1)]


def window_dose(m, material=None):
    v = m.fields["boron"] * m.volume()
    if material:
        v = v[m.mat == material]
    area = np.ptp(m.stack.xe) * np.ptp(m.stack.ze)
    return v.sum() * 1e-4 / area


def test_pearson_inverse():
    p = Pearson(*fgtmom(5, 3, 60.0)[:4])
    for f in (0.01, 0.3, 0.9):
        assert abs(p.cum(p.zeqv(f)) / p.area - f) < 1e-9


def test_dose_conserved_flat():
    s = Stack(np.linspace(0, 1, 6), np.linspace(0, 0.2, 3), 2.0)
    m = ColumnMesh(s, BG, h_if=0.0005)
    implant(m, "boron", 5e12, 60, **QUIET)
    assert abs(window_dose(m) / 5e12 - 1) < 1e-7


def test_screen_oxide_dual_tilted_conserved():
    s = Stack(np.linspace(0, 1, 6), np.linspace(0, 0.2, 3), 2.0)
    s.deposit("oxide", 0.025)
    m = ColumnMesh(s, BG, h_if=0.0005)
    implant(m, "boron", 5e12, 60, model="dualpearson", tilt=7, rotation=30, **QUIET)
    assert abs(window_dose(m) / 5e12 - 1) < 2e-3


def resist_edge(tilt, rotation=0.0):
    xe = graded_lines(0, 2, [(1.0, 0.01)], spac=0.05)
    s = Stack(xe, [0, 0.1], 2.0)
    s.deposit("photoresist", 1.0)
    s.etch_dry("photoresist", 2.0, where=(s.xc >= 1.0)[:, None])   # open for x > 1
    m = ColumnMesh(s, BG, h_if=0.0005)
    implant(m, "boron", 5e12, 60, tilt=tilt, rotation=rotation, **QUIET)
    nz = s.shape[1]
    sheet = np.zeros(s.shape[0])
    v = m.fields["boron"] * m.h
    np.add.at(sheet, m.col[m.mat == "silicon"] // nz, v[m.mat == "silicon"])
    return s.xc, sheet * 1e-4


def test_mask_edge_and_tilt_shadow():
    xc, d0 = resist_edge(0.0)
    assert abs(d0[xc > 1.6].mean() / 5e12 - 1) < 1e-3          # open: full dose
    assert d0[xc < 0.4].max() < 1e-6 * 5e12                     # under thick resist: none
    half = np.interp(1.0, xc, d0) / 5e12
    assert abs(half - 0.5) < 0.05, half                         # 1/2 erfc at the edge
    xc, d7 = resist_edge(7.0, 0.0)          # beam toward +x: the resist wall shadows x > 1
    x50_0 = np.interp(0.5 * 5e12, d0, xc)
    x50_7 = np.interp(0.5 * 5e12, d7, xc)
    assert x50_7 - x50_0 > 0.05, (x50_0, x50_7)                 # 1 um resist, tan 7 deg ~ 0.12


def test_against_suprem_1d():
    exe = os.environ.get("TCAD_SUPREM4") or str(ROOT / "suprem4" / "bin" / "suprem4")
    if not os.access(exe, os.X_OK):
        print("skip: no SUPREM-IV binary")
        return
    work = Path(tempfile.mkdtemp(prefix="p3d_implant_"))
    deck = """line x loc=0 spac=0.25 tag=left
line x loc=1 spac=0.25 tag=right
line y loc=0 spac=0.001 tag=top
line y loc=0.5 spac=0.003
line y loc=2 spac=0.1 tag=bottom
region silicon xlo=left xhi=right ylo=top yhi=bottom
method keep.grid
initialize boron conc=1e10 orient=100
deposit oxide thick=0.025 divisions=25
implant boron dose=5e12 energy=60 dualpearson angle=7 rotation=30
select z=boron
print.1d x.val=0.5
quit
"""
    (work / "in").write_text(deck)
    sys.path.insert(0, str(ROOT / "suprem4" / "tests"))
    from suprem_env import suprem_env   # a raw build executable needs its data files
    run = subprocess.run([exe, "in"], cwd=work, env=suprem_env(Path(exe)), capture_output=True, text=True)
    assert run.returncode == 0, f"SUPREM-IV exit code {run.returncode}: {run.stderr[-500:]}"
    out = run.stdout
    ref = np.array(sorted({(float(w[0]), float(w[1]) - 1e10) for w in (l.split() for l in out.splitlines())
                           if len(w) == 3 and w[2] == "silicon"}))
    s = Stack(np.linspace(0, 1, 6), np.linspace(0, 0.2, 3), 2.0)
    s.deposit("oxide", 0.025)
    m = ColumnMesh(s, BG, h_if=0.0005)
    implant(m, "boron", 5e12, 60, model="dualpearson", tilt=7, rotation=30, **QUIET)
    sel = (m.col == 7) & (m.mat == "silicon")
    yc, c = 0.5 * (m.y0 + m.y1)[sel], m.fields["boron"][sel]
    body = ref[(ref[:, 1] > 1e16) & (ref[:, 0] < 0.28)]          # above the Pearson VI cutoff
    err = np.interp(body[:, 0], yc, c) / body[:, 1] - 1
    assert np.abs(err).max() < 0.08, err


def _sheet(s, m, species="boron", material="silicon"):
    nz = s.shape[1]
    out = np.zeros(s.shape[0])
    v = m.fields[species] * m.h
    sel = m.mat == material
    np.add.at(out, m.col[sel] // nz, v[sel])
    return out * 1e-4


def _gate(tilt):
    """0.1 um poly gate on 5 nm oxide, uniform x grid (mirror symmetric about x = 1)."""
    s = Stack(np.linspace(0, 2, 201), [0, 0.1], 2.0)
    s.deposit("oxide", 0.005)
    s.deposit("poly", 0.2)
    s.etch_dry("poly", 1.0, where=(np.abs(s.xc - 1.0) > 0.05)[:, None])
    m = ColumnMesh(s, BG, h_if=0.0005)
    implant(m, "boron", 1e13, 40, tilt=tilt, **QUIET)
    return s, m


def test_negative_tilt_mirrors_positive():
    """angle=-7 is the mirror image of angle=+7 (audit P0.6.1: the sign was dropped)."""
    sp, mp = _gate(7.0)
    sn, mn = _gate(-7.0)
    a, b = _sheet(sp, mp), _sheet(sn, mn)
    assert np.abs(a - b[::-1]).max() < 1e-6 * a.max()
    assert np.abs(a - b).max() > 0.05 * a.max()             # and they do differ


def test_narrow_gate_keeps_far_field_dose():
    """Dose blurred out of a narrow gate into gas is not rescaled into the far-field
    silicon (audit P0.6.3: global rescaling gave +2.4 %)."""
    s, m = _gate(0.0)
    far = np.abs(s.xc - 1.0) > 0.5
    assert abs(_sheet(s, m)[far].mean() / 1e13 - 1) < 3e-3


def test_no_surface_spike_at_silicon_step():
    """Lateral straggle out of the high side of a 0.1 um silicon step must not pile into
    the top cell of the low side (audit P0.6.2: it was 3x the cell below)."""
    s = Stack(np.linspace(0, 2, 201), [0, 0.1], 2.0)
    s.etch_dry("silicon", 0.1, where=(s.xc > 1.0)[:, None])
    m = ColumnMesh(s, BG, h_if=0.0005)
    implant(m, "boron", 1e13, 40, **QUIET)
    nz = s.shape[1]
    for ix in range(100, 106):
        sel = np.nonzero((m.col == ix * nz) & (m.mat == "silicon"))[0]
        c = m.fields["boron"][sel]
        assert c[0] < 1.1 * c[3], (ix, c[:4])
    d = window_dose(m) / 1e13
    assert 0.99 < d <= 1.0 + 1e-9, d                        # a little leaves into the gas


def test_tilted_ray_crosses_thin_fin():
    """A 45 deg ray clipping a 20 nm wide poly fin re-enters the silicon behind it with
    its equivalent depth (audit P0.6.5: it stopped at the side wall: a dark shadow)."""
    s = Stack(np.linspace(0, 2, 401), [0, 0.1], 2.0)
    s.deposit("poly", 0.3)
    s.etch_dry("poly", 1.0, where=(np.abs(s.xc - 1.0) > 0.01)[:, None])
    m = ColumnMesh(s, BG, h_if=0.0005)
    implant(m, "boron", 1e13, 10, tilt=45, **QUIET)
    d = _sheet(s, m) / 1e13
    shadow = (s.xc > 1.1) & (s.xc < 1.29)
    assert 0.3 < d[shadow].min() and d[shadow].max() < 0.95, d[shadow]
    assert abs(d[s.xc > 1.5].mean() - 1) < 1e-3


def test_dual_pearson_lateral_tail_per_component():
    """Behind a screen oxide part of a dual-Pearson implant is dechanneled: under a mask
    edge the sheet dose is f Phi(x / s_chan) + (1 - f) Phi(x / s_amorph), each component
    blurred with its own lateral straggle (audit P0.6.4: all with one sigma, the tail 0.1 um
    under the mask was half the expected)."""
    import math
    from scipy.special import erfc
    from process3d.implant import dechannel_survival, dual_lookup, moments
    s = Stack(np.linspace(0, 1.0, 201), [0, 0.05], 2.0)
    s.deposit("oxide", 0.03)
    s.deposit("photoresist", 1.5)
    s.etch_dry("photoresist", 2.0, where=(s.xc > 0.5)[:, None])
    m = ColumnMesh(s, [(0, 0.002), (1.0, 0.01), (2, 0.1)])
    implant(m, "boron", 1e13, 40, model="dualpearson", **QUIET)
    sel = m.mat == "silicon"
    sh = np.zeros(s.shape[0])
    np.add.at(sh, m.col[sel] // s.shape[1], (m.fields["boron"] * m.h)[sel])
    sh /= sh[-20:].mean()
    c, _ = dual_lookup("B", 40, 1e13, 0, 0)
    f = dechannel_survival("boron", 40, 0, [("oxide", 0.03), ("silicon", 1.0)])
    s_c = moments("boron", "silicon", 40, 0, dual_comp=c[0])[4]
    s_a = moments("boron", "silicon", 40, 0)[4]
    assert 0.1 < f < 0.9 and abs(s_c / s_a - 1) > 0.1
    for ix in (80, 90, 95, 105):                       # 0.1 um under the mask .. open side
        phi = lambda sg: 0.5 * erfc(-(s.xc[ix] - 0.5) / (math.sqrt(2) * sg))
        want = f * phi(s_c) + (1 - f) * phi(s_a)
        assert abs(sh[ix] / want - 1) < 0.05, (s.xc[ix], sh[ix], want)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
