"""Run a SUPREM-IV process deck in 3D on a GDS device window.

    python -m process3d DECK DEVICES.json DEVICE [--out DIR]

The deck is the same `process.in` the 2D flow renders per cutline: `mask name=… gds=…`
cards map layers, `maskgrid spac=` sets the coarse lateral spacing, `line y` cards set the
depth range. Each `structure outfile=NAME.str` writes NAME.vtu (3D structure) in DIR.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import warnings
from pathlib import Path

import numpy as np

from . import masks as mk
from .columns import ColumnMesh
from .export import write_hex_vtu
from .diffuse import Diffuser
from .implant import implant as do_implant_3d
from .models import Models
from .oxidize import oxidize
from .grid import graded_lines, line_spacing
from .stress import FIELDS, balance
from .epitaxy import Front, GrowthShape
from .stack import _UID, CRYSTALS, GAS, MATERIALS, Layer, Stack, material_name, new_uid
from .undercut import etch_undercut

maskdeck = mk.maskdeck
IMPURITIES = {"boron", "phosphorus", "arsenic", "antimony", "bf2", "indium", "germanium",
              "carbon", "fluorine", "interst", "vacancy", "trap", "nitrogen", "gallium",
              "beryllium", "magnesium", "selenium", "silicon", "tin", "zinc", "cesium",
              "gold", "generic"}
IGNORED = {"option", "method", "boundary", "regrid", "print.1d", "plot.1d", "plot.2d",
           "select", "contour", "echo", "pause", "set", "unset", "source", "comment",
           "electrode", "profile", "savefile", "loadfile", "material", "mode"}


class DeckError(ValueError):
    pass


class Process3D:
    def __init__(self, deck: str, layout: mk.Layout3D | None, out_dir: Path, *, log=print):
        self.deck = deck
        self.layout = layout
        self.out = Path(out_dir)
        self.log = log
        self.mask_layers = maskdeck.parse_layers(deck)
        self.maskgrid = {}
        self.symmetric = ""       # axes whose column grid mirrors itself about the window centre
        self.ylines: list[tuple[float, float, str | None]] = []
        self.regions: list[tuple[str, dict]] = []
        self.model_cards: list[str] = []
        self.models = Models()
        self.stack: Stack | None = None
        self.mesh: ColumnMesh | None = None
        self.substrate_doping: dict[str, float] = {}
        self.skipped: dict[str, int] = {}
        self.outputs: list[Path] = []
        self.orient = 100
        self.channel = None           # crystal direction of x (110, 100), known once a `stress` card ran
        self._prev_oxidizing = False

    # ---------------------------------------------------------------- driver
    def _lines(self):
        """(line number, card) with comments removed and trailing-backslash continuations
        joined (SUPREM-IV syntax)."""
        pending, first = "", None
        for number, raw in enumerate(self.deck.splitlines(), 1):
            line = raw.split("#", 1)[0].rstrip()
            if first is None:
                first = number
            if line.endswith("\\"):
                pending += line[:-1] + " "
                continue
            yield first, (pending + line).strip()
            pending, first = "", None
        if pending.strip():
            yield first, pending.strip()

    def run(self):
        self.out.mkdir(parents=True, exist_ok=True)
        for number, line in self._lines():
            if not line:
                continue
            command, params = maskdeck.tokens(line)
            words = line.split()
            try:
                if command == "quit":
                    break
                handler = getattr(self, "do_" + command.replace(".", "_"), None)
                if handler is not None:
                    handler(params, words, line)
                elif command in IMPURITIES or command in MATERIALS or command == "oxide":
                    self.model_cards.append(line)
                    self.models.card(line)
                elif command in IGNORED:
                    pass
                else:
                    self._skip(command, line)
            except DeckError as exc:
                raise DeckError(f"line {number}: {exc}") from None
        if self.skipped:
            self.log("process3d: not simulated in 3D yet: "
                     + ", ".join(f"{k} x{v}" for k, v in sorted(self.skipped.items())))
        return self.outputs

    def _skip(self, what, line):
        self.skipped[what] = self.skipped.get(what, 0) + 1
        if self.skipped[what] == 1:
            self.log(f"process3d: skipping `{line}` (not simulated in 3D yet)")

    def _geometry(self, op):
        """Apply op(stack) to a copy of the stack and carry the doping over."""
        new = self.stack.copy()
        op(new)
        self.mesh = self.mesh.remapped(new)
        self.stack = new

    def _need_stack(self, line):
        if self.stack is None:
            raise DeckError(f"`{line}` comes before `initialize`")
        return self.stack

    # ----------------------------------------------------------------- grid
    def do_mask(self, params, words, line):
        pass  # parsed up front by maskdeck.parse_layers

    def do_maskgrid(self, params, words, line):
        self.maskgrid = {k: float(v) for k, v in params.items() if v is not True and k != "symmetric"}
        self.symmetric = str(params.get("symmetric", "")).lower()
        if self.symmetric not in ("", "x", "z", "xz"):
            raise DeckError(f"maskgrid symmetric= takes x, z or xz: {line}")

    def do_line(self, params, words, line):
        axis = words[1].lower() if len(words) > 1 else ""
        if axis == "y":
            self.ylines.append((float(params["loc"]), float(params.get("spac", 0.1)),
                                params.get("tag") if isinstance(params.get("tag"), str) else None))

    def do_region(self, params, words, line):
        lateral = [k for k in ("xlo", "xhi") if k in params]
        if lateral:
            self.log(f"process3d: region {', '.join(lateral)}= ignored (regions span the window "
                     f"in 3D): {line}")
        self.regions.append((material_name(words[1]), params))

    def _y_of(self, value):
        tags = {tag: loc for loc, _, tag in self.ylines if tag}
        if isinstance(value, str) and value in tags:
            return tags[value]
        return float(value)

    def _column_grid(self):
        if self.layout is None:
            raise DeckError("a 3D run needs a device window (layout)")
        spac = self.maskgrid.get("spac", 0.1)
        ax, az = [], []
        W, L = self.layout.width_x, self.layout.width_z
        for name, layer in self.mask_layers.items():
            # the shapes as the deck uses them: the layer's own grow/shrink/shift
            polys = mk.transformed(self.layout.polygons.get(name, []), grow=layer.grow,
                                   shrink=layer.shrink, shift_x=self._shift(layer, {}))
            if layer.edge_spacing is not None:
                for p in polys:
                    x, z = mk.edge_anchors([p], W, L, layer.edge_spacing)
                    ax += x
                    az += z
                for off, h in layer.film_lines():        # outer faces of the sidewall films
                    for p in mk.transformed(polys, grow=off):
                        x, z = mk.edge_anchors([p], W, L, h)
                        ax += x
                        az += z
            if layer.halo is not None:
                for p in polys:
                    p = np.asarray(p)
                    for lo, hi, acc in ((p[:, 0].min(), p[:, 0].max(), ax),
                                        (p[:, 1].min(), p[:, 1].max(), az)):
                        for v in (lo - layer.halo, 0.5 * (lo + hi), hi + layer.halo):
                            acc.append((float(v), layer.halo_spacing))
        left = self.maskgrid.get("left.spac", spac)
        right = self.maskgrid.get("right.spac", left)
        if "x" in self.symmetric:
            if left != right:
                raise DeckError("maskgrid symmetric=x needs equal left.spac and right.spac")
            xe = self._mirrored(W, ax, spac, left, "x")
        else:
            xe = graded_lines(0.0, W, ax, spac=spac, ratio=1.3, end_spac=left, end_spac_hi=right)
        ze = (self._mirrored(L, az, spac, spac, "z") if "z" in self.symmetric
              else graded_lines(0.0, L, az, spac=spac, ratio=1.3))
        return xe, ze

    @staticmethod
    def _mirrored(length, anchors, spac, end, axis):
        """Grid lines of a mirror symmetric layout: the lower half's lines and their images, with
        the centre a line (a half device cuts there)."""
        mid = 0.5 * length
        here = np.unique(np.round([a for a, _ in anchors], 7))
        if here.size and np.max(np.abs(here + here[::-1] - length)) > 1e-6:
            raise DeckError(f"maskgrid symmetric={axis}: the mask edges are not mirror symmetric about "
                            f"the window centre ({axis} = {mid:g} um)")
        near = min((h for a, h in anchors), default=spac)
        low = [(a, h) for a, h in anchors if a <= mid + 1e-9]
        reach = min((mid - a for a, _ in low if mid - a > 1e-9), default=mid)
        centre = min(spac, max(near, reach / 3))
        lines = graded_lines(0.0, mid, low, spac=spac, ratio=1.3, end_spac=end, end_spac_hi=centre)
        return np.concatenate([lines, length - lines[-2::-1]])

    # ------------------------------------------------------------ initialize
    def do_initialize(self, params, words, line):
        if not self.ylines:
            raise DeckError("`line y` cards are needed before initialize")
        xe, ze = self._column_grid()
        y_top = min(loc for loc, _, _ in self.ylines)
        y_bottom = max(loc for loc, _, _ in self.ylines)
        layers = []
        for material, p in self.regions:
            lo = self._y_of(p.get("ylo", y_top))
            hi = self._y_of(p.get("yhi", y_bottom))
            layers.append((hi, lo, material))
        if not layers:
            layers = [(y_bottom, y_top, "silicon")]
        layers.sort(reverse=True)  # deepest first
        stack = Stack(xe, ze, layers[0][0], layers[0][2], y_top=layers[0][1])
        for bottom, top, material in layers[1:]:
            stack.layers.append(type(stack.layers[0])(material, np.full(stack.shape, bottom - top)))
        self.stack = stack
        self.orient = int(float(params.get("orient", 100)))
        for key, value in params.items():
            if key in IMPURITIES and key != "silicon":
                self.substrate_doping[key] = float(params.get("conc", value if value is not True else 0))
        self.mesh = ColumnMesh(stack, [(loc, sp) for loc, sp, _ in self.ylines])
        for species, conc in self.substrate_doping.items():
            self.mesh.add_field(species)[:] = conc   # as SUPREM: every initial region
        nx, nz = stack.shape
        self.log(f"process3d: {nx} x {nz} columns ({nx * nz}), window "
                 f"{self.layout.width_x:g} x {self.layout.width_z:g} um, {self.layout.source}")

    # ------------------------------------------------------- deposit / etch
    def do_deposit(self, params, words, line):
        self._need_stack(line)
        material = material_name(words[1])
        thick = float(params.get("thick", params.get("thickness", 0)))
        if thick <= 0 and len(words) > 2 and re.fullmatch(r"[-+.\deE]+", words[2]):
            thick = float(words[2])  # `deposit oxynitride 0.003`
        doped = [k for k in params if k in IMPURITIES and k != "silicon"]
        if doped or "conc" in params:
            self.log(f"process3d: in-situ deposit doping is not modelled in 3D yet (the "
                     f"{material} is undoped; use `doping`): {line}")
        self._geometry(lambda st: st.deposit(material, thick))

    def do_epitaxy(self, params, words, line):
        """Epitaxial growth on the exposed crystal (epitaxy.py): silicon, SiGe or Si:C, doped as it grows.

            epitaxy sige thick=0.03 ge=0.75 boron=2e20 r111=0.4
            epitaxy silicon thick=2 phosphorus=1e16 time=20 temp=1050

        thick: growth on a flat (100) surface, um. ge= / c=: mole fraction; <dopant>=: concentration, cm^-3.
        r110=, r111=, r311=: growth rate on those facets relative to (100) (none given: the same in every
        direction, rounded corners; r110 is 1 when only another is given); channel=110|100: crystal direction of the window's x axis. nonselective: poly grows on
        everything that is not crystal (rate poly.rate=). Exposed poly always takes poly, unless nopoly.
        time= (min) and temp= (C): the wafer is annealed as the film grows, in steps= parts (4)."""
        self._need_stack(line)
        material = material_name(words[1]) if len(words) > 1 and "=" not in words[1] else ""
        if material not in CRYSTALS:
            raise DeckError(f"epitaxy grows {', '.join(CRYSTALS)}: {line}")

        def value(key, default=None, lo=0.0, hi=np.inf):
            if key not in params:
                return default
            try:
                v = float(params[key])
            except (TypeError, ValueError):
                raise DeckError(f"{key}= needs a number: {line}") from None
            if not lo <= v <= hi:
                raise DeckError(f"{key}={v:g} is outside {lo:g} .. {hi:g}: {line}")
            return v
        known = {"thick", "ge", "c", "channel", "poly.rate", "time", "temp", "steps", "r110", "r111", "r311",
                 "nonselective", "nopoly", material, words[1].lower(), *DONORS, *ACCEPTORS}
        unknown = sorted(set(params) - known)
        if unknown:
            raise DeckError(f"epitaxy: unknown {', '.join(unknown)}: {line}")
        thick = value("thick")
        if not thick:
            raise DeckError(f"epitaxy needs thick= (um): {line}")
        grown = {s: value(s) for s in DONORS + ACCEPTORS if s in params}
        x_ge, x_c = value("ge", 0.0, hi=1.0), value("c", 0.0, hi=1.0)
        if (material == "sige") != (x_ge > 0) or (material == "sic") != (x_c > 0):
            raise DeckError(f"epitaxy sige needs ge= and sic needs c= (mole fractions, > 0), silicon neither: {line}")
        alloy = {"germanium": x_ge * SI_DENSITY, "carbon": x_c * SI_DENSITY}
        grown.update({s: v for s, v in alloy.items() if v})
        rates = {f: value(f"r{f}") for f in ("110", "111", "311") if f"r{f}" in params}
        time_, temp = value("time", 0.0), value("temp")
        if (time_ > 0) != (temp is not None):
            raise DeckError(f"epitaxy: time= and temp= go together: {line}")
        steps = int(value("steps", 4, lo=1, hi=8))
        if rates and self.orient != 100:
            raise DeckError(f"facet rates are for (100) wafers, not ({self.orient}): {line}")
        try:
            growths = [(material, CRYSTALS, GrowthShape(rates, str(params.get("channel", "110"))))]
            solids = tuple({l.material for l in self.stack.layers} - set(CRYSTALS) - {GAS})
            on = solids if params.get("nonselective") is True else () if params.get("nopoly") is True else ("poly",)
            if set(on) & set(solids):
                rate = value("poly.rate", 1.0, lo=1e-3)
                growths.append(("poly", on, GrowthShape(speed=rate)))
            front = Front(self.stack, thick, growths)
        except ValueError as exc:
            raise DeckError(f"{exc}: {line}") from None
        uids = [frozenset([new_uid()]) for _ in growths]
        both = frozenset().union(*uids)
        for s in grown:
            self.mesh.add_field(s)
        t0 = time.time()
        # each anneal at the mean thickness of its share of the growth, then the rest of the film. The
        # shares grow with time: dopant escapes, or enters the film, mostly while the film is thin
        ends = (np.arange(steps + 1) / steps) ** 2
        shares, clocks = np.diff(ends), [1.0]
        if time_:
            clocks = [*(0.5 * (ends[1:] + ends[:-1])), 1.0]
        for part, clock in enumerate(clocks):
            stack, where = front.at(thick * clock, uids)
            layers = [i for w in where.values() for i in w]
            if not layers and not time_:      # one deck, many devices: this window is masked
                self.log(f"process3d: epitaxy {material}: nothing grew (no exposed crystal in the window)")
                return
            # the part of each cell that was there before keeps its profile; the new part is as grown
            old = self.mesh.add_field("_grown")
            old[np.isin(self.mesh.layer, [i for i, l in enumerate(self.stack.layers) if l.uids & both])] = 1.0
            self.mesh = self.mesh.remapped(stack, fixed=both)
            self.stack = stack
            fresh = np.isin(self.mesh.layer, layers) * (1.0 - np.clip(self.mesh.fields.pop("_grown"), 0.0, 1.0))
            for s, conc in grown.items():
                sel = fresh if s not in alloy else fresh * np.isin(self.mesh.layer, where[material])
                self.mesh.fields[s] += conc * sel
            if time_ and part < steps:
                Diffuser(self.mesh, self.models, log=self.log).anneal(lambda _t: temp + 273.0, 60.0 * time_ * shares[part])
        for i in layers:                          # from here on every layer is its own
            self.stack.layers[i].uids = frozenset([new_uid()])
        area = np.diff(self.stack.xe)[:, None] * np.diff(self.stack.ze)[None, :]
        got = {name: sum(float((self.stack.layers[i].T * area).sum()) for i in w) for name, w in where.items()}
        gaps = any(l.material == GAS for l in self.stack.layers)
        self.log(f"process3d: epitaxy {material} {1e3 * thick:g} nm: "
                 + ", ".join(f"{v * 1e9:.4g} nm3 {n}" for n, v in got.items() if v > 0)
                 + (", open gaps under overhangs" if gaps else "") + f", {time.time() - t0:.1f} s")

    def do_stress(self, params, words, line):
        """Mechanical equilibrium of the wafer as it stands (stress.py):

            stress                      after the source/drain epitaxy, and again after the dummy gate is gone
            stress nitride=1e9          the nitride deposited since the last card has 1 GPa of tension

        Each card adds the lattice misfit of the SiGe or Si:C grown since the last one, and the intrinsic
        stress <material>= (Pa, biaxial, tension positive) of new films, then relaxes the whole structure.
        Material removed between two cards lets go of its load. relax=0.3: dislocations have taken 30 % of
        the misfit of the alloys new to this card (a measured input, not a prediction). channel=110|100: the crystal direction of
        the window's x axis; spac=: the vertical grid of the structured part, um."""
        self._need_stack(line)
        if self.orient != 100:
            raise DeckError(f"stress is for (100) wafers, not ({self.orient}): {line}")
        films, spac, relax = {}, None, 0.0
        for key, text in params.items():
            if key == words[0].lower():
                continue
            try:
                if key == "channel":
                    if str(text) not in ("110", "100"):
                        raise ValueError
                elif key == "relax":
                    relax = float(text)
                    if not 0 <= relax <= 1:
                        raise ValueError
                elif key == "spac":
                    spac = float(text)
                    if not spac > 0:
                        raise ValueError
                else:
                    films[material_name(key)] = float(text)
            except (TypeError, ValueError):
                raise DeckError(f"stress: {key}={text} is not understood: {line}") from None
        channel = int(params.get("channel", self.channel or 110))
        if self.channel not in (None, channel):
            raise DeckError(f"stress: the channel direction was <{self.channel}> in the card before: {line}")
        self.channel = channel                    # the device deck gives Genius the crystal axes (device.py)
        try:
            balance(self.mesh, channel=channel, intrinsic=films, relax=relax, spac=spac, log=self.log)
        except (ValueError, RuntimeError) as exc:
            raise DeckError(f"{exc}: {line}") from None

    def do_doping(self, params, words, line):
        """Analytic Gaussian doping of the semiconductors (an ideal junction, no implant tables):

            doping arsenic conc=1.5e20 peak=0.01 sigma=0.013 lateral=0.0025 mask=GATE edge.conc=1e19

        conc (peak, cm^-3) or dose (cm^-2, = conc sigma sqrt(2 pi)); N = conc
        exp(-(d - peak)^2 / (2 sigma^2)) with d the depth below y= (default: the highest silicon
        surface). mask=/invert/grow/... open it as in `etch`: outside the openings it falls as
        exp(-(s / lateral)^2), s the distance from the opening's edge. edge.conc=C puts the
        concentration C (at the peak depth), not the peak, on the opening's edge."""
        self._need_stack(line)
        species = next((w.lower() for w in words[1:] if "=" not in w and w.lower() in DONORS + ACCEPTORS), None)
        if species is None:
            raise DeckError(f"doping needs a dopant ({', '.join(DONORS + ACCEPTORS)}): {line}")

        def value(key, default=None):
            if key not in params:
                if default is None:
                    raise DeckError(f"doping needs {key}=: {line}")
                return default
            try:
                return float(params[key])
            except (TypeError, ValueError):
                raise DeckError(f"{key}= needs a number: {line}") from None
        peak, sigma, lateral = value("peak", 0.0), value("sigma"), value("lateral", 0.0)
        if sigma <= 0 or lateral < 0:
            raise DeckError(f"doping needs sigma > 0 and lateral >= 0: {line}")
        if ("conc" in params) == ("dose" in params):
            raise DeckError(f"doping needs conc= or dose= (one of them): {line}")
        conc = value("conc") if "conc" in params else value("dose") / (np.sqrt(2 * np.pi) * sigma * 1e-4)
        mesh, st = self.mesh, self.stack
        semi = np.isin(mesh.mat, ("silicon", "poly"))
        if not semi.any():
            raise DeckError(f"no silicon to dope: {line}")
        y0 = value("y") if "y" in params else float(mesh.y0[semi].min())
        shape = np.ones(st.shape)
        if "mask" in params:
            polys, invert = self._mask_shapes(params, line)
            s = mk.signed_distance(polys, st.xc, st.zc)
            s = -s if invert else s                        # > 0 outside the opening
            edge = value("edge.conc", conc)
            if not 0 < edge <= conc:
                raise DeckError(f"edge.conc= must lie between 0 and the peak {conc:.3g}: {line}")
            if lateral > 0:
                s = s + lateral * np.sqrt(np.log(conc / edge))
                shape = np.exp(-(np.maximum(s, 0.0) / lateral) ** 2)
            else:
                shape = (s <= 0).astype(float)
        # cell averages in depth: exact for the Gaussian, whatever the cell height
        from scipy.special import erf
        a, b = ((y - y0 - peak) / (np.sqrt(2) * sigma) for y in (mesh.y0, mesh.y1))
        mean = np.sqrt(np.pi / 2) * sigma * (erf(b) - erf(a)) / mesh.h
        added = np.where(semi, conc * mean * shape.ravel()[mesh.col], 0.0)
        field = mesh.add_field(species)
        field += added
        area = self.layout.width_x * self.layout.width_z
        self.log(f"process3d: doping {species} peak {conc:.3g} cm-3: "
                 f"{float((added * mesh.volume()).sum()) * 1e-4 / area:.4g} cm-2 per window area")

    def _openings(self, params, line):
        polys, invert = self._mask_shapes(params, line)
        drawn = mk.coverage(polys, self.stack.xc, self.stack.zc)
        return ~drawn if invert else drawn

    def _mask_shapes(self, params, line):
        """(drawn shapes with the cards' grow / shrink / bias / shift, invert) of a mask= card."""
        name = str(params["mask"]).upper()
        if name not in self.mask_layers:
            raise DeckError(f"mask {name} has no `mask name=` card")
        layer = self.mask_layers[name]
        invert = params.get("invert") is True
        bias = float(params.get("bias", 0.0))
        grow = float(params.get("grow", 0.0)) + layer.grow
        shrink = float(params.get("shrink", 0.0)) + layer.shrink
        # bias moves opening edges outward: grows a clear-field opening, shrinks the drawn
        # shapes of an inverted (dark-field) one
        grow += -bias if invert else bias
        polys = mk.transformed(self.layout.drawn(name), grow=grow, shrink=shrink,
                               shift_x=self._shift(layer, params))
        return polys, invert

    @staticmethod
    def _shift(layer, params):
        """x shift (um, + right) of the mask layer's shapes, as the 2D renderer: shift +
        shift.right - shift.left, from the mask card and the etch card together."""
        def get(key):
            return float(getattr(layer, key.replace(".", "_"), 0.0)) + float(params.get(key, 0.0))
        return get("shift") + get("shift.right") - get("shift.left")

    def do_etch(self, params, words, line):
        stack = self._need_stack(line)
        if len(words) < 2 or "=" in words[1]:
            raise DeckError(f"etch needs a material: {line}")
        if words[1].lower() == "cmp":
            material = None                          # `etch cmp y=...`: plane only
            if "y" not in params:
                raise DeckError(f"etch cmp without a material needs y=: {line}")
        else:
            material = material_name(words[1])
        if params.get("all") is True and "mask" in params:
            raise DeckError(f"etch ... all removes the material everywhere; mask= has no "
                            f"meaning with it: {line}")
        where = self._openings(params, line) if "mask" in params else None
        thick = float(params["thick"]) if "thick" in params else None
        if params.get("undercut") is True:
            # etch sige isotropic thick=0.005 undercut: from every face the ambient touches, sideways too
            if params.get("isotropic") is not True or material is None or thick is None or "mask" in params:
                raise DeckError(f"undercut goes with `etch <material> isotropic thick=`, without mask=: {line}")
            try:
                new, cut = etch_undercut(stack, material, thick)
            except ValueError as exc:
                raise DeckError(f"{exc}: {line}") from None
            if not cut:
                self.log(f"process3d: nothing to etch, no {material} is exposed: {line}")
            self.mesh = self.mesh.remapped(new, fixed=cut)
            self.stack = new
            return
        self._geometry(lambda st: self._etch(st, material, where, thick, params, line))

    def _etch(self, stack, material, where, thick, params, line):
        if params.get("cmp") is True:
            if material:
                top = stack.interfaces()
                ys = [top[k + 1][l.T > 1e-6].min() for k, l in enumerate(stack.layers)
                      if l.material == material and (l.T > 1e-6).any()]
                if not ys:
                    raise DeckError(f"cmp: no {material} to stop on")
                sel = float(params.get("selectivity", 0.0))
                plane = min(ys) + (float(params.get("overpolish", 0.0)) / sel if sel > 0 else 0.0)
            else:
                plane = float(params["y"])
            stack.cmp(plane)
        elif params.get("all") is True:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                stack.etch_all(material)
            for w in caught:
                self.log(f"process3d: {w.message}")
        elif params.get("isotropic") is True:
            if thick is None:
                raise DeckError(f"isotropic etch needs thick=: {line}")
            if any(l.material == GAS for l in stack.layers):
                self.log("process3d: isotropic etch works on the open surface only, not inside the gaps "
                         f"under overhangs (add `undercut` for that): {line}")
            stack.etch_isotropic(material, thick, where)
        elif params.get("dry") is True:
            if thick is None:
                raise DeckError(f"dry etch needs thick=: {line}")
            stack.etch_dry(material, thick, where)
        elif where is not None:
            stack.remove_top_run(material, np.inf, where)
        elif any(k in params for k in ("left", "right", "start", "continue", "done")):
            raise DeckError(f"polygon etches have no 3D meaning; use mask=: {line}")
        else:
            raise DeckError(f"unsupported etch form: {line}")

    # ------------------------------------------------------------ not yet 3D
    def do_implant(self, params, words, line):
        self._need_stack(line)
        ions = ("boron", "bf2", "phosphorus", "arsenic", "antimony")
        named = [w.lower() for w in words[1:] if "=" not in w and w.lower() in IMPURITIES]
        ion = next((w for w in named if w in ions), named[0] if named else "")
        if ion not in ions:
            self._skip(f"implant {ion}", line)
            return
        model = ("dualpearson" if params.get("dualpearson") is True else
                 "gauss" if params.get("gauss") is True else "pearson")
        for key in ("damage", "plus.n", "amorph.thr", "range", "std.dev"):
            if key in params:
                self.log(f"process3d: implant {key}= is not modelled in 3D yet (ignored)")
        do_implant_3d(self.mesh, ion, float(params["dose"]), float(params["energy"]),
                      tilt=float(params.get("angle", 0.0)),
                      rotation=float(params.get("rotation", 0.0)), model=model,
                      mult_rot=int(float(params.get("mult.rot", 1))), log=self.log,
                      dechannel=str(params.get("dechannel", "true")).lower() not in ("false", "f"))

    OXIDIZING = ("dryo2", "weto2", "steam", "o2", "h2o")

    def _oxide_volume(self):
        st = self.stack
        area = np.diff(st.xe)[:, None] * np.diff(st.ze)[None, :]
        return sum(float((l.T * area).sum()) for l in st.layers if l.material == "oxide")

    def do_diffuse(self, params, words, line):
        self._need_stack(line)
        minutes = float(params.get("time", 0.0))
        if minutes <= 0:
            return
        T0 = float(params["temp"]) + 273.0
        T1 = float(params["t.final"]) + 273.0 if "t.final" in params else (
            T0 + float(params["t.rate"]) * minutes if "t.rate" in params else T0)
        duration = minutes * 60.0
        ambient = next((a for a in self.OXIDIZING if params.get(a) is True), None)

        def temp(t):
            return T0 + (T1 - T0) * min(t / duration, 1.0)
        t0 = time.time()
        # SUPREM-IV coats bare silicon / poly with a native oxide at the start of every
        # oxidation that does not continue an oxidation (diffuse.c, NativeOxide), and the
        # growth starts from it
        if ambient and not (params.get("continue") is True and self._prev_oxidizing):
            self._native_oxide()
        self._prev_oxidizing = bool(ambient)
        if ambient:
            before = self._oxide_volume()
            steps = oxidize(self, "weto2" if ambient in ("weto2", "steam", "h2o") else "dryo2",
                            temp, duration, orient=self.orient, log=self.log)
            grown = (self._oxide_volume() - before) / (self.layout.width_x * self.layout.width_z)
            self.log(f"process3d: {ambient} grew {grown * 1e4:.1f} A mean oxide")
        else:
            steps = Diffuser(self.mesh, self.models, log=self.log).anneal(temp, duration)
        self.log(f"process3d: diffuse {minutes:g} min {T0 - 273:g}"
                 + (f"->{T1 - 273:g}" if T1 != T0 else "") + f" C: {steps} steps, {time.time() - t0:.1f} s")

    NATIVE_MIN = 0.002   # um: SUPREM4_NATIVE_MIN_UM default with the geometry core (2D flows)

    def _native_oxide(self):
        t = max(self.models.native_oxide(), self.NATIVE_MIN)

        bare = np.isin(self.stack.top_material(), ("silicon", "poly"))
        if not bare.any():
            return                            # nothing exposed: no remesh

        def op(stack):
            stack.layers.append(Layer("oxide", np.where(bare, t, 0.0)))
            stack._drop_empty()
        self._geometry(op)

    # --------------------------------------------------------------- output
    def do_printf(self, params, words, line):
        """Echo the text (the wafer fab's markers: `printf fab_saved_row N` after a save)."""
        self.log(line.split(None, 1)[1] if len(words) > 1 else "")

    def do_structure(self, params, words, line):
        infile = params.get("infile")
        if isinstance(infile, str):           # restart: the state a `structure outfile` saved
            self.restore(self.out / (Path(infile).stem + ".p3d.npz"))
            return
        stack = self._need_stack(line)
        name = params.get("outfile")
        if not isinstance(name, str):
            return
        path = self.out / (Path(name).stem + ".vtu")
        write_mesh_vtu(path, self.mesh)
        save_state(path.with_suffix(".p3d.npz"), self.mesh,
                   run={"orient": self.orient, "prev_oxidizing": self._prev_oxidizing, "channel": self.channel})
        self.outputs.append(path)
        self.log(f"process3d: wrote {path.name} ({self.mesh.n} cells, layers "
                 + " ".join(l.material for l in stack.layers) + ")")

    def restore(self, path: Path):
        """Continue from a saved state: the same stack, cells and profiles (and layer identities,
        which later remaps use), so a restarted run matches a straight one."""
        if not Path(path).is_file():
            raise DeckError(f"no saved 3D state {Path(path).name} to restart from")
        state = load_state(path)
        self.mesh = mesh_from_state(state)
        self.stack = self.mesh.stack
        run = state["run"]
        self.orient = int(run.get("orient", 100))
        self.channel = run.get("channel")
        self._prev_oxidizing = bool(run.get("prev_oxidizing", False))
        self.log(f"process3d: restarted from {Path(path).name} ({self.mesh.n} cells)")


DONORS = ("phosphorus", "arsenic", "antimony")
ACCEPTORS = ("boron",)


SI_DENSITY = 5.0e22        # atoms per cm^3: mole fractions are kept as germanium / carbon concentrations


VIEW_BINS = np.concatenate([[0.0], 0.004 * 1.5 ** np.arange(40)])   # um below the column top


def view_cells(mesh: ColumnMesh):
    """Dose-conserving merge of the cells of each column into viewing cells: one per layer
    and geometric depth bin (4 nm at the surface, x1.5 per bin)."""
    surf = mesh.y0[mesh.start[:-1]]
    depth = 0.5 * (mesh.y0 + mesh.y1) - surf[mesh.col]
    b = np.searchsorted(VIEW_BINS, depth, side="right")
    # cells are ordered: a viewing cell starts where column, layer or bin changes
    new = np.concatenate([[True], (mesh.col[1:] != mesh.col[:-1]) | (mesh.layer[1:] != mesh.layer[:-1])
                          | (b[1:] != b[:-1])])
    gid = np.cumsum(new) - 1
    first = np.nonzero(new)[0]
    last = np.concatenate([first[1:], [mesh.n]]) - 1
    h = mesh.h
    fields = {}
    for k, v in mesh.fields.items():
        fields[k] = np.bincount(gid, v * h) / np.bincount(gid, h)
    return first, last, fields


def save_state(path, mesh: ColumnMesh, run: dict | None = None):
    """Exact structure for device meshing and restarts: column grid, layer stack (with the
    layer identities remaps use), the per-cell profiles (the .vtu holds only display-merged
    cells), the mesh parameters and the run's state (`run`: orientation, last ambient)."""
    st = mesh.stack
    uids = [sorted(l.uids) for l in st.layers]
    width = max(len(u) for u in uids)
    arrays = {"xe": st.xe, "ze": st.ze, "y_bottom": np.array(st.y_bottom),
              "layer_material": np.array([l.material for l in st.layers]),
              "layer_T": np.stack([l.T for l in st.layers]),
              "layer_uids": np.array([u + [-1] * (width - len(u)) for u in uids], dtype=np.int64),
              "uid_counter": np.array(_UID[0], dtype=np.int64),
              "background": np.array(mesh.background, float).reshape(-1, 2),
              "mesh_params": np.array([mesh.h_if, mesh.ratio, mesh.h_max]),
              "n_unique": np.array(mesh.n_unique),
              "run": np.array(json.dumps(run or {})),
              "col": mesh.col, "y0": mesh.y0, "y1": mesh.y1, "layer": mesh.layer,
              "start": mesh.start}
    for k, v in mesh.fields.items():
        arrays["field_" + k] = v
    np.savez_compressed(path, **arrays)


def load_state(path) -> dict:
    """The arrays save_state wrote; fields as a dict under "fields"."""
    with np.load(path, allow_pickle=False) as z:
        out = {k: z[k] for k in z.files if not k.startswith("field_")}
        out["fields"] = {k[6:]: z[k] for k in z.files if k.startswith("field_")}
    out["layer_material"] = [str(m) for m in out["layer_material"]]
    out["run"] = json.loads(str(out["run"])) if "run" in out else {}
    return out


def mesh_from_state(state: dict) -> ColumnMesh:
    """The ColumnMesh (and its Stack) a save_state file holds, for a restart."""
    if "layer_uids" not in state:
        raise DeckError("this 3D state was saved before restarts were supported; run its cells again")
    stack = Stack.__new__(Stack)
    stack.xe, stack.ze = np.asarray(state["xe"], float), np.asarray(state["ze"], float)
    stack.y_bottom = float(state["y_bottom"])
    stack.layers = [Layer(m, np.array(T, float), frozenset(int(u) for u in uids if u >= 0))
                    for m, T, uids in zip(state["layer_material"], state["layer_T"], state["layer_uids"])]
    _UID[0] = max(_UID[0], int(state["uid_counter"]))   # new layers get fresh identities
    mesh = ColumnMesh.__new__(ColumnMesh)
    mesh.stack = stack
    mesh.background = [(float(a), float(b)) for a, b in state["background"]]
    mesh.h_if, mesh.ratio, mesh.h_max = (float(v) for v in state["mesh_params"])
    mesh._bg = line_spacing(mesh.background)
    for name in ("col", "y0", "y1", "layer", "start"):
        setattr(mesh, name, np.array(state[name]))
    mesh.set_materials()
    mesh.fields = {k: np.array(v, float) for k, v in state["fields"].items()}
    mesh.n_unique = int(state["n_unique"])
    return mesh


def write_mesh_vtu(path, mesh: ColumnMesh):
    st = mesh.stack
    first, last, merged = view_cells(mesh)
    solid = mesh.name[first] != GAS
    first, last, merged = first[solid], last[solid], {k: v[solid] for k, v in merged.items()}
    ix, iz = np.divmod(mesh.col[first], st.shape[1])
    boxes = np.column_stack([st.xe[ix], st.xe[ix + 1], mesh.y0[first], mesh.y1[last],
                             st.ze[iz], st.ze[iz + 1]])
    mat = mesh.mat[first]
    n = len(first)
    fields = {f"{k}[cm-3]": v for k, v in merged.items() if not k.startswith("stress_")}
    fields.update({f"Stress {k[7:]}[GPa]": 1e-9 * v for k, v in merged.items() if k in FIELDS})
    nd = sum((merged[k] for k in DONORS if k in merged), np.zeros(n))
    na = sum((merged[k] for k in ACCEPTORS if k in merged), np.zeros(n))
    semi = np.isin(mat, ("silicon", "poly"))
    fields["Nd[cm-3]"] = np.where(semi, nd, 0.0)
    fields["Na[cm-3]"] = np.where(semi, na, 0.0)
    fields["Net Doping"] = fields["Nd[cm-3]"] - fields["Na[cm-3]"]
    write_hex_vtu(path, boxes, list(mesh.name[first]), point_fields=fields)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("deck")
    ap.add_argument("devices")
    ap.add_argument("device")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    deck = Path(args.deck).read_text()
    layers = maskdeck.parse_layers(deck)
    layout = mk.load_layout3d(args.devices, args.device, {n: l.gds for n, l in layers.items()})
    out = Path(args.out or Path(args.deck).parent / f"out3d_{args.device}")
    t0 = time.time()
    Process3D(deck, layout, out).run()
    print(f"process3d: done in {time.time() - t0:.1f} s -> {out}")


if __name__ == "__main__":
    sys.exit(main())
