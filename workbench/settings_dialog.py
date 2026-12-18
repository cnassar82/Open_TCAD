"""Workbench Settings: simulators, run folder, display scale, SUPREM-IV options and run limits.

Everything a user would otherwise set as an environment variable lives here; values are saved in
tcad_paths.SETTINGS_FILE and an empty field keeps the built-in default.
"""

import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import file_dialogs
import run_guard
import tcad_paths
from ui_theme import fit_window, px


class SettingsDialog:
    def __init__(self, app):
        self.app = app
        self.saved = tcad_paths.load_settings()
        win = self.window = tk.Toplevel(app.root)
        win.title("Settings")
        fit_window(win, 760, 640, 600, 460)
        win.transient(app.root)
        tabs = ttk.Notebook(win)
        tabs.pack(fill="both", expand=True, padx=px(10), pady=px(10))
        self.values = {}

        paths = self.tab(tabs, "Simulators", "Leave a field empty to use the installed or built-in program.")
        suprem, (genius, genius_dir) = tcad_paths.suprem4(), tcad_paths.genius()
        self.path_row(paths, "suprem4", "SUPREM-IV launcher", suprem)
        self.path_row(paths, "genius", "Genius executable", genius)
        self.path_row(paths, "genius_dir", "Genius data folder (GENIUS_DIR)", genius_dir, folder=True)
        self.entry(paths, "genius_cores", "Genius CPU cores (MPI processes per run)", self.saved.get("genius_cores", ""),
                   f"Empty: 1. Up to {os.cpu_count() or 1}; for large 3D devices")
        self.path_row(paths, "projects", "Projects folder (takes effect after a restart)",
                      tcad_paths.projects_dir(), folder=True)
        self.path_row(paths, "runs", "Run folder override (empty: <project>/runs)",
                      tcad_paths.runs_override() or "<project>/runs", folder=True)
        self.entry(paths, "ui_scale", "Display scale (takes effect after a restart)", self.saved.get("ui_scale", ""),
                   "Empty: detected from the desktop. For example 1.5 on a high-resolution screen.")

        options = self.tab(tabs, "SUPREM-IV options",
                           "Applied to every SUPREM-IV run the workbench starts. Empty keeps the default shown.")
        saved_options = self.saved.get("suprem_options", {})
        for name, (label, default) in tcad_paths.SUPREM_OPTIONS.items():
            self.entry(options, ("suprem_options", name), label, saved_options.get(name, ""), f"Default {default}")

        limits = self.tab(tabs, "Run limits",
                          "A SUPREM-IV case that exceeds a limit is stopped and marked failed with the reason; "
                          "rerun it from DOE results after changing the deck or the limit.")
        saved_limits = self.saved.get("run_limits", {})
        for name, label in run_guard.LABELS.items():
            self.entry(limits, ("run_limits", name), label, saved_limits.get(name, ""),
                       f"Default {run_guard.DEFAULTS[name]:g}")

        footer = ttk.Frame(win, padding=px(10, 0, 10, 10))
        footer.pack(fill="x")
        ttk.Label(footer, text=f"Saved in {tcad_paths.SETTINGS_FILE}", style="Muted.TLabel").pack(side="left")
        ttk.Button(footer, text="Save", style="Primary.TButton", command=self.save).pack(side="right")
        ttk.Button(footer, text="Cancel", command=win.destroy).pack(side="right", padx=px(6))

    @staticmethod
    def tab(tabs, title, hint):
        frame = ttk.Frame(tabs, padding=px(12))
        tabs.add(frame, text=title)
        ttk.Label(frame, text=hint, style="Muted.TLabel", wraplength=px(680)).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=px(0, 10))
        frame.columnconfigure(1, weight=1)
        return frame

    def entry(self, frame, key, label, value, hint=""):
        row = frame.grid_size()[1]
        variable = tk.StringVar(self.window, value=str(value))
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=px(3))
        ttk.Entry(frame, textvariable=variable).grid(row=row, column=1, sticky="ew", padx=px(8), pady=px(3))
        if hint:
            # wrapped, so a long hint cannot squeeze the entry column to nothing
            ttk.Label(frame, text=hint, style="Muted.TLabel", wraplength=px(240)).grid(row=row, column=2, sticky="w")
        self.values[key] = variable
        return variable

    def path_row(self, frame, key, label, current, *, folder=False):
        variable = self.entry(frame, key, label, self.saved.get(key, ""))
        row = frame.grid_size()[1] - 1

        def browse():
            chosen = (file_dialogs.askdirectory(parent=self.window, initialdir=variable.get() or str(current)) if folder
                      else filedialog.askopenfilename(parent=self.window))
            if chosen:
                variable.set(chosen)
        ttk.Button(frame, text="Browse", command=browse).grid(row=row, column=2, sticky="w")
        ttk.Label(frame, text=f"In use: {current}", style="Muted.TLabel", wraplength=px(560)).grid(
            row=row + 1, column=1, columnspan=2, sticky="w", padx=px(8), pady=px(0, 6))

    def collect(self):
        settings = {key: value for key, value in self.saved.items()
                    if key not in {"suprem4", "genius", "genius_dir", "genius_cores", "projects", "runs",
                                   "ui_scale", "suprem_options", "run_limits"}}
        for key, variable in self.values.items():
            value = variable.get().strip()
            if not value:
                continue
            if isinstance(key, tuple):
                group, name = key
                try:
                    float(value)
                except ValueError:
                    raise ValueError(f"Enter a number for “{name}”.") from None
                settings.setdefault(group, {})[name] = value
            elif key == "genius_cores":
                if not value.isdigit() or not 1 <= int(value) <= (os.cpu_count() or 1):
                    raise ValueError(f"Enter Genius CPU cores as a whole number from 1 to {os.cpu_count() or 1}.")
                settings[key] = int(value)
            elif key == "ui_scale":
                try:
                    scale = float(value)
                except ValueError:
                    scale = 0
                if not 0.5 <= scale <= 4:
                    raise ValueError("Enter a display scale between 0.5 and 4.")
                settings[key] = value
            else:
                settings[key] = value
        return settings

    def save(self):
        try:
            tcad_paths.save_settings(self.collect())
        except (OSError, ValueError) as error:
            messagebox.showerror("Settings", str(error), parent=self.window)
            return
        self.app.status.set(f"Settings saved to {tcad_paths.SETTINGS_FILE}")
        self.window.destroy()
