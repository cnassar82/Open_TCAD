"""Build and save a process-to-device DOE project."""

import json
from pathlib import Path
import re
import tkinter as tk
from tkinter import filedialog, simpledialog, ttk
import file_dialogs
from types import SimpleNamespace

from contact_export import CALIBRATED_2026, DeviceModels
from contact_wizard import DeviceModelPanel
from electrical import MEASUREMENTS
from electrical_wizard import ElectricalWizard
from device_layouts import DeviceDialog
from implant_study import (METAL, MARKER, OUTPUT, factor_source, flow_cases, resolve_project, test_entries,
                           validate_project)
from measurements import response_recipe
from runner import factors, maskdeck, uses_masks
from ui_theme import code_widget, fit_window, px, style_table

LOAD_CARD = re.compile(r"""^[ \t]*structure[ \t]+infile[ \t]*=[ \t]*(?:"([^"]+)"|'([^']+)'|([^\s#]+))[ \t]*(?:#.*)?$""",
                       re.I | re.M)


class StudyDialog:
    def __init__(self, app, path=None):
        self.app, self.path = app, path
        project = json.loads(path.read_text(encoding="utf-8")) if path else {}
        if path and (not isinstance(project, dict) or project.get("version") not in {1, 2}):
            raise ValueError("Choose a process-to-device DOE or implant study project.")
        if path:
            project = resolve_project(project, path)
        source = app.deck_text() if app.engine.get() == "SUPREM4" else ""
        match = LOAD_CARD.search(source)
        self.inputs = project.get("inputs", []) if project else [
            {"relative": str(item.relative_to(app.path.parent)), "source": str(item)}
            for item in app.inputs
        ] if app.path and source else []
        checkpoint = ""
        if match:
            candidate = Path(next(value for value in match.groups() if value is not None))
            if candidate.is_absolute() or app.path:
                checkpoint = str(candidate if candidate.is_absolute() else app.path.parent / candidate)
            source = LOAD_CARD.sub(MARKER, source, count=1)
        if not source:
            source = MARKER + "\n# Add process steps through the contact-ready structure.\n"
        source = re.sub(r"^[ \t]*(?:quit|exit)[ \t]*(?:#.*)?$", "", source, flags=re.I | re.M)
        self.source_dir = project.get("source_dir") or (str(app.path.parent) if app.path else "")
        self.contact_map = project.get("contact_map", {})
        self.layout = project.get("layout") or (str(app.layout) if app.layout and uses_masks(source) else "")
        self.devices = project.get("devices") or (list(app.devices) if app.layout and uses_masks(source) else [])
        self.tests = test_entries(project) if project else []
        self.measurements = project.get("measurements", [])
        levels = project.get("levels", {})
        if isinstance(levels, str):
            levels = {"dose": levels}

        win = self.window = tk.Toplevel(app.root)
        win.title("Process-to-device DOE")
        fit_window(win, 910, 680, 705, 520)
        win.transient(app.root)
        win.grab_set()
        body = ttk.Frame(win, padding=px(14))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Process-to-device DOE", style="Title.TLabel").pack(anchor="w")
        tabs = ttk.Notebook(body)
        tabs.pack(fill="both", expand=True, pady=px(9, 8))
        setup = ttk.Frame(tabs, padding=px(10))
        tabs.add(setup, text="1  Process inputs")
        self.checkpoint = tk.StringVar(win, value=project.get("checkpoint", checkpoint))
        self.contact_label = tk.StringVar(win)
        self.device_label = tk.StringVar(win)
        self.update_contacts()
        self.update_devices()
        for i, (label, var, action) in enumerate((
            ("Starting .str (optional)", self.checkpoint, self.choose_checkpoint),
            ("Contact map", self.contact_label, self.choose_contacts),
            ("Devices (mask decks)", self.device_label, self.choose_devices),
        )):
            ttk.Label(setup, text=label).grid(row=i, column=0, sticky="w", pady=px(6))
            ttk.Entry(setup, textvariable=var, state="readonly").grid(row=i, column=1, sticky="ew", padx=px(8))
            ttk.Button(setup, text="Choose", command=action).grid(row=i, column=2)
        setup.columnconfigure(1, weight=1)
        extra = ttk.Frame(setup)
        extra.grid(row=3, column=1, columnspan=2, sticky="e", pady=px(4))
        ttk.Button(extra, text="Clear checkpoint", command=lambda: self.checkpoint.set("")).pack(side="right")
        ttk.Button(extra, text="Contacts from GDS labels", command=self.label_contacts).pack(side="right", padx=px(6))
        ttk.Label(setup, text="Load a checkpoint with @checkpoint@, or run a full process deck with initialize. "
                  "Save the contact map from a contact-ready structure using Assign contacts; the same map is "
                  "applied to each final mesh. For a mask deck, choose the devices: every factor combination "
                  "runs for each device, and contacts can come from the GDS text labels so they follow each "
                  "device's layout.", wraplength=px(640),
                  style="Muted.TLabel").grid(row=4, column=0, columnspan=3, sticky="w", pady=px(10))
        ttk.Label(setup, text=f"{len(self.inputs)} staged input file(s) carried into this project.",
                  style="Muted.TLabel").grid(row=5, column=0, columnspan=3, sticky="w")
        self.process = self.text_tab(tabs, "2  Process deck",
                                     "Mark numeric values with {{name=default}}. The runner writes the final "
                                     "structure and appends quit.",
                                     project.get("process", source))
        self.device = self.text_tab(tabs, "3  Device options",
                                    "Device models apply to every device; a devices.json entry can override "
                                    "them under \"genius\" (for example \"gate_wf\": 5.29 for a p+ poly "
                                    "gate). Below them, add optional Genius MODEL, PMI, interface, or METHOD "
                                    "cards. Use the same factor name and default wherever a setting should "
                                    "vary together.",
                                    project.get("device_cards", ""))
        # New projects start from the calibrated device set; projects saved without device
        # models keep their plain export until the box is ticked.
        saved_models = project.get("device_models") if project else CALIBRATED_2026.to_dict()
        self.use_models = tk.BooleanVar(win, value=saved_models is not None)
        models_box = ttk.Frame(self.device.master)
        models_box.pack(fill="x", pady=px(0, 8), before=self.device.master.pack_slaves()[1])  # under the hint
        ttk.Checkbutton(models_box, text="Write these device models into each Genius deck",
                        variable=self.use_models).pack(anchor="w")
        self.model_panel = DeviceModelPanel(models_box, win, DeviceModels.from_dict(saved_models or {}))
        self.model_panel.frame.pack(fill="x", pady=px(4, 0))
        electrical = ttk.Frame(tabs, padding=px(10))
        tabs.add(electrical, text="4  Electrical tests")
        actions = ttk.Frame(electrical)
        actions.pack(fill="x", pady=px(0, 8))
        for kind in MEASUREMENTS:
            ttk.Button(actions, text="Add " + kind, command=lambda value=kind: self.edit_test(value)).pack(
                side="left", padx=px(0, 5)
            )
        ttk.Button(actions, text="Remove", command=self.remove_test).pack(side="right")
        ttk.Button(actions, text="Edit", command=self.change_test).pack(side="right", padx=px(6))
        self.test_table = ttk.Treeview(electrical, columns=("kind", "prefix", "settings"),
                                       show="headings", selectmode="browse")
        style_table(self.test_table)
        for col, label, width in (("kind", "Test", 145), ("prefix", "Output prefix", 120),
                                  ("settings", "Test settings", 490)):
            self.test_table.heading(col, text=label, anchor="w")
            self.test_table.column(col, width=px(width), stretch=col == "settings")
        self.test_table.pack(fill="both", expand=True)
        self.test_table.bind("<Double-1>", lambda _: self.change_test())
        self.refresh_tests()
        doe = ttk.Frame(tabs, padding=px(10))
        tabs.add(doe, text="5  DOE design")
        toolbar = ttk.Frame(doe)
        toolbar.pack(fill="x")
        self.mode = tk.StringVar(win, value=project.get("design", "Full factorial"))
        ttk.Combobox(toolbar, textvariable=self.mode, values=("Full factorial", "Latin hypercube"),
                     state="readonly", width=17).pack(side="left")
        self.samples = tk.StringVar(win, value=project.get("samples", "8"))
        self.seed = tk.StringVar(win, value=project.get("seed", "0"))
        for label, var in (("LHS cases", self.samples), ("Seed", self.seed)):
            ttk.Label(toolbar, text=label).pack(side="left", padx=px(10, 4))
            ttk.Entry(toolbar, textvariable=var, width=7).pack(side="left")
        ttk.Button(toolbar, text="Preview case count", command=self.preview).pack(side="right")
        ttk.Button(toolbar, text="Find factors", command=self.update_factors).pack(side="right", padx=px(6))
        ttk.Label(doe, text="One factor per line, for example dose=2e12,3e12,4e12. "
                  "For Latin hypercube, enter one fixed value or two range endpoints.",
                  style="Muted.TLabel", wraplength=690).pack(anchor="w", pady=px(8))
        self.levels = code_widget(doe, wrap="none", height=8, undo=True, padx=px(8), pady=px(6))
        self.levels.pack(fill="both", expand=True)
        self.levels.insert("1.0", "\n".join(f"{name}={value}" for name, value in levels.items()))
        responses = ttk.Frame(tabs, padding=px(10))
        tabs.add(responses, text="6  Measurements")
        recipe_actions = ttk.Frame(responses)
        recipe_actions.pack(fill="x", pady=px(0, 8))
        ttk.Button(recipe_actions, text="Add saved recipe", command=self.add_measurement).pack(side="left")
        ttk.Button(recipe_actions, text="Remove", command=self.remove_measurement).pack(side="right")
        ttk.Label(responses, text="Run optional scalar measurements on each case. Use study-device.str for the "
                  "final process structure, or specify another case-relative output file.",
                  style="Muted.TLabel", wraplength=690).pack(anchor="w", pady=px(0, 8))
        self.measurement_table = ttk.Treeview(responses, columns=("name", "kind", "artifact"),
                                              show="headings", selectmode="browse")
        style_table(self.measurement_table)
        for column, heading, width in (("name", "Response name", 175), ("kind", "Measurement", 160),
                                       ("artifact", "Case-relative output file", 425)):
            self.measurement_table.heading(column, text=heading, anchor="w")
            self.measurement_table.column(column, width=px(width), stretch=column == "artifact")
        self.measurement_table.pack(fill="both", expand=True)
        self.refresh_measurements()
        footer = ttk.Frame(body)
        footer.pack(side="bottom", fill="x", before=tabs)
        self.status = tk.StringVar(win, value=str(path) if path else "")
        ttk.Label(footer, textvariable=self.status, style="Muted.TLabel", wraplength=px(560)).pack(side="left")
        ttk.Button(footer, text="Run DOE", style="Primary.TButton", command=self.run).pack(side="right")
        ttk.Button(footer, text="Save project", command=self.save).pack(side="right", padx=px(6))
        win.bind("<Escape>", lambda _: win.destroy())

    @staticmethod
    def text_tab(tabs, label, hint, content):
        panel = ttk.Frame(tabs, padding=px(10))
        tabs.add(panel, text=label)
        ttk.Label(panel, text=hint, style="Muted.TLabel", wraplength=685).pack(anchor="w", pady=px(0, 7))
        text = code_widget(panel, wrap="none", undo=True, padx=px(8), pady=px(6))
        scroll = ttk.Scrollbar(panel, command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        text.insert("1.0", content)
        return text

    def choose_checkpoint(self):
        name = filedialog.askopenfilename(parent=self.window, filetypes=[("SUPREM4 structure", "*.str")])
        if name:
            self.checkpoint.set(str(Path(name).absolute()))
            if not self.process.get("1.0", "end-1c").strip():
                self.process.insert("1.0", MARKER + "\n")

    def choose_contacts(self):
        name = filedialog.askopenfilename(parent=self.window, filetypes=[("Contact map", "*.json")])
        if not name:
            return
        try:
            value = json.loads(Path(name).read_text(encoding="utf-8"))
            if value.get("version") != 1 or not value.get("contacts"):
                raise ValueError("Choose a JSON contact map saved by the contact picker.")
            self.contact_map = value
            self.update_contacts()
        except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
            self.app.error(error, self.window)

    def update_contacts(self):
        self.contact_label.set(", ".join(item["name"] + (" (label)" if "label" in item else "")
                                         for item in self.contact_map.get("contacts", [])))

    def update_devices(self):
        self.device_label.set(f"{', '.join(self.devices)}  ·  {Path(self.layout).name}" if self.devices else "")

    def choose_devices(self):
        deck = self.process.get("1.0", "end-1c") if hasattr(self, "process") else ""
        if not uses_masks(deck):
            self.app.error("The process deck has no mask cards (mask name=... gds=...).", self.window)
            return

        def chosen(path, names):
            self.layout, self.devices = str(path), names
            self.update_devices()

        dialog = DeviceDialog(self.app, deck=deck, layout=self.layout, devices=self.devices,
                              parent=self.window, on_apply=chosen)
        dialog.window.bind("<Destroy>", lambda event: event.widget is dialog.window and self.window.winfo_exists()
                           and self.window.after_idle(self.window.grab_set), add="+")

    def label_contacts(self):
        """Build a contact map whose contacts are found by GDS label on every device."""
        deck = self.process.get("1.0", "end-1c")
        if not (uses_masks(deck) and self.layout and self.devices):
            self.app.error("Choose the devices of a mask deck first.", self.window)
            return
        try:
            layers = {name: layer.gds for name, layer in maskdeck.parse_layers(deck).items()}
            labels = maskdeck.load_layout(self.layout, self.devices[0], layers).labels
        except (ImportError, OSError, ValueError) as error:
            self.app.error(error, self.window)
            return
        if not labels:
            self.app.error(f"Device {self.devices[0]} has no text labels on the deck's mask layers.", self.window)
            return
        gate = [name for name in labels if name.casefold() == "gate"]
        work_function = simpledialog.askfloat(
            "Contacts from GDS labels",
            f"Labels: {', '.join(sorted(labels))}.\nEach becomes a contact on the aluminum over its label.\n\n"
            "Gate work function (eV), e.g. 4.17 for n+ poly, 5.29 for p+ poly:",
            parent=self.window, initialvalue=4.17) if gate else 4.17
        if work_function is None:
            return
        self.contact_map = {"version": 1, "contacts": [
            {"name": name, "kind": "gate" if name in gate else "ohmic", "target": "region",
             "label": name, "material": METAL, "work_function": work_function}
            for name in sorted(labels)]}
        self.update_contacts()

    def refresh_tests(self):
        self.test_table.delete(*self.test_table.get_children())
        for index, entry in enumerate(self.tests):
            values = entry["values"]
            description = ", ".join(f"{name}={value}" for name, value in values.items()
                                    if name not in {"source", "gate", "drain", "prefix"})
            self.test_table.insert("", "end", iid=str(index), values=(entry["kind"], values["prefix"], description),
                                   tags=("alternate",) if index % 2 else ())

    def edit_test(self, kind, index=None):
        names = [item["name"] for item in self.contact_map.get("contacts", [])]
        stub = SimpleNamespace(root=self.window, set_text=self.app.set_text,
                               deck_text=lambda: "\n".join(f"ID={name}" for name in names))

        def save(values):
            entry = {"kind": kind, "values": values}
            if index is None:
                self.tests.append(entry)
            else:
                self.tests[index] = entry
            self.refresh_tests()

        initial = self.tests[index]["values"] if index is not None else None
        wizard = ElectricalWizard(stub, kind, initial=initial, on_save=save)

        def restore(event):
            if event.widget is wizard.window and self.window.winfo_exists():
                self.window.after_idle(self.window.grab_set)

        wizard.window.bind("<Destroy>", restore, add="+")

    def change_test(self):
        if selected := self.test_table.selection():
            index = int(selected[0])
            self.edit_test(self.tests[index]["kind"], index)

    def remove_test(self):
        if selected := self.test_table.selection():
            del self.tests[int(selected[0])]
            self.refresh_tests()

    def refresh_measurements(self):
        self.measurement_table.delete(*self.measurement_table.get_children())
        for index, entry in enumerate(self.measurements):
            self.measurement_table.insert("", "end", iid=str(index),
                                          values=(entry["name"], entry["recipe"]["kind"], entry["artifact"]),
                                          tags=("alternate",) if index % 2 else ())

    def add_measurement(self):
        chosen = filedialog.askopenfilename(parent=self.window, filetypes=[("Measurement recipe", "*.json")])
        if not chosen:
            return
        try:
            path = Path(chosen)
            recipe = json.loads(path.read_text(encoding="utf-8"))
            name = simpledialog.askstring("DOE measurement", "Response name", parent=self.window,
                                          initialvalue=path.stem.removesuffix(".recipe").replace("-", "_"))
            if name is None:
                return
            initial = "" if recipe.get("kind") in {"VT", "BVDSS"} else OUTPUT
            artifact = simpledialog.askstring("DOE measurement", "Case-relative output file path",
                                              parent=self.window, initialvalue=initial)
            if artifact is None:
                return
            entry = dict(name=name.strip(), artifact=artifact.strip(), recipe=recipe)
            response_recipe(entry)
            if entry["name"].casefold() in {item["name"].casefold() for item in self.measurements}:
                raise ValueError("A measurement with this name already exists.")
            self.measurements.append(entry)
            self.refresh_measurements()
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            self.app.error(error, self.window)

    def remove_measurement(self):
        if selected := self.measurement_table.selection():
            del self.measurements[int(selected[0])]
            self.refresh_measurements()

    def project(self):
        levels = {}
        for line in self.levels.get("1.0", "end-1c").splitlines():
            if not line.strip():
                continue
            name, separator, value = map(str.strip, line.partition("="))
            if not separator or not name or not value or name in levels:
                raise ValueError("Use one unique factor=value(s) entry per line.")
            levels[name] = value
        return {
            "version": 2, "checkpoint": self.checkpoint.get(), "levels": levels,
            "process": self.process.get("1.0", "end-1c"), "device_cards": self.device.get("1.0", "end-1c"),
            "device_models": self.model_panel.models().to_dict() if self.use_models.get() else None,
            "contact_map": self.contact_map, "inputs": self.inputs, "tests": self.tests,
            "layout": self.layout, "devices": self.devices,
            # the deck's folder: report notes find reference/ and images there
            "source_dir": self.source_dir,
            "measurements": self.measurements,
            "design": self.mode.get(), "samples": self.samples.get(), "seed": self.seed.get(),
        }

    def update_factors(self):
        try:
            project = self.project()
            defaults = factors(factor_source(project))
            self.levels.delete("1.0", "end")
            self.levels.insert("1.0", "\n".join(f"{name}={project['levels'].get(name, value)}"
                                                  for name, value in defaults.items()))
            self.status.set(f"Found {len(defaults)} factor(s).")
        except ValueError as error:
            self.app.error(error, self.window)

    def preview(self):
        try:
            project = self.project()
            cases = flow_cases(project)
            devices = len(project["devices"]) if uses_masks(project["process"]) else 1
            self.status.set(f"{len(cases) * devices} DOE case(s)"
                            + (f" ({len(cases)} per device × {devices} devices)" if devices > 1 else "")
                            + f" · {len(self.tests)} test(s) per case")
        except ValueError as error:
            self.app.error(error, self.window)

    def save(self):
        try:
            project = self.project()
            if self.path is None:
                name = file_dialogs.asksaveasfilename(
                    parent=self.window, title="Save DOE project", initialfile="process-device.study.json",
                    defaultextension=".json", filetypes=[("Study project", "*.json")],
                )
                if not name:
                    return None
                self.path = Path(name).absolute()
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(project, indent=2) + "\n", encoding="utf-8")
            temporary.replace(self.path)
            self.status.set(f"Saved {self.path.name}")
            return project
        except (OSError, ValueError) as error:
            self.app.error(error, self.window)
            return None

    def run(self):
        try:
            validate_project(self.project())
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.app.error(error, self.window)
            return
        if (project := self.save()) is not None and self.app.submit_study(project, self.path, self.window):
            self.window.destroy()
