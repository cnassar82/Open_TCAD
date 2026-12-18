"""Virtual wafer fab API of the viewer server: process decks as cells and the DOE split tree.

The logic lives in the workbench (fab_flow, fab_doe), which this module calls; the handlers only
read and write the deck's companion design file and pass JSON. Every route needs the viewer token,
like the rest of the API (server.py).
"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

_WORKBENCH = Path(__file__).resolve().parents[2] / "workbench"
DECK_SUFFIXES = {".in"}
MAX_DECK = 4 << 20
_RUNNER_LOCK = threading.Lock()


def _modules():
    if str(_WORKBENCH) not in sys.path:
        sys.path.insert(0, str(_WORKBENCH))
    import fab_doe       # noqa: E402  (imported on first use: the viewer starts without the workbench)
    import tcad_paths    # noqa: E402
    return fab_doe, tcad_paths


def _fab_run():
    _modules()
    import fab_run       # noqa: E402
    return fab_run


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
    _fab_runner = None

    def _runner(self):
        with _RUNNER_LOCK:          # request threads: one runner per server
            if self._fab_runner is None:
                self._fab_runner = _fab_run().FabRunner()
            return self._fab_runner

    def busy(self) -> bool:
        """Wafers are running: the server must not stop when its windows go quiet."""
        return self._fab_runner is not None and self._fab_runner.busy()

    def shutdown_runs(self):
        if self._fab_runner is not None:
            self._fab_runner.shutdown()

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
        run = self._runner().get(deck)
        _fab_run().annotate(tree, deck, run)
        tree["run"] = run.summary() if run is not None else None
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

    # ---- running wafers (fab_run)

    def h_fab_run(self, q, b):
        """Run the wafers of the saved deck with the given design: mode all, to, cell, from or node."""
        fab_doe, _ = _modules()
        deck = _deck(b.get("path"))
        design = fab_doe.Design.from_json(b.get("design") or {})
        row = b.get("row")
        if row is not None and (not isinstance(row, int) or isinstance(row, bool)):
            raise ValueError("row must be a cell index.")
        run, tree = self._runner().start(deck, design, str(b.get("mode") or "all"), row=row,
                                         key=b.get("key") if isinstance(b.get("key"), str) else None)
        tree["path"] = str(deck)
        tree["design_file"] = str(fab_doe.design_path(deck))
        _fab_run().annotate(tree, deck, run)
        tree["run"] = run.summary()
        return {"tree": tree, "segments": [{"rows": s.rows, "parent": s.parent} for s in run.segments]}

    def h_fab_status(self, q, b):
        """The live status of the nodes a deck's run is producing (empty when nothing runs)."""
        deck = _deck(b.get("path") or q.get("path"))
        run = self._runner().get(deck)
        if run is None:
            return {"run": None, "statuses": {}}
        return {"run": run.summary(), "statuses": run.statuses() if run.active else {}}

    def h_fab_stop(self, q, b):
        deck = _deck(b.get("path"))
        return {"stopping": self._runner().stop(deck)}

    def h_fab_node(self, q, b):
        """A node's status, saved structure, log tail and the files of the run that produced it."""
        deck = _deck(b.get("path"))
        key = b.get("key")
        if not isinstance(key, str) or len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
            raise ValueError("Name a node by its key.")
        return _fab_run().node_info(deck, key, self._runner().get(deck))
