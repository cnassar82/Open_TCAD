"""Reports that cover a whole process-to-device project: every device, with reference data.

A project report renders the `#|` notes of the project's process deck against all of its cases
(📄 Report in the Wafer Fab). Every directive of a single-case report works, with
`device=NAME` choosing that device's case. A directive with device=a,b,… draws the devices that have
a finished case and notes the others under the figure; it fails only when none has. Added directives:

  @profile FILE X0 Y0 X1 Y1 [start=silicon|top] [ref=REF#id,...] [abs=1] [device=a,b]
      A doping cut, optionally from the silicon surface (or the top of the stack, e.g. a silicide)
      at X0, for one or more devices, with reference series overlaid (depth in µm). ymin= / ymax=
      limit the concentration axis (cm⁻³), e.g. ymin=1e14.
  @curve PREFIX [device=a,b] [ref=REF#id,...] [scale=log|linear] [abs=none|y|xy] [width=µm] [role=] [vbs=]
      The curves of an electrical test (ID–VGS, ID–VDS, BVDSS, C–V, Gummel, IC–VCE). width multiplies the
      simulated current per µm (Genius Z.Width = 1 µm) to compare with a measured device;
      role=linear or role=high keeps only the low- or high-VDS transfer curves; vbs=0 (or vbs=0,1)
      only the curves at those |VBS| (a curve without a body bias counts as 0). ymin= / ymax= limit
      the value axis. A drain current is drawn as |ID| on both scales, simulated and reference curves
      alike (their signs differ between sources); abs=none keeps every sign.
  @trend PREFIX.KEY [device=a,b,c] [x=META] [vbs=0,1,…] [ref=REF#id,…] [scale=…]
      One result value per device against a devices.json metadata value (for example VT against
      "gate_length_um"). vbs= draws one series per |VBS| from a transfer result's linear curves.
  @check LABEL ARTIFACT RECIPE [device=] [nominal=] [ref=REF#id] [unit=] [factor=] [tol=0.1,0.25]
      A scorecard row: a measurement recipe (measurements.py) on a case artifact against a
      nominal value or a scalar reference. Consecutive rows form one table.
  @pdfpage PDF PAGE [crop=x0,y0,x1,y1] [title=]
      A page (or a fraction of it) of a source document in process_flows/, with its citation.
  @layout [device=a,b]
      The GDS cells of the devices with their cut lines.
  @models
      The model cards in the deck and the project's Genius device models.

REF is a reference file relative to the deck folder (reference/<flow>.json), with items
{"id", "kind", "provenance", "label", "source": {"pdf", "page", "figure"}, "series" or "value"}.
Provenance sets the style: measured (filled markers), *_simulation (open markers, dashed),
target (a horizontal line), hand_calc (crosses).
"""

from __future__ import annotations

from html import escape
from io import BytesIO
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile

from deck_report import CHECK_END, ReportRenderer, image_tag, render_report
from tcad_paths import ROOT

PROVENANCE = {
    "measured": dict(label="Measured", marker="o", fill=True, line="none"),
    "rit_simulation": dict(label="RIT simulation", marker="s", fill=False, line="--"),
    "ucb_simulation": dict(label="UCB simulation", marker="^", fill=False, line="--"),
    "simulation": dict(label="Reference simulation", marker="s", fill=False, line="--"),
    "target": dict(label="Target", marker="_", fill=True, line=":"),
    "hand_calc": dict(label="Hand calculation", marker="x", fill=True, line="none"),
}
SIM_COLORS = ("#2356a8", "#c2185b", "#2e7d32", "#8e44ad", "#e67e22", "#16a085")
REF_COLORS = ("#222222", "#7f4f24", "#5c677d", "#9d0208")
PDF_ROOT = ROOT / "process_flows"


def provenance_style(provenance):
    try:
        return PROVENANCE[provenance]
    except KeyError:
        raise ValueError(f"Unknown reference provenance {provenance!r} "
                         f"(use {', '.join(PROVENANCE)}).") from None


class ProjectReportRenderer(ReportRenderer):
    OPTIONS = ReportRenderer.OPTIONS | {"ref", "start", "abs", "width", "x", "y", "nominal", "factor",
                                        "tol", "crop", "xlabel", "ylabel", "role", "vbs"}

    def __init__(self, cases, deck_dir, *, layout=None, project=None, allow_empty=False):
        """cases: {device or "": (case folder, factor values)}, the first being the default."""
        if not cases and not allow_empty:
            raise ValueError("The project has no finished cases to report.")
        self.cases = {name: (Path(folder).resolve(), values) for name, (folder, values) in cases.items()}
        if self.cases:
            first, (folder, values) = next(iter(self.cases.items()))
            super().__init__(folder, deck_dir, values)
            self.default = first
        else:
            super().__init__(None, deck_dir, {})
            self.default = None
        self.layout_file = Path(layout) if layout else None
        self.project = project or {}
        self.references = {}
        self.missing = []

    def handlers(self):
        return {**super().handlers(), "curve": self.curve, "trend": self.trend, "check": self.check,
                "pdfpage": self.pdf_page, "layout": self.layout, "models": self.models}

    def needs_case(self, name):
        return name not in {"image", "pdfpage", "layout", "models"}

    def select_device(self, device):
        if not self.cases:   # a preview (no run data): the directive draws its placeholder
            return
        if device not in self.cases:
            raise ValueError(f"No finished case for device {device!r} (have {', '.join(self.cases)}).")
        self.case_dir, self.factors = self.cases[device]

    def directive(self, block):
        self.missing = []
        try:
            html = super().directive(block)
        finally:   # each directive starts from the default device
            if self.default is not None:
                self.case_dir, self.factors = self.cases[self.default]
        if self.missing:   # a several-device directive drew the devices that finished
            detail = (f"Not drawn: {', '.join(self.missing)} (no finished case; "
                      f"have {', '.join(self.cases)}).")
            self.warnings.append(f"Line {block.line}: {detail}")
            html += self.placeholder(f"Deck line {block.line}", block.content, detail)
        return html

    # ------------------------------------------------------------ helpers

    def devices(self, opts):
        """The devices a directive draws: those of device=a,b,… that have a finished case. The others
        are noted under the figure (directive); with none finished the directive fails."""
        names = [name for name in (opts.get("device") or self.default).split(",") if name]
        present = [name for name in names if name in self.cases]
        if not present:
            missing = ", ".join(repr(name) for name in names)
            raise ValueError(f"No finished case for device {missing} (have {', '.join(self.cases)}).")
        self.missing = [name for name in names if name not in self.cases]
        return present

    def reference_items(self, spec):
        """[(item, sources)] for REF#id[,id...] (several REF# groups separated by ';')."""
        items = []
        for group in spec.split(";"):
            filename, _, ids = group.partition("#")
            path = self.file(filename, authored=True)
            if path not in self.references:
                self.references[path] = json.loads(path.read_text(encoding="utf-8"))
            data = self.references[path]
            by_id = {item["id"]: item for item in data.get("items", [])}
            for key in filter(None, ids.split(",")):
                if key not in by_id:
                    raise ValueError(f"{path.name} has no reference item {key!r}.")
                items.append((by_id[key], data.get("sources", {})))
        return items

    @staticmethod
    def citation(item, sources):
        source = item.get("source") or {}
        document = sources.get(source.get("pdf"), {}).get("citation") or source.get("pdf", "")
        parts = [document, f"p. {source['page']}" if source.get("page") else "", source.get("figure", "")]
        return ", ".join(part for part in parts if part)

    def plot_reference(self, ax, item, color, *, absolute=""):
        style = provenance_style(item.get("provenance", ""))
        label = f"{style['label']}: {item.get('label', item['id'])}"
        if item.get("kind") == "scalar" or "value" in item:
            ax.axhline(item["value"], color=color, ls=style["line"] if style["line"] != "none" else ":",
                       lw=1.2, label=label)
            return
        x = [point[0] for point in item["series"]]
        y = [point[1] for point in item["series"]]
        if "x" in absolute:
            x = [abs(value) for value in x]
        if "y" in absolute:
            y = [abs(value) for value in y]
        ax.plot(x, y, marker=style["marker"], ms=3.6, ls=style["line"], lw=1.0, color=color, label=label,
                markerfacecolor=color if style["fill"] else "none")

    def sources_note(self, references):
        rows = []
        for item, sources in references:
            style = provenance_style(item.get("provenance", ""))
            rows.append(f"<li><strong>{escape(style['label'])}</strong> · {escape(item.get('label', item['id']))}"
                        f" — {escape(self.citation(item, sources))}</li>")
        return f'<ul class="sources">{"".join(rows)}</ul>' if rows else ""

    def file(self, name, *, authored=False):
        """A case file by its relative path, or by a unique file name anywhere in the case (electrical
        tests write into electrical/<prefix>/case-001/)."""
        try:
            return super().file(name, authored=authored)
        except FileNotFoundError:
            if authored or self.case_dir is None or len(Path(name).parts) != 1:
                raise
            matches = sorted(path for path in self.case_dir.rglob(Path(name).name) if path.is_file())
            if len(matches) == 1:
                return matches[0]
            raise FileNotFoundError(f"{name}: {'not in' if not matches else 'several matches in'} "
                                    f"{self.case_dir.name}.") from None

    find_artifact = file

    def measurement(self, prefix):
        path = self.find_artifact(f"{prefix}.measurement.json")
        return path, json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def new_axes(width=8, height=4):
        from matplotlib.figure import Figure

        figure = Figure(figsize=(width, height), layout="constrained")
        return figure, figure.subplots()

    @staticmethod
    def finish(ax, scale, opts=None):
        from deck_report import value_limits

        ax.grid(alpha=.27, which="both")
        if scale == "log":
            ax.set_yscale("log")
        value_limits(ax, opts or {})
        handles, _ = ax.get_legend_handles_labels()
        if handles:
            ax.legend(fontsize=7.5)

    # ------------------------------------------------------------ directives

    def profile_figure(self, args, opts):
        if "ref" not in opts and "start" not in opts and "," not in opts.get("device", ""):
            return super().profile_figure(args, opts)
        if len(args) != 5:
            raise ValueError("Use @profile FILE X0 Y0 X1 Y1.")
        import numpy as np
        from suprem_viewer import material_thickness_rows, sample_line_profile

        coords = self.coordinates(args[1:])
        field = "NetDoping" if opts.get("field", "NetDoping").casefold().replace(" ", "") == "netdoping" \
            else opts["field"]
        samples = int(opts.get("samples", "400"))
        absolute = opts.get("abs", "1") not in {"0", "no", "false"}
        figure, ax = self.new_axes(8, 4)
        for index, device in enumerate(self.devices(opts)):
            self.select_device(device)
            structure = self.structure(args[0])
            x0, y0, x1, y1 = coords
            if opts.get("start") in {"silicon", "top"}:
                # depth from the silicon surface, or from the top of the stack (e.g. a silicide), at X0
                tops = [row["top_y_um"] for row in material_thickness_rows(structure, [x0])
                        if opts["start"] == "top" or row["material_id"] == 3]
                if not tops:
                    raise ValueError(f"No silicon at x = {x0:g} µm in {device or 'the case'}.")
                y1, y0 = y1 - y0 + min(tops), min(tops)
            dist, values, _, _, label = sample_line_profile(structure, field, False, x0, y0, x1, y1, samples)
            values = np.abs(values) if absolute else values
            ax.plot(dist, values, color=SIM_COLORS[index % len(SIM_COLORS)], lw=1.8,
                    label=f"This work{f' · {device}' if device else ''}")
        references = self.reference_items(opts["ref"]) if "ref" in opts else []
        for index, (item, _) in enumerate(references):
            self.plot_reference(ax, item, REF_COLORS[index % len(REF_COLORS)])
        if opts.get("csv"):
            path, cx, cy, clabel = self.load_csv_profile(opts["csv"])
            cy = np.abs(cy) if absolute else cy
            ax.plot(cx, cy, color="#b43a62", lw=1.2, ls="--", marker="o", markersize=3.5,
                    label=f"{path.stem} ({clabel})" if clabel != path.stem else path.stem)
        ax.set_xlabel(opts.get("xlabel", {"silicon": "Depth below the silicon surface (µm)",
                                          "top": "Depth below the top surface (µm)"}.get(opts.get("start"),
                                                                                       "Distance along cut (µm)")))
        ax.set_ylabel(opts.get("ylabel", f"|{field}| (cm⁻³)" if absolute else f"{field} (cm⁻³)"))
        self.finish(ax, opts.get("scale", "log"), opts)
        title = opts.get("title", f"{field} at x = {coords[0]:g} µm")
        return self.figure(figure, title) + self.sources_note(references)

    @staticmethod
    def magnitude(label):
        """|I(drain)| [A] for I(drain) [A]"""
        name, space, unit = label.partition(" [")
        return f"|{name}|{space}{unit}"

    def curve(self, args, opts):
        if len(args) != 1:
            raise ValueError("Use @curve PREFIX (the output prefix of an electrical test).")
        from curves import read_table
        from electrical import table_column

        scale = opts.get("scale", "log")
        width = float(opts.get("width", "1"))
        try:   # vbs=0,1: the curves at those |VBS| (a curve without a body bias is at 0)
            biases = [abs(float(v)) for v in opts["vbs"].split(",")] if "vbs" in opts else None
        except ValueError:
            raise ValueError("vbs= takes |VBS| values, e.g. vbs=0 or vbs=0,1,2.") from None
        figure, ax = self.new_axes(8, 4.2)
        xlabel = ylabel = absolute = ""
        for index, device in enumerate(self.devices(opts)):
            self.select_device(device)
            path, meta = self.measurement(args[0])
            transistor = bool(meta.get("drain")) and meta["y"].startswith(f"I({meta['drain']})")
            absolute = opts.get("abs", "y" if scale == "log" or transistor else "none")
            color = SIM_COLORS[index % len(SIM_COLORS)]
            styles = ("-", "--", "-.", ":", (0, (8, 2, 1, 2, 1, 2)), (0, (12, 3)))
            chosen = [curve for curve in meta.get("curves", [])
                      if ("role" not in opts or curve.get("role", "linear") == opts["role"])
                      and (biases is None or any(abs(abs(float(curve.get("vbs", 0.0))) - bias) < 1e-6
                                                 for bias in biases))]
            for number, curve in enumerate(chosen):
                table = path.parent / curve["file"]
                if not table.is_file():
                    continue
                columns, data = read_table(table)
                x = list(table_column(columns, data, meta["x"]))
                y_name = curve.get("y", meta["y"])   # a Gummel plot draws IC and IB from one table
                y = list(table_column(columns, data, y_name))
                if y_name.startswith("I("):
                    y = [value * width for value in y]
                if "x" in absolute:
                    x = [abs(value) for value in x]
                if "y" in absolute:
                    y = [abs(value) for value in y]
                ax.plot(x, y, color=color, ls=styles[number % len(styles)], lw=1.6,
                        label=f"This work{f' · {device}' if device else ''} · {curve['name']}")
            xlabel, ylabel = meta["x"], meta["y"]
        references = self.reference_items(opts["ref"]) if "ref" in opts else []
        for index, (item, _) in enumerate(references):
            self.plot_reference(ax, item, REF_COLORS[index % len(REF_COLORS)], absolute=absolute)
        ax.set_xlabel(opts.get("xlabel", self.magnitude(xlabel) if "x" in absolute else xlabel))
        suffix = f" × W = {width:g} µm" if width != 1 and ylabel.startswith("I(") else ""
        ax.set_ylabel(opts.get("ylabel", (self.magnitude(ylabel) if "y" in absolute else ylabel) + suffix))
        self.finish(ax, scale, opts)
        return self.figure(figure, opts.get("title", f"{args[0]}")) + self.sources_note(references)

    def device_metadata(self, device, key):
        if not self.layout_file:
            raise ValueError("@trend needs the project's devices file.")
        entry = json.loads(self.layout_file.read_text(encoding="utf-8"))["devices"][device]
        if key not in entry:
            raise ValueError(f"devices.json entry {device!r} has no {key!r}.")
        return float(entry[key])

    def trend(self, args, opts):
        if len(args) != 1 or "." not in args[0]:
            raise ValueError("Use @trend PREFIX.KEY device=a,b,c x=METADATA.")
        prefix, key = args[0].split(".", 1)
        x_key = opts.get("x", "gate_length_um")
        try:   # vbs=0,1,2: one series per |VBS|, from the linear curves of a transfer result
            biases = [float(v) for v in opts["vbs"].split(",")] if "vbs" in opts else [None]
        except ValueError:
            raise ValueError("@trend vbs= takes |VBS| values in volts, e.g. vbs=0,1,2,3.") from None

        def value_at(result, bias):
            if bias is None:
                return result.get(key)
            curves = result.get("per_curve") or [dict(result, role="linear")]   # one curve: a flat result
            for curve in curves:
                if curve.get("role") == "linear" and abs(abs(curve.get("Vbs_V", 0.0)) - bias) < 1e-6:
                    return curve.get(key)
            return None

        series = {bias: [] for bias in biases}
        for device in self.devices(opts):
            self.select_device(device)
            _, meta = self.measurement(prefix)
            for bias in biases:
                value = value_at(meta.get("result") or {}, bias)
                if isinstance(value, (int, float)) and math.isfinite(value):
                    series[bias].append((self.device_metadata(device, x_key), value, device))
        if not any(series.values()):
            raise ValueError(f"No device has {key} in its {prefix} result.")
        figure, ax = self.new_axes(7, 3.8)
        for index, (bias, points) in enumerate(series.items()):
            points.sort()
            label = "This work" if bias is None else f"This work, |VBS| = {bias:g} V"
            ax.plot([p[0] for p in points], [p[1] for p in points], "-o", color=SIM_COLORS[index % len(SIM_COLORS)],
                    lw=1.7, ms=4.5, label=label)
        references = self.reference_items(opts["ref"]) if "ref" in opts else []
        for index, (item, _) in enumerate(references):
            self.plot_reference(ax, item, REF_COLORS[index % len(REF_COLORS)])
        ax.set_xlabel(opts.get("xlabel", x_key))
        ax.set_ylabel(opts.get("ylabel", key))
        self.finish(ax, opts.get("scale", "linear"))
        return self.figure(figure, opts.get("title", f"{key} across devices")) + self.sources_note(references)

    def check(self, args, opts):
        from extracted import check_row
        from measurements import cell

        if len(args) != 3:
            raise ValueError("Use @check LABEL ARTIFACT RECIPE_JSON with nominal= or ref=.")
        label, artifact, recipe = args

        def reference(options):
            if "nominal" in options:
                return float(options["nominal"]), "Nominal (deck notes)"
            if "ref" in options:
                (item, sources), = self.reference_items(options["ref"])
                return (float(item["value"]),
                        f"{provenance_style(item.get('provenance', ''))['label']}: {self.citation(item, sources)}")
            return None, ""

        result = check_row(label, artifact, recipe, opts, self.find_artifact, reference)
        simulated, reference_value, source = result.value, result.reference, result.source
        deviation, assessment = result.deviation, result.assessment
        unit = opts.get("unit", "")
        device = opts.get("device", self.default)

        def show(value):
            if value is None:
                return "—"
            return f"{value:.4g} {unit}".strip() if isinstance(value, float) else f"{cell(value)} {unit}".strip()

        head = "".join(f"<th>{name}</th>" for name in
                       ("Quantity", "Device", "This work", "Reference", "Deviation", "Assessment", "Source"))
        row = "".join(f"<td>{escape(str(value))}</td>" for value in
                      (label, device or "—", show(simulated), show(reference_value), deviation or "—",
                       assessment or "—", source or "—"))
        return (f'<table class="checks"><thead><tr>{head}</tr></thead><tbody>'
                f'<tr class="{escape(assessment)}">{row}</tr>{CHECK_END}')

    def pdf_page(self, args, opts):
        if len(args) != 2:
            raise ValueError("Use @pdfpage process_flows/…/file.pdf PAGE [crop=x0,y0,x1,y1].")
        path = (ROOT / args[0]).resolve()
        if path.suffix.lower() != ".pdf" or not path.is_relative_to(PDF_ROOT.resolve()):
            raise ValueError("Use a PDF under process_flows/.")
        if not path.is_file():
            raise ValueError(f"PDF not found: {args[0]} (moved or renamed? Update the @pdfpage path).")
        page = int(args[1])
        tool = shutil.which("pdftoppm")
        if not tool:
            raise ValueError("Rendering PDF pages needs pdftoppm (poppler-utils).")
        from PIL import Image

        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([tool, "-f", str(page), "-l", str(page), "-r", "110", "-png", "-singlefile",
                            str(path), str(Path(folder) / "page")], check=True, capture_output=True, timeout=120)
            with Image.open(Path(folder) / "page.png") as image:
                if "crop" in opts:
                    x0, y0, x1, y1 = (float(v) for v in opts["crop"].split(","))
                    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
                        raise ValueError("Use crop=x0,y0,x1,y1 as page fractions from the top left.")
                    w, h = image.size
                    image = image.crop((round(x0 * w), round(y0 * h), round(x1 * w), round(y1 * h)))
                buffer = BytesIO()
                image.convert("RGB").save(buffer, format="PNG", optimize=True)
        caption = opts.get("title", f"{path.name}, p. {page}")
        return image_tag(buffer.getvalue(), "image/png", f"{caption} (source document: {path.name}, p. {page})")

    def layout(self, args, opts):
        if not self.layout_file:
            raise ValueError("@layout needs the project's devices file.")
        import gdstk
        from matplotlib.patches import Polygon

        data = json.loads(self.layout_file.read_text(encoding="utf-8"))
        names = [name for name in (opts.get("device") or ",".join(self.cases)).split(",") if name]
        layer_names = {tuple(map(int, value.split("/"))): name for name, value in data.get("layers", {}).items()}
        from matplotlib.figure import Figure

        figure = Figure(figsize=(8, 2.6 * len(names)), layout="constrained")
        axes = figure.subplots(len(names), 1, squeeze=False)[:, 0]
        palette = {}
        colors = ("#9ecae1", "#fdae6b", "#a1d99b", "#bcbddc", "#fc9272", "#d9d9d9", "#fdd0a2", "#c7e9c0",
                  "#dadaeb", "#fee391")
        for ax, name in zip(axes, names):
            entry = data["devices"][name]
            gds = self.layout_file.parent / (entry.get("gds") or data["gds"])
            library = gdstk.read_gds(str(gds), unit=1e-6)
            cell = {c.name: c for c in library.cells}[entry["cell"]]
            for polygon in cell.get_polygons():
                key = (polygon.layer, polygon.datatype)
                color = palette.setdefault(key, colors[len(palette) % len(colors)])
                ax.add_patch(Polygon(polygon.points, closed=True, facecolor=color, edgecolor="#444", lw=.5,
                                     alpha=.55, label=layer_names.get(key, f"{key[0]}/{key[1]}")))
            if "cut" in entry:
                (x0, y0), (x1, y1) = entry["cut"]
                ax.plot([x0, x1], [y0, y1], color="#c2185b", lw=2, label="cut line")
            elif "point" in entry:
                px, py = entry["point"]
                ax.plot([px], [py], marker="o", color="#087e72", markersize=6, label="1D point")
            elif "window" in entry:
                (x0, y0), (x1, y1) = entry["window"]
                ax.plot([x0, x1, x1, x0, x0], [y0, y0, y1, y1, y0], color="#c2185b", lw=2, ls="--", label="3D window")
            elif isinstance(entry.get("join"), dict):
                base = data["devices"].get(entry["join"].get("base") or "")
                if base and "cut" in base:
                    (x0, y0), (x1, y1) = base["cut"]
                    ax.plot([x0, x1], [y0, y1], color="#c2185b", lw=2, label="base cut")
                for cut_name in entry["join"].get("cuts") or []:
                    wc = data["devices"].get(cut_name)
                    if wc and "cut" in wc:
                        (x0, y0), (x1, y1) = wc["cut"]
                        ax.plot([x0, x1], [y0, y1], color="#f59e0b", lw=1.8, label="width cut")
            for text in cell.get_labels():
                ax.annotate(text.text, text.origin, fontsize=7, ha="center")
            ax.autoscale()
            ax.set_aspect("equal")
            ax.set_title(f"{name}: cell {entry['cell']}" + (f" · {entry['description']}"
                                                            if entry.get("description") else ""), fontsize=9)
            ax.set_xlabel("x (µm)")
            handles, labels = ax.get_legend_handles_labels()
            unique = dict(zip(labels, handles))
            ax.legend(unique.values(), unique.keys(), fontsize=6.5, loc="center left", bbox_to_anchor=(1, .5))
        return self.figure(figure, opts.get("title", "Layout cells and cut lines (one deck, many devices)"))

    def models(self, args, opts):
        """The model cards of the process deck and the project's Genius device models."""
        deck = self.project.get("process", "")
        commands = ("method", "boron", "phosphorus", "arsenic", "antimony", "interstitial", "vacancy",
                    "oxide", "source", "material", "trap")
        rows = []
        for line in deck.splitlines():
            text = line.split("#", 1)[0].strip()
            if text and text.split()[0].lower() in commands:
                rows.append(f"<tr><td><code>{escape(text)}</code></td></tr>")
        html = ""
        if rows:
            html += ("<table><caption>Process model cards in this deck (the calibrated defaults of "
                     "suprem4/data/modelrc apply to everything else)</caption><tbody>" + "".join(rows) +
                     "</tbody></table>")
        electrical = self.project.get("electrical")
        if electrical is not None:   # per-device Genius files: their physics and CONTACT cards
            files = {}
            for device, entry in electrical.items():
                files.setdefault(entry["file"], [entry["text"], []])[1].append(device)
            file_rows = "".join(
                f"<tr><td><code>{escape(Path(file).name)}</code><br>{escape(', '.join(devices))}</td><td><code>"
                + "<br>".join(escape(line.strip()) for line in text.splitlines()
                              if line.split("#", 1)[0].strip().split(" ", 1)[0].lower() in ("physics", "contact"))
                + "</code></td></tr>" for file, (text, devices) in sorted(files.items()))
            return html + ("<table><caption>Genius device files (genius/*.inp): device models and contacts"
                           "</caption><tbody>" + (file_rows or "<tr><td>No device has a Genius file</td></tr>")
                           + "</tbody></table>")
        models = self.project.get("device_models")
        device_rows = "".join(f"<tr><td>{escape(key)}</td><td>{escape(str(value))}</td></tr>"
                              for key, value in (models or {}).items())
        html += ("<table><caption>Genius device models (devices.json \"genius\" entries may override "
                 "them per device)</caption><tbody>" + (device_rows or
                                                        "<tr><td>Plain export (no device models)</td></tr>") +
                 "</tbody></table>")
        return html


def project_cases(batch, folder):
    """{device: (case folder, values)} for the finished cases of a study batch; the first finished case
    of each device (a factor-free project has exactly one per device)."""
    cases = {}
    for case in batch["cases"]:
        if case.get("status") != "Completed":
            continue
        device = case["values"].get("device", "")
        cases.setdefault(device, (Path(folder) / case["name"], case["values"]))
    return cases


def write_project_report(path, project, batch, folder, *, title, metadata=(), cases=None):
    from deck_report import write_report

    deck_dir = Path(project.get("source_dir") or Path(project.get("layout") or ".").parent.parent)
    renderer = ProjectReportRenderer(cases or project_cases(batch, folder), deck_dir,
                                     layout=project.get("layout"), project=project)
    # The report notes come from the deck file as it is now (notes can be refined after the run);
    # without one, from the deck the project ran.
    deck_file = deck_dir / project["process_file"] if project.get("process_file") else None
    notes = deck_file.read_text(encoding="utf-8") if deck_file and deck_file.is_file() else project["process"]
    return write_report(path, notes, title=title, metadata=metadata, renderer=renderer)


__all__ = ["ProjectReportRenderer", "project_cases", "render_report", "write_project_report"]
