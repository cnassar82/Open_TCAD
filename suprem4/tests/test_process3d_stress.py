#!/usr/bin/env python3
"""Linear elasticity of process3d (stress.py) against closed-form solutions."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from process3d.stress import GPA, Elastic, cubic, isotropic, misfit, misfit_stress, stiffness  # noqa: E402


def grid(*n, size=(1.0, 1.0, 1.0), seed=1):
    """Uneven edges: a patch test on equal boxes would hide scaling errors."""
    rng = np.random.default_rng(seed)
    return [np.concatenate([[0], np.cumsum(w / w.sum())]) * s for m, s in zip(n, size) for w in [rng.uniform(0.6, 1.4, m)]]


def test_crystal_constants():
    si = stiffness("silicon")
    s = np.linalg.inv(np.array([[si[0, 0, 0, 0], si[0, 0, 1, 1], si[0, 0, 2, 2]], [si[1, 1, 0, 0], si[1, 1, 1, 1], si[1, 1, 2, 2]],
                                [si[2, 2, 0, 0], si[2, 2, 1, 1], si[2, 2, 2, 2]]]))
    assert abs(1 / s[0, 0] / GPA - 169.1) < 1 and abs(1 / s[1, 1] / GPA - 130.1) < 1       # E<110>, E<100>
    assert np.allclose(cubic(165.7, 63.9, 79.6, 100)[0, 0, 0, 0], 165.7)
    c = cubic(100.0, 40.0, 30.0)
    assert np.allclose(c, isotropic(100 - 2 * 40 * 40 / 140, 40 / 140))                    # c44 = (c11 - c12) / 2
    assert abs(misfit(1.0) - 0.0418) < 1e-4 and misfit(carbon=0.03) < 0


def test_blanket_film():
    """A strained film on a wafer: biaxial stress, none normal to it, and none in the wafer."""
    x, y, z = grid(3, 8, 4)
    mat = np.zeros((3, 8, 4), int)
    mat[:, :3] = 1
    e = Elastic(x, y, z, mat, [stiffness("silicon"), stiffness("germanium")])
    film = mat[e.cell] == 1
    s, _ = e.relax(misfit_stress(e.c, np.where(film, misfit(1.0), 0.0)))
    c11, c12 = 128.9 * GPA, 48.3 * GPA
    want = -misfit(1.0) * (c11 + c12 - 2 * c12 ** 2 / c11)
    assert np.allclose(s[film][:, 0, 0], want, rtol=1e-5) and np.allclose(s[film][:, 2, 2], want, rtol=1e-5), (s[film][0], want)
    assert np.abs(s[film][:, 1, 1]).max() < 1e-5 * abs(want) and np.abs(s[~film]).max() < 1e-5 * abs(want)


def test_free_block_relaxes():
    """A strained block on nothing but rollers expands freely: no stress is left."""
    x, y, z = grid(4, 4, 4)
    e = Elastic(x, y, z, np.zeros((4, 4, 4), int), [stiffness("silicon")], mirror_x=(True, False), mirror_z=(True, False), clamp=False)
    e.free[:, 1] &= True
    held = np.arange(e.n).reshape(5, 5, 5)[:, -1].ravel()                 # rollers under the block
    e.free[held, 1] = False
    e._assemble([5, 5, 5])
    s, u = e.relax(misfit_stress(e.c, np.full(64, 0.01)))
    assert np.abs(s).max() < 1e-4 * 0.01 * 165.7 * GPA, np.abs(s).max()
    assert np.allclose(u.reshape(5, 5, 5, 3)[-1, :, :, 0], 0.01, rtol=1e-4)


def test_history():
    """A layer put on a stressed film is stress-free until the film is cut; order matters, and cutting all of
    the film frees the wafer."""
    x, y, z = grid(6, 8, 2)
    mat = np.zeros((6, 8, 2), int)
    mat[:, :2] = 1
    si = stiffness("silicon")
    e = Elastic(x, y, z, mat, [si, si])
    film = mat[e.cell] == 1
    s, _ = e.relax(misfit_stress(e.c, np.where(film, 0.02, 0.0)))
    full = np.zeros(mat.shape + (3, 3))
    full[e.cell] = s
    mat[:3, :2] = -1                                                     # take half of it away
    half = Elastic(x, y, z, mat, [si, si])
    cut, _ = half.relax(full[half.cell])
    kept = mat[half.cell] == 1
    edge = kept & (half.cell[0] == 3)
    assert abs(cut[edge][:, 0, 0]).max() < 0.8 * abs(s[film][:, 0, 0]).max()   # the free edge relaxes
    assert np.abs(cut[~kept]).max() > 0.02 * np.abs(s[film]).max()             # and loads the wafer
    mat[:, :2] = -1
    bare = Elastic(x, y, z, mat, [si, si])
    left = np.zeros(full.shape)
    left[half.cell] = cut
    rest = np.abs(bare.relax(left[bare.cell])[0]).max() / np.abs(s[film]).max()
    again = np.sqrt(((half.relax(cut)[0] - cut) ** 2).mean()) / np.abs(s[film]).max()
    assert rest < 0.01 and again < 0.005, (rest, again)


def test_sphere_inclusion():
    """Eshelby: a spherical misfit inclusion in the same isotropic matrix has a uniform stress,
    -(2 E / (3 (1 - nu))) * strain, and the matrix a radial one falling as 1 / r^3."""
    young, nu, strain, r0 = 100 * GPA, 0.25, 0.01, 0.2
    half = np.concatenate([np.linspace(0, 0.3, 16), 0.3 + np.cumsum(0.02 * 1.3 ** np.arange(1, 10))])
    y = np.concatenate([-half[:0:-1], half]) + half[-1]
    c = 0.5 * (half[1:] + half[:-1])
    cy = 0.5 * (y[1:] + y[:-1]) - half[-1]
    r = np.sqrt(c[:, None, None] ** 2 + cy[None, :, None] ** 2 + c[None, None, :] ** 2)
    e = Elastic(half, y, half, np.zeros(r.shape, int), [isotropic(young, nu)])
    inside = (r < r0)[e.cell]
    s, _ = e.relax(misfit_stress(e.c, np.where(inside, strain, 0.0)))
    want = -2 * young * strain / (3 * (1 - nu))
    core = r[e.cell] < 0.6 * r0
    mean = np.trace(s[core], axis1=1, axis2=2).mean() / 3
    assert abs(mean / want - 1) < 0.05, mean / want
    # on the x axis outside: sigma_xx = want (r0 / r)^3
    line = (e.cell[2] == 0) & (np.abs(cy[e.cell[1]]) < 0.011) & (c[e.cell[0]] > 1.6 * r0) & (c[e.cell[0]] < 2.4 * r0)
    ratio = s[line][:, 0, 0] / (want * (r0 / r[e.cell][line]) ** 3)
    assert np.abs(ratio - 1).max() < 0.15, ratio


def run(cards, folder, spac=0.01):
    from process3d import masks as mk
    from process3d.deck import Process3D
    head = (f"maskgrid spac={spac}\nline y loc=0 spac=0.004 tag=top\nline y loc=0.2 spac=0.02 tag=bottom\n"
            "region silicon ylo=top yhi=bottom\ninitialize boron conc=1e15\n")
    layout = mk.Layout3D(0.1, 0.04, {})
    log = []
    p = Process3D(head + cards + "quit\n", layout, Path(folder), log=log.append)
    p.run()
    return p, log


def test_deck_flat():
    """The card on flat films: the closed-form biaxial stress, kept through later steps, once per film."""
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        p, _ = run("epitaxy sige thick=0.02 ge=0.5\nstress\ndeposit oxide thick=0.01\ndeposit nitride thick=0.02\n"
                   "stress nitride=1e9\nstress\n", folder)
        m = p.mesh
        get = lambda name, comp: m.fields["stress_" + comp][m.name == name]
        c11, c12 = (0.5 * (a + b) * GPA for a, b in ((165.7, 128.9), (63.9, 48.3)))
        want = -misfit(0.5) * (c11 + c12 - 2 * c12 ** 2 / c11)
        assert np.allclose(get("sige", "xx"), want, rtol=2e-3) and np.allclose(get("sige", "zz"), want, rtol=2e-3)
        assert np.allclose(get("nitride", "xx"), 1e9, rtol=2e-3) and np.abs(get("nitride", "yy")).max() < 5e6
        assert np.abs(get("oxide", "xx")).max() < 5e6 and np.abs(get("silicon", "xx")).max() < 5e6
        # a restart keeps the state
        run("epitaxy sige thick=0.02 ge=0.5\nstress\nstructure outfile=a.str\n", folder)
        q, _ = run("structure infile=a.str\nstress\n", folder)
        assert np.allclose(q.mesh.fields["stress_xx"][q.mesh.name == "sige"], want, rtol=2e-3)


if __name__ == "__main__":
    import time
    import traceback
    failed = 0
    for name in [n for n in list(globals()) if n.startswith("test_") and (len(sys.argv) < 2 or n in sys.argv[1:])]:
        t0 = time.time()
        try:
            globals()[name]()
            print(f"ok   {name}  {time.time() - t0:.1f} s", flush=True)
        except Exception:
            failed += 1
            print(f"FAIL {name}", flush=True)
            traceback.print_exc(limit=-2)
    sys.exit(1 if failed else 0)
