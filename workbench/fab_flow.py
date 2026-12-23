"""A SUPREM4 process deck as notebook cells, and the node keys of the virtual wafer fab.

The deck file stays the only record of the process. Cells come from the deck itself:

* Without fab markers, a cell ends after each checkpoint (`structure outfile=NAME.str`) together with
  the `#|` report notes that follow it, so the `#| @step NAME.str title="..."` note of a shipped deck
  titles its cell. A checkpoint inside a loop, an etch polygon, or before a `diffuse ... continue`
  is not a boundary (a run cannot be cut there), and a tail holding only `quit` joins the last cell.
* `#%% cell id=NAME title="..."` lines mark cells explicitly. Lines before the first marker form a
  setup cell. `#%% cell off` marks a cell that is turned off; its lines are commented out with `#%> `.
* `#%% variant name=NAME` lines inside a cell give alternative implementations of the step. Lines
  before the first variant marker are shared. The variant whose lines are not commented out is the
  one a plain run uses; the others are commented out with `#%> `, so the file always runs as a deck.

What may vary is written in the flow (`{{factor=default}}` values and variants); which values,
variants and devices a DOE uses is chosen in the GUI (fab_doe).

Every directive is a comment, so the file stays a valid deck that `maskdeck.py render` and
SUPREM4 itself run unchanged; prefixing or unprefixing `#%> ` never changes the line count,
so a wafer's assembled deck has the same line numbers as the file.

Node keys. A wafer's deck is rendered as a plain run renders it (factor values, then mask
cards). Each statement is attributed to its cell through the deck_points line markers, and the
key of a cell is a hash chained from the previous cell's key and the signatures of the cell's
statements that change the simulation state (deck_points.Card.compared, the same test Restart uses
to accept a checkpoint). Wafers with equal keys at a row share that node. Editing a cell changes
the keys of that row and everything after it and no others, unless the edit changes how earlier
cells render: a mask edit that moves maskgrid lines changes the mesh from the first row.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import re
import shlex

import deck_points
from deck_points import cards
import runner
import tcad_paths

NOTE = "#|"
OFF = "#%> "
AS_WRITTEN = "on"      # DOE choice: the cell as the file has it
SKIP = "skip"         # DOE choice: bypass the cell
MARKER = re.compile(r"^#%%\s*(cell|variant)\b(.*)$")
SLUG = re.compile(r"[^A-Za-z0-9_]+")
STEP_NOTE = re.compile(r"^#\|\s*@step\s+(\S+)(.*)$")
HEADING = re.compile(r"^#\|\s*#+\s*(.+?)\s*$")
END_COMMANDS = {"quit", "exit", "bye", "logout", "end"}
KEY_VERSION = "fab-1"


def is_off(line: str) -> bool:
    return line.startswith(OFF) or line.rstrip("\r\n") == OFF.rstrip()


def comment_out(line: str) -> str:
    if is_off(line):
        return line
    body, newline = _split_newline(line)
    return (OFF + body if body else OFF.rstrip()) + newline


def comment_in(line: str) -> str:
    if not is_off(line):
        return line
    body, newline = _split_newline(line)
    return body[len(OFF):] + newline if body.startswith(OFF) else newline


def _split_newline(line: str) -> tuple[str, str]:
    body = line.rstrip("\r\n")
    return body, line[len(body):]


def marker_params(text: str) -> tuple[dict[str, str], set[str]]:
    """key=value pairs and bare flags of a `#%%` marker (values may be quoted)."""
    try:
        words = shlex.split(text, comments=False, posix=True)
    except ValueError as error:
        raise ValueError(f"Cannot read the fab marker `{text.strip()}`: {error}")
    params, flags = {}, set()
    for word in words:
        key, sep, value = word.partition("=")
        if sep:
            params[key.casefold()] = value
        else:
            flags.add(word.casefold())
    return params, flags


def quote(value: str) -> str:
    """A marker value that marker_params (shlex, POSIX rules) reads back unchanged."""
    if re.fullmatch(r"[A-Za-z0-9_.+-]+", value):
        return value
    return '"' + re.sub(r'([\\"])', r"\\\1", value) + '"'


@dataclass
class Variant:
    name: str
    start: int            # line index of its marker
    end: int              # first line after its body
    active: bool = False  # its lines are not commented out


@dataclass
class Cell:
    index: int
    id: str
    title: str
    start: int            # [start, end) line indexes of the file
    end: int
    explicit: bool = False
    off: bool = False
    checkpoint: str | None = None
    variants: list[Variant] = field(default_factory=list)
    factors: list[str] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)   # state and structure commands, in order
    problems: list[str] = field(default_factory=list)

    @property
    def active_variant(self) -> str | None:
        return next((v.name for v in self.variants if v.active), None)

    def summary(self) -> dict:
        return {"index": self.index, "id": self.id, "title": self.title, "first": self.start + 1,
                "last": self.end, "explicit": self.explicit, "off": self.off, "checkpoint": self.checkpoint,
                "variants": [v.name for v in self.variants], "active_variant": self.active_variant,
                "factors": self.factors, "commands": self.commands, "problems": self.problems}


@dataclass
class Flow:
    lines: list[str]      # the file's lines with their line ends
    cells: list[Cell]
    explicit: bool
    factors: dict[str, str]    # every {{factor=default}} of the flow
    problems: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "".join(self.lines)

    def cell(self, cell_id: str) -> Cell:
        for cell in self.cells:
            if cell.id == cell_id:
                return cell
        raise KeyError(f"The flow has no cell `{cell_id}`.")

    def cell_text(self, cell: Cell) -> str:
        return "".join(self.lines[cell.start:cell.end])

    def body(self, cell: Cell) -> str:
        """The lines of a cell without its `#%% cell` marker: what the cell editor edits."""
        return "".join(self.lines[cell.start + cell.explicit:cell.end])

    def summary(self) -> dict:
        return {"explicit": self.explicit, "factors": self.factors, "problems": self.problems,
                "cells": [{**cell.summary(), "text": self.cell_text(cell), "body": self.body(cell),
                           "body_first": cell.start + cell.explicit + 1,
                           "variant_bodies": {v.name: self.variant_body(v) for v in cell.variants}}
                          for cell in self.cells]}

    def variant_body(self, variant: Variant) -> str:
        """A variant's lines as it runs when chosen (without the `#%> ` of an inactive variant)."""
        return "".join(comment_in(line) for line in self.lines[variant.start + 1:variant.end])


# ---- parsing

def _cut_points(statements) -> set[int]:
    """Indexes of statements after which a run may be cut (not in a loop, polygon, or continue chain)."""
    legal, depth, polygon = set(), 0, False
    for index, card in enumerate(statements):
        words = set(card.signature.split())
        if card.command in {"for", "foreach"}:
            depth += 1
        elif card.command == "end":
            depth = max(0, depth - 1)
        elif card.command == "etch":
            polygon = bool(words & {"start", "continue"}) or (polygon and "done" not in words)
        if depth or polygon:
            continue
        following = next((c for c in statements[index + 1:] if c.compared), None)
        if following is not None and following.command == "diffuse" and deck_points.continues(following):
            continue
        legal.add(index)
    return legal


def _statements(lines: list[str]):
    """The deck's statements (deck_points.cards), with line indexes equal to the file's."""
    return cards("".join(lines))[1]


def _implicit_bounds(lines: list[str], statements) -> list[int]:
    """Start line indexes of the cells of a deck without markers."""
    legal = _cut_points(statements)
    starts = [0]
    for index, card in enumerate(statements):
        name = card.output
        if not name or not name.lower().endswith(".str") or index not in legal:
            continue
        end = card.end
        while end < len(lines) and (not lines[end].strip() or lines[end].lstrip().startswith(NOTE)):
            end += 1
        if end < len(lines) and end > starts[-1]:
            starts.append(end)
    # A tail with nothing but quit joins the last cell; a cell holding only saves joins the one before.
    merged = [starts[0]]
    for i, start in enumerate(starts[1:], 1):
        stop = starts[i + 1] if i + 1 < len(starts) else len(lines)
        inside = [c for c in statements if start <= c.start < stop]
        tail = i == len(starts) - 1
        if not inside or (tail and all(c.command in END_COMMANDS for c in inside)) or all(
                c.command == "structure" and not c.compared for c in inside):
            continue
        merged.append(start)
    return merged


def _explicit_bounds(lines: list[str]) -> list[tuple[int, dict, set]]:
    found = []
    for index, line in enumerate(lines):
        match = MARKER.match(line.rstrip("\r\n"))
        if match and match[1] == "cell":
            found.append((index, *marker_params(match[2])))
    return found


def _title(lines: list[str], cell: Cell, statements) -> str:
    notes = [line.rstrip("\r\n") for line in lines[cell.start:cell.end] if line.lstrip().startswith(NOTE)]
    steps = []
    for note in notes:
        match = STEP_NOTE.match(note.strip())
        if match:
            params, _ = marker_params(match[2])
            steps.append((match[1], params.get("title", "")))
    for name, title in steps:
        if title and cell.checkpoint and name == cell.checkpoint:
            return title
    if steps and steps[0][1]:
        return steps[0][1]
    for note in notes:
        match = HEADING.match(note.strip())
        if match:
            return match[1]
    for line in lines[cell.start:cell.end]:
        text = line.strip()
        if text.startswith("#") and not text.startswith(("#|", "#%", "#@@")) and text.lstrip("#").strip():
            return text.lstrip("#").strip()
    return ", ".join(dict.fromkeys(cell.commands)) or f"Cell {cell.index + 1}"


def _variants(lines: list[str], cell: Cell) -> list[str]:
    problems = []
    markers = []
    for index in range(cell.start, cell.end):
        match = MARKER.match(lines[index].rstrip("\r\n"))
        if match and match[1] == "variant":
            params, _ = marker_params(match[2])
            name = params.get("name", "")
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) or name in {SKIP, AS_WRITTEN}:
                problems.append(f"Line {index + 1}: give each variant a name of letters, digits and "
                                f"underscores (`{SKIP}` and `{AS_WRITTEN}` are DOE choices).")
                name = f"variant{len(markers) + 1}"
            markers.append((index, name))
    for k, (index, name) in enumerate(markers):
        end = markers[k + 1][0] if k + 1 < len(markers) else cell.end
        body = [line for line in lines[index + 1:end] if line.strip()]
        active = any(not is_off(line) for line in body) if not cell.off else (k == 0)
        cell.variants.append(Variant(name, index, end, active))
    names = [v.name for v in cell.variants]
    if len(set(names)) != len(names):
        problems.append(f"Cell `{cell.id}` names a variant twice.")
    if cell.variants and not cell.off and sum(v.active for v in cell.variants) != 1:
        problems.append(f"Cell `{cell.id}`: exactly one variant must be active (not commented out with "
                        f"`{OFF.strip()}`); found {sum(v.active for v in cell.variants)}.")
    return problems


def parse(text: str) -> Flow:
    lines = text.splitlines(keepends=True)
    statements = _statements(lines)
    marks = _explicit_bounds(lines)
    explicit = bool(marks)
    flow_problems = []
    if explicit:
        bounds = [(index, params, flags, True) for index, params, flags in marks]
        if any(line.strip() for line in lines[:marks[0][0]]):
            bounds.insert(0, (0, {"id": "setup", "title": "Setup"}, set(), False))
    else:
        bounds = [(start, {}, set(), False) for start in _implicit_bounds(lines, statements)]
    legal = _cut_points(statements)
    cells: list[Cell] = []
    used: set[str] = set()
    for k, (start, params, flags, is_explicit) in enumerate(bounds):
        end = bounds[k + 1][0] if k + 1 < len(bounds) else len(lines)
        cell = Cell(k, "", "", start, end, explicit=is_explicit, off="off" in flags)
        inside = [c for c in statements if start <= c.start < end]
        cell.commands = [c.command for c in inside if c.kind in {"state", "structure"} and c.compared]
        saves = [c.output for c in inside if c.output and c.output.lower().endswith(".str")]
        cell.checkpoint = saves[-1] if saves else None
        body = "".join(line for line in lines[start:end] if not line.lstrip().startswith(NOTE))
        cell.factors = list(dict.fromkeys(m[1] for m in runner.FACTOR.finditer(body)))
        base = params.get("id") or (Path(cell.checkpoint).stem if cell.checkpoint else f"cell{k + 1}")
        base = SLUG.sub("_", base).strip("_") or f"cell{k + 1}"
        cell.id, n = base, 2
        while cell.id in used:
            cell.id, n = f"{base}_{n}", n + 1
        used.add(cell.id)
        cell.problems += _variants(lines, cell)
        cell.title = params.get("title") or _title(lines, cell, statements)
        if cell.off:
            live = [line for line in lines[start + 1:end]
                    if line.strip() and not is_off(line) and not MARKER.match(line.rstrip("\r\n"))]
            if live:
                cell.problems.append(f"Cell `{cell.id}` is off but line {start + 1 + lines[start + 1:end].index(live[0]) + 1} "
                                     f"is not commented out with `{OFF.strip()}`.")
        if is_explicit and k > 0:
            before = [i for i, c in enumerate(statements) if c.start < start]
            if before and before[-1] not in legal:
                cell.problems.append(f"Cell `{cell.id}` starts inside a loop, an etch polygon or a "
                                     "`diffuse ... continue` sequence: the run cannot be cut or split there.")
        cells.append(cell)
    try:
        factors = runner.factors(text)
    except ValueError as error:
        factors = {}
        flow_problems.append(str(error))
    return Flow(lines, cells, explicit, factors, flow_problems)


# ---- writing

def to_text(flow: Flow, *, explicit: bool | None = None) -> str:
    """The deck of `flow`. Unchanged cells of an implicit deck give back the file byte for byte;
    `explicit=True` writes a `#%% cell` marker before every cell that has none."""
    explicit = flow.explicit if explicit is None else explicit
    out = []
    for cell in flow.cells:
        body = flow.lines[cell.start:cell.end]
        if explicit and not cell.explicit:
            flags = " off" if cell.off else ""
            out.append(f"#%% cell id={quote(cell.id)} title={quote(cell.title)}{flags}\n")
        out.extend(body)
    return "".join(out)


# ---- editing (the wafer fab page): each operation takes the deck text and gives the new text

def _lines(body: str) -> list[str]:
    """Lines of an edited body, the last one ended, so cells can be put side by side."""
    lines = body.splitlines(keepends=True)
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += "\n"
    return lines


def _explicit(text: str, *, cell_id: str | None = None, at: int | None = None) -> Flow:
    """The flow with `#%% cell` markers where an edit needs them: on every cell of a deck without
    markers, and on the setup lines above the first marker when the edit moves or changes them,
    or puts a cell before them (insert, move, rename and off need markers)."""
    flow = parse(text)
    first = flow.cells[0] if flow.cells else None
    unmarked_setup = first is not None and not first.explicit
    if not flow.explicit or (unmarked_setup and (cell_id == first.id or at == 0)):
        flow = parse(to_text(flow, explicit=True))
    return flow


def _join(flow: Flow, parts: list[list[str]]) -> str:
    return "".join(line for part in parts for line in part)


def _cells(flow: Flow) -> list[list[str]]:
    parts = [flow.lines[cell.start:cell.end] for cell in flow.cells]
    for part in parts[:-1]:
        if part and not part[-1].endswith(("\n", "\r")):
            part[-1] += "\n"
    return parts


def replace_cell(text: str, cell_id: str, body: str) -> str:
    """Replace the body of a cell (its marker line, if any, stays)."""
    flow = parse(text)
    cell = flow.cell(cell_id)
    parts = _cells(flow)
    head = parts[cell.index][:1] if cell.explicit else []
    parts[cell.index] = head + _lines(body)
    return _join(flow, parts)


def delete_cell(text: str, cell_id: str) -> str:
    flow = parse(text)
    cell = flow.cell(cell_id)
    parts = _cells(flow)
    del parts[cell.index]
    return _join(flow, parts)


def new_cell_id(flow: Flow, title: str) -> str:
    base = SLUG.sub("_", title.strip().lower()).strip("_")[:24] or "step"
    if not re.match(r"[A-Za-z_]", base):
        base = "c_" + base
    used = {cell.id for cell in flow.cells}
    name, n = base, 2
    while name in used:
        name, n = f"{base}_{n}", n + 1
    return name


def insert_cell(text: str, at: int, body: str, title: str) -> tuple[str, str]:
    """Insert a cell before cell `at` (at the end when `at` is the cell count); gives (text, its id).
    A deck without markers gets a `#%% cell` marker on every cell first, so the new cell stays one."""
    flow = _explicit(text, at=at)
    if not 0 <= at <= len(flow.cells):
        raise ValueError("No such place in the recipe.")
    title = " ".join(title.split()) or "New step"
    cell_id = new_cell_id(flow, title)
    parts = _cells(flow)
    if parts and parts[-1] and not parts[-1][-1].endswith(("\n", "\r")):
        parts[-1][-1] += "\n"
    parts.insert(at, [f"#%% cell id={quote(cell_id)} title={quote(title)}\n", *_lines(body)])
    return _join(flow, parts), cell_id


def move_cell(text: str, cell_id: str, to: int) -> str:
    """Move a cell so that it becomes cell number `to` (0-based)."""
    flow = _explicit(text, cell_id=cell_id, at=to)
    cell = flow.cell(cell_id)
    if not 0 <= to < len(flow.cells):
        raise ValueError("No such place in the recipe.")
    parts = _cells(flow)
    if parts and parts[-1] and not parts[-1][-1].endswith(("\n", "\r")):
        parts[-1][-1] += "\n"
    part = parts.pop(cell.index)
    parts.insert(to, part)
    return _join(flow, parts)


MARKER_WORD = re.compile(r"""(?:[^\s"']+|"(?:\\.|[^"\\])*"|'[^']*')+""")


def _set_marker(line: str, *, title: str | None = None, off: bool | None = None) -> str:
    """A `#%% cell` line with a new title or off flag; its other words stay as written."""
    body, newline = _split_newline(line)
    match = MARKER.match(body)
    words = MARKER_WORD.findall(match[2])
    if title is not None:
        words = [w for w in words if not w.casefold().startswith("title=")]
        words.insert(1 if words and words[0].casefold().startswith("id=") else 0, f"title={quote(title)}")
    if off is not None:
        words = [w for w in words if w.casefold() != "off"] + (["off"] if off else [])
    return "#%% cell " + " ".join(words) + (newline or "\n")


def rename_cell(text: str, cell_id: str, title: str) -> str:
    title = " ".join(title.split())
    if not title:
        raise ValueError("Give the cell a title.")
    flow = _explicit(text, cell_id=cell_id)
    cell = flow.cell(cell_id)
    lines = list(flow.lines)
    lines[cell.start] = _set_marker(lines[cell.start], title=title)
    return "".join(lines)


def set_off(text: str, cell_id: str, off: bool) -> str:
    """Turn a cell off (each of its deck lines gets one more `#%> ` prefix, so lines that were
    already commented out, like the inactive variants, come back unchanged) or on again."""
    flow = _explicit(text, cell_id=cell_id)
    cell = flow.cell(cell_id)
    if cell.off == off:
        return flow.text
    lines = list(flow.lines)
    lines[cell.start] = _set_marker(lines[cell.start], off=off)
    for i in range(cell.start + 1, cell.end):
        line = lines[i]
        if not line.strip() or MARKER.match(line.rstrip("\r\n")):
            continue
        if off:
            body, newline = _split_newline(line)
            lines[i] = OFF + body + newline
        else:
            lines[i] = comment_in(line)
    return "".join(lines)


VARIANT_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _variant_name(name: str) -> str:
    if not VARIANT_NAME.fullmatch(name or "") or name in {SKIP, AS_WRITTEN}:
        raise ValueError("Give the variant a name of letters, digits and underscores "
                         f"(`{SKIP}` and `{AS_WRITTEN}` are DOE choices).")
    return name


def _on_cell(text: str, cell_id: str) -> tuple[Flow, Cell]:
    flow = _explicit(text, cell_id=cell_id)
    cell = flow.cell(cell_id)
    if cell.off:
        raise ValueError(f"Cell `{cell_id}` is off. Turn it on to change its variants.")
    if cell.problems and cell.variants:
        raise ValueError(f"Fix cell `{cell_id}` first: {cell.problems[0]}")
    return flow, cell


def _variant_lines(name: str, body: str, active: bool) -> list[str]:
    lines = [f"#%% variant name={name}\n"]
    for line in _lines(body):
        if MARKER.match(line.rstrip("\r\n")):
            raise ValueError("A variant cannot hold `#%%` marker lines.")
        lines.append(line if active or not line.strip() else comment_out(line))
    return lines


def add_variant(text: str, cell_id: str, name: str, body: str, *, current: str = "base") -> str:
    """Add an inactive variant to a cell. A cell without variants first gets its lines as the
    variant `current` (still the one a plain run uses)."""
    flow, cell = _on_cell(text, cell_id)
    name = _variant_name(name)
    lines = list(flow.lines)
    if not cell.variants:
        current = _variant_name(current)
        if current == name:
            raise ValueError("The two variants need different names.")
        start = cell.start + cell.explicit
        lines[start:start] = [f"#%% variant name={current}\n"]
        flow = parse("".join(lines))
        cell = flow.cell(cell_id)
        lines = list(flow.lines)
    if name in {v.name for v in cell.variants}:
        raise ValueError(f"Cell `{cell_id}` already has a variant `{name}`.")
    end = cell.end
    if end > 0 and lines[end - 1] and not lines[end - 1].endswith(("\n", "\r")):
        lines[end - 1] += "\n"
    lines[end:end] = _variant_lines(name, body, False)
    return "".join(lines)


def edit_variant(text: str, cell_id: str, name: str, body: str) -> str:
    """Replace the lines of a variant (given as they run; an inactive one is written commented out)."""
    flow, cell = _on_cell(text, cell_id)
    variant = next((v for v in cell.variants if v.name == name), None)
    if variant is None:
        raise ValueError(f"Cell `{cell_id}` has no variant `{name}`.")
    lines = list(flow.lines)
    lines[variant.start:variant.end] = _variant_lines(name, body, variant.active)
    return "".join(lines)


def choose_variant(text: str, cell_id: str, name: str) -> str:
    """Make a variant the one a plain run of the deck uses (the others are commented out)."""
    flow, cell = _on_cell(text, cell_id)
    if name not in {v.name for v in cell.variants}:
        raise ValueError(f"Cell `{cell_id}` has no variant `{name}`.")
    lines = list(flow.lines)
    for variant in cell.variants:
        if variant.active == (variant.name == name):
            continue
        for i in range(variant.start + 1, variant.end):
            if lines[i].strip():
                lines[i] = comment_in(lines[i]) if variant.name == name else comment_out(lines[i])
    return "".join(lines)


def delete_variant(text: str, cell_id: str, name: str) -> str:
    """Remove a variant. If it was the active one the first other variant becomes active; when one
    variant is left its marker goes too and the cell is a plain cell again."""
    flow, cell = _on_cell(text, cell_id)
    variant = next((v for v in cell.variants if v.name == name), None)
    if variant is None:
        raise ValueError(f"Cell `{cell_id}` has no variant `{name}`.")
    rest = [v for v in cell.variants if v.name != name]
    if variant.active and rest:
        text = choose_variant(text, cell_id, rest[0].name)
        flow, cell = _on_cell(text, cell_id)
        variant = next(v for v in cell.variants if v.name == name)
    lines = list(flow.lines)
    del lines[variant.start:variant.end]
    text = "".join(lines)
    if len(rest) == 1:
        flow, cell = _on_cell(text, cell_id)
        lines = list(flow.lines)
        del lines[cell.variants[0].start]
        text = "".join(lines)
    return text


EDITS = {"replace", "insert", "delete", "move", "rename", "off", "on", "explicit",
         "variant-add", "variant-edit", "variant-choose", "variant-delete"}


def edit(text: str, op: str, args: dict) -> tuple[str, str | None]:
    """One editing operation of the wafer fab page: (new text, the id of the cell it concerns)."""
    cell_id = args.get("cell")
    if op not in EDITS:
        raise ValueError(f"Unknown edit `{op}`.")
    if op == "explicit":
        return to_text(parse(text), explicit=True), None
    if op == "insert":
        return insert_cell(text, int(args.get("at", 0)), str(args.get("body", "")), str(args.get("title", "")))
    if not isinstance(cell_id, str):
        raise ValueError("Name the cell to edit.")
    if op == "replace":
        return replace_cell(text, cell_id, str(args.get("body", ""))), cell_id
    if op == "delete":
        return delete_cell(text, cell_id), None
    if op == "move":
        return move_cell(text, cell_id, int(args.get("to", 0))), cell_id
    if op == "rename":
        return rename_cell(text, cell_id, str(args.get("title", ""))), cell_id
    if op.startswith("variant-"):
        name = str(args.get("name", ""))
        if op == "variant-add":
            return add_variant(text, cell_id, name, str(args.get("body", "")),
                               current=str(args.get("current") or "base")), cell_id
        if op == "variant-edit":
            return edit_variant(text, cell_id, name, str(args.get("body", ""))), cell_id
        if op == "variant-choose":
            return choose_variant(text, cell_id, name), cell_id
        return delete_variant(text, cell_id, name), cell_id
    return set_off(text, cell_id, op == "off"), cell_id


# ---- wafer decks and node keys

def assemble(flow: Flow, variants: dict[str, str] | None = None) -> str:
    """The deck one wafer runs: each cell with the variant `variants[cell id]` (or "skip" to bypass
    it, or "on" for the cell as written) active. Cells off in the file stay off. Line numbers are
    those of the file."""
    variants = variants or {}
    lines = list(flow.lines)
    for cell in flow.cells:
        choice = variants.get(cell.id)
        if cell.off or choice is None or choice == AS_WRITTEN:
            continue
        if choice == "skip":
            for i in range(cell.start, cell.end):
                if not lines[i].lstrip().startswith(("#", "!")) and lines[i].strip():
                    lines[i] = comment_out(lines[i])
            continue
        if choice not in {v.name for v in cell.variants}:
            raise ValueError(f"Cell `{cell.id}` has no variant `{choice}`.")
        for variant in cell.variants:
            for i in range(variant.start + 1, variant.end):
                if not lines[i].strip():
                    continue
                lines[i] = comment_in(lines[i]) if variant.name == choice else comment_out(lines[i])
    return "".join(lines)


def cell_of_line(flow: Flow) -> list[int]:
    """Cell index of every file line (0-based line index)."""
    owner = [0] * (len(flow.lines) + 1)
    for cell in flow.cells:
        for i in range(cell.start, cell.end):
            owner[i] = cell.index
    return owner


def cell_signatures(flow: Flow, rendered: str) -> list[list[str]]:
    """Signatures of the state-changing statements of a rendered, marked deck, by cell."""
    owner = cell_of_line(flow)
    by_cell: list[list[str]] = [[] for _ in flow.cells]
    for card in cards(rendered)[1]:
        if card.compared and 1 <= card.first <= len(flow.lines):
            by_cell[owner[card.first - 1]].append(card.signature)
    return by_cell


def chain_keys(root: str, signatures: list[list[str]]) -> list[str]:
    keys, key = [], root
    for sigs in signatures:
        key = hashlib.sha256((key + "\n" + "\n".join(sigs)).encode()).hexdigest()
        keys.append(key)
    return keys


def _stat_id(path: Path) -> str:
    try:
        st = path.stat()
        return f"{path.resolve()}:{st.st_size}:{st.st_mtime_ns}"
    except OSError:
        return f"{path}:missing"


def engine_identity() -> str:
    """What identifies the SUPREM4 build and runtime data a run would use: the launcher, and the
    executable and data files it starts, in a source tree (suprem4/build/latest or SUPREM4_BUILD,
    see tools/launch_suprem4.sh) or an installation (PREFIX/share/open-tcad/suprem4, see install.sh).
    A rebuild changes their size or time stamp, so cached nodes of the old build are not reused."""
    launcher = tcad_paths.suprem4()
    parts = [_stat_id(launcher)]
    source = tcad_paths.ROOT / "suprem4"
    build = Path(os.environ.get("SUPREM4_BUILD") or source / "build" / "latest")
    if not build.is_absolute():
        build = source / build
    installed = Path(launcher).resolve().parent.parent / "share" / "open-tcad" / "suprem4"
    for folder, program in ((build, "src/suprem4"), (installed, "bin/suprem4")):
        if not (folder / program).exists():
            continue
        for relative in (program, "data/suprem.uk", "data/modelrc", "data/sup4gs.imp",
                         "data/sup4gs.dam", "data/sup4gs.dual", "data/sup4gs.tilt"):
            parts.append(_stat_id(folder / relative))
    return "\n".join(parts)


def file_digest(path: Path) -> str:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return "missing"


def root_key(deck_path: Path | None, deck_text: str, *, engine: str | None = None,
             environment: dict | None = None, staged: Path | None = None) -> str:
    """The key every wafer's chain starts from: engine build, SUPREM settings and staged input files.
    staged: a case folder of a prepared run; its copies of the input files are hashed instead of the
    deck's, so the key says what that run will read."""
    engine = engine_identity() if engine is None else engine
    environment = tcad_paths.suprem_environment() if environment is None else environment
    inputs = []
    if deck_path is not None:
        for path in sorted(runner.local_suprem_inputs(Path(deck_path), deck_text)):
            source = Path(staged) / Path(path).relative_to(Path(deck_path).parent) if staged else path
            inputs.append(f"{Path(path).name}:{file_digest(source)}")
        for path in sorted(runner.outside_suprem_inputs(Path(deck_path), deck_text)):
            inputs.append(f"{path}:{file_digest(path)}")
    payload = json.dumps([KEY_VERSION, engine, sorted(environment.items()), inputs])
    return hashlib.sha256(payload.encode()).hexdigest()


def wafer_keys(flow: Flow, values: dict, variants: dict[str, str], root: str, *,
               layout: Path | None = None, cache: dict | None = None) -> tuple[list[str], list[list[str]], str]:
    """(node key per cell, signatures per cell, rendered deck) of one wafer.

    `values` holds the factor values and, for a mask deck, "device".
    """
    deck = assemble(flow, variants)
    full = {**flow.factors, **{k: v for k, v in values.items()}}
    rendered, _ = runner.render_case(deck, full, layout, {} if cache is None else cache)
    sigs = cell_signatures(flow, rendered)
    return chain_keys(root, sigs), sigs, rendered
