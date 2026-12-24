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
        return float((self.design(coded) @ self.coef)[0])     # one row in, one value out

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
