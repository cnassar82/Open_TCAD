"""Native deck editor, design of experiments, and results workbench."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import os
import re
import shutil
import queue
import subprocess
import sys
import threading
from tempfile import mkdtemp
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from curves import read_table
from deck_report import EDITOR_FILENAME, FILENAME as REPORT_FILENAME, REPORT_FILES, write_report
from implant_study import (FLOW_RESULTS, OUTPUT as STUDY_OUTPUT, RESULTS as STUDY_RESULTS, deck_project,
                           retry_study, start_study)
import device_deck
import tcad_paths
from study_dialog import StudyDialog
from doping import DopingDialog
from measurements import MeasurementDialog
from electrical import MEASUREMENTS, column_index
from electrical_wizard import ElectricalWizard
from extraction_dialog import ExtractionDialog
from report_dialog import ReportDialog
from process_inspector import ProcessInspector
import deck_points
from process_wizard import OPERATIONS, ProcessWizard
from runner import (
    FACTOR, NAME, NUMBER, ROOT, RUNS, Job, render_deck, artifact_paths, design, factors,
    device_cases, infer_engine, local_suprem_inputs, local_tif_inputs, prepare_batch, restart_cut,
    restart_options, save_batch, uses_masks,
)
from device_layouts import DeviceDialog, find_devices_file, first_device
import new_project
import file_dialogs
from suprem_cards import STRING, Parameter, parameter_token
from setup_wizard import MaskWizard, StructureWizard

from ui_theme import (
    BG, CODE_GUTTER, CODE_MUTED, CURVES, EDGE, ERROR, FG, MUTED, PANEL,
    SELECTION, SUCCESS, SYNTAX, TINT, WARNING, apply_theme, code_widget, menu_widget,
    style_table, figure_canvas, fit_window, has_scalable_fonts, px,
)

EXAMPLES = tcad_paths.examples_dir()
PROJECTS = tcad_paths.projects_dir()
STUDY_DECK = "process.in"   # the case deck name of a process-to-device run (implant_study.start_study)


def example_projects():
    """The shipped example flows, in the order of decks/examples.json: decks/<flow>/process.in with
    per-device Genius files in genius/. Without the list, every such folder."""
    manifest = EXAMPLES / "examples.json"
    if manifest.is_file():
        decks = [EXAMPLES / flow / "process.in" for flow in json.loads(manifest.read_text(encoding="utf-8"))["examples"]]
    else:
        decks = sorted(EXAMPLES.glob("*/process.in"))
    return [path for path in decks if path.is_file() and (path.parent / device_deck.FOLDER).is_dir()]


def project_title(path):
    """The deck's report title (its first `#| # ` line), else its folder name."""
    try:
        with path.open(encoding="utf-8") as stream:
            return next((line[4:].strip() for line in stream if line.startswith("#| # ")), path.parent.name)
    except OSError:
        return path.parent.name
SAMPLE = Path(__file__).with_name("templates") / "starter.in"   # the deck shown at start-up
VIEWER = ROOT / "suprem_viewer/suprem_viewer.py"
PLOT_FILES = {".csv", ".tsv", ".dat"}
MESH_FILES = {".str", ".vtu", ".tif3d"}
CARDS = {
    "SUPREM4": {
        "Mesh line": "line x loc=0.0 spac=0.1 tag=left",
        "Silicon region": "region silicon xlo=left xhi=right ylo=surf yhi=back",
        "Initialize wafer": "initialize boron conc=1e15",
    },
    "Genius": {
        "Import mesh": "IMPORT TIFFile=device.tif",
        "Method": "METHOD Type=DDML1 NS=Basic LS=MUMPS MaxIt=30",
        "Solve equilibrium": "SOLVE Type=Equilibrium",
        "Voltage sweep": (
            "SOLVE Type=DC Vscan=Anode Vstart=0 Vstep=0.05 Vstop=1.2 out.prefix=forward_iv"
        ),
        "Export structure": "EXPORT VTKFile=final.vtu",
        "End deck": "END",
    },
}
TOKEN = re.compile(
    r"(?P<report>^[ \t]*#\|.*)|(?P<comment>[#!].*)|(?P<factor>" + FACTOR.pattern + r")|"
    r"(?P<command>^\s*[\w.]+)|(?P<key>[\w.]+(?=\s*=))|"
    r"(?P<number>(?<![\w.])" + NUMBER + r"(?![\w.]))",
    re.M,
)


def scrollable(parent, widget, horizontal=False):
    parent.rowconfigure(0, weight=1)
    parent.columnconfigure(0, weight=1)
    widget.grid(row=0, column=0, sticky="nsew")
    vertical = ttk.Scrollbar(parent, orient="vertical", command=widget.yview)
    vertical.grid(row=0, column=1, sticky="ns")
    widget.configure(yscrollcommand=vertical.set)
    if horizontal:
        bar = ttk.Scrollbar(parent, orient="horizontal", command=widget.xview)
        bar.grid(row=1, column=0, sticky="ew")
        widget.configure(xscrollcommand=bar.set)


class EditorTab:
    """One open file tab in the Deck editor, keeping its own widget, undo stack and deck state."""

    def __init__(self, frame, gutter, editor, *, path=None, saved="", engine="SUPREM4",
                 inputs=None, layout=None, devices=None):
        self.frame = frame
        self.gutter = gutter
        self.editor = editor
        self.path = path
        self.saved = saved
        self.engine = engine
        self.inputs = list(inputs or [])
        self.layout = layout
        self.devices = list(devices or [])
        self._dirty = False

    @property
    def text(self):
        return self.editor.get("1.0", "end-1c")

    @property
    def dirty(self):
        self._dirty = self.text != self.saved
        return self._dirty


class Workbench:
    def __init__(self, root):
        self.root = root
        self.root.title("Open TCAD Workbench")
        apply_theme(root)
        fit_window(self.root, 1370, 870, 960, 580)
        self.path = None
        self.saved = ""
        self.inputs = []
        self.layout = None
        self.devices = []
        self.tabs = []
        self.active_tab = None
        self._tab_signature = None
        self.editor = None
        self.gutter = None
        self.jobs = {}
        self.batches = {}
        self.batch_dirs = {}
        self.deck_files = {}
        self.library_folders = {}
        self.highlight_pending = None
        self.log_position = None
        self.viewed_case = None
        self.closing = False
        self.engine = tk.StringVar(value="SUPREM4")
        self.status = tk.StringVar(value="Ready")
        self.deck_label = tk.StringVar()
        self.input_label = tk.StringVar()
        self.device_label = tk.StringVar()
        self.cursor_label = tk.StringVar()

        self.build()
        try:
            PROJECTS.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        self.load_history()
        self.populate_library()
        self.create_tab(None, "", engine="SUPREM4")   # start with a blank untitled tab
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind("<Control-o>", lambda _: self.open_deck())
        self.root.bind("<Control-s>", lambda _: self.save_deck())
        self.root.bind("<Control-w>", lambda _: (self.close_tab(), "break")[1])
        self.root.bind("<Control-W>", lambda _: (self.close_tab(), "break")[1])
        self.root.bind("<Control-Tab>", lambda _: (self.cycle_tab(1), "break")[1])
        self.root.bind("<Control-ISO_Left_Tab>", lambda _: (self.cycle_tab(-1), "break")[1])
        self.root.bind("<Control-Shift-Tab>", lambda _: (self.cycle_tab(-1), "break")[1])
        self.root.bind("<Control-f>", self.open_find)
        self.root.bind("<Control-F>", self.open_find)
        self.root.bind("<F3>", lambda _: self.find_step(1))
        self.root.bind("<Shift-F3>", lambda _: self.find_step(-1))
        self.root.bind("<F5>", lambda _: self.submit())
        self.root.bind("<Shift-F5>", lambda _: self.stop_latest())
        self.root.bind("<F6>", lambda _: self.run_to_cursor())
        self.root.after(200, self.tick)

    def build(self):
        top = ttk.Frame(self.root, style="Header.TFrame", padding=px(24, 15, 22, 15))
        top.pack(fill="x")
        ttk.Label(top, text="Open TCAD Workbench", style="Header.TLabel").pack(side="left")
        ttk.Button(top, text="Settings", style="Header.TButton",
                   command=self.open_settings).pack(side="right", padx=px(8, 0))
        ttk.Button(top, text="Open result", style="Header.TButton",
                   command=self.open_result).pack(side="right", padx=px(8, 0))
        ttk.Button(top, text="Structure viewer", style="Header.TButton",
                   command=self.open_viewer).pack(side="right")
        examples = ttk.Menubutton(top, text="Examples")
        examples.pack(side="right", padx=px(8, 0))
        example_menu = menu_widget(examples)
        projects = example_projects()
        for project in projects:
            example_menu.add_command(label=project_title(project),
                                     command=lambda path=project: self.open_example(path))
        if not projects:
            example_menu.add_command(label="No example projects found", state="disabled")
        examples.configure(menu=example_menu)
        study = ttk.Menubutton(top, text="Process-to-device DOE")
        study.pack(side="right", padx=px(8, 0))
        study_menu = menu_widget(study)
        study_menu.add_command(label="New DOE project", command=self.open_study)
        study_menu.add_command(label="Open saved project", command=lambda: self.open_study(reopen=True))
        study.configure(menu=study_menu)
        report = ttk.Menubutton(top, text="Report")
        report.pack(side="right", padx=px(8, 0))
        report_menu = menu_widget(report)
        report_menu.add_command(label="Insert Markdown", command=lambda: self.insert_report_notes(markdown=True))
        report_menu.add_command(label="Insert report data", command=self.insert_report_notes)
        report_menu.add_command(label="Reusable measurements", command=self.open_measurements)
        report_menu.add_separator()
        report_menu.add_command(label="Preview report (no run data)", command=self.preview_report)
        report_menu.add_command(label="Build project report (all devices)", command=self.build_project_report)
        report_menu.add_command(label="Build case report (from current editor)",
                                command=lambda: self.build_case_report(editor=True))
        report_menu.add_command(label="Build case report (from saved run snapshot)", command=self.build_case_report)
        report.configure(menu=report_menu)
        ttk.Combobox(top, textvariable=self.engine, values=tuple(CARDS), state="readonly",
                     width=10).pack(side="right", padx=px(12))
        ttk.Label(top, text="Simulator", style="HeaderMeta.TLabel").pack(side="right")

        footer = ttk.Frame(self.root, style="Surface.TFrame", padding=px(20, 8))
        footer.pack(side="bottom", fill="x")
        ttk.Separator(self.root).pack(side="bottom", fill="x")
        ttk.Label(footer, textvariable=self.status, style="PanelMuted.TLabel").pack(side="left")
        ttk.Label(footer, text="Ctrl+S  Save   /   F5  Run deck   /   F6  Run to cursor line   /   Shift+F5  Stop",
                  style="PanelMuted.TLabel").pack(side="right")

        body = ttk.Panedwindow(self.root, orient="horizontal")
        body.pack(fill="both", expand=True, padx=px(18), pady=px(14, 10))
        sidebar = ttk.Frame(body, style="Panel.TFrame", padding=px(12, 12, 12, 8), width=px(230))
        body.add(sidebar, weight=0)
        center = ttk.Frame(body)
        body.add(center, weight=4)
        sidebar.pack_propagate(False)

        library_header = ttk.Frame(sidebar, style="Surface.TFrame")
        library_header.pack(fill="x", pady=px(0, 10))
        ttk.Label(library_header, text="Deck library", style="PanelHeading.TLabel").pack(side="left")
        ttk.Button(library_header, text="Refresh", command=self.populate_library).pack(side="right")
        library_actions = ttk.Frame(sidebar, style="Surface.TFrame")
        library_actions.pack(fill="x", pady=px(0, 10))
        ttk.Button(library_actions, text="New", command=self.new_deck).pack(side="left")
        ttk.Button(library_actions, text="Open", command=self.open_deck).pack(side="left", padx=px(5))
        ttk.Button(library_actions, text="New project…", command=self.new_project).pack(side="left")
        ttk.Separator(sidebar).pack(fill="x", pady=px(0, 6))
        library = ttk.Frame(sidebar, style="Surface.TFrame")
        library.pack(fill="both", expand=True)
        self.library = ttk.Treeview(library, show="tree", selectmode="browse")
        self.library.column("#0", width=px(195))
        scrollable(library, self.library, horizontal=True)
        self.library.bind("<Double-1>", self.open_library)
        self.library.bind("<Return>", self.open_library)
        ttk.Label(sidebar, text="Double-click a deck to open it.",
                  style="PanelMuted.TLabel").pack(anchor="w", pady=px(9, 0))

        self.workspace = ttk.Notebook(center)
        self.workspace.pack(fill="both", expand=True)
        editor = ttk.Frame(self.workspace, padding=px(12))
        self.workspace.add(editor, text="Deck editor")
        self.build_editor(editor)
        self.results = ttk.Frame(self.workspace, padding=px(12))
        self.workspace.add(self.results, text="Run results")
        self.build_results()

    def build_editor(self, parent):
        actions = ttk.Frame(parent)
        actions.pack(fill="x", pady=px(0, 10))
        ttk.Label(actions, textvariable=self.deck_label, style="Section.TLabel").pack(side="left")
        self.stop_button = ttk.Button(actions, text="Stop", command=self.stop_latest, state="disabled")
        self.stop_button.pack(side="right", padx=px(6, 0))
        ttk.Button(actions, text="Run deck", style="Primary.TButton",
                   command=self.submit).pack(side="right")
        ttk.Button(actions, text="Restart…", command=self.open_restart).pack(side="right", padx=px(6))
        ttk.Button(actions, text="Run to line", command=self.run_to_cursor).pack(side="right")
        ttk.Button(actions, text="Design DOE", command=self.open_doe).pack(side="right", padx=px(6))
        ttk.Button(actions, text="Save as", command=lambda: self.save_deck(True)).pack(side="right")
        ttk.Button(actions, text="Save", command=self.save_deck).pack(side="right", padx=px(6))

        tools = ttk.Frame(parent, style="Toolbar.TFrame", padding=px(8, 6))
        tools.pack(fill="x", pady=px(0, 6))
        insert = ttk.Menubutton(tools, text="Insert command", direction="below")
        insert.pack(side="left")
        menu = menu_widget(insert)
        menu.configure(postcommand=lambda: self.populate_commands(menu))
        insert.configure(menu=menu)
        process = ttk.Menubutton(tools, text="Process wizards", direction="below")
        process.pack(side="left", padx=px(6, 0))
        process_menu = menu_widget(process)
        process_menu.add_command(label="Set up starting structure", command=self.open_structure_wizard)
        process_menu.add_command(label="Import GDS mask edges", command=self.open_mask_wizard)
        process_menu.add_command(label="Assign contacts to checkpoint", command=self.choose_contact_structure)
        process_menu.add_command(label="Extrude 2D device to 2.5D…", command=self.open_extrude_3d_wizard)
        process_menu.add_command(label="Inspect process", command=self.inspect_process)
        process_menu.add_command(label="Inspect saved process folder", command=self.inspect_saved_process)
        process_menu.add_command(label="Run with step log", command=lambda: self.submit(trace=True))
        process_menu.add_separator()
        for operation in OPERATIONS:
            process_menu.add_command(label=f"{operation}",
                                     command=lambda value=operation: self.open_process_wizard(value))
        process.configure(menu=process_menu)
        electrical_menu = menu_widget(process)
        for kind in MEASUREMENTS:
            electrical_menu.add_command(label=f"{kind}", command=lambda value=kind: ElectricalWizard(self, value))
        electrical_menu.add_separator()
        electrical_menu.add_command(label="Assign contacts to checkpoint", command=self.choose_contact_structure)
        electrical_menu.add_command(label="Extrude 2D device to 2.5D…", command=self.open_extrude_3d_wizard)

        def update_process_menu(*_):
            if self.engine.get() == "SUPREM4":
                process.configure(text="Process wizards", menu=process_menu)
            else:
                process.configure(text="Electrical wizards", menu=electrical_menu)

        self.engine.trace_add("write", update_process_menu)
        update_process_menu()
        ttk.Button(tools, text="Mark factor", command=self.mark_factor).pack(side="left", padx=px(6))
        ttk.Button(tools, text="Extra files…", command=self.choose_inputs).pack(side="left")
        ttk.Label(tools, textvariable=self.input_label, style="Toolbar.TLabel").pack(side="left", padx=px(8))
        ttk.Button(tools, text="Devices", command=self.choose_devices).pack(side="left")
        ttk.Label(tools, textvariable=self.device_label, style="Toolbar.TLabel").pack(side="left", padx=px(8))
        ttk.Label(tools, textvariable=self.cursor_label, style="Toolbar.TLabel").pack(side="right", padx=px(6, 0))

        self.tab_bar = tk.Frame(parent, bg=BG)
        self.tab_bar.pack(fill="x", pady=px(0, 4))

        self.find_bar = ttk.Frame(parent, style="Toolbar.TFrame", padding=px(10, 6))
        self.find_var = tk.StringVar(self.root)
        self.find_case = tk.BooleanVar(self.root, value=False)
        self.find_count = tk.StringVar(self.root, value="")
        self.find_matches = []
        self.find_index = -1
        ttk.Label(self.find_bar, text="Find:", style="Toolbar.TLabel").pack(side="left", padx=px(0, 6))
        self.find_entry = ttk.Entry(self.find_bar, textvariable=self.find_var, width=28)
        self.find_entry.pack(side="left", padx=px(0, 6))
        ttk.Button(self.find_bar, text="Prev", command=lambda: self.find_step(-1)).pack(side="left")
        ttk.Button(self.find_bar, text="Next", command=lambda: self.find_step(1)).pack(side="left", padx=px(4, 8))
        ttk.Checkbutton(self.find_bar, text="Match case", variable=self.find_case,
                        command=self.update_find).pack(side="left", padx=px(0, 10))
        ttk.Label(self.find_bar, textvariable=self.find_count, style="Toolbar.TLabel").pack(side="left")
        ttk.Button(self.find_bar, text="×", width=3, command=self.close_find).pack(side="right")
        self.find_var.trace_add("write", lambda *_: self.update_find())
        self.find_entry.bind("<Return>", lambda _: (self.find_step(1), "break")[1])
        self.find_entry.bind("<Shift-Return>", lambda _: (self.find_step(-1), "break")[1])
        self.find_entry.bind("<Escape>", lambda _: (self.close_find(), "break")[1])

        self.editor_frame = ttk.Frame(parent)
        self.editor_frame.pack(fill="both", expand=True)
        self.run_menu = menu_widget(self.root)
        self.run_menu.add_command(label="Run to this line", command=self.run_to_cursor)
        self.run_menu.add_command(label="Restart from a checkpoint before this line", command=self.open_restart)
        self.run_menu.add_separator()
        self.run_menu.add_command(label="Stop the latest run", command=self.stop_latest)

    def _make_editor_pane(self):
        frame = ttk.Frame(self.editor_frame)
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)
        gutter = tk.Canvas(frame, width=px(52), bg=CODE_GUTTER, highlightthickness=0)
        gutter.grid(row=0, column=0, sticky="ns")
        editor = code_widget(frame, undo=True, padx=px(12), pady=px(8))
        editor.grid(row=0, column=1, sticky="nsew")
        vertical = ttk.Scrollbar(frame, command=editor.yview)
        vertical.grid(row=0, column=2, sticky="ns")
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=editor.xview)
        horizontal.grid(row=1, column=1, sticky="ew")

        def yscroll(first, last):
            vertical.set(first, last)
            if editor is self.editor:
                self.draw_lines()
        editor.configure(yscrollcommand=yscroll, xscrollcommand=horizontal.set)
        for tag, color in SYNTAX.items():
            editor.tag_configure(tag, foreground=color)
        editor.tag_configure("find_match", background="#4a3f1f", foreground="#ffffff")
        editor.tag_configure("find_current", background="#d69e2e", foreground="#101b2b")
        editor.tag_raise("sel")
        editor.bind("<<Modified>>", self.modified)
        editor.bind("<Configure>", lambda _: self.draw_lines() if editor is self.editor else None)
        editor.bind("<KeyRelease>", self.show_cursor)
        editor.bind("<ButtonRelease-1>", self.show_cursor)
        editor.bind("<Button-3>", self.show_run_menu)
        return frame, gutter, editor

    def build_results(self):
        head = ttk.Frame(self.results)
        head.pack(fill="x", pady=px(0, 9))
        ttk.Label(head, text="Run history", style="Section.TLabel").pack(side="left")
        ttk.Button(head, text="Open case folder", command=self.open_case_folder).pack(side="right")
        ttk.Button(head, text="Inspect process", command=lambda: self.inspect_process(result=True)).pack(side="right")
        ttk.Button(head, text="Stop batch", command=self.cancel_batch).pack(side="right", padx=px(6))
        delete = ttk.Menubutton(head, text="Delete")
        delete.pack(side="right")
        delete_menu = menu_widget(delete)
        delete_menu.add_command(label="Delete selected runs…", command=self.delete_selected_runs)
        delete_menu.add_command(label="Delete all finished runs…", command=self.delete_finished_runs)
        delete.configure(menu=delete_menu)
        cases = ttk.Menubutton(head, text="DOE results")
        cases.pack(side="right", padx=px(6))
        case_menu = menu_widget(cases)
        case_menu.add_command(label="Open response table", command=self.view_flow_results)
        case_menu.add_command(label="Analyze responses", command=self.analyze_flow)
        case_menu.add_command(label="Export response CSV", command=self.export_study)
        case_menu.add_command(label="Plot VT versus dose (implant study)", command=self.plot_study)
        case_menu.add_command(label="Rerun failed or canceled cases", command=self.retry_flow)
        cases.configure(menu=case_menu)

        table = ttk.Frame(self.results)
        table.pack(fill="both", expand=True)
        self.runs = ttk.Treeview(table, columns=("state", "settings", "vt", "time"), height=7)
        for col, label, width in (
            ("#0", "Batch / case", 285), ("state", "Status", 110),
            ("settings", "Engine / factor values", 245), ("vt", "VT (V) / status", 176), ("time", "Elapsed", 75),
        ):
            self.runs.heading(col, text=label, anchor="w")
            self.runs.column(col, width=px(width), stretch=col in {"#0", "settings"})
        style_table(self.runs)
        self.runs.tag_configure("batch", background=TINT)
        for state, color in (("Completed", SUCCESS), ("Running", WARNING), ("Failed", ERROR)):
            self.runs.tag_configure(state, foreground=color)
        scrollable(table, self.runs, horizontal=True)
        self.runs.bind("<<TreeviewSelect>>", self.case_changed)
        self.runs.bind("<Delete>", self.delete_selected_runs)

        details = ttk.Notebook(self.results)
        details.pack(fill="both", expand=True, pady=px(10, 0))
        self.details = details
        self.log_tab = ttk.Frame(details, padding=px(3, 4))
        details.add(self.log_tab, text="Simulator log")
        self.log = code_widget(self.log_tab, state="disabled", height=9, padx=px(9), pady=px(7))
        scrollable(self.log_tab, self.log, horizontal=True)

        self.artifact_tab = ttk.Frame(details, padding=px(3, 4))
        details.add(self.artifact_tab, text="Output Files")
        controls = ttk.Frame(self.artifact_tab, style="Toolbar.TFrame", padding=px(6))
        controls.pack(fill="x", pady=px(0, 5))
        ttk.Button(controls, text="Open selected", command=self.open_artifact).pack(side="left")
        ttk.Button(controls, text="Compare DOE curves", command=self.compare_curves).pack(side="left", padx=px(7))
        ttk.Button(controls, text="New deck from checkpoint", command=self.resume_checkpoint).pack(side="left")
        measurement = ttk.Menubutton(controls, text="Measurements")
        measurement.pack(side="left", padx=px(7))
        measure_menu = menu_widget(measurement)
        measure_menu.add_command(label="Measure doping points", command=self.measure_doping)
        measure_menu.add_command(label="Reusable measurements", command=self.open_measurements)
        measurement.configure(menu=measure_menu)
        ttk.Button(controls, text="Assign contacts", command=self.assign_artifact_contacts).pack(side="left")
        ttk.Button(controls, text="Refresh", command=self.refresh_artifacts).pack(side="right")
        file_table = ttk.Frame(self.artifact_tab)
        file_table.pack(fill="both", expand=True)
        self.artifacts = ttk.Treeview(file_table, columns=("type",), show="tree headings", height=6)
        style_table(self.artifacts)
        self.artifacts.heading("#0", text="File", anchor="w")
        self.artifacts.heading("type", text="Format", anchor="w")
        self.artifacts.column("#0", width=px(380))
        self.artifacts.column("type", width=px(100), stretch=False)
        scrollable(file_table, self.artifacts)
        self.artifacts.bind("<Double-1>", lambda _: self.open_artifact())

        self.extracted_tab = ttk.Frame(details, padding=px(3, 4))
        details.add(self.extracted_tab, text="Extracted Results")
        controls = ttk.Frame(self.extracted_tab, style="Toolbar.TFrame", padding=px(6))
        controls.pack(fill="x", pady=px(0, 5))
        ttk.Button(controls, text="Export CSV", command=self.export_extracted).pack(side="left")
        ttk.Button(controls, text="Recalculate", command=lambda: self.refresh_extracted(force=True)).pack(
            side="left", padx=px(7))
        self.extracted_note = tk.StringVar()
        ttk.Label(controls, textvariable=self.extracted_note, style="PanelMuted.TLabel").pack(side="left")
        result_table = ttk.Frame(self.extracted_tab)
        result_table.pack(fill="both", expand=True)
        self.extracted = ttk.Treeview(result_table, columns=("value", "unit", "reference", "deviation", "detail"),
                                      show="tree headings", height=6)
        style_table(self.extracted)
        for column, label, width in (("#0", "Quantity", 300), ("value", "Value", 110), ("unit", "Unit", 80),
                                     ("reference", "Reference", 110), ("deviation", "Deviation", 120),
                                     ("detail", "Condition / file / source", 360)):
            self.extracted.heading(column, text=label, anchor="w")
            self.extracted.column(column, width=px(width), stretch=column in {"#0", "detail"})
        for state, color in (("agrees", SUCCESS), ("close", WARNING), ("differs", ERROR)):
            self.extracted.tag_configure(state, foreground=color)
        scrollable(result_table, self.extracted, horizontal=True)
        self.extracted_rows, self.extracted_signature, self.extracted_serial = [], None, 0
        self.extracted_results = queue.Queue()   # (serial, rows, problem) from the worker thread
        def details_tab_changed(_=None):
            if details.select() == str(self.artifact_tab):
                self.refresh_artifacts()
            elif details.select() == str(self.extracted_tab):
                self.refresh_extracted()
        details.bind("<<NotebookTabChanged>>", details_tab_changed)

    def populate_library(self):
        expanded = {directory for directory, iid in self.library_folders.items()
                    if self.library.exists(iid) and self.library.item(iid, "open")}
        self.library.delete(*self.library.get_children())
        self.deck_files.clear()
        self.library_folders.clear()
        if not PROJECTS.is_dir():
            return
        folders = self.library_folders
        current = self.path.absolute() if self.path else None
        for path in sorted(PROJECTS.rglob("*")):
            if path.suffix.lower() not in {".in", ".inp"} or not path.is_file():
                continue
            relative = path.relative_to(PROJECTS)
            if "runs" in relative.parts[:-1]:   # skip per-project simulation output folders
                continue
            parent = ""
            for i in range(1, len(relative.parts)):
                directory = relative.parts[:i]
                if directory not in folders:
                    folders[directory] = self.library.insert(
                        parent, "end", text=directory[-1], open=(directory in expanded)
                    )
                parent = folders[directory]
            iid = self.library.insert(parent, "end", text=path.name)
            self.deck_files[iid] = path
            if current is not None and path.absolute() == current:
                for i in range(1, len(relative.parts)):
                    self.library.item(folders[relative.parts[:i]], open=True)
                self.library.selection_set(iid)
                self.library.see(iid)
            elif current is None and path == SAMPLE:
                self.library.item(parent, open=True)
                self.library.selection_set(iid)
                self.library.see(iid)

    def populate_commands(self, menu):
        menu.delete(0, "end")
        for label, command in CARDS[self.engine.get()].items():
            menu.add_command(label=label, command=lambda value=command: self.insert_command(value))
        if self.engine.get() == "SUPREM4":
            menu.add_separator()
            menu.add_command(label="Save checkpoint", command=self.save_checkpoint)
            menu.add_command(label="Save checkpoint and stop", command=lambda: self.save_checkpoint(stop=True))
            menu.add_command(label="Load checkpoint", command=self.load_checkpoint)

    @staticmethod
    def checkpoint_card(field, path):
        return "structure " + parameter_token(Parameter(field, STRING, ""), str(path))

    def save_checkpoint(self, stop=False):
        value = simpledialog.askstring("Save checkpoint", "Output structure filename",
                                       initialvalue="checkpoint.str", parent=self.root)
        if value is None:
            return
        name = value.strip()
        if not name or Path(name).name != name or name in {".", ".."}:
            self.error("Enter a filename within the run folder.")
            return
        if not name.lower().endswith(".str"):
            name += ".str"
        try:
            card = self.checkpoint_card("outfile", name)
        except ValueError as error:
            self.error(error)
            return
        self.insert_command(card + ("\nquit" if stop else ""))

    def load_checkpoint(self):
        chosen = filedialog.askopenfilename(
            title="Load SUPREM4 checkpoint", parent=self.root,
            initialdir=self.path.parent if self.path else PROJECTS,
            filetypes=[("SUPREM4 structures", "*.str"), ("All files", "*")],
        )
        if chosen:
            try:
                self.insert_command(self.checkpoint_card("infile", Path(chosen).absolute()))
            except ValueError as error:
                self.error(error)

    def resume_checkpoint(self):
        selected = self.artifacts.selection()
        key, case = self.selected_case()
        if (not selected or case is None or self.batches[key]["engine"] != "SUPREM4"
                or Path(selected[0]).suffix.lower() != ".str"):
            self.status.set("Select a SUPREM4 structure (.str) in Output Files.")
            return
        if case["status"] in {"Queued", "Running"}:
            self.status.set("Wait for this case to finish before opening its checkpoint.")
            return
        self.branch_checkpoint(self.batch_folder(key) / case["name"] / selected[0])

    def branch_checkpoint(self, path):
        if not path.is_file():
            self.error(f"Checkpoint file is missing: {path}")
            return
        try:
            card = self.checkpoint_card("infile", path)
        except ValueError as error:
            self.error(error)
            return
        self.create_tab(None, f"# Reapply custom model and method cards before loading.\n{card}\n\n",
                        engine="SUPREM4")
        self.editor.mark_set("insert", "end-1c")
        self.show_cursor()
        self.status.set(f"Add the next process step after loading {path.name}.")

    def inspect_process(self, result=False):
        try:
            if not result:
                ProcessInspector(self)
                return
            key, case = self.selected_case()
            if case is None or self.batches[key]["engine"] != "SUPREM4":
                self.status.set("Select a SUPREM4 run case to inspect.")
                return
            batch = self.batches[key]
            directory = self.batch_folder(key) / case["name"]
            if case["status"] in {"Queued", "Running"} and case.get("phase") != "device":
                self.status.set("Wait for this case to finish writing process checkpoints.")
                return
            ProcessInspector(self, directory=directory, snapshot=directory / batch["deck"],
                             origin=Path(batch["source"]))
        except (OSError, ValueError) as error:
            self.error(error)

    def inspect_saved_process(self):
        chosen = filedialog.askopenfilename(parent=self.root, title="Select the process deck in a saved run folder",
                                            initialdir=self.path.parent if self.path else PROJECTS,
                                            filetypes=[("SUPREM4 deck", "*.in *.deck"), ("All files", "*")])
        if chosen:
            path = Path(chosen)
            try:
                ProcessInspector(self, directory=path.parent, snapshot=path, origin=path)
            except (OSError, ValueError) as error:
                self.error(error)

    def focus_editor_line(self, line):
        self.workspace.select(0)
        self.editor.mark_set("insert", f"{line}.0")
        self.editor.see("insert")
        self.editor.focus_set()
        self.show_cursor()

    def open_process_wizard(self, operation):
        try:
            ProcessWizard(self, operation)
        except (OSError, ValueError) as error:
            self.error(error)

    def open_settings(self):
        from settings_dialog import SettingsDialog
        SettingsDialog(self)

    def open_example(self, deck):
        """Copy a shipped example into the user's projects folder (if not already there) and open it."""
        try:
            working_deck, copied = new_project.ensure_example_project(deck.parent, PROJECTS)
        except (OSError, ValueError) as error:
            self.error(error)
            return
        if copied:
            self.populate_library()
        self.open_deck(working_deck)
        if self.path == working_deck.absolute():
            electrical = [device for device in self.devices if self.genius_file(device)]
            action = f"Copied example to {working_deck.parent}" if copied else f"Opened {working_deck.parent}"
            self.status.set(f"{action} · devices {', '.join(self.devices)}. Run deck (F5) runs the process "
                            f"and the Genius tests of genius/ for {len(electrical)} of them.")

    def open_study(self, reopen=False, path=None):
        if reopen:
            chosen = filedialog.askopenfilename(parent=self.root, filetypes=[("DOE project", "*.json")])
            if not chosen:
                return
            path = Path(chosen)
        try:
            StudyDialog(self, path)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            self.error(error)

    def submit_study(self, project, path, parent=None):
        if self.closing:
            return False
        try:
            job = start_study(project, path, tcad_paths.project_runs_dir(path))
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.error(error, parent)
            return False
        self.track_batch(job.folder, job.batch, job)
        return True

    def choose_contact_structure(self):
        chosen = filedialog.askopenfilename(
            title="Choose a SUPREM4 checkpoint for contacts", parent=self.root,
            initialdir=self.path.parent if self.path else PROJECTS,
            filetypes=[("SUPREM4 structures", "*.str"), ("All files", "*")],
        )
        if chosen:
            self.open_contact_wizard(Path(chosen))

    def assign_artifact_contacts(self):
        selected = self.artifacts.selection()
        key, case = self.selected_case()
        if (not selected or case is None or self.batches[key]["engine"] != "SUPREM4"
                or Path(selected[0]).suffix.lower() != ".str"):
            self.status.set("Select a SUPREM4 .str output file to assign contacts.")
            return
        if case["status"] in {"Queued", "Running"}:
            self.status.set("Wait for this case to finish before assigning contacts.")
            return
        self.open_contact_wizard(self.batch_folder(key) / case["name"] / selected[0])

    def open_contact_wizard(self, path):
        try:
            from contact_wizard import ContactWizard

            ContactWizard(self, path)
        except (ImportError, OSError, RuntimeError, ValueError, KeyError, IndexError) as error:
            self.error(error)

    def open_extrude_3d_wizard(self):
        initial_tif = None
        selected = self.artifacts.selection()
        directory = self.directory()
        if selected and directory is not None:
            cand = directory / selected[0]
            if cand.is_file() and cand.suffix.lower() == ".tif":
                initial_tif = cand
        if initial_tif is None:
            for item in self.inputs:
                p = Path(item)
                if p.is_file() and p.suffix.lower() == ".tif":
                    initial_tif = p
                    break
        if initial_tif is None and self.path is not None:
            cand = self.path.parent / "device.tif"
            if cand.is_file():
                initial_tif = cand
        try:
            from extrude_3d_wizard import Extrude3DWizard

            Extrude3DWizard(self, initial_tif=initial_tif)
        except (ImportError, OSError, RuntimeError, ValueError, KeyError, IndexError) as error:
            self.error(error)

    def load_generated_device(self, deck, tif):
        self.set_deck(deck, deck.read_text(encoding="utf-8"), engine="Genius")
        self.inputs = [tif]
        self.refresh_editor()
        self.status.set(f"Created {deck.name} with a staged mesh. Run deck to check equilibrium.")

    def open_structure_wizard(self):
        try:
            StructureWizard(self)
        except (OSError, ValueError, KeyError, StopIteration) as error:
            self.error(f"Could not open the starting-structure wizard. {error}")

    def open_mask_wizard(self):
        chosen = filedialog.askopenfilename(
            title="Open GDS layout", parent=self.root,
            initialdir=self.path.parent if self.path else PROJECTS,
            filetypes=[("GDSII layouts", "*.gds *.gdsii *.strm"), ("All files", "*")],
        )
        if chosen:
            try:
                MaskWizard(self, chosen)
            except ImportError:
                self.error("GDS import requires gdstk. See the workbench guide for the launch command.")
            except (OSError, ValueError, RuntimeError) as error:
                self.error(error)

    def insert_command(self, command):
        line = self.editor.get("insert linestart", "insert lineend")
        pos = "insert lineend" if line.strip() else "insert"
        self.editor.insert(pos, ("\n" if line.strip() else "") + command + "\n")
        self.editor.focus_set()

    def deck_text(self):
        return self.editor.get("1.0", "end-1c")

    def _sync_from_active(self):
        if self.active_tab is None:
            return
        self.active_tab.path = self.path
        self.active_tab.saved = self.saved
        self.active_tab.inputs = list(self.inputs)
        self.active_tab.layout = self.layout
        self.active_tab.devices = list(self.devices)
        self.active_tab.engine = self.engine.get()
        self.active_tab._dirty = self.dirty

    def create_tab(self, path=None, body="", engine=None):
        frame, gutter, editor = self._make_editor_pane()
        resolved_engine = engine or (infer_engine(path, body) if path is not None else "SUPREM4")
        layout = find_devices_file(path) if uses_masks(body) else None
        devices = first_device(layout) if layout else []
        tab = EditorTab(frame, gutter, editor, path=path, saved=body, engine=resolved_engine,
                        layout=layout, devices=devices)
        editor.insert("1.0", body)
        editor.edit_reset()
        editor.edit_modified(False)
        editor.mark_set("insert", "1.0")
        self.tabs.append(tab)
        self.select_tab(tab)
        self.highlight()
        return tab

    def select_tab(self, tab):
        if tab is self.active_tab:
            self.workspace.select(0)
            self.editor.focus_set()
            return
        self._sync_from_active()
        if self.highlight_pending:
            self.root.after_cancel(self.highlight_pending)
            self.highlight_pending = None
        if self.active_tab is not None:
            self.active_tab.editor.tag_remove("find_match", "1.0", "end")
            self.active_tab.editor.tag_remove("find_current", "1.0", "end")
            self.active_tab.frame.pack_forget()
        self.active_tab = tab
        self.editor = tab.editor
        self.gutter = tab.gutter
        self.path = tab.path
        self.saved = tab.saved
        self.inputs = list(tab.inputs)
        self.layout = tab.layout
        self.devices = list(tab.devices)
        self.engine.set(tab.engine)
        tab.frame.pack(fill="both", expand=True)
        self.workspace.select(0)
        self.refresh_editor()
        self.draw_lines()
        if self.find_bar.winfo_ismapped():
            self.update_find(jump=False)
        self.editor.focus_set()

    def close_tab(self, tab=None):
        tab = tab or self.active_tab
        if tab is None:
            return
        self._sync_from_active()
        if tab.dirty:
            self.select_tab(tab)
            if not self.confirm_save():
                return
        index = self.tabs.index(tab)
        was_active = tab is self.active_tab
        tab.frame.destroy()
        self.tabs.pop(index)
        if was_active:
            self.active_tab = None
            if self.tabs:
                self.select_tab(self.tabs[min(index, len(self.tabs) - 1)])
            else:
                self.create_tab(None, "", engine="SUPREM4")
        else:
            self.refresh_tabs()

    def cycle_tab(self, delta):
        if len(self.tabs) > 1 and self.active_tab in self.tabs:
            index = (self.tabs.index(self.active_tab) + delta) % len(self.tabs)
            self.select_tab(self.tabs[index])

    def refresh_tabs(self, *, force=False):
        self._sync_from_active()
        names = [tab.path.name for tab in self.tabs if tab.path is not None]
        items = []
        for tab in self.tabs:
            active = tab is self.active_tab
            if tab.path is None:
                title = "Untitled"
            elif names.count(tab.path.name) > 1:
                title = f"{tab.path.parent.name}/{tab.path.name}"
            else:
                title = tab.path.name
            if tab._dirty:
                title += "  •"
            items.append((tab, active, title))
        signature = tuple((id(tab), active, title) for tab, active, title in items)
        if not force and signature == self._tab_signature:
            return
        self._tab_signature = signature
        for child in self.tab_bar.winfo_children():
            child.destroy()
        for tab, active, title in items:
            bg = PANEL if active else TINT
            fg = FG if active else MUTED
            pill = tk.Frame(self.tab_bar, bg=bg, highlightbackground=EDGE, highlightthickness=1)
            pill.pack(side="left", padx=px(0, 3))
            label = tk.Label(pill, text=title, bg=bg, fg=fg, padx=px(8), pady=px(3), cursor="hand2")
            label.pack(side="left")
            close_btn = tk.Label(pill, text="×", bg=bg, fg=MUTED, padx=px(5), pady=px(3), cursor="hand2")
            close_btn.pack(side="left")
            label.bind("<Button-1>", lambda _, t=tab: self.select_tab(t))
            pill.bind("<Button-1>", lambda _, t=tab: self.select_tab(t))
            label.bind("<Button-2>", lambda _, t=tab: self.close_tab(t))
            close_btn.bind("<Button-1>", lambda _, t=tab: self.close_tab(t))
            close_btn.bind("<Enter>", lambda _, b=close_btn: b.configure(fg=ERROR))
            close_btn.bind("<Leave>", lambda _, b=close_btn: b.configure(fg=MUTED))
        add_btn = tk.Label(self.tab_bar, text="+", bg=BG, fg=MUTED, padx=px(7), pady=px(3), cursor="hand2")
        add_btn.pack(side="left", padx=px(2, 0))
        add_btn.bind("<Button-1>", lambda _: self.new_deck())
        add_btn.bind("<Enter>", lambda _: add_btn.configure(fg=FG))
        add_btn.bind("<Leave>", lambda _: add_btn.configure(fg=MUTED))

    def set_deck(self, path, body, engine=None):
        if self.active_tab is None:
            self.create_tab(path, body, engine)
            return
        self.path = path
        self.saved = body
        self.inputs = []
        self.engine.set(engine or infer_engine(path, body))
        self.layout = find_devices_file(path) if uses_masks(body) else None
        self.devices = first_device(self.layout) if self.layout else []
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", body)
        self.editor.edit_reset()
        self.editor.edit_modified(False)
        self.editor.mark_set("insert", "1.0")
        self.editor.xview_moveto(0)
        self.editor.yview_moveto(0)
        self.highlight()
        self.refresh_editor()
        self.workspace.select(0)
        self.editor.focus_set()

    def refresh_editor(self):
        self.deck_label.set((self.path.name if self.path else "Untitled") + ("  •" if self.dirty else ""))
        self.input_label.set(f"{len(self.inputs)} staged" if self.inputs else "")
        self.device_label.set(", ".join(self.devices[:3]) + (f" +{len(self.devices) - 3}" if len(self.devices) > 3 else "")
                              if self.devices else "")
        self.show_cursor()
        self.refresh_tabs()

    @property
    def dirty(self):
        return self.deck_text() != self.saved

    def modified(self, _):
        if self.editor.edit_modified():
            self.editor.edit_modified(False)
            self.refresh_editor()
            if self.highlight_pending:
                self.root.after_cancel(self.highlight_pending)
            self.highlight_pending = self.root.after(95, self.highlight)

    def highlight(self):
        self.highlight_pending = None
        for tag in SYNTAX:
            self.editor.tag_remove(tag, "1.0", "end")
        for match in TOKEN.finditer(self.deck_text()):
            self.editor.tag_add(match.lastgroup, f"1.0+{match.start()}c", f"1.0+{match.end()}c")
        self.draw_lines()

    def draw_lines(self):
        self.gutter.delete("all")
        index = self.editor.index("@0,0")
        while (info := self.editor.dlineinfo(index)) is not None:
            self.gutter.create_text(px(41), info[1] + info[3] / 2, text=index.split(".")[0],
                                    anchor="e", fill=CODE_MUTED, font="TkFixedFont")
            following = self.editor.index(f"{index}+1line")
            if self.editor.compare(following, ">=", "end"):
                break
            index = following

    def show_cursor(self, _=None):
        line, col = self.editor.index("insert").split(".")
        self.cursor_label.set(f"Ln {line}   Col {int(col) + 1}")

    def open_find(self, _=None):
        self.workspace.select(0)
        if not self.find_bar.winfo_ismapped():
            self.find_bar.pack(fill="x", pady=px(0, 6), before=self.editor_frame)
        try:
            selected = self.editor.get("sel.first", "sel.last")
        except tk.TclError:
            selected = ""
        if selected and "\n" not in selected:
            self.find_var.set(selected)
        self.find_entry.focus_set()
        self.find_entry.selection_range(0, "end")
        self.update_find()
        return "break"

    def close_find(self):
        self.editor.tag_remove("find_match", "1.0", "end")
        self.editor.tag_remove("find_current", "1.0", "end")
        self.find_matches = []
        self.find_index = -1
        self.find_count.set("")
        if self.find_bar.winfo_ismapped():
            self.find_bar.pack_forget()
        self.editor.focus_set()

    def update_find(self, *, jump=True):
        self.editor.tag_remove("find_match", "1.0", "end")
        self.editor.tag_remove("find_current", "1.0", "end")
        self.find_matches = []
        self.find_index = -1
        query = self.find_var.get()
        if not query or not self.find_bar.winfo_ismapped():
            self.find_count.set("")
            return
        start = "1.0"
        nocase = not self.find_case.get()
        while True:
            pos = self.editor.search(query, start, stopindex="end", nocase=nocase)
            if not pos:
                break
            end = f"{pos}+{len(query)}c"
            self.find_matches.append((pos, end))
            self.editor.tag_add("find_match", pos, end)
            start = end
        if not self.find_matches:
            self.find_count.set("No matches")
            return
        cursor = self.editor.index("insert")
        idx = next((i for i, (pos, _) in enumerate(self.find_matches)
                    if self.editor.compare(pos, ">=", cursor)), 0)
        self._select_find(idx, move_cursor=jump)

    def _select_find(self, index, *, move_cursor=True):
        self.editor.tag_remove("find_current", "1.0", "end")
        self.find_index = index % len(self.find_matches)
        pos, end = self.find_matches[self.find_index]
        self.editor.tag_add("find_current", pos, end)
        self.editor.see(pos)
        if move_cursor:
            self.editor.mark_set("insert", pos)
            self.show_cursor()
        self.draw_lines()
        self.find_count.set(f"{self.find_index + 1} / {len(self.find_matches)}")

    def find_step(self, delta):
        if not self.find_bar.winfo_ismapped():
            self.open_find()
            return
        if not self.find_matches:
            self.update_find(jump=True)
            return
        self._select_find(self.find_index + delta, move_cursor=True)

    def confirm_save(self):
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel(
            "Unsaved deck", "Save changes to the current deck?", parent=self.root,
        )
        return answer is False or (answer is True and self.save_deck())

    def new_deck(self):
        self.create_tab(None, "", engine=self.engine.get())

    def new_project(self):
        """Create a project folder (process.in, layout/ with the GDS and devices.json, genius/) and open it."""
        dialog = tk.Toplevel(self.root)
        dialog.title("New project")
        dialog.transient(self.root)
        dialog.grab_set()
        fit_window(dialog, 680, 330, 560, 300)
        body = ttk.Frame(dialog, padding=px(16))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="New project", style="Title.TLabel").pack(anchor="w")
        ttk.Label(body, style="Muted.TLabel", wraplength=px(640), justify="left",
                  text="Creates <name>/process.in and <name>/genius/. With a GDS layout it also copies the GDS "
                       "(and its .lyp) to <name>/layout/, writes layout/devices.json, and starts the deck with a "
                       f"mask card for every layer drawn in the GDS. Projects under {PROJECTS} appear in the deck "
                       "library.").pack(anchor="w", pady=px(2, 12))
        form = ttk.Frame(body)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        name, location, gds = tk.StringVar(), tk.StringVar(value=str(PROJECTS)), tk.StringVar()

        def browse_location():
            chosen = file_dialogs.askdirectory(parent=dialog, initialdir=location.get() or PROJECTS)
            if chosen:
                location.set(chosen)

        def browse_gds():
            chosen = filedialog.askopenfilename(parent=dialog, title="Choose a GDS layout",
                                                filetypes=[("GDSII", "*.gds *.gds2 *.gdsii"), ("All files", "*")])
            if chosen:
                gds.set(chosen)
                if not name.get().strip():
                    name.set(Path(chosen).stem)

        rows = (("Project name", name, None), ("Create in", location, browse_location),
                ("GDS layout (optional)", gds, browse_gds))
        for row, (label, variable, browse) in enumerate(rows):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", pady=px(4), padx=px(0, 10))
            entry = ttk.Entry(form, textvariable=variable)
            entry.grid(row=row, column=1, sticky="ew", pady=px(4))
            if browse:
                ttk.Button(form, text="Browse…", command=browse).grid(row=row, column=2, padx=px(6, 0))
            else:
                entry.focus_set()
        error = ttk.Label(body, foreground=ERROR, wraplength=px(640), justify="left")
        error.pack(anchor="w", pady=px(8, 0))

        def create(_=None):
            if not name.get().strip() or not location.get().strip():
                error.configure(text="Enter a project name and a folder to create it in.")
                return
            folder = Path(location.get().strip()).expanduser().absolute() / name.get().strip()
            layout = Path(gds.get().strip()).expanduser().absolute() if gds.get().strip() else None
            try:
                deck = new_project.create_project(folder, layout)
            except (OSError, ValueError, ImportError) as problem:
                error.configure(text=str(problem))
                return
            dialog.destroy()
            self.populate_library()
            self.open_deck(deck)
            if layout is not None and self.path == deck.absolute():
                self.status.set(f"Created {folder}. Add a device (GDS cell and cut line) for each structure to "
                                "simulate, then save the devices file.")
                DeviceDialog(self)
            else:
                self.status.set(f"Created {folder}.")

        footer = ttk.Frame(body)
        footer.pack(side="bottom", fill="x")
        ttk.Button(footer, text="Create", style="Primary.TButton", command=create).pack(side="right")
        ttk.Button(footer, text="Cancel", command=dialog.destroy).pack(side="right", padx=px(6))
        dialog.bind("<Return>", create)
        dialog.bind("<Escape>", lambda _: dialog.destroy())

    def open_library(self, _):
        selection = self.library.selection()
        if selection and selection[0] in self.deck_files:
            self.open_deck(self.deck_files[selection[0]])

    def open_deck(self, path=None):
        chosen = path or filedialog.askopenfilename(
            parent=self.root, initialdir=self.path.parent if self.path else PROJECTS,
            filetypes=[("Simulator decks", "*.in *.inp *.deck"), ("All files", "*")],
        )
        if chosen:
            path = Path(chosen).absolute()
            self._sync_from_active()
            existing = next((tab for tab in self.tabs if tab.path and tab.path.absolute() == path), None)
            if existing is not None:
                self.select_tab(existing)
                self.status.set(str(path))
                return
            try:
                body = path.read_text(encoding="utf-8")
                if self.active_tab is not None and self.path is None and not self.dirty and not self.deck_text():
                    self.set_deck(path, body)
                else:
                    self.create_tab(path, body)
                self.inputs = (local_tif_inputs if self.engine.get() == "Genius" else local_suprem_inputs)(path, body)
                self.load_project_history(tcad_paths.project_dir(path))
                self.refresh_editor()
                self.status.set(str(path))
            except (OSError, UnicodeError) as error:
                self.error(error)

    def save_deck(self, save_as=False):
        path = self.path
        if save_as or path is None:
            name = file_dialogs.asksaveasfilename(
                parent=self.root, initialdir=path.parent if path else PROJECTS,
                initialfile=path.name if path else "",
                defaultextension=".inp" if self.engine.get() == "Genius" else ".in",
            )
            if not name:
                return False
            path = Path(name).absolute()
        try:
            body = self.deck_text()
            path.write_text(body, encoding="utf-8")
        except OSError as error:
            self.error(error)
            return False
        old_path = self.path
        if old_path != path and (old_path is None or old_path.parent != path.parent):
            self.inputs = []
        self.path, self.saved = path, body
        if old_path != path:
            self.populate_library()
        self.refresh_editor()
        self.status.set(f"Saved {path}")
        return True

    def choose_inputs(self):
        if self.path is None:
            self.status.set("Save the deck to choose extra files relative to its folder.")
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Extra run files")
        dialog.transient(self.root)
        dialog.grab_set()
        body = ttk.Frame(dialog, padding=px(14))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Files are copied into every case with their paths relative to the deck.").pack(anchor="w")
        files = tk.Listbox(body, bg=PANEL, fg=FG, selectbackground=SELECTION, width=60, height=7)
        files.pack(fill="both", expand=True, pady=px(8))
        selected = list(self.inputs)

        def refresh():
            files.delete(0, "end")
            for file in selected:
                files.insert("end", str(file.relative_to(self.path.parent)))

        def add():
            for name in filedialog.askopenfilenames(parent=dialog, initialdir=self.path.parent):
                file = Path(name).absolute()
                if file == self.path or not file.is_relative_to(self.path.parent):
                    messagebox.showerror("Extra run files", "Choose a separate file within the deck folder.", parent=dialog)
                    continue
                if file not in selected:
                    selected.append(file)
            refresh()

        def remove():
            for index in reversed(files.curselection()):
                selected.pop(index)
            refresh()

        def apply():
            self.inputs = selected
            self.refresh_editor()
            dialog.destroy()

        actions = ttk.Frame(body)
        actions.pack(fill="x")
        ttk.Button(actions, text="Add files", command=add).pack(side="left")
        ttk.Button(actions, text="Remove", command=remove).pack(side="left", padx=px(6))
        ttk.Button(actions, text="Apply", style="Primary.TButton", command=apply).pack(side="right")
        refresh()

    def choose_devices(self):
        if self.engine.get() != "SUPREM4" or not uses_masks(self.deck_text()):
            self.status.set("Devices apply to SUPREM4 decks with mask cards (mask name=... gds=...).")
            return
        DeviceDialog(self)

    def mark_factor(self):
        ranges = self.editor.tag_ranges("sel")
        value = self.editor.get(*ranges) if ranges else ""
        if not re.fullmatch(NUMBER, value):
            self.status.set("Select a numeric value in the editor, then click Mark factor.")
            return
        name = simpledialog.askstring("Mark factor", f"Name for the selected value ({value})",
                                      parent=self.root)
        if name is None:
            return
        if not re.fullmatch(NAME, name):
            self.error("Start the factor name with a letter or underscore. Use letters, digits, and underscores.")
            return
        self.editor.replace(*ranges, "{{" + name + "=" + value + "}}")

    def open_doe(self):
        deck = "\n".join([self.deck_text(), *self.electrical_texts(self.deck_text())])   # with Genius factors
        try:
            defaults = factors(deck)
            if not defaults:
                raise ValueError("Select a numeric value in the editor and click Mark factor to start a DOE.")
        except ValueError as error:
            self.error(error)
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Design of experiments")
        dialog.transient(self.root)
        dialog.grab_set()
        body = ttk.Frame(dialog, padding=px(16))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Full-factorial design", style="Title.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(body, text="Enter the levels for each factor, separated by commas or spaces.",
                  style="Muted.TLabel").grid(row=1, column=0, columnspan=2, sticky="w", pady=px(2, 10))
        levels = {}
        for row, (name, default) in enumerate(defaults.items(), start=2):
            ttk.Label(body, text=f"{name}  (default {default})").grid(row=row, column=0, sticky="w", pady=px(3))
            entry = ttk.Entry(body, width=29)
            entry.insert(0, default)
            entry.grid(row=row, column=1, sticky="ew", padx=px(10, 0), pady=px(3))
            levels[name] = entry
        status = ttk.Label(body, style="Muted.TLabel")
        status.grid(row=len(levels) + 2, column=0, columnspan=2, sticky="w", pady=px(10, 5))
        body.columnconfigure(1, weight=1)

        def preview(_=None):
            try:
                cases = design(deck, {name: entry.get() for name, entry in levels.items()})
                count = len(cases) * (len(self.devices) or 1 if uses_masks(deck) else 1)
                status.configure(text=f"{count} case{'s' if count != 1 else ''}"
                                      + (f" ({len(self.devices)} devices)" if uses_masks(deck) else ""))
                run.state(["!disabled"])
                return cases
            except ValueError as error:
                status.configure(text=str(error))
                run.state(["disabled"])
                return None

        def launch():
            if (cases := preview()) and self.submit(cases, parent=dialog):
                dialog.destroy()

        run = ttk.Button(body, text="Run DOE", style="Primary.TButton", command=launch)
        run.grid(row=len(levels) + 3, column=1, sticky="e", pady=px(6, 0))
        for field in levels.values():
            field.bind("<KeyRelease>", preview)
        next(iter(levels.values())).focus_set()
        preview()

    def genius_file(self, device, path=None, layout=None):
        """The Genius file a device of the open mask deck runs (device_deck), or None."""
        try:
            return device_deck.device_file(path or self.path, layout or self.layout, device) \
                if (path or self.path) and (layout or self.layout) else None
        except ValueError:
            return None

    def electrical_texts(self, deck):
        """The Genius file texts of the selected devices (for factors), when the deck is a mask deck."""
        if self.engine.get() != "SUPREM4" or not uses_masks(deck):
            return []
        files = {self.genius_file(device) for device in self.devices} - {None}
        return [file.read_text(encoding="utf-8") for file in sorted(files)]

    def submit(self, cases=None, parent=None, *, trace=False, deck_override=None, cut=None, meta=None,
               layout=None, devices=None, restart=None, genius_texts=None, path=None, engine=None):
        """Run a deck. A mask deck whose devices have Genius files (genius/<device>.inp) runs the process
        and then each device's Genius tests; `restart` (runner.restart_options cases) resumes from checkpoints."""
        if self.closing:
            return False
        if deck_override is None and device_deck.is_device_file(self.path):
            return self.run_device_file(parent)
        deck = self.deck_text() if deck_override is None else deck_override
        if not deck.strip():
            self.error("Enter a deck before running the simulator.", parent)
            return False
        try:
            if cases is None:
                cases = [factors(deck)]
            engine = engine or self.engine.get()
            masked = engine == "SUPREM4" and uses_masks(deck)
            layout, devices = layout or self.layout, devices or self.devices
            if masked:
                if not devices:
                    raise ValueError("This deck has mask steps. Click Devices to choose a layout and the devices to run.")
                cases = device_cases(cases, devices)
            path = path or self.path or PROJECTS / ("untitled.inp" if engine == "Genius" else "untitled.in")
            electrical = (masked and not (meta or {}).get("run_to")
                          and any(self.genius_file(device, path, layout) for device in devices))
            if restart is not None:
                stop = (meta or {}).get("run_to")
                stop_file = f"run-to-line-{stop}.str" if stop is not None else None
                cut = restart_cut(STUDY_DECK if electrical else path.name, restart, stop=stop, checkpoint=stop_file)
            if electrical:
                project = deck_project(path, deck, layout, devices, self.inputs, texts=genius_texts)
                job = start_study(project, path, tcad_paths.project_runs_dir(path), cases=cases,
                                  title=path.parent.name if path.stem == "process" else path.stem,
                                  cut=cut, meta=meta)
                self.track_batch(job.folder, job.batch, job)
                return True
            if trace and engine == "SUPREM4":
                if cut is None:
                    deck = "set echo\n" + deck
                else:   # after the cut, so the deck's line markers stay on the editor lines
                    cut = (lambda inner: lambda *args: "set echo\n" + inner(*args))(cut)
            folder, batch = prepare_batch(path, deck, engine, cases, self.inputs,
                                          layout=layout if masked else None, cut=cut, meta=meta)
        except (OSError, ValueError) as error:
            self.error(error, parent)
            return False
        self.track_batch(folder, batch, Job(folder, batch))
        return True

    def run_device_file(self, parent=None):
        """Run the open Genius file (genius/<device>.inp) on the latest process structure of each device that
        uses it, when that structure still matches the process deck: only the electrical tests run.

        A device without such a structure runs its process first (after asking)."""
        path = self.path
        try:
            device_deck.parse(render_deck(self.deck_text(), factors(self.deck_text())), path)   # check it first
            process = device_deck.process_deck(path)
            layout = find_devices_file(process)
            if layout is None:
                raise ValueError(f"{process.name} has no layout/devices.json.")
            devices = device_deck.users(process, layout, path)
            if not devices:
                raise ValueError(f"No device of {layout} runs {path.name}. A device runs genius/<device>.inp, or the "
                                 "file its devices.json entry names with \"genius\": \"<file>\".")
            deck = process.read_text(encoding="utf-8")
            inputs = local_suprem_inputs(process, deck)
            options, skipped = restart_options(process, deck, self.batches, busy=self.jobs, batch_dirs=self.batch_dirs)
        except (OSError, ValueError, KeyError, ImportError) as error:
            self.error(f"{path.name}: {error}", parent)
            return False
        last = max(card.last for card in deck_points.cards(deck_points.annotate(deck))[1]
                   if card.compared and card.command != "quit")
        latest = {}
        for option in sorted(options, key=lambda option: option.batch):   # newest batch last, so it wins
            if option.name == STUDY_OUTPUT and option.line == last and not option.problem:
                for values, label, checkpoint in option.cases:
                    latest[values.get("device")] = (values, label, checkpoint)
        ready = [device for device in devices if device in latest]
        missing = [device for device in devices if device not in latest]
        texts = {path: self.deck_text()}
        if not ready:
            active = [device for device in missing if any(
                key in self.jobs and Path(self.batches[key].get("source", "")) == process
                and any(case["values"].get("device") == device and case.get("status") in {"Queued", "Running"}
                        for case in self.batches[key]["cases"])
                for key in self.batches
            )]
            if active:
                reason = (f"A run of {process.name} is still running the process for {', '.join(active)}. "
                          f"Wait for it to finish, or start a new process run and then {path.name}?")
            elif skipped:
                reason = (f"Earlier runs of {process.name} no longer match the current deck for {', '.join(missing)} "
                          f"({process.name} changed since they ran). Run the process and then {path.name}?")
            else:
                reason = (f"No earlier run of {process.name} has produced a final structure for {', '.join(missing)}. "
                          f"Run the process and then {path.name}?")
            if not messagebox.askyesno("Run Genius file", reason, parent=parent or self.root):
                return False
            saved = self.inputs
            self.inputs = inputs
            try:
                return self.submit(parent=parent, deck_override=deck, layout=layout, devices=missing,
                                   genius_texts=texts, path=process, engine="SUPREM4")
            finally:
                self.inputs = saved
        restart = [latest[device] for device in ready]
        try:
            project = deck_project(process, deck, layout, ready, inputs, texts=texts)
            job = start_study(project, process, tcad_paths.project_runs_dir(process),
                              cases=[values for values, _, _ in restart],
                              title=f"{process.parent.name}-{path.stem}", cut=restart_cut(STUDY_DECK, restart),
                              meta={"restart": {"line": last, "electrical_only": path.name}})
        except (OSError, ValueError, KeyError) as error:
            self.error(f"{path.name}: {error}", parent)
            return False
        self.track_batch(job.folder, job.batch, job)
        if missing:
            self.status.set(f"Genius tests of {path.name} for {', '.join(ready)}; no matching process structure for "
                            f"{', '.join(missing)} (run {process.name} for them).")
        return True

    def batch_folder(self, key) -> Path:
        return self.batch_dirs.get(key, RUNS / key)

    def _batch_key(self, folder: Path) -> str:
        resolved = folder.resolve()
        for existing, path in self.batch_dirs.items():
            if path.resolve() == resolved:
                return existing
        base, key, index = folder.name, folder.name, 2
        while key in self.batch_dirs:
            key, index = f"{base}-{index}", index + 1
        return key

    def track_batch(self, folder, batch, job):
        key = self.add_batch(folder, batch)
        self.jobs[key] = job
        first = self.case_id(key, batch["cases"][0])
        self.runs.selection_set(first)
        self.runs.focus(first)
        self.runs.see(first)
        self.workspace.select(self.results)
        self.details.select(self.log_tab)
        count = len(batch["cases"])
        self.status.set(f"Queued {count} case{'s' if count != 1 else ''} in {folder.name}")

    def _load_batch_paths(self, paths):
        loaded = {path.resolve() for path in self.batch_dirs.values()}
        entries = []
        for path in paths:
            folder = path.parent
            resolved = folder.resolve()
            if resolved in loaded:
                continue
            loaded.add(resolved)
            try:
                batch = json.loads(path.read_text(encoding="utf-8"))
                if not batch.get("hidden"):   # removed from the history, files kept
                    entries.append((batch.get("created", ""), folder.name, folder, batch))
            except (OSError, ValueError, KeyError, TypeError) as error:
                self.status.set(f"Unable to load {folder.name}: {error}")
        for _, _, folder, batch in sorted(entries, key=lambda item: (item[0], item[1])):
            self.add_batch(folder, batch, expanded=False)

    def load_history(self):
        candidates = []
        if PROJECTS.is_dir():
            candidates.extend(PROJECTS.glob("*/runs/*/batch.json"))
            candidates.extend(PROJECTS.glob("runs/*/batch.json"))
        for root in (RUNS, tcad_paths.legacy_runs_dir()):
            if root.is_dir():
                candidates.extend(root.glob("*/batch.json"))
        self._load_batch_paths(candidates)

    def load_project_history(self, project_folder: Path | None):
        if project_folder is None:
            return
        runs_root = project_folder / "runs"
        if runs_root.is_dir():
            self._load_batch_paths(runs_root.glob("*/batch.json"))

    def add_batch(self, folder, batch, expanded=True):
        folder = Path(folder)
        key = self._batch_key(folder)
        self.batch_dirs[key] = folder
        self.batches[key] = batch
        created = batch["created"].replace("T", " ")[:16]
        label = batch.get("title", Path(batch["source"]).stem.removesuffix(".study")) if batch.get("study") else batch["deck"]
        if "run_to" in batch:
            label += f"  ·  to line {batch['run_to']}"
        if batch.get("restart", {}).get("electrical_only"):
            label += f"  ·  Genius only ({batch['restart']['electrical_only']})"
        elif "restart" in batch:
            label += f"  ·  restart after line {batch['restart']['line']}"
        self.runs.insert("", 0, iid=key, text=f"{label}  ·  {created}", open=expanded,
                         tags=("batch",))
        for case in batch["cases"]:
            self.runs.insert(key, "end", iid=self.case_id(key, case), text=case["name"])
        self.update_batch(key)
        return key

    @staticmethod
    def case_id(key, case):
        return f"{key}/{case['name']}"

    @staticmethod
    def values_label(case):
        return ",  ".join(f"{name}={value}" for name, value in case["values"].items())

    def update_batch(self, key):
        batch = self.batches[key]
        finished = 0
        for index, case in enumerate(batch["cases"]):
            status = case["status"]
            interrupted_study = batch.get("study") and status == "Completed" and case.get("phase") == "process"
            if key not in self.jobs and (status in {"Queued", "Running"} or interrupted_study):
                status = "Untracked"
            elif status in {"Completed", "Failed", "Canceled"}:
                finished += 1
            elapsed = f"{case['elapsed']:.2f} s" if "elapsed" in case else ""
            tags = (status, "alternate") if index % 2 else (status,)
            display_status = case.get("phase", status).capitalize() if batch.get("study") and status == "Running" else status
            vt = f"{case['VT_V']:.6g}" if "VT_V" in case else case.get("vt_status", "").replace("_", " ")
            self.runs.item(self.case_id(key, case),
                           values=(display_status, self.values_label(case), vt, elapsed), tags=tags)
        engine = "SUPREM4 → Genius" if batch.get("study") else batch["engine"]
        self.runs.item(key, values=(f"{finished} / {len(batch['cases'])}", engine, "", ""))

    def selected_case(self):
        selected = self.runs.selection()
        if not selected:
            return None, None
        key, _, name = selected[0].partition("/")
        batch = self.batches[key]
        case = next((case for case in batch["cases"] if case["name"] == name), batch["cases"][0])
        return key, case

    def directory(self):
        key, case = self.selected_case()
        return self.batch_folder(key) / case["name"] if case else None

    def case_changed(self, _=None):
        directory = self.directory()
        if directory != self.viewed_case:
            self.viewed_case = directory
            self.log_position = None
            self.set_text(self.log, "")
        self.refresh_log()
        self.refresh_artifacts()

    def refresh_log(self):
        if self.viewed_case is None:
            return
        path = self.viewed_case / "run.log"
        _, case = self.selected_case()
        error = case.get("error", "") if case else ""
        if case:
            device_log = self.viewed_case / case.get("device_log", "electrical/case-001/run.log")
            handoff_log = self.viewed_case / "handoff.log"
            if case.get("phase") in {"device", "done"} and device_log.is_file():
                path = device_log
            elif case.get("phase") == "contacts" and handoff_log.is_file():
                path = handoff_log
        try:
            size = path.stat().st_size
            if (path, size, error) == self.log_position:
                return
            with path.open("rb") as stream:
                stream.seek(max(0, size - 160_000))
                log = stream.read(160_000).decode("utf-8", errors="replace")
        except OSError:
            log, size = "", 0
        if (path, size, error) == self.log_position:
            return
        previously_at_end = self.log.yview()[1] > 0.99 or not self.log_position or self.log_position[0] != path
        self.log_position = path, size, error
        self.set_text(self.log, (log + "\n" + error).strip("\n"), follow=previously_at_end)

    @staticmethod
    def set_text(widget, value, follow=False):
        top = widget.yview()[0]
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", value)
        widget.configure(state="disabled")
        if follow:
            widget.see("end")
        else:
            widget.yview_moveto(top)

    def refresh_artifacts(self):
        selected = self.artifacts.selection()
        self.artifacts.delete(*self.artifacts.get_children())
        key, case = self.selected_case()
        if case is None:
            return
        batch = self.batches[key]
        directory = self.batch_folder(key) / case["name"]
        paths = artifact_paths(directory, batch)
        if batch.get("study") and (directory / "run.log").is_file():
            paths.insert(0, Path("run.log"))
        for index, path in enumerate(paths):
            label = str(path)
            if batch.get("study") and path == Path("run.log"):
                label = "run.log (SUPREM4)"
            self.artifacts.insert("", "end", iid=str(path), text=label,
                                  values=(path.suffix[1:].upper(),), tags=("alternate",) if index % 2 else ())
        if selected and self.artifacts.exists(selected[0]):
            self.artifacts.selection_set(selected[0])
        self.refresh_extracted()

    def refresh_extracted(self, force=False):
        """Fill Extracted Results for the selected case: only while the tab is shown, and again only when
        the case's files change. The checks load structures, so they run off the Tk thread."""
        if self.details.select() != str(self.extracted_tab):
            return
        key, case = self.selected_case()
        if case is None:
            self.extracted_signature = None
            self.extracted_rows = []
            self.extracted.delete(*self.extracted.get_children())
            self.extracted_note.set("Select a case.")
            return
        batch = self.batches[key]
        directory = self.batch_folder(key) / case["name"]
        try:   # new output files or new electrical results, not every write of a running case
            results = tuple(sorted((str(path), path.stat().st_mtime_ns)
                                   for path in directory.rglob("*.measurement.json")))
            outputs = len(artifact_paths(directory, batch)) if directory.is_dir() else 0
        except OSError:
            results, outputs = (), 0
        signature = (str(directory), case["status"], outputs, results)
        if signature == self.extracted_signature and not force:
            return
        self.extracted_signature = signature
        self.extracted_serial += 1
        serial = self.extracted_serial
        deck = directory / batch["deck"]
        deck_dir = Path(batch["source"]).parent if batch.get("source") else None
        device = case.get("values", {}).get("device")
        self.extracted_note.set("Calculating…")

        def work():   # no Tk calls here: Tk belongs to the main thread
            import extracted
            try:
                rows, problem = extracted.case_rows(directory, deck, deck_dir, device), None
            except Exception as error:   # shown in the pane, never lost in the thread
                rows, problem = [], f"{type(error).__name__}: {error}"
            self.extracted_results.put((serial, rows, problem))

        threading.Thread(target=work, daemon=True).start()
        self.root.after(100, self.poll_extracted)

    def poll_extracted(self):
        try:
            while True:
                self.show_extracted(*self.extracted_results.get_nowait())
        except queue.Empty:
            pass
        if self.extracted_note.get() == "Calculating…" and not self.closing:
            self.root.after(100, self.poll_extracted)

    def show_extracted(self, serial, rows, problem):
        if serial != self.extracted_serial or self.closing:
            return
        import extracted
        self.extracted_rows = rows
        table = self.extracted
        table.delete(*table.get_children())
        groups = {}
        for index, row in enumerate(rows):
            if row.group not in groups:
                groups[row.group] = table.insert("", "end", text=row.group, open=True, tags=("batch",))
            deviation = " ".join(part for part in (row.deviation, row.assessment) if part)
            detail = " · ".join(part for part in (row.detail, row.source) if part)
            table.insert(groups[row.group], "end", text=row.quantity,
                         values=(extracted.format_value(row.value), row.unit,
                                 "" if row.reference is None else extracted.format_value(row.reference),
                                 deviation, detail),
                         tags=(row.assessment,) + (("alternate",) if index % 2 else ()))
        tests = sum(1 for group in groups if group not in {"Deck checks", "Deck measurements"})
        self.extracted_note.set(problem or (
            f"{len(rows)} results · {tests} electrical test{'s' if tests != 1 else ''}" if rows else
            "Nothing extracted yet. Electrical tests and the deck's #| @check / @measure notes appear here."))

    def export_extracted(self):
        if not self.extracted_rows:
            self.status.set("Select a case with extracted results first.")
            return
        key, case = self.selected_case()
        name = file_dialogs.asksaveasfilename(parent=self.root, defaultextension=".csv",
                                            initialfile=f"{key}-{case['name']}-extracted.csv",
                                            filetypes=[("CSV", "*.csv")])
        if not name:
            return
        try:
            with open(name, "w", newline="", encoding="utf-8") as stream:
                table = csv.writer(stream)
                table.writerow(("group", "quantity", "value", "unit", "reference", "deviation", "assessment",
                                "condition_or_file", "source"))
                for row in self.extracted_rows:
                    table.writerow((row.group, row.quantity, "" if row.value is None else row.value, row.unit,
                                    "" if row.reference is None else row.reference, row.deviation,
                                    row.assessment, row.detail, row.source))
            self.status.set(f"Saved {name}")
        except OSError as error:
            self.error(error)

    def tick(self):
        for key, job in list(self.jobs.items()):
            try:
                if job.tick():
                    self.update_batch(key)
                    if self.selected_case()[0] == key:
                        self.refresh_artifacts()
            except OSError as error:
                self.update_batch(key)
                self.error(f"Could not save run history for {key}.\n{error}")
            if job.done:
                del self.jobs[key]
                self.update_batch(key)
                statuses = [case["status"] for case in job.batch["cases"]]
                parts = [f"{statuses.count(state)} {state.lower()}"
                         for state in ("Completed", "Failed", "Canceled") if state in statuses]
                self.status.set(f"{job.batch['deck']}  ·  " + ", ".join(parts))
        if self.closing and not self.jobs:
            self.root.destroy()
            return
        self.stop_button.state(["!disabled"] if self.jobs else ["disabled"])
        self.refresh_log()
        self.root.after(200, self.tick)

    def cancel_batch(self):
        key, _ = self.selected_case()
        if key not in self.jobs:
            if len(self.jobs) == 1:
                key = next(iter(self.jobs))
            else:
                self.status.set("Select an active batch in the run history to stop its running and queued cases."
                                if self.jobs else "Nothing is running.")
                return
        self.stop(key)

    def delete_selected_runs(self, _=None):
        keys = list(dict.fromkeys(item.partition("/")[0] for item in self.runs.selection()))
        if not keys:
            self.status.set("Select one or more runs in the run history to delete them.")
            return
        self.delete_runs(keys)

    def delete_finished_runs(self):
        self.delete_runs(list(self.batches), every=True)

    def delete_runs(self, keys, every=False):
        """Ask, then remove runs from the history and optionally delete their folders (never running ones)."""
        busy = [key for key in keys if key in self.jobs]
        keys = [key for key in keys if key not in self.jobs]
        if not keys:
            self.status.set("Stop a running batch before deleting it." if busy else "There are no runs to delete.")
            return
        size = 0
        for key in keys:
            for folder, _, names in os.walk(self.batch_folder(key)):
                for name in names:
                    try:
                        size += (Path(folder) / name).stat().st_size
                    except OSError:
                        pass
        count = f"{len(keys)} run{'s' if len(keys) != 1 else ''}"
        dialog = tk.Toplevel(self.root)
        dialog.title("Delete runs")
        dialog.transient(self.root)
        dialog.grab_set()
        fit_window(dialog, 640, 270, 500, 230)
        body = ttk.Frame(dialog, padding=px(16))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text=f"Remove {'all ' if every else ''}{count} from the run history?",
                  style="Title.TLabel").pack(anchor="w")
        note = ("Without the box below, the files stay on disk." + (
            f" {len(busy)} running batch{'es are' if len(busy) != 1 else ' is'} not included." if busy else ""))
        ttk.Label(body, text=note, style="Muted.TLabel", wraplength=px(600), justify="left").pack(
            anchor="w", pady=px(2, 12))
        delete_files = tk.BooleanVar(value=True)
        ttk.Checkbutton(body, variable=delete_files,
                        text=f"Also delete their result files ({size / 1e6:,.1f} MB). This cannot be undone.").pack(
            anchor="w")
        footer = ttk.Frame(body)
        footer.pack(side="bottom", fill="x")

        def finish():
            erase = delete_files.get()
            dialog.destroy()
            self.remove_runs(keys, erase)

        confirm = ttk.Button(footer, text="Delete", style="Primary.TButton", command=finish)
        confirm.pack(side="right")
        ttk.Button(footer, text="Cancel", command=dialog.destroy).pack(side="right", padx=px(6))
        delete_files.trace_add("write", lambda *_: confirm.configure(text="Delete" if delete_files.get() else "Remove"))
        dialog.bind("<Escape>", lambda _: dialog.destroy())

    def remove_runs(self, keys, delete_files):
        """Drop runs from the history; with delete_files remove their folders, else mark them hidden."""
        problems, done, gone = [], 0, 0
        for key in keys:
            folder = self.batch_folder(key)
            try:
                if not (folder / "batch.json").is_file():
                    gone += 1   # deleted outside the workbench: only the history entry is left
                elif delete_files:
                    if key not in self.batch_dirs:
                        raise OSError(f"{folder} is not a run folder")
                    shutil.rmtree(folder)
                else:
                    save_batch(folder, dict(self.batches[key], hidden=True))
            except OSError as error:
                problems.append(f"{key}: {error}")
                continue
            del self.batches[key]
            self.batch_dirs.pop(key, None)
            if self.runs.exists(key):
                self.runs.delete(key)
            done += 1
        self.case_changed()
        self.refresh_artifacts()
        self.status.set(f"{'Deleted' if delete_files else 'Removed from the history'}: {done} run"
                        f"{'s' if done != 1 else ''}"
                        + (f" ({gone} already deleted on disk)." if gone else "."))
        if problems:
            self.error("Some runs could not be removed:\n" + "\n".join(problems))

    def stop_latest(self):
        if not self.jobs:
            self.status.set("Nothing is running.")
            return
        self.stop(list(self.jobs)[-1])

    def stop(self, key):
        """Stop a batch: the running case is killed and its queued cases are not started."""
        try:
            self.jobs[key].cancel()
            self.update_batch(key)
            self.status.set(f"Stopping {self.runs.item(key, 'text')} ... structures it saved so far are kept.")
        except OSError as error:
            self.error(error)

    def show_run_menu(self, event):
        self.editor.mark_set("insert", f"@{event.x},{event.y}")
        self.show_cursor()
        self.run_menu.tk_popup(event.x_root, event.y_root)

    def cursor_line(self):
        return int(self.editor.index("insert").split(".")[0])

    def run_to_cursor(self):
        """Run the deck up to the step on the cursor line and save the structure there."""
        if self.engine.get() != "SUPREM4":
            self.status.set("Run to cursor line is for SUPREM4 process decks.")
            return
        try:
            stop = deck_points.run_to_line(self.deck_text(), self.cursor_line())
        except ValueError as error:
            self.error(error)
            return
        name = f"run-to-line-{stop}.str"
        if self.submit(cut=lambda _index, _values, rendered, _case: deck_points.truncate(rendered, stop, name),
                       meta={"run_to": stop}):
            self.status.set(f"Running to line {stop}; the structure there is saved as {name}.")

    def open_restart(self):
        """Choose a structure saved by an earlier run of this deck and run the rest of the deck from it."""
        if self.engine.get() != "SUPREM4":
            self.status.set("Restart from checkpoint is for SUPREM4 process decks.")
            return
        deck = self.deck_text()
        path = self.path or PROJECTS / "untitled.in"
        try:
            options, skipped = restart_options(path, deck, self.batches, busy=self.jobs, batch_dirs=self.batch_dirs)
        except (OSError, ValueError) as error:
            self.error(error)
            return
        if not options:
            reason = (f"{skipped} saved structure{'s' if skipped != 1 else ''} from earlier runs of this deck "
                      "no longer match it: the deck changed before them." if skipped else
                      "No earlier run of this deck saved a structure (.str).")
            self.error(f"{reason}\n\nRun the deck, or use Run to cursor line, to save one. A structure is saved "
                       "by each structure outfile= card and at the end of a run to a line.")
            return
        cursor = self.cursor_line()
        dialog = tk.Toplevel(self.root)
        dialog.title("Restart from checkpoint")
        dialog.transient(self.root)
        dialog.grab_set()
        fit_window(dialog, 900, 480, 640, 360)
        body = ttk.Frame(dialog, padding=px(14))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Restart the deck from a structure an earlier run saved.",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(body, text="Only structures whose earlier steps match the current deck are listed. The run "
                             "replays the method, option and model cards before the checkpoint, loads it, "
                             "and continues after its line (to the end of the deck, or to a chosen line).",
                  style="Muted.TLabel", wraplength=px(860)).pack(
            anchor="w", pady=px(2, 8))
        footer = ttk.Frame(body)
        footer.pack(side="bottom", fill="x", pady=px(10, 0))
        stop_row = ttk.Frame(body)
        stop_row.pack(side="bottom", fill="x", pady=px(8, 0))
        table = ttk.Frame(body)
        table.pack(fill="both", expand=True)
        tree = ttk.Treeview(table, columns=("line", "step", "file", "run", "cases", "note"), show="headings",
                            selectmode="browse", height=8)
        for column, label, width in (("line", "After line", 80), ("step", "Step", 240), ("file", "Checkpoint", 170),
                                     ("run", "Saved by run", 130), ("cases", "Cases", 70), ("note", "Note", 200)):
            tree.heading(column, text=label, anchor="w")
            tree.column(column, width=px(width), stretch=column in {"step", "note"})
        style_table(tree)
        scrollable(table, tree)
        options.sort(key=lambda option: (option.line, option.batch), reverse=True)
        for index, option in enumerate(options):
            note = option.problem or ("Settings changed since this run" if option.settings_changed else "")
            cases = f"{len(option.cases)} of {option.total}" if option.total > 1 else ""
            tree.insert("", "end", iid=str(index), values=(option.line, option.step[:80], option.name, option.created,
                                                          cases, note))
        best = next((i for i, option in enumerate(options) if option.line <= cursor and not option.problem),
                    next((i for i, option in enumerate(options) if not option.problem), 0))
        tree.selection_set(str(best))
        tree.see(str(best))

        run_mode = tk.StringVar(dialog, value="end")
        default_stop = str(cursor) if cursor > options[best].line else ""
        stop_line_var = tk.StringVar(dialog, value=default_stop)
        ttk.Label(stop_row, text="Run until:").pack(side="left", padx=px(0, 8))
        ttk.Radiobutton(stop_row, text="End of deck", variable=run_mode, value="end").pack(side="left", padx=px(0, 12))
        ttk.Radiobutton(stop_row, text="Stop after line:", variable=run_mode, value="line").pack(side="left")
        stop_entry = ttk.Entry(stop_row, textvariable=stop_line_var, width=8)
        stop_entry.pack(side="left", padx=px(6, 8))
        ttk.Label(stop_row, text="(saves run-to-line-N.str)", style="Muted.TLabel").pack(side="left")
        stop_entry.bind("<KeyPress>", lambda _: run_mode.set("line"))
        if skipped:
            ttk.Label(footer, text=f"{skipped} older checkpoint{'s' if skipped != 1 else ''} hidden: the deck "
                                   "changed before them.", style="Muted.TLabel").pack(side="left")

        def restart(_=None):
            option = options[int(tree.selection()[0])]
            if option.problem:
                messagebox.showerror("Restart from checkpoint", option.problem, parent=dialog)
                return
            meta = {"restart": {"line": option.line, "batch": option.batch, "checkpoint": option.name}}
            stop = None
            if run_mode.get() == "line":
                raw = stop_line_var.get().strip()
                try:
                    target = int(raw)
                    if target <= 0:
                        raise ValueError
                except ValueError:
                    messagebox.showerror("Restart from checkpoint",
                                         "Enter a positive editor line number to stop after.", parent=dialog)
                    stop_entry.focus_set()
                    return
                try:
                    stop = deck_points.run_to_line(deck, target)
                except ValueError as error:
                    messagebox.showerror("Restart from checkpoint", str(error), parent=dialog)
                    return
                if stop <= option.line:
                    messagebox.showerror(
                        "Restart from checkpoint",
                        f"Stop line ({stop}) must be after the checkpoint line ({option.line}).",
                        parent=dialog,
                    )
                    stop_entry.focus_set()
                    return
                meta["run_to"] = stop
            cases = [dict(values) for values, _, _ in option.cases]
            overrides = {}
            if uses_masks(deck):   # the checkpoints' devices, cut from the layout that saved them
                overrides = {"layout": Path(self.batches[option.batch]["layout"]),
                             "devices": [values.pop("device") for values in cases]}
                cases = cases[:1]   # every device has the deck's factor defaults
            if self.submit(cases, parent=dialog, restart=option.cases, meta=meta, **overrides):
                dialog.destroy()
                if stop is not None:
                    self.status.set(f"Restarting after line {option.line} from {option.name} to line {stop} "
                                    f"(saves run-to-line-{stop}.str).")
                else:
                    self.status.set(f"Restarting after line {option.line} from {option.name}.")

        ttk.Button(footer, text="Restart", style="Primary.TButton", command=restart).pack(side="right")
        ttk.Button(footer, text="Close", command=dialog.destroy).pack(side="right", padx=px(6))
        tree.bind("<Double-1>", restart)

    def open_case_folder(self):
        directory = self.directory()
        if directory is None:
            self.status.set("Select a case to open its folder.")
            return
        self.launch(["xdg-open", str(directory)])

    def insert_report_notes(self, markdown=False):
        ReportDialog(self, markdown=markdown)

    def preview_report(self):
        from project_report import ProjectReportRenderer

        name = self.path.name if self.path else "Untitled deck"
        output = Path(mkdtemp(prefix="tcad-report-")) / REPORT_FILENAME
        deck_dir = self.path.parent if self.path else None
        layout = self.layout or (find_devices_file(self.path) if self.path else None)
        renderer = ProjectReportRenderer({}, deck_dir, layout=layout, allow_empty=True)
        self.show_report(output, self.deck_text(), name=name,
                         deck_dir=deck_dir,
                         metadata=("Editor preview",),
                         renderer=renderer)

    def build_case_report(self, editor=False):
        from project_report import ProjectReportRenderer

        key, case = self.selected_case()
        if case is None:
            self.status.set("Select a run case to provide the report data.")
            return
        if case["status"] in {"Queued", "Running"}:
            self.status.set("Wait for the case to finish before building its report.")
            return
        batch = self.batches[key]
        directory = self.batch_folder(key) / case["name"]
        try:
            deck = self.deck_text() if editor else (directory / batch["deck"]).read_text(encoding="utf-8")
            origin = self.path.parent if editor and self.path else Path(batch["source"]).parent
            name = self.path.name if editor and self.path else batch.get("title", batch["deck"])
            metadata = (("Current editor notes" if editor else name), case["name"], case["status"],
                        ", ".join(f"{sample}={value}" for sample, value in case["values"].items()))
            output = directory / (EDITOR_FILENAME if editor else REPORT_FILENAME)
            device = case["values"].get("device", "")
            layout = batch.get("layout") or (self.layout if editor else None) or find_devices_file(Path(batch["source"]))
            renderer = ProjectReportRenderer({device: (directory, case["values"])}, origin, layout=layout)
            if self.show_report(output, deck, name=name, deck_dir=origin, case_dir=directory,
                                factors=case["values"], metadata=metadata, renderer=renderer):
                self.refresh_artifacts()
        except (OSError, UnicodeError) as error:
            self.error(error)

    def show_report(self, output, deck, *, name, **options):
        try:
            warnings = write_report(output, deck, title=f"{name} · Workbench report", **options)
        except ImportError:
            self.error("Report rendering needs Mistune. Install mistune and restart the workbench.")
            return False
        except (OSError, ValueError) as error:
            self.error(error)
            return False
        self.launch(["xdg-open", str(output)])
        detail = f" · {len(warnings)} source issue(s) shown in the report" if warnings else ""
        self.status.set(f"Report saved to {output}{detail}")
        return True

    def open_viewer(self):
        chosen = self.artifacts.selection()
        directory = self.directory()
        if chosen and directory is not None:
            candidate = directory / chosen[0]
            if candidate.is_file() and (candidate.suffix.lower() in (MESH_FILES | {".tif", ".dat", ".csv", ".tsv"})
                                        or candidate.name.endswith(".measurement.json")):
                self.launch([sys.executable, str(VIEWER), str(candidate)])
                return
        initial_dir = directory if directory is not None else (self.path.parent if self.path else PROJECTS)
        self.launch([sys.executable, str(VIEWER), "--initial-dir", str(initial_dir)])

    def open_result(self):
        name = filedialog.askopenfilename(
            parent=self.root, initialdir=self.path.parent if self.path else PROJECTS,
            filetypes=[
                ("TCAD results", "*.str *.vtu *.tif3d *.csv *.tsv *.dat *.log *.json *.txt *.sol"),
                ("All files", "*"),
            ],
        )
        if name:
            self.show_artifact(Path(name))

    def open_artifact(self):
        chosen = self.artifacts.selection()
        directory = self.directory()
        if chosen and directory is not None:
            self.show_artifact(directory / chosen[0])
        else:
            self.status.set("Select an output file to open it.")

    def open_measurements(self):
        selection = self.artifacts.selection()
        key, case = self.selected_case()
        sources, peers, artifact = [], [], None
        if case and selection:
            candidate = Path(selection[0])
            if candidate.suffix.lower() in MESH_FILES or candidate.name.endswith(".measurement.json"):
                artifact = candidate
                folder = self.batch_folder(key)
                sources = [(case["name"], folder / case["name"] / artifact)]
                peers = [(item["name"] + (" · " + self.values_label(item) if item["values"] else ""),
                          folder / item["name"] / artifact) for item in self.batches[key]["cases"]
                         if item["status"] == "Completed"]
        MeasurementDialog(self, sources, peers, artifact)

    def measure_doping(self):
        chosen = self.artifacts.selection()
        key, case = self.selected_case()
        if not chosen or case is None or Path(chosen[0]).suffix.lower() not in MESH_FILES:
            self.status.set("Select a saved .str or .vtu structure to measure doping.")
            return
        if case["status"] in {"Queued", "Running"}:
            self.status.set("Wait for this case to finish before sampling its structure.")
            return
        folder = self.batch_folder(key)
        target = folder / case["name"] / chosen[0]
        cases = []
        for entry in self.batches[key]["cases"]:
            path = folder / entry["name"] / chosen[0]
            if entry["status"] == "Completed" and path.is_file():
                label = self.values_label(entry)
                cases.append((f"{entry['name']} • {label}" if label else entry["name"], path))
        try:
            DopingDialog(self, target, cases)
        except (ImportError, OSError, ValueError, RuntimeError, KeyError, IndexError) as error:
            self.error(error)

    def show_artifact(self, path):
        suffix = path.suffix.lower()
        if path.name in REPORT_FILES or suffix in {".png", ".jpg", ".jpeg"}:
            self.launch(["xdg-open", str(path)])
        elif suffix in MESH_FILES or suffix in PLOT_FILES or path.name.endswith(".measurement.json"):
            # structures, and electrical results in the viewer's I-V window: overlays of measured
            # data, the device width from devices.json, VT / BVDSS extraction
            self.launch([sys.executable, str(VIEWER), str(path)])
        elif suffix == ".cgns":
            self.launch(["xdg-open", str(path)])
        else:
            try:
                with path.open("rb") as stream:
                    value = stream.read(200_000).decode("utf-8", errors="replace")
            except OSError as error:
                self.error(error)
                return
            window = tk.Toplevel(self.root)
            window.title(path.name)
            fit_window(window, 850, 460)
            text = code_widget(window, state="disabled", padx=px(10), pady=px(8))
            scrollable(window, text, horizontal=True)
            self.set_text(text, value)

    def compare_curves(self):
        chosen = self.artifacts.selection()
        key, _ = self.selected_case()
        if not chosen or key is None or Path(chosen[0]).suffix.lower() not in PLOT_FILES:
            self.status.set("Select a CSV, TSV, or DAT output file to compare the matching file across cases.")
            return
        curves = []
        for case in self.batches[key]["cases"]:
            path = self.batch_folder(key) / case["name"] / chosen[0]
            if case["status"] == "Completed" and path.is_file():
                label = self.values_label(case) or case["name"]
                curves.append((label, path))
        if not curves:
            self.status.set("No completed case has this output file yet.")
            return
        self.plot_curves(chosen[0], curves)

    def plot_study(self):
        key, _ = self.selected_case()
        if key is None or not self.batches[key].get("study"):
            self.status.set("Select an implant-study batch to plot VT versus dose.")
            return
        cases = self.batches[key]["cases"]
        if not all("dose" in case["values"] for case in cases):
            self.status.set("This DOE has no factor named dose. Open its response table to compare cases.")
            return
        ordered = sorted(cases, key=lambda case: float(case["values"]["dose"]))
        samples = [(float(case["values"]["dose"]), case.get("VT_V", float("nan"))) for case in ordered]
        if not any("VT_V" in case for case in cases):
            self.status.set("This study has no extracted VT values yet.")
            return
        def open_point(index):
            row = self.case_id(key, ordered[index])
            self.runs.item(key, open=True)
            self.runs.selection_set(row)
            self.runs.see(row)
            self.workspace.select(self.results)
            self.details.select(self.artifact_tab)
            self.root.lift()

        self.plot_curves("VT versus implant dose", [],
                         tables=[("VT", ("Dose (cm⁻²)", "VT (V)"), tuple(zip(*samples)))],
                         extraction=False, pick_point=open_point)
        self.status.set("Select a point to inspect its case files.")

    def retry_flow(self):
        key, _ = self.selected_case()
        if key is None or not self.batches[key].get("flow") or key in self.jobs:
            self.status.set("Select a finished process-to-device DOE batch to retry.")
            return
        try:
            job = retry_study(self.batch_folder(key), self.batches[key])
            self.track_batch(job.folder, job.batch, job)
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.error(error)

    def view_flow_results(self):
        key, _ = self.selected_case()
        if key is None or not self.batches[key].get("study"):
            self.status.set("Select a process-to-device DOE or implant study.")
            return
        batch = self.batches[key]
        source = self.batch_folder(key) / (FLOW_RESULTS if batch.get("flow") else STUDY_RESULTS)
        if not source.is_file():
            self.status.set("The DOE will publish its table after the first case advances.")
            return
        try:
            with source.open(encoding="utf-8", newline="") as stream:
                headers, *responses = csv.reader(stream)
        except (OSError, ValueError) as error:
            self.error(error)
            return
        window = tk.Toplevel(self.root)
        window.title("DOE response table")
        fit_window(window, 1100, 510)
        frame = ttk.Frame(window, padding=px(12))
        frame.pack(fill="both", expand=True)
        table = ttk.Treeview(frame, columns=tuple(map(str, range(len(headers)))), show="headings")
        style_table(table)
        for index, heading in enumerate(headers):
            table.heading(str(index), text=heading, anchor="w")
            table.column(str(index), width=px(max(105, min(245, 9 * len(heading)))), stretch=False)
        for i, row in enumerate(responses):
            table.insert("", "end", iid=row[headers.index("case")], values=row,
                         tags=("alternate",) if i % 2 else ())
        scrollable(frame, table, horizontal=True)

        def inspect(_=None):
            if selection := table.selection():
                case_id = f"{key}/{selection[0]}"
                self.runs.item(key, open=True)
                self.runs.selection_set(case_id)
                self.runs.see(case_id)
                self.workspace.select(self.results)
                self.details.select(self.artifact_tab)
                self.root.lift()

        table.bind("<Double-1>", inspect)
        table.bind("<Return>", inspect)
        ttk.Label(window, padding=px(12, 0, 12, 8), text="Double-click a case to inspect its output files.",
                  style="Muted.TLabel").pack(anchor="w")

    def analyze_flow(self):
        key, _ = self.selected_case()
        if key is None or not self.batches[key].get("flow"):
            self.status.set("Select a process-to-device DOE run to analyze.")
            return
        source = self.batch_folder(key) / FLOW_RESULTS
        if not source.is_file():
            self.status.set("The DOE will publish its table after the first case advances.")
            return
        try:
            from doe_analysis import AnalysisWindow
            AnalysisWindow(self, source, self.batches[key].get("title", key))
        except (ImportError, OSError, ValueError) as error:
            self.error(error)

    def build_project_report(self):
        """One report over every device of a project: its deck's #| notes against all finished cases."""
        key, _ = self.selected_case()
        if key is None or not self.batches[key].get("flow"):
            # Fall back to the latest finished run of the open project deck.
            source = None
            if self.path is not None:
                source = str(device_deck.process_deck(self.path) if device_deck.is_device_file(self.path) else self.path)
            candidates = [other for other in sorted(self.batches, reverse=True)
                          if self.batches[other].get("flow")
                          and (source is None or self.batches[other].get("source") == source)
                          and any(case.get("status") == "Completed" for case in self.batches[other]["cases"])]
            key = candidates[0] if candidates else None
        if key is None:
            self.status.set("Run the project first (or select a finished project run) to build a project report.")
            return
        batch, folder = self.batches[key], self.batch_folder(key)
        if not any(case.get("status") == "Completed" for case in batch["cases"]):
            self.status.set("The project has no finished case yet.")
            return
        try:
            from project_report import project_cases_from_runs, write_project_report

            project = json.loads((folder / "study-project.json").read_text(encoding="utf-8"))
            title = batch.get("title", key)
            # every run of the same project file, oldest first: each device from its newest finished run
            runs = [(self.batch_folder(other), self.batches[other]) for other in sorted(self.batches)
                    if self.batches[other].get("flow") and self.batches[other].get("source") == batch.get("source")]
            cases = project_cases_from_runs(runs)
            output = folder / "project-report.html"
            warnings = write_project_report(output, project, batch, folder, title=f"{title} · Project report",
                                            metadata=(title, f"{len(cases)} device(s) from {len(runs)} run(s)"),
                                            cases=cases)
        except ImportError as error:
            self.error(f"Project reports need {error.name or 'an optional package'} "
                       "(see INSTALL.md for the Python packages).")
            return
        except (OSError, ValueError, KeyError) as error:
            self.error(error)
            return
        self.launch(["xdg-open", str(output)])
        detail = f" · {len(warnings)} source issue(s) shown in the report" if warnings else ""
        self.status.set(f"Report saved to {output}{detail}")

    def export_study(self):
        key, _ = self.selected_case()
        if key is None or not self.batches[key].get("study"):
            self.status.set("Select a DOE or implant-study batch to export its responses.")
            return
        filename = FLOW_RESULTS if self.batches[key].get("flow") else STUDY_RESULTS
        source = self.batch_folder(key) / filename
        if not source.is_file():
            self.status.set("The study has not produced results yet.")
            return
        target = file_dialogs.asksaveasfilename(parent=self.root, initialfile=filename, defaultextension=".csv",
                                              filetypes=[("CSV table", "*.csv")])
        if target:
            try:
                if Path(target).resolve() != source.resolve():
                    shutil.copyfile(source, target)
                self.status.set(f"Saved {target}")
            except OSError as error:
                self.error(error)

    def plot_curves(self, title, sources, axes=None, measurement=None, *,
                    tables=None, extraction=True, pick_point=None):
        try:
            from matplotlib.backends.backend_tkagg import NavigationToolbar2Tk
            from matplotlib.figure import Figure

            if tables is None:
                tables = [(label, *read_table(path)) for label, path in sources]
            labels = tables[0][1]
            if any(columns != labels for _, columns, _ in tables):
                raise ValueError("The selected case files have different columns or column order.")
        except (ImportError, OSError, ValueError) as error:
            self.error(error)
            return

        window = tk.Toplevel(self.root)
        window.title(f"Curves • {title}")
        fit_window(window, 960, 640)
        controls = ttk.Frame(window, padding=px(10))
        controls.pack(fill="x")
        options = [f"{i}  {name}" for i, name in enumerate(labels, 1)]
        x_axis = ttk.Combobox(controls, values=options, state="readonly", width=24)
        y_axis = ttk.Combobox(controls, values=options, state="readonly", width=24)
        for label, axis in (("X", x_axis), ("Y", y_axis)):
            ttk.Label(controls, text=label).pack(side="left", padx=px(0, 4))
            axis.pack(side="left", padx=px(0, 10))
        x_axis.current(0)
        y_axis.current(1)
        for i, label in enumerate(labels) if axes is None else ():
            if label.startswith("Vapp(") and len(set(tables[0][2][i])) > 1:
                x_axis.current(i)
                current = "I(" + label.split("(", 1)[1].split(")", 1)[0] + ")"
                if (match := next((j for j, name in enumerate(labels) if name.startswith(current)), None)) is not None:
                    y_axis.current(match)
                break
        if axes is not None:
            for axis, label in zip((x_axis, y_axis), axes):
                try:
                    axis.current(column_index(labels, label))
                except ValueError as error:
                    self.status.set(str(error))

        fig = Figure(facecolor=BG, layout="constrained")
        ax = fig.add_subplot()
        plot = figure_canvas(fig, window)
        toolbar = NavigationToolbar2Tk(plot, window, pack_toolbar=False)
        toolbar.configure(background=TINT)
        for child in toolbar.winfo_children():
            child.configure(background=TINT)
            if isinstance(child, (tk.Button, tk.Checkbutton)):
                child.configure(activebackground=SELECTION)
        toolbar.pack(side="bottom", fill="x")
        plot.get_tk_widget().pack(side="top", fill="both", expand=True)
        scale = tk.BooleanVar(window, value=False)
        if pick_point is not None:
            def select_point(event):
                if not toolbar.mode and len(event.ind):
                    pick_point(int(event.ind[0]))
            plot.mpl_connect("pick_event", select_point)

        def render(_=None):
            x, y = x_axis.current(), y_axis.current()
            ax.clear()
            ax.set_facecolor(PANEL)
            ax.tick_params(colors=MUTED)
            for spine in ax.spines.values():
                spine.set_color(EDGE)
            ax.set_xlabel(labels[x], color=FG)
            ax.set_ylabel(("|" + labels[y] + "|") if scale.get() else labels[y], color=FG)
            ax.set_title(title, loc="left", color=FG)
            ax.grid(color=EDGE)
            for i, (label, _, data) in enumerate(tables):
                yy = [abs(value) for value in data[y]] if scale.get() else data[y]
                ax.plot(data[x], yy, marker="o" if pick_point is not None else ".",
                        ms=5 if pick_point is not None else 3, lw=1.5, label=label,
                        color=CURVES[i % len(CURVES)],
                        linestyle=("-", "--", "-.", ":")[(i // len(CURVES)) % 4],
                        **({"picker": 5} if pick_point is not None else {}))
            ax.set_yscale("log" if scale.get() else "linear", **({"nonpositive": "mask"} if scale.get() else {}))
            if len(tables) > 1:
                ax.legend(facecolor=PANEL, labelcolor=FG, edgecolor=EDGE, fontsize=8,
                          ncols=min(4, (len(tables) + 7) // 8))
            plot.draw_idle()
            toolbar.update()

        ttk.Checkbutton(controls, text="Log |Y|", variable=scale, command=render).pack(side="left")
        if extraction:
            ttk.Button(
                controls, text="Extract VT / BVDSS",
                command=lambda: ExtractionDialog(window, tables, x_axis.current(), y_axis.current(),
                                                 measurement),
            ).pack(side="right")
        for axis in (x_axis, y_axis):
            axis.bind("<<ComboboxSelected>>", render)
        render()

    def launch(self, command):
        try:
            subprocess.Popen(command, start_new_session=True)
        except OSError as error:
            self.error(error)

    def error(self, error, parent=None):
        messagebox.showerror("Open TCAD Workbench", str(error), parent=parent or self.root)

    def close(self):
        self._sync_from_active()
        for tab in list(self.tabs):
            if tab.dirty:
                self.select_tab(tab)
                if not self.confirm_save():
                    return
        if self.jobs:
            if not messagebox.askyesno("Active runs", "Cancel the active batches and close the workbench?",
                                       parent=self.root):
                return
            for job in self.jobs.values():
                try:
                    job.cancel()
                except OSError as error:
                    self.error(error)
                    return
            self.closing = True
            self.status.set("Canceling active batches...")
        else:
            self.root.destroy()


def main():
    root = tk.Tk()
    if not has_scalable_fonts(root):
        remedy = ("Reinstall with ./install.sh --python PYTHON, naming a Python whose Tk uses Xft "
                  "(for example /usr/bin/python3 with python3-tk)." if tcad_paths.INSTALLED else
                  "Start the workbench with workbench/launch.sh or a Python whose Tk uses Xft "
                  "(for example /usr/bin/python3 with python3-tk).")
        print(f"warning: the Tk library of {sys.executable} has no Xft font support, so text is drawn "
              f"with blurry X11 bitmap fonts. {remedy}", file=sys.stderr)
    Workbench(root)
    root.mainloop()


if __name__ == "__main__":
    main()
