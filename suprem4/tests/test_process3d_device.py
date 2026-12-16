"""process3d device mesh: the gate dielectric keeps its thickness across staircase steps."""
import numpy as np

from process3d import device as dv


def _stack(ye, si_top, tox):
    """Columns (nx, nz) of poly / oxide / silicon boxes on the y lines `ye` (y downward)."""
    ym = 0.5 * (ye[1:] + ye[:-1])
    nx, nz = si_top.shape
    mat = np.full((nx, len(ym), nz), "", dtype=object)
    for i in range(nx):
        for k in range(nz):
            mat[i, ym > si_top[i, k], k] = "silicon"
            mat[i, (ym <= si_top[i, k]) & (ym > si_top[i, k] - tox[i, k]), k] = "oxide"
            mat[i, ym <= si_top[i, k] - tox[i, k], k] = "poly"
    return mat


def _min_gap(mat, ye):
    """Smallest vertical distance from a poly box's lower face to silicon in its own or
    any neighbour column (the staircase corner distance)."""
    nx, ny, nz = mat.shape
    best = np.inf
    for i in range(nx):
        for k in range(nz):
            jp = np.nonzero(mat[i, :, k] == "poly")[0]
            if not len(jp):
                continue
            low = ye[jp[-1] + 1]
            for n in range(max(i - 1, 0), min(i + 2, nx)):
                for m in range(max(k - 1, 0), min(k + 2, nz)):
                    js = np.nonzero(mat[n, :, m] == "silicon")[0]
                    if len(js):
                        best = min(best, ye[js[0]] - low)
    return best


def test_step_keeps_gate_oxide():
    ye = np.round(np.arange(0.10, 0.20 + 1e-9, 0.0005), 6)
    # silicon surface steps down by 9 nm between z columns 1 and 2 (LOCOS edge staircase)
    si_top = np.array([[0.140, 0.140, 0.149, 0.149]] * 3)
    tox = np.array([[0.0085, 0.0085, 0.0100, 0.0100]] * 3)
    mat = _stack(ye, si_top, tox)
    assert _min_gap(mat, ye) < 0.002            # the artefact: ~1 nm across the step
    n = dv._gate_clearance(mat, ye, "poly", "silicon", "oxide")
    assert n > 0
    assert _min_gap(mat, ye) >= 0.0085 - 1e-9   # never thinner than the thinner side
    # columns away from the step keep their own gate oxide
    for k, t in ((0, 0.0085), (3, 0.0100)):
        jp = np.nonzero(mat[1, :, k] == "poly")[0]
        assert abs((si_top[1, k] - ye[jp[-1] + 1]) - t) < 1e-9


def test_flat_gate_unchanged():
    ye = np.round(np.arange(0.10, 0.20 + 1e-9, 0.0005), 6)
    si_top = np.full((3, 3), 0.140)
    tox = np.full((3, 3), 0.0080)
    mat = _stack(ye, si_top, tox)
    before = mat.copy()
    assert dv._gate_clearance(mat, ye, "poly", "silicon", "oxide") == 0
    assert (mat == before).all()
