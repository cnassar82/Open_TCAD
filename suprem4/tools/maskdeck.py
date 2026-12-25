#!/usr/bin/env python3
"""Render a SUPREM-IV process deck with mask steps for one device layout.

A process deck is written once per technology. Its mask steps refer to named
mask layers; a layout (GDS cell plus a cutline) supplies the geometry for each
device. Rendering replaces the mask directives with plain SUPREM-IV cards, so
the result runs on any SUPREM-IV binary.

Directives (all other lines pass through unchanged):

  mask name=POLY gds=4/0 [edge.spac=0.01] [halo=0.35 halo.spac=0.02]
       [film=T1[,T2...]] [grow=G] [shrink=S] [shift=X] [shift.left=L] [shift.right=R]
      Map a mask name to a GDS layer/datatype. With edge.spac, maskgrid puts
      an X mesh line at each of the layer's edges in the cut (drawn and as
      etched). halo adds lines halo um outside each drawn shape and at its
      center, at spacing halo.spac (for example, the LDD and channel around a
      gate). film adds a line outside each edge at the outer face of each film
      of a stack deposited on the sidewall (thicknesses in um, first film first:
      film=0.0005,0.0019), so thin conformal films keep their thickness on
      process3d's columns. Layers without edge.spac add no mesh lines. Optional grow/shrink
      (um per side) and shift / shift.left / shift.right (um; positive shift
      moves right, negative moves left) transform the drawn shapes before
      meshing and etching — ideal for DOE factors (e.g. grow=@gate_grow=0@).

  maskgrid spac=0.1 [left.spac=S] [right.spac=S]
      Emit the X mesh: tagged lines `left` and `right` at the cut ends, mask
      edge lines, and a coarse line (spacing up to spac) in the middle of each
      gap ten times wider than its end spacings. Put it where the `line x`
      cards would go, before `initialize`. left.spac / right.spac set the
      spacing at the cut ends (default spac), for a cut that starts inside a
      shape, such as the symmetry plane of a mirrored half-cell.

  etch MATERIAL mask=NAME [invert] [grow=G] [shrink=S] [shift=X]
       [shift.left=L] [shift.right=R] [bias=B] [top=Y] [bottom=Y]
      Etch MATERIAL in the openings of mask NAME: where the layer is drawn, or
      where it is not drawn with `invert`. grow/shrink (um per side) and
      shift/shift.left/shift.right (um) transform the drawn mask shapes before
      `invert`. bias (um) moves each opening edge outward after `invert`
      (negative shrinks openings). An opening that reaches a cut end becomes an
      `etch left`/`etch right`, an interior one a polygon from y=top (default
      -5) to y=bottom (default 1), and a full-width opening `etch all`.

  diffuse ... mask=NAME
      Run this anneal only on the devices whose cut crosses the layer NAME (mask=NWELL: the
      PMOS). A furnace heats the whole wafer, so this is not a process step: it is for
      reproducing published simulations that used a different anneal for each device.

A resist block is elided when its mask has no effect on this cut:

  deposit photoresist ...
  etch photoresist mask=NAME [invert]
  implant ... (implant lines and comments only)
  etch photoresist all

With no opening the whole block is dropped; with the cut fully open only the
implants remain. This keeps single-well cuts identical to decks written without
masks and avoids needless remeshing.

Layouts are described in a devices file (JSON):

  {"gds": "rit_advcmos2014.gds",
   "devices": {"nmos": {"cell": "NMOS", "cut": [[0, 0], [9.5, 0]]}, ...}}

`gds` may also be set per device; paths are relative to the devices file. The
deck X coordinate is the distance along the cut plus `origin` (default 0).
Text labels in the GDS name the interval of their layer that contains them
(for example contact names); they are written to the render report.

Usage:
  maskdeck.py render process.in --layout devices.json --device nmos -o nmos.in
  maskdeck.py list devices.json
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from math import hypot, isfinite
from pathlib import Path
import re
import sys

TOLERANCE = 1e-6  # um


# ---------------------------------------------------------------- geometry

def merge_intervals(intervals, tolerance=TOLERANCE):
    merged = []
    for lo, hi in sorted(intervals):
        if hi - lo <= tolerance:
            continue
        if merged and lo <= merged[-1][1] + tolerance:
            merged[-1] = (merged[-1][0], max(hi, merged[-1][1]))
        else:
            merged.append((lo, hi))
    return merged


def invert_intervals(intervals, length, tolerance=TOLERANCE):
    starts = [0.0, *(hi for _, hi in intervals)]
    ends = [*(lo for lo, _ in intervals), length]
    return [(lo, hi) for lo, hi in zip(starts, ends) if hi - lo > tolerance]


def transform_intervals(intervals, length, *, grow=0.0, shrink=0.0, shift=0.0,
                        shift_left=0.0, shift_right=0.0, tolerance=TOLERANCE):
    """Grow/shrink each drawn interval per side and shift it horizontally, clipped to [0, length]."""
    delta = grow - shrink
    dx = shift + shift_right - shift_left
    if abs(delta) <= 1e-15 and abs(dx) <= 1e-15:
        return list(intervals)
    moved = []
    for lo, hi in intervals:
        nlo = max(0.0, lo + dx - delta)
        nhi = min(length, hi + dx + delta)
        if nhi - nlo > tolerance:
            moved.append((nlo, nhi))
    return merge_intervals(moved, tolerance)


def _project(start, end, tolerance):
    x0, y0 = start
    length = hypot(end[0] - x0, end[1] - y0)
    if not isfinite(length) or length <= tolerance:
        raise ValueError("Choose distinct cut endpoints with a finite separation.")
    ux, uy = (end[0] - x0) / length, (end[1] - y0) / length

    def along(x, y):
        dx, dy = x - x0, y - y0
        offset = ux * dy - uy * dx
        return ux * dx + uy * dy, 0.0 if abs(offset) <= tolerance else offset

    return length, along


def section(polygons, start, end, *, tolerance=1e-9):
    """Return the cut length and drawn intervals in microns from the start.

    `polygons` holds point sequences or objects with a `points` attribute."""
    length, along = _project(start, end, tolerance)
    intervals = []
    for polygon in polygons:
        points = getattr(polygon, "points", polygon)
        projected = [along(x, y) for x, y in points]
        crosses = []
        for (x1, y1), (x2, y2) in zip(projected, projected[1:] + projected[:1]):
            if y1 == y2 == 0:
                intervals.append(tuple(sorted((x1, x2))))
            elif (y1 > 0) != (y2 > 0):
                crosses.append(x1 + (x2 - x1) * (-y1) / (y2 - y1))
        crosses.sort()
        intervals.extend(zip(crosses[::2], crosses[1::2]))
    clipped = [(max(0.0, lo), min(length, hi)) for lo, hi in intervals]
    return length, merge_intervals(clipped, tolerance)


@dataclass
class Layout:
    """Mask intervals of one device along its cut (or 1D column at a point), in um."""
    length: float
    layers: dict = field(default_factory=dict)      # name -> [(lo, hi)]
    labels: dict = field(default_factory=dict)      # text -> (layer, (lo, hi))
    origin: float = 0.0
    source: str = ""
    is_1d: bool = False

    def drawn(self, name):
        if name not in self.layers:
            raise ValueError(f"mask {name} is not defined by a `mask name=` card")
        return self.layers[name]


def read_devices(path):
    path = Path(path)
    data = json.loads(path.read_text())
    devices = data.get("devices")
    if not isinstance(devices, dict) or not devices:
        raise ValueError(f"{path}: expected a non-empty \"devices\" object")
    return data, devices


def load_layout(devices_file, device, layer_map):
    """Cut the GDS cell of `device` with every mapped layer."""
    devices_file = Path(devices_file)
    data, _ = read_devices(devices_file)
    return layout_of(devices_file, data, device, layer_map)


def layout_of(devices_file, data, device, layer_map):
    """Cut the GDS cell of `device` of the devices data `data` (as read from, or to be written to,
    `devices_file`: GDS paths are relative to its folder) with every mapped layer."""
    import gdstk

    devices_file = Path(devices_file)
    devices = data.get("devices") or {}
    if device not in devices:
        raise ValueError(f"{devices_file}: no device {device!r} (have {', '.join(devices)})")
    spec = devices[device]
    gds = devices_file.parent / (spec.get("gds") or data.get("gds") or "")
    if not gds.is_file():
        raise ValueError(f"{devices_file}: GDS file not found for {device}: {gds}")
    library = gdstk.read_gds(str(gds), unit=1e-6)
    cells = {cell.name: cell for cell in library.cells}
    name = spec.get("cell") or (library.top_level()[0].name if library.top_level() else None)
    if name not in cells:
        raise ValueError(f"{gds.name}: no cell {name!r}")
    cell = cells[name]
    if "point" in spec and "cut" not in spec:
        try:
            px, py = spec["point"]
            point = (float(px), float(py))
        except (TypeError, ValueError):
            raise ValueError(f"{devices_file}: {device} needs \"point\": [x, y] in um")
        if not (isfinite(point[0]) and isfinite(point[1])):
            raise ValueError(f"{devices_file}: {device} point coordinates must be finite numbers.")
        width = float(spec.get("width", 1.0))
        if not isfinite(width) or width <= TOLERANCE:
            raise ValueError(f"{devices_file}: {device} column width must be positive.")
        layout = Layout(width, origin=float(spec.get("origin", 0.0)),
                        source=f"{gds.name}:{name} point {point}", is_1d=True)
        by_pair, hits_by_mask = {}, {}
        for mask, (layer, datatype) in layer_map.items():
            polygons = cell.get_polygons(layer=layer, datatype=datatype)
            hits = [poly for poly in polygons if poly.contain(point)]
            layout.layers[mask] = [(0.0, width)] if hits else []
            hits_by_mask[mask] = hits
            by_pair[(layer, datatype)] = mask
        for label in cell.get_labels():
            mask = by_pair.get((label.layer, label.texttype))
            if mask is None or not hits_by_mask.get(mask):
                continue
            origin = (float(label.origin[0]), float(label.origin[1]))
            if any(poly.contain(origin) for poly in hits_by_mask[mask]):
                layout.labels[label.text] = (mask, (0.0, width))
        return layout
    try:
        (x0, y0), (x1, y1) = spec["cut"]
    except (KeyError, TypeError, ValueError):
        raise ValueError(f"{devices_file}: {device} needs \"cut\": [[x0, y0], [x1, y1]] or \"point\": [x, y] in um")
    start, end = (float(x0), float(y0)), (float(x1), float(y1))
    layout = Layout(0.0, origin=float(spec.get("origin", 0.0)),
                    source=f"{gds.name}:{name} cut {start}->{end}")
    by_pair = {}
    for mask, (layer, datatype) in layer_map.items():
        polygons = cell.get_polygons(layer=layer, datatype=datatype)
        layout.length, layout.layers[mask] = section(polygons, start, end)
        by_pair[(layer, datatype)] = mask
    if not layer_map:
        layout.length = hypot(end[0] - start[0], end[1] - start[1])
    _, along = _project(start, end, 1e-9)
    for label in cell.get_labels():
        mask = by_pair.get((label.layer, label.texttype))
        if mask is None:
            continue
        x, _ = along(*label.origin)
        hit = next(((lo, hi) for lo, hi in layout.layers[mask] if lo - TOLERANCE <= x <= hi + TOLERANCE),
                   None)
        if hit:
            layout.labels[label.text] = (mask, hit)
    return layout


# ---------------------------------------------------------------- deck cards

COMMENT = re.compile(r"^\s*(#|$)")
NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"


def tokens(line):
    """Split a card into (command, {key: value or True}) ignoring comments."""
    words = line.split("#", 1)[0].split()
    if not words:
        return "", {}
    params = {}
    for word in words[1:]:
        key, sep, value = word.partition("=")
        params[key.lower()] = value if sep else True
    return words[0].lower(), params


def is_mask_card(command, params):
    return command in ("mask", "maskgrid") or (is_diffuse(command) or command == "etch") and "mask" in params


def is_diffuse(command):
    return command.startswith("diff")


def fmt(value):
    text = format(round(value, 9), ".10g")
    return "0" if text in ("-0", "0") else text


def number(params, key, default=None, line=""):
    value = params.get(key, default)
    if value is None:
        raise ValueError(f"missing {key}= in: {line.strip()}")
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{key}= needs a number in: {line.strip()}")


@dataclass
class MaskLayer:
    name: str
    gds: tuple
    edge_spacing: float | None
    halo: float | None = None
    halo_spacing: float | None = None
    grow: float = 0.0
    shrink: float = 0.0
    shift: float = 0.0
    shift_left: float = 0.0
    shift_right: float = 0.0
    films: tuple = ()          # sidewall film thicknesses (um), first film first

    def film_lines(self):
        """[(distance outside the edge, spacing)] of the outer face of each sidewall film."""
        out, total = [], 0.0
        for k, t in enumerate(self.films):
            total += t
            after = self.films[k + 1] if k + 1 < len(self.films) else t
            out.append((total, min(t, after)))
        return out


def parse_layers(deck):
    layers = {}
    for line in deck.splitlines():
        command, params = tokens(line)
        if command != "mask":
            continue
        name = params.get("name")
        pair = params.get("gds")
        if not isinstance(name, str) or not isinstance(pair, str) or not re.fullmatch(r"\d+/\d+", pair):
            raise ValueError(f"use `mask name=NAME gds=LAYER/DATATYPE`: {line.strip()}")
        allowed = {"name", "gds", "edge.spac", "halo", "halo.spac", "film",
                   "grow", "shrink", "shift", "shift.left", "shift.right"}
        unknown = sorted(set(params) - allowed)
        if unknown:
            raise ValueError(f"mask does not take {', '.join(unknown)}: {line.strip()}")
        spacing = number(params, "edge.spac", None, line) if "edge.spac" in params else None
        halo = number(params, "halo", None, line) if "halo" in params else None
        halo_spacing = number(params, "halo.spac", None, line) if halo is not None else None
        if halo is not None and spacing is None:
            raise ValueError(f"halo= needs edge.spac= too: {line.strip()}")
        films = ()
        if "film" in params:
            if spacing is None:
                raise ValueError(f"film= needs edge.spac= too: {line.strip()}")
            try:
                films = tuple(float(t) for t in str(params["film"]).split(","))
            except ValueError:
                films = ()
            if not films or min(films) <= 0:
                raise ValueError(f"film= needs positive thicknesses in um (film=0.0005,0.0019): {line.strip()}")
        grow = number(params, "grow", 0.0, line)
        shrink = number(params, "shrink", 0.0, line)
        shift = number(params, "shift", 0.0, line)
        shift_left = number(params, "shift.left", 0.0, line)
        shift_right = number(params, "shift.right", 0.0, line)
        layer, datatype = (int(v) for v in pair.split("/"))
        layers[name.upper()] = MaskLayer(
            name.upper(), (layer, datatype), spacing, halo, halo_spacing,
            grow=grow, shrink=shrink, shift=shift, shift_left=shift_left, shift_right=shift_right, films=films,
        )
    return layers


def openings(layout, params, line):
    name = str(params["mask"]).upper()
    drawn = transform_intervals(
        layout.drawn(name),
        layout.length,
        grow=number(params, "grow", 0.0, line),
        shrink=number(params, "shrink", 0.0, line),
        shift=number(params, "shift", 0.0, line),
        shift_left=number(params, "shift.left", 0.0, line),
        shift_right=number(params, "shift.right", 0.0, line),
    )
    clear = invert_intervals(drawn, layout.length) if params.get("invert") is True else list(drawn)
    bias = number(params, "bias", 0.0, line)
    biased = [(max(0.0, lo - bias), min(layout.length, hi + bias)) for lo, hi in clear]
    return name, merge_intervals([(lo, hi) for lo, hi in biased if hi - lo > TOLERANCE])


def etch_cards(layout, line):
    command, params = tokens(line)
    words = line.split("#", 1)[0].split()
    material = words[1] if len(words) > 1 and "=" not in words[1] else None
    if not material:
        raise ValueError(f"etch with mask= needs a material: {line.strip()}")
    allowed = {material.lower(), "mask", "invert", "bias", "top", "bottom",
               "grow", "shrink", "shift", "shift.left", "shift.right"}
    unknown = sorted(set(params) - allowed)
    if unknown:
        raise ValueError(f"etch mask= does not take {', '.join(unknown)}: {line.strip()}")
    name, opened = openings(layout, params, line)
    top, bottom = number(params, "top", -5.0, line), number(params, "bottom", 1.0, line)
    o, length = layout.origin, layout.length
    cards = [f"# mask {name}{' invert' if params.get('invert') is True else ''}: "
             + (", ".join(f"{fmt(o + lo)}-{fmt(o + hi)}" for lo, hi in opened) or "no opening")]
    for lo, hi in opened:
        at_left, at_right = lo <= TOLERANCE, hi >= length - TOLERANCE
        if at_left and at_right:
            cards.append(f"etch {material} all")
        elif at_left:
            cards.append(f"etch {material} left p1.x={fmt(o + hi)}")
        elif at_right:
            cards.append(f"etch {material} right p1.x={fmt(o + lo)}")
        else:
            cards += [f"etch {material} start x={fmt(o + lo)} y={fmt(top)}",
                      f"etch continue x={fmt(o + lo)} y={fmt(bottom)}",
                      f"etch continue x={fmt(o + hi)} y={fmt(bottom)}",
                      f"etch done x={fmt(o + hi)} y={fmt(top)}"]
    return name, opened, cards


def diffuse_card(layout, line, following=""):
    """`diffuse ... mask=NAME`: the card without mask= where the cut crosses NAME, else a comment."""
    if line.rstrip().endswith("\\") or following.lstrip().startswith("+"):
        raise ValueError(f"write diffuse with mask= on one line: {line.strip()}")
    name = str(tokens(line)[1]["mask"]).upper()
    if not layout.drawn(name):
        return f"# mask {name}: not in this cut; anneal omitted"
    return re.sub(r"\s+mask\s*=\s*\S+", "", line, count=1, flags=re.I)


def grid_cards(layout, layers, used, line):
    command, params = tokens(line)
    base = number(params, "spac", None, line)
    if layout.is_1d:
        o = layout.origin
        spac = min(0.5, layout.length / 2)
        return [f"# maskgrid: 1D column, width {fmt(layout.length)} um ({layout.source})",
                f"line x loc={fmt(o)} spac={fmt(spac)} tag=left",
                f"line x loc={fmt(o + layout.length)} spac={fmt(spac)} tag=right"]
    # spacing at the cell edges (default spac=): a cut that starts or ends inside a shape, such as
    # the symmetry plane of a mirrored half-cell, needs that shape's fine spacing there
    left = number(params, "left.spac", base, line)
    right = number(params, "right.spac", base, line)
    edges = {}

    def put(x, spacing):
        if TOLERANCE < x < layout.length - TOLERANCE:
            edges[x] = min(spacing, edges.get(x, spacing))

    for name, layer in layers.items():
        if layer.edge_spacing is None:
            continue
        for lo, hi in used.get(name, ()):
            put(lo, layer.edge_spacing)
            put(hi, layer.edge_spacing)
            for off, h in layer.film_lines():
                put(lo - off, h)
                put(hi + off, h)
        if layer.halo is not None:
            for lo, hi in layout.layers[name]:
                for x in (lo - layer.halo, (lo + hi) / 2, hi + layer.halo):
                    put(x, layer.halo_spacing)
    # Merge edges closer than half their spacing; SUPREM needs distinct lines.
    merged = []
    for x in sorted(edges):
        if merged and x - merged[-1][0] < 0.5 * min(edges[x], merged[-1][1]):
            merged[-1] = (merged[-1][0], min(edges[x], merged[-1][1]))
        else:
            merged.append((x, edges[x]))
    # Coarse anchors in wide gaps so the spacing grows between distant edges.
    points = [(0.0, left), *merged, (layout.length, right)]
    graded = [points[0]]
    for (x1, s1), (x2, s2) in zip(points, points[1:]):
        coarse = min(base, (x2 - x1) / 10)
        if x2 - x1 >= 5 * base and coarse >= 2 * max(s1, s2):
            graded.append(((x1 + x2) / 2, coarse))
        graded.append((x2, s2))
    o = layout.origin
    cards = [f"# maskgrid: {len(merged)} mask edge lines, cut {fmt(layout.length)} um ({layout.source})",
             f"line x loc={fmt(o)} spac={fmt(left)} tag=left"]
    cards += [f"line x loc={fmt(o + x)} spac={fmt(s)}" for x, s in graded[1:-1]]
    cards.append(f"line x loc={fmt(o + layout.length)} spac={fmt(right)} tag=right")
    return cards


def elide_blocks(lines, layout):
    """Drop resist blocks whose mask is fully closed; strip fully open ones."""
    out, i, notes = [], 0, []
    while i < len(lines):
        command, params = tokens(lines[i])
        if command.startswith("depo") and "photoresist" in params:
            j = i + 1
            while j < len(lines) and COMMENT.match(lines[j]):
                j += 1
            ecmd, eparams = tokens(lines[j]) if j < len(lines) else ("", {})
            if ecmd == "etch" and "photoresist" in eparams and "mask" in eparams:
                k, body = j + 1, []
                while k < len(lines):
                    kcmd, kparams = tokens(lines[k])
                    if kcmd == "etch" and "photoresist" in kparams and "all" in kparams:
                        break
                    if kcmd and not kcmd.startswith("impl"):
                        k = None
                        break
                    body.append(lines[k])
                    k += 1
                if k is not None and k < len(lines):
                    name, opened, _ = etch_cards(layout, lines[j])
                    if not opened:
                        out.append(f"# mask {name}: closed over this cut; resist step and implant omitted")
                        notes.append((name, "closed"))
                        i = k + 1
                        continue
                    if opened == [(0.0, layout.length)] or (
                            len(opened) == 1 and opened[0][0] <= TOLERANCE
                            and opened[0][1] >= layout.length - TOLERANCE):
                        out.append(f"# mask {name}: open over this cut; resist step omitted")
                        out.extend(body)
                        notes.append((name, "open"))
                        i = k + 1
                        continue
        out.append(lines[i])
        i += 1
    return out, notes


def render(deck, layout, *, elide=True):
    """Return (rendered deck, report) for one layout."""
    layers = parse_layers(deck)
    eff_layers = {}
    for name, ivs in layout.layers.items():
        eff_layers[name] = list(ivs)
    for name, ml in layers.items():
        base = eff_layers.get(name, [])
        eff_layers[name] = transform_intervals(
            base,
            layout.length,
            grow=ml.grow,
            shrink=ml.shrink,
            shift=ml.shift,
            shift_left=ml.shift_left,
            shift_right=ml.shift_right,
        )
    layout = Layout(
        length=layout.length,
        layers=eff_layers,
        labels=dict(layout.labels),
        origin=layout.origin,
        source=layout.source,
    )
    lines = deck.splitlines()
    notes = []
    if elide:
        lines, notes = elide_blocks(lines, layout)
    # Openings of every etch, for the mesh (first pass) and the report.
    used = {}
    for line in lines:
        command, params = tokens(line)
        if command == "etch" and "mask" in params:
            name, opened, _ = etch_cards(layout, line)
            used.setdefault(name, []).extend(opened)
    for name in layers:  # drawn edges too, so implant windows land on lines
        used.setdefault(name, []).extend(layout.layers[name])
    out, grids = [], 0
    for index, line in enumerate(lines):
        command, params = tokens(line)
        if command == "mask":
            continue
        if command == "maskgrid":
            grids += 1
            out.extend(grid_cards(layout, layers, used, line))
        elif command == "etch" and "mask" in params:
            out.extend(etch_cards(layout, line)[2])
        elif is_diffuse(command) and "mask" in params:
            out.append(diffuse_card(layout, line, lines[index + 1] if index + 1 < len(lines) else ""))
        else:
            out.append(line)
    if grids > 1:
        raise ValueError("use one maskgrid card")
    o = layout.origin
    report = {
        "source": layout.source, "origin_um": o, "length_um": layout.length,
        "layers": {name: [[o + lo, o + hi] for lo, hi in layout.layers[name]] for name in sorted(layers)},
        "labels": {text: {"layer": layer, "x_um": [o + lo, o + hi]}
                   for text, (layer, (lo, hi)) in sorted(layout.labels.items())},
        "elided": [{"mask": name, "state": state} for name, state in notes],
    }
    return "\n".join(out) + "\n", report


def render_file(deck_path, devices_file, device, output, *, elide=True):
    deck = Path(deck_path).read_text()
    layers = parse_layers(deck)
    layout = load_layout(devices_file, device, {n: l.gds for n, l in layers.items()})
    text, report = render(deck, layout, elide=elide)
    report["device"] = device
    output = Path(output)
    output.write_text(text)
    output.with_suffix(".masks.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def uses_masks(deck):
    return any(is_mask_card(*tokens(line)) for line in deck.splitlines())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    r = sub.add_parser("render", help="render a process deck for one device")
    r.add_argument("deck", type=Path)
    r.add_argument("--layout", type=Path, required=True, help="devices file (JSON)")
    r.add_argument("--device", required=True)
    r.add_argument("-o", "--output", type=Path, required=True)
    r.add_argument("--no-elide", action="store_true", help="keep resist blocks that have no effect")
    ls = sub.add_parser("list", help="list the devices of a devices file")
    ls.add_argument("layout", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "list":
            for name, spec in read_devices(args.layout)[1].items():
                print(f"{name}\t{spec.get('cell', '')}\t{spec.get('cut')}")
            return 0
        report = render_file(args.deck, args.layout, args.device, args.output, elide=not args.no_elide)
    except (ValueError, OSError) as error:
        print(f"maskdeck: {error}", file=sys.stderr)
        return 2
    print(f"{args.output}: {args.device}, cut {report['length_um']:g} um, "
          f"{len(report['layers'])} masks, {len(report['elided'])} resist blocks elided")
    return 0


if __name__ == "__main__":
    sys.exit(main())
