"""Create a workbench project folder.

A project is the folder layout the workbench expects for a process flow:

    <name>/process.in            the SUPREM4 process deck (its #| notes make the report)
    <name>/layout/<file>.gds     the mask layout, copied in, with its KLayout .lyp if one sits beside it
    <name>/layout/devices.json   the devices: a GDS cell and a cut line each (filled in with Devices)
    <name>/genius/               per-device Genius files, genius/<device>.inp

Without a GDS file the project is a plain process deck with an empty genius/ folder. With one, the
deck starts with a `mask` card for every layer drawn in the GDS (named from the .lyp when there is
one), `maskgrid` for the X mesh, and one masked implant as an example of a mask step.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import xml.etree.ElementTree as ElementTree

import device_deck

DECK = "process.in"
LAYOUT = "layout"
DEVICES = "devices.json"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
MASK_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")


def gds_layers(gds: Path) -> list[tuple[int, int]]:
    """The (layer, datatype) pairs drawn in any cell of a GDS file (polygons and paths)."""
    import gdstk

    library = gdstk.read_gds(str(gds), unit=1e-6)
    pairs = set()
    for cell in library.cells:
        pairs.update((p.layer, p.datatype) for p in cell.polygons)
        for path in cell.paths:
            pairs.update(zip(path.layers, path.datatypes))
    return sorted(pairs)


def lyp_names(lyp: Path) -> dict[tuple[int, int], str]:
    """Layer names from a KLayout layer properties file: the first word of each entry's name."""
    names = {}
    try:
        root = ElementTree.parse(lyp).getroot()
    except (OSError, ElementTree.ParseError):
        return names
    for entry in root.iter("properties"):
        source = re.match(r"\s*(\d+)/(\d+)", entry.findtext("source") or "")
        words = (entry.findtext("name") or "").split()
        if source and words and MASK_NAME.fullmatch(words[0]):
            names.setdefault((int(source[1]), int(source[2])), words[0].upper())
    return names


def mask_names(pairs, names=None) -> dict[tuple[int, int], str]:
    """A unique mask name per GDS layer: the .lyp name, else L<layer> (L<layer>_<datatype>)."""
    names, result, used = names or {}, {}, set()
    for layer, datatype in pairs:
        name = names.get((layer, datatype)) or (f"L{layer}" if datatype == 0 else f"L{layer}_{datatype}")
        base, count = name, 2
        while name in used:
            name, count = f"{base}_{count}", count + 1
        used.add(name)
        result[layer, datatype] = name
    return result


def starter_deck(title: str, masks: dict[tuple[int, int], str] | None = None, gds_name: str = "") -> str:
    """A small runnable process deck; with masks, a mask deck for the project's layout."""
    lines = [f"#| # {title}", f"#| Process flow of the {title} project."]
    if masks:
        lines += [f"#| Masks come from `layout/{gds_name}`; each device in `layout/devices.json` is a GDS cell "
                  "and a cut line, and runs as its own case.", "",
                  "option quiet", "",
                  f"# Mask layers drawn in {gds_name} (GDS layer/datatype). Rename them as you like, and add",
                  "# edge.spac=<um> to the layers whose edges need X mesh lines (active area, gate).",
                  *(f"mask name={name} gds={layer}/{datatype}" for (layer, datatype), name in masks.items()),
                  "# X mesh from the device's cut: tagged lines left and right at its ends, plus mask edge lines.",
                  "maskgrid spac=0.1"]
    else:
        lines += ["", "option quiet", "",
                  "line x loc=0.0 spac=0.1 tag=left",
                  "line x loc=1.0 spac=0.05",
                  "line x loc=2.0 spac=0.05",
                  "line x loc=3.0 spac=0.1 tag=right"]
    lines += ["line y loc=0.0 spac=0.02 tag=top",
              "line y loc=1.0 spac=0.1",
              "line y loc=10.0 spac=1.0 tag=bottom",
              "region silicon xlo=left xhi=right ylo=top yhi=bottom",
              "boundary exposed xlo=left xhi=right ylo=top yhi=top",
              "boundary backside xlo=left xhi=right ylo=bottom yhi=bottom",
              "initialize boron conc=1e15 orient=100", "",
              "diffuse time=10 temp=900 dryo2", ""]
    if masks:
        first = next(iter(masks.values()))
        lines += [f"# Example mask step: implant phosphorus where {first} is drawn.",
                  "deposit photoresist thick=2.0 divisions=5",
                  f"etch photoresist mask={first}",
                  "implant phosphorus dose=1e15 energy=50 pearson",
                  "etch photoresist all"]
    else:
        lines += ["deposit photoresist thick=2.0 divisions=5",
                  "etch photoresist start x=1.0 y=-3.0",
                  "etch continue x=2.0 y=-3.0",
                  "etch continue x=2.0 y=0.5",
                  "etch done x=1.0 y=0.5",
                  "implant phosphorus dose=1e15 energy=50 pearson",
                  "etch photoresist all"]
    lines += ["diffuse time=60 temp=1000", "structure outfile=final.str"]
    return "\n".join(lines) + "\n"


def create_project(folder: Path, gds: Path | None = None) -> Path:
    """Create the project folder and return its process deck. Refuses an existing, non-empty folder."""
    folder = Path(folder)
    if not NAME.fullmatch(folder.name):
        raise ValueError("Use letters, digits, '_', '-' or '.' in the project name (no spaces).")
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ValueError(f"{folder} already exists and is not empty.")
    masks = None
    if gds is not None:
        gds = Path(gds)
        if not gds.is_file():
            raise ValueError(f"GDS file not found: {gds}")
        lyp = gds.with_suffix(".lyp")
        pairs = gds_layers(gds)
        if not pairs:
            raise ValueError(f"{gds.name} has no polygons or paths on any layer.")
        masks = mask_names(pairs, lyp_names(lyp) if lyp.is_file() else None)
    (folder / device_deck.FOLDER).mkdir(parents=True, exist_ok=True)
    if gds is not None:
        layout = folder / LAYOUT
        layout.mkdir()
        shutil.copy2(gds, layout / gds.name)
        if lyp.is_file():
            shutil.copy2(lyp, layout / lyp.name)
        (layout / DEVICES).write_text(json.dumps({"gds": gds.name, "devices": {}}, indent=2) + "\n",
                                      encoding="utf-8")
    deck = folder / DECK
    deck.write_text(starter_deck(folder.name, masks, gds.name if gds else ""), encoding="utf-8")
    return deck


def example_entries(examples: Path, *, supported_only: bool = False) -> list[dict]:
    """The shipped example flows, in the order of decks/examples.json: supported first,
    then unsupported. Each entry has ``deck``, ``supported``, and optional ``reason``."""
    examples = Path(examples)
    manifest = examples / "examples.json"
    entries: list[dict] = []
    if manifest.is_file():
        data = json.loads(manifest.read_text(encoding="utf-8"))
        if "supported" in data or "unsupported" in data:
            reasons = data.get("unsupported_reasons") or {}
            for flow in data.get("supported", []):
                entries.append({"deck": examples / flow / DECK, "supported": True, "reason": None})
            if not supported_only:
                for flow in data.get("unsupported", []):
                    entries.append({"deck": examples / flow / DECK, "supported": False,
                                    "reason": reasons.get(flow)})
        else:
            for flow in data.get("examples", []):
                entries.append({"deck": examples / flow / DECK, "supported": True, "reason": None})
    else:
        for path in sorted(examples.glob(f"*/{DECK}")):
            entries.append({"deck": path, "supported": True, "reason": None})
    return [e for e in entries if e["deck"].is_file() and (e["deck"].parent / device_deck.FOLDER).is_dir()]


def example_projects(examples: Path, *, supported_only: bool = False) -> list[Path]:
    """The shipped example flows, in the order of decks/examples.json: decks/<flow>/process.in with
    per-device Genius files in genius/. Without the list, every such folder."""
    return [entry["deck"] for entry in example_entries(examples, supported_only=supported_only)]


def project_title(path: Path) -> str:
    """The deck's report title (its first `#| # ` line), else its folder name."""
    path = Path(path)
    try:
        with path.open(encoding="utf-8") as stream:
            return next((line[4:].strip() for line in stream if line.startswith("#| # ")), path.parent.name)
    except OSError:
        return path.parent.name


def new_example_copy(source_project: Path, projects_root: Path) -> Path:
    """Copy a shipped example into ``projects_root`` under the next free name (``name_2``, ...),
    beside the copy the user already has; gives its deck."""
    source_project, projects_root = Path(source_project), Path(projects_root)
    number = 2
    while (projects_root / f"{source_project.name}_{number}").exists():
        number += 1
    dest = projects_root / f"{source_project.name}_{number}"
    projects_root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source_project, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "results", "variants", "runs"))
    return dest / DECK


def ensure_example_project(source_project: Path, projects_root: Path) -> tuple[Path, bool]:
    """Ensure a writable working copy of a shipped example exists in ``projects_root``.

    Never overwrites an existing project folder so user edits and outputs persist across
    reinstalls and version upgrades. Returns ``(process_deck_path, copied)``.
    """
    source_project = Path(source_project)
    projects_root = Path(projects_root)
    dest = projects_root / source_project.name
    if dest.exists():
        deck = dest / DECK
        if deck.is_file():
            return deck, False
        if any(dest.iterdir()):
            raise ValueError(f"{dest} already exists and has no {DECK}.")
    projects_root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        source_project,
        dest,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "results", "variants", "runs"),
    )
    return dest / DECK, True
