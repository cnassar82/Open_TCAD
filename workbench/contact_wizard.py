"""Embed the existing graphical contact picker in the workbench."""

from pathlib import Path
import json
import tkinter as tk
from tkinter import ttk
import file_dialogs

from contact_export import (CALIBRATED_2026, CMOS180, MOBILITY_MODELS, TERMINALS, DeviceModels,
                            export_device)
from genius_contact_gui import ContactDialog, ContactGui
from implant_study import make_contact_map
from runner import ROOT
from ui_theme import fit_window, px



class DeviceModelPanel:
    """Controls for contact_export.DeviceModels, shared by Assign contacts and DOE projects."""

    def __init__(self, parent, root, models=None):
        models = models or DeviceModels()
        self.mobility = tk.StringVar(root)
        self.qf = tk.StringVar(root)
        self.statistics = tk.StringVar(root)
        self.damping = tk.BooleanVar(root)
        self.depletion = tk.BooleanVar(root)
        self.poly_max = tk.StringVar(root)
        self.vandort = tk.BooleanVar(root)
        self.contact_res = tk.StringVar(root)
        self.dit = tk.StringVar(root)
        self.frame = panel = ttk.LabelFrame(parent, text="Device models", padding=px(8, 4))
        rows = (("Mobility", ttk.Combobox(panel, textvariable=self.mobility, values=MOBILITY_MODELS,
                                          state="readonly", width=15)),
                ("Interface QF (cm⁻²)", ttk.Entry(panel, textvariable=self.qf, width=10)),
                ("Statistics", ttk.Combobox(panel, textvariable=self.statistics, values=("Boltzmann", "Fermi"),
                                            state="readonly", width=15)))
        for row, (label, widget) in enumerate(rows):
            ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", pady=px(2))
            widget.grid(row=row, column=1, sticky="ew", padx=px(6, 0), pady=px(2))
        checks = (("Potential damping (robust start)", self.damping),
                  ("Quantum correction (van Dort)", self.vandort),
                  ("Poly gate as semiconductor (gate depletion)", self.depletion))
        for row, (label, variable) in enumerate(checks, start=3):
            ttk.Checkbutton(panel, text=label, variable=variable).grid(
                row=row, column=0, columnspan=2, sticky="w", pady=px(2))
        ttk.Label(panel, text="Active poly limit (cm⁻³, 0 = none)").grid(row=6, column=0, sticky="w", pady=px(2))
        ttk.Entry(panel, textvariable=self.poly_max, width=10).grid(row=6, column=1, sticky="ew",
                                                                    padx=px(6, 0), pady=px(2))
        ttk.Label(panel, text="S/D contact resistance (Ω·µm)").grid(row=7, column=0, sticky="w", pady=px(2))
        ttk.Entry(panel, textvariable=self.contact_res, width=10).grid(row=7, column=1, sticky="ew",
                                                                       padx=px(6, 0), pady=px(2))
        ttk.Label(panel, text="Interface traps Dit (cm⁻² eV⁻¹)").grid(row=8, column=0, sticky="w", pady=px(2))
        ttk.Entry(panel, textvariable=self.dit, width=10).grid(row=8, column=1, sticky="ew",
                                                               padx=px(6, 0), pady=px(2))
        presets = ttk.Frame(panel)
        presets.grid(row=9, column=0, columnspan=2, sticky="ew", pady=px(4, 2))
        ttk.Button(presets, text="Calibrated 2026", command=lambda: self.set_models(CALIBRATED_2026)).pack(
            side="left", fill="x", expand=True)
        ttk.Button(presets, text="UCB CMOS180", command=lambda: self.set_models(CMOS180)).pack(
            side="left", fill="x", expand=True, padx=px(4, 0))
        panel.columnconfigure(1, weight=1)
        self.set_models(models)

    def set_models(self, models):
        self.mobility.set(models.mobility)
        self.qf.set(f"{models.qf:g}")
        self.statistics.set("Fermi" if models.fermi else "Boltzmann")
        self.damping.set(models.damping)
        self.depletion.set(models.poly_depletion)
        self.poly_max.set(f"{models.poly_active_max:g}")
        self.vandort.set(models.vandort)
        self.contact_res.set(f"{models.contact_res:g}")
        self.dit.set(f"{models.dit:g}")

    def models(self):
        try:
            qf = float(self.qf.get() or 0)
        except ValueError:
            raise ValueError("Enter the interface charge as a number, e.g. 1e10.") from None
        try:
            poly_max = float(self.poly_max.get() or 0)
        except ValueError:
            raise ValueError("Enter the active poly limit as a number, e.g. 2e19 (0 = none).") from None
        try:
            contact_res = float(self.contact_res.get() or 0)
        except ValueError:
            raise ValueError("Enter the contact resistance as a number of ohm um (0 = none).") from None
        try:
            dit = float(self.dit.get() or 0)
        except ValueError:
            raise ValueError("Enter the interface trap density as a number, e.g. 1e12 (0 = none).") from None
        models = DeviceModels(self.mobility.get(), qf, self.statistics.get() == "Fermi", self.damping.get(),
                              self.depletion.get(), poly_max, self.vandort.get(), contact_res, dit)
        models.check()
        return models

class PresetContactDialog(ContactDialog):
    def __init__(self, parent, options, name, kind):
        self.options = dict(options)
        super().__init__(parent, "Assign contact", name, kind)

    def body(self, master):
        picker = ttk.Frame(master)
        picker.pack(fill="x", pady=px(2, 4))
        ttk.Label(picker, text="Terminal").pack(side="left", padx=px(4))
        choice = ttk.Combobox(picker, state="readonly", values=(*self.options, "Custom"), width=16)
        choice.set(self.default_name if self.default_name in self.options else "Custom")
        choice.pack(side="left", padx=px(8))
        fields = ttk.Frame(master)
        fields.pack(fill="both", expand=True)
        entry = super().body(fields)

        def select(_):
            name = choice.get()
            if name in self.options:
                self.name_var.set(name)
                self.kind_var.set(self.options[name])
            else:
                self.name_var.set("")
                entry.focus_set()

        choice.bind("<<ComboboxSelected>>", select)
        return entry


class ContactWizard(ContactGui):
    def __init__(self, app, structure):
        self.app = app
        window = tk.Toplevel(app.root)
        window.transient(app.root)
        fit_window(window, 1160, 730, 790, 510)
        self.preset = tk.StringVar(window, value="MOSFET")
        self.next_terminal = tk.StringVar(window)
        try:
            super().__init__(window, structure, suggest=False)
        except (OSError, RuntimeError, ValueError, KeyError, IndexError):
            window.destroy()
            raise
        window.title(f"Assign contacts | {structure.name}")

    def _build_widgets(self):
        bar = ttk.Frame(self.root, style="Toolbar.TFrame", padding=px(12, 8))
        bar.pack(fill="x", padx=px(8), pady=px(8, 0))
        ttk.Label(bar, text="Device type", style="Toolbar.TLabel").pack(side="left", padx=px(0, 7))
        selector = ttk.Combobox(bar, values=tuple(TERMINALS), textvariable=self.preset,
                                state="readonly", width=12)
        selector.pack(side="left")
        ttk.Label(bar, textvariable=self.next_terminal, style="Toolbar.TLabel").pack(side="left", padx=px(10))
        selector.bind("<<ComboboxSelected>>", lambda _: self.update_terminals())
        super()._build_widgets()
        self._build_model_panel()
        self.save_button.configure(text="Generate Genius deck", style="Primary.TButton")
        ttk.Button(self.save_button.master, text="Save contact map", command=self.save_map).pack(
            fill="x", pady=px(5, 0))

    def _build_model_panel(self):
        """Genius physics for the generated deck (contact_export.DeviceModels)"""
        self.model_panel = DeviceModelPanel(self.save_button.master, self.root)
        self.model_panel.frame.pack(fill="x", pady=px(14, 0), before=self.save_button)

    def models(self):
        return self.model_panel.models()

    def pending(self):
        used = {contact.name.casefold() for contact in self.contacts}
        return [(name, kind) for name, kind in TERMINALS[self.preset.get()] if name.casefold() not in used]

    def update_terminals(self):
        pending = self.pending()
        text = "To assign: " + ", ".join(name for name, _ in pending) if pending else "Custom contact names accepted"
        self.next_terminal.set(text)

    def refresh_contacts(self):
        super().refresh_contacts()
        self.update_terminals()

    def ask_contact(self, default_name, default_kind):
        pending = self.pending()
        if pending:
            default_name, default_kind = pending[0]
        return PresetContactDialog(self.root, pending, default_name, default_kind)

    def save_outputs(self):
        # Leave the current editor untouched when the user cancels saving it or the export.
        if not self.app.confirm_save():
            return
        destination = file_dialogs.askdirectory(parent=self.root, title="Choose a folder for the Genius device",
                                               initialdir=ROOT / "tmp")
        if not destination:
            return
        try:
            deck, tif = export_device(Path(destination), self.path, self.nodes, self.tris, self.regions,
                                      self.sol_codes, self.sol_rows, self.contacts, self.models())
            self.app.load_generated_device(deck, tif)
        except (OSError, RuntimeError, ValueError, KeyError) as error:
            self.app.error(error, self.root)
            return
        self.root.destroy()

    def save_map(self):
        try:
            recipe = make_contact_map(self.nodes, self.tris, self.regions, self.contacts)
            chosen = file_dialogs.asksaveasfilename(
                parent=self.root, title="Save contact map", initialdir=self.path.parent,
                initialfile=f"{self.path.stem}.contacts.json", defaultextension=".json",
                filetypes=[("Contact map", "*.json")],
            )
            if chosen:
                Path(chosen).write_text(json.dumps(recipe, indent=2) + "\n", encoding="utf-8")
                self.status.set(f"Saved {Path(chosen).name}")
        except (OSError, ValueError, KeyError) as error:
            self.app.error(error, self.root)
