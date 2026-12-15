"""Workbench wizard: extrude a 2D Genius device (.tif) into a 3D PRISM6 mesh (.tif3d) & deck."""
from __future__ import annotations

from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from extrude_3d import CutSpec, extrude_tif2d_to_tif3d, graded_z_planes, parse_tif2d
from ui_theme import fit_window, px


def suggest_crop_window(tif2d_path: Path) -> tuple[float, float, float]:
    """Return a sensible (x_min, x_max, y_max) crop window around the active gate/channel."""
    m2 = parse_tif2d(tif2d_path)
    xs = [x for x, _ in m2.nodes.values()]
    ys = [y for _, y in m2.nodes.values()]
    xmin_all, xmax_all = min(xs), max(xs)
    ymin_all, ymax_all = min(ys), max(ys)

    poly_regs = {rid for rid, (mat, _) in m2.regions.items() if "poly" in mat.lower()}
    if poly_regs:
        pxs = [
            m2.nodes[n][0]
            for rid, a, b, c in m2.tris
            if rid in poly_regs
            for n in (a, b, c)
        ]
        if pxs:
            pad = 0.55
            xlo = max(xmin_all, min(pxs) - pad)
            xhi = min(xmax_all, max(pxs) + pad)
            yhi = min(ymax_all, max(ymin_all + 1.20, 1.20))
            return round(xlo, 3), round(xhi, 3), round(yhi, 3)

    return round(xmin_all, 3), round(xmax_all, 3), round(min(ymax_all, ymin_all + 1.50), 3)


def build_3d_genius_deck(
    tif3d_name: str,
    info: dict,
    *,
    linear_solver: str = "BCGS",
    vandort: bool = True,
    sweep: str = "ID-VGS (VDS=0.05 V)",
    vds: float = 0.05,
    vgs_stop: float = 1.2,
    vgs_step: float = 0.1,
    export_vtu: bool = True,
) -> str:
    """Generate a ready-to-run 3D Genius deck for an extruded PRISM6 TIF3D mesh."""
    lines = []
    if vandort:
        lines.append("# @env GENIUS_VANDORT=1")
    lines.append("GLOBAL TExternal=300 DopingScale=1e18")
    lines.append("")
    lines.append(f'IMPORT TIF3DFile="{tif3d_name}"')
    lines.append("")

    contacts = info.get("contacts", [])
    for cname in contacts:
        lines.append(f"BOUNDARY Type=OhmicContact ID={cname} Res=0 Cap=0 Ind=0")

    # Add insulator interfaces between semiconductor regions (Silicon/PolySi) and SiO2
    regions = info.get("regions", [])
    semicon_names = [nm for _, mat, nm in regions if mat in ("Silicon", "PolySi")]
    si_names = [nm for _, mat, nm in regions if mat == "Silicon"]
    ox_names = [nm for _, mat, nm in regions if mat == "SiO2"]
    for sname in semicon_names:
        for oname in ox_names:
            pair = sorted([sname, oname])
            lines.append(f"BOUNDARY Type=InsulatorInterface ID={pair[0]}_to_{pair[1]} QF=1e+10")

    lines.append("")
    for sname in si_names:
        lines.append(f"PMI Region={sname} Type=Mobility Model=IALM")
    for sname in semicon_names:
        lines.append(f"MODEL Region={sname} Fermi=false")

    lines.append("")
    lines.append(f"METHOD Type=DDML1 NS=Basic LS={linear_solver} MaxIteration=80 Damping=Potential")
    lines.append("SOLVE Type=Equilibrium")

    has_mos_contacts = all(c in contacts for c in ("drain", "gate", "source"))
    if sweep.startswith("ID-VGS") and has_mos_contacts:
        lines.append(
            f"SOLVE Type=DCSWEEP VScan=drain VStart=0 VStep={vds:g} VStop={vds:g} out.prefix=prebias_3d"
        )
        lines.append(
            f"SOLVE Type=DCSWEEP VScan=gate VStart=0 VStep={vgs_step:g} VStop={vgs_stop:g} out.prefix=idvg_3d"
        )

    if export_vtu:
        vtu_name = Path(tif3d_name).with_suffix(".vtu").name
        lines.append(f"EXPORT VTKFile={vtu_name}")

    lines.append("END")
    return "\n".join(lines) + "\n"


class _AddCutDialog:
    """Modal sub-dialog to configure one additional 2D cut for multi-cut 3D synthesis."""

    def __init__(self, parent, initial_dir: str):
        self.result: CutSpec | None = None
        self.win = tk.Toplevel(parent)
        self.win.title("Add 2D Cut to 2.5D Structure")
        self.win.transient(parent)
        self.win.grab_set()
        fit_window(self.win, 500, 340)

        body = ttk.Frame(self.win, padding=px(14))
        body.pack(fill="both", expand=True)

        self.tif_var = tk.StringVar(value="")
        self.orient_var = tk.StringVar(value="Z-Y (width cut)")
        self.blend_var = tk.StringVar(value="max")
        self.mat_var = tk.BooleanVar(value=True)
        self.align_var = tk.BooleanVar(value=True)
        self.shift_var = tk.StringVar(value="0.0")
        self.xlo_var = tk.StringVar(value="")
        self.xhi_var = tk.StringVar(value="")
        self.zlo_var = tk.StringVar(value="")
        self.zhi_var = tk.StringVar(value="")
        self._initial_dir = initial_dir

        f0 = ttk.Frame(body)
        f0.pack(fill="x", pady=px(3))
        ttk.Label(f0, text="2D cut .tif").pack(side="left")
        ttk.Entry(f0, textvariable=self.tif_var).pack(side="left", fill="x", expand=True, padx=px(6, 6))
        ttk.Button(f0, text="Browse…", command=self._browse).pack(side="left")

        f1 = ttk.Frame(body)
        f1.pack(fill="x", pady=px(4))
        ttk.Label(f1, text="Orientation").pack(side="left")
        ttk.Combobox(
            f1,
            textvariable=self.orient_var,
            values=("Z-Y (width cut)", "X-Y (Z-band slice)"),
            state="readonly",
            width=18,
        ).pack(side="left", padx=px(4, 12))
        ttk.Label(f1, text="Doping blend").pack(side="left")
        ttk.Combobox(
            f1,
            textvariable=self.blend_var,
            values=("max", "add", "replace"),
            state="readonly",
            width=9,
        ).pack(side="left", padx=px(4, 0))

        f2 = ttk.Frame(body)
        f2.pack(fill="x", pady=px(4))
        ttk.Checkbutton(f2, text="Carve Oxide (LOCOS / STI)", variable=self.mat_var).pack(side="left", padx=px(0, 12))
        ttk.Checkbutton(f2, text="Auto-align Si top Y", variable=self.align_var).pack(side="left")

        f3 = ttk.Frame(body)
        f3.pack(fill="x", pady=px(4))
        ttk.Label(f3, text="Origin shift (µm)").pack(side="left")
        ttk.Entry(f3, textvariable=self.shift_var, width=8).pack(side="left", padx=px(4, 8))
        ttk.Label(f3, text="(coord_3d = u_cut - shift)", style="Muted.TLabel").pack(side="left")

        f4 = ttk.Frame(body)
        f4.pack(fill="x", pady=px(4))
        ttk.Label(f4, text="Optional X range").pack(side="left")
        ttk.Entry(f4, textvariable=self.xlo_var, width=7).pack(side="left", padx=px(4, 2))
        ttk.Label(f4, text="..").pack(side="left")
        ttk.Entry(f4, textvariable=self.xhi_var, width=7).pack(side="left", padx=px(2, 12))
        ttk.Label(f4, text="Z range").pack(side="left")
        ttk.Entry(f4, textvariable=self.zlo_var, width=7).pack(side="left", padx=px(4, 2))
        ttk.Label(f4, text="..").pack(side="left")
        ttk.Entry(f4, textvariable=self.zhi_var, width=7).pack(side="left", padx=px(2, 0))

        btns = ttk.Frame(body)
        btns.pack(fill="x", side="bottom", pady=px(10, 0))
        ttk.Button(btns, text="Cancel", command=self.win.destroy).pack(side="right")
        ttk.Button(btns, text="Add Cut", style="Primary.TButton", command=self._ok).pack(side="right", padx=px(0, 8))

        self.win.wait_window()

    def _browse(self):
        chosen = filedialog.askopenfilename(
            parent=self.win,
            title="Select additional 2D cut (.tif)",
            initialdir=self._initial_dir,
            filetypes=[("Genius 2D TIF", "*.tif"), ("All files", "*")],
        )
        if chosen:
            self.tif_var.set(chosen)

    def _ok(self):
        p = Path(self.tif_var.get().strip())
        if not p.is_file():
            messagebox.showerror("Missing File", "Select an existing 2D .tif file.", parent=self.win)
            return
        try:
            shift = float(self.shift_var.get() or "0")
            xr = (
                (float(self.xlo_var.get()), float(self.xhi_var.get()))
                if self.xlo_var.get().strip() and self.xhi_var.get().strip()
                else None
            )
            zr = (
                (float(self.zlo_var.get()), float(self.zhi_var.get()))
                if self.zlo_var.get().strip() and self.zhi_var.get().strip()
                else None
            )
        except ValueError:
            messagebox.showerror("Invalid Number", "Shift and X/Z ranges must be numbers.", parent=self.win)
            return

        orient = "Z-Y" if self.orient_var.get().startswith("Z") else "X-Y"
        self.result = CutSpec(
            tif_path=p,
            orientation=orient,
            blend=self.blend_var.get(),
            apply_material=self.mat_var.get(),
            x_range=xr,
            z_range=zr,
            origin_shift=shift,
            align_si_top=self.align_var.get(),
        )
        self.win.destroy()


class Extrude3DWizard:
    """Dialog for extruding a 2D Genius TIF into a 3D PRISM6 STI structure and Genius deck."""

    def __init__(self, app, initial_tif: Path | None = None):
        self.app = app
        self.extra_cuts: list[CutSpec] = []
        self.win = tk.Toplevel(app.root)
        self.win.title("Extrude 2D Device to 2.5D (PRISM6 / Multi-Cut)")
        self.win.transient(app.root)
        fit_window(self.win, 660, 740)

        body = ttk.Frame(self.win, padding=px(16))
        body.pack(fill="both", expand=True)

        ttk.Label(
            body,
            text="Extrude a 2D Genius device.tif along Z into 2.5D PRISM6 elements with optional STI/LOCOS carving or multi-cut fusion.",
            style="Muted.TLabel",
            wraplength=px(560),
        ).pack(anchor="w", pady=px(0, 10))

        # --- Variables ---
        self.tif_var = tk.StringVar(value=str(initial_tif) if initial_tif else "")
        self.out_dir_var = tk.StringVar(
            value=str(initial_tif.parent) if initial_tif else str(app.path.parent if app.path else Path.cwd())
        )
        self.name_var = tk.StringVar(value="device_2p5d")
        self.width_var = tk.StringVar(value="0.25")
        self.iso_var = tk.StringVar(value="STI trench")
        self.sti_depth_var = tk.StringVar(value="0.35")
        self.sti_width_var = tk.StringVar(value="0.20")
        self.n_active_var = tk.StringVar(value="5")
        self.n_sti_var = tk.StringVar(value="3")
        self.corner_dz_var = tk.StringVar(value="0.010")
        self.body_contact_var = tk.BooleanVar(value=True)
        self.crop_enable_var = tk.BooleanVar(value=True)
        self.xlo_var = tk.StringVar(value="")
        self.xhi_var = tk.StringVar(value="")
        self.ymax_var = tk.StringVar(value="")
        self.ls_var = tk.StringVar(value="BCGS")
        self.vandort_var = tk.BooleanVar(value=True)
        self.sweep_var = tk.StringVar(value="ID-VGS (VDS=0.05 V)")
        self.vds_var = tk.StringVar(value="0.05")
        self.vgs_stop_var = tk.StringVar(value="1.2")
        self.vgs_step_var = tk.StringVar(value="0.1")
        self.vtu_var = tk.BooleanVar(value=True)
        self.info_var = tk.StringVar(value="Select a 2D Genius .tif file to begin.")

        # --- Section 1: Input / Output ---
        io_f = ttk.LabelFrame(body, text="2D Input & Output", padding=px(10))
        io_f.pack(fill="x", pady=px(0, 8))
        io_f.columnconfigure(1, weight=1)

        ttk.Label(io_f, text="2D device.tif").grid(row=0, column=0, sticky="w", padx=px(0, 6), pady=px(2))
        ttk.Entry(io_f, textvariable=self.tif_var).grid(row=0, column=1, sticky="ew", pady=px(2))
        ttk.Button(io_f, text="Browse…", command=self._browse_tif).grid(row=0, column=2, padx=px(6, 0), pady=px(2))

        ttk.Label(io_f, text="Output folder").grid(row=1, column=0, sticky="w", padx=px(0, 6), pady=px(2))
        ttk.Entry(io_f, textvariable=self.out_dir_var).grid(row=1, column=1, sticky="ew", pady=px(2))
        ttk.Button(io_f, text="Folder…", command=self._browse_dir).grid(row=1, column=2, padx=px(6, 0), pady=px(2))

        ttk.Label(io_f, text="Output stem").grid(row=2, column=0, sticky="w", padx=px(0, 6), pady=px(2))
        ttk.Entry(io_f, textvariable=self.name_var, width=22).grid(row=2, column=1, sticky="w", pady=px(2))

        # --- Section 2: 3D Geometry & Isolation ---
        geo_f = ttk.LabelFrame(body, text="2.5D Width & Isolation Geometry (Half-Width Symmetry Z = 0)", padding=px(10))
        geo_f.pack(fill="x", pady=px(0, 8))

        r0 = ttk.Frame(geo_f)
        r0.pack(fill="x", pady=px(2))
        ttk.Label(r0, text="Active width W (µm)").pack(side="left")
        ttk.Entry(r0, textvariable=self.width_var, width=8).pack(side="left", padx=px(4, 10))
        ttk.Label(r0, text="Isolation").pack(side="left")
        iso_box = ttk.Combobox(
            r0,
            textvariable=self.iso_var,
            values=("STI trench", "LOCOS field oxide", "None (uniform)"),
            state="readonly",
            width=16,
        )
        iso_box.pack(side="left", padx=px(4, 10))
        iso_box.bind("<<ComboboxSelected>>", self._on_iso_change)
        ttk.Checkbutton(r0, text="Body contact", variable=self.body_contact_var).pack(side="left")

        r1 = ttk.Frame(geo_f)
        r1.pack(fill="x", pady=px(2))
        ttk.Label(r1, text="Field ox depth (µm)").pack(side="left")
        ttk.Entry(r1, textvariable=self.sti_depth_var, width=7).pack(side="left", padx=px(4, 12))
        ttk.Label(r1, text="Field width (µm)").pack(side="left")
        ttk.Entry(r1, textvariable=self.sti_width_var, width=7).pack(side="left", padx=px(4, 12))
        ttk.Label(r1, text="Corner dz (µm)").pack(side="left")
        ttk.Entry(r1, textvariable=self.corner_dz_var, width=7).pack(side="left", padx=px(4, 0))

        r2 = ttk.Frame(geo_f)
        r2.pack(fill="x", pady=px(2))
        ttk.Label(r2, text="Active Z slabs").pack(side="left")
        ttk.Entry(r2, textvariable=self.n_active_var, width=5).pack(side="left", padx=px(4, 12))
        ttk.Label(r2, text="STI Z slabs").pack(side="left")
        ttk.Entry(r2, textvariable=self.n_sti_var, width=5).pack(side="left", padx=px(4, 14))
        ttk.Checkbutton(r2, text="Crop 2D window", variable=self.crop_enable_var).pack(side="left")

        r3 = ttk.Frame(geo_f)
        r3.pack(fill="x", pady=px(2))
        ttk.Label(r3, text="X min").pack(side="left")
        ttk.Entry(r3, textvariable=self.xlo_var, width=7).pack(side="left", padx=px(4, 8))
        ttk.Label(r3, text="X max").pack(side="left")
        ttk.Entry(r3, textvariable=self.xhi_var, width=7).pack(side="left", padx=px(4, 8))
        ttk.Label(r3, text="Y max").pack(side="left")
        ttk.Entry(r3, textvariable=self.ymax_var, width=7).pack(side="left", padx=px(4, 10))
        ttk.Button(r3, text="Auto-crop to gate", command=self._auto_crop).pack(side="left")

        # --- Section 2b: Additional 2D Cuts (Multi-Cut 3D Synthesis) ---
        mc_f = ttk.LabelFrame(body, text="Additional 2D Cuts (Optional Multi-Cut 2.5D Synthesis)", padding=px(8))
        mc_f.pack(fill="x", pady=px(0, 8))
        cols = ("file", "orient", "blend", "mat", "shift", "range")
        self.cut_tree = ttk.Treeview(mc_f, columns=cols, show="headings", height=3)
        for col, text, w in (
            ("file", "2D Cut File", 180),
            ("orient", "Orient", 55),
            ("blend", "Blend", 60),
            ("mat", "Oxide", 50),
            ("shift", "Shift", 55),
            ("range", "Window (X / Z)", 160),
        ):
            self.cut_tree.heading(col, text=text)
            self.cut_tree.column(col, width=px(w), anchor="w")
        self.cut_tree.pack(side="left", fill="x", expand=True)
        mc_btns = ttk.Frame(mc_f)
        mc_btns.pack(side="right", fill="y", padx=px(6, 0))
        ttk.Button(mc_btns, text="+ Add Cut…", command=self._add_cut).pack(fill="x", pady=px(0, 4))
        ttk.Button(mc_btns, text="Remove", command=self._remove_cut).pack(fill="x")

        # --- Section 3: 3D Genius Simulation ---
        sim_f = ttk.LabelFrame(body, text="2.5D Genius Deck Options", padding=px(10))
        sim_f.pack(fill="x", pady=px(0, 8))

        s0 = ttk.Frame(sim_f)
        s0.pack(fill="x", pady=px(2))
        ttk.Label(s0, text="Linear solver").pack(side="left")
        ttk.Combobox(s0, textvariable=self.ls_var, values=("BCGS", "MUMPS", "GMRES"), state="readonly", width=9).pack(
            side="left", padx=px(4, 12)
        )
        ttk.Checkbutton(s0, text="van Dort QM", variable=self.vandort_var).pack(side="left", padx=px(0, 10))
        ttk.Checkbutton(s0, text="Export 2.5D VTK (.vtu)", variable=self.vtu_var).pack(side="left")

        s1 = ttk.Frame(sim_f)
        s1.pack(fill="x", pady=px(2))
        ttk.Label(s1, text="Sweep").pack(side="left")
        ttk.Combobox(
            s1,
            textvariable=self.sweep_var,
            values=("ID-VGS (VDS=0.05 V)", "Equilibrium only"),
            state="readonly",
            width=20,
        ).pack(side="left", padx=px(4, 10))
        ttk.Label(s1, text="VDS").pack(side="left")
        ttk.Entry(s1, textvariable=self.vds_var, width=6).pack(side="left", padx=px(2, 8))
        ttk.Label(s1, text="VGS stop").pack(side="left")
        ttk.Entry(s1, textvariable=self.vgs_stop_var, width=6).pack(side="left", padx=px(2, 8))
        ttk.Label(s1, text="step").pack(side="left")
        ttk.Entry(s1, textvariable=self.vgs_step_var, width=6).pack(side="left", padx=px(2, 0))

        ttk.Label(body, textvariable=self.info_var, style="Muted.TLabel", wraplength=px(560)).pack(
            anchor="w", pady=px(6, 10)
        )

        # --- Actions ---
        btns = ttk.Frame(body)
        btns.pack(fill="x", side="bottom")
        ttk.Button(btns, text="Cancel", command=self.win.destroy).pack(side="right")
        ttk.Button(
            btns, text="Create & Open 2.5D Deck", style="Primary.TButton", command=self._create_and_open
        ).pack(side="right", padx=px(0, 8))
        ttk.Button(btns, text="Preview 2.5D Structure", command=self._preview_3d).pack(side="right", padx=px(0, 8))

        if initial_tif and initial_tif.is_file():
            self._auto_crop()

    def _browse_tif(self):
        chosen = filedialog.askopenfilename(
            parent=self.win,
            title="Select 2D Genius device.tif",
            initialdir=self.out_dir_var.get() or str(Path.cwd()),
            filetypes=[("Genius 2D TIF", "*.tif"), ("All files", "*")],
        )
        if chosen:
            p = Path(chosen)
            self.tif_var.set(str(p))
            self.out_dir_var.set(str(p.parent))
            self._auto_crop()

    def _browse_dir(self):
        chosen = filedialog.askdirectory(
            parent=self.win,
            title="Choose output folder for 2.5D mesh & deck",
            initialdir=self.out_dir_var.get() or str(Path.cwd()),
        )
        if chosen:
            self.out_dir_var.set(chosen)

    def _on_iso_change(self, *_):
        mode = self.iso_var.get()
        if mode == "LOCOS field oxide":
            self.sti_depth_var.set("0.55")
            self.sti_width_var.set("0.40")
            self.corner_dz_var.set("0.025")
        elif mode == "STI trench":
            self.sti_depth_var.set("0.35")
            self.sti_width_var.set("0.20")
            self.corner_dz_var.set("0.010")

    def _auto_crop(self):
        tif_path = Path(self.tif_var.get().strip())
        if not tif_path.is_file():
            return
        try:
            xlo, xhi, ymax = suggest_crop_window(tif_path)
            self.xlo_var.set(f"{xlo:g}")
            self.xhi_var.set(f"{xhi:g}")
            self.ymax_var.set(f"{ymax:g}")
            self.info_var.set(f"Auto-cropped {tif_path.name} to X=[{xlo:g}, {xhi:g}] µm, Y≤{ymax:g} µm.")
        except Exception as exc:
            self.info_var.set(f"Could not inspect {tif_path.name}: {exc}")

    def _add_cut(self):
        dlg = _AddCutDialog(self.win, self.out_dir_var.get() or str(Path.cwd()))
        if dlg.result is not None:
            cs = dlg.result
            self.extra_cuts.append(cs)
            win_parts = []
            if cs.x_range:
                win_parts.append(f"X:[{cs.x_range[0]:g},{cs.x_range[1]:g}]")
            if cs.z_range:
                win_parts.append(f"Z:[{cs.z_range[0]:g},{cs.z_range[1]:g}]")
            self.cut_tree.insert(
                "",
                "end",
                values=(
                    cs.tif_path.name,
                    cs.orientation,
                    cs.blend,
                    "Yes" if cs.apply_material else "No",
                    f"{cs.origin_shift:g}",
                    " ".join(win_parts) or "Full",
                ),
            )

    def _remove_cut(self):
        sel = self.cut_tree.selection()
        if not sel:
            return
        idx = self.cut_tree.index(sel[0])
        self.cut_tree.delete(sel[0])
        if 0 <= idx < len(self.extra_cuts):
            self.extra_cuts.pop(idx)

    def _run_extrusion(self) -> tuple[Path, dict]:
        tif_path = Path(self.tif_var.get().strip())
        if not tif_path.is_file():
            raise ValueError("Choose an existing 2D Genius .tif file.")
        out_dir = Path(self.out_dir_var.get().strip())
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = self.name_var.get().strip() or "device_3d"
        W = float(self.width_var.get())
        if W <= 0:
            raise ValueError("Active width W must be positive.")

        use_iso = self.iso_var.get() != "None (uniform)"
        n_act = max(1, int(self.n_active_var.get()))
        n_sti = max(1, int(self.n_sti_var.get())) if use_iso else 0
        sti_w = float(self.sti_width_var.get()) if use_iso else 0.0
        sti_d = float(self.sti_depth_var.get())
        corner_dz = float(self.corner_dz_var.get())

        zs = graded_z_planes(
            half_width_um=W / 2.0,
            sti_width_um=sti_w if use_iso else 0.0,
            n_active=n_act,
            n_sti=n_sti,
            corner_dz_um=corner_dz,
        )

        x_range = None
        y_max = None
        if self.crop_enable_var.get():
            if self.xlo_var.get().strip() and self.xhi_var.get().strip():
                x_range = (float(self.xlo_var.get()), float(self.xhi_var.get()))
            if self.ymax_var.get().strip():
                y_max = float(self.ymax_var.get())

        tif3d_path = out_dir / f"{stem}.tif3d"
        info = extrude_tif2d_to_tif3d(
            tif_path,
            tif3d_path,
            z_planes=zs,
            x_range=x_range,
            y_max=y_max,
            z_sti=(W / 2.0) if use_iso else None,
            sti_depth_um=sti_d,
            body_contact_name="body" if self.body_contact_var.get() else None,
            extra_cuts=self.extra_cuts,
        )
        self.info_var.set(
            f"Extruded {tif3d_path.name}: {info['n3d_nodes']:,} nodes, {info['n3d_prisms']:,} prisms, "
            f"contacts={info['contacts']}"
        )
        return tif3d_path, info

    def _preview_3d(self):
        try:
            tif3d_path, _ = self._run_extrusion()
            viewer = Path(__file__).resolve().parents[1] / "suprem_viewer" / "suprem_viewer.py"
            self.app.launch([sys.executable, str(viewer), str(tif3d_path)])
        except Exception as exc:
            messagebox.showerror("2.5D Preview Failed", str(exc), parent=self.win)

    def _create_and_open(self):
        try:
            tif3d_path, info = self._run_extrusion()
            deck_text = build_3d_genius_deck(
                tif3d_path.name,
                info,
                linear_solver=self.ls_var.get(),
                vandort=self.vandort_var.get(),
                sweep=self.sweep_var.get(),
                vds=float(self.vds_var.get()),
                vgs_stop=float(self.vgs_stop_var.get()),
                vgs_step=float(self.vgs_step_var.get()),
                export_vtu=self.vtu_var.get(),
            )
            deck_path = tif3d_path.with_suffix(".inp")
            deck_path.write_text(deck_text, encoding="utf-8")
            self.app.load_generated_device(deck_path, tif3d_path)
            self.app.status.set(
                f"Created 2.5D deck {deck_path.name} ({info['n3d_nodes']:,} nodes, {info['n3d_prisms']:,} prisms). "
                "Click Run deck to simulate."
            )
            self.win.destroy()
        except Exception as exc:
            messagebox.showerror("2.5D Extrusion Failed", str(exc), parent=self.win)
