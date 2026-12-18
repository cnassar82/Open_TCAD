"""Virtual wafer fab API of the viewer server: process decks as cells and the DOE split tree.

The logic lives in the workbench (fab_flow, fab_doe), which this module calls; the handlers only
read and write the deck's companion design file and pass JSON. Every route needs the viewer token,
like the rest of the API (server.py).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_WORKBENCH = Path(__file__).resolve().parents[2] / "workbench"
DECK_SUFFIXES = {".in"}
MAX_DECK = 4 << 20


def _modules():
    if str(_WORKBENCH) not in sys.path:
        sys.path.insert(0, str(_WORKBENCH))
    import fab_doe       # noqa: E402  (imported on first use: the viewer starts without the workbench)
    import tcad_paths    # noqa: E402
    return fab_doe, tcad_paths


def _deck(value) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError("Name a process deck (.in).")
    path = Path(value).expanduser().resolve()
    if path.suffix.lower() not in DECK_SUFFIXES:
        raise ValueError("The wafer fab opens SUPREM4 process decks (.in).")
    if not path.is_file():
        raise FileNotFoundError(f"No such deck: {path}")
    if path.stat().st_size > MAX_DECK:
        raise ValueError("The deck is too large for the wafer fab.")
    return path


def _text(value) -> str:
    if not isinstance(value, str) or len(value) > MAX_DECK:
        raise ValueError("The deck text must be a string of at most 4 MiB.")
    return value


class FabAPI:
    def h_fab_decks(self, q, b):
        """Process decks of the projects folder (one level down: <project>/*.in)."""
        _, tcad_paths = _modules()
        found = []
        roots = []
        try:
            roots.append(("projects", tcad_paths.projects_dir()))
        except (OSError, ValueError):
            pass
        for label, root in roots:
            if not root.is_dir():
                continue
            for project in sorted(root.iterdir(), key=lambda p: p.name.lower()):
                if not project.is_dir() or project.name.startswith(".") or project.name == "runs":
                    continue
                for deck in sorted(project.glob("*.in")):
                    found.append({"name": f"{project.name}/{deck.name}", "path": str(deck), "group": label})
        return {"decks": found, "projects": str(roots[0][1]) if roots else None}

    def _tree(self, deck: Path, text: str, design):
        fab_doe, _ = _modules()
        tree = fab_doe.build_tree(deck, text, design)
        tree["path"] = str(deck)
        tree["design_file"] = str(fab_doe.design_path(deck))
        return tree

    def h_fab_open(self, q, b):
        """The deck, its saved design (or the default one) and the split tree."""
        fab_doe, _ = _modules()
        deck = _deck(b.get("path") or q.get("path"))
        text = deck.read_text(encoding="utf-8", errors="replace")
        problems = []
        try:
            design = fab_doe.load_design(deck)
        except ValueError as error:
            design, problems = fab_doe.Design(), [str(error)]
        tree = self._tree(deck, text, design)
        tree["problems"] = problems + tree["problems"]
        return {"text": text, "mtime": os.stat(deck).st_mtime, "tree": tree}

    def h_fab_tree(self, q, b):
        """The split tree of an edited (unsaved) deck text and design, for a live preview."""
        fab_doe, _ = _modules()
        deck = _deck(b.get("path"))
        text = _text(b["text"]) if "text" in b else deck.read_text(encoding="utf-8", errors="replace")
        design = fab_doe.Design.from_json(b.get("design") or {})
        return self._tree(deck, text, design)

    def h_fab_design_save(self, q, b):
        """Save the design beside the deck (<deck stem>.fab.json) and return the deck's tree."""
        fab_doe, _ = _modules()
        deck = _deck(b.get("path"))
        design = fab_doe.Design.from_json(b.get("design") or {})
        fab_doe.save_design(deck, design)
        return self._tree(deck, deck.read_text(encoding="utf-8", errors="replace"), design)
