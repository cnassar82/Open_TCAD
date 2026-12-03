"""Analyze a DOE response table: main effects, interactions, sensitivity and a response surface.

The table is the CSV a process-to-device DOE writes (doe-responses.csv): factor
columns `factor.NAME`, numeric response columns `PREFIX.METRIC` and
`measure.NAME.value`, and status columns. Factors are coded to [-1, 1] over
their range; a factor whose positive values span a decade or more (doses) is
coded on a log10 scale.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from itertools import combinations
from math import isfinite, log10
from pathlib import Path

import numpy as np

SKIP = {"case", "run_status", "phase", "process_reused_from"}
DEVICE = "factor.device"


def number(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if isfinite(value) else None


@dataclass
class Table:
    cases: list
    factors: dict = field(default_factory=dict)     # name -> list[str]
    responses: dict = field(default_factory=dict)   # name -> list[float | None]
    devices: list = field(default_factory=list)     # per case, "" without devices


def read_table(path: Path) -> Table:
    with Path(path).open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError("The response table has no cases yet.")
    columns = list(rows[0])
    table = Table([row.get("case", str(i + 1)) for i, row in enumerate(rows)])
    table.devices = [row.get(DEVICE, "") for row in rows]
    for column in columns:
        if column == DEVICE or column in SKIP or column.endswith(".status"):
            continue
        values = [row[column] for row in rows]
        if column.startswith("factor."):
            table.factors[column.removeprefix("factor.")] = values
        else:
            numbers = [number(value) for value in values]
            if any(value is not None for value in numbers):
                name = column.removeprefix("measure.").removesuffix(".value")
                table.responses[name] = numbers
    return table


@dataclass
class Factor:
    name: str
    values: np.ndarray        # raw values
    log: bool                 # coded on log10
    lo: float
    hi: float

    @property
    def label(self):
        return f"log10({self.name})" if self.log else self.name

    def code(self, values):
        values = np.asarray(values, dtype=float)
        x = np.log10(values) if self.log else values
        lo, hi = (log10(self.lo), log10(self.hi)) if self.log else (self.lo, self.hi)
        return 2 * (x - lo) / (hi - lo) - 1

    def decode(self, coded):
        lo, hi = (log10(self.lo), log10(self.hi)) if self.log else (self.lo, self.hi)
        x = lo + (np.asarray(coded, dtype=float) + 1) * (hi - lo) / 2
        return 10 ** x if self.log else x


@dataclass
class Data:
    factors: list             # varied numeric factors
    y: np.ndarray
    cases: list
    dropped: int              # cases without a finite response


def select(table: Table, response: str, device: str | None = None, *, log_decades=True) -> Data:
    """Rows with a finite response (for one device), and the factors that vary in them."""
    keep = [i for i, value in enumerate(table.responses[response])
            if value is not None and (device is None or table.devices[i] == device)]
    total = sum(1 for i in range(len(table.cases)) if device is None or table.devices[i] == device)
    factors = []
    for name, raw in table.factors.items():
        values = [number(raw[i]) for i in keep]
        if any(value is None for value in values) or len(set(values)) < 2:
            continue
        values = np.array(values)
        lo, hi = float(values.min()), float(values.max())
        factors.append(Factor(name, values, bool(log_decades and lo > 0 and hi / lo >= 10), lo, hi))
    y = np.array([table.responses[response][i] for i in keep], dtype=float)
    return Data(factors, y, [table.cases[i] for i in keep], total - len(keep))


def main_effects(data: Data):
    """Per factor: sorted distinct levels and the mean response at each (None if continuous)."""
    effects = {}
    for factor in data.factors:
        levels = np.unique(factor.values)
        if len(levels) > 8:
            effects[factor.name] = None
            continue
        effects[factor.name] = (levels, np.array([data.y[factor.values == level].mean() for level in levels]))
    return effects


@dataclass
class Model:
    terms: list               # tuples of factor indices: () intercept, (i,), (i, i), (i, j)
    coef: np.ndarray
    r2: float
    adj_r2: float | None
    rmse: float
    n: int
    factors: list

    def design(self, coded):
        coded = np.atleast_2d(coded)
        return np.column_stack([np.prod(coded[:, list(term)], axis=1) if term else np.ones(len(coded))
                                for term in self.terms])

    def predict(self, raw: dict):
        coded = np.array([[f.code(raw[f.name]) for f in self.factors]])
        return float(self.design(coded) @ self.coef)

    def term_label(self, term):
        names = [self.factors[i].label for i in term]
        if not term:
            return "intercept"
        if len(term) == 2 and term[0] == term[1]:
            return f"{names[0]}²"
        return " × ".join(names)


def coded_matrix(data: Data):
    return np.column_stack([f.code(f.values) for f in data.factors]) if data.factors else np.zeros((len(data.y), 0))


def fit(data: Data, order="quadratic") -> Model:
    """Least squares in coded factors. Quadratic adds squares (factors with 3+
    levels) and two-factor interactions; terms are dropped (squares, then
    interactions) until the fit has fewer terms than cases."""
    coded = coded_matrix(data)
    k = len(data.factors)
    linear = [()] + [(i,) for i in range(k)]
    interactions = [(i, j) for i, j in combinations(range(k), 2)]
    squares = [(i, i) for i in range(k) if len(np.unique(coded[:, i])) >= 3]
    candidates = [linear + interactions + squares, linear + interactions, linear] if order == "quadratic" else [linear]
    n = len(data.y)
    terms = next((t for t in candidates if len(t) < n), None)
    if terms is None:
        raise ValueError(f"{n} usable case(s) are too few to fit {len(linear)} linear terms.")
    model = Model(terms, np.zeros(len(terms)), 0, None, 0, n, data.factors)
    matrix = model.design(coded)
    coef, *_ = np.linalg.lstsq(matrix, data.y, rcond=None)
    residual = data.y - matrix @ coef
    total = float(((data.y - data.y.mean()) ** 2).sum())
    sse = float((residual ** 2).sum())
    model.coef = coef
    model.r2 = 1 - sse / total if total > 0 else 1.0
    dof = n - len(terms)
    model.adj_r2 = 1 - (sse / dof) / (total / (n - 1)) if dof > 0 and total > 0 else None
    model.rmse = (sse / dof) ** .5 if dof > 0 else 0.0
    return model


def sensitivity(data: Data):
    """Linear effect of each factor across its range (high minus low), largest first."""
    model = fit(data, "linear")
    effects = [(f, 2 * model.coef[index + 1]) for index, f in enumerate(data.factors)]
    return sorted(effects, key=lambda item: -abs(item[1])), model


# ---------------------------------------------------------------- window

class AnalysisWindow:
    """DOE analysis for one batch's response table."""

    def __init__(self, app, path: Path, title: str):
        import tkinter as tk
        from tkinter import ttk
        from matplotlib.figure import Figure
        from ui_theme import BG, CURVES, PANEL, code_widget, figure_canvas, fit_window, px

        self.table = read_table(path)
        if not self.table.responses:
            raise ValueError("The response table has no numeric responses yet.")
        self.app, self.colors, self.panel = app, CURVES, PANEL
        self.window = window = tk.Toplevel(app.root)
        window.title(f"DOE analysis • {title}")
        window.configure(background=BG)
        fit_window(window, 1180, 780, 820, 560)
        top = ttk.Frame(window, padding=px(12, 12, 12, 6))
        top.pack(fill="x")
        self.response = tk.StringVar(window, value=next(iter(self.table.responses)))
        ttk.Label(top, text="Response").pack(side="left")
        ttk.Combobox(top, textvariable=self.response, values=list(self.table.responses), state="readonly",
                     width=26).pack(side="left", padx=px(6, 14))
        devices = sorted({d for d in self.table.devices if d})
        self.device = tk.StringVar(window, value=devices[0] if devices else "")
        if devices:
            ttk.Label(top, text="Device").pack(side="left")
            ttk.Combobox(top, textvariable=self.device, values=devices, state="readonly",
                         width=14).pack(side="left", padx=px(6, 14))
        self.log = tk.BooleanVar(window, value=True)
        ttk.Checkbutton(top, text="Log scale for factors spanning a decade", variable=self.log,
                        command=self.refresh).pack(side="left")
        ttk.Button(top, text="Export model CSV", command=self.export).pack(side="right")
        ttk.Button(top, text="Save figure", command=self.save_figure).pack(side="right", padx=px(6))
        for variable in (self.response, self.device):
            variable.trace_add("write", lambda *_: self.refresh())

        self.summary = ttk.Label(window, padding=px(12, 0, 12, 6), style="Muted.TLabel")
        self.summary.pack(anchor="w")
        self.tabs = ttk.Notebook(window)
        self.tabs.pack(fill="both", expand=True, padx=px(12), pady=px(0, 12))
        self.tabs.bind("<<NotebookTabChanged>>", lambda _: self.draw())
        self.figures = {}
        self.pair = {}
        for name in ("Main effects", "Interactions", "Sensitivity", "Response surface"):
            frame = ttk.Frame(self.tabs, padding=px(6))
            self.tabs.add(frame, text=name)
            controls = ttk.Frame(frame)
            controls.pack(fill="x")
            if name in ("Interactions", "Response surface"):
                a, b = tk.StringVar(window), tk.StringVar(window)
                for label, var in (("X", a), ("Y" if name == "Response surface" else "Lines", b)):
                    ttk.Label(controls, text=label).pack(side="left", padx=px(0, 4))
                    box = ttk.Combobox(controls, textvariable=var, state="readonly", width=18)
                    box.pack(side="left", padx=px(0, 12))
                    var.trace_add("write", lambda *_: self.draw())
                    self.pair.setdefault(name, []).append((var, box))
            body = ttk.Frame(frame)
            body.pack(fill="both", expand=True, pady=px(6, 0))
            figure = Figure(facecolor=BG, layout="constrained")
            canvas = figure_canvas(figure, body)
            if name in ("Sensitivity", "Response surface"):
                text = code_widget(body, state="disabled", width=46, padx=px(8), pady=px(6))
                text.pack(side="right", fill="y", padx=px(8, 0))
            else:
                text = None
            canvas.get_tk_widget().pack(side="left", fill="both", expand=True)
            self.figures[name] = (figure, canvas, text)
        self.predict_frame = ttk.Frame(self.tabs.nametowidget(self.tabs.tabs()[3]))
        self.predict_frame.pack(fill="x", pady=px(6, 0))
        self.refresh()

    # ------------------------------------------------------------ data
    def refresh(self):
        try:
            self.data = select(self.table, self.response.get(), self.device.get() or None, log_decades=self.log.get())
        except KeyError:
            return
        names = [f.name for f in self.data.factors]
        for name, pairs in self.pair.items():
            for index, (var, box) in enumerate(pairs):
                box.configure(values=names)
                if var.get() not in names:
                    var.set(names[min(index, len(names) - 1)] if names else "")
        dropped = f", {self.data.dropped} without a value" if self.data.dropped else ""
        self.summary.configure(text=f"{len(self.data.y)} case(s) with {self.response.get()}{dropped} · "
                                    f"varied factors: {', '.join(f.label for f in self.data.factors) or 'none'}")
        self.build_predictor()
        self.draw()

    def current(self):
        return self.tabs.tab(self.tabs.select(), "text")

    def draw(self):
        if not hasattr(self, "data"):
            return
        name = self.current()
        figure, canvas, text = self.figures[name]
        figure.clear()
        lines = []
        try:
            if not self.data.factors:
                raise ValueError("No factor varies across the cases with this response.")
            getattr(self, "draw_" + name.split()[0].lower())(figure, lines)
        except ValueError as error:
            ax = figure.add_subplot()
            ax.axis("off")
            ax.text(.5, .5, str(error), ha="center", va="center", wrap=True)
        if text is not None:
            text.configure(state="normal")
            text.delete("1.0", "end")
            text.insert("1.0", "\n".join(lines))
            text.configure(state="disabled")
        canvas.draw_idle()

    def style(self, ax, xlabel, ylabel):
        ax.set_facecolor(self.panel)
        ax.grid(True, alpha=.3)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)

    def scale(self, ax, factor):
        if factor.log:
            ax.set_xscale("log")

    # ------------------------------------------------------------ tabs
    def draw_main(self, figure, lines):
        effects = main_effects(self.data)
        count = len(self.data.factors)
        columns = min(3, count)
        rows = (count + columns - 1) // columns
        shared = None
        for index, factor in enumerate(self.data.factors):
            ax = figure.add_subplot(rows, columns, index + 1, sharey=shared)
            shared = shared or ax
            ax.scatter(factor.values, self.data.y, s=18, color=self.colors[0], alpha=.45)
            if effects[factor.name] is not None:
                levels, means = effects[factor.name]
                ax.plot(levels, means, "-o", color=self.colors[2], lw=2)
            else:
                order = np.argsort(factor.values)
                coded = factor.code(factor.values)
                slope, intercept = np.polyfit(coded, self.data.y, 1)
                ax.plot(factor.values[order], (slope * coded + intercept)[order], color=self.colors[2], lw=2)
            self.scale(ax, factor)
            self.style(ax, factor.name, self.response.get() if index % columns == 0 else "")

    def draw_interactions(self, figure, lines):
        (a, _), (b, _) = self.pair["Interactions"]
        fa = next(f for f in self.data.factors if f.name == a.get())
        fb = next(f for f in self.data.factors if f.name == b.get())
        ax = figure.add_subplot()
        if fa is fb:
            raise ValueError("Choose two different factors.")
        levels = np.unique(fb.values)
        if len(levels) > 6:
            points = ax.scatter(fa.values, self.data.y, c=fb.code(fb.values), cmap="viridis", s=24)
            figure.colorbar(points, ax=ax, label=f"{fb.label} (coded)")
        else:
            for index, level in enumerate(levels):
                mask = fb.values == level
                xs = np.unique(fa.values[mask])
                means = [self.data.y[mask & (fa.values == x)].mean() for x in xs]
                color = self.colors[index % len(self.colors)]
                ax.plot(xs, means, "-o", color=color, label=f"{fb.name} = {level:g}")
                ax.scatter(fa.values[mask], self.data.y[mask], s=12, color=color, alpha=.35)
            ax.legend(frameon=False)
        self.scale(ax, fa)
        self.style(ax, fa.name, self.response.get())
        ax.set_title("Non-parallel lines indicate an interaction", fontsize="medium")

    def draw_sensitivity(self, figure, lines):
        ranked, model = sensitivity(self.data)
        ax = figure.add_subplot()
        labels = [f.label for f, _ in ranked][::-1]
        values = [effect for _, effect in ranked][::-1]
        ax.barh(labels, values, color=[self.colors[0] if v >= 0 else self.colors[2] for v in values])
        ax.axvline(0, color="black", lw=.8)
        self.style(ax, f"change in {self.response.get()} across the factor range", "")
        lines.append(f"Linear model: R² = {model.r2:.3f}" + (f", adj. {model.adj_r2:.3f}" if model.adj_r2 is not None else ""))
        lines.append("")
        lines.append("Effect = response at the high end minus")
        lines.append("the low end, other factors at center.")
        lines.append("")
        for factor, effect in ranked:
            span = f"{factor.lo:g} → {factor.hi:g}"
            lines.append(f"{factor.label}")
            lines.append(f"  {span:<22} {effect:+.4g}")

    def draw_response(self, figure, lines):
        model = fit(self.data)
        self.model = model
        (a, _), (b, _) = self.pair["Response surface"]
        index = {f.name: i for i, f in enumerate(self.data.factors)}
        ax = figure.add_subplot()
        if len(self.data.factors) == 1 or a.get() == b.get():
            factor = self.data.factors[index[a.get()]]
            grid = np.linspace(-1, 1, 101)
            coded = np.zeros((len(grid), len(self.data.factors)))
            coded[:, index[factor.name]] = grid
            ax.plot(factor.decode(grid), model.design(coded) @ model.coef, color=self.colors[2], lw=2)
            ax.scatter(factor.values, self.data.y, s=20, color=self.colors[0])
            self.scale(ax, factor)
            self.style(ax, factor.name, self.response.get())
        else:
            fa, fb = self.data.factors[index[a.get()]], self.data.factors[index[b.get()]]
            u, v = np.meshgrid(np.linspace(-1, 1, 61), np.linspace(-1, 1, 61))
            coded = np.zeros((u.size, len(self.data.factors)))
            coded[:, index[fa.name]], coded[:, index[fb.name]] = u.ravel(), v.ravel()
            z = (model.design(coded) @ model.coef).reshape(u.shape)
            filled = ax.contourf(fa.decode(u), fb.decode(v), z, levels=14, cmap="viridis")
            contour = ax.contour(fa.decode(u), fb.decode(v), z, levels=7, colors="white", linewidths=.6)
            ax.clabel(contour, fontsize="small", fmt="%.3g")
            figure.colorbar(filled, ax=ax, label=self.response.get())
            ax.scatter(fa.values, fb.values, s=22, color="white", edgecolor="black", zorder=3)
            if fa.log:
                ax.set_xscale("log")
            if fb.log:
                ax.set_yscale("log")
            self.style(ax, fa.name, fb.name)
            others = [f.label for f in self.data.factors if f not in (fa, fb)]
            if others:
                ax.set_title("Other factors at the center of their range", fontsize="medium")
        kind = "quadratic" if any(len(t) == 2 for t in model.terms) else "linear"
        lines.append(f"{kind.capitalize()} model, {model.n} cases, {len(model.terms)} terms")
        lines.append(f"R² = {model.r2:.4f}" + (f"   adj. R² = {model.adj_r2:.4f}" if model.adj_r2 is not None else
                                                "   (saturated: no residual dof)"))
        lines.append(f"RMSE = {model.rmse:.4g}")
        lines.append("")
        lines.append("Coefficients (coded factors, -1 … +1):")
        for term, coef in zip(model.terms, model.coef):
            lines.append(f"  {model.term_label(term):<24} {coef:+.4g}")
        self.update_prediction()

    # ------------------------------------------------------------ prediction
    def build_predictor(self):
        import tkinter as tk
        from tkinter import ttk
        from ui_theme import px

        for child in self.predict_frame.winfo_children():
            child.destroy()
        self.inputs = {}
        ttk.Label(self.predict_frame, text="Predict at").pack(side="left")
        for factor in self.data.factors:
            ttk.Label(self.predict_frame, text=factor.name).pack(side="left", padx=px(10, 4))
            var = tk.StringVar(self.window, value=f"{factor.decode(0.0):.4g}")
            entry = ttk.Entry(self.predict_frame, textvariable=var, width=10)
            entry.pack(side="left")
            var.trace_add("write", lambda *_: self.update_prediction())
            self.inputs[factor.name] = var
        self.prediction = ttk.Label(self.predict_frame, style="Section.TLabel")
        self.prediction.pack(side="left", padx=px(14, 0))

    def update_prediction(self):
        model = getattr(self, "model", None)
        if model is None or model.factors is not self.data.factors:
            self.prediction.configure(text="")
            return
        try:
            raw = {name: float(var.get()) for name, var in self.inputs.items()}
            if any(f.log and raw[f.name] <= 0 for f in model.factors):
                raise ValueError
            outside = [f.name for f in model.factors if not f.lo <= raw[f.name] <= f.hi]
            note = f"  (extrapolating {', '.join(outside)})" if outside else ""
            self.prediction.configure(text=f"{self.response.get()} ≈ {model.predict(raw):.4g}{note}")
        except ValueError:
            self.prediction.configure(text="Enter numbers (positive for log factors).")

    # ------------------------------------------------------------ export
    def save_figure(self):
        from tkinter import filedialog

        figure = self.figures[self.current()][0]
        name = filedialog.asksaveasfilename(parent=self.window, defaultextension=".png",
                                            initialfile=f"{self.response.get()}-{self.current().replace(' ', '-').lower()}.png",
                                            filetypes=[("PNG image", "*.png"), ("PDF", "*.pdf"), ("SVG", "*.svg")])
        if name:
            figure.savefig(name, dpi=200)
            self.app.status.set(f"Saved {name}")

    def export(self):
        from tkinter import filedialog

        try:
            model = fit(self.data)
            ranked, _ = sensitivity(self.data)
        except ValueError as error:
            self.app.error(error, self.window)
            return
        name = filedialog.asksaveasfilename(parent=self.window, defaultextension=".csv",
                                            initialfile=f"{self.response.get()}-model.csv",
                                            filetypes=[("CSV table", "*.csv")])
        if not name:
            return
        with open(name, "w", newline="", encoding="utf-8") as stream:
            out = csv.writer(stream)
            out.writerow(["response", self.response.get(), "device", self.device.get()])
            out.writerow(["cases", model.n, "R2", f"{model.r2:.6g}",
                          "adj_R2", "" if model.adj_r2 is None else f"{model.adj_r2:.6g}", "RMSE", f"{model.rmse:.6g}"])
            out.writerow([])
            out.writerow(["factor", "coding", "low", "high", "linear_effect"])
            for factor, effect in ranked:
                out.writerow([factor.name, "log10" if factor.log else "linear", factor.lo, factor.hi, f"{effect:.6g}"])
            out.writerow([])
            out.writerow(["term", "coefficient (coded -1..1)"])
            for term, coef in zip(model.terms, model.coef):
                out.writerow([model.term_label(term), f"{coef:.6g}"])
        self.app.status.set(f"Saved {name}")
