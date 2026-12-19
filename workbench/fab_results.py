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
            per_um = 1.0                 # a 3D device's currents are its own: per µm of its drawn width
            if electrical.get("dim") == 2.5 and electrical.get("width_um"):
                per_um = 1.0 / electrical["width_um"]
                row_notes["status"] = (f"2.5D device: the mesh is half the device ({electrical['width_um']:g} µm of "
                                       f"active width); currents divided by it (per µm)")
            elif electrical.get("dim") == 3:
                import fab_3d
                width = fab_3d.width_um(Path(tree["layout"]), electrical.get("device") or "") if tree.get("layout") else None
                if width:
                    per_um = 1.0 / width
                    row_notes["status"] = f"3D device: currents divided by its width_um = {width:g} µm"
                else:
                    per_um = None
                    row_notes["status"] = ("3D device without \"width_um\" in devices.json: its currents and gm are "
                                           "left out (the table shows them per µm)")
            kinds = {}
            for prefix, test in tests.items():
                kinds.setdefault(test["kind"], []).append(prefix)
            for prefix, test in tests.items():
                several = len(kinds[test["kind"]]) > 1
                for metric, label, unit, scale in ELECTRICAL:
                    value = test["result"].get(metric)
                    if not isinstance(value, (int, float)) or isinstance(value, bool) or not isfinite(value):
                        continue
                    current = unit.endswith("/µm")
                    if current and per_um is None:
                        continue
                    column = f"elec:{prefix if several else test['kind']}:{metric}"
                    used_electrical.setdefault(column, (f"{label} ({prefix})" if several else label, unit,
                                                        ELECTRICAL.index(next(e for e in ELECTRICAL if e[0] == metric))))
                    values[column] = value * scale * (per_um if current else 1.0)
        rows.append({"wafer": number, "values": values, "notes": row_notes})
    for column, (label, unit, order) in sorted(used_electrical.items(), key=lambda item: (item[1][2], item[0])):
        columns.append({"id": column, "label": label, "unit": unit, "group": "Electrical"})
    # leave out deck checks no wafer of this design has (another device's), keep them when unmeasured
    applicable = {c for row in rows for c in (*row["values"], *row["notes"])}
    columns = [c for c in columns if c["group"] != "Deck checks" or c["id"] in applicable]
    return {"columns": columns, "rows": rows}
