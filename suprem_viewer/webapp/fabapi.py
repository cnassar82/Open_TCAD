"""Virtual wafer fab API of the viewer server: process decks as cells and the DOE split tree.

The logic lives in the workbench (fab_flow, fab_doe), which this module calls; the handlers only
read and write the deck's companion design file and pass JSON. Every route needs the viewer token,
like the rest of the API (server.py).
"""
from __future__ import annotations

import hashlib
import os
import sys
import threading
from pathlib import Path

_WORKBENCH = Path(__file__).resolve().parents[2] / "workbench"
DECK_SUFFIXES = {".in"}
MAX_DECK = 4 << 20
_RUNNER_LOCK = threading.Lock()
_SAVE_LOCK = threading.Lock()


def _modules():
    if str(_WORKBENCH) not in sys.path:
        sys.path.insert(0, str(_WORKBENCH))
    import fab_doe       # noqa: E402  (imported on first use: the viewer starts without the workbench)
    import tcad_paths    # noqa: E402
    return fab_doe, tcad_paths


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read(deck: Path) -> str:
    return deck.read_text(encoding="utf-8", errors="replace")


def _fab_flow():
    _modules()
    import fab_flow      # noqa: E402
    return fab_flow


def _cards():
    """The process wizard's fields and cards, and the SUPREM4 catalog they come from (cached)."""
    global _CATALOG
    _modules()
    import process_cards  # noqa: E402
    import suprem_cards   # noqa: E402
    with _RUNNER_LOCK:
        if _CATALOG is None:
            _CATALOG = suprem_cards.catalog(suprem_cards.key_file())
    return process_cards, _CATALOG


_CATALOG = None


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
        text = _read(deck)
        problems = []
        try:
            design = fab_doe.load_design(deck)
        except ValueError as error:
            design, problems = fab_doe.Design(), [str(error)]
        tree = self._tree(deck, text, design)
        tree["problems"] = problems + tree["problems"]
        return {"text": text, "base": _digest(text), "mtime": os.stat(deck).st_mtime, "tree": tree}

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

    # ---- editing the deck: operations on the page's (unsaved) text, and saving it

    def h_fab_edit(self, q, b):
        """One cell operation (fab_flow.edit) on the page's text; nothing is written."""
        fab_doe, _ = _modules()
        deck = _deck(b.get("path"))
        text = _text(b.get("text"))
        args = b.get("args") or {}
        if not isinstance(args, dict):
            raise ValueError("args must be an object.")
        try:
            text, cell = _fab_flow().edit(text, str(b.get("op") or ""), args)
        except KeyError as error:
            raise ValueError(error.args[0]) from None
        design = fab_doe.Design.from_json(b.get("design") or {})
        return {"text": text, "cell": cell, "tree": self._tree(deck, text, design)}

    def h_fab_save(self, q, b):
        """Write the page's text to the deck, if the file is still the one the page read (base)."""
        fab_doe, _ = _modules()
        deck = _deck(b.get("path"))
        text = _text(b.get("text"))
        base = b.get("base")
        runner = self._runner()
        with _SAVE_LOCK:
            current = _read(deck)
            if base != _digest(current):
                raise ValueError("The deck changed on disk since the page read it (another editor?). "
                                 "Reload it, or copy your edits first.")
            if runner.busy_deck(deck):
                raise ValueError("The wafers of this deck are running. Stop them before saving the deck.")
            tmp = deck.with_name(f".{deck.name}.{os.getpid()}.tmp")
            tmp.write_text(text, encoding="utf-8", newline="")
            os.replace(tmp, deck)
        design = fab_doe.Design.from_json(b.get("design") or {})
        return {"base": _digest(text), "mtime": os.stat(deck).st_mtime, "tree": self._tree(deck, text, design)}

    # ---- process wizards (process_cards: the same fields and cards as the Tk workbench's wizards)

    def h_fab_wizard(self, q, b):
        """The fields of a wizard: op Deposit, Implant, Diffuse, Oxidize, Etch (with mode), Structure
        or Model (with card)."""
        process_cards, catalog = _cards()
        op = str(b.get("op") or q.get("op") or "")
        if op == "Structure":
            return {"op": op, "fields": process_cards.structure_fields(catalog)}
        if op == "Model":
            name = str(b.get("card") or "method")
            return {"op": op, "card": name, "cards": process_cards.model_cards(catalog),
                    "fields": process_cards.model_fields(catalog, name)}
        if op not in process_cards.OPERATIONS:
            raise ValueError(f"No wizard `{op}`.")
        out = {"op": op, "model_cards": process_cards.model_cards(catalog)}
        if op == "Etch":
            mode = str(b.get("mode") or "all")
            text = b.get("text") if isinstance(b.get("text"), str) else ""
            out.update(mode=mode, modes=[{"value": k, "label": v} for k, v in process_cards.ETCH_MODES.items()],
                       fields=process_cards.etch_fields(catalog[process_cards.card_name(op)], mode, text))
        else:
            out["fields"] = process_cards.step_fields(catalog, op)
        return out

    def h_fab_vocabulary(self, q, b):
        """Commands of the SUPREM4 build and their parameters, for the editor's completion."""
        _, catalog = _cards()
        import suprem_cards  # noqa: E402
        out = {}

        def walk(items, into, seen):
            for item in items:      # a choice group's name is not a word of the deck: its options are
                if item.kind != suprem_cards.CHOICE and item.name not in seen:
                    seen.add(item.name)
                    into.append({"name": item.name, "detail": item.description})
                walk(item.children, into, seen)

        for name, card in catalog.items():
            out[name] = []
            walk(card.children, out[name], set())
        return {"commands": out}

    def h_fab_wizard_cards(self, q, b):
        """The deck cards of a filled-in wizard: {text} or {error} (a form still being filled in)."""
        process_cards, catalog = _cards()
        op = str(b.get("op") or "")
        values = b.get("values") or {}
        models = b.get("models") or []
        if not isinstance(values, dict) or not isinstance(models, list):
            raise ValueError("values must be an object and models a list.")
        values = {str(k): str(v) for k, v in values.items()}
        try:
            if op == "Structure":
                return {"text": process_cards.structure_cards(
                    {f["name"]: values.get(f["name"], f["default"]) for f in process_cards.structure_fields(catalog)})}
            lines = []
            for model in models:
                if not isinstance(model, dict) or not isinstance(model.get("values"), dict):
                    raise ValueError("Each model card needs its card name and values.")
                card = process_cards.model_command(catalog, str(model.get("card")),
                                                   {str(k): str(v) for k, v in model["values"].items()})
                if card:
                    lines.append(card)
            if op == "Model":
                if not lines:
                    raise ValueError("Fill in at least one parameter of the model card.")
            else:
                lines.append(process_cards.step_command(catalog, op, values, mode=str(b.get("mode") or "all")))
            return {"text": "\n".join(lines)}
        except (ValueError, KeyError, StopIteration) as error:
            message = str(error) if isinstance(error, ValueError) else "Choose a valid option."
            return {"text": "", "error": message}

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
