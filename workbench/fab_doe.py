"""The DOE of the virtual wafer fab: what the GUI chooses, the wafers it makes, and their split tree.

The flow (fab_flow) says what can vary: `{{factor=default}}` values and cell variants. The design,
chosen in the GUI and saved beside the deck as `<deck stem>.fab.json`, says what this DOE uses:

    {"version": 1,
     "devices": ["nmos", "pmos"],                 # mask decks: devices of layout/devices.json
     "factors": {"vt_dose": ["2e12", "3e12"]},    # levels; a factor not listed keeps its default
     "cells":   {"reox": ["dry", "skip"]},        # variants per cell id; "skip" bypasses the cell,
                                                  # "on" keeps it as written
     "prune":   [{"vt_dose": "3e12", "cell:reox": "skip"}],   # wafers matching every item are left out
     "workers": 4}

A wafer is one choice per dimension. Dimensions are ordered by the row where they are set (devices
at the root, a factor at the first cell that uses it, a variant at its cell), which gives the
full-factorial order. Wafers are numbered depth-first through the tree, branches in that order, so
every node holds a contiguous range of wafers ("4–6") even where a choice has no effect on some
branch. Prune entries name choices, not numbers, so renumbering never changes which wafers they hold.

The tree is not drawn from where the design says splits happen: at each row, wafers whose node keys
(fab_flow.wafer_keys) are equal share a node. So a factor whose levels render identically does not
split, and devices of a mask deck split at the first row because maskgrid gives each its own mesh.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import dataclasses
import itertools
import json
import math
from pathlib import Path
import re

import fab_25d
import fab_3d
import fab_flow
import runner

SUFFIX = ".fab.json"
VERSION = 1
MAX_WAFERS = runner.MAX_CASES
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclass
class Design:
    devices: list[str] = field(default_factory=list)
    factors: dict[str, list[str]] = field(default_factory=dict)
    cells: dict[str, list[str]] = field(default_factory=dict)
    prune: list[dict[str, str]] = field(default_factory=list)
    workers: int = 2
    electrical: bool = True          # run the devices' Genius tests after the process (fab_electrical)

    def to_json(self) -> dict:
        return {"version": VERSION, "devices": self.devices, "factors": self.factors, "cells": self.cells,
                "prune": self.prune, "workers": self.workers, "electrical": self.electrical}

    @classmethod
    def from_json(cls, data: dict) -> "Design":
        if not isinstance(data, dict):
            raise ValueError("A fab design is a JSON object.")
        if data.get("version", VERSION) != VERSION:
            raise ValueError(f"This fab design has version {data.get('version')}; this release reads {VERSION}.")

        def strings(value, what):
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise ValueError(f"{what} must be a list of strings.")
            return list(dict.fromkeys(v.strip() for v in value if v.strip()))

        def table(value, what):
            if not isinstance(value, dict):
                raise ValueError(f"{what} must be an object.")
            return {str(k): strings(v, f"{what}.{k}") for k, v in value.items()}

        prune = data.get("prune", [])
        if not isinstance(prune, list) or not all(
                isinstance(p, dict) and p and all(isinstance(v, str) for v in p.values()) for p in prune):
            raise ValueError("prune must be a list of non-empty objects of strings.")
        workers = data.get("workers", 2)
        if not isinstance(workers, int) or isinstance(workers, bool) or not 1 <= workers <= 64:
            raise ValueError("workers must be a whole number from 1 to 64.")
        electrical = data.get("electrical", True)
        if not isinstance(electrical, bool):
            raise ValueError("electrical must be true or false.")
        return cls(strings(data.get("devices", []), "devices"), table(data.get("factors", {}), "factors"),
                   table(data.get("cells", {}), "cells"), [dict(p) for p in prune], workers, electrical)


def design_path(deck: Path) -> Path:
    return Path(deck).with_name(Path(deck).stem + SUFFIX)


def load_design(deck: Path) -> Design:
    path = design_path(deck)
    if not path.is_file():
        return Design()
    try:
        return Design.from_json(json.loads(path.read_text(encoding="utf-8")))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path.name} is not valid JSON: {error}")


def save_design(deck: Path, design: Design) -> Path:
    path = design_path(deck)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(design.to_json(), indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    return path


@dataclass
class Dimension:
    key: str              # "device", a factor name, or "cell:<id>"
    kind: str             # device | factor | cell
    levels: list[str]
    row: int              # the cell where it first acts


def available_devices(deck: Path | None) -> tuple[Path | None, list[str], list[str]]:
    """(devices file, its devices, the default selection) for a mask deck. A device with a "point"
    runs in 1D (SUPREM-IV column), a "cut" runs in 2D (SUPREM-IV), a "join" runs in 2.5D (fab_25d),
    and a "window" (a rectangle) runs in 3D (process3d, fab_3d)."""
    found = runner.find_devices_file(Path(deck)) if deck else None
    if found is None:
        return None, [], []
    try:
        _, devices = runner.maskdeck.read_devices(found)
    except (OSError, ValueError):
        return found, [], []
    names = [name for name, spec in devices.items()
             if isinstance(spec, dict) and ("point" in spec or "cut" in spec or "window" in spec or fab_25d.is_joined(spec))]
    return found, names, [name for name in runner.first_device(found) if name in names] or names[:1]


def points(layout: Path | None) -> set[str]:
    """The devices of a layout that are 1D points (vertical columns)."""
    if layout is None:
        return set()
    try:
        _, devices = runner.maskdeck.read_devices(layout)
    except (OSError, ValueError):
        return set()
    return {name for name, spec in devices.items()
            if isinstance(spec, dict) and "point" in spec and "cut" not in spec and "window" not in spec and not fab_25d.is_joined(spec)}


def windows(layout: Path | None) -> set[str]:
    """The devices of a layout that are 3D windows."""
    if layout is None:
        return set()
    try:
        _, devices = runner.maskdeck.read_devices(layout)
    except (OSError, ValueError):
        return set()
    return {name for name, spec in devices.items() if is_window(spec)}


def joined(layout: Path | None) -> dict[str, dict]:
    """The 2.5D devices of a layout (fab_25d): {name: entry}."""
    if layout is None:
        return {}
    try:
        _, devices = runner.maskdeck.read_devices(layout)
    except (OSError, ValueError):
        return {}
    return {name: spec for name, spec in devices.items() if fab_25d.is_joined(spec)}


def is_window(spec) -> bool:
    """A process3d device: a 3D layout window, no 2D cut."""
    return fab_3d.is_window(spec)


def dimensions(flow: fab_flow.Flow, design: Design, *, masked: bool, devices: list[str]) -> tuple[list[Dimension], list[str]]:
    """The DOE's dimensions in wafer-numbering order, and the problems found in the design."""
    problems, dims = [], []
    if masked:
        chosen = design.devices or devices[:1]
        unknown = [d for d in chosen if d not in devices]
        if unknown:
            problems.append(f"The layout has no device {', '.join(unknown)}.")
            chosen = [d for d in chosen if d in devices]
        if not chosen:
            problems.append("This deck has mask steps: choose at least one device of its layout.")
        dims.append(Dimension("device", "device", chosen, 0))
    elif design.devices:
        problems.append("This deck has no mask steps, so it runs without devices.")
    rows = {}
    for cell in flow.cells:
        for name in cell.factors:
            rows.setdefault(name, cell.index)
    for name, levels in design.factors.items():
        if name not in flow.factors:
            problems.append(f"The flow has no factor `{name}` (mark one as {{{{{name}=value}}}}).")
            continue
        clean = []
        for value in levels:
            if not re.fullmatch(runner.NUMBER, value) or not math.isfinite(float(value)):
                problems.append(f"{name}: `{value}` is not a finite number.")
            else:
                clean.append(value)
        if clean:
            dims.append(Dimension(name, "factor", list(dict.fromkeys(clean)), rows.get(name, 0)))
    for cell_id, choices in design.cells.items():
        try:
            cell = flow.cell(cell_id)
        except KeyError as error:
            problems.append(str(error.args[0]))
            continue
        names = {v.name for v in cell.variants} | {fab_flow.SKIP, fab_flow.AS_WRITTEN}
        bad = [c for c in choices if c not in names]
        if bad:
            problems.append(f"Cell `{cell_id}` has no variant {', '.join(bad)}.")
        good = list(dict.fromkeys(c for c in choices if c in names))
        if cell.off and good:
            problems.append(f"Cell `{cell_id}` is off in the flow; turn it on to split on its variants.")
            continue
        if good:
            dims.append(Dimension(f"cell:{cell_id}", "cell", good, cell.index))
    order = {"device": 0, "cell": 1, "factor": 2}
    dims.sort(key=lambda d: (d.row, order[d.kind], d.key))
    keys = {d.key: d for d in dims}

    def switched_off(key, value):
        """A device or variant that exists but that this design does not run: the entry matches no wafer
        and applies again when it is switched back on."""
        if key == "device":
            return masked and value in devices
        cell = next((c for c in flow.cells if key == f"cell:{c.id}"), None)
        return cell is not None and value in {v.name for v in cell.variants} | {fab_flow.SKIP, fab_flow.AS_WRITTEN}

    for entry in design.prune:
        for key, value in entry.items():
            if (key not in keys or value not in keys[key].levels) and not switched_off(key, value):
                problems.append(f"Prune entry {json.dumps(entry)} names `{key}={value}`, which the design "
                                "does not use.")
                break
    return dims, problems


def wafers(dims: list[Dimension], design: Design) -> list[dict[str, str]]:
    combos = [dict(zip([d.key for d in dims], values)) for values in itertools.product(*[d.levels for d in dims])]
    kept = [c for c in combos if not any(all(c.get(k) == v for k, v in p.items()) for p in design.prune)]
    return kept


def ranges(numbers: list[int]) -> str:
    """1, 2, 3, 5 -> "1–3, 5"."""
    out, numbers = [], sorted(numbers)
    start = prev = None
    for n in numbers + [None]:
        if start is not None and n == prev + 1:
            prev = n
            continue
        if start is not None:
            out.append(str(start) if start == prev else f"{start}–{prev}")
        start = prev = n
    return ", ".join(out)


def split_values(wafer: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """(factor values with "device", cell variants) of a wafer."""
    values = {k: v for k, v in wafer.items() if not k.startswith("cell:")}
    variants = {k[5:]: v for k, v in wafer.items() if k.startswith("cell:")}
    return values, variants


def build_tree(deck: Path | None, text: str, design: Design, *, engine: str | None = None,
               environment: dict | None = None) -> dict:
    """The rows, wafers and nodes of the DOE, for the GUI."""
    flow = fab_flow.parse(text)
    masked = runner.uses_masks(text)
    layout, devices, defaults = available_devices(deck) if masked else (None, [], [])
    if masked and not design.devices and defaults:
        design = dataclasses.replace(design, devices=defaults)
    dims, problems = dimensions(flow, design, masked=masked, devices=devices)
    problems = flow.problems + [p for c in flow.cells for p in c.problems] + problems
    in_1d = points(layout) & set(devices)
    in_3d = windows(layout) & set(devices)
    in_25d = {name: spec for name, spec in joined(layout).items() if name in devices}
    result = {"flow": flow.summary(), "design": design.to_json(), "masked": masked,
              "layout": str(layout) if layout else None, "devices": devices, "devices_1d": sorted(in_1d),
              "devices_3d": sorted(in_3d), "devices_25d": sorted(in_25d),
              "dimensions": [d.__dict__ for d in dims], "wafers": [], "nodes": [], "problems": problems}
    total = math.prod(len(d.levels) for d in dims) if dims else 1
    if total > MAX_WAFERS:
        result["problems"].append(f"This design has {total} wafers before pruning; the limit is {MAX_WAFERS}.")
        return result
    chosen = wafers(dims, design)
    # a 2.5D wafer runs its base cut's process; its width cuts run as wafers of their own with the
    # same choices (inputs of its assembly), unless the design has those wafers already
    inputs: dict[str, list[dict]] = {}       # choice json of an input wafer -> the 2.5D wafers it feeds
    for wafer in list(chosen):
        spec = in_25d.get(wafer.get("device"))
        if spec is None:
            continue
        for cut in fab_25d.members(spec)[1:]:
            choice = {**wafer, "device": cut}
            if choice not in chosen:
                chosen.append(choice)
                inputs[json.dumps(choice, sort_keys=True)] = []
            if json.dumps(choice, sort_keys=True) in inputs:
                inputs[json.dumps(choice, sort_keys=True)].append(wafer)
    if masked and (layout is None or not any(d.key == "device" and d.levels for d in dims)):
        if layout is None:
            result["problems"].append("This deck has mask steps but no layout/devices.json beside it.")
        return result
    root = fab_flow.root_key(deck, text, engine=engine, environment=environment)
    cache: dict = {}
    computed = []
    for wafer in chosen:
        values, variants = split_values(wafer)
        try:
            if values.get("device") in in_3d:
                computed.append((wafer, *fab_3d.wafer_keys(flow, values, variants, root, layout, text)[:2]))
            elif values.get("device") in in_25d:      # the base cut's process
                base = fab_25d.members(in_25d[values["device"]])[0]
                computed.append((wafer, *fab_flow.wafer_keys(flow, {**values, "device": base}, variants, root,
                                                             layout=layout, cache=cache)[:2]))
            else:
                computed.append((wafer, *fab_flow.wafer_keys(flow, values, variants, root, layout=layout, cache=cache)[:2]))
        except (OSError, ValueError, KeyError) as error:
            result["problems"].append(f"Wafer {json.dumps(wafer)}: {error}")
            return result
    # depth-first order: at each row, branches in the order they first appear in factorial order
    # (a key fixes every key above it, so sorting by the ranks row by row walks the tree)
    rank: list[dict[str, int]] = [{} for _ in flow.cells]
    for _, keys, _ in computed:
        for row, key in enumerate(keys):
            rank[row].setdefault(key, len(rank[row]))
    computed.sort(key=lambda item: [rank[row][key] for row, key in enumerate(item[1])])
    nodes: dict[tuple[int, str], dict] = {}
    for number, (wafer, keys, sigs) in enumerate(computed, start=1):
        result["wafers"].append({"number": number, "choice": wafer, "keys": [k[:16] for k in keys]})
        if json.dumps(wafer, sort_keys=True) in inputs:
            result["wafers"][-1]["input"] = True     # numbered below, once every wafer has its number
        parent = None
        for row, key in enumerate(keys):
            node = nodes.get((row, key))
            if node is None:
                node = nodes[(row, key)] = {
                    "id": key[:16], "key": key, "row": row, "cell": flow.cells[row].id,
                    "parent": parent, "wafers": [], "passthrough": not sigs[row], "status": "pending"}
                if wafer.get("device") in in_3d:
                    node["dim"] = fab_3d.DIM
                elif wafer.get("device") in in_1d:
                    node["dim"] = 1
            node["wafers"].append(number)
            parent = key[:16]
    for node in nodes.values():
        node["label"] = ranges(node["wafers"])
        common = {}
        for k in result["wafers"][node["wafers"][0] - 1]["choice"]:
            vals = {result["wafers"][n - 1]["choice"][k] for n in node["wafers"]}
            if len(vals) == 1:
                common[k] = vals.pop()
        node["common"] = common
    result["nodes"] = sorted(nodes.values(), key=lambda n: (n["row"], min(n["wafers"])))
    parents = {}
    if in_25d:
        parents = add_assemblies(result, deck, text, layout, flow, computed, in_25d, inputs)
    if masked and deck is not None and not design.electrical:
        result["electrical_off"] = True     # the design leaves the Genius tests out: wafers end after the process
    elif masked and deck is not None:        # the devices' Genius tests: one more row (fab_electrical)
        import fab_electrical
        fab_electrical.add_nodes(result, Path(deck), layout, computed,
                                 lambda wafer: {**flow.factors, **split_values(wafer)[0]},
                                 parents=parents, skip={w["number"] for w in result["wafers"] if w.get("input")})
        if "electrical" in result:
            listed = result["wafers"]
            for node in result["nodes"]:
                if node.get("kind") == "electrical":
                    node["label"] = ranges(node["wafers"])
                    first = listed[node["wafers"][0] - 1]["choice"]
                    node["common"] = {k: v for k, v in first.items()
                                      if all(listed[n - 1]["choice"].get(k) == v for n in node["wafers"])}
    for dim in result["dimensions"]:
        dim["split_row"] = split_row(dim["key"], computed)
    return result


def add_assemblies(result: dict, deck: Path | None, text: str, layout: Path, flow, computed: list,
                   in_25d: dict, inputs: dict) -> dict[int, tuple[str, float, float]]:
    """The 2.5D assembly row (fab_25d): one node per 2.5D wafer below its base cut's last node, fed
    by its width cuts' wafers. {2.5D wafer number: (assembly key, dim, simulated width in µm)} for the
    electrical row (the mesh is half the device: Z from the middle of the channel to past its edge)."""
    row = len(flow.cells)
    by_choice = {json.dumps(w["choice"], sort_keys=True): w["number"] for w in result["wafers"]}
    last = {number: keys[-1] for number, (_, keys, _) in enumerate(computed, start=1)}
    plans: dict[str, dict | None] = {}
    nodes: dict[str, dict] = {}
    parents = {}
    for wafer in result["wafers"]:
        device = wafer["choice"].get("device")
        if device not in in_25d:
            continue
        if device not in plans:
            try:
                plans[device] = fab_25d.plan_for(layout, text, device)
            except ImportError:
                plans[device] = None
                result["problems"].append(f"{device}: install gdstk to place the cuts of a 2.5D device.")
            except (OSError, ValueError, KeyError) as error:
                plans[device] = None
                result["problems"].append(f"2.5D device {error}" if str(error).startswith(device) else f"{device}: {error}")
        plan = plans[device]
        if plan is None:
            continue
        cuts = {}
        for cut in fab_25d.members(in_25d[device])[1:]:
            number = by_choice[json.dumps({**wafer["choice"], "device": cut}, sort_keys=True)]
            cuts[cut] = (number, last[number])
        values = {**flow.factors, **split_values(wafer["choice"])[0]}
        genius = None
        if deck is not None:
            import fab_electrical
            try:
                path = fab_electrical.genius_file(Path(deck), layout, device)
                genius = fab_electrical.rendered_text(path, values) if path else None
            except (OSError, ValueError, KeyError) as error:
                result["problems"].append(f"{device}: {error}")
        key = fab_25d.assembly_key(last[wafer["number"]], {c: k for c, (_, k) in cuts.items()}, plan, genius)
        node = nodes.get(key)
        if node is None:
            node = nodes[key] = {"id": key[:16], "key": key, "row": row, "cell": fab_25d.ROW_ID, "kind": fab_25d.KIND,
                                 "parent": last[wafer["number"]][:16], "inputs": {c: k[:16] for c, (_, k) in cuts.items()},
                                 "input_keys": {c: k for c, (_, k) in cuts.items()}, "wafers": [],
                                 "passthrough": False, "status": "pending", "device": device, "dim": fab_25d.DIM}
        node["wafers"].append(wafer["number"])
        parents[wafer["number"]] = (key, fab_25d.DIM, plan["half_width"])
        for cut, (number, _) in cuts.items():
            entry = result["wafers"][number - 1]
            if entry.get("input"):
                entry.setdefault("input_of", []).append(wafer["number"])
    if nodes:
        result["assembly"] = {"index": row, "id": fab_25d.ROW_ID, "title": fab_25d.TITLE,
                              "devices": sorted({n["device"] for n in nodes.values()})}
        for node in nodes.values():
            node["label"] = ranges(node["wafers"])
            first = result["wafers"][node["wafers"][0] - 1]["choice"]
            node["common"] = {k: v for k, v in first.items()
                              if all(result["wafers"][n - 1]["choice"].get(k) == v for n in node["wafers"])}
        result["nodes"].extend(nodes.values())
    return parents


def split_row(key: str, computed: list) -> int | None:
    """The first row where two wafers that differ only in `key` get different nodes: where that
    choice starts to matter. -1 when it never does (its levels give the same deck); None when the
    design holds no such pair of wafers (pruned away)."""
    groups: dict[tuple, list[list[str]]] = {}
    for wafer, keys, _ in computed:
        rest = tuple(sorted((k, v) for k, v in wafer.items() if k != key))
        groups.setdefault(rest, []).append(keys)
    first, paired = None, False
    for members in groups.values():
        for a, b in itertools.combinations(members, 2):
            paired = True
            row = next((r for r, (x, y) in enumerate(zip(a, b)) if x != y), None)
            if row is not None and (first is None or row < first):
                first = row
    if first is not None:
        return first
    return -1 if paired else None
