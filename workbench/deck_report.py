"""Render Markdown annotations and case artifacts into a portable report."""

from dataclasses import dataclass
from base64 import b64encode
from html import escape
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
import re
import shlex
from string import Template
from tempfile import NamedTemporaryFile
from urllib.parse import unquote

NOTE = "#|"
FILENAME = "workbench-report.html"
EDITOR_FILENAME = "workbench-editor-report.html"
REPORT_FILES = {FILENAME, EDITOR_FILENAME}
DOPING_FIELDS = {"NetDoping", "NetActive", "Donor", "Acceptor"}
# @step: materials drawn by net doping, and the flat colours (top of the legend first) of the others
SEMICONDUCTORS = {"si", "silicon", "poly", "polysilicon", "gaas"}
FILM_COLOURS = {"sio2": "#cfe3f3", "oxide": "#cfe3f3", "si3n4": "#c9b6dd", "nitride": "#c9b6dd",
                "oxni": "#ddd0ea", "photoresist": "#f4b6c2", "al": "#a7adb5", "ti": "#8d8f94",
                "tisi2": "#6f7480", "mo": "#7d8590", "glass": "#e9f3e2", "vacuum": "#ffffff"}
FILM_LABELS = {"sio2": "Oxide", "si3n4": "Nitride", "oxni": "Oxynitride", "photoresist": "Photoresist",
               "al": "Aluminum", "ti": "Titanium", "tisi2": "TiSi₂", "mo": "Molybdenum"}
FILM_ORDER = {"photoresist": 0, "al": 1, "mo": 2, "ti": 3, "tisi2": 4, "si3n4": 5, "oxni": 6, "sio2": 7}


@dataclass(frozen=True)
class Block:
    kind: str
    content: str
    line: int


def markdown_lines(text):
    return "\n".join(f"{NOTE} {line}" if line else NOTE for line in text.splitlines())


def annotated_blocks(deck):
    blocks = []
    contents = []
    start = 0
    fence = None

    def flush():
        if contents and any(line.strip() for line in contents):
            blocks.append(Block("markdown", "\n".join(contents), start))
        contents.clear()

    for i, line in enumerate(deck.splitlines(), 1):
        visible = line.lstrip()
        if not visible.startswith(NOTE):
            if contents and fence is None and contents[-1]:
                contents.append("")
            continue
        annotation = visible[len(NOTE):].removeprefix(" ")
        match = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", annotation)
        if match:
            token = match[1]
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence) and not match[2].strip():
                fence = None
        elif fence is None and annotation.startswith("@"):
            flush()
            blocks.append(Block("directive", annotation, i))
            continue
        elif fence is None and re.match(r"^#\s+\S", annotation):
            flush()
            blocks.append(Block("slide", "", i))
        if not contents:
            start = i
        contents.append(annotation)
    flush()
    return blocks


class ReportRenderer:
    # Directive options given as key=value (anything else is a positional argument).
    OPTIONS = {"field", "scale", "samples", "title", "unit", "mesh", "window", "device",
               "xmin", "xmax", "ymin", "ymax", "csv", "depth", "smooth"}

    def __init__(self, case_dir=None, deck_dir=None, factors=None):
        self.case_dir = Path(case_dir).resolve() if case_dir is not None else None
        self.deck_dir = Path(deck_dir).resolve() if deck_dir is not None else None
        self.factors = factors or {}
        self.structures = {}
        self.warnings = []

    def handlers(self):
        return {"structure": self.structure_figure, "profile": self.profile_figure,
                "point": self.point, "value": self.scalar_value, "image": self.local_image,
                "compare": self.compare_checkpoints, "measure": self.saved_measurement,
                "step": self.step_figure}

    def select_device(self, device):
        """Point case-relative files at one device's case (project reports); a single case has none."""
        raise ValueError("device= needs a project report (Report → Build project report (all devices)).")

    def devices(self, opts):
        """The devices a several-device directive draws (project reports)."""
        raise ValueError("device= needs a project report (Report → Build project report (all devices)).")

    def needs_case(self, name):
        return name != "image"

    def file(self, name, *, authored=False):
        path = Path(name)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("Use a file path relative to the case or deck folder.")
        roots = [self.deck_dir, self.case_dir] if authored else [self.case_dir]
        for root in roots:
            if root is None:
                continue
            target = (root / path).resolve()
            if target.is_relative_to(root) and target.is_file():
                return target
        raise FileNotFoundError(f"Could not find {name}.")

    def structure(self, name):
        from doping import load_structure

        path = self.file(name)
        if path.suffix.lower() not in {".str", ".vtu"}:
            raise ValueError("Choose a .str or .vtu structure.")
        if path not in self.structures:
            self.structures[path] = load_structure(path)
        return self.structures[path]

    @staticmethod
    def figure(canvas, caption):
        data = BytesIO()
        canvas.savefig(data, format="png", dpi=155, bbox_inches="tight", pad_inches=.15)
        return image_tag(data.getvalue(), "image/png", caption)

    @staticmethod
    def coordinates(values):
        parsed = [float(value) for value in values]
        if not all(isfinite(value) for value in parsed):
            raise ValueError("Coordinates must be finite.")
        return parsed

    def structure_figure(self, args, opts):
        if len(args) != 1:
            raise ValueError("Use @structure FILE with optional field=, scale=, mesh=1 and window=x0,x1,y0,y1.")
        structure = self.structure(args[0])
        import numpy as np
        from matplotlib import colormaps
        from matplotlib.figure import Figure
        from matplotlib.tri import Triangulation
        from suprem_viewer import (add_field_colorbar, add_material_legend, draw_smooth_field, field_colour_map,
                                    field_display_values, material_entries, scalar_values)

        field = viewer_field(opts.get("field", "Material"))
        if field not in structure.fields:
            raise ValueError(f"{field} is unavailable in {structure.path.name}.")
        figure = Figure(figsize=(8, 4.1), layout="constrained")
        ax = figure.subplots()
        coords = structure.points.copy()
        # Sparse SUPREM coordinate IDs may leave unreferenced NaN rows.
        coords[~np.isfinite(coords)] = 0.0
        mesh = Triangulation(coords[:, 0], coords[:, 1], structure.triangles)
        log = scale_log(opts)
        values, label = field_display_values(structure, scalar_values(structure, field), field, log)
        if not np.isfinite(values).any():
            raise ValueError(f"{field} has no finite values in {structure.path.name}.")
        if field == "Material":
            cmap = colormaps["tab20"].resampled(max(1, len(material_entries(structure))))
            ax.tripcolor(mesh, facecolors=values, cmap=cmap, shading="flat", vmin=-.5,
                         vmax=max(.5, len(material_entries(structure)) - .5))
            add_material_legend(ax, structure, cmap)
        else:
            colours = field_colour_map(values, field, log)
            artist = ax.tripcolor(mesh, facecolors=colours.values, cmap=colours.cmap, shading="flat",
                                  vmin=colours.vmin, vmax=colours.vmax)
            if smooth(opts):   # interpolate between the nodes: junctions do not follow the triangles
                draw_smooth_field(ax, structure, field, colours, log, limits=artist.get_clim())
            add_field_colorbar(figure, ax, artist, colours, label)
        if opts.get("mesh", "0") not in {"0", "false", "no"}:   # the mesh itself
            ax.triplot(mesh, color="black", lw=.12, alpha=.55)
        ax.set_xlabel("X (µm)")
        ax.set_ylabel("Y (µm)")
        ax.set_aspect("equal", adjustable="box")
        self.apply_bounds(ax, opts)
        return self.figure(figure, opts.get("title", f"{structure.path.name} · {label}"))

    def apply_bounds(self, ax, opts):
        """window=x0,x1,y0,y1 and/or xmin= xmax= ymin= ymax= (µm), then depth downwards."""
        if "window" in opts:   # window=x0,x1,y0,y1 (µm): a close-up
            x0, x1, y0, y1 = self.coordinates(opts["window"].split(","))
            ax.set_xlim(x0, x1)
            ax.set_ylim(y0, y1)
        if any(key in opts for key in ("xmin", "xmax", "ymin", "ymax")):
            cur_x0, cur_x1 = ax.get_xlim()
            cur_y0, cur_y1 = ax.get_ylim()
            x0 = self.coordinates([opts["xmin"]])[0] if "xmin" in opts else cur_x0
            x1 = self.coordinates([opts["xmax"]])[0] if "xmax" in opts else cur_x1
            y0 = self.coordinates([opts["ymin"]])[0] if "ymin" in opts else cur_y0
            y1 = self.coordinates([opts["ymax"]])[0] if "ymax" in opts else cur_y1
            if x0 == x1 or y0 == y1:
                raise ValueError("X and Y bounds must have non-zero width.")
            ax.set_xlim(min(x0, x1), max(x0, x1))
            ax.set_ylim(min(y0, y1), max(y0, y1))
        ax.invert_yaxis()

    def step_figure(self, args, opts):
        """A process-step cross-section: films in flat colours, silicon and poly by net chemical doping,
        and the material boundaries drawn. device=a,b (project reports) stacks one panel per device on one
        doping scale. Without a window a panel shows the full width down to depth= µm (2) of silicon."""
        if len(args) != 1:
            raise ValueError("Use @step FILE.str with optional device=a,b, window=x0,x1,y0,y1 "
                             "(or xmin= … ymax=), depth= and title=.")
        import numpy as np
        from matplotlib.colors import ListedColormap
        from matplotlib.figure import Figure
        from matplotlib.patches import Patch
        from matplotlib.tri import Triangulation
        from suprem_viewer import draw_smooth_field, field_colour_map

        # device=a,b draws the devices that finished (devices); one device was selected by directive
        devices = self.devices(opts) if "," in opts.get("device", "") else [None]
        panels = []
        for device in devices:
            if device is not None:
                self.select_device(device)
            panels.append((device, step_panel(self.structure(args[0]), float(opts.get("depth", 2.0)))))
        decades = [panel["net"] for _, panel in panels if panel["net"] is not None]
        top = max((float(np.nanmax(np.abs(d))) for d in decades if np.isfinite(d).any()), default=None)
        films = sorted({name for _, panel in panels for name in panel["films"]},
                       key=lambda name: FILM_ORDER.get(name.casefold(), 99))
        palette = [FILM_COLOURS.get(name.casefold(), "#d9d9d9") for name in films]
        figure = Figure(figsize=(8, 0.4 + 2.7 * len(panels)), layout="constrained")
        axes = figure.subplots(len(panels), 1, squeeze=False, sharex=True)[:, 0]
        artist = colours = None
        stretches = []
        for ax, (device, panel) in zip(axes, panels):
            coords, triangles, doped = panel["coords"], panel["triangles"], panel["doped"]
            if panel["films"]:
                index = np.array([films.index(n) if not d else 0 for n, d in zip(panel["names"], doped)], float)
                ax.tripcolor(Triangulation(coords[:, 0], coords[:, 1], triangles, mask=doped), facecolors=index,
                             cmap=ListedColormap(palette), vmin=-.5, vmax=len(films) - .5, shading="flat")
            if panel["net"] is not None and top is not None:
                colours = field_colour_map(panel["net"], "NetDoping", True, vmin=-top, vmax=top)
                masked = ~doped | ~np.isfinite(colours.values)
                artist = ax.tripcolor(Triangulation(coords[:, 0], coords[:, 1], triangles, mask=masked),
                                      facecolors=np.where(masked, 0.0, colours.values), cmap=colours.cmap,
                                      vmin=colours.vmin, vmax=colours.vmax, shading="flat")
                if smooth(opts) and panel["terms"]:   # interpolated between the nodes, over the flat map
                    draw_smooth_field(ax, panel["structure"], None, colours, True, keep=~masked,
                                      terms=panel["terms"])
            ax.add_collection(panel["edges"])
            ax.set_ylabel("Depth (µm)")
            if device is not None:
                ax.set_title(device, fontsize=9, loc="left")
            ax.set_xlim(*panel["xlim"])
            ax.set_ylim(*panel["ylim"])
            self.apply_bounds(ax, opts)
            width, height = abs(np.diff(ax.get_xlim())[0]), abs(np.diff(ax.get_ylim())[0])
            stretch = width / height / 4.5 if height > 0 else 1.0
            stretches.append(stretch)
            # a wide, shallow view: exaggerate depth rather than draw a thin strip
            ax.set_aspect(max(stretch, 1.0), adjustable="box")
        axes[-1].set_xlabel("X (µm)")
        if artist is not None:
            if len(panels) == 1:
                # Wide single-panel cross-sections: horizontal colorbar below avoids a tall bar
                # towering above and below a shallow device slice.
                bar = figure.colorbar(artist, ax=list(axes), orientation="horizontal", location="bottom",
                                      shrink=0.78, aspect=38, pad=0.04)
            else:
                bar = figure.colorbar(artist, ax=list(axes), shrink=0.8, aspect=22, pad=0.015)
            bar.set_label(panels[0][1]["label"], fontsize=8)
            bar.ax.tick_params(labelsize=7.5)
            if colours.ticks:
                bar.set_ticks(colours.ticks)
                bar.set_ticklabels(colours.ticklabels)
        if films:
            axes[0].legend(handles=[Patch(facecolor=colour, edgecolor="black", lw=.5,
                                          label=FILM_LABELS.get(name.casefold(), name))
                                    for name, colour in zip(films, palette)],
                           loc="lower right", bbox_to_anchor=(1, 1.01), ncols=min(6, len(films)), fontsize=8,
                           frameon=False, borderaxespad=0, handlelength=1.2, columnspacing=1)
        caption = opts.get("title", Path(args[0]).name)
        if max(stretches) >= 1.5:
            caption += f" · depth ×{max(stretches):.0f}"
        return self.figure(figure, caption)

    def compare_checkpoints(self, args, opts):
        if len(args) != 2:
            raise ValueError("Use @compare FIRST.str SECOND.str.")
        figure = checkpoint_figure([self.structure(name) for name in args])
        return self.figure(figure, opts.get("title", "Checkpoint comparison"))

    def load_csv_profile(self, spec):
        """Load a 2-column (x, y) CSV/TSV/DAT overlay relative to the deck/case folder (or absolute)."""
        import numpy as np
        from curves import read_table

        candidate = Path(spec).expanduser()
        if candidate.is_absolute():
            if not candidate.is_file():
                raise FileNotFoundError(f"Could not find {spec}.")
            path = candidate
        else:
            path = self.file(spec, authored=True)
        columns, data = read_table(path)
        x = np.asarray(data[0], dtype=float)
        y = np.asarray(data[1], dtype=float)
        mask = np.isfinite(x) & np.isfinite(y)
        if not mask.any():
            raise ValueError(f"{path.name} has no finite numeric (x, y) rows.")
        label = columns[1] if len(columns) > 1 and not columns[1].startswith("Column ") else path.stem
        return path, x[mask], y[mask], label

    def profile_figure(self, args, opts):
        if len(args) != 5:
            raise ValueError("Use @profile FILE X0 Y0 X1 Y1.")
        structure = self.structure(args[0])
        import numpy as np
        from matplotlib.figure import Figure
        from suprem_viewer import sample_line_profile

        coords = self.coordinates(args[1:])
        if coords[:2] == coords[2:]:
            raise ValueError("Choose two different profile endpoints.")
        field = viewer_field(opts.get("field", "NetDoping"))
        if field == "Material" or field not in structure.fields:
            raise ValueError("Choose a saved scalar field for the profile.")
        samples = int(opts.get("samples", "200"))
        if not 2 <= samples <= 2000:
            raise ValueError("Use between 2 and 2000 profile samples.")
        use_log = scale_log(opts)
        dist, values, _, _, label = sample_line_profile(structure, field, use_log, *coords, samples)
        if not np.isfinite(values).any():
            raise ValueError("The line has no finite field samples. Check the cut coordinates and field.")
        figure = Figure(figsize=(8, 3.75), layout="constrained")
        ax = figure.subplots()
        has_csv = bool(opts.get("csv"))
        ax.plot(dist, values, color="#2356a8", lw=1.7, label="Simulated" if has_csv else None)
        if has_csv:
            path, cx, cy, clabel = self.load_csv_profile(opts["csv"])
            if use_log:
                pos = np.abs(cy) > 0
                cx, cy = cx[pos], np.log10(np.abs(cy[pos]))
            ax.plot(cx, cy, color="#b43a62", lw=1.2, ls="--", marker="o", markersize=3.5,
                    label=f"{path.stem} ({clabel})" if clabel != path.stem else path.stem)
            ax.legend(fontsize=8)
        ax.set_xlabel("Distance along cut (µm)")
        ax.set_ylabel(label)
        ax.grid(alpha=.27)
        value_limits(ax, opts, use_log)
        return self.figure(figure, opts.get("title", f"{structure.path.name} · ({coords[0]:g}, {coords[1]:g}) "
                                             f"to ({coords[2]:g}, {coords[3]:g}) µm"))

    def point(self, args, opts):
        if len(args) != 3:
            raise ValueError("Use @point FILE X Y.")
        structure = self.structure(args[0])
        from doping import ACCEPTORS, DONORS, sample_doping

        field = viewer_field(opts.get("field", "NetDoping"))
        if field == "Material" or field not in structure.fields:
            raise ValueError("Choose a saved scalar field for the probe.")
        x, y = self.coordinates(args[1:])
        values = sample_doping(structure, [(x, y)], {"NetDoping": "Net doping", "NetActive": "Net active doping"}.get(field, field))
        unit = " (cm⁻³)" if field in DOPING_FIELDS or field.removesuffix("Active") in DONORS + ACCEPTORS else ""
        rows = "".join(
            "<tr>" + "".join(f"<td>{escape(item)}</td>" for item in
                             (material or "—", f"{value:.6g}" if value is not None else "—", status))
            + "</tr>" for _, _, material, value, status in values
        )
        title = opts.get("title", f"{field} at ({x:g}, {y:g}) µm · {structure.path.name}")
        return (f"<table><caption>{escape(title)}</caption><thead><tr><th>Material</th>"
                f"<th>{escape(field + unit)}</th><th>Status</th></tr></thead><tbody>{rows}</tbody></table>")

    def saved_measurement(self, args, opts):
        from measurements import Measurement, cell, evaluate

        if len(args) != 2:
            raise ValueError("Insert a measurement recipe with Add to report.")
        name, recipe = args
        spec = Measurement.from_dict(json.loads(recipe))
        caption = opts.get("title", f"{spec.kind} · {name}")
        if spec.kind == "Doping cutline":
            a, b, c, d, field, samples, scale = spec.settings
            return self.profile_figure([name, a, b, c, d],
                                       dict(field=field, samples=samples, scale=scale, title=caption))
        path = self.file(name)
        columns, rows = evaluate(spec, path, structure=self.structure(name) if spec.kind not in {"VT", "BVDSS"} else None)
        headings = "".join(f"<th>{escape(heading)}</th>" for heading in columns)
        content = "".join("<tr>" + "".join(f"<td>{escape(cell(value))}</td>" for value in row) + "</tr>"
                          for row in rows)
        return (f"<table><caption>{escape(caption)}</caption><thead><tr>{headings}</tr></thead>"
                f"<tbody>{content}</tbody></table>")

    def scalar_value(self, args, opts):
        if len(args) != 2:
            raise ValueError("Use @value FILE field.path.")
        path = self.file(args[0])
        if path.suffix.lower() != ".json":
            raise ValueError("Choose a JSON result for @value.")
        value = json.loads(path.read_text(encoding="utf-8"))
        for part in args[1].split("."):
            if not isinstance(value, dict) or part not in value:
                raise ValueError(f"{args[1]} is unavailable in {path.name}.")
            value = value[part]
        if value is None or isinstance(value, (dict, list)):
            raise ValueError(f"{args[1]} does not contain a scalar value.")
        if isinstance(value, float):
            value = f"{value:.7g}"
        return metric(opts.get("title", args[1]), str(value), opts.get("unit", ""))

    def local_image(self, args, opts):
        return self.read_image(args, opts, inline=False)

    def read_image(self, args, opts, *, inline):
        if len(args) != 1:
            raise ValueError("Use @image relative/path.png.")
        path = self.file(args[0], authored=True)
        from PIL import Image

        if path.stat().st_size > 15_000_000:
            raise ValueError("Use an image smaller than 15 MB.")
        try:
            with Image.open(path) as image:
                formats = {"PNG": "image/png", "JPEG": "image/jpeg"}
                if image.format not in formats:
                    raise ValueError("Use a PNG or JPEG image.")
                mime = formats[image.format]
                image.verify()
        except Image.DecompressionBombError as error:
            raise ValueError("Use an image with fewer pixels.") from error
        return image_tag(path.read_bytes(), mime, opts.get("title", path.name), inline=inline)

    def markdown_image(self, url, caption):
        decoded = unquote(url)
        if ":" in decoded:
            return f'<span class="inline-error">Image: {escape(caption or url)} (use a relative path)</span>'
        try:
            return self.read_image([decoded], {"title": caption or Path(decoded).name}, inline=True)
        except (OSError, ValueError, ImportError) as error:
            self.warnings.append(str(error))
            return f'<span class="inline-error">Image: {escape(caption or decoded)} · {escape(str(error))}</span>'

    @staticmethod
    def placeholder(name, label, detail):
        return f'<p class="note"><strong>{escape(name)} · {escape(label)}</strong><br>{escape(detail)}</p>'

    def directive(self, block):
        try:
            first, *tokens = shlex.split(block.content)
            name = first[1:]
            args, opts = [], {}
            for token in tokens:
                key, separator, value = token.partition("=")
                if separator and key in self.OPTIONS:
                    if key in opts or not value:
                        raise ValueError(f"Enter one value for {key}.")
                    opts[key] = value
                else:
                    args.append(token)
            handlers = self.handlers()
            if name == "factor":
                if len(args) != 1:
                    raise ValueError("Use @factor NAME.")
                if args[0] in self.factors:
                    return metric(opts.get("title", args[0]), str(self.factors[args[0]]), opts.get("unit", ""))
                if self.case_dir is None:
                    return self.placeholder("Factor", args[0], "Filled from the selected case.")
                raise ValueError(f"The selected case has no factor named {args[0]}.")
            if name not in handlers:
                raise ValueError(f"Unknown report directive @{name}.")
            if "device" in opts and "," not in opts["device"]:
                self.select_device(opts["device"])
            if self.case_dir is None and self.needs_case(name):
                return self.placeholder(name.capitalize(), " ".join(args), "Filled from the selected case.")
            return handlers[name](args, opts)
        except (OSError, ValueError, TypeError, RuntimeError, KeyError, IndexError, ImportError) as error:
            self.warnings.append(f"Line {block.line}: {error}")
            return self.placeholder(f"Deck line {block.line}", block.content, str(error))


def step_panel(structure, depth=2.0):
    """What one @step panel draws: materials, net chemical doping (signed decades), boundary edges."""
    import numpy as np
    from matplotlib.collections import LineCollection
    from suprem_viewer import field_display_values, scalar_values

    coords = np.nan_to_num(structure.points, nan=0.0, posinf=0.0, neginf=0.0)
    triangles = np.asarray(structure.triangles)
    names = [structure.regions[int(r)].material if int(r) in structure.regions else "?"
             for r in structure.triangle_regions]
    doped = np.array([name.casefold() in SEMICONDUCTORS for name in names])
    net, label, terms = None, "", []
    if doped.any() and "NetDoping" in structure.fields:
        # chemical (total) concentrations: an implant shows before the anneal activates it
        donors = [n for n in ("Arsenic", "Phosphorus", "Antimony") if n in structure.solution_names]
        acceptors = [n for n in ("Boron", "Aluminum", "Ga") if n in structure.solution_names]
        if donors or acceptors:
            values = sum((scalar_values(structure, n) for n in donors), np.zeros(len(triangles)))
            values = values - sum((scalar_values(structure, n) for n in acceptors), np.zeros(len(triangles)))
            label = "Net chemical doping (cm⁻³): + n-type, − p-type"
            terms = [(n, 1.0) for n in donors] + [(n, -1.0) for n in acceptors]
        else:
            values, label = scalar_values(structure, "NetDoping"), "Net doping (cm⁻³): + n-type, − p-type"
        net, _ = field_display_values(structure, values, "NetDoping", True)
        net = np.where(doped, net, np.nan)
    # boundaries: edges between triangles of different materials, and the outer edges
    edges = np.sort(triangles[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    owner = np.repeat(np.arange(len(triangles)), 3)
    order = np.lexsort((edges[:, 1], edges[:, 0]))
    edges, owner = edges[order], owner[order]
    shared = np.flatnonzero(np.all(edges[1:] == edges[:-1], axis=1))
    material = np.unique(np.array(names), return_inverse=True)[1]
    keep = np.ones(len(edges), bool)
    interior = material[owner[shared]] == material[owner[shared + 1]]
    keep[shared[interior]] = keep[shared[interior] + 1] = False
    keep[shared[~interior] + 1] = False   # a material boundary once
    used = coords[np.unique(triangles)]
    top = used[:, 1].min()
    silicon = np.array([name.casefold() in {"si", "silicon"} for name in names])
    surface = coords[np.unique(triangles[silicon]), 1].min() if silicon.any() else top
    bottom = min(used[:, 1].max(), surface + depth)
    return dict(structure=structure, terms=terms, coords=coords, triangles=triangles, names=names, doped=doped,
                net=net, label=label,
                films=sorted({n for n, d in zip(names, doped) if not d}),
                edges=LineCollection(coords[edges[keep]], colors="black", linewidths=.55),
                xlim=(used[:, 0].min(), used[:, 0].max()), ylim=(top - .04 * (bottom - top), bottom))


def checkpoint_figure(structures):
    import numpy as np
    from matplotlib import colormaps
    from matplotlib.colors import ListedColormap
    from matplotlib.figure import Figure
    from matplotlib.patches import Patch
    from matplotlib.tri import Triangulation

    labels = [sorted({region.material for region in structure.regions.values()}) for structure in structures]
    materials = sorted(set().union(*labels))
    colors = colormaps["tab20"].resampled(len(materials))
    palette = {name: colors(i) for i, name in enumerate(materials)}
    figure = Figure(figsize=(9, 4.2), layout="constrained")
    axes = figure.subplots(1, len(structures), sharex=True, sharey=True, squeeze=False)[0]
    bounds = []
    for ax, structure in zip(axes, structures):
        coords = np.nan_to_num(structure.points, nan=0.0, posinf=0.0, neginf=0.0)
        mesh = Triangulation(coords[:, 0], coords[:, 1], structure.triangles)
        values = [materials.index(structure.regions[int(region)].material) for region in structure.triangle_regions]
        ax.tripcolor(mesh, facecolors=np.array(values), shading="flat",
                     cmap=ListedColormap(list(palette.values())), vmin=-.5, vmax=len(materials) - .5)
        bounds.append(coords[structure.triangles].reshape(-1, 2))
        ax.set_aspect("equal", adjustable="box")
        ax.set_title(structure.path.name)
        ax.set_xlabel("X (µm)")
    low = np.min(np.concatenate(bounds), axis=0)
    high = np.max(np.concatenate(bounds), axis=0)
    padding = np.maximum((high - low) * .035, 1e-6)
    axes[0].set(xlim=(low[0] - padding[0], high[0] + padding[0]),
                ylim=(high[1] + padding[1], low[1] - padding[1]), ylabel="Y (µm)")
    figure.legend(handles=[Patch(color=color, label=name) for name, color in palette.items()],
                  loc="outside lower center", ncols=min(5, len(materials)), fontsize=8)
    return figure


def viewer_field(field):
    return {"netdoping": "NetDoping", "netactive": "NetActive"}.get(field.casefold().replace(" ", ""), field)


def smooth(opts):
    """smooth=0 keeps the flat, one-colour-per-triangle map (the mesh as it is); default on."""
    return opts.get("smooth", "1").casefold() not in {"0", "no", "false", "off"}


def value_limits(ax, opts, log_values=False):
    """ymin= / ymax= of a profile or curve plot: the value axis (cm⁻³, A), not coordinates."""
    from math import log10

    limits = []
    for key in ("ymin", "ymax"):
        value = float(opts[key]) if key in opts else None
        if value is not None and log_values:
            if value <= 0:
                raise ValueError(f"{key}= must be positive on a log scale.")
            value = log10(value)
        limits.append(value)
    if any(value is not None for value in limits):
        ax.set_ylim(*limits)


def scale_log(opts):
    scale = opts.get("scale", "linear")
    if scale not in {"linear", "log"}:
        raise ValueError("Use scale=linear or scale=log.")
    return scale == "log"


def image_tag(data, mime, caption, *, inline=False):
    image = b64encode(data).decode("ascii")
    if inline:
        return f'<img class="inline-image" src="data:{mime};base64,{image}" alt="{escape(caption)}">'
    return (f'<figure><img src="data:{mime};base64,{image}" alt="{escape(caption)}">'
            f"<figcaption>{escape(caption)}</figcaption></figure>")


def metric(title, value, unit=""):
    label = escape(f"{value} {unit}".strip())
    return f'<div class="metric">{escape(title)}<strong>{label}</strong></div>'


CHECK_END = "</tbody></table><!--/checks-->"
CHECK_JOIN = re.compile(re.escape(CHECK_END) + r'\s*<table class="checks"><thead>.*?</thead><tbody>', re.S)


def render_report(deck, *, case_dir=None, deck_dir=None, factors=None, title="Deck report", metadata=(),
                  renderer=None):
    import mistune

    renderer = renderer or ReportRenderer(case_dir, deck_dir, factors)

    class MarkdownRenderer(mistune.HTMLRenderer):
        def image(self, text, url, title=None):
            return renderer.markdown_image(url, title or text)

    md = mistune.create_markdown(renderer=MarkdownRenderer(escape=True), plugins=["table"])
    pages = [[]]
    for block in annotated_blocks(deck):
        if block.kind == "slide" or (block.kind == "directive" and block.content.strip() == "@slide"):
            if pages[-1]:
                pages.append([])
        elif block.kind == "markdown":
            pages[-1].append(md(block.content))
        else:
            pages[-1].append(renderer.directive(block))
    if not any(pages):
        raise ValueError("Add report notes with the Report menu or prefix Markdown lines with #|.")
    # consecutive @check rows form one scorecard table
    sections = "\n".join(f'<section class="page">{CHECK_JOIN.sub("", "".join(page))}</section>'
                         for page in pages if page)
    header = "".join(f"<span>{escape(str(item))}</span>" for item in metadata if item)
    template = Template(Path(__file__).with_name("report_template.html").read_text(encoding="utf-8"))
    html = template.substitute(title=escape(title), pages=sections,
                               metadata=f'<p class="metadata">{header}</p>' if header else "")
    return html, renderer.warnings


def write_report(path, deck, **options):
    html, warnings = render_report(deck, **options)
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False, mode="w",
                            encoding="utf-8") as output:
        temporary = Path(output.name)
        try:
            output.write(html)
            output.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    return warnings
