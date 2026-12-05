"""Shared desktop styles for the workbench and its dialogs."""

import os
import re
import subprocess
import tkinter as tk
from tkinter import font, ttk

# Pixel sizes in the UI code are written for a 96 dpi screen; px() scales them
# to the desktop's DPI once apply_theme() has run.
SCALE = 1.0

BG = "#f6f8fb"
PANEL = "#ffffff"
TINT = "#eef2f7"
EDGE = "#d4dce7"
FG = "#182538"
MUTED = "#53647a"
ACCENT = "#2356a8"
ACCENT_HOVER = "#194687"
SELECTION = "#dbe9fd"
HEADER = "#142338"
HEADER_FG = "#f6f9fe"
HEADER_MUTED = "#c0cde0"

CODE_BG = "#152133"
CODE_FG = "#e3ebf6"
CODE_GUTTER = "#101b2b"
CODE_MUTED = "#9eafc4"
CODE_SELECTION = "#36577f"
SYNTAX = {
    "report": "#9dd8e1",
    "comment": CODE_MUTED,
    "command": "#9cc9ff",
    "key": "#cbd6e9",
    "number": "#f3c58e",
    "factor": "#8fdec8",
}
SUCCESS = "#17624b"
WARNING = "#805218"
ERROR = "#a12b32"
CURVES = ("#2456a8", "#087e72", "#aa531d", "#7449a9", "#b43a62", "#52667a")


def px(*values):
    """Scale 96 dpi pixel sizes to the screen: px(12) -> int, px(12, 8) -> tuple."""
    scaled = tuple(int(round(value * SCALE)) for value in values)
    return scaled[0] if len(scaled) == 1 else scaled


def fit_window(window, width, height, min_width=None, min_height=None):
    """Size a window in 96 dpi pixels, scaled and kept inside the screen."""
    screen_w, screen_h = window.winfo_screenwidth(), window.winfo_screenheight()
    window.geometry(f"{min(px(width), int(screen_w * 0.92))}x{min(px(height), int(screen_h * 0.88))}")
    if min_width is not None:
        window.minsize(min(px(min_width), int(screen_w * 0.6)), min(px(min_height), int(screen_h * 0.6)))


def _desktop_dpi(root):
    """Logical DPI of the desktop; Tk itself assumes 96 on X11 and Xwayland."""
    override = os.environ.get("TCAD_UI_SCALE")
    if not override:   # the Settings dialog's display scale
        import tcad_paths
        override = str(tcad_paths.load_settings().get("ui_scale", ""))
    if override:
        try:
            return 96.0 * float(override)
        except ValueError:
            pass
    try:
        query = subprocess.run(["xrdb", "-query"], capture_output=True, text=True, timeout=2).stdout
        match = re.search(r"^Xft\.dpi:\s*([0-9.]+)", query, re.MULTILINE)
        if match:
            return float(match.group(1))
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        gdk = float(os.environ.get("GDK_SCALE", "1")) * float(os.environ.get("GDK_DPI_SCALE", "1"))
        if gdk > 1.0:
            return 96.0 * gdk
    except ValueError:
        pass
    return root.winfo_fpixels("1i")


def has_scalable_fonts(root):
    """False when Tk was built without Xft and can only draw X11 bitmap fonts."""
    return any(name != name.lower() for name in font.families(root))


def apply_theme(root):
    global SCALE
    SCALE = min(4.0, max(1.0, _desktop_dpi(root) / 96.0))
    root.tk.call("tk", "scaling", 96.0 * SCALE / 72.0)
    theme = ttk.Style(root)
    theme.theme_use("clam")
    families = set(font.families(root))
    family = next((name for name in ("Inter", "Aptos", "Noto Sans", "DejaVu Sans") if name in families),
                  "TkDefaultFont")
    mono = next((name for name in ("JetBrains Mono", "Liberation Mono", "DejaVu Sans Mono") if name in families),
                "TkFixedFont")
    for named in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        face = font.nametofont(named, root)
        face.configure(family=family if family != "TkDefaultFont" else face.actual("family"), size=10)
    fixed = font.nametofont("TkFixedFont", root)
    fixed.configure(family=mono if mono != "TkFixedFont" else fixed.actual("family"), size=10)
    family = font.nametofont("TkDefaultFont", root).actual("family")

    root.configure(background=BG)
    theme.configure(".", font="TkDefaultFont", background=BG, foreground=FG, troughcolor=TINT,
                    bordercolor=EDGE, lightcolor=EDGE, darkcolor=EDGE, fieldbackground=PANEL,
                    selectbackground=SELECTION, selectforeground=FG, insertcolor=FG, arrowcolor=MUTED)
    theme.configure("Header.TFrame", background=HEADER)
    theme.configure("Header.TLabel", background=HEADER, foreground=HEADER_FG,
                    font=(family, 19, "bold"))
    theme.configure("HeaderMeta.TLabel", background=HEADER, foreground=HEADER_MUTED)
    theme.configure("Panel.TFrame", background=PANEL, bordercolor=EDGE, borderwidth=1, relief="solid")
    theme.configure("Surface.TFrame", background=PANEL)
    theme.configure("Toolbar.TFrame", background=TINT, bordercolor=EDGE, borderwidth=1, relief="solid")
    theme.configure("Muted.TLabel", foreground=MUTED)
    theme.configure("PanelMuted.TLabel", background=PANEL, foreground=MUTED)
    theme.configure("Toolbar.TLabel", background=TINT, foreground=MUTED)
    theme.configure("Title.TLabel", font=(family, 17, "bold"))
    theme.configure("Section.TLabel", font=(family, 11, "bold"))
    theme.configure("PanelHeading.TLabel", background=PANEL, font=(family, 11, "bold"))

    for name in ("TButton", "TMenubutton"):
        theme.configure(name, background=PANEL, padding=px(10, 6), borderwidth=1, relief="flat",
                        focusthickness=1, focuscolor=ACCENT)
        theme.map(name, background=[("disabled", TINT), ("pressed", SELECTION), ("active", TINT)],
                  foreground=[("disabled", MUTED)], bordercolor=[("focus", ACCENT)])
    theme.configure("Primary.TButton", background=ACCENT, foreground="#ffffff",
                    bordercolor=ACCENT, lightcolor=ACCENT, darkcolor=ACCENT, focuscolor="#ffffff")
    theme.map("Primary.TButton",
              background=[("disabled", TINT), ("pressed", ACCENT_HOVER), ("active", ACCENT_HOVER)],
              foreground=[("disabled", MUTED), ("!disabled", "#ffffff")])
    theme.configure("Header.TButton", background="#233851", foreground=HEADER_FG,
                    bordercolor="#4a607a", lightcolor="#4a607a", darkcolor="#4a607a",
                    focuscolor=HEADER_FG)
    theme.map("Header.TButton", background=[("pressed", "#354f6f"), ("active", "#304762")])
    theme.configure("TButton", width=0)

    for name in ("TCheckbutton", "TRadiobutton"):
        theme.configure(name, indicatorsize=px(14), indicatormargin=px(0, 2, 6, 2), padding=px(2),
                        indicatorbackground=PANEL, upperbordercolor=EDGE, lowerbordercolor=EDGE)
        theme.map(name, indicatorbackground=[("disabled", TINT), ("pressed", SELECTION)],
                  background=[("active", BG)])
    theme.configure("TEntry", padding=px(6, 4))
    theme.configure("TCombobox", padding=px(6, 4), background=PANEL, arrowsize=px(12))
    for name in ("TEntry", "TCombobox"):
        theme.map(name, bordercolor=[("focus", ACCENT)], fieldbackground=[("disabled", TINT)])
    theme.map("TCombobox", foreground=[("readonly", FG)],
              fieldbackground=[("readonly", PANEL), ("disabled", TINT)])
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", SELECTION)
    root.option_add("*TCombobox*Listbox.selectForeground", FG)

    theme.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 0))
    theme.configure("TNotebook.Tab", padding=px(16, 8), background=TINT, foreground=MUTED)
    theme.map("TNotebook.Tab", background=[("selected", PANEL), ("active", SELECTION)],
              foreground=[("selected", ACCENT), ("active", FG)],
              bordercolor=[("selected", EDGE)], expand=[("selected", (0, 0, 0, 0))])
    theme.configure("Treeview", background=PANEL, fieldbackground=PANEL, rowheight=px(28),
                    borderwidth=0, indent=px(17))
    theme.configure("Item", indicatorsize=px(12), indicatormargins=px(2, 2, 4, 2))
    theme.configure("Treeview.Heading", background=TINT, foreground=FG, padding=px(7, 7),
                    font=(family, 10, "bold"), relief="flat")
    theme.map("Treeview", background=[("selected", SELECTION)], foreground=[("selected", FG)])
    theme.map("Treeview.Heading", background=[("active", SELECTION)])
    for direction in ("Vertical", "Horizontal"):
        theme.configure(f"{direction}.TScrollbar", width=px(12), arrowsize=px(10), background="#c8d3e2",
                        troughcolor=TINT, bordercolor=EDGE, lightcolor=TINT, darkcolor=TINT)
        theme.map(f"{direction}.TScrollbar", background=[("active", "#aebfd3")])
    theme.configure("TPanedwindow", sashwidth=px(9))
    theme.configure("TSeparator", background=EDGE)


def figure_canvas(figure, master):
    """FigureCanvasTkAgg with its HiDPI pixel ratio set before the widget maps.

    Matplotlib applies the ratio on <Map>, after the first resize, which leaves
    the figure larger than the widget when the window size is fixed."""
    import sys
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

    canvas = FigureCanvasTkAgg(figure, master=master)
    if sys.platform.startswith("linux") and hasattr(canvas, "_set_device_pixel_ratio"):
        canvas._set_device_pixel_ratio(canvas.get_tk_widget().winfo_fpixels("1i") / 96)
    return canvas


def menu_widget(parent):
    return tk.Menu(parent, tearoff=False, background=PANEL, foreground=FG,
                   activebackground=SELECTION, activeforeground=FG,
                   borderwidth=1, relief="solid", font="TkMenuFont")


def code_widget(parent, *, wrap="none", **kwargs):
    return tk.Text(
        parent, background=CODE_BG, foreground=CODE_FG, insertbackground=CODE_FG,
        selectbackground=CODE_SELECTION, selectforeground=CODE_FG, relief="flat",
        highlightthickness=0, font="TkFixedFont", wrap=wrap, **kwargs,
    )


def style_table(tree):
    tree.tag_configure("alternate", background="#f1f5fa")
