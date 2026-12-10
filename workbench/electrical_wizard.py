"""Genius measurement forms."""

import re

import device_deck
from electrical import BIPOLAR, MEASUREMENTS, measurement_cards
from process_wizard import CardForm, ProcessWizard
from setup_wizard import SetupDialog
from runner import factors, render_deck
from tkinter import ttk
from ui_theme import px


class ElectricalWizard(SetupDialog):
    def __init__(self, app, kind, *, initial=None, on_save=None):
        self.kind, self.on_save = kind, on_save
        super().__init__(app, kind)
        hint = ("Numeric fields can use {{name=number}} to define DOE factors." if on_save else
                "Insert after the device model and METHOD cards, before END.")
        ttk.Label(self.body, text=hint,
                  style="Muted.TLabel").pack(anchor="w")
        region = ttk.Frame(self.body)
        region.pack(fill="both", expand=True, pady=px(6, 0))
        self.form = CardForm(ProcessWizard.scroll_form(region), self.refresh)
        deck = app.deck_text()
        names = sorted(set(re.findall(r"\b(?:ID|Label)\s*=\s*['\"]?([\w.:-]+)", deck, re.I)))

        def contact(name):
            matches = [label for label in names if name.lower() in label.lower()]
            return matches[0] if len(matches) == 1 else name

        terminals = (("Gate", "Body") if kind == MEASUREMENTS[3] else ("Emitter", "Base", "Collector")
                     if kind in BIPOLAR else ("Drain", "Gate", "Source"))
        for name in terminals:
            self.form.field(name.lower(), f"{name} electrode", default=contact(name))
        defaults = ("id_vds", "id_vgs", "bvdss", "cv", "gummel", "icvce")
        self.form.field("prefix", "Output prefix", default=defaults[MEASUREMENTS.index(kind)])
        if kind == MEASUREMENTS[4]:
            self.form.field("collector_bias", "Fixed VCE (V)", "Negative for a PNP.", default="2")
            self.form.field("start", "VBE start (V)", default="0")
            self.form.field("stop", "VBE stop (V)", "Gives peak gain, the IC and IB ideality factors and IS.",
                            default="0.9")
        elif kind == MEASUREMENTS[5]:
            self.form.field("levels", "Base currents (A)", "One IC–VCE curve per fixed base current, for example "
                            "1e-6, 2e-6, 3e-6 (negative for a PNP).", default="1e-6, 2e-6, 3e-6, 4e-6")
            self.form.field("stop", "VCE stop (V)", "Sweep starts at 0 V. Gives the gain and the Early voltage.",
                            default="10")
        elif kind == MEASUREMENTS[3]:
            self.form.field("start", "VG start (V)", "Negative end of the sweep (accumulation for an NMOS).",
                            default="-3")
            self.form.field("stop", "VG stop (V)", "Positive end of the sweep.", default="3")
            self.form.field("x_center", "Charge window centre x (µm)", "Optional. Middle of the gate oxide "
                            "under the gate; default: middle of the oxide.", default="")
            self.form.field("half_width", "Charge window half-width (µm)", "Gate charge is averaged over "
                            "the oxide within this distance.", default="0.2")
        elif kind == MEASUREMENTS[0]:
            self.form.field("levels", "Gate biases (V)", "Separate fixed VGS values with commas or spaces.",
                            default="0, 0.5, 1, 1.5, 2")
            self.form.field("stop", "VDS stop (V)", "Sweep starts at 0 V.", default="2")
        elif kind == MEASUREMENTS[1]:
            self.form.field("drain_bias", "Fixed VDS (V)", default="0.05")
            self.form.field("start", "VGS start (V)", default="0")
            self.form.field("stop", "VGS stop (V)", default="2")
            self.form.field("criterion", "VT current criterion (A)", "Optional. Use the total drain current "
                            "specified for your device and fixed VDS.", default="")
            self.form.field("drain_bias_high", "High VDS for DIBL (V)", "Optional. A second sweep at this "
                            "VDS (for example the supply) gives DIBL from the two constant-current VTs, "
                            "and Ion/Ioff at this VDS.", default="")
            self.form.field("body", "Body electrode", "Needed only for body biases.",
                            default=contact("Body") if any("body" in n.lower() for n in names) else "")
            self.form.field("body_biases", "Body biases (V)", "Optional. One transfer curve per VBS, for "
                            "example 0, -1, -2 for an NMOS (start with 0).", default="")
            self.form.field("phi_b", "2φF for body effect (V)", "Optional. With body biases, gives the "
                            "body-effect coefficient γ from the linear-extrapolation VTs.", default="")
        else:
            self.form.field("stop", "VDS stop (V)", "Apply the sign for your device; VGS is held at 0 V.", default="20")
            self.form.field("criterion", "Drain current criterion (A)", "Magnitude of total drain current in the run.",
                            default="2.5e-4")
            self.form.field("impact", "Impact ionization", choices=("Existing model", "Local", "Nonlocal"),
                            default="Existing model")
            self.form.field("region", "Semiconductor region", "Required when setting an impact model.",
                            default="Silicon")
        self.form.field("sweep_step", "Sweep step magnitude (V)", default="0.02" if kind == MEASUREMENTS[4] else "0.1")
        if kind not in {"BVDSS", MEASUREMENTS[3], MEASUREMENTS[5]}:
            self.form.field("ramp_step", "Bias ramp step magnitude (V)", default="0.1")
        self.preview_box()
        self.footer("Save test" if self.on_save else "Insert into deck", self.insert)
        for key, value in (initial or {}).items():
            if key in self.form.values:
                self.form.values[key].set(value)
        self.refresh()

    def get_values(self):
        return {name: var.get().strip() for name, var in self.form.values.items()}

    def insert(self):
        if not self.on_save and device_deck.is_device_file(self.app.path):   # a device file takes a test card
            try:
                card = device_deck.test_card(self.kind, self.get_values())
                device_deck.test(device_deck.tokens(card)[1], 0)
            except ValueError as error:
                self.show_preview("", str(error))
                return
            self.app.insert_command(card)
            self.window.destroy()
            return
        if not self.on_save:
            super().insert()
            return
        values = self.get_values()
        self.window.destroy()
        self.on_save(values)

    def refresh(self, *_):
        if not hasattr(self, "preview"):
            return
        try:
            args = self.get_values()
            if self.on_save:
                defaults = factors("\n".join(args.values()))
                args = {name: render_deck(value, defaults) for name, value in args.items()}
            self.show_preview(measurement_cards(self.kind, args),
                              "The emitter and the substrate stay at 0 V." if self.kind in BIPOLAR else
                              "Set the source and body biases to 0 V in the device deck.")
        except ValueError as error:
            self.show_preview("", str(error))
