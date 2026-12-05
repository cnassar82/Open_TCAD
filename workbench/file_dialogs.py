"""Themed Save As and Choose Folder dialogs with a New Folder button.

On Linux/X11, Tk's built-in ``tk_getSaveFile`` and ``tk_chooseDirectory`` dialogs do not provide a
button to create a new directory. These drop-in replacements match the workbench theme and let the
user create folders directly inside any save or folder-selection dialog.
"""

from __future__ import annotations

import fnmatch
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from ui_theme import ERROR, fit_window, px, style_table


def _parse_patterns(filetypes) -> list[tuple[str, list[str]]]:
    """Normalize Tk filetypes=[(label, '*.csv *.tsv'), ...] into (label, [patterns])."""
    if not filetypes:
        return [("All files", ["*"])]
    parsed = []
    for label, spec in filetypes:
        if isinstance(spec, (list, tuple)):
            patterns = [str(p) for p in spec if str(p).strip()]
        else:
            patterns = [p for p in str(spec).split() if p]
        parsed.append((str(label), patterns or ["*"]))
    return parsed


def _matches(name: str, patterns: list[str]) -> bool:
    lower = name.lower()
    return any(p in {"*", "*.*"} or fnmatch.fnmatch(lower, p.lower()) for p in patterns)


def _format_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def create_folder(parent_dir: Path, name: str) -> Path:
    """Create a subfolder inside ``parent_dir`` and return its path.

    Rejects empty names and parent-directory traversal (``..``).
    """
    cleaned = name.strip()
    if not cleaned:
        raise ValueError("Enter a folder name.")
    candidate = Path(cleaned)
    if candidate.is_absolute() or ".." in candidate.parts or cleaned in {".", "./"}:
        raise ValueError("Enter a relative folder name without '..'.")
    target = parent_dir / candidate
    target.mkdir(parents=True, exist_ok=True)
    return target


def resolve_save_target(current_dir: Path, filename: str, defaultextension: str = "") -> Path:
    """Resolve the user's filename entry against ``current_dir`` and apply ``defaultextension``."""
    cleaned = filename.strip()
    if not cleaned:
        raise ValueError("Enter a file name.")
    raw = Path(cleaned).expanduser()
    target = raw if raw.is_absolute() else current_dir / raw
    if defaultextension and not target.is_dir() and not target.suffix:
        ext = defaultextension if defaultextension.startswith(".") else f".{defaultextension}"
        target = target.with_name(target.name + ext)
    return target


class _FileDialog:
    def __init__(self, parent, *, mode: str, title: str, initialdir=None, initialfile: str = "",
                 defaultextension: str = "", filetypes=None):
        self.mode = mode  # "save" or "dir"
        self.defaultextension = defaultextension or ""
        self.filters = _parse_patterns(filetypes)
        self.result = ""

        start = Path(initialdir).expanduser() if initialdir else Path.home()
        if start.is_file():
            start = start.parent
        while not start.is_dir() and start != start.parent:
            start = start.parent
        self.current = start.resolve() if start.is_dir() else Path.home()

        win = self.window = tk.Toplevel(parent)
        win.title(title)
        if parent is not None:
            win.transient(parent)
        win.grab_set()
        fit_window(win, 740, 500, 560, 380)

        body = ttk.Frame(win, padding=px(12))
        body.pack(fill="both", expand=True)

        # Path bar + Up + New Folder
        nav = ttk.Frame(body)
        nav.pack(fill="x", pady=px(0, 8))
        ttk.Button(nav, text="Up", command=self._go_up).pack(side="left", padx=px(0, 6))
        self.path_var = tk.StringVar(win, value=str(self.current))
        path_entry = ttk.Entry(nav, textvariable=self.path_var)
        path_entry.pack(side="left", fill="x", expand=True)
        path_entry.bind("<Return>", self._go_to_typed)
        ttk.Button(nav, text="New Folder…", command=self._new_folder).pack(side="left", padx=px(6, 0))

        # Directory listing
        listing = ttk.Frame(body)
        listing.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(listing, columns=("type", "size"), show="tree headings", selectmode="browse")
        style_table(self.tree)
        self.tree.heading("#0", text="Name", anchor="w")
        self.tree.heading("type", text="Type", anchor="w")
        self.tree.heading("size", text="Size", anchor="e")
        self.tree.column("#0", width=px(400), stretch=True)
        self.tree.column("type", width=px(110), stretch=False)
        self.tree.column("size", width=px(100), stretch=False, anchor="e")
        ybar = ttk.Scrollbar(listing, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ybar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        ybar.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-1>", self._on_activate)
        self.tree.bind("<Return>", self._on_activate)
        self._entries: dict[str, Path] = {}

        # Form (file name + type filter for save mode)
        self.name_var = tk.StringVar(win, value=str(initialfile or ""))
        self.filter_var = tk.StringVar(win, value=self.filters[0][0])
        if mode == "save":
            form = ttk.Frame(body)
            form.pack(fill="x", pady=px(8, 0))
            form.columnconfigure(1, weight=1)
            ttk.Label(form, text="File name").grid(row=0, column=0, sticky="w", padx=px(0, 8), pady=px(3))
            self.name_entry = ttk.Entry(form, textvariable=self.name_var)
            self.name_entry.grid(row=0, column=1, sticky="ew", pady=px(3))
            self.name_entry.bind("<Return>", lambda _: self._confirm())
            if filetypes:
                ttk.Label(form, text="File type").grid(row=1, column=0, sticky="w", padx=px(0, 8), pady=px(3))
                combo = ttk.Combobox(form, textvariable=self.filter_var, state="readonly",
                                     values=[label for label, _ in self.filters])
                combo.grid(row=1, column=1, sticky="ew", pady=px(3))
                combo.bind("<<ComboboxSelected>>", lambda _: self._populate())
        else:
            self.name_entry = None

        self.error_var = tk.StringVar(win, value="")
        ttk.Label(body, textvariable=self.error_var, foreground=ERROR).pack(anchor="w", pady=px(4, 0))

        # Footer
        footer = ttk.Frame(body)
        footer.pack(fill="x", pady=px(6, 0))
        self.show_hidden = tk.BooleanVar(win, value=False)
        ttk.Checkbutton(footer, text="Show hidden", variable=self.show_hidden,
                        command=self._populate).pack(side="left")
        ok_label = "Save" if mode == "save" else "Select Folder"
        ttk.Button(footer, text=ok_label, style="Primary.TButton", command=self._confirm).pack(side="right")
        ttk.Button(footer, text="Cancel", command=self._cancel).pack(side="right", padx=px(6))

        win.bind("<Escape>", lambda _: self._cancel())
        win.protocol("WM_DELETE_WINDOW", self._cancel)
        self._populate()
        if self.name_entry is not None:
            self.name_entry.focus_set()
            self.name_entry.selection_range(0, "end")

    def _active_patterns(self) -> list[str]:
        selected = self.filter_var.get()
        for label, patterns in self.filters:
            if label == selected:
                return patterns
        return ["*"]

    def _populate(self):
        self.tree.delete(*self.tree.get_children())
        self._entries.clear()
        self.path_var.set(str(self.current))
        self.error_var.set("")
        try:
            children = list(self.current.iterdir())
        except OSError as error:
            self.error_var.set(str(error))
            return
        hidden = self.show_hidden.get()
        dirs, files = [], []
        patterns = self._active_patterns()
        for entry in children:
            if not hidden and entry.name.startswith("."):
                continue
            try:
                is_dir = entry.is_dir()
            except OSError:
                continue
            if is_dir:
                dirs.append(entry)
            elif self.mode == "save" and _matches(entry.name, patterns):
                files.append(entry)
        dirs.sort(key=lambda p: p.name.lower())
        files.sort(key=lambda p: p.name.lower())
        index = 0
        for entry in dirs:
            iid = self.tree.insert("", "end", text=f"{entry.name}/", values=("Folder", ""),
                                   tags=("alternate",) if index % 2 else ())
            self._entries[iid] = entry
            index += 1
        for entry in files:
            try:
                size = _format_size(entry.stat().st_size)
            except OSError:
                size = ""
            ext = entry.suffix[1:].upper() if entry.suffix else "File"
            iid = self.tree.insert("", "end", text=entry.name, values=(ext, size),
                                   tags=("alternate",) if index % 2 else ())
            self._entries[iid] = entry
            index += 1

    def _go_up(self):
        parent = self.current.parent
        if parent != self.current:
            self.current = parent
            self._populate()

    def _go_to_typed(self, _=None):
        typed = Path(self.path_var.get().strip()).expanduser()
        if typed.is_dir():
            self.current = typed.resolve()
            self._populate()
        else:
            self.error_var.set(f"Folder not found: {typed}")

    def _new_folder(self):
        name = simpledialog.askstring("New Folder", "Folder name:", parent=self.window)
        if name is None:
            return
        try:
            created = create_folder(self.current, name)
        except (OSError, ValueError) as error:
            self.error_var.set(str(error))
            return
        self.current = created.resolve()
        self._populate()

    def _on_select(self, _=None):
        selected = self.tree.selection()
        if not selected or self.mode != "save":
            return
        entry = self._entries.get(selected[0])
        if entry is not None and entry.is_file():
            self.name_var.set(entry.name)

    def _on_activate(self, _=None):
        selected = self.tree.selection()
        if not selected:
            return
        entry = self._entries.get(selected[0])
        if entry is None:
            return
        if entry.is_dir():
            self.current = entry.resolve()
            self._populate()
        elif self.mode == "save":
            self.name_var.set(entry.name)
            self._confirm()

    def _confirm(self):
        if self.mode == "dir":
            self.result = str(self.current)
            self.window.destroy()
            return
        try:
            target = resolve_save_target(self.current, self.name_var.get(), self.defaultextension)
        except ValueError as error:
            self.error_var.set(str(error))
            return
        if target.is_dir():
            self.current = target.resolve()
            self._populate()
            return
        if not target.parent.is_dir():
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
            except OSError as error:
                self.error_var.set(str(error))
                return
        if target.exists():
            if not messagebox.askyesno("Confirm Save As", f"“{target.name}” already exists. Replace it?",
                                       parent=self.window):
                return
        self.result = str(target)
        self.window.destroy()

    def _cancel(self):
        self.result = ""
        self.window.destroy()

    def show(self) -> str:
        self.window.wait_window()
        return self.result


def asksaveasfilename(parent=None, title="Save As", initialdir=None, initialfile="",
                      defaultextension="", filetypes=None) -> str:
    """Drop-in replacement for ``tkinter.filedialog.asksaveasfilename`` with a New Folder button."""
    return _FileDialog(parent, mode="save", title=title, initialdir=initialdir,
                       initialfile=initialfile, defaultextension=defaultextension,
                       filetypes=filetypes).show()


def askdirectory(parent=None, title="Choose Folder", initialdir=None) -> str:
    """Drop-in replacement for ``tkinter.filedialog.askdirectory`` with a New Folder button."""
    return _FileDialog(parent, mode="dir", title=title, initialdir=initialdir).show()
