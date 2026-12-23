"""Device layouts of a mask deck without a user interface: check and store devices, preview cuts.

A devices file (layout/devices.json) names a GDS file and, per device, a GDS cell and a straight cut
through it (`maskdeck`). The Wafer Fab page (fabapi) edits it through these functions.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re

from runner import DEVICES_FILE, NUMBER, find_devices_file, maskdeck

DEVICE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")
SPEC_KEYS = {"cell", "point", "cut", "window", "join", "origin", "description"}
KINDS = {"point": "a 1D point", "cut": "a 2D cut", "join": "2.5D (extruded 2D)", "window": "a 3D window"}


def is_point(spec) -> bool:
    """A 1D device (vertical column at a point of its cell): "point", instead of a 2D "cut"."""
    return isinstance(spec, dict) and "point" in spec and "cut" not in spec and "window" not in spec and "join" not in spec


def is_window(spec) -> bool:
    """A 3D device (process3d): a rectangle of its cell, "window", instead of a 2D "cut"."""
    return isinstance(spec, dict) and "cut" not in spec and "window" in spec


def _apply_meta(entry: dict, raw: dict) -> None:
    """Apply optional device type, gate_length_um, and width_um from form values."""
    dev_type = str(raw.get("type") or "").strip().lower()
    if dev_type:
        entry["type"] = dev_type
    elif "type" in raw:
        entry.pop("type", None)
    for key, label in (("gate_length_um", "Gate length (µm)"), ("width_um", "Width (µm)")):
        if key not in raw:
            continue
        text = str(raw.get(key) or "").strip()
        if not text:
            entry.pop(key, None)
            continue
        if not re.fullmatch(NUMBER, text) or float(text) <= 0:
            raise ValueError(f"{label} must be a positive number.")
        entry[key] = float(text)


def device_entry(values: dict, old: dict | None = None) -> tuple[str, dict]:
    """(name, entry) from form values {name, kind, cell, x0, y0, x1, y1, origin, description} (text).
    kind "point": a 1D vertical column at (x0, y0); kind "cut" (default): a 2D device along the line
    (x0, y0)-(x1, y1); kind "join": 2.5D extruded/joined cuts; kind "window": a 3D device on the
    rectangle with those corners (process3d). Keys of the old entry that the form does not edit are
    kept. ValueError says what is wrong."""
    kind = str(values.get("kind") or "cut").strip()
    if kind == "join":
        return join_entry(values, old)
    raw_values = values
    values = {key: str(values.get(key, "")).strip() for key in
              ("name", "cell", "x0", "y0", "x1", "y1", "origin", "description")}
    if not DEVICE_NAME.fullmatch(values["name"]):
        raise ValueError("Use a device name of letters, digits, '_', '.' or '-'.")
    if kind not in KINDS:
        raise ValueError("A device is a 1D point, a 2D cut, 2.5D (extruded 2D) or a 3D window.")
    values["origin"] = values["origin"] or "0"
    if kind == "point":
        if any(not re.fullmatch(NUMBER, values[key]) for key in ("x0", "y0")):
            raise ValueError("Enter numbers for the 1D point coordinates (X, Y).")
        x0, y0 = float(values["x0"]), float(values["y0"])
        entry = {key: value for key, value in (old or {}).items() if key not in SPEC_KEYS}
        entry.update(cell=values["cell"], point=[x0, y0])
        if values["description"]:
            entry["description"] = values["description"]
        _apply_meta(entry, raw_values)
        return values["name"], entry
    numbers = ("x0", "y0", "x1", "y1", "origin")
    if any(not re.fullmatch(NUMBER, values[key]) for key in numbers):
        raise ValueError("Enter numbers for the " + ("window corners." if kind == "window" else "cut coordinates and origin."))
    x0, y0, x1, y1, origin = (float(values[key]) for key in numbers)
    entry = {key: value for key, value in (old or {}).items() if key not in SPEC_KEYS}
    if kind == "window":
        if x0 == x1 or y0 == y1:
            raise ValueError("The window needs a width and a height: drag a rectangle on the cell.")
        entry.update(cell=values["cell"], window=[[min(x0, x1), min(y0, y1)], [max(x0, x1), max(y0, y1)]])
    else:
        if (x0, y0) == (x1, y1):
            raise ValueError("The cut needs distinct start and end points.")
        entry.update(cell=values["cell"], cut=[[x0, y0], [x1, y1]])
        if origin:
            entry["origin"] = origin
    if values["description"]:
        entry["description"] = values["description"]
    _apply_meta(entry, raw_values)
    return values["name"], entry


def join_entry(values: dict, old: dict | None = None) -> tuple[str, dict]:
    """(name, entry) of a 2.5D device (fab_25d) from form values {name, cell, base, cuts, description}:
    cuts is a list of width-cut device names (empty for uniform extrusion of the base cut into 3D).
    The cuts themselves are checked against the other devices by check_join."""
    name = str(values.get("name", "")).strip()
    if not DEVICE_NAME.fullmatch(name):
        raise ValueError("Use a device name of letters, digits, '_', '.' or '-'.")
    base = str(values.get("base") or "").strip()
    cuts = values.get("cuts") or []
    if isinstance(cuts, str):
        cuts = [c.strip() for c in cuts.split(",")]
    cuts = [str(c).strip() for c in cuts if str(c).strip()]
    if not base:
        raise ValueError("Pick the base cut: the 2D cut along the channel (source, gate, drain).")
    entry = {key: value for key, value in (old or {}).items() if key not in SPEC_KEYS}
    entry.update(cell=str(values.get("cell") or "").strip(), join={"base": base, "cuts": cuts})
    description = str(values.get("description") or "").strip()
    if description:
        entry["description"] = description
    _apply_meta(entry, values)
    return name, entry


def check_join(data: dict, name: str) -> None:
    import fab_25d
    devices = data.get("devices") or {}
    fab_25d.check_join(devices, name, devices[name])
    fab_25d.check_extrude(devices[name].get("extrude") or {}, name)


def _set_option(card: str, name: str, value: str | None) -> str:
    """A card with its option NAME=... replaced, added (after the options before the comment) or removed (None)."""
    code, mark, comment = card.partition("#")
    found = re.search(rf"(?i)(?<!\S){re.escape(name)}\s*=\s*(?:\"[^\"]*\"|'[^']*'|\S+)", code)
    if found:
        if value is None:
            return code[:found.start()].rstrip() + (" " + code[found.end():].lstrip() if code[found.end():].strip() else
                                                    code[found.end():]) + mark + comment
        return code[:found.start()] + f"{name}={value}" + code[found.end():] + mark + comment
    if value is None:
        return card
    end = len(code.rstrip())
    return code[:end] + f" {name}={value}" + code[end:] + mark + comment


def rewrite_mask_layers(deck_text: str, rows: list[dict]) -> tuple[str, dict[str, str]]:
    """The deck with its `mask name=... gds=... [edge.spac=...]` cards edited to match the rows
    {name, gds, edge_spac[, was: the name before the edit]}, and {name: 'layer/dt'}.

    Only what a row changes is changed: a card keeps its place, its comment and the options the rows do not
    hold (halo, film, grow, ...). A card without a row is removed, a new row is added after the last card.
    """
    seen: set[str] = set()
    wanted: list[tuple[str, str, str, str]] = []
    layer_map: dict[str, str] = {}
    for row in rows:
        name = str(row.get("name") or "").strip()
        gds = str(row.get("gds") or "").strip()
        es = str(row.get("edge_spac") or "").strip()
        if not name and not gds and not es:
            continue
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", name):
            raise ValueError(f"Invalid mask name {name!r} (use letters, digits, '_', '.', '-').")
        if name.casefold() in seen:
            raise ValueError(f"Mask name {name!r} is defined twice.")
        if not re.fullmatch(r"\d+/\d+", gds):
            raise ValueError(f"Mask {name}: GDS layer must be layer/datatype (for example 4/0), not {gds!r}.")
        if es and (not re.fullmatch(NUMBER, es) or float(es) <= 0):
            raise ValueError(f"Mask {name}: edge.spac must be a positive number (µm).")
        seen.add(name.casefold())
        wanted.append((str(row.get("was") or name).strip().casefold(), name, gds, es))
        layer_map[name] = gds

    lines = deck_text.splitlines(keepends=True)
    cards = {}                                 # name -> (line index, its options)
    for index, line in enumerate(lines):
        command, params = maskdeck.tokens(line)
        if command == "mask":
            cards[str(params.get("name", "")).casefold()] = (index, params)
    edited, removed, added = {}, {index for index, _ in cards.values()}, []
    for was, name, gds, es in wanted:
        if was not in cards:
            added.append(f"mask name={name} gds={gds}" + (f" edge.spac={es}" if es else ""))
            continue
        index, params = cards.pop(was)
        removed.discard(index)
        line = lines[index]
        if name.casefold() != was:
            line = _set_option(line, "name", name)
        if [int(v) for v in gds.split("/")] != [int(v) for v in re.findall(r"\d+", str(params.get("gds", "")))]:
            line = _set_option(line, "gds", gds)
        old = params.get("edge.spac")
        if bool(es) != (old is not None) or (es and float(es) != float(f"{float(old):g}") and float(es) != float(old)):
            for option in ("halo", "film"):    # both need edge.spac: say so rather than write a deck that does not run
                if not es and option in params:
                    raise ValueError(f"Mask {name} has {option}={params[option]}, which needs edge.spac.")
            line = _set_option(line, "edge.spac", es or None)
        edited[index] = line
    newline = "\r\n" if deck_text.count("\r\n") else "\n"
    out, where = [], None
    for index, line in enumerate(lines):
        if index in removed:
            continue
        out.append(edited.get(index, line))
        if index in edited:
            where = len(out)
    if added:
        if where is None:
            anchor = re.compile(r"^\s*(maskgrid|line|region|initialize)\b", re.I)
            where = min(removed) if removed else next((i for i, l in enumerate(out) if anchor.match(l)), 0)
        if where and not out[where - 1].endswith("\n"):
            out[where - 1] += newline
        out[where:where] = [card + newline for card in added]
    return "".join(out), layer_map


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
    if old_name is not None and name != old_name:      # a renamed cut keeps its place in the 2.5D devices
        for key, item in out.items():
            join = item.get("join") if isinstance(item, dict) else None
            if isinstance(join, dict) and old_name in [join.get("base"), *(join.get("cuts") or [])]:
                out[key] = {**item, "join": {"base": name if join.get("base") == old_name else join.get("base"),
                                             "cuts": [name if c == old_name else c for c in join.get("cuts") or []]}}
    new = {**data, "devices": out}
    if isinstance(entry, dict) and "join" in entry:
        check_join(new, name)
    return new


def form_values(name: str | None, spec: dict | None) -> dict:
    spec = spec or {}
    if isinstance(spec.get("join"), dict) and "cut" not in spec and "window" not in spec:
        return {"name": name or "", "kind": "join", "cell": spec.get("cell", ""), "base": spec["join"].get("base", ""),
                "cuts": list(spec["join"].get("cuts") or []), "description": spec.get("description", ""),
                "x0": 0, "y0": 0, "x1": 1, "y1": 0, "origin": 0}
    if is_point(spec):
        pt = spec.get("point") or [0, 0]
        return {"name": name or "", "kind": "point", "cell": spec.get("cell", ""),
                "x0": pt[0], "y0": pt[1], "x1": pt[0], "y1": pt[1], "origin": spec.get("origin", 0),
                "description": spec.get("description", "")}
    window = is_window(spec)
    cut = spec.get("window") if window else spec.get("cut") or [[0, 0], [1, 0]]
    return {"name": name or "", "kind": "window" if window else "cut", "cell": spec.get("cell", ""),
            "x0": cut[0][0], "y0": cut[0][1],
            "x1": cut[1][0], "y1": cut[1][1], "origin": spec.get("origin", 0), "description": spec.get("description", "")}


def check_devices(data: dict) -> dict:
    """Devices data to save: every device checked as the form checks it (and kept as written)."""
    if not isinstance(data, dict) or not isinstance(data.get("devices"), dict):
        raise ValueError("The devices data needs a \"devices\" object.")
    out = {}
    for name, spec in data["devices"].items():
        if not isinstance(spec, dict):
            raise ValueError(f"Device {name} is not an object.")
        device_entry(form_values(name, spec), spec)      # checked as the form checks it; kept as written
        out[name] = spec
    data = {**data, "devices": out}
    for name, spec in out.items():
        if "join" in spec and "cut" not in spec and "window" not in spec:
            check_join(data, name)
    return data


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
        spec = (data.get("devices") or {}).get(name)
        if is_window(spec):
            lines += window_lines(devices_file, data, name, layer_map)
            continue
        if isinstance(spec, dict) and "join" in spec and "cut" not in spec:
            import fab_25d
            try:
                lines += fab_25d.plan_lines(fab_25d.plan_join(devices_file, data, name, layer_map), name)
            except ImportError:
                lines.append("Install gdstk to read GDS layouts (see workbench/README.md).")
            except (OSError, ValueError, KeyError) as error:
                lines += [f"{name}: {error}", ""]
            continue
        try:
            cut = maskdeck.layout_of(devices_file, data, name, layer_map)
        except ImportError:
            lines.append("Install gdstk to read GDS layouts (see workbench/README.md).")
            break
        except (OSError, ValueError) as error:
            lines.append(f"{name}: {error}")
            continue
        o = cut.origin
        if cut.is_1d:
            pt = spec["point"]
            lines.append(f"{name}: 1D column at GDS ({pt[0]:g}, {pt[1]:g}) µm")
            present = [layer for layer, intervals in cut.layers.items() if intervals]
            absent = [layer for layer, intervals in cut.layers.items() if not intervals]
            lines.append("  present: " + (", ".join(present) if present else "none"))
            if absent:
                lines.append("  absent:  " + ", ".join(absent))
            for text, (layer, _) in sorted(cut.labels.items()):
                lines.append(f"  label {text!r} on {layer}")
            lines.append("")
            continue
        lines.append(f"{name}: cut {cut.length:g} µm, deck X {o:g} to {o + cut.length:g}")
        for layer, intervals in cut.layers.items():
            spans = ", ".join(f"{o + lo:g}–{o + hi:g}" for lo, hi in intervals) or "—"
            lines.append(f"  {layer:<9} {spans}")
        for text, (layer, (lo, hi)) in sorted(cut.labels.items()):
            lines.append(f"  label {text!r} on {layer} at {o + lo:g}–{o + hi:g}")
        lines.append("")
    return lines


def window_lines(devices_file: Path, data: dict, name: str, layer_map: dict) -> list[str]:
    """What a 3D window holds: its size, and the mask shapes and labels in it."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    try:
        from process3d import masks
    except ImportError as error:
        return [f"{name}: the 3D window cannot be read ({error})."]
    devices_file = Path(devices_file)
    preview = devices_file.with_name(f".{devices_file.stem}-preview-{os.getpid()}.json")
    try:
        preview.write_text(json.dumps(data), encoding="utf-8")
        window = masks.load_layout3d(preview, name, layer_map)
    except ImportError:
        return ["Install gdstk to read GDS layouts (see workbench/README.md)."]
    except (OSError, ValueError, KeyError) as error:
        return [f"{name}: {error}", ""]
    finally:
        preview.unlink(missing_ok=True)
    (x0, y0) = window.origin
    lines = [f"{name}: 3D window {window.width_x:g} × {window.width_z:g} µm, GDS ({x0:g}, {y0:g}) to "
             f"({x0 + window.width_x:g}, {y0 + window.width_z:g})"]
    for mask, polys in window.polygons.items():
        inside = [p for p in polys if (p[:, 0].max() > 0 and p[:, 0].min() < window.width_x
                                       and p[:, 1].max() > 0 and p[:, 1].min() < window.width_z)]
        lines.append(f"  {mask:<9} {len(inside)} shape{'s' if len(inside) != 1 else ''}")
    for text, (mask, (lx, lz)) in sorted(window.labels.items()):
        lines.append(f"  label {text!r} on {mask} at ({lx + x0:g}, {lz + y0:g})")
    lines += ["  Runs in 3D (process3d): one process column per `maskgrid spac=` step, finer at mask edges; "
              "a window of a few µm takes minutes to hours.", ""]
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
