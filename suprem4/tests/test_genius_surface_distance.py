#!/usr/bin/env python3
"""Genius distance to the silicon surface (dmin): exact at every node of a 2D mesh.

The mobility models of the inversion layer (IALM) fade out with this distance. The search sorts the surface into a grid
of 100 x 100 boxes. In releases up to v0.45 the last boxes of one column had the same numbers as the first boxes of the
next one. A surface a few nm inside the outer edge of the silicon, like the one under a gate, could then lie in no box:
it was never found, the nodes at it got the distance to another surface, and they lost their surface scattering
(UCB CMOS161, 0.6 um NMOS: 28 % too much current at 2.5 V).

Here a silicon block with a shallow oxide step in its lower face, whose upper face the mesh generator lists first.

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

LEFT, RIGHT, WIDTH, DEPTH = 0.1, 0.3, 0.4, 1.0            # oxide step and silicon block [um]
DECK = """GLOBAL    TExternal=300 DopingScale=1e18 Z.Width=1.0
MESH      Type=S_Quad4
X.MESH    WIDTH=0.1  N.SPACES=10
X.MESH    WIDTH=0.2  N.SPACES=41
X.MESH    WIDTH=0.1  N.SPACES=10
Y.MESH    DEPTH={upper}  N.SPACES=20
Y.MESH    DEPTH=0.02  N.SPACES=10
Y.MESH    DEPTH={step}  N.SPACES=2
REGION    Label=Silicon Material=Si
REGION    Label=Oxide   Material=Ox X.MIN=0.1 X.MAX=0.3 Y.TOP={floor} Y.BOTTOM=1.0
DOPING    Type=Analytic
PROFILE   Type=Uniform Ion=Acceptor N.PEAK=1E17 X.MIN=0 X.MAX=1 Y.min=0 Y.max=1
METHOD    Type=Poisson NS=Basic
SOLVE
EXPORT    VTKFile={name}.vtu
END
"""


def exact(x, y, floor):
    """Distance of silicon points to the outline of the silicon."""
    corners = [(0, 0), (WIDTH, 0), (WIDTH, DEPTH), (RIGHT, DEPTH), (RIGHT, floor), (LEFT, floor), (LEFT, DEPTH), (0, DEPTH),
               (0, 0)]
    best = np.full(len(x), np.inf)
    for (ax, ay), (bx, by) in zip(corners, corners[1:]):
        t = np.clip(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1)
        best = np.minimum(best, np.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay)))
    return best


def errors(folder, step):
    exe, home = find_genius()
    name, floor = f"step_{step * 1e4:.0f}", round(DEPTH - step, 6)
    deck = folder / f"{name}.inp"
    deck.write_text(DECK.format(step=step, floor=floor, upper=round(floor - 0.02, 6), name=name))
    result = run_genius(exe, home, deck)
    log = result.stdout + result.stderr
    assert result.returncode == 0 and (folder / f"{name}.vtu").is_file(), log[-1500:]
    data = genius_vtu.read(folder / f"{name}.vtu")
    x, y, distance = data["points"][:, 0], data["points"][:, 1], data["point"]["dmin[um]"]
    silicon = data["point"]["Na[cm-3]"] > 1e16
    assert silicon.sum() > 1000
    return abs(distance - exact(x, y, floor))[silicon]


def main():
    failed = []
    with tempfile.TemporaryDirectory() as tmp:
        for step in (0.001, 0.002, 0.003, 0.004, 0.012):
            error = errors(Path(tmp), step)
            wrong = int((error > 1e-5).sum())
            print(f"  step {step * 1e3:.0f} nm: {wrong} of {len(error)} silicon points wrong, at most {error.max() * 1e3:.2f} nm")
            failed += [step] * bool(wrong)
    assert not failed, f"wrong surface distance at steps of {failed} um"
    print("PASS Genius surface distance")


if __name__ == "__main__":
    main()
