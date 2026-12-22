"""Layer-stack (dexel) wafer geometry on a graded column grid.

The wafer is an ordered list of layers from the substrate up. Each layer is a material and a
thickness map T[ix, iz] >= 0 over the columns (cells of the tensor grid xe x ze). The
substrate bottom is fixed at y = y_bottom (depth, positive down); interface k of a column is
y_bottom - sum(T[:k]). See suprem4/doc/process3d_design.md.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np

EPS = 1e-6  # um: thinner than this is no material

MATERIALS = ("silicon", "oxide", "nitride", "poly", "photoresist", "aluminum",
             "oxynitride", "titanium", "tisi2", "molybdenum", "gaas", "hfo2", "tungsten",
             "sige", "sic", "teos", "psg", "sicn")
# materials with their own name for etching and display; everything else treats them as the second one
# (SiGe and Si:C: silicon with a germanium / carbon field)
LIKE = {"sige": "silicon", "sic": "silicon", "teos": "oxide", "psg": "oxide", "sicn": "nitride"}
CRYSTALS = ("silicon", "sige", "sic")   # epitaxy grows on these
GAS = "gas"                             # an open gap below an overhang (a layer with nothing in it)
ALIASES = {"oxynitr": "oxynitride", "resist": "photoresist", "polysilicon": "poly",
           "aluminium": "aluminum", "al": "aluminum", "sicarbon": "sic", "si:c": "sic",
           "hafnia": "hfo2", "metal": "tungsten"}


def material_name(word: str) -> str:
    w = word.lower()
    w = ALIASES.get(w, w)
    if w not in MATERIALS:
        raise ValueError(f"unknown material {word!r}")
    return w


def like(material: str) -> str:
    """The material whose physics `material` uses."""
    return LIKE.get(material, material)


_UID = [0]


def new_uid() -> int:
    _UID[0] += 1
    return _UID[0]


@dataclass
class Layer:
    material: str
    T: np.ndarray  # (nx, nz) thickness, um
    uids: frozenset = None  # identity for doping remaps; a merge unites its layers' ids

    def __post_init__(self):
        if self.uids is None:
            self.uids = frozenset([new_uid()])

    def copy(self):
        return Layer(self.material, self.T.copy(), self.uids)


class Stack:
    def __init__(self, xe, ze, y_bottom: float, substrate: str = "silicon", y_top: float = 0.0):
        self.xe = np.asarray(xe, float)
        self.ze = np.asarray(ze, float)
        self.y_bottom = float(y_bottom)
        shape = (len(self.xe) - 1, len(self.ze) - 1)
        self.layers: list[Layer] = [Layer(material_name(substrate), np.full(shape, y_bottom - y_top))]

    # ------------------------------------------------------------------ queries
    @property
    def shape(self):
        return self.layers[0].T.shape

    @property
    def xc(self):
        return 0.5 * (self.xe[:-1] + self.xe[1:])

    @property
    def zc(self):
        return 0.5 * (self.ze[:-1] + self.ze[1:])

    def copy(self):
        new = Stack.__new__(Stack)
        new.xe, new.ze, new.y_bottom = self.xe.copy(), self.ze.copy(), self.y_bottom
        new.layers = [layer.copy() for layer in self.layers]
        return new

    def interfaces(self) -> np.ndarray:
        """(nlayers + 1, nx, nz): y of every layer boundary, bottom (index 0) to top."""
        T = np.stack([layer.T for layer in self.layers])
        return self.y_bottom - np.concatenate([np.zeros((1,) + self.shape), np.cumsum(T, axis=0)])

    def surface(self) -> np.ndarray:
        """y of the top surface (smaller y is higher)."""
        return self.y_bottom - sum(layer.T for layer in self.layers)

    def top_material(self) -> np.ndarray:
        """(nx, nz) array of material names exposed at the top of each column."""
        out = np.full(self.shape, "", dtype=object)
        for layer in self.layers:
            out[layer.T > EPS] = layer.material
        return out

    def thickness(self, material: str) -> np.ndarray:
        material = material_name(material)
        return sum((layer.T for layer in self.layers if layer.material == material),
                   np.zeros(self.shape))

    def material_at(self, y: np.ndarray) -> np.ndarray:
        """Material index (into self.layers) at depth y[ix, iz]; -1 above the surface."""
        y_if = self.interfaces()
        idx = np.full(self.shape, -1)
        for k in range(len(self.layers)):
            inside = (y <= y_if[k]) & (y > y_if[k + 1])
            idx[inside] = k
        return idx

    # ------------------------------------------------------------- operations
    def _ball(self, H: np.ndarray, t: float, sign: int) -> np.ndarray:
        """Ball offset of the surface H by t.

        sign = -1: min_n H(n) - sqrt(t^2 - d^2)  (surface of the solid grown by t: deposit)
        sign = +1: max_n H(n) + sqrt(t^2 - d^2)  (gas region grown by t: isotropic etch front)
        d is the distance from the centre of column c to the rectangle of column n.
        """
        xc, zc = self.xc, self.zc
        nx, nz = H.shape
        best = H + sign * t
        if float(H.max() - H.min()) <= 1e-12:
            return best                      # flat: every neighbour gives at most H -+ t

        def gaps(edges, cen, n):
            """{offset: (index range of c, gap distance array)} for every offset with gap <= t."""
            out = {}
            offsets = [o for step in (1, -1) for o in range(0 if step > 0 else -1, step * n, step)]
            stop = set()
            for off in offsets:
                direction = off >= 0
                if direction in stop:
                    continue
                lo, hi = max(0, -off), min(n, n - off)
                c = np.arange(lo, hi)
                nb = c + off
                if off > 0:
                    g = edges[nb] - cen[c]
                elif off < 0:
                    g = cen[c] - edges[nb + 1]
                else:
                    g = np.zeros(len(c))
                g = np.maximum(g, 0.0)
                if g.min() <= t:
                    out[off] = (lo, hi, g)
                else:  # gaps grow with |offset|
                    stop.add(direction)
            return out

        gx, gz = gaps(self.xe, xc, nx), gaps(self.ze, zc, nz)
        for ox, (xlo, xhi, dx) in gx.items():
            for oz, (zlo, zhi, dz) in gz.items():
                if ox == 0 and oz == 0:
                    continue
                if dx.min() ** 2 + dz.min() ** 2 > t * t:
                    continue                 # this offset pair is out of reach everywhere
                d2 = dx[:, None] ** 2 + dz[None, :] ** 2
                ok = d2 <= t * t
                if not ok.any():
                    continue
                Hn = H[xlo + ox:xhi + ox, zlo + oz:zhi + oz]
                cand = Hn + sign * np.sqrt(np.where(ok, t * t - d2, 0.0))
                cur = best[xlo:xhi, zlo:zhi]
                if sign < 0:
                    best[xlo:xhi, zlo:zhi] = np.where(ok, np.minimum(cur, cand), cur)
                else:
                    best[xlo:xhi, zlo:zhi] = np.where(ok, np.maximum(cur, cand), cur)
        return best

    def deposit(self, material: str, thick: float):
        """Conformal deposit: new top surface is the solid grown by a ball of radius thick."""
        if thick <= 0:
            return
        if any(layer.material == GAS for layer in self.layers):
            from .epitaxy import deposit_conformal, fill_gaps    # the film also coats the gaps under overhangs
            if thick < max(layer.T.max() for layer in self.layers if layer.material == GAS):
                self.layers = deposit_conformal(self, material_name(material), float(thick)).layers
                return
            fill_gaps(self, material_name(material))             # thicker than every gap: they are full
        H = self.surface()
        new_top = self._ball(H, float(thick), -1)
        self.layers.append(Layer(material_name(material), np.maximum(H - new_top, 0.0)))

    def remove_top_run(self, material: str, amount=np.inf, where=None) -> np.ndarray:
        """Remove up to `amount` (scalar or (nx, nz)) of the topmost contiguous run of
        `material` in the columns `where` (bool (nx, nz), default all). Returns removed depth."""
        material = material_name(material)
        left = np.broadcast_to(np.asarray(amount, float), self.shape).copy()
        active = np.ones(self.shape, bool) if where is None else np.asarray(where, bool).copy()
        removed = np.zeros(self.shape)
        for layer in reversed(self.layers):
            present = layer.T > EPS
            if layer.material == GAS:             # opened from above: no longer a gap, the etch goes on below
                layer.T = np.where(active, 0.0, layer.T)
                continue
            if layer.material != material:
                active &= ~present
                continue
            take = np.where(active & present, np.minimum(layer.T, left), 0.0)
            layer.T -= take
            left -= take
            removed += take
            active &= ~(present & (layer.T > EPS))  # stopped inside this layer
            layer.T[layer.T <= EPS] = 0.0
        self._drop_empty()
        return removed

    def etch_dry(self, material: str, thick: float, where=None):
        """Directional etch straight down: up to thick of the exposed material."""
        return self.remove_top_run(material, float(thick), where)

    def etch_isotropic(self, material: str, thick: float, where=None, substeps: int | None = None):
        """Isotropic (wet) etch: the gas region grows by thick, removing only the exposed
        run of `material`. Substeps let the front follow the etched cavity."""
        thick = float(thick)
        if thick <= 0:
            return np.zeros(self.shape)
        dmin = min(np.diff(self.xe).min(), np.diff(self.ze).min())
        n = substeps or int(np.clip(np.ceil(thick / max(2 * dmin, 1e-3)), 1, 8))
        total = np.zeros(self.shape)
        for _ in range(n):
            H = self.surface()
            front = self._ball(H, thick / n, +1)
            total += self.remove_top_run(material, np.maximum(front - H, 0.0), where)
        return total

    def etch_all(self, material: str):
        """Remove every exposed run of the material; warn if some stays buried."""
        material = material_name(material)
        total = np.zeros(self.shape)
        while True:
            r = self.remove_top_run(material)
            total += r
            if r.max() <= EPS:
                break
        if self.thickness(material).max() > EPS:
            warnings.warn(f"etch {material} all: buried {material} is kept (it is not exposed)")
        return total

    def cmp(self, y_plane: float):
        """Planarise: remove everything above y = y_plane."""
        y_if = self.interfaces()
        for k, layer in enumerate(self.layers):
            bottom, top = y_if[k], y_if[k + 1]
            keep = np.clip(bottom - np.maximum(top, y_plane), 0.0, None)
            layer.T = np.minimum(layer.T, keep)
            if k > 0:
                layer.T[layer.T <= EPS] = 0.0   # no sub-EPS slivers left by the plane
        covered = np.zeros(self.shape, bool)
        for layer in reversed(self.layers):     # a gap cut open is outside the wafer
            if layer.material == GAS:
                layer.T = np.where(covered, layer.T, 0.0)
            covered |= (layer.T > EPS) & (layer.material != GAS)
        self._drop_empty()

    def _drop_empty(self):
        """Drop layers with no material left and merge equal neighbours (never the substrate)."""
        kept = [self.layers[0]] + [l for l in self.layers[1:] if l.T.max() > EPS]
        merged = [kept[0]]
        for layer in kept[1:]:
            if layer.material == merged[-1].material:
                merged[-1] = Layer(layer.material, merged[-1].T + layer.T,
                                   merged[-1].uids | layer.uids)
            else:
                merged.append(layer)
        self.layers = merged
