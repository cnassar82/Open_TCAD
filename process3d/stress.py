"""Mechanical stress of a 3D structure: linear elasticity with a history.

Stress is a set of cell fields (Pa, tension positive) that move with their material. `Elastic` finds the
displacement that brings a given stress state back to equilibrium on the present geometry:

    div(sigma0 + C : grad u) = 0

so films and alloys come in with their misfit stress, and taking a layer away (a dummy gate, a mask) lets the
rest relax from the stress it already had. Trilinear hexahedra on a tensor grid; every box is one material.

Axes: x along the channel, y down (001), z across it. Window sides are mirror planes (no normal displacement),
the bottom is clamped, the top is free. Silicon and Ge are cubic, the other materials isotropic. Not included:
plasticity, viscous flow, thermal mismatch, misfit dislocations (thick high-Ge films relax in reality:
`relax` takes a given share of the misfit away).
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sla
from scipy.linalg import cho_solve_banded, cholesky_banded

from .grid import graded_lines
from .stack import CRYSTALS, EPS, like

GPA = 1e9
HOURGLASS = 0.005
CUBIC = {"silicon": (165.7, 63.9, 79.6), "germanium": (128.9, 48.3, 67.1)}      # c11, c12, c44 (GPa), 300 K
# Young's modulus (GPa) and Poisson ratio; films vary by 10-30 % with their deposition
ISOTROPIC = {"oxide": (70.0, 0.17), "nitride": (270.0, 0.27), "oxynitride": (150.0, 0.22), "poly": (160.0, 0.22),
             "hfo2": (220.0, 0.30), "tungsten": (410.0, 0.28), "aluminum": (70.0, 0.35), "titanium": (116.0, 0.32),
             "tisi2": (250.0, 0.25), "molybdenum": (329.0, 0.31), "gaas": (85.9, 0.31)}
VOID = ("gas", "photoresist")               # carry no load
# lattice misfit to silicon per mole fraction, linear and quadratic: Si(1-x)Ge(x) (Dismukes 1964) and
# Si(1-y)C(y) for small y (Kelires 1997)
MISFIT = {"germanium": (0.0368, 0.0050), "carbon": (-0.449, 0.105)}
VOIGT = ((0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1))
NAMES = ("xx", "yy", "zz", "yz", "xz", "xy")
_CORNERS = np.array([(a, b, c) for a in (0, 1) for b in (0, 1) for c in (0, 1)])


def cubic(c11, c12, c44, channel=110):
    """The stiffness tensor (3,3,3,3) of a (001) crystal in device axes: x along <110> or <100>, y down."""
    d = np.eye(3)
    c = (c12 * np.einsum("ij,kl->ijkl", d, d) + c44 * (np.einsum("ik,jl->ijkl", d, d) + np.einsum("il,jk->ijkl", d, d))
         + (c11 - c12 - 2 * c44) * np.einsum("im,jm,km,lm->ijkl", d, d, d, d))
    s = np.sqrt(0.5)
    r = np.array([[s, s, 0], [0, 0, 1], [s, -s, 0]]) if int(channel) == 110 else np.array([[1, 0, 0], [0, 0, 1], [0, 1, 0]])
    return np.einsum("ia,jb,kc,ld,abcd->ijkl", r, r, r, r, c)


def isotropic(young, poisson):
    lam, mu = young * poisson / ((1 + poisson) * (1 - 2 * poisson)), young / (2 * (1 + poisson))
    d = np.eye(3)
    return lam * np.einsum("ij,kl->ijkl", d, d) + mu * (np.einsum("ik,jl->ijkl", d, d) + np.einsum("il,jk->ijkl", d, d))


def stiffness(material, channel=110):
    """Stiffness in Pa (3,3,3,3) of a material (physics name), or None if it carries no load."""
    if material in VOID:
        return None
    if material in CUBIC:
        return GPA * cubic(*CUBIC[material], channel)
    return GPA * isotropic(*ISOTROPIC[material])


def misfit(germanium=0.0, carbon=0.0):
    """Lattice mismatch to silicon, (a - a_Si) / a_Si, of the mole fractions."""
    (a, b), (c, d) = MISFIT["germanium"], MISFIT["carbon"]
    return a * germanium + b * germanium ** 2 + c * carbon + d * carbon ** 2


def _gradient_integrals():
    """m[j, l, a, b] = integral over the unit cube of dN_a/dq_j dN_b/dq_l, and f[j, a] = integral of dN_a/dq_j."""
    g = 0.5 / np.sqrt(3)
    m, f = np.zeros((3, 3, 8, 8)), np.zeros((3, 8))
    for q in 0.5 + g * (2 * _CORNERS - 1):
        shape = np.where(_CORNERS, q, 1 - q)
        grad = np.array([(2 * _CORNERS[:, j] - 1) * shape[:, (j + 1) % 3] * shape[:, (j + 2) % 3] for j in range(3)])
        m += np.einsum("ja,lb->jlab", grad, grad) / 8
        f += grad / 8
    return m, f


class Elastic:
    """The structure's stiffness on the grid xe x ye x ze. material: (nx, ny, nz) index into tensors, -1 = empty.
    tensors: (n,3,3,3,3) stiffnesses, Pa. Lengths in any one unit (stress does not depend on it)."""

    def __init__(self, xe, ye, ze, material, tensors, *, mirror_x=(True, True), mirror_z=(True, True), clamp=True):
        self.edges = [np.asarray(a, float) for a in (xe, ye, ze)]
        self.cell = np.nonzero(material >= 0)
        self.c = np.asarray(tensors, float)[material[self.cell]]
        self.h = np.stack([np.diff(e)[i] for e, i in zip(self.edges, self.cell)], 1)
        n = [len(e) for e in self.edges]
        ids = np.arange(np.prod(n)).reshape(n)
        self.nodes = np.stack([ids[self.cell[0] + a, self.cell[1] + b, self.cell[2] + c] for a, b, c in _CORNERS], 1)
        self.volume = self.h.prod(1)
        m, self.f = _gradient_integrals()
        # Mean-strain elements: the cell stress that is stored is then the one in balance, so a state at rest
        # stays at rest when it is relaxed again (full integration loses its part that varies in the cell).
        # HOURGLASS of the rest keeps the zero-energy modes of the mean strain stiff.
        mean = np.einsum("ja,lb->jlab", self.f, self.f)
        self.m = mean + HOURGLASS * (m - mean)
        free = np.zeros((ids.size, 3), bool)
        free[np.unique(self.nodes)] = True
        for on, i in zip(mirror_x, (0, -1)):
            free[ids[i].ravel(), 0] &= not on
        for on, k in zip(mirror_z, (0, -1)):
            free[ids[:, :, k].ravel(), 2] &= not on
        free[ids[:, -1].ravel()] &= not clamp
        self.free, self.n = free, ids.size
        self._assemble(n)

    def _assemble(self, n):
        """3x3 blocks on the 27-point node stencil, added corner pair by corner pair."""
        scale = max(1.0, float(np.abs(self.c).max()) * float(self.edges[0][-1] - self.edges[0][0]))
        self.scale = scale
        blocks = np.zeros((self.n * 27, 9))
        for a in range(8):
            for b in range(8):
                step = _CORNERS[b] - _CORNERS[a] + 1
                slot = self.nodes[:, a] * 27 + step @ (9, 3, 1)
                weight = (self.m[:, :, a, b][None] / (self.h[:, :, None] * self.h[:, None, :])) * self.volume[:, None, None]
                k = np.einsum("eijkl,ejl->eik", self.c, weight, optimize=True).reshape(-1, 9) / scale
                for q in range(9):
                    blocks[:, q] += np.bincount(slot, k[:, q], len(blocks))
        offset = np.array([(i - 1) * n[1] * n[2] + (j - 1) * n[2] + (k - 1)
                           for i in range(3) for j in range(3) for k in range(3)])
        column = (np.arange(self.n)[:, None] + offset).ravel()
        row = np.repeat(np.arange(self.n), 27)
        keep = np.abs(blocks).max(1) > 0
        blocks, column, row = blocks[keep].reshape(-1, 3, 3), column[keep], row[keep]
        blocks *= self.free[row][:, :, None] * self.free[column][:, None, :]     # held displacements are zero
        start = np.concatenate([[0], np.cumsum(np.bincount(row, minlength=self.n))])
        self._lines = None
        self.k = sp.bsr_matrix((blocks, column.astype(np.int32), start.astype(np.int32)), shape=(3 * self.n,) * 2)

    def _line_solver(self):
        """Preconditioner: each vertical line of nodes solved exactly (thin flat cells couple mostly in y)."""
        nx, ny, nz = (len(e) for e in self.edges)
        order = np.arange(self.n).reshape(nx, ny, nz).transpose(0, 2, 1).ravel()        # line by line
        place = np.empty(self.n, int)
        place[order] = np.arange(self.n)
        block = np.repeat(np.arange(self.n), np.diff(self.k.indptr))
        a, b = place[block], place[self.k.indices]
        same = a // ny == b // ny
        a, b, data = a[same], b[same], self.k.data[same]
        # lower band storage: 3 values per node, the node below is next
        rows = (3 * a[:, None, None] + np.arange(3)[None, :, None] + np.zeros((1, 1, 3), int)).ravel()
        cols = (3 * b[:, None, None] + np.zeros((1, 3, 1), int) + np.arange(3)[None, None, :]).ravel()
        low = rows >= cols
        band = np.zeros((6, 3 * self.n))
        band[(rows - cols)[low], cols[low]] = data.ravel()[low]
        band[0, band[0] <= 0] = 1.0                                   # held displacements
        factor = cholesky_banded(band, lower=True)
        to = (3 * order[:, None] + np.arange(3)).ravel()

        def solve(r):
            z = np.empty_like(r)
            z[to] = cho_solve_banded((factor, True), r.ravel()[to].copy())
            return z
        return sla.LinearOperator(self.k.shape, solve)

    def relax(self, stress, tol=1e-6, maxiter=8000):
        """The equilibrium stress that `stress` (cells, 3, 3) relaxes to, and the displacement (nodes, 3)."""
        force = np.zeros((self.n, 3))
        for a in range(8):
            t = -np.einsum("eij,ej->ei", stress, self.f[:, a] / self.h) * self.volume[:, None] / self.scale
            for i in range(3):
                force[:, i] += np.bincount(self.nodes[:, a], t[:, i], self.n)
        force = np.where(self.free, force, 0.0).ravel()
        u, self.iterations = np.zeros_like(force), 0
        if np.abs(force).max() > 0:
            def count(_):
                self.iterations += 1
            if self._lines is None:
                self._lines = self._line_solver()
            u, info = sla.cg(self.k, force, rtol=tol, M=self._lines, maxiter=maxiter, callback=count)
            if info:
                raise RuntimeError(f"the elastic solution did not converge in {maxiter} iterations")
        u = u.reshape(-1, 3)
        grad = np.einsum("eak,ja,ej->ekj", u[self.nodes], self.f, 1 / self.h, optimize=True)
        return stress + np.einsum("eijkl,ekl->eij", self.c, grad, optimize=True), u


def misfit_stress(c, strain):
    """Stress of a crystal held at silicon's lattice: strain = its free misfit (cells,)."""
    return -np.einsum("eijkk->eij", c) * np.asarray(strain)[:, None, None]


ATOMS = 5.0e22                              # cm^-3 of silicon: the alloy fields are fraction x this
FIELDS = tuple("stress_" + n for n in NAMES)
DONE = "stress_done"                        # 1 where the material's own misfit is already in the stress
MAX_NODES = 250_000


def levels(stack, spac=None, ratio=1.3):
    """The y levels of the elastic grid: a line on every interface height that covers 2 % of the window,
    `spac` between them (default: 1/50 of the structured height), coarser into the substrate."""
    y_if = stack.interfaces()
    area = (np.diff(stack.xe)[:, None] * np.diff(stack.ze)[None, :]).ravel()
    area = area / area.sum()
    top = float(y_if[-1].min())
    ys, w = [], []
    for k in range(1, len(y_if)):
        real = (np.abs(y_if[k] - y_if[k - 1]) > EPS).ravel()
        ys.append(y_if[k].ravel()[real])
        w.append(area[real])
    ys, w = np.concatenate(ys), np.concatenate(w)
    deepest = float(ys.max())
    height = max(deepest - top, 1e-3 * (stack.y_bottom - top))
    h = spac or height / 50
    q, inverse = np.unique(np.round(ys / (0.25 * h)).astype(int), return_inverse=True)
    cover = np.bincount(inverse, w)
    mean = np.bincount(inverse, w * ys) / cover
    lines = []
    for i in np.argsort(-cover):                  # the largest flats first; none closer than half a cell
        if cover[i] >= 0.02 and all(abs(mean[i] - y) > 0.5 * h for y in lines):
            lines.append(float(mean[i]))
    lines = [y for y in lines if top + 0.5 * h < y < stack.y_bottom - 0.5 * h]
    return graded_lines(top, stack.y_bottom, [(y, h) for y in (*lines, deepest)], ratio=ratio,
                        spac=(stack.y_bottom - top) / 4, end_spac=h, end_spac_hi=(stack.y_bottom - top) / 4)


def balance(mesh, *, channel=110, intrinsic=None, relax=0.0, spac=None, log=print):
    """Bring the wafer to mechanical equilibrium: the stress it had, plus the misfit of alloys and the
    intrinsic stress of films (material -> Pa, biaxial, tension positive) that are new since the last call.
    relax: the share of the new alloys' misfit already lost to dislocations (0 coherent, 1 relaxed).
    Writes the stress fields (Pa) and returns the elastic grid's edges and cell stresses."""
    stack, nz = mesh.stack, mesh.stack.shape[1]
    intrinsic = intrinsic or {}
    for name in (*FIELDS, DONE):
        mesh.add_field(name)
    ye = levels(stack, spac)
    yc = 0.5 * (ye[1:] + ye[:-1])
    shape = (len(stack.xe) - 1, len(yc), nz)
    nodes = (shape[0] + 1) * len(ye) * (nz + 1)
    if nodes > MAX_NODES:
        raise ValueError(f"stress: {nodes} grid nodes (limit {MAX_NODES}); use a larger spac=, a coarser "
                         "maskgrid or a smaller window")
    # the mesh cell at each box centre
    key = 2.0 * (stack.y_bottom - float(mesh.y0.min())) + 1.0
    flat = mesh.col * key + mesh.y1
    col = np.arange(shape[0] * nz)
    at = np.searchsorted(flat, col[:, None] * key + yc[None, :])
    inside = yc[None, :] > mesh.y0[mesh.start[:-1]][:, None]
    at = np.where(inside, np.minimum(at, mesh.n - 1), -1).reshape(shape[0], nz, -1).transpose(0, 2, 1)
    stiff = {m: stiffness(m, channel) for m in {like(n) for n in mesh.name}}
    loaded = np.array([stiff[like(n)] is not None for n in mesh.name])
    at = np.where((at >= 0) & loaded[at], at, -1)
    # one tensor per physics material, the Ge fraction of crystals in 2 % steps
    ge = mesh.fields.get("germanium", np.zeros(mesh.n)) / ATOMS
    carbon = mesh.fields.get("carbon", np.zeros(mesh.n)) / ATOMS
    crystal = np.isin(mesh.name, CRYSTALS)
    step = np.where(crystal, np.round(np.clip(ge, 0, 1) * 50), 0).astype(int)
    kinds, tensors, index = {}, [], np.zeros(mesh.n, int)
    germanium = stiffness("germanium", channel)
    for m, g in sorted({(like(n), int(q)) for n, q, k in zip(mesh.name, step, loaded) if k}):
        kinds[m, g] = len(tensors)
        tensors.append(stiff[m] + g / 50 * (germanium - stiff[m]))
        index[(mesh.mat == m) & (step == g)] = kinds[m, g]
    solid = Elastic(stack.xe, ye, stack.ze, np.where(at >= 0, index[at], -1), tensors)
    cell = at[solid.cell]
    stress = np.zeros((len(cell), 3, 3))
    for name, (i, j) in zip(FIELDS, VOIGT):
        stress[:, i, j] = stress[:, j, i] = mesh.fields[name][cell]
    fresh = 1.0 - np.clip(mesh.fields[DONE], 0.0, 1.0)
    stress += misfit_stress(solid.c, (np.where(crystal, misfit(ge, carbon), 0.0) * fresh * (1.0 - relax))[cell])
    for m, value in intrinsic.items():             # an isotropic start that relaxes to `value` in a flat film
        nu = ISOTROPIC[like(m)][1] if like(m) in ISOTROPIC else 0.28
        stress += ((mesh.name == m) * fresh * value * (1 - nu) / (1 - 2 * nu))[cell][:, None, None] * np.eye(3)
    if not stress.any():                           # one deck, many devices: nothing here is strained
        mesh.fields[DONE] = loaded.astype(float)
        log("process3d: stress: none (no alloy misfit or film stress)")
        return solid, stress
    out, _ = solid.relax(stress)
    # back to the mesh cells: the box at each cell's centre if it is the same layer, else the nearest one that is
    full = np.full(shape, -1)
    full[solid.cell] = np.arange(len(cell))
    ix, iz = np.divmod(mesh.col, nz)
    j = np.clip(np.searchsorted(ye, 0.5 * (mesh.y0 + mesh.y1)) - 1, 0, shape[1] - 1)
    pick = np.full(mesh.n, -1)
    for shift in range(4):
        for s in (shift, -shift):
            box = full[ix, np.clip(j + s, 0, shape[1] - 1), iz]
            good = (pick < 0) & (box >= 0)
            good[good] = mesh.layer[cell[box[good]]] == mesh.layer[good]
            pick[good] = box[good]
    ok = pick >= 0
    for name, (a, b) in zip(FIELDS, VOIGT):
        mesh.fields[name] = np.where(ok, out[pick, a, b], np.where(loaded, mesh.fields[name], 0.0))
    mesh.fields[DONE] = loaded.astype(float)
    log(f"process3d: stress: {' x '.join(map(str, shape))} boxes, {solid.iterations} iterations; "
        + "; ".join(f"{m} xx {out[sel][:, 0, 0].min() / GPA:+.2f} .. {out[sel][:, 0, 0].max() / GPA:+.2f} GPa"
                    for m in dict.fromkeys(mesh.name) if (sel := mesh.name[cell] == m).any() and m in CRYSTALS))
    return solid, out
