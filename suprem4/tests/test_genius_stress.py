#!/usr/bin/env python3
"""Genius with a stress field from the mesh file (process3d's `stress` card): a uniformly doped, uniformly
stressed silicon bar along x of a (100) wafer (y down), whose answers are known in closed form.

1. Resistance: the current changes by the first-order piezoresistance (Smith 1954) for the stress and the
   crystal direction of the bar, <110> or <100>, and the node stress arrives in crystal axes.
2. Band edges: Bir and Pikus' shifts, the split valence band with its square root and tensor shear strain.
3. Velocity saturation: PI.SATN is the share of the mobility change that the saturated current keeps.

Uses PREFIX/lib/genius (OPEN_TCAD_PREFIX) or Genius-TCAD-Open/build/install.
"""
from pathlib import Path
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "workbench"), str(ROOT / "suprem4/tests")]
import genius_vtu  # noqa: E402
from test_genius_3d_prism import find_genius, run_genius  # noqa: E402
from test_genius_quantum import bar  # noqa: E402

AXES = {110: "axis.x=[1, 1, 0] axis.y=[0, 0, 1] axis.z=[1, -1, 0]", 100: "axis.x=[1, 0, 0] axis.y=[0, 0, 1] axis.z=[0, 1, 0]"}
PI = {"n": (-102.2e-11, 53.4e-11, -13.6e-11), "p": (6.6e-11, -1.1e-11, 138.1e-11)}      # 1/Pa
KT = 8.617333e-5 * 300


def run(folder, name, kind="n", channel=110, stress=None, bias=0.01, options="", doping=1e16):
    xe, ze = np.linspace(0, 1.0, 21), np.linspace(0, 0.1, 3)
    high, low = (lambda x: 0 * x + doping), (lambda x: 0 * x + 1e6)
    bar(folder / f"{name}.tif3d", xe, ze, ["silicon"] * 2, high if kind == "n" else low, low if kind == "n" else high,
        lambda axis, side, material: {-1: "left", 1: "right"}[side] if axis == "x" else None, stress=stress)
    exe, home = find_genius()
    deck = folder / f"{name}.inp"
    deck.write_text(f'GLOBAL TExternal=300 DopingScale=1e18 {AXES[channel]}\nIMPORT TIF3DFile="{name}.tif3d"\n'
                    "BOUNDARY Type=OhmicContact ID=left\nBOUNDARY Type=OhmicContact ID=right\n"
                    f"PMI Region=silicon Type=Mobility Model=Lombardi{options}\nMODEL Region=silicon ESurface=false\n"
                    "METHOD Type=DDML1 NS=Basic LS=MUMPS MaxIteration=40 Damping=Potential elec.continuity.tol=1e-20 "
                    f"hole.continuity.tol=1e-20\nSOLVE Type=EQUILIBRIUM\nEXPORT VTKFile={name}.vtu\n"
                    f"SOLVE Type=DCSWEEP VScan=right VStart=0 VStep={bias / 2} VStop={bias} out.prefix={name}\nEND\n")
    result = run_genius(exe, home, deck)
    log = result.stdout + result.stderr
    assert result.returncode == 0 and "SOLVE failed" not in log, log[-1500:]
    text = (folder / f"{name}.dat").read_text().splitlines()
    column = next(int(line.split()[1]) - 1 for line in text if line.startswith("#") and "I(right)" in line)
    rows = [line.split() for line in text if line.strip() and line[0] != "#"]
    return abs(float(rows[-1][column]))


def change(kind, channel, stress):
    """-pi:stress along the bar, by rotating the stress to crystal axes."""
    s = {k[-2:]: v for k, v in stress.items()}
    t = np.array([[s.get(a + b, s.get(b + a, 0.0)) for b in "xyz"] for a in "xyz"])
    h = np.sqrt(0.5)
    r = np.array([[h, 0, h], [h, 0, -h], [0, 1, 0]]) if channel == 110 else np.array([[1, 0, 0], [0, 0, 1], [0, 1, 0]])
    c, e = r @ t @ r.T, r[:, 0]
    p11, p12, p44 = PI[kind]
    d = p12 * np.trace(c) * np.eye(3) + (p11 - p12) * np.diag(np.diag(c)) + p44 * (c - np.diag(np.diag(c)))
    return -float(e @ d @ e), c


CASES = (("n", 110, {"stress_xx": 1e8}), ("p", 110, {"stress_xx": -1e8}), ("n", 100, {"stress_xx": 1e8}),
         ("p", 100, {"stress_xx": -1e8}), ("p", 110, {"stress_zz": 1e8}), ("n", 110, {"stress_yy": 1e8}),
         ("p", 110, {"stress_xx": -3e8, "stress_yy": 1e8, "stress_zz": 5e7, "stress_xz": 1e8}))


def test_piezoresistance(folder):
    # published longitudinal coefficients (1e-11/Pa): n <110> -31.2, p <110> 71.8, n <100> -102.2, p <100> 6.6
    for case, pi in zip(CASES, (-31.2, 71.8, -102.2, 6.6)):
        assert abs(change(*case)[0] + pi * 1e-11 * case[2]["stress_xx"]) < 1e-4, case
    free = {(k, c): run(folder, f"free{k}{c}", k, c) for k in "np" for c in (110, 100)}
    zero = run(folder, "zero", "p", 110, {"stress_xx": 0.0})
    assert abs(zero / free["p", 110] - 1) < 1e-9 and abs(free["p", 100] / free["p", 110] - 1) < 1e-9
    for i, (kind, channel, stress) in enumerate(CASES):
        got = run(folder, f"case{i}", kind, channel, stress) / free[kind, channel] - 1
        want = change(kind, channel, stress)[0]
        print(f"  {kind} <{channel}> {stress}: current {100 * got:+.2f} %, pi {100 * want:+.2f} %")
        assert abs(got - want) < 2e-3 + 0.01 * abs(want), (kind, channel, stress, got, want)


def test_bands(folder):
    for i, (channel, stress) in enumerate(((110, {"stress_xx": -1e9}), (100, {"stress_xx": 1e9}), (110, {"stress_yy": -5e8, "stress_xz": 4e8}))):
        run(folder, f"band{i}", "p", channel, stress)
        data = genius_vtu.read(folder / f"band{i}.vtu")["point"]
        c = change("p", channel, stress)[1]
        s11, s12, s44 = 0.77e-11, -0.21e-11, 1.25e-11                    # compliances (1/Pa) Genius uses
        e = s12 * np.trace(c) * np.eye(3) + (s11 - s12) * np.diag(np.diag(c)) + 0.5 * s44 * (c - np.diag(np.diag(c)))
        d = np.diag(e)
        ec = np.array([0.9 * d[k] - 8.6 * (d.sum() - d[k]) for k in range(3)])
        split = np.sqrt(0.5 * 0.5**2 * ((d[0] - d[1])**2 + (d[1] - d[2])**2 + (d[2] - d[0])**2)
                        + 4.0**2 * (e[0, 1]**2 + e[1, 2]**2 + e[0, 2]**2))
        ev = -2.1 * d.sum() + np.array([split, -split])
        want = -KT * np.log(np.exp(-ec / KT).mean()), KT * np.log(np.exp(ev / KT).mean())
        got = [float(np.median(data[f"d{b}_strain[eV]"])) for b in ("Ec", "Ev")]
        print(f"  <{channel}> {stress}: dEc {1e3 * got[0]:+.1f} meV ({1e3 * want[0]:+.1f}), dEv {1e3 * got[1]:+.1f} meV ({1e3 * want[1]:+.1f})")
        assert np.allclose(got, want, atol=2e-4), (got, want)


def test_saturation(folder):
    """1 V on 1 um is 1e4 V/cm; at 20 V the electrons are close to saturation."""
    stress = {"stress_xx": 5e8}
    t = change("n", 110, stress)[0]
    free = run(folder, "vfree", bias=20.0)
    for share in (0.0, 1.0):
        gain = run(folder, f"v{share:.0f}", stress=stress, bias=20.0, options=f" real<PI.SATN>={share:g}") / free - 1
        print(f"  PI.SATN={share:g}: saturated current {100 * gain:+.2f} %, low field {100 * t:+.2f} %")
        assert (0 < gain < 0.25 * t) if share == 0 else abs(gain - t) < 0.02 * t


if __name__ == "__main__":
    wanted = sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not wanted or name in wanted):
            with tempfile.TemporaryDirectory() as folder:
                test(Path(folder))
            print(f"ok   {name}")
