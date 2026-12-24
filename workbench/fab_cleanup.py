"""Delete what the Wafer Fab made: a project's stale results, or a whole project.

A result (node) is stale when no deck of its project would use it any more: the deck, its layout, its
Genius files, the SUPREM-IV settings or the programs changed since it ran, or its deck is gone. Whether
the design has its wafer switched on does not matter: a device that is only turned off keeps its results.
Run folders (segments) are deleted when no node that stays came from them.
"""
from __future__ import annotations

import dataclasses
import json
import os
from pathlib import Path
import shutil
from stat import S_ISREG
import threading

import fab_doe
import fab_electrical
import fab_flow
import fab_run
import tcad_paths

HIDDEN = ".deleting-"           # what is being deleted waits under such a name (the deck list skips it)


def disk_use(paths, inside=None) -> int:
    """Bytes of the files under `paths`, a file with several names counted once. With `inside`, only what
    deleting them would free: a file that also has a name elsewhere stays."""
    found: dict[tuple, list] = {}
    for top in paths:
        top = Path(top)
        walk = [str(top)] if not top.is_dir() or top.is_symlink() else (
            os.path.join(folder, name) for folder, _, names in os.walk(top) for name in names)
        for name in walk:
            try:
                stat = os.lstat(name)
            except OSError:
                continue
            if S_ISREG(stat.st_mode):
                entry = found.setdefault((stat.st_dev, stat.st_ino), [stat.st_size, stat.st_nlink, 0])
                entry[2] += 1
    return sum(size for size, links, seen in found.values() if inside is None or seen >= links)


def _nodes(root: Path) -> list[tuple[Path, dict | None]]:
    """(folder, its record or None when it cannot be read) of every node of a run folder."""
    out = []
    for folder in sorted((root / "nodes").iterdir()) if (root / "nodes").is_dir() else []:
        try:
            data = json.loads((folder / "node.json").read_text(encoding="utf-8"))
            out.append((folder, data if isinstance(data, dict) and isinstance(data.get("key"), str) else None))
        except (OSError, ValueError):
            out.append((folder, None))
    return out


def _design(choice: dict) -> fab_doe.Design:
    """The design of one wafer, from its choices as a node records them."""
    values, variants = fab_doe.split_values(choice)
    device = values.pop("device", None)
    return fab_doe.Design(devices=[device] if device else [], factors={k: [str(v)] for k, v in values.items()},
                          cells={k: [str(v)] for k, v in variants.items()})


def current_keys(project: Path, nodes: list[dict]) -> set[str]:
    """The keys the project's decks give the wafers of these nodes now. Raises ValueError when that cannot
    be told (a deck with an error, a missing program): nothing may be called stale then."""
    if not Path(tcad_paths.suprem4()).is_file():
        raise ValueError(f"SUPREM-IV was not found ({tcad_paths.suprem4()}), so stale results cannot be told from good ones.")
    if any(n.get("kind") == fab_electrical.ROW_ID for n in nodes) and not Path(tcad_paths.genius()[0]).is_file():
        raise ValueError(f"Genius was not found ({tcad_paths.genius()[0]}), so stale results cannot be told from good ones.")
    keys: set[str] = set()
    for deck in sorted(project.glob("*.in")):
        choices = {json.dumps(n.get("choice") or {}, sort_keys=True) for n in nodes
                   if Path(str(n.get("deck"))).name == deck.name}
        if not choices:
            continue
        text = deck.read_text(encoding="utf-8", errors="replace")
        flow = fab_flow.parse(text)
        problems = flow.problems + [p for cell in flow.cells for p in cell.problems]
        tree = None
        if not problems:
            saved = dataclasses.replace(fab_doe.load_design(deck), electrical=True)
            tree = fab_doe.build_tree(deck, text, saved)
            problems = tree["problems"] or ([] if tree["nodes"] else ["its design has no wafers"])
        if problems:
            raise ValueError(f"{deck.name} has a problem, so stale results cannot be told from good ones: {problems[0]}")
        keys |= {n["key"] for n in tree["nodes"]}
        for choice in choices:
            keys |= {n["key"] for n in fab_doe.build_tree(deck, text, _design(json.loads(choice)))["nodes"]}
    return keys


def _run_root(project: Path) -> Path:
    root = tcad_paths.project_runs_dir(project / "process.in") / "fab"
    if not root.resolve().is_relative_to(project.resolve()):
        raise ValueError(f"The results of all projects share one folder ({root}, set by TCAD_RUNS), so one project's "
                         "cannot be cleaned up alone.")
    return root


def stale(project: Path) -> dict:
    """The project's stale nodes and the run folders nothing else needs: {"root", "nodes" (all of them),
    "stale" (how many), "paths" (to delete), "bytes" (that this frees)}."""
    project = Path(project)
    root = _run_root(project)
    segments = [p for p in sorted((root / "segments").iterdir())] if (root / "segments").is_dir() else []
    nodes = _nodes(root)                     # after the segments: a run that starts now is in neither list
    records = [data for _, data in nodes if data is not None]
    keys = current_keys(project, records) if records else set()
    old = [folder for folder, data in nodes if data is None or data["key"] not in keys]
    needed = {Path(str(data.get("segment"))).name for data in records if data["key"] in keys}
    paths = old + [p for p in segments if p.name not in needed]
    return {"root": root, "nodes": len(nodes), "stale": len(old), "paths": paths, "bytes": disk_use(paths, inside=root)}


def set_aside(paths, folder: Path) -> Path:
    """Move `paths` (all on folder's file system) into a new hidden folder there; delete it with remove()."""
    aside = folder / f"{HIDDEN}{os.getpid()}-{threading.get_ident()}"
    aside.mkdir()
    for i, path in enumerate(paths):
        if os.path.lexists(path):
            Path(path).rename(aside / f"{i}-{Path(path).name}")
    return aside


def remove(aside: Path) -> None:
    """Delete what set_aside() moved away, and what an earlier, interrupted deletion left beside it."""
    try:
        for folder in {aside, *aside.parent.glob(HIDDEN + "*")}:
            if folder.is_dir() and not folder.is_symlink():
                shutil.rmtree(folder)
    except OSError as error:
        raise ValueError(f"Not everything could be deleted ({error}). What is left is in {aside.parent}, "
                         f"in folders named {HIDDEN}…") from None


def project_folder(name: str) -> Path:
    """The folder of a project of the projects folder, by its name, if it may be deleted."""
    root = tcad_paths.projects_dir()
    if not isinstance(name, str) or not name or Path(name).name != name or name.startswith("."):
        raise ValueError("Name a project of your projects folder.")
    folder = root / name
    if folder.is_symlink():
        raise ValueError(f"{folder} is a link to another folder; delete it with your file manager.")
    if not folder.is_dir() or not any(folder.glob("*.in")):
        raise ValueError(f"There is no project {name} in {root}.")
    shipped = tcad_paths.examples_dir().resolve()
    if folder.resolve().is_relative_to(shipped) or shipped.is_relative_to(folder.resolve()):
        raise ValueError(f"{folder} belongs to Open TCAD itself, not to your projects.")
    return folder


def usage(folder: Path) -> dict:
    """What a project holds: its size, its run results' size, and how many files are not run results."""
    files = 0
    for base, dirs, names in os.walk(folder):
        if Path(base) == folder and "runs" in dirs:
            dirs.remove("runs")
        files += len(names)
    return {"bytes": disk_use([folder]), "runs_bytes": disk_use([folder / "runs"]) if (folder / "runs").is_dir() else 0,
            "files": files, "nodes": len(_nodes(folder / "runs" / "fab"))}
