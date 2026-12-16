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
initialize boron conc=1e10 orient=100
deposit oxide thick=0.025 divisions=25
implant boron dose=5e12 energy=60 dualpearson angle=7 rotation=30
select z=boron
print.1d x.val=0.5
quit
"""
    (work / "in").write_text(deck)
    out = subprocess.run([exe, "in"], cwd=work, capture_output=True, text=True).stdout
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


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
