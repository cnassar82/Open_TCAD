#!/usr/bin/env python3
"""Genius on thin silicon (decks/rit_finfet10nm): the density-gradient solver (METHOD Type=QDDM), the
HfO2 material and the two band-to-band tunneling forms (MODEL BBT=local, hurkx).

1. A 6 nm double-gate slab: the electrons per area against a Schroedinger-Poisson solution (0.83 nm
   oxide, 4.6 eV gate, both (100) valley pairs). With a free quantum band edge at the ohmic contacts
   (before 2026-12-22) it was 200 times too low.
2. The same slab with HfO2 of equal capacitance: the same charge.
3. A p+/n+ junction at 1 V reverse bias: BBT=local tunnels, hurkx never more; without bias hurkx
   carries no current, the plain form does.
4. The slab with abrupt 2e20 source/drain, n and p (quantum=on, holes), started as the test decks do
   (electrical.quantum_start): without the classical start both diverge at equilibrium.

Uses PREFIX/lib/genius (OPEN_TCAD_PREFIX) or Genius-TCAD-Open/build/install.
"""
from pathlib import Path
import re
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "workbench"), str(ROOT / "suprem4/tests")]
import genius_vtu  # noqa: E402
from electrical import quantum_start  # noqa: E402
from process3d import tif3d  # noqa: E402
from test_genius_3d_prism import find_genius, run_genius  # noqa: E402

FIN, EOT = 0.006, 0.00083                       # um
SHEET_SP = {0.4: 7.10e11, 0.75: 9.89e12}        # cm^-2, 1D Schroedinger-Poisson


def bar(path, xe, ze, layers, donor, acceptor, contact, stress=None):
    """A bar of prisms, one cell deep in y: layers[k] is the material of z cell k; contact(axis, side,
    material) names an outer face; stress: {stress_xx: Pa, ...} in the silicon."""
    ye = np.array([0.0, 0.005])
    nx, nz = len(xe) - 1, len(ze) - 1
    node = lambda i, j, k: (i * 2 + j) * (nz + 1) + k
    x, y, z = (a.ravel() for a in np.meshgrid(xe, ye, ze, indexing="ij"))
    regions = list(dict.fromkeys(layers))
    prisms, region, contacts = [], [], {}
    for i in range(nx):
        for k in range(nz):
            a, b, c, d = node(i, 0, k), node(i + 1, 0, k), node(i + 1, 1, k), node(i, 1, k)
            prisms += [(a, b, c, a + 1, b + 1, c + 1), (a, c, d, a + 1, c + 1, d + 1)]
            region += [regions.index(layers[k])] * 2
            for at_end, side, ii in ((i == 0, -1, i), (i == nx - 1, 1, i + 1)):
                name = contact("x", side, layers[k]) if at_end else None
                if name:
                    f = node(ii, 0, k), node(ii, 1, k), node(ii, 1, k + 1), node(ii, 0, k + 1)
                    contacts.setdefault(name, []).append(f)
            for at_end, side, up in ((k == 0, -1, 0), (k == nz - 1, 1, 1)):
                name = contact("z", side, layers[k]) if at_end else None
                if name:
                    contacts.setdefault(name, []).extend([(a + up, b + up, c + up), (a + up, c + up, d + up)])
    tif3d.write_tif3d(path, np.column_stack([x, y, z]), regions, prisms=np.array(prisms),
                      prism_region=np.array(region), contacts=contacts,
                      doping={regions.index("silicon"): (donor(x), acceptor(x))},
                      stress={regions.index("silicon"): {k: v + 0 * x for k, v in stress.items()}} if stress else None)


def solve(folder, name, cards):
    exe, home = find_genius()
    deck = folder / f"{name}.inp"
    deck.write_text(f'GLOBAL TExternal=300 DopingScale=1e18\nIMPORT TIF3DFile="{name.split("-")[0]}.tif3d"\n{cards}END\n')
    result = run_genius(exe, home, deck)
    log = result.stdout + result.stderr
    assert result.returncode == 0 and "SOLVE failed" not in log, log[-1500:]
    return folder


def sheet_density(vtu):
    data = genius_vtu.read(vtu)
    p, n = data["points"], data["point"]["elec_density[cm-3]"]
    column = p[np.argmin(abs(p[:, 0] - 0.035)), 0]
    here = (abs(p[:, 0] - column) < 1e-6) & (abs(p[:, 1]) < 1e-6) & (p[:, 2] > -1e-7) & (p[:, 2] < FIN + 1e-7)
    z = np.round(p[here, 2], 7)
    levels = np.unique(z)
    n = np.array([n[here][z == level].max() for level in levels])        # silicon side of the interface
    return float(((n[1:] + n[:-1]) / 2 * np.diff(levels)).sum()) * 1e-4


def slab(folder, name, dielectric, thick):
    ze = np.concatenate([[-thick, -thick / 2], np.linspace(0, FIN, 25), [FIN + thick / 2, FIN + thick]])
    xe = np.concatenate([np.linspace(0, 0.01, 4)[:-1], np.linspace(0.01, 0.06, 8)])
    layers = [dielectric] * 2 + ["silicon"] * 24 + [dielectric] * 2

    def contact(axis, side, material):
        if axis == "z":
            return "gate"
        return {-1: "source", 1: "drain"}[side] if material == "silicon" else None
    bar(folder / f"{name}.tif3d", xe, ze, layers, lambda x: 0 * x + 1e10, lambda x: 0 * x + 1e15, contact)
    cards = ("BOUNDARY Type=GateContact ID=gate WorkFunction=4.6\nBOUNDARY Type=OhmicContact ID=source\n"
             "BOUNDARY Type=OhmicContact ID=drain\nMODEL Region=silicon DG.Elec=true H.Mob=false\n"
             "METHOD Type=QDDM NS=Basic LS=MUMPS MaxIteration=40 Damping=Potential elec.continuity.tol=1e-13 "
             "hole.continuity.tol=1e-13\nSOLVE Type=EQUILIBRIUM\n")
    start = 0.0
    for bias, step in ((0.4, 0.1), (0.75, 0.0875)):
        cards += (f"SOLVE Type=DCSWEEP VScan=gate VStart={start} VStep={step} VStop={bias}\n"
                  f"EXPORT VTKFile={name}_{bias}.vtu\n")
        start = bias
    solve(folder, name, cards)
    return {bias: sheet_density(folder / f"{name}_{bias}.vtu") for bias in SHEET_SP}


def test_slab(folder):
    oxide = slab(folder, "oxide", "oxide", EOT)
    for bias, reference in SHEET_SP.items():
        ratio = oxide[bias] / reference
        print(f"  6 nm slab, {bias} V: {oxide[bias]:.3g} cm^-2, {ratio:.2f} x Schroedinger-Poisson")
        assert 0.8 < ratio < 1.4, ratio
    hafnia = slab(folder, "hafnia", "hfo2", EOT * 22 / 3.9)
    for bias in SHEET_SP:
        ratio = hafnia[bias] / oxide[bias]
        print(f"  HfO2 of the same capacitance, {bias} V: {ratio:.3f} x the oxide's charge")
        assert 0.95 < ratio < 1.05, ratio


def test_tunneling(folder):
    xe = np.concatenate([np.linspace(0, 0.03, 7)[:-1], np.linspace(0.03, 0.07, 41)[:-1], np.linspace(0.07, 0.1, 7)])
    ze = np.linspace(0, 0.006, 3)
    bar(folder / "diode.tif3d", xe, ze, ["silicon"] * 2, lambda x: np.where(x > 0.05, 3e19, 1e10),
        lambda x: np.where(x > 0.05, 1e10, 2e19),
        lambda axis, side, material: {-1: "anode", 1: "cathode"}[side] if axis == "x" else None)
    current = {}
    for model in ("local", "hurkx"):
        solve(folder, f"diode-{model}",
              "BOUNDARY Type=OhmicContact ID=anode\nBOUNDARY Type=OhmicContact ID=cathode\n"
              "PMI Region=silicon Type=Band Model=Default real<A.BTBT>=3.488e15 real<B.BTBT>=1.997e7 real<P.BTBT>=2.5\n"
              f"MODEL Region=silicon BBT={model}\n"
              "METHOD Type=DDML1 NS=Basic LS=MUMPS MaxIteration=40 Damping=Potential elec.continuity.tol=1e-21 "
              "hole.continuity.tol=1e-21\nSOLVE Type=EQUILIBRIUM\n"
              f"SOLVE Type=DCSWEEP VScan=cathode VStart=0 VStep=0.25 VStop=1 out.prefix={model}\n")
        text = (folder / f"{model}.dat").read_text()
        names = dict(re.findall(r"#\s+(\d+)\s+(\S+) \[", text))
        column = next(int(k) - 1 for k, v in names.items() if v == "I(cathode)")
        rows = [line.split() for line in text.splitlines() if line.strip() and line[0] != "#"]
        current[model] = [abs(float(rows[0][column])), abs(float(rows[-1][column]))]
    print("  junction current (A) at 0 V and 1 V reverse: "
          + "; ".join(f"{m} {i[0]:.2g}, {i[1]:.2g}" for m, i in current.items()))
    assert current["local"][1] > 0 and 0 < current["hurkx"][1] <= 1.001 * current["local"][1]
    assert current["hurkx"][0] < 1e-3 * current["local"][0]


def carriers(vtu, name):
    """Sheet density (cm^-2) of a carrier in the middle of the doped slab."""
    data = genius_vtu.read(vtu)
    p, n = data["points"], data["point"][f"{name}_density[cm-3]"]
    column = p[np.argmin(abs(p[:, 0] - 0.0475)), 0]
    here = (abs(p[:, 0] - column) < 1e-6) & (abs(p[:, 1]) < 1e-6) & (p[:, 2] > -1e-7) & (p[:, 2] < FIN + 1e-7)
    z = np.round(p[here, 2], 7)
    levels = np.unique(z)
    n = np.array([n[here][z == level].max() for level in levels])
    return float(((n[1:] + n[:-1]) / 2 * np.diff(levels)).sum()) * 1e-4


def test_doped_start(folder):
    ze = np.concatenate([[-EOT, -EOT / 2], np.linspace(0, FIN, 13), [FIN + EOT / 2, FIN + EOT]])
    xe = np.linspace(0, 0.095, 64)
    heavy, light = (lambda x: np.where(abs(x - 0.0475) > 0.0185, 2e20, 3e16)), (lambda x: 0 * x + 1e17)

    def contact(axis, side, material):
        if axis == "z":
            return "gate"
        return {-1: "source", 1: "drain"}[side] if material == "silicon" else None
    # mirrored work functions about midgap (affinity 4.17 eV, gap 1.124 eV)
    for name, donor, acceptor, model, wf, bias in (("nslab", heavy, light, "DG.Elec=true", 4.6, 0.75),
                                                   ("pslab", light, heavy, "DG.Hole=true", 4.864, -0.75)):
        bar(folder / f"{name}.tif3d", xe, ze, ["oxide"] * 2 + ["silicon"] * 12 + ["oxide"] * 2, donor, acceptor, contact)
        cards = (f"BOUNDARY Type=GateContact ID=gate WorkFunction={wf}\nBOUNDARY Type=OhmicContact ID=source\n"
                 f"BOUNDARY Type=OhmicContact ID=drain\nMODEL Region=silicon {model} H.Mob=false\n"
                 "METHOD Type=QDDM NS=Basic LS=MUMPS MaxIteration=40 Damping=Potential elec.continuity.tol=1e-13 "
                 "hole.continuity.tol=1e-13\nSOLVE Type=EQUILIBRIUM\n"
                 f"SOLVE Type=DCSWEEP VScan=gate VStart=0 VStep={bias / 6} VStop={bias}\nEXPORT VTKFile={name}.vtu\n")
        staged = quantum_start(cards)
        assert staged.index("Type=Poisson") < staged.index("Type=DDML1") < staged.index("Type=QDDM")
        # every equilibrium solve has the loose current balance, the sweeps have the deck's own (2026-12-24)
        assert staged.rindex("Type=EQUILIBRIUM") < staged.index("continuity.tol=1e-13") < staged.index("Type=DCSWEEP")
        solve(folder, name, staged)
        sheet = carriers(folder / f"{name}.vtu", "elec" if bias > 0 else "hole")
        print(f"  2e20 source/drain, {name[0]} channel at {bias} V: {sheet:.3g} cm^-2")
        assert 0.8 < sheet / SHEET_SP[0.75] < 1.4, sheet
    assert quantum_start("METHOD Type=DDML1 NS=Basic\nSOLVE Type=EQUILIBRIUM\n").count("SOLVE") == 1


def main():
    with tempfile.TemporaryDirectory() as folder:
        test_slab(Path(folder))
        test_tunneling(Path(folder))
        test_doped_start(Path(folder))
    print("PASS Genius quantum: slab against Schroedinger-Poisson, HfO2, band-to-band tunneling, doped junctions")


if __name__ == "__main__":
    main()
