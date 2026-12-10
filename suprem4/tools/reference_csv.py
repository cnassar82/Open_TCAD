#!/usr/bin/env python3
"""Write CSV copies of an example flow's reference data (maintainer tool).

The reference data of each example flow live in decks/<flow>/reference/<flow>.json (the source of
truth: reports and checks read it). This tool writes the same data as plain CSV files for use in
other programs:

  reference/csv/index.csv    one row per item (curves, profiles and scalar values): id, kind,
                             provenance, label, value, units, conditions and the source (citation,
                             file, page, figure)
  reference/csv/<id>.csv     one file per curve or profile: two columns, x and y, headed with units

    reference_csv.py decks/<flow> [decks/<flow> ...]           write the CSV files
    reference_csv.py --check decks/<flow> [...]                exit 1 if any CSV file is missing or stale

Digitizer specs (reference/digitize_*.json) are not reference data and are skipped.
"""
import argparse
import csv
import io
import json
import sys
from pathlib import Path

INDEX_COLUMNS = ("id", "kind", "provenance", "label", "value", "x_units", "y_units", "points", "file",
                 "conditions", "source", "source_file", "page", "figure", "notes")


def reference_files(flow):
    return sorted(p for p in (flow / "reference").glob("*.json") if not p.name.startswith("digitize"))


def render(rows):
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerows(rows)
    return buffer.getvalue()


def number(value):
    return f"{value:.6g}" if isinstance(value, float) else str(value)


def flow_csv(flow):
    """{relative path: text} of the CSV files for one flow."""
    files, index = {}, [INDEX_COLUMNS]
    for path in reference_files(flow):
        data = json.loads(path.read_text(encoding="utf-8"))
        sources = data.get("sources", {})
        for item in data.get("items", []):
            units = item.get("units") or {}
            if isinstance(units, str):
                units = {"y": units}
            source = item.get("source") or {}
            cited = sources.get(source.get("pdf"), {})
            series = item.get("series")
            name = ""
            if isinstance(series, list) and series:
                name = f"{item['id']}.csv"
                header = (f"x ({units.get('x', '')})", f"y ({units.get('y', '')})")
                files[name] = render([header, *([number(v) for v in point[:2]] for point in series)])
            conditions = ";".join(f"{k}={v}" for k, v in (item.get("conditions") or {}).items())
            notes = "; ".join(str(item[k]) for k in ("alignment", "note", "notes") if item.get(k))
            index.append((item["id"], item.get("kind", ""), item.get("provenance", ""), item.get("label", ""),
                          number(item["value"]) if "value" in item else "", units.get("x", ""), units.get("y", ""),
                          len(series) if isinstance(series, list) else "", name, conditions,
                          cited.get("citation", source.get("pdf", "")), cited.get("file", ""),
                          source.get("page", ""), source.get("figure", ""), notes))
    files["index.csv"] = render(index)
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("flows", nargs="+", type=Path)
    parser.add_argument("--check", action="store_true", help="report missing or stale files; write nothing")
    args = parser.parse_args(argv)
    stale = []
    for flow in args.flows:
        folder = flow / "reference" / "csv"
        wanted = flow_csv(flow)
        present = {p.name for p in folder.glob("*.csv")} if folder.is_dir() else set()
        for name, text in wanted.items():
            target = folder / name
            if target.is_file() and target.read_text(encoding="utf-8") == text:
                continue
            if args.check:
                stale.append(str(target))
            else:
                folder.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
        for name in sorted(present - set(wanted)):
            if args.check:
                stale.append(f"{folder / name} (no longer in the reference data)")
            else:
                (folder / name).unlink()
        if not args.check:
            print(f"{flow}: {len(wanted) - 1} curves and an index in {folder}")
    if stale:
        print("Stale reference CSV files (run suprem4/tools/reference_csv.py on the flow):\n  " + "\n  ".join(stale))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
