"""Device layouts of a mask deck without a user interface: check and store devices, preview cuts.

A devices file (layout/devices.json) names a GDS file and, per device, a GDS cell and a straight cut
through it (`maskdeck`). The Tk Devices dialog (device_layouts) and the Wafer Fab page (fabapi) both
edit it through these functions, so they accept and write the same devices.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re

from runner import DEVICES_FILE, NUMBER, find_devices_file, maskdeck

DEVICE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")
SPEC_KEYS = {"cell", "cut", "origin", "description"}


def device_entry(values: dict, old: dict | None = None) -> tuple[str, dict]:
    """(name, entry) from form values {name, cell, x0, y0, x1, y1, origin, description} (text);
    keys of the old entry that the form does not edit are kept. ValueError says what is wrong."""
    values = {key: str(values.get(key, "")).strip() for key in
              ("name", "cell", "x0", "y0", "x1", "y1", "origin", "description")}
    if not DEVICE_NAME.fullmatch(values["name"]):
        raise ValueError("Use a device name of letters, digits, '_', '.' or '-'.")
    values["origin"] = values["origin"] or "0"
    numbers = ("x0", "y0", "x1", "y1", "origin")
    if any(not re.fullmatch(NUMBER, values[key]) for key in numbers):
        raise ValueError("Enter numbers for the cut coordinates and origin.")
    x0, y0, x1, y1, origin = (float(values[key]) for key in numbers)
    if (x0, y0) == (x1, y1):
        raise ValueError("The cut needs distinct start and end points.")
    entry = {key: value for key, value in (old or {}).items() if key not in SPEC_KEYS}
    entry.update(cell=values["cell"], cut=[[x0, y0], [x1, y1]])
    if origin:
        entry["origin"] = origin
    if values["description"]:
        entry["description"] = values["description"]
    return values["name"], entry


def set_device(data: dict, old_name: str | None, name: str, entry: dict) -> dict:
    """The devices data with a device added (old_name None) or replaced and maybe renamed, in place
    of the old one. A name that another device has is refused."""
    devices = data.get("devices") or {}
    if name != old_name and name in devices:
        raise ValueError(f"A device named {name} already exists.")
    if old_name is not None and old_name not in devices:
        raise ValueError(f"No device {old_name}.")
    out = {(name if key == old_name else key): (entry if key == old_name else item) for key, item in devices.items()}
    if old_name is None:
        out[name] = entry
    return {**data, "devices": out}


def form_values(name: str | None, spec: dict | None) -> dict:
    spec = spec or {}
    cut = spec.get("cut") or [[0, 0], [1, 0]]
    return {"name": name or "", "cell": spec.get("cell", ""), "x0": cut[0][0], "y0": cut[0][1],
            "x1": cut[1][0], "y1": cut[1][1], "origin": spec.get("origin", 0), "description": spec.get("description", "")}


def check_devices(data: dict) -> dict:
    """Devices data to save: every device checked as the form checks it (and kept as written)."""
    if not isinstance(data, dict) or not isinstance(data.get("devices"), dict):
        raise ValueError("The devices data needs a \"devices\" object.")
    out = {}
    for name, spec in data["devices"].items():
        if not isinstance(spec, dict):
            raise ValueError(f"Device {name} is not an object.")
        if "cut" in spec or "window" not in spec:        # a 3D window (process3d) is kept as it is
            device_entry(form_values(name, spec), spec)  # checked as the form checks it; kept as written
        out[name] = spec
    return {**data, "devices": out}


def save(path: Path, data: dict) -> None:
    path = Path(path)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def new_file(deck: Path, gds: Path) -> Path:
    """Start layout/devices.json beside a deck for a GDS file (named relative to it)."""
    deck, gds = Path(deck), Path(gds).expanduser().absolute()
    if find_devices_file(deck) is not None:
        raise ValueError("This deck already has a devices file.")
    if not gds.is_file():
        raise ValueError(f"GDS file not found: {gds}")
    path = deck.parent / "layout" / DEVICES_FILE
    path.parent.mkdir(exist_ok=True)
    save(path, {"gds": os.path.relpath(gds, path.parent), "devices": {}})
    return path


def gds_path(devices_file: Path, data: dict, spec: dict | None = None) -> Path | None:
    name = (spec or {}).get("gds") or data.get("gds")
    return (Path(devices_file).parent / name) if name else None


_LIBRARIES: dict = {}


def library(gds: Path):
    """The GDS library (read once per file version)."""
    import gdstk

    stamp = (str(gds), gds.stat().st_mtime_ns, gds.stat().st_size)
    if stamp not in _LIBRARIES:
        _LIBRARIES.clear()
        _LIBRARIES[stamp] = gdstk.read_gds(str(gds), unit=1e-6)
    return _LIBRARIES[stamp]


def cells(gds: Path | None) -> list[str]:
    if gds is None or not gds.is_file():
        return []
    return sorted(cell.name for cell in library(gds).cells)


def preview_lines(devices_file: Path, data: dict, names: list[str], layers: dict) -> list[str]:
    """The mask openings along the cut of each named device (at most four), as the deck's mask
    cards map mask names to GDS layers."""
    lines = []
    if not layers:
        lines.append("The deck has no `mask name=... gds=...` cards.")
    layer_map = {n: layer.gds for n, layer in layers.items()}
    for name in names[:4]:
        try:
            cut = maskdeck.layout_of(devices_file, data, name, layer_map)
        except ImportError:
            lines.append("Install gdstk to read GDS layouts (see workbench/README.md).")
            break
        except (OSError, ValueError) as error:
            lines.append(f"{name}: {error}")
            continue
        o = cut.origin
        lines.append(f"{name}: cut {cut.length:g} µm, deck X {o:g} to {o + cut.length:g}")
        for layer, intervals in cut.layers.items():
            spans = ", ".join(f"{o + lo:g}–{o + hi:g}" for lo, hi in intervals) or "—"
            lines.append(f"  {layer:<9} {spans}")
        for text, (layer, (lo, hi)) in sorted(cut.labels.items()):
            lines.append(f"  label {text!r} on {layer} at {o + lo:g}–{o + hi:g}")
        lines.append("")
    return lines


def picture(gds: Path, cell_name: str, layers: dict, *, limit: int = 6000) -> dict:
    """The polygons of a cell on the deck's mask layers, for drawing it and choosing a cut:
    {bbox: [x0, y0, x1, y1], layers: [{mask, polygons: [[[x, y], ...], ...]}], truncated}."""
    lib = library(gds)
    found = {cell.name: cell for cell in lib.cells}
    if cell_name not in found:
        raise ValueError(f"{gds.name}: no cell {cell_name!r}")
    cell = found[cell_name]
    out, count, truncated = [], 0, False
    xs, ys = [], []
    for mask, layer in layers.items():
        polygons = []
        for poly in cell.get_polygons(layer=layer.gds[0], datatype=layer.gds[1]):
            if count >= limit:
                truncated = True
                break
            points = [[round(float(x), 6), round(float(y), 6)] for x, y in poly.points]
            polygons.append(points)
            count += 1
            xs += [p[0] for p in points]
            ys += [p[1] for p in points]
        out.append({"mask": mask, "polygons": polygons})
    if not xs:
        box = cell.bounding_box()
        if box is None:
            raise ValueError(f"Cell {cell_name} is empty.")
        (bx0, by0), (bx1, by1) = box
    else:
        bx0, by0, bx1, by1 = min(xs), min(ys), max(xs), max(ys)
    return {"bbox": [float(bx0), float(by0), float(bx1), float(by1)], "layers": out, "truncated": truncated}
