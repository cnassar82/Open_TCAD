"""The extracted results of one case, for the Run results → Extracted Results pane.

Two sources, both already produced by a run or declared by the deck:

* every electrical test's `<prefix>.measurement.json` (VT, SS, DIBL, beta, gm, Ion/Ioff, gamma,
  BVDSS, C–V), listed whole: a run extracts them all;
* the deck's `#| @check` and scalar `#| @measure` notes that apply to the case's device: SUPREM
  quantities (film thickness, junction depth, sheet resistance, doping) or any transfer metric,
  with the reference value and deviation of a check.

`check_row` is also what the project report's @check scorecard uses, so both show the same numbers.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path
import re
import shlex

# Genius device decks run with Z.Width = 1 µm, so currents and conductances are per µm of width.
LABELS = {
    "VT_V": ("VT (|ID| criterion)", "V"),
    "VT_lin_V": ("VT (linear extrapolation)", "V"),
    "VT_high_V": ("VT at high VDS", "V"),
    "SS_mV_dec": ("Subthreshold swing", "mV/dec"),
    "DIBL_mV_V": ("DIBL", "mV/V"),
    "beta_A_V2": ("β", "A/V²/µm"),
    "gm_max_S": ("gm max", "S/µm"),
    "Ion_A": ("Ion", "A/µm"),
    "Idlin_A": ("Idlin", "A/µm"),
    "Ioff_A": ("Ioff", "A/µm"),
    "BVDSS_V": ("BVDSS", "V"),
    "C_min_fF_um2": ("C min", "fF/µm²"),
    "C_max_fF_um2": ("C max", "fF/µm²"),
    "C_at_min_V": ("VG at C min", "V"),
}
GAMMA = re.compile(r"gamma_vbs(\d+(?:\.\d+)?)_V05")
# Conditions of a result, shown with the value they qualify rather than as rows of their own.
CONTEXT = {"criterion_A", "last_voltage_V", "last_Vds_V", "max_abs_Id_A", "points", "Vg_min_V", "Vg_max_V",
           "target_V", "Ion_Vgs_V", "Ioff_Vgs_V", "Vds_V", "Vbs_V", "status", "detail", "gamma_V05",
           "Ion_Vds_V", "Idlin_Vgs_V", "Idlin_Vds_V"}
OK_STATUS = {"criterion_reached", "ok", "OK", "measured", "curves_ready", "Completed"}


@dataclass
class Row:
    group: str
    quantity: str
    value: float | None
    unit: str = ""
    detail: str = ""
    reference: float | None = None
    deviation: str = ""
    assessment: str = ""
    source: str = ""


def electrical_rows(case_dir: Path) -> list[Row]:
    """The scalar results of every electrical test in the case folder, test by test."""
    rows = []
    for path in sorted(Path(case_dir).rglob("*.measurement.json")):
        try:
            spec = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        result = spec.get("result") or {}
        group = f"{spec.get('kind', 'Electrical test')} · {spec.get('prefix', path.name.split('.')[0])}"
        source = str(path.relative_to(case_dir))
        found = []
        for key, value in result.items():
            if key in CONTEXT or isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            if gamma := GAMMA.fullmatch(key):
                label, unit = f"Body effect γ (|VBS| = {gamma[1]} V)", "V^½"
            else:
                label, unit = LABELS.get(key, (key, ""))
            found.append(Row(group, label, float(value), unit, context(key, result)))
        status = result.get("status")
        if status and status not in OK_STATUS:
            found.append(Row(group, "Status", None, detail=str(status).replace("_", " "), source=source))
        elif not found and spec.get("simulator_status") == "Failed":
            found.append(Row(group, "Status", None, detail="simulation failed", source=source))
        rows += found
    return rows


def context(key, result):
    if key in {"VT_V", "BVDSS_V"} and "criterion_A" in result:
        return f"|ID| = {result['criterion_A']:g} A/µm"
    if key == "Idlin_A" and result.get("Idlin_Vgs_V") is not None:
        return f"VGS = {result['Idlin_Vgs_V']:g} V, VDS = {result.get('Idlin_Vds_V', 0):g} V"
    if key in {"Ion_A", "Ioff_A"} and f"{key[:-2]}_Vgs_V" in result:
        return f"VGS = {result[key[:-2] + '_Vgs_V']:g} V"
    if key in {"VT_lin_V", "SS_mV_dec", "gm_max_S", "beta_A_V2"} and "Vds_V" in result:
        return f"VDS = {result['Vds_V']:g} V"
    return ""


def directives(deck: str, names=("check", "measure")):
    """(name, args, opts) of the deck's `#| @check` / `#| @measure` notes, in deck order."""
    found = []
    for line in deck.splitlines():
        if not line.startswith("#| @"):
            continue
        try:
            first, *tokens = shlex.split(line[3:])
        except ValueError:
            continue
        name = first[1:]
        if name not in names:
            continue
        args, opts = [], {}
        for token in tokens:
            key, separator, value = token.partition("=")
            if separator and re.fullmatch(r"[a-z]+", key) and not token.startswith("{"):
                opts[key] = value
            else:
                args.append(token)
        found.append((name, args, opts))
    return found


def find_file(case_dir: Path, name: str) -> Path:
    """A case file by relative path, or by a unique file name anywhere in the case."""
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("Use a file path relative to the case folder.")
    target = (case_dir / path).resolve()
    if target.is_relative_to(case_dir.resolve()) and target.is_file():
        return target
    if len(path.parts) == 1:
        matches = sorted(item for item in case_dir.rglob(path.name) if item.is_file())
        if len(matches) == 1:
            return matches[0]
        if matches:
            raise FileNotFoundError(f"{name}: several matches in the case")
    raise FileNotFoundError(f"{name}: not in this case")


def check_row(label, artifact, recipe, opts, find, reference):
    """Evaluate one @check (or scalar @measure) recipe: a Row with value, reference and deviation.

    find(artifact) -> Path; reference(opts) -> (value or None, source text)."""
    from measurements import SCALAR_INDEX, Measurement, evaluate

    spec = Measurement.from_dict(json.loads(recipe))
    if spec.kind not in SCALAR_INDEX:
        raise ValueError("Use a scalar measurement recipe.")
    _, rows = evaluate(spec, find(artifact))
    values = [row[SCALAR_INDEX[spec.kind]] for row in rows
              if isinstance(row[SCALAR_INDEX[spec.kind]], (int, float))]
    factor = float(opts.get("factor", "1"))
    simulated = values[0] * factor if len(values) == 1 and isfinite(values[0]) else None
    value, source = reference(opts)
    agree, close = (float(item) for item in opts.get("tol", "0.1,0.25").split(","))
    row = Row("", label, simulated, opts.get("unit", ""), reference=value, source=source)
    if simulated is not None and value not in (None, 0):
        ratio = (simulated - value) / abs(value)
        row.deviation = f"{ratio:+.1%}"
        row.assessment = "agrees" if abs(ratio) <= agree else "close" if abs(ratio) <= close else "differs"
    elif simulated is None:
        row.assessment = str(rows[0][-1]) if rows else "no value"
    return row


def reference_value(deck_dir: Path, opts, cache=None):
    """(value, source) of a check's nominal= or ref=REF#id, read relative to the deck folder."""
    if "nominal" in opts:
        return float(opts["nominal"]), "Nominal (deck notes)"
    if "ref" not in opts:
        return None, ""
    from project_report import ProjectReportRenderer, provenance_style

    filename, _, key = opts["ref"].partition("#")
    path = (deck_dir / filename).resolve()
    if not path.is_relative_to(deck_dir.resolve()) or not path.is_file():
        raise FileNotFoundError(f"{filename}: no reference file beside the deck")
    cache = {} if cache is None else cache
    if path not in cache:
        cache[path] = json.loads(path.read_text(encoding="utf-8"))
    data = cache[path]
    item = next((entry for entry in data.get("items", []) if entry["id"] == key), None)
    if item is None or "value" not in item:
        raise ValueError(f"{path.name} has no scalar reference {key!r}")
    label = provenance_style(item.get("provenance", ""))["label"]
    return float(item["value"]), f"{label}: {ProjectReportRenderer.citation(item, data.get('sources', {}))}"


def deck_rows(deck: str, case_dir: Path, deck_dir: Path | None, device: str | None) -> list[Row]:
    """The deck's @check and scalar @measure notes that apply to this case, evaluated on its files."""
    from measurements import SCALAR_INDEX

    rows, cache = [], {}
    case_dir = Path(case_dir)
    for name, args, opts in directives(deck):
        devices = [item for item in opts.get("device", "").split(",") if item]
        if devices and device not in devices:
            continue
        if name == "check":
            if len(args) != 3:
                continue
            label, artifact, recipe = args
        else:
            if len(args) != 2:
                continue
            artifact, recipe = args
            try:
                kind = json.loads(recipe)["kind"]
            except (ValueError, KeyError, TypeError):
                continue
            if kind not in SCALAR_INDEX:
                continue
            label = opts.get("title", f"{kind} · {artifact}")
        group = "Deck checks" if name == "check" else "Deck measurements"
        try:
            row = check_row(label, artifact, recipe, opts, lambda item: find_file(case_dir, item),
                            lambda o: reference_value(deck_dir, o, cache) if deck_dir else (None, ""))
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, ImportError) as error:
            row = Row("", label, None, opts.get("unit", ""), assessment=str(error))
        row.group = group
        row.detail = artifact
        rows.append(row)
    return rows


def case_rows(case_dir: Path, deck_path: Path | None, deck_dir: Path | None, device: str | None) -> list[Row]:
    """Everything the pane shows for one case: the deck's checks first, then each electrical test."""
    rows = []
    if deck_path is not None and deck_path.is_file():
        rows += deck_rows(deck_path.read_text(encoding="utf-8", errors="replace"), case_dir, deck_dir, device)
    return rows + electrical_rows(case_dir)


def format_value(value):
    if value is None:
        return "—"
    return f"{value:.4g}" if isinstance(value, float) else str(value)
