"""Virtual wafer fab API of the viewer server: process decks as cells and the DOE split tree.

The logic lives in the workbench (fab_flow, fab_doe), which this module calls; the handlers only
read and write the deck's companion design file and pass JSON. Every route needs the viewer token,
like the rest of the API (server.py).
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
from pathlib import Path
from stat import S_ISREG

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


def _write(deck: Path, text: str) -> None:
    """Replace the deck in one step. A deck that is not UTF-8 is read with placeholders for the bytes that are
    not: writing that text back would lose them, so it is refused."""
    try:
        deck.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{deck.name} is not a UTF-8 file (byte {error.start + 1}). Convert it first, for example with "
                         "iconv -f latin1 -t utf-8; saving it here would lose those characters.") from None
    tmp = deck.with_name(f".{deck.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="")
    os.replace(tmp, deck)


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

    def h_fab_results(self, q, b):
        """The results table of the saved deck under the given design: per wafer its choices, the
        deck's @check values and the Genius test results (fab_results)."""
        fab_doe, _ = _modules()
        import fab_results     # noqa: E402
        deck = _deck(b.get("path"))
        text = deck.read_text(encoding="utf-8", errors="replace")
        design = fab_doe.Design.from_json(b.get("design") or {})
        return fab_results.table(deck, text, self._tree(deck, text, design))

    def h_fab_report(self, q, b):
        """Build the self-contained HTML report from whatever wafer nodes have finished so far."""
        fab_doe, _ = _modules()
        import fab_results     # noqa: E402
        deck = _deck(b.get("path"))
        saved = deck.read_text(encoding="utf-8", errors="replace")
        notes = b.get("text") if isinstance(b.get("text"), str) else saved
        design = fab_doe.Design.from_json(b.get("design") or {})
        tree = self._tree(deck, saved, design)
        return fab_results.build_report(deck, notes, tree)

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
            _write(deck, text)
        design = fab_doe.Design.from_json(b.get("design") or {})
        return {"base": _digest(text), "mtime": os.stat(deck).st_mtime, "tree": self._tree(deck, text, design)}

    # ---- new projects and device layouts (new_project, device_specs)

    def h_fab_project_new(self, q, b):
        """Create a project folder (process.in, genius/, and with a GDS layout/) in the projects folder
        or the given folder; gives its deck."""
        _, tcad_paths = _modules()
        import new_project   # noqa: E402
        name = str(b.get("name") or "").strip()
        location = str(b.get("location") or "").strip()
        root = Path(location).expanduser() if location else tcad_paths.projects_dir()
        gds = str(b.get("gds") or "").strip()
        try:
            deck = new_project.create_project(root.absolute() / name, Path(gds).expanduser().absolute() if gds else None)
        except ImportError:
            raise ValueError("Reading a GDS layout needs the gdstk package (see workbench/README.md).") from None
        return {"deck": str(deck), "masks": bool(gds)}

    def h_fab_examples(self, q, b):
        """The shipped example projects, and the copy of each in the projects folder."""
        _, tcad_paths = _modules()
        import new_project   # noqa: E402
        root = tcad_paths.projects_dir()
        out = []
        for entry in new_project.example_entries(tcad_paths.examples_dir()):
            deck = entry["deck"]
            copy = root / deck.parent.name / new_project.DECK
            out.append({"name": deck.parent.name, "title": new_project.project_title(deck),
                        "supported": entry["supported"], "reason": entry["reason"],
                        "copy": str(copy) if copy.is_file() else None})
        return {"examples": out, "projects": str(root)}

    def h_fab_example_open(self, q, b):
        """Copy a shipped example into the projects folder, unless it is there already, or as a new copy beside it (fresh); gives the deck to open."""
        _, tcad_paths = _modules()
        import new_project   # noqa: E402
        name = str(b.get("name") or "")
        shipped = {d.parent.name: d for d in new_project.example_projects(tcad_paths.examples_dir())}
        if name not in shipped:
            raise ValueError(f"There is no example named {name!r}.")
        root = tcad_paths.projects_dir()
        if b.get("fresh"):
            return {"deck": str(new_project.new_example_copy(shipped[name].parent, root)), "copied": True}
        deck, copied = new_project.ensure_example_project(shipped[name].parent, root)
        return {"deck": str(deck), "copied": copied}

    def _devices(self, deck: Path) -> dict:
        _modules()
        import device_specs   # noqa: E402
        import maskdeck       # noqa: E402
        text = _read(deck)
        problems = []
        base = _digest(text)
        try:
            layers = maskdeck.parse_layers(text)
        except ValueError as error:
            layers, problems = {}, [str(error)]
        path = device_specs.find_devices_file(deck)
        out = {
            "file": str(path) if path else None,
            "masks": {n: "%d/%d" % l.gds for n, l in layers.items()},
            "mask_rows": [{"name": n, "gds": "%d/%d" % l.gds,
                           "edge_spac": "" if l.edge_spacing is None else f"{l.edge_spacing:g}"}
                          for n, l in layers.items()],
            "gds_layers": [],
            "deck_base": base,
            "problems": problems, "data": None, "cells": [], "gds": None, "base": None,
        }
        if path is None:
            return out
        raw = path.read_text(encoding="utf-8")
        out["base"] = _digest(raw)
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("expected an object")
        except ValueError as error:
            out["problems"].append(f"{path.name}: {error}")
            return out
        data.setdefault("devices", {})
        out["data"] = data
        folder = deck.parent / "genius"       # each device's tests: genius/<device>.inp or the file it names
        out["genius"] = {}
        for name, spec in data["devices"].items():
            named = spec.get("genius") if isinstance(spec, dict) and isinstance(spec.get("genius"), str) else None
            file = named or f"{name}.inp"
            out["genius"][name] = {"file": file, "exists": (folder / file).is_file(), "named": bool(named)}
        gds = device_specs.gds_path(path, data)
        out["gds"] = str(gds) if gds else None
        try:
            out["cells"] = device_specs.cells(gds)
        except ImportError:
            out["problems"].append("Reading GDS cells needs the gdstk package (see workbench/README.md).")
        except (OSError, ValueError) as error:
            out["problems"].append(str(error))
        if gds is not None and gds.is_file():
            try:
                import new_project  # noqa: E402
                out["gds_layers"] = [f"{a}/{b}" for a, b in new_project.gds_layers(gds)]
            except (ImportError, OSError, ValueError):
                pass
        if gds is not None and not gds.is_file():
            out["problems"].append(f"GDS file not found: {gds}")
        return out

    def h_fab_devices(self, q, b):
        """The deck's devices file (layout/devices.json), its GDS cells and the deck's mask layers."""
        return self._devices(_deck(b.get("path")))

    def h_fab_devices_new(self, q, b):
        """Start layout/devices.json for a deck that has none, from a GDS file."""
        _modules()
        import device_specs   # noqa: E402
        deck = _deck(b.get("path"))
        device_specs.new_file(deck, Path(str(b.get("gds") or "")))
        return self._devices(deck)

    def h_fab_device_check(self, q, b):
        """Check a device form (values) as a replacement of device `old` (or a new one) and preview its
        cut: {name, entry, data, openings} or {error}."""
        _modules()
        import device_specs   # noqa: E402
        import maskdeck       # noqa: E402
        deck = _deck(b.get("path"))
        path = device_specs.find_devices_file(deck)
        data, values = b.get("data"), b.get("values")
        if path is None or not isinstance(data, dict) or not isinstance(values, dict):
            raise ValueError("Open the deck's devices file first.")
        old = b.get("old") if isinstance(b.get("old"), str) else None
        try:
            spec = (data.get("devices") or {}).get(old) if old else None
            name, entry = device_specs.device_entry(values, spec)
            new = device_specs.set_device(data, old, name, entry)
        except ValueError as error:
            return {"error": str(error)}
        try:
            layers = maskdeck.parse_layers(_read(deck))
        except ValueError as error:
            return {"name": name, "entry": entry, "data": new, "openings": [str(error)]}
        return {"name": name, "entry": entry, "data": new,
                "openings": device_specs.preview_lines(path, new, [name], layers)}

    def h_fab_device_picture(self, q, b):
        """The polygons of a GDS cell on the deck's mask layers, to draw it and choose a cut."""
        _modules()
        import device_specs   # noqa: E402
        import maskdeck       # noqa: E402
        deck = _deck(b.get("path"))
        path = device_specs.find_devices_file(deck)
        data = b.get("data")
        if path is None or not isinstance(data, dict):
            raise ValueError("Open the deck's devices file first.")
        gds = device_specs.gds_path(path, data)
        if gds is None or not gds.is_file():
            raise ValueError("The devices file names no GDS file that exists.")
        try:
            return device_specs.picture(gds, str(b.get("cell") or ""), maskdeck.parse_layers(_read(deck)))
        except ImportError:
            raise ValueError("Reading a GDS layout needs the gdstk package (see workbench/README.md).") from None

    def h_fab_devices_save(self, q, b):
        """Write the devices file, if it is still the one the page read (base); gives the deck's tree."""
        fab_doe, _ = _modules()
        import device_specs   # noqa: E402
        deck = _deck(b.get("path"))
        path = device_specs.find_devices_file(deck)
        if path is None:
            raise ValueError("This deck has no devices file.")
        data = device_specs.check_devices(b.get("data"))
        runner = self._runner()
        with _SAVE_LOCK:
            if runner.busy_deck(deck):
                raise ValueError("The wafers of this deck are running. Stop them before changing its devices.")
            if b.get("base") != _digest(path.read_text(encoding="utf-8")):
                raise ValueError("The devices file changed on disk since the page read it. Reopen Devices.")
            device_specs.save(path, data)
        design = fab_doe.Design.from_json(b.get("design") or {})
        out = self._devices(deck)
        out["tree"] = self._tree(deck, _read(deck), design)
        return out

    def h_fab_layers_save(self, q, b):
        """Rewrite the `mask` cards in the process deck (and sync `layers` in devices.json if present)."""
        fab_doe, _ = _modules()
        import device_specs   # noqa: E402
        deck = _deck(b.get("path"))
        rows = b.get("layers")
        if not isinstance(rows, list):
            raise ValueError("Send layers as a list of {name, gds, edge_spac}.")
        runner = self._runner()
        with _SAVE_LOCK:
            if runner.busy_deck(deck):
                raise ValueError("The wafers of this deck are running. Stop them before changing its mask layers.")
            old_text = _read(deck)
            if b.get("deck_base") != _digest(old_text):
                raise ValueError("The process deck changed on disk since the page read it. Reload before editing mask layers.")
            new_text, layer_map = device_specs.rewrite_mask_layers(old_text, rows)
            dev_path = device_specs.find_devices_file(deck)
            data = json.loads(dev_path.read_text(encoding="utf-8")) if dev_path is not None else None
            if new_text != old_text:
                _write(deck, new_text)
            if isinstance(data, dict) and "layers" in data and data["layers"] != layer_map:
                data["layers"] = layer_map
                device_specs.save(dev_path, data)
        design = fab_doe.Design.from_json(b.get("design") or {})
        out = self._devices(deck)
        out["tree"] = self._tree(deck, new_text, design)
        out["text"] = new_text
        out["deck_base"] = _digest(new_text)
        return out

    # ---- electrical tests: the devices' Genius files (genius_specs)

    def _genius_context(self, b):
        fab_doe, _ = _modules()
        import genius_specs   # noqa: E402
        deck = _deck(b.get("path"))
        layout, devices, defaults = fab_doe.available_devices(deck)
        if layout is None:
            raise ValueError("This deck has no layout/devices.json: electrical tests belong to its devices.")
        return genius_specs, deck, layout, devices, defaults

    def h_fab_genius(self, q, b):
        """Every 2D device of the deck's layout with its Genius file, the files' text (and digest),
        their problems, contacts and physics, and the labels of each device's cut."""
        genius_specs, deck, layout, devices, defaults = self._genius_context(b)
        out = genius_specs.device_files(deck, _read(deck), layout, devices)
        for item in out["files"].values():
            item["base"] = _digest(item["text"])
        design = b.get("design") or {}
        out["chosen"] = list(design.get("devices") or defaults)
        out["kinds"] = genius_specs.KINDS_FOR
        out["titles"] = genius_specs.TITLES
        out["vocabulary"] = genius_specs.vocabulary()
        return out

    def h_fab_genius_check(self, q, b):
        """The parser's problems with an edited (unsaved) Genius file."""
        _modules()
        import genius_specs   # noqa: E402
        return {"problems": genius_specs.check(_text(b.get("text")), str(b.get("file") or ""))}

    def h_fab_genius_save(self, q, b):
        """Write a Genius file of the deck's genius folder if it is still the one the page read (base,
        empty for a new file); refused while the deck's wafers run."""
        genius_specs, deck, layout, devices, _ = self._genius_context(b)
        name = genius_specs.safe_name(str(b.get("file") or ""))
        text = _text(b.get("text"))
        path = deck.parent / "genius" / name
        with _SAVE_LOCK:
            if self._runner().busy_deck(deck):
                raise ValueError("The wafers of this deck are running. Stop them before changing their tests.")
            current = path.read_text(encoding="utf-8") if path.is_file() else ""
            if (b.get("base") or "") != (_digest(current) if path.is_file() else ""):
                raise ValueError(f"genius/{name} changed on disk since the page read it. Reload the electrical tests.")
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_name(path.name + ".tmp")
            temporary.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")
            temporary.replace(path)
        saved = path.read_text(encoding="utf-8")
        return {"file": name, "base": _digest(saved), "problems": genius_specs.check(saved, name)}

    def h_fab_genius_create(self, q, b):
        """Give a device a Genius file: a starter file for its type (name) or an existing one (share)."""
        genius_specs, deck, layout, devices, _ = self._genius_context(b)
        device = str(b.get("device") or "")
        if device not in devices:
            raise ValueError(f"{device or 'That device'} is not a 2D device of {layout.name}.")
        with _SAVE_LOCK:
            if self._runner().busy_deck(deck):
                raise ValueError("The wafers of this deck are running. Stop them first.")
            name = genius_specs.create_file(deck, layout, device, name=b.get("name") or None,
                                            share=b.get("share") or None, deck_text=_read(deck))
        return {"file": name}

    def h_fab_genius_form(self, q, b):
        """The fields of a card form: what=test (kind, device_type, contacts), contact or physics (text)."""
        _modules()
        import genius_specs   # noqa: E402
        what = str(b.get("what") or "")
        if what == "test":
            contacts = [str(c) for c in (b.get("contacts") or []) if isinstance(c, str)]
            return genius_specs.test_form(str(b.get("kind") or ""), str(b.get("device_type") or "nmos"), contacts)
        if what == "contact":
            fields = [dict(f) for f in genius_specs.CONTACT_FORM]
            labels = [str(x) for x in (b.get("labels") or []) if isinstance(x, str)]
            for field in fields:
                if field["name"] == "label":
                    field["choices"] = [{"value": x, "label": x} for x in [*labels, "backside"]]
                    field["free"] = True
            return {"title": "Contact", "fields": fields}
        if what == "physics":
            return {"title": "Physics models", "fields": genius_specs.physics_form(
                genius_specs.file_physics(_text(b.get("text") or "")))}
        raise ValueError("Ask for what=test, contact or physics.")

    def h_fab_genius_mesh3d(self, q, b):
        """The device mesh settings of a 3D device (its devices.json entry's "mesh3d" and width_um), or of a
        2.5D device ("extrude": the joined mesh)."""
        genius_specs, deck, layout, devices, _ = self._genius_context(b)
        device = str(b.get("device") or "")
        entry = (json.loads(layout.read_text(encoding="utf-8")).get("devices") or {}).get(device)
        if device in devices and isinstance(entry, dict) and isinstance(entry.get("join"), dict) and "cut" not in entry:
            return {"title": f"2.5D device mesh · {device}", "dim": 2.5, "fields": genius_specs.extrude_form(entry)}
        if device not in devices or not isinstance(entry, dict) or "window" not in entry:
            raise ValueError(f"{device or 'That device'} is not a 3D window of {layout.name}.")
        return {"title": f"3D device mesh · {device}", "fields": genius_specs.mesh3d_form(entry)}

    def h_fab_genius_mesh3d_save(self, q, b):
        """Write a 3D device's mesh settings into devices.json; refused while the deck runs."""
        genius_specs, deck, layout, devices, _ = self._genius_context(b)
        device = str(b.get("device") or "")
        values = b.get("values") if isinstance(b.get("values"), dict) else {}
        with _SAVE_LOCK:
            if self._runner().busy_deck(deck):
                raise ValueError("The wafers of this deck are running. Stop them first.")
            entry = (json.loads(layout.read_text(encoding="utf-8")).get("devices") or {}).get(device)
            values = {str(k): str(v) for k, v in values.items()}
            if isinstance(entry, dict) and isinstance(entry.get("join"), dict) and "cut" not in entry:
                entry = genius_specs.save_extrude(layout, device, values)
                return {"extrude": entry.get("extrude") or {}, "width_um": entry.get("width_um")}
            entry = genius_specs.save_mesh3d(layout, device, values)
        return {"mesh3d": entry.get("mesh3d") or {}, "width_um": entry.get("width_um")}

    def h_fab_genius_card(self, q, b):
        """The card a form's values write (checked by the Genius file parser)."""
        _modules()
        import genius_specs   # noqa: E402
        what = str(b.get("what") or "")
        values = b.get("values") if isinstance(b.get("values"), dict) else {}
        values = {str(k): str(v) for k, v in values.items() if isinstance(v, (str, int, float))}
        if what == "test":
            return {"card": genius_specs.test_card(str(b.get("kind") or ""), values)}
        if what == "contact":
            return {"card": genius_specs.contact_card(values)}
        if what == "physics":
            return {"card": genius_specs.physics_card(values)}
        raise ValueError("Ask for what=test, contact or physics.")

    # ---- process wizards (process_cards: their fields and cards)

    def h_fab_wizard(self, q, b):
        """The fields of a wizard: op Deposit, Implant, Diffuse, Oxidize, Etch, Extract, Report
        (with mode), Structure or Model (with card)."""
        process_cards, catalog = _cards()
        op = str(b.get("op") or q.get("op") or "")
        text = b.get("text") if isinstance(b.get("text"), str) else ""
        if op == "Structure":
            return {"op": op, "fields": process_cards.structure_fields(catalog)}
        if op == "Extract":
            mode = str(b.get("mode") or "Film thickness")
            return {"op": op, "mode": mode, "mode_label": "Measurement",
                    "mode_hint": "Choose what to extract for the HTML report and DOE results table.",
                    "modes": [{"value": k, "label": v} for k, v in process_cards.EXTRACT_MODES.items()],
                    "fields": process_cards.extract_fields(mode, text)}
        if op == "Report":
            mode = str(b.get("mode") or "structure")
            return {"op": op, "mode": mode, "mode_label": "Report item",
                    "mode_hint": "Choose what to include in the HTML report.",
                    "modes": [{"value": k, "label": v} for k, v in process_cards.REPORT_MODES.items()],
                    "fields": process_cards.report_fields(mode, text)}
        if op == "Regrid":
            return {"op": op, "fields": process_cards.regrid_fields()}
        if op == "Checkpoint":
            return {"op": op, "fields": process_cards.checkpoint_fields()}
        if op == "Film3D":
            mode = str(b.get("mode") or "epitaxy")
            return {"op": op, "mode": mode, "mode_label": "Card",
                    "mode_hint": "For 3D devices (a window of the cell); 2D cuts do not have these cards.",
                    "modes": [{"value": k, "label": v} for k, v in process_cards.FILM_3D_MODES.items()],
                    "fields": process_cards.film_3d_fields(mode)}
        if op == "MaskGrid":
            mode = str(b.get("mode") or "mask")
            return {"op": op, "mode": mode, "mode_label": "Card type",
                    "mode_hint": "Define a mask layer with edge.spac, set maskgrid, or add a Y-grid line.",
                    "modes": [{"value": k, "label": v} for k, v in process_cards.MASK_GRID_MODES.items()],
                    "fields": process_cards.mask_grid_fields(mode)}
        if op == "Model":
            name = str(b.get("card") or "method")
            return {"op": op, "card": name, "cards": process_cards.model_cards(catalog),
                    "fields": process_cards.model_fields(catalog, name)}
        if op not in process_cards.OPERATIONS:
            raise ValueError(f"No wizard `{op}`.")
        out = {"op": op}
        if op not in process_cards.NO_MODEL_OPERATIONS:
            out["model_cards"] = process_cards.model_cards(catalog)
        if op == "Etch":
            mode = str(b.get("mode") or "all")
            out.update(mode=mode, mode_label="Etch mode",
                       mode_hint="Choose how SUPREM4 defines the etch boundary.",
                       modes=[{"value": k, "label": v} for k, v in process_cards.ETCH_MODES.items()],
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
            if op == "Extract":
                return {"text": process_cards.extract_cards(str(b.get("mode") or "Film thickness"), values)}
            if op == "Report":
                return {"text": process_cards.report_cards(str(b.get("mode") or "structure"), values)}
            if op == "Regrid":
                return {"text": process_cards.regrid_command(values)}
            if op == "Checkpoint":
                return {"text": process_cards.checkpoint_command(values)}
            if op == "Film3D":
                return {"text": process_cards.film_3d_command(str(b.get("mode") or "epitaxy"), values)}
            if op == "MaskGrid":
                return {"text": process_cards.mask_grid_command(str(b.get("mode") or "mask"), values)}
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

    def h_fab_runs_size(self, q, b):
        """What "Delete all runs" would delete: the project's wafer-fab run folder, its nodes and size."""
        deck = _deck(b.get("path") or q.get("path"))
        root = _fab_run().fab_root(deck)
        size = nodes = 0
        if root.is_dir():
            seen = set()                    # a node's structure is a hard link to its run's file: count it once
            for path in root.rglob("*"):
                try:
                    stat = path.lstat()
                except OSError:
                    continue
                if S_ISREG(stat.st_mode) and (stat.st_dev, stat.st_ino) not in seen:
                    seen.add((stat.st_dev, stat.st_ino))
                    size += stat.st_size
            nodes = sum(1 for _ in (root / "nodes").glob("*/node.json")) if (root / "nodes").is_dir() else 0
        return {"folder": str(root), "exists": root.is_dir(), "bytes": size, "nodes": nodes}

    def h_fab_runs_clear(self, q, b):
        """Delete the wafer-fab results of the deck's project (refused while one of its decks runs)."""
        deck = _deck(b.get("path"))
        root = self._runner().clear(deck)
        return {"ok": True, "folder": str(root)}

    # ---- cleaning up: stale results, whole projects (fab_cleanup)

    def _cleanup(self, b):
        """(fab_cleanup, the named project's folder, where its results are)"""
        _modules()
        import fab_cleanup   # noqa: E402
        folder = fab_cleanup.project_folder(b.get("project"))
        return fab_cleanup, folder, _fab_run().fab_root(folder.resolve() / "process.in")

    def h_fab_project_usage(self, q, b):
        """What a project of the projects folder holds, and how much of it is stale."""
        cleanup, folder, _ = self._cleanup(b)
        out = {"project": folder.name, "folder": str(folder), **cleanup.usage(folder)}
        try:
            found = cleanup.stale(folder)
            out.update(stale=found["stale"], stale_bytes=found["bytes"], stale_paths=len(found["paths"]))
        except (OSError, ValueError, KeyError) as error:
            out.update(stale=None, why=str(error))
        return out

    def h_fab_runs_clean(self, q, b):
        """Delete a project's stale results; refused while one of its decks runs."""
        cleanup, folder, root = self._cleanup(b)
        found = cleanup.stale(folder)
        if found["paths"]:
            cleanup.remove(self._runner().when_idle(root, lambda: cleanup.set_aside(found["paths"], found["root"])))
        return {"stale": found["stale"], "bytes": found["bytes"]}

    def h_fab_project_delete(self, q, b):
        """Delete a project of the projects folder with its decks, layouts and results. "confirm" must
        repeat its name; refused while one of its decks runs."""
        cleanup, folder, root = self._cleanup(b)
        if b.get("confirm") != folder.name:
            raise ValueError("Type the name of the project to delete it.")
        size = cleanup.disk_use([folder])
        aside = self._runner().when_idle(root, lambda: cleanup.set_aside([folder], folder.parent))
        self._runner().forget(folder.resolve())
        cleanup.remove(aside)
        return {"project": folder.name, "bytes": size}

    def h_fab_runs(self, q, b):
        """Every deck's wafer run of this server (running or finished), and the shared limit of
        CPU cores: for the page's running indicator, whatever deck it shows."""
        _, tcad_paths = _modules()
        runner = self._runner()
        runs = []
        for run in runner.all_runs():
            summary = run.summary()
            runs.append({"path": str(run.deck), "name": f"{run.deck.parent.name}/{run.deck.name}",
                         "active": summary["active"], "segments": summary["segments"],
                         "started": summary["started"], "finished": summary["finished"],
                         "message": summary["message"], "errors": len(summary["errors"])})
        return {
            "runs": runs,
            "slots": {"limit": tcad_paths.fab_slots(), "used": runner.slots.used},
            "slots_3d": {"limit": tcad_paths.fab_slots_3d(), "used": runner.slots_3d.used},
            "genius_cores": {
                "cores": tcad_paths.genius_cores(),
                "max": os.cpu_count() or 1,
                "env": bool(os.environ.get("TCAD_GENIUS_CORES")),
            },
        }

    def h_fab_settings(self, q, b):
        """The SUPREM-IV options and run limits every run uses (saved value, default), and the programs and
        folders in use, for the page's Settings dialog."""
        _, tcad_paths = _modules()
        import run_guard   # noqa: E402
        saved = tcad_paths.load_settings()
        options, limits = saved.get("suprem_options") or {}, saved.get("run_limits") or {}
        return {
            "options": [{"name": name, "label": label, "default": default, "value": str(options.get(name, ""))}
                        for name, (label, default) in tcad_paths.SUPREM_OPTIONS.items()],
            "limits": [{"name": name, "label": label, "default": f"{run_guard.DEFAULTS[name]:g}",
                        "value": str(limits.get(name, ""))} for name, label in run_guard.LABELS.items()],
            "paths": [["SUPREM-IV", str(tcad_paths.suprem4())], ["Genius", str(tcad_paths.genius()[0])],
                      ["Projects folder", str(tcad_paths.projects_dir())]],
            "file": str(tcad_paths.SETTINGS_FILE)}

    def h_fab_settings_save(self, q, b):
        """Save the SUPREM-IV options and run limits; runs that are going keep the ones they started with."""
        _, tcad_paths = _modules()
        tcad_paths.save_run_settings(b.get("options") or {}, b.get("limits") or {})
        return self.h_fab_settings({}, {})

    def h_fab_run_limit(self, q, b):
        """Set how many CPU cores the Wafer Fab's runs use at once, for all decks together."""
        _, tcad_paths = _modules()
        return {"limit": tcad_paths.set_fab_slots(b.get("limit"))}

    def h_fab_run_limit_3d(self, q, b):
        """Set how many 3D jobs (process3d runs, Genius tests of 2.5D and 3D wafers) go at once, for all decks."""
        _, tcad_paths = _modules()
        return {"limit": tcad_paths.set_fab_slots_3d(b.get("limit"))}

    def h_fab_genius_cores(self, q, b):
        """Set how many CPU cores (MPI processes) each Genius run uses."""
        _, tcad_paths = _modules()
        cores = tcad_paths.set_genius_cores(b.get("cores"))
        return {
            "cores": cores,
            "max": os.cpu_count() or 1,
            "env": bool(os.environ.get("TCAD_GENIUS_CORES")),
        }

    def h_fab_stop(self, q, b):
        deck = _deck(b.get("path"))
        return {"stopping": self._runner().stop(deck)}

    def h_fab_node(self, q, b):
        """A node's status, saved structure, log tail and the files of the run that produced it."""
        deck = _deck(b.get("path"))
        key = b.get("key")
        if not isinstance(key, str) or len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
            raise ValueError("Name a node by its key.")
        info = _fab_run().node_info(deck, key, self._runner().get(deck))
        if info.get("tests"):
            import fab_results   # noqa: E402
            fab_doe, _ = _modules()
            shown = fab_results.node_tests(fab_doe.available_devices(deck)[0], _fab_run().fab_root(deck), key)
            for test in info["tests"]:
                test.update(shown.get(test["prefix"]) or {"values": [], "note": ""})
        return info
