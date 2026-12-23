#!/usr/bin/env python3
"""Genius impact ionization and curve tracer: the breakdown voltage of a one-sided abrupt junction (1e19 / 1e17
cm^-3) against the ionization integral of the same Valdinoci coefficients (depletion approximation).

1. Every solver, a quad and a triangle mesh: breakdown at the integral's voltage, traced from the leakage up to
   the stop current, without a drop in the current. Up to v0.5 impact ionization counted half (20 V instead of
   13.5 V) and the tracer then slid off onto a solution without avalanche.
2. Fermi statistics (the contact with a load resistor), and the snapback of the quasi-Fermi driving force.
3. A forward diode, from leakage to the stop current.
4. BBT=hurkx is refused by the solvers that do not have it.

Uses PREFIX/lib/genius (OPEN_TCAD_PREFIX) or Genius-TCAD-Open/build/install.
"""
from concurrent.futures import ThreadPoolExecutor
from math import exp, log, sqrt
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "workbench"), str(ROOT / "suprem4/tests")]
from curves import read_table  # noqa: E402
from electrical import table_column  # noqa: E402
from test_genius_3d_prism import find_genius, run_genius  # noqa: E402

NA, ND, KT = 1e19, 1e17, 8.617333e-5 * 300
DECK = """GLOBAL    TExternal=300 DopingScale=1e18 Z.Width=1.0
MESH      Type={mesh}
X.MESH    WIDTH=1.0  N.SPACES=2
Y.MESH    DEPTH=0.4  N.SPACES=20
Y.MESH    DEPTH=0.6  N.SPACES=40
Y.MESH    DEPTH=1.0  N.SPACES=20
REGION    Label=Silicon Material=Si
FACE      Label=Anode   Location=TOP
FACE      Label=Cathode Location=BOT
DOPING    Type=Analytic
PROFILE   Type=Uniform Ion=Donor    N.PEAK=1E17 X.MIN=0 X.MAX=1 Y.min=0 Y.max=2
PROFILE   Type=Uniform Ion=Acceptor N.PEAK=1E19 X.MIN=0 X.MAX=1 Y.min=0 Y.max=0.4
BOUNDARY  ID=Anode   Type=Ohmic
BOUNDARY  ID=Cathode Type=Ohmic
METHOD    Type=Poisson NS=Basic
SOLVE
PMI       Region=Silicon Type=Impact Model=Valdinoci
MODEL     Region=Silicon {model}
METHOD    Type={solver} NS=Basic LS=MUMPS MaxIteration=60
SOLVE     Type=EQUILIBRIUM
SOLVE     Type=TRACE VScan={contact} VStart=0 VStep={step} VStepMax={step} VStop={stop} IStop=1e-5 IStepMax=1e-5 out.prefix=iv
END
"""


def alpha(field, a, b, c, d):
    return field / (a + b * exp(d / (field + c)))


def rates(field, t=300.0):
    """Valdinoci's electron and hole ionization coefficients [1/cm] (Si_gen_Valdinoci.cc)."""
    n = alpha(field, 4.3383 - 2.42e-12 * t ** 4.1233, 0.235, 1.6831e4 + 4.3796 * t + 0.13005 * t * t,
              1.233735e6 + 1.2039e3 * t + 0.56703 * t * t)
    p = alpha(field, 2.376 + 1.033e-2 * t, 0.17714 * exp(-2.178e-3 * t), 9.47e-3 * t ** 2.4924,
              1.4043e6 + 2.9744e3 * t + 1.4829 * t * t)
    return n, p


def integral(voltage, points=4000):
    """Ionization integral over the depletion layer at a reverse voltage: 1 at breakdown."""
    eps, q = 11.7 * 8.854e-14, 1.602e-19
    total = voltage + KT * log(NA * ND / 1.45e10 ** 2)
    neff = NA * ND / (NA + ND)
    peak = sqrt(2 * q * neff * total / eps)
    xp, xn = eps * peak / (q * NA), eps * peak / (q * ND)
    h = (xp + xn) / points
    result = inner = 0.0
    for i in range(points):                       # holes multiply from the n side to the p side
        x = (i + 0.5) * h
        field = peak * (x / xn if x < xn else (xp + xn - x) / xp)
        n, p = rates(field)
        inner += (n - p) * h
        result += p * exp(inner) * h
    return result


def breakdown_voltage():
    lo, hi = 1.0, 40.0
    while hi - lo > 1e-4:
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if integral(mid) < 1 else (lo, mid)
    return lo


def trace(folder, name, solver="DDML1", mesh="S_Quad4", model="II=Local II.Force=ESide", contact="Cathode", step=0.5, stop=18):
    exe, home = find_genius()
    deck = folder / name / "diode.inp"
    deck.parent.mkdir()
    deck.write_text(DECK.format(solver=solver, mesh=mesh, model=model, contact=contact, step=step, stop=stop))
    result = run_genius(exe, home, deck)
    log = result.stdout + result.stderr
    if not (deck.parent / "iv.dat").is_file():
        return log, [], []
    columns, data = read_table(deck.parent / "iv.dat")
    return log, table_column(columns, data, f"P({contact}) [V]"), table_column(columns, data, f"I({contact}) [A]")


def voltage_at(v, i, level):
    return next((v[k - 1] + (v[k] - v[k - 1]) * (level - i[k - 1]) / (i[k] - i[k - 1])
                 for k in range(1, len(i)) if i[k - 1] < level <= i[k]), None)


def drops(v, i):
    return sum(v[k] > v[k - 1] and i[k] < 0.9 * i[k - 1] for k in range(1, len(i)))


def main():
    expected = breakdown_voltage()
    print(f"ionization integral: {expected:.2f} V")
    assert abs(expected - 13.55) < 0.1
    fermi = "II=Local II.Force=ESide Fermi=true"
    cases = {
        "DDML1": {}, "DDML1 triangles": {"mesh": "S_Tri3"}, "DDML2": {"solver": "DDML2"}, "EBML3": {"solver": "EBML3"},
        "QDDM": {"solver": "QDDM", "model": "II=Local II.Force=ESide DG.Elec=true DG.Hole=true"},
        "DDML1 Fermi": {"model": fermi}, "DDML2 Fermi": {"solver": "DDML2", "model": fermi},
        "GradQf": {"model": "II=Local II.Force=GradQf"},
        "forward": {"contact": "Anode", "step": 0.05, "stop": 1.5},
        "hurkx": {"solver": "DDML2", "model": "BBT=hurkx"},
    }
    with tempfile.TemporaryDirectory() as tmp:
        with ThreadPoolExecutor(int(os.environ.get("TCAD_GENIUS_JOBS", 2))) as pool:
            runs = {name: pool.submit(trace, Path(tmp), name.replace(" ", "_"), **options) for name, options in cases.items()}
        runs = {name: run.result() for name, run in runs.items()}
    log = runs.pop("hurkx")[0]
    assert "BBT=hurkx works with METHOD Type=DDML1 and QDDM only" in log, log[-800:]
    _, v, i = runs.pop("forward")
    assert i and i[-1] >= 1e-5 and drops(v, i) == 0
    assert 0.8 < voltage_at(v, i, 1e-5) < 0.88, voltage_at(v, i, 1e-5)
    # the quasi-Fermi level drops by the applied voltage only, the potential by the built-in voltage more
    _, v, i = runs.pop("GradQf")
    assert i and i[-1] >= 1e-5 and drops(v, i) == 0
    assert abs(max(v) - (expected + 0.95)) < 0.35 and v[-1] < max(v) - 0.2, (max(v), v[-1])
    print(f"  ok   GradQf: {max(v):.2f} V, back to {v[-1]:.2f} V at 1e-5 A")
    for name, (log, v, i) in runs.items():
        assert i and i[-1] >= 1e-5, f"{name}: stops at {i[-1] if i else 'no'} A\n{log[-800:]}"
        value = voltage_at(v, i, 1e-9)
        assert abs(value / expected - 1) < 0.02, f"{name}: {value:.2f} V, integral {expected:.2f} V"
        assert drops(v, i) == 0, name
        print(f"  ok   {name}: {value:.2f} V, {len(i)} points")
    print("PASS Genius breakdown: impact ionization and curve tracer")


if __name__ == "__main__":
    main()
