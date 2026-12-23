"""The results table of a wafer fab DOE: one row per wafer, its choices and its extracted values.

Columns:

* the wafer's choices: device (its mask set), every factor and every cell variant of the design;
* the deck's `#| @check` and scalar `#| @measure` notes that apply to the wafer's device (oxide
  thicknesses, doping, junction depths, sheet resistances, any transfer metric), evaluated by
  extracted.check_row, as the project report and the workbench's Extracted Results do;
* the standard results of the wafer's Genius tests (fab_electrical): VT, VT (linear extrapolation),
  Idlin, Idsat (Ion at the high VDS), Ioff, gm max, SS, DIBL, BVDSS. A column shows when a wafer
  has it.

A wafer's files are spread over the run folders of its nodes (one per segment of cells), so a check's
file is looked for in the wafer's nodes from the last cell up: the latest save of a name wins.
"""

from __future__ import annotations

import json
from math import isfinite
from pathlib import Path
import threading

import extracted
import fab_electrical
import fab_run

# Genius runs are 2D with Z.Width = 1 µm: currents and conductances are per µm of width.
ELECTRICAL = (
    ("VT_V", "VT", "V", 1.0),
    ("VT_lin_V", "VT lin", "V", 1.0),
    ("Idlin_A", "Idlin", "µA/µm", 1e6),
    ("Ion_A", "Idsat", "µA/µm", 1e6),
    ("Ioff_A", "Ioff", "pA/µm", 1e12),
    ("gm_max_S", "gm max", "µS/µm", 1e6),
    ("SS_mV_dec", "SS", "mV/dec", 1.0),
    ("DIBL_mV_V", "DIBL", "mV/V", 1.0),
    ("BVDSS_V", "BVDSS", "V", 1.0),
)
_CACHE: dict = {}
_LOCK = threading.Lock()


def _node_dir(root: Path, node: dict) -> Path | None:
    data = fab_run.read_node(root, node["key"])
    if not data or data.get("status") != "ok" or not data.get("segment"):
        return None
    folder = Path(data["segment"]) / data.get("case", "case-001")
    return folder if folder.is_dir() else None


def _finder(folders: list[Path]):
    """find(name) over a wafer's node folders, last cell first; the electrical node's test folders too."""
    def find(name: str) -> Path:
        path = Path(name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("Use a file name of the run.")
        for folder in folders:
            if (folder / path).is_file():
                return folder / path
            if len(path.parts) == 1:
                matches = sorted(folder.glob(f"electrical/*/case-*/{path.name}"))
                if len(matches) == 1:
                    return matches[0]
        raise FileNotFoundError(f"{name}: not produced yet")
    return find


def _cached_check(label, artifact, recipe, opts, find):
    """check_row's value, cached by the file it read (its path, size and time)."""
    path = find(artifact)
    stat = path.stat()
    key = (str(path), stat.st_size, stat.st_mtime_ns, recipe, opts.get("factor", "1"))
    with _LOCK:
        if key in _CACHE:
            return _CACHE[key]
    row = extracted.check_row(label, artifact, recipe, opts, lambda _: path, lambda _: (None, ""))
    value = (row.value, "" if row.value is not None else (row.assessment or "no value"))
    with _LOCK:
        if len(_CACHE) > 5000:
            _CACHE.clear()
        _CACHE[key] = value
    return value


def _electrical(folder: Path | None, data: dict | None) -> dict[str, dict]:
    """{prefix: (kind, result)} of a finished electrical node."""
    out = {}
    if folder is None or not data:
        return out
    for prefix, test in (data.get("tests") or {}).items():
        if not test.get("report"):
            continue
        try:
            report = json.loads((folder / test["report"]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        result = dict(report.get("result") or {})
        if "Idlin_A" not in result:        # a result from before Idlin was kept: the linear curve's Ion
            linear = next((c for c in result.get("per_curve", []) if c.get("role") == "linear"), None)
            if linear and "Ion_A" in linear:
                result["Idlin_A"] = linear["Ion_A"]
            elif "Ion_A" in result and "Ion_Vds_V" not in result:
                result["Idlin_A"] = result["Ion_A"]
        if "Ion_Vds_V" not in result:      # no high-VDS curve: its Ion is the linear current, not Idsat
            result.pop("Ion_A", None)
        out[prefix] = {"kind": test.get("kind", ""), "result": result}
    return out


def current_scale(layout: Path | None, node: dict) -> tuple[float | None, str]:
    """(factor from an electrical node's currents to currents per µm of width, what was done as text). The
    factor is None when the width of a 3D device is not known. node needs its dim, device and width_um."""
    if node.get("dim") == 2.5 and node.get("width_um"):
        return 1.0 / node["width_um"], (f"2.5D device: the mesh is half the device ({node['width_um']:g} µm of "
                                        "active width); currents divided by it (per µm)")
    if node.get("dim") == 3:                     # a 3D device's currents are its own: per µm of its drawn width
        import fab_3d
        width = fab_3d.width_um(Path(layout), node.get("device") or "") if layout else None
        if not width:
            return None, ("3D device without \"width_um\" in devices.json: its currents and gm are "
                          "left out (the table shows them per µm)")
        half = bool(fab_3d.mesh_options(Path(layout), node["device"]).get("half_z"))
        return (2.0 if half else 1.0) / width, (f"3D device: currents divided by its width_um = {width:g} µm"
                                                + (" / 2 (half_z: the mesh is half the device)" if half else ""))
    return 1.0, ""


def metrics(result: dict, per_um: float | None) -> list[tuple[str, str, str, float]]:
    """(metric, label, unit, value) of a test's result (from _electrical), as the results table shows them."""
    out = []
    for metric, label, unit, scale in ELECTRICAL:
        value = result.get(metric)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not isfinite(value):
            continue
        current = unit.endswith("/µm")
        if current and per_um is None:
            continue
        out.append((metric, label, unit, value * scale * (per_um if current else 1.0)))
    return out


def failure(kind: str, result: dict) -> str:
    """Why a breakdown test has no BVDSS, as text; empty when it has one."""
    if kind != "BVDSS" or "BVDSS_V" in result or not result.get("status"):
        return ""
    if result["status"] == "current_lost_after_breakdown":
        return (f"the current rose near {result['breakdown_near_V']:.4g} V and was then lost before the criterion of "
                f"{result['criterion_A']:g} A: breakdown is near that voltage, but this curve does not give BVDSS")
    if result["status"] == "criterion_not_reached" and "last_Vds_V" in result:
        return f"{result['criterion_A']:g} A not reached up to {result['last_Vds_V']:.4g} V"
    return str(result["status"]).replace("_", " ")


def node_tests(layout: Path | None, root: Path, key: str) -> dict[str, dict]:
    """{prefix: {"values": [{label, value, unit}], "note"}} of an electrical node, for the page's node panel."""
    data = fab_run.read_node(root, key) or {}
    if data.get("status") != "ok" or data.get("kind") != fab_electrical.ROW_ID:
        return {}
    per_um, note = current_scale(layout, data)
    return {prefix: {"values": [{"label": label, "unit": unit, "value": value}
                                for _, label, unit, value in metrics(test["result"], per_um)],
                     "note": "; ".join(filter(None, (failure(test["kind"], test["result"]), note)))}
            for prefix, test in _electrical(_node_dir(root, {"key": key}), data).items()}


def table(deck: Path, text: str, tree: dict) -> dict:
    """{columns: [{id, label, unit, group}], rows: [{wafer, values: {id: value}, notes: {id: text}}]}."""
    deck = Path(deck)
    root = fab_run.fab_root(deck)
    choice_keys = [d["key"] for d in tree.get("dimensions", [])]
    columns = [{"id": "wafer", "label": "Wafer", "unit": "", "group": "Wafer"},
               {"id": "status", "label": "Status", "unit": "", "group": "Wafer"}]
    for key in choice_keys:
        label = "Device (masks)" if key == "device" else (f"Variant: {key[5:]}" if key.startswith("cell:") else key)
        columns.append({"id": "choice:" + key, "label": label, "unit": "", "group": "DOE"})
    notes = extracted.directives(text)
    checks: list[tuple[str, str, str, dict]] = []
    seen = set()
    for name, args, opts in notes:
        if name == "check" and len(args) == 3:
            label, artifact, recipe = args
        elif name == "measure" and len(args) == 2:
            artifact, recipe = args
            try:
                kind = json.loads(recipe)["kind"]
            except (ValueError, KeyError, TypeError):
                continue
            from measurements import SCALAR_INDEX
            if kind not in SCALAR_INDEX:
                continue
            label = opts.get("title", f"{kind} · {artifact}")
        else:
            continue
        devices = tuple(item for item in opts.get("device", "").split(",") if item)
        ident = (label, devices)
        if ident in seen:
            continue
        seen.add(ident)
        checks.append((label, artifact, recipe, opts))
    check_ids = {}
    for label, _, _, opts in checks:
        if label not in check_ids:
            check_ids[label] = "check:" + label
            columns.append({"id": check_ids[label], "label": label, "unit": opts.get("unit", ""), "group": "Deck checks"})

    by_wafer: dict[int, list[dict]] = {}
    for node in tree.get("nodes", []):
        for number in node["wafers"]:
            by_wafer.setdefault(number, []).append(node)
    rows, used_electrical = [], {}
    for wafer in tree.get("wafers", []):
        number, choice = wafer["number"], wafer["choice"]
        nodes = sorted(by_wafer.get(number, []), key=lambda n: n["row"], reverse=True)
        process = [n for n in nodes if n.get("kind") not in {fab_electrical.ROW_ID, "assembly"} and not n.get("passthrough")]
        electrical = next((n for n in nodes if n.get("kind") == fab_electrical.ROW_ID), None)
        assembly = next((n for n in nodes if n.get("kind") == "assembly"), None)
        a_status = fab_run.cached_status(root, assembly["key"]) if assembly else None
        folders = [folder for n in nodes if (folder := _node_dir(root, n)) is not None]
        values = {"wafer": number, **{"choice:" + k: choice.get(k, "") for k in choice_keys}}
        row_notes = {}
        done = sum(1 for n in process if fab_run.cached_status(root, n["key"]) == "ok")
        e_status = fab_run.cached_status(root, electrical["key"]) if electrical else None
        if done < len(process):
            values["status"] = f"process {done}/{len(process)} cells"
        elif wafer.get("input"):
            values["status"] = f"process done (width cut of 2.5D wafer {', '.join(map(str, wafer.get('input_of', [])))})"
        elif assembly is not None and a_status != "ok":
            values["status"] = "2.5D assembly failed" if a_status == "error" else "process done, 2.5D assembly not run"
        elif electrical is None:
            values["status"] = ("process done (electrical tests off)" if tree.get("electrical_off")
                                else "process done (no Genius file)")
        else:
            values["status"] = {"ok": "done", "error": "electrical failed"}.get(e_status, "process done, electrical not run")
        find = _finder(folders)
        device = choice.get("device")
        for label, artifact, recipe, opts in checks:
            devices = [item for item in opts.get("device", "").split(",") if item]
            if devices and device not in devices:
                continue
            column = check_ids[label]
            try:
                value, note = _cached_check(label, artifact, recipe, opts, find)
            except (OSError, ValueError, KeyError, TypeError, RuntimeError, ImportError) as error:
                value, note = None, str(error)
            if value is not None and isfinite(value):
                values[column] = value
            elif column not in values:
                row_notes[column] = note
        if electrical is not None and e_status == "ok":
            data = fab_run.read_node(root, electrical["key"])
            tests = _electrical(_node_dir(root, electrical), data)
            per_um, note = current_scale(tree.get("layout"), electrical)
            if note:
                row_notes["status"] = note
            kinds = {}
            for prefix, test in tests.items():
                kinds.setdefault(test["kind"], []).append(prefix)
            for prefix, test in tests.items():
                several = len(kinds[test["kind"]]) > 1
                found = metrics(test["result"], per_um)
                missing = failure(test["kind"], test["result"])
                if missing:
                    found.append(("BVDSS_V", "BVDSS", "V", None))
                for metric, label, unit, value in found:
                    column = f"elec:{prefix if several else test['kind']}:{metric}"
                    used_electrical.setdefault(column, (f"{label} ({prefix})" if several else label, unit,
                                                        ELECTRICAL.index(next(e for e in ELECTRICAL if e[0] == metric))))
                    if value is None:
                        row_notes[column] = missing
                    else:
                        values[column] = value
        rows.append({"wafer": number, "values": values, "notes": row_notes})
    for column, (label, unit, order) in sorted(used_electrical.items(), key=lambda item: (item[1][2], item[0])):
        columns.append({"id": column, "label": label, "unit": unit, "group": "Electrical"})
    # leave out deck checks no wafer of this design has (another device's), keep them when unmeasured
    applicable = {c for row in rows for c in (*row["values"], *row["notes"])}
    columns = [c for c in columns if c["group"] != "Deck checks" or c["id"] in applicable]
    return {"columns": columns, "rows": rows}


def build_report(deck: Path, text: str, tree: dict) -> dict:
    """Build the self-contained HTML report from whatever wafer-fab nodes have finished so far.

    Unfinished cells / missing checkpoints render as placeholders rather than failing, so the report
    can be viewed at any point during or after a run. Writes `runs/fab/report.html` and returns
    `{path, html, warnings, completed_nodes, total_nodes}`.
    """
    from deck_report import render_report
    from project_report import ProjectReportRenderer

    deck = Path(deck).resolve()
    deck_dir = deck.parent
    root = fab_run.fab_root(deck)

    by_wafer: dict[int, list[dict]] = {}
    for node in tree.get("nodes", []):
        for number in node["wafers"]:
            by_wafer.setdefault(number, []).append(node)

    # One case per device (the first wafer of that device, or "" for a single-device deck)
    device_folders: dict[str, tuple[list[Path], dict]] = {}
    done_nodes = 0
    total_nodes = 0
    seen_keys: set[str] = set()
    for wafer in tree.get("wafers", []):
        number, choice = wafer["number"], wafer["choice"]
        nodes = sorted(by_wafer.get(number, []), key=lambda n: n["row"], reverse=True)
        folders: list[Path] = []
        for node in nodes:
            if node["key"] not in seen_keys:
                seen_keys.add(node["key"])
                if not node.get("passthrough"):
                    total_nodes += 1
                    if fab_run.cached_status(root, node["key"]) == "ok":
                        done_nodes += 1
            folder = _node_dir(root, node)
            if folder is not None:
                folders.append(folder)
        device = str(choice.get("device") or "")
        # Prefer the wafer of each device that has the most finished nodes
        prev = device_folders.get(device)
        if prev is None or len(folders) > len(prev[0]):
            device_folders[device] = (folders, dict(choice))

    layout = tree.get("layout")
    electrical_meta = {}
    if layout:
        for device in device_folders:
            if not device:
                continue
            try:
                gfile = fab_electrical.genius_file(deck, Path(layout), device)
            except ValueError:
                gfile = None
            if gfile and gfile.is_file():
                electrical_meta[device] = {
                    "file": str(gfile),
                    "text": gfile.read_text(encoding="utf-8", errors="replace"),
                }
    project = {
        "process": text,
        "process_file": deck.name,
        "source_dir": str(deck_dir),
        "layout": layout,
        "electrical": electrical_meta or None,
    }

    cases = {dev: (folders[0], vals) for dev, (folders, vals) in device_folders.items() if folders}

    class FabReportRenderer(ProjectReportRenderer):
        def __init__(self):
            super().__init__(cases, deck_dir, layout=layout, project=project, allow_empty=True)
            self._device_folders = {dev: folders for dev, (folders, _) in device_folders.items()}
            self._active_folders = self._device_folders.get(self.default, []) if self.default is not None else []

        def select_device(self, device):
            super().select_device(device)
            self._active_folders = self._device_folders.get(device, [])

        def file(self, name, *, authored=False):
            if authored:
                return super().file(name, authored=True)
            if not self._active_folders:
                raise FileNotFoundError(f"{name}: not produced yet")
            return _finder(self._active_folders)(name)

        find_artifact = file

    renderer = FabReportRenderer()
    title = f"{deck.stem} · Wafer Fab report"
    metadata = [
        f"Deck: {deck.name}",
        f"Completed nodes: {done_nodes} / {total_nodes}",
        f"Devices: {', '.join(d for d in device_folders if d) or '1'}",
    ]
    out = root / "report.html"
    root.mkdir(parents=True, exist_ok=True)
    html, warnings = render_report(text, title=title, metadata=metadata, renderer=renderer)
    tmp = out.with_suffix(".html.tmp")
    tmp.write_text(html, encoding="utf-8")
    tmp.replace(out)
    return {
        "path": str(out),
        "html": html,
        "warnings": warnings,
        "completed_nodes": done_nodes,
        "total_nodes": total_nodes,
    }
