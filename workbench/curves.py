"""Read numeric CSV, TSV, tab/whitespace-delimited text tables, and Genius gnuplot tables."""

import csv
import math
import re


def _trim_trailing_empty(row):
    out = list(row)
    while out and not out[-1].strip():
        out.pop()
    return out


def _parse_numeric_row(row):
    """Parse a sequence of cells as floats (empty -> NaN); return None if not a numeric row."""
    if len(row) < 2:
        return None
    values = []
    numeric_count = 0
    for cell in row:
        text = cell.strip()
        if not text:
            values.append(math.nan)
        else:
            try:
                values.append(float(text))
                numeric_count += 1
            except ValueError:
                return None
    return tuple(values) if numeric_count >= 1 else None


def _looks_like_units(row):
    """True when every non-empty cell looks like a unit row under a column-name header."""
    non_empty = [c.strip() for c in row if c.strip()]
    if not non_empty:
        return False
    return all(
        (c.startswith("(") and c.endswith(")"))
        or (c.startswith("[") and c.endswith("]"))
        for c in non_empty
    )


def _detect_delimiter(path, lines):
    """Detect tab, comma, semicolon, or whitespace (None) from file content and suffix."""
    sample = [ln for ln in lines if ln.strip() and not ln.lstrip().startswith("#")]
    suffix = path.suffix.lower()
    if sample:
        tail = sample[-min(len(sample), 25):]
        for delim in ("\t", ",", ";"):
            if any(delim in ln for ln in tail):
                parsed = [next(csv.reader([ln], delimiter=delim)) for ln in tail if delim in ln]
                if any(_parse_numeric_row(_trim_trailing_empty(r)) is not None for r in parsed):
                    return delim
        # Fallback if all rows are headers or unusual: prefer tab/comma if consistently present
        if any("\t" in ln for ln in tail):
            return "\t"
    if suffix == ".tsv":
        return "\t"
    if suffix == ".csv":
        return ","
    return None


def _split_line(line, delim):
    if delim is None:
        return line.split()
    return next(csv.reader([line], delimiter=delim))


def read_table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        raw_lines = stream.read().splitlines()

    genius_columns = []
    comment_lines = []
    for line in raw_lines:
        if line.lstrip().startswith("#"):
            variable = re.match(r"\s*#\s*\t(\d+)\t(.+)", line)
            if variable:
                genius_columns.append(variable[2].strip())
            else:
                body = line.lstrip()[1:].strip()
                if body:
                    comment_lines.append(body)

    delim = _detect_delimiter(path, raw_lines)

    if delim is not None:
        data_lines = [ln for ln in raw_lines if ln.strip() and not ln.lstrip().startswith("#")]
        rows = list(csv.reader(data_lines, delimiter=delim))
    else:
        rows = [ln.split() for ln in raw_lines if ln.strip() and not ln.lstrip().startswith("#")]

    columns = []
    header_rows = []
    data = []

    for raw_row in rows:
        if not any(cell.strip() for cell in raw_row):
            continue
        if not data:
            trimmed = _trim_trailing_empty(raw_row)
            # Check if trailing empty cells are real columns matching the last header row or Genius vars
            candidate_row = raw_row
            if genius_columns and len(raw_row) >= len(genius_columns) and all(not c.strip() for c in raw_row[len(genius_columns):]):
                candidate_row = raw_row[:len(genius_columns)]
            elif header_rows and len(raw_row) == len(header_rows[-1]):
                candidate_row = raw_row
            else:
                candidate_row = trimmed

            values = _parse_numeric_row(candidate_row)
            if values is None:
                if trimmed:
                    header_rows.append([cell.strip() for cell in trimmed])
                continue

            ncols = len(values)
            if len(genius_columns) == ncols:
                columns = list(genius_columns)
            else:
                match_idx = None
                for idx in range(len(header_rows) - 1, -1, -1):
                    if len(header_rows[idx]) == ncols:
                        match_idx = idx
                        break
                if match_idx is not None:
                    hdr = header_rows[match_idx]
                    if match_idx > 0 and len(header_rows[match_idx - 1]) == ncols and _looks_like_units(hdr):
                        prev = header_rows[match_idx - 1]
                        columns = [f"{n} {u}".strip() for n, u in zip(prev, hdr)]
                    else:
                        columns = hdr
                else:
                    # Check #-commented header lines (e.g. "# Depth (um)\tBoron (cm-3)")
                    for cl in reversed(comment_lines):
                        cand = [c.strip() for c in _trim_trailing_empty(_split_line(cl, delim))]
                        if len(cand) == ncols:
                            columns = cand
                            break
                    if not columns:
                        columns = [f"Column {i}" for i in range(1, ncols + 1)]
            data.append(values)
        else:
            ncols = len(columns)
            row = raw_row
            if len(row) > ncols and all(not c.strip() for c in row[ncols:]):
                row = row[:ncols]
            values = _parse_numeric_row(row)
            if values is None:
                raise ValueError(f"Non-numeric table row in {path.name}.")
            if len(values) != ncols:
                raise ValueError(f"Inconsistent column count in {path.name}.")
            data.append(values)

    if len(columns) < 2 or not data:
        raise ValueError(f"{path.name} needs at least two numeric columns and one row.")
    return columns, list(zip(*data))
