"""Guided SUPREM4 process cards with a live deck preview."""

import tkinter as tk
from tkinter import ttk

import process_cards
from process_cards import ETCH_MODES, OPERATIONS, card_name, choice_label  # noqa: F401  (OPERATIONS: app.py)
from suprem_cards import catalog, key_file
from ui_theme import BG, code_widget, fit_window, px


class CardForm:
    def __init__(self, parent, changed):
        self.frame = parent
        self.changed = changed
        self.values = {}
        self.row = 0

    def reset_rows(self):
        for child in self.frame.winfo_children():
            child.destroy()
        self.row = 0

    def variable(self, name, default=""):
        if name not in self.values:
            value = tk.StringVar(self.frame, value=default)
            value.trace_add("write", self.changed)
            self.values[name] = value
        return self.values[name]

    def get(self, name):
        return self.values[name].get().strip() if name in self.values else ""

    def field(self, name, label, hint="", choices=None, default=""):
        variable = self.variable(name, default)
        ttk.Label(self.frame, text=label).grid(row=self.row, column=0, sticky="w", pady=px(4))
        if choices is None:
            control = ttk.Entry(self.frame, textvariable=variable, width=24)
        else:
            control = ttk.Combobox(self.frame, textvariable=variable, values=choices,
                                   state="readonly", width=23)
        control.grid(row=self.row, column=1, sticky="ew", padx=px(10), pady=px(4))
        ttk.Label(self.frame, text=hint, style="Muted.TLabel", wraplength=355).grid(
            row=self.row, column=2, sticky="w", pady=px(4))
        self.row += 1
        return control

    def spec(self, item):
        """A field from a process_cards field description."""
        choices = item.get("choices")
        display = None if choices is None else [c["label"] or c["value"] for c in choices]
        default = item.get("default", "")
        if choices is not None:
            default = next((c["label"] or c["value"] for c in choices if c["value"] == default), default)
        control = self.field(item["name"], item["label"], item.get("hint", ""), choices=display, default=default)
        if item.get("free"):
            control.configure(state="normal")   # a mask name not defined in the deck can be typed
        return control

    @staticmethod
    def choice_text(name):
        return choice_label(name)

    def choice(self, name):
        return self.get(name).partition(" · ")[0]

    def as_values(self):
        """{name: value} for process_cards: choices by parameter name."""
        return {name: self.choice(name) for name in self.values}


class ProcessWizard:
    def __init__(self, app, operation):
        self.app = app
        self.operation = operation
        self.cards = catalog(key_file())
        required = {"deposit", "diffuse", "etch", "method", self.card_name(operation)}
        if missing := required - self.cards.keys():
            raise ValueError("SUPREM4 catalog is missing " + ", ".join(sorted(missing)))
        self.card = self.cards[self.card_name(operation)]
        self.has_models = operation not in process_cards.NO_MODEL_OPERATIONS
        self.model_lines = []
        self.model_forms = {}
        self.etch_fields = []
        self.polygon = None
        self.points = ""
        self.window = tk.Toplevel(app.root)
        self.window.title(f"{operation} wizard")
        self.window.transient(app.root)
        fit_window(self.window, 860, 710, 720, 530)
        self.window.grab_set()
        body = ttk.Frame(self.window, padding=px(16))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=operation, style="Title.TLabel").pack(anchor="w")
        if self.has_models:
            self.tabs = ttk.Notebook(body)
            self.tabs.pack(fill="both", expand=True, pady=px(8, 10))
            step = ttk.Frame(self.tabs, padding=px(8))
            self.tabs.add(step, text="Process step")
        else:
            step = ttk.Frame(body, padding=px(0, 8, 0, 10))
            step.pack(fill="both", expand=True)
        self.step = CardForm(self.scroll_form(step), self.update_preview)
        self.build_step()

        if self.has_models:
            models = ttk.Frame(self.tabs, padding=px(8))
            self.tabs.add(models, text="Models and coefficients")
            heading = ttk.Frame(models)
            heading.pack(fill="x", pady=px(0, 8))
            names = process_cards.model_cards(self.cards)
            ttk.Label(heading, text="Model card").pack(side="left", padx=px(0, 8))
            self.model_choice = ttk.Combobox(heading, state="readonly", values=names, width=17)
            self.model_choice.set("method")
            self.model_choice.pack(side="left")
            self.model_choice.bind("<<ComboboxSelected>>", self.build_model)
            self.add_model = ttk.Button(heading, text="Queue model card", command=self.queue_model)
            self.add_model.pack(side="right")
            self.remove_model = ttk.Button(heading, text="Remove last queued", command=self.unqueue_model)
            self.remove_model.pack(side="right", padx=px(6))
            self.model_box = self.scroll_form(models)
            self.build_model()

        ttk.Label(body, text="Deck preview", style="Section.TLabel").pack(anchor="w")
        self.preview = code_widget(body, height=6, wrap="word", state="disabled", padx=px(10), pady=px(8))
        self.preview.pack(fill="x", pady=px(5, 7))
        footer = ttk.Frame(body)
        footer.pack(fill="x")
        self.notice = ttk.Label(footer, style="Muted.TLabel", wraplength=530)
        self.notice.pack(side="left")
        self.insert = ttk.Button(footer, text="Insert into deck", style="Primary.TButton", command=self.finish)
        self.insert.pack(side="right")
        ttk.Button(footer, text="Cancel", command=self.window.destroy).pack(side="right", padx=px(7))
        self.window.bind("<Escape>", lambda _: self.window.destroy())
        self.update_preview()

    @staticmethod
    def card_name(operation):
        return card_name(operation)

    @staticmethod
    def scroll_form(parent):
        region = ttk.Frame(parent)
        region.pack(fill="both", expand=True)
        canvas = tk.Canvas(region, bg=BG, highlightthickness=0, height=210)
        canvas.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(region, command=canvas.yview)
        scroll.pack(side="right", fill="y")
        canvas.configure(yscrollcommand=scroll.set)
        frame = ttk.Frame(canvas, padding=px(6, 2))
        frame.columnconfigure(2, weight=1)
        item = canvas.create_window(0, 0, anchor="nw", window=frame)
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(item, width=event.width))
        frame.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        for direction, movement in ((4, -4), (5, 4)):
            canvas.bind(f"<Button-{direction}>", lambda _, n=movement: canvas.yview_scroll(n, "units"))
            frame.bind(f"<Button-{direction}>", lambda _, n=movement: canvas.yview_scroll(n, "units"))
        return frame

    def build_step(self):
        form = self.step
        if self.operation == "Etch":
            form.field("mode", "Etch mode", "Choose how SUPREM4 defines the etch boundary.",
                       choices=tuple(ETCH_MODES.values()), default=ETCH_MODES["all"])
            self.etch_body = CardForm(ttk.Frame(form.frame), self.update_preview)
            self.etch_body.frame.columnconfigure(2, weight=1)
            self.etch_body.frame.grid(row=1, column=0, columnspan=3, sticky="ew")
            form.values["mode"].trace_add("write", self.build_etch)
            self.build_etch()
            return
        for item in process_cards.step_fields(self.cards, self.operation):
            form.spec(item)

    def etch_mode(self):
        return next(mode for mode, label in ETCH_MODES.items() if label == self.step.get("mode"))

    def build_etch(self, *_):
        if self.polygon is not None:
            self.points = self.polygon.get("1.0", "end-1c")
            self.polygon = None
        mode = self.etch_mode()
        form = self.etch_body
        form.reset_rows()
        for item in process_cards.etch_fields(self.card, mode, self.app.deck_text()):
            if item["name"] == "material":
                allowed = {c["value"] for c in item["choices"]}
                if form.choice("material") and form.choice("material") not in allowed:
                    form.values["material"].set("")
            if item["kind"] == "points":
                ttk.Label(form.frame, text=item["label"]).grid(row=form.row, column=0, sticky="nw", pady=px(5))
                self.polygon = code_widget(form.frame, height=5, width=25, padx=px(8), pady=px(6))
                self.polygon.grid(row=form.row, column=1, sticky="ew", padx=px(10), pady=px(5))
                ttk.Label(form.frame, text=item["hint"], style="Muted.TLabel", wraplength=355).grid(
                    row=form.row, column=2, sticky="w")
                self.polygon.insert("1.0", self.points)
                self.polygon.edit_modified(False)
                self.polygon.bind("<<Modified>>", self.polygon_changed)
                form.row += 1
            else:
                form.spec(item)
        self.update_preview()

    def polygon_changed(self, _):
        if self.polygon is not None and self.polygon.edit_modified():
            self.polygon.edit_modified(False)
            self.update_preview()

    def build_model(self, _=None):
        name = self.model_choice.get()
        if name not in self.model_forms:
            self.model_forms[name] = CardForm(self.model_box, self.update_preview)
        self.model = self.model_forms[name]
        self.model.reset_rows()
        for item in process_cards.model_fields(self.cards, name):
            self.model.spec(item)
        self.update_preview()

    def model_command(self, name=None):
        name = name or self.model_choice.get()
        return process_cards.model_command(self.cards, name, self.model_forms[name].as_values())

    def queue_model(self):
        try:
            if command := self.model_command():
                self.model_lines.append(command)
                del self.model_forms[self.model_choice.get()]
                self.build_model()
        except ValueError as error:
            self.notice.configure(text=str(error))

    def unqueue_model(self):
        if self.model_lines:
            self.model_lines.pop()
            self.update_preview()

    def step_command(self):
        if self.operation == "Etch":
            values = self.etch_body.as_values()
            if self.polygon is not None:
                values["points"] = self.polygon.get("1.0", "end-1c")
            return process_cards.step_command(self.cards, "Etch", values, mode=self.etch_mode())
        return process_cards.step_command(self.cards, self.operation, self.step.as_values())

    def update_preview(self, *_):
        if not hasattr(self, "preview"):
            return
        if self.has_models:
            self.remove_model.state(["!disabled"] if self.model_lines else ["disabled"])
            self.add_model.state(["disabled"])
        cards = list(self.model_lines)
        try:
            if self.has_models:
                for name in self.model_forms:
                    if draft := self.model_command(name):
                        cards.append(draft)
                        if name == self.model_choice.get():
                            self.add_model.state(["!disabled"])
            cards.append(self.step_command())
            self.insert.state(["!disabled"])
            note = "Model cards appear before the process step." if self.has_models else ""
        except ValueError as error:
            self.insert.state(["disabled"])
            note = str(error)
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", "\n".join(cards))
        self.preview.configure(state="disabled")
        self.notice.configure(text=note)

    def finish(self):
        value = self.preview.get("1.0", "end-1c")
        self.window.destroy()
        self.app.insert_command(value)

