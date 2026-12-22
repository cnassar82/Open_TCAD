#!/usr/bin/env python3
"""Extend data/sup4gs.dual beyond the energies of its measured sources, with TRIM (SRIM-2013) ranges.

The sources (Tasch 1989 for B and BF2, the University of Texas tables for P and As) stop at some lowest and
highest energy at every tilt; an implant outside them is an error.  For every (ion, tilt, rotation, dose) this adds
rows below the lowest and above the highest tabulated energy, scaled from that edge row:

  main component     Rp, dRp        x TRIM(E) / TRIM(edge)
                     gamma, beta    + TRIM(E) - TRIM(edge), beta kept inside the Pearson IV region
  channeled part     Rp, dRp        x the same ratios; gamma, beta of the edge row
  dose fraction      the edge row's
  lateral straggle   TRIM at E

Only rows outside a tilt's present energy range are written and imp_dual.c interpolates between the two energies
that bracket an implant, so implants inside the range are unchanged.

TRIM's target is amorphous: it supports the main component, not channeling.  Predicting the last measured energy
from the one before it (--check) gives an rms error of 1-13 % for the main component's range and straggle, 2-8 %
for the dose fraction, 5-24 % for the channeled part of B and BF2, and 16-55 % for that of P and As.

    extend_dual_table.py [--trim build/srim_trim_tables] [--table data/sup4gs.dual] [--out FILE] [--check]

Running it again replaces its own section (from MARK to the end of the file).
"""
from __future__ import annotations

import argparse
import collections
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARK = "# TRIM extension (tools/extend_dual_table.py)"
TRIM_TILT = {"B": 7.0, "BF2": 7.0, "P": 0.0, "As": 0.0}     # the tilt the table's lateral straggle comes from
NEW = {"B": [5, 10], "BF2": [5, 10], "P": [5, 10, 200, 250, 300, 500, 750], "As": [200, 250, 300]}
KEYS = ("Rp_um", "dRp_um", "gamma", "beta", "lateral_um")


def read_trim(folder: Path, ion: str) -> dict:
    recs = json.loads((folder / f"{ion}_Si.json").read_text())
    return {r["energy_keV"]: r for r in recs if r.get("tilt_deg", 0.0) == TRIM_TILT[ion]}


def trim_at(trim: dict, e: float) -> dict | None:
    """TRIM moments at e: linear in log energy, no extrapolation."""
    lo = max((x for x in trim if x <= e), default=None)
    hi = min((x for x in trim if x >= e), default=None)
    if lo is None or hi is None:
        return None
    w = 0.0 if lo == hi else math.log(e / lo) / math.log(hi / lo)
    return {k: (1 - w) * trim[lo][k] + w * trim[hi][k] for k in KEYS}


def pearson4_beta(gamma: float, beta: float) -> float:
    """beta, raised where needed to stay in the Pearson IV region at this skewness."""
    g2 = min(gamma * gamma, 30.0)
    return max(beta, (39 * g2 + 48 + 6 * (g2 + 4) ** 1.5) / (32 - g2) + 0.05, 2.0)


def scaled(edge: list[float], at_edge: dict, at_new: dict) -> list[float]:
    r, s = at_new["Rp_um"] / at_edge["Rp_um"], at_new["dRp_um"] / at_edge["dRp_um"]
    gamma = edge[2] + at_new["gamma"] - at_edge["gamma"]
    beta = pearson4_beta(gamma, edge[3] + at_new["beta"] - at_edge["beta"])
    lat = at_new["lateral_um"]
    return [edge[0] * r, edge[1] * s, gamma, beta, edge[4] * r, edge[5] * s, edge[6], edge[7], edge[8], lat, lat]


def read_table(lines):
    """{(ion, tilt, rotation, dose): {energy: 11 values}}"""
    table = collections.defaultdict(dict)
    for line in lines:
        f = line.split("#", 1)[0].split()
        if len(f) == 17:
            table[f[0], float(f[2]), float(f[3]), float(f[5])][float(f[4])] = [float(x) for x in f[6:]]
    return table


def extension(table, folder: Path) -> list[str]:
    trims = {ion: read_trim(folder, ion) for ion in NEW}
    span = {}          # a tilt's energy range over all its doses: the range the lookup accepts
    for (ion, tilt, rot, _), rows in table.items():
        lo, hi = span.get((ion, tilt, rot), (math.inf, 0.0))
        span[ion, tilt, rot] = min(lo, min(rows)), max(hi, max(rows))
    out = []
    for (ion, tilt, rot, dose), rows in sorted(table.items()):
        if ion not in NEW:
            continue
        lo, hi = span[ion, tilt, rot]
        for e in NEW[ion]:
            edge = lo if e < lo else hi if e > hi else None
            if edge is None or edge not in rows:
                continue
            a, b = trim_at(trims[ion], edge), trim_at(trims[ion], e)
            if a is None or b is None:
                continue
            v = scaled(rows[edge], a, b)
            out.append(f"{ion:<4} Si {tilt:g} {rot:g} {e:g} {dose:.3g}  " + " ".join(f"{x:.5g}" for x in v[:8])
                       + f"  {v[8]:.4f}  {v[9]:.5f} {v[10]:.5f}")
    return out


def check(table, folder: Path) -> None:
    names = ("Rp1", "dRp1", "", "", "Rp2", "dRp2", "", "", "fraction")
    for ion, a, e in [("B", 25, 15), ("BF2", 25, 15), ("P", 30, 15), ("P", 120, 180), ("As", 10, 5),
                      ("As", 100, 180), ("B", 50, 80)]:
        trim = read_trim(folder, ion)
        ta, te = trim_at(trim, a), trim_at(trim, e)
        pairs = [(scaled(rows[a], ta, te), rows[e]) for (i, *_), rows in table.items()
                 if i == ion and a in rows and e in rows]
        words = []
        for k, name in enumerate(names):
            if name:
                d = [p[k] - m[k] if name == "fraction" else math.log(p[k] / m[k]) for p, m in pairs
                     if name == "fraction" or (p[k] > 0 and m[k] > 0)]
                words.append(f"{name} {100 * math.sqrt(sum(x * x for x in d) / len(d)):.0f} %")
        print(f"{ion} {a:g} -> {e:g} keV, {len(pairs)} rows, rms error: " + ", ".join(words))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trim", type=Path, default=ROOT / "build/srim_trim_tables")
    ap.add_argument("--table", type=Path, default=ROOT / "data/sup4gs.dual")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--check", action="store_true", help="hold-out errors of the scaling; writes nothing")
    a = ap.parse_args()
    lines = a.table.read_text().splitlines()
    if MARK in lines:
        lines = lines[:lines.index(MARK)]
    table = read_table(lines)
    if a.check:
        return check(table, a.trim)
    new = extension(table, a.trim)
    head = [MARK, "#   energies outside the measured data: main component scaled with SRIM-2013 TRIM, channeled part",
            "#   and dose fraction carried from the last measured energy (an estimate); doc/dual_pearson.md"]
    (a.out or a.table).write_text("\n".join(lines + head + new) + "\n")
    print(f"{len(new)} rows -> {a.out or a.table}")


if __name__ == "__main__":
    main()
