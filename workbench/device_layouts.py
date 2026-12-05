"""Choose the device layouts a mask deck runs on: a GDS cell and a cutline per device."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import file_dialogs

from runner import NUMBER, maskdeck
from ui_theme import code_widget, fit_window, px, style_table

DEVICES_FILE = "devices.json"


def find_devices_file(deck_path: Path | None) -> Path | None:
    """A devices file next to the deck or in its layout/ folder."""
    if deck_path is None:
        return None
    for candidate in (deck_path.parent / "layout" / DEVICES_FILE, deck_path.parent / DEVICES_FILE):
        if candidate.is_file():
            return candidate
    return None


def first_device(path: Path) -> list[str]:
    """The devices a mask deck runs when opened: the layout's "default_devices", else its first device."""
    try:
        data, devices = maskdeck.read_devices(path)
    except (OSError, ValueError):
        return []
    chosen = [name for name in data.get("default_devices") or [] if name in devices]
    return chosen or list(devices)[:1]


class DeviceDialog:
    """Edit a devices file and pick the devices a run uses."""

    def __init__(self, app, *, deck=None, layout=None, devices=None, parent=None, on_apply=None):
        """Edit the workbench's device selection, or with on_apply(path, names)
        another owner's (deck, layout and devices then describe that owner)."""
        self.app, self.on_apply = app, on_apply
        self.layers = maskdeck.parse_layers(app.deck_text() if deck is None else deck)
        self.path = app.layout if on_apply is None else (Path(layout) if layout else None)
        selection = app.devices if on_apply is None else (devices or [])
        self.data = {"devices": {}}
        self.library = None
        self.window = window = tk.Toplevel(parent or app.root)
        window.title("Device layouts")
        window.transient(parent or app.root)
        if parent is not None:
            window.grab_set()
        fit_window(window, 940, 600, 700, 420)
        body = ttk.Frame(window, padding=px(16))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Device layouts", style="Title.TLabel").pack(anchor="w")
        ttk.Label(body, style="Muted.TLabel", wraplength=px(880), justify="left",
                  text="Each device is a GDS cell and a straight cut through it. The deck's mask cards map mask "
                       "names to GDS layers; each selected device runs as its own case.").pack(anchor="w", pady=px(2, 10))

        files = ttk.Frame(body)
        files.pack(fill="x")
        self.file_label = tk.StringVar()
        ttk.Label(files, textvariable=self.file_label).pack(side="left")
        ttk.Button(files, text="New from GDS", command=self.new_file).pack(side="right")
        ttk.Button(files, text="Open devices file", command=self.open_file).pack(side="right", padx=px(6))

        panes = ttk.Panedwindow(body, orient="horizontal")
        panes.pack(fill="both", expand=True, pady=px(10))
        left = ttk.Frame(panes)
        right = ttk.Frame(panes)
        panes.add(left, weight=3)
        panes.add(right, weight=2)
        self.table = ttk.Treeview(left, columns=("cell", "cut", "description"), selectmode="extended")
        for column, title, width in (("#0", "Device", 120), ("cell", "Cell", 110), ("cut", "Cut (µm)", 170),
                                     ("description", "Description", 200)):
            self.table.heading(column, text=title, anchor="w")
            self.table.column(column, width=px(width), stretch=column == "description")
        style_table(self.table)
        self.table.pack(fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", lambda _: self.preview())
        self.table.bind("<Double-1>", lambda _: self.edit_device())
        actions = ttk.Frame(left)
        actions.pack(fill="x", pady=px(6, 0))
        ttk.Button(actions, text="Add device", command=self.add_device).pack(side="left")
        ttk.Button(actions, text="Edit", command=self.edit_device).pack(side="left", padx=px(6))
        ttk.Button(actions, text="Remove", command=self.remove_device).pack(side="left")
        ttk.Label(right, text="Mask openings along the cut", style="Section.TLabel").pack(anchor="w", padx=px(10, 0))
        self.text = code_widget(right, state="disabled", height=12, padx=px(8), pady=px(6))
        self.text.pack(fill="both", expand=True, padx=px(10, 0), pady=px(6, 0))

        footer = ttk.Frame(body)
        footer.pack(fill="x")
        self.status = ttk.Label(footer, style="Muted.TLabel")
        self.status.pack(side="left")
        ttk.Button(footer, text="Use selected devices", style="Primary.TButton",
                   command=self.apply).pack(side="right")
        ttk.Button(footer, text="Save devices file", command=self.save).pack(side="right", padx=px(6))
        if self.path:
            self.load(self.path, select=selection)
        else:
            self.refresh()

    # ------------------------------------------------------------ files
    def gds_path(self, spec=None):
        name = (spec or {}).get("gds") or self.data.get("gds")
        return (self.path.parent / name) if name and self.path else None

    def cells(self, spec=None):
        gds = self.gds_path(spec)
        if gds is None or not gds.is_file():
            return []
        try:
            import gdstk
        except ImportError:
            self.status.configure(text="Install gdstk to read GDS cells (see workbench/README.md).")
            return []
        if self.library is None or self.library[0] != gds:
            self.library = (gds, sorted(cell.name for cell in gdstk.read_gds(str(gds), unit=1e-6).cells))
        return self.library[1]

    def load(self, path, select=()):
        try:
            self.data, _ = maskdeck.read_devices(path)
        except (OSError, ValueError) as error:
            messagebox.showerror("Device layouts", str(error), parent=self.window)
            return
        self.path, self.library = Path(path), None
        self.refresh(select)

    def open_file(self):
        name = filedialog.askopenfilename(parent=self.window, title="Open devices file",
                                          initialdir=self.path.parent if self.path else self.deck_dir(),
                                          filetypes=[("Devices file", "*.json"), ("All files", "*")])
        if name:
            self.load(Path(name).absolute())

    def new_file(self):
        gds = filedialog.askopenfilename(parent=self.window, title="Choose a GDS layout",
                                         initialdir=self.deck_dir(),
                                         filetypes=[("GDSII", "*.gds *.gds2 *.gdsii"), ("All files", "*")])
        if not gds:
            return
        gds = Path(gds).absolute()
        name = file_dialogs.asksaveasfilename(parent=self.window, title="Save the devices file",
                                            initialdir=gds.parent, initialfile=DEVICES_FILE,
                                            defaultextension=".json")
        if not name:
            return
        self.path, self.library = Path(name).absolute(), None
        self.data = {"gds": os.path.relpath(gds, self.path.parent), "devices": {}}
        self.refresh()
        self.status.configure(text="Add a device for each cell and cut, then save the devices file.")

    def deck_dir(self):
        return self.app.path.parent if self.app.path else Path.cwd()

    def save(self):
        if self.path is None:
            self.status.configure(text="Open a devices file or start one from a GDS layout.")
            return False
        try:
            self.path.write_text(json.dumps(self.data, indent=2) + "\n", encoding="utf-8")
        except OSError as error:
            messagebox.showerror("Device layouts", str(error), parent=self.window)
            return False
        self.status.configure(text=f"Saved {self.path}")
        return True

    # ------------------------------------------------------------ devices
    def refresh(self, select=()):
        self.file_label.set(f"Devices file: {self.path}" if self.path else "No devices file")
        self.table.delete(*self.table.get_children())
        for index, (name, spec) in enumerate(self.data.get("devices", {}).items()):
            cut = spec.get("cut") or [[0, 0], [0, 0]]
            text = f"({cut[0][0]:g}, {cut[0][1]:g}) → ({cut[1][0]:g}, {cut[1][1]:g})"
            self.table.insert("", "end", iid=name, text=name, values=(spec.get("cell", ""), text,
                                                                      spec.get("description", "")),
                              tags=("alternate",) if index % 2 else ())
        chosen = [name for name in select if self.table.exists(name)]
        if chosen:
            self.table.selection_set(chosen)
        self.preview()

    def selected(self):
        return list(self.table.selection())

    def preview(self):
        names = self.selected()
        lines = []
        if not self.layers:
            lines.append("The deck in the editor has no `mask name=... gds=...` cards.")
        for name in names[:4]:
            try:
                cut = maskdeck.load_layout(self.path, name, {n: l.gds for n, l in self.layers.items()})
            except ImportError:
                lines.append("Install gdstk to read GDS layouts (see workbench/README.md).")
                break
            except (OSError, ValueError) as error:
                lines.append(f"{name}: {error}")
                continue
            o = cut.origin
            lines.append(f"{name}: cut {cut.length:g} µm, deck X {o:g} to {o + cut.length:g}")
            for layer, intervals in cut.layers.items():
                spans = ", ".join(f"{o + lo:g}–{o + hi:g}" for lo, hi in intervals) or "—"
                lines.append(f"  {layer:<9} {spans}")
            for text, (layer, (lo, hi)) in sorted(cut.labels.items()):
                lines.append(f"  label {text!r} on {layer} at {o + lo:g}–{o + hi:g}")
            lines.append("")
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", "\n".join(lines) if names else "Select devices to see their mask openings.")
        self.text.configure(state="disabled")
        count = len(names)
        self.status.configure(text=f"{count} device{'s' if count != 1 else ''} selected")

    def remove_device(self):
        for name in self.selected():
            self.data["devices"].pop(name, None)
        self.refresh()

    def add_device(self):
        self.device_form(None)

    def edit_device(self):
        names = self.selected()
        if names:
            self.device_form(names[0])

    def device_form(self, name):
        if self.path is None:
            self.status.configure(text="Open a devices file or start one from a GDS layout first.")
            return
        spec = dict(self.data["devices"].get(name, {})) if name else {}
        form = tk.Toplevel(self.window)
        form.title("Edit device" if name else "Add device")
        form.transient(self.window)
        form.grab_set()
        frame = ttk.Frame(form, padding=px(16))
        frame.pack(fill="both", expand=True)
        cut = spec.get("cut") or [[0, 0], [1, 0]]
        fields = {"name": name or "", "cell": spec.get("cell", ""),
                  "x0": cut[0][0], "y0": cut[0][1], "x1": cut[1][0], "y1": cut[1][1],
                  "origin": spec.get("origin", 0), "description": spec.get("description", "")}
        variables = {key: tk.StringVar(value=str(value)) for key, value in fields.items()}
        labels = {"name": "Device name", "cell": "GDS cell", "x0": "Cut start X (µm)", "y0": "Cut start Y (µm)",
                  "x1": "Cut end X (µm)", "y1": "Cut end Y (µm)", "origin": "Deck X at cut start (µm)",
                  "description": "Description"}
        for row, key in enumerate(fields):
            ttk.Label(frame, text=labels[key]).grid(row=row, column=0, sticky="w", pady=px(3))
            if key == "cell":
                widget = ttk.Combobox(frame, textvariable=variables[key], values=self.cells(spec), width=28)
            else:
                widget = ttk.Entry(frame, textvariable=variables[key], width=30)
            widget.grid(row=row, column=1, sticky="ew", padx=px(10, 0), pady=px(3))
        frame.columnconfigure(1, weight=1)
        error = ttk.Label(frame, style="Muted.TLabel")
        error.grid(row=len(fields), column=0, columnspan=2, sticky="w", pady=px(8, 0))

        def accept():
            import re
            values = {key: var.get().strip() for key, var in variables.items()}
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", values["name"]):
                error.configure(text="Use a device name of letters, digits, '_', '.' or '-'.")
                return
            numbers = ("x0", "y0", "x1", "y1", "origin")
            if any(not re.fullmatch(NUMBER, values[key]) for key in numbers):
                error.configure(text="Enter numbers for the cut coordinates and origin.")
                return
            x0, y0, x1, y1, origin = (float(values[key]) for key in numbers)
            if (x0, y0) == (x1, y1):
                error.configure(text="The cut needs distinct start and end points.")
                return
            if values["name"] != name and values["name"] in self.data["devices"]:
                error.configure(text=f"A device named {values['name']} already exists.")
                return
            entry = {key: value for key, value in spec.items() if key not in {"cell", "cut", "origin", "description"}}
            entry.update(cell=values["cell"], cut=[[x0, y0], [x1, y1]])
            if origin:
                entry["origin"] = origin
            if values["description"]:
                entry["description"] = values["description"]
            devices = self.data["devices"]
            self.data["devices"] = {(values["name"] if key == name else key): (entry if key == name else item)
                                    for key, item in devices.items()}
            if name is None:
                self.data["devices"][values["name"]] = entry
            form.destroy()
            self.refresh([values["name"]])

        buttons = ttk.Frame(frame)
        buttons.grid(row=len(fields) + 1, column=0, columnspan=2, sticky="e", pady=px(10, 0))
        ttk.Button(buttons, text="Cancel", command=form.destroy).pack(side="right")
        ttk.Button(buttons, text="OK", style="Primary.TButton", command=accept).pack(side="right", padx=px(6))

    def apply(self):
        names = self.selected()
        if not names:
            self.status.configure(text="Select one or more devices to run.")
            return
        if self.path is None or not self.path.is_file() or json.loads(self.path.read_text()) != self.data:
            if not messagebox.askyesno("Device layouts", "Save the devices file before using it?",
                                       parent=self.window) or not self.save():
                return
        if self.on_apply is not None:
            self.on_apply(self.path, names)
        else:
            self.app.layout, self.app.devices = self.path, names
            self.app.refresh_editor()
        self.window.destroy()
