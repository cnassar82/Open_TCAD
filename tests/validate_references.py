#!/usr/bin/env python3
"""Validate supported decks/*/reference/<flow>.json files against the Open TCAD reference schema.

Pass --all to also validate unsupported example flows."""

from __future__ import annotations

import json
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
LITERATURE = ROOT / "suprem4/doc/literature.md"
VALID_KINDS = {"profile", "idvg", "idvd", "cv", "vt_vs_l", "gummel", "icvce", "scalar"}
VALID_PROVENANCE = {"measured", "rit_simulation", "ucb_simulation", "simulation", "target", "hand_calc"}
_MANIFEST = json.loads((ROOT / "decks/examples.json").read_text(encoding="utf-8"))
SUPPORTED_FLOWS = tuple(_MANIFEST.get("supported", _MANIFEST.get("examples", [])))
ALL_FLOWS = tuple(_MANIFEST.get("supported", []) + _MANIFEST.get("unsupported", []) or _MANIFEST.get("examples", []))
FLOWS = SUPPORTED_FLOWS


def validate_file(path: Path) -> list[str]:
    errors: list[str] = []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return [f"{path}: root must be an object"]
    sources = data.get("sources")
    if not isinstance(sources, dict) or not sources:
        errors.append(f"{path}: missing or empty 'sources' dict")
    else:
        for sid, meta in sources.items():
            # 'file': a document shipped in git (process_flows/); 'literature': a published source that
            # does not ship, listed (by its local file name) in suprem4/doc/literature.md
            if not isinstance(meta, dict) or not meta.get("citation") or not (meta.get("file") or meta.get("literature")):
                errors.append(f"{path}: source '{sid}' needs 'citation' and 'file' or 'literature'")
            elif meta.get("file") and not (ROOT / meta["file"]).is_file():
                errors.append(f"{path}: source '{sid}' file missing: {meta['file']}")
            elif meta.get("literature") and meta["literature"] not in LITERATURE.read_text(encoding="utf-8"):
                errors.append(f"{path}: source '{sid}' literature {meta['literature']!r} is not listed in "
                              f"{LITERATURE.relative_to(ROOT)}")

    items = data.get("items")
    if not isinstance(items, list) or not items:
        errors.append(f"{path}: missing or empty 'items' list")
        return errors

    seen_ids: set[str] = set()
    for idx, item in enumerate(items):
        iid = item.get("id")
        if not iid or not isinstance(iid, str):
            errors.append(f"{path}: item[{idx}] missing string 'id'")
            continue
        if iid in seen_ids:
            errors.append(f"{path}: duplicate item id '{iid}'")
        seen_ids.add(iid)
        kind = item.get("kind")
        if kind not in VALID_KINDS:
            errors.append(f"{path}: item '{iid}' invalid kind {kind!r}")
        prov = item.get("provenance")
        if prov not in VALID_PROVENANCE:
            errors.append(f"{path}: item '{iid}' invalid provenance {prov!r}")
        src = item.get("source")
        if not isinstance(src, dict) or src.get("pdf") not in (sources or {}):
            errors.append(f"{path}: item '{iid}' source.pdf not in sources")
        if kind == "scalar":
            if "value" not in item:
                errors.append(f"{path}: scalar item '{iid}' missing 'value'")
        else:
            series = item.get("series")
            if not isinstance(series, list) or not series:
                errors.append(f"{path}: non-scalar item '{iid}' missing non-empty 'series'")
    return errors


def validate_report_notes(flow: str) -> list[str]:
    """The report notes (#| @...) of a deck may only name its own devices and items of existing reference files."""
    folder, errors, items = ROOT / "decks" / flow, [], {}
    devices = set(json.loads((folder / "layout" / "devices.json").read_text(encoding="utf-8"))["devices"])
    for number, text in enumerate((folder / "process.in").read_text(encoding="utf-8").splitlines(), 1):
        if not (text.startswith("#|") and "@" in text):
            continue
        where = f"decks/{flow}/process.in:{number}"
        for name in (m.group(1).split(",") if (m := re.search(r"\bdevice=(\S+)", text)) else []):
            if name not in devices:
                errors.append(f"{where}: device '{name}' is not in layout/devices.json")
        if m := re.search(r"\bref=([^\s#]+)#(\S+)", text):
            path = folder / m.group(1)
            if path not in items:
                items[path] = {i["id"] for i in json.loads(path.read_text(encoding="utf-8"))["items"]} if path.is_file() else None
            if items[path] is None:
                errors.append(f"{where}: no reference file {m.group(1)}")
            else:
                errors += [f"{where}: no reference item '{i}'" for i in m.group(2).split(",") if i not in items[path]]
    return errors


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    flows = ALL_FLOWS if "--all" in args else SUPPORTED_FLOWS
    total_items = 0
    all_errors: list[str] = []
    for flow in flows:
        path = ROOT / "decks" / flow / "reference" / f"{flow}.json"
        if not path.is_file():
            all_errors.append(f"Missing reference file: {path.relative_to(ROOT)}")
            continue
        errs = validate_file(path)
        all_errors.extend(errs + validate_report_notes(flow))
        if not errs:
            n = len(json.loads(path.read_text(encoding="utf-8"))["items"])
            total_items += n
            print(f"  ok    {path.relative_to(ROOT)} ({n} items)")
    # The CSV copies (reference/csv) must match the JSON: suprem4/tools/reference_csv.py writes them.
    sys.path.insert(0, str(ROOT / "suprem4" / "tools"))
    from reference_csv import flow_csv
    for flow in flows:
        folder = ROOT / "decks" / flow / "reference" / "csv"
        wanted = flow_csv(ROOT / "decks" / flow)
        present = {p.name for p in folder.glob("*.csv")} if folder.is_dir() else set()
        for name, text in wanted.items():
            target = folder / name
            if not target.is_file() or target.read_text(encoding="utf-8") != text:
                all_errors.append(f"Stale or missing {target.relative_to(ROOT)}: run suprem4/tools/reference_csv.py decks/{flow}")
        for name in sorted(present - set(wanted)):
            all_errors.append(f"{(folder / name).relative_to(ROOT)} is not in the reference data: run suprem4/tools/reference_csv.py decks/{flow}")
    if all_errors:
        for e in all_errors:
            print(f"  FAIL  {e}", file=sys.stderr)
        return 1
    scope = "all" if "--all" in args else "supported"
    print(f"PASS reference schema validation: {len(flows)} {scope} flows, {total_items} items, CSV copies current, report notes name existing devices and items.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
