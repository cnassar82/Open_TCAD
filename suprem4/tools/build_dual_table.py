#!/usr/bin/env python3
"""Build data/sup4gs.dual, the dual-Pearson implant table (format: doc/dual_pearson.md).

Sources:
  B, BF2 into (100) Si, 7 deg tilt, 30 deg rotation:
    A. F. Tasch, H. Shin, C. Park, J. Alvis, S. Novak, "An improved approach to accurately
    model shallow B and BF2 implants in silicon", J. Electrochem. Soc. 136, 810-814 (1989).
    Moments: Tables I (B) and II (BF2), energy dependent only.  Dose ratio D1/DT: read
    from Figs. 5 (B) and 7 (BF2) (accuracy about +-0.005); energies without a ratio curve
    are interpolated in log(E) between the neighbouring curves.
  Lateral straggle (not in the paper): TRIM, tilt 7 deg (tools/srim_tables.py grid,
    build/srim_trim_tables), both components.

  P, As into (100) Si, tilts 0-10 deg, rotations 0-45 deg, doses 1e13-8e15 cm-2:
    the University of Texas dual-Pearson tables (SIMS-fitted, same model and group as
    Tasch 1989), read with --ut ION=FILE from their table format (see read_ut).
  Lateral straggle: TRIM at normal incidence for these (the tables have none).

The moments are SIMS depths at the implant tilt; the table stores lengths along the
beam (divided by cos tilt), and the implant (imp_setprs.c) takes them back to the
vertical for the tilt of the implant.

    build_dual_table.py [--trim build/srim_trim_tables] [--out data/sup4gs.dual] [--ut P=FILE --ut As=FILE]
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Tasch 1989, Table I: B+ (A; skewness S, kurtosis K)
TASCH_B = {
    "E": [15, 25, 35, 50, 80],
    "R1": [650, 980, 1290, 1730, 2560], "dR1": [300, 450, 530, 610, 750],
    "g1": [0.55, -0.04, -0.30, -0.40, -0.45], "b1": [3.5] * 5,
    "R2": [1150, 1700, 2200, 2900, 4100], "dR2": [580, 670, 750, 780, 870],
    "g2": [0.0] * 5, "b2": [2.80, 2.90, 3.02, 3.10, 3.14],
}
# Table II: BF2+ (moments of the boron)
TASCH_BF2 = {
    "E": [15, 25, 35, 45, 55, 65, 80],
    "R1": [200, 280, 345, 432, 488, 562, 654], "dR1": [90, 125, 158, 185, 222, 254, 311],
    "g1": [0.7, 0.7, 0.7, 0.7, 0.0, 0.0, -0.2], "b1": [3.5] * 7,
    "R2": [330, 460, 600, 680, 760, 850, 1040], "dR2": [260, 340, 410, 460, 550, 590, 650],
    "g2": [0.0] * 7, "b2": [6.8, 6.3, 5.4, 4.2, 3.8, 3.5, 3.3],
}
# Fig. 5 (B+): D1/DT vs dose, per energy
RATIO_B = {
    15: {2e13: 0.827, 1e14: 0.855, 5e14: 0.901, 2e15: 0.952, 1e16: 0.985},
    25: {2e13: 0.861, 1e14: 0.892, 5e14: 0.926, 2e15: 0.969, 1e16: 0.986},
    35: {2e13: 0.909, 1e14: 0.930, 5e14: 0.957, 2e15: 0.977, 1e16: 0.988},
    50: {2e13: 0.935, 1e14: 0.942, 5e14: 0.965, 2e15: 0.985, 1e16: 0.992},
    80: {1e14: 0.958, 2e15: 0.992},
}
# Fig. 7 (BF2+)
RATIO_BF2 = {
    15: {2e13: 0.741, 1e14: 0.838, 5e14: 0.924, 2e15: 0.956, 5e15: 0.990},
    25: {2e13: 0.781, 1e14: 0.875, 5e14: 0.950, 2e15: 0.975, 5e15: 0.990},
    45: {2e13: 0.798, 1e14: 0.900, 5e14: 0.970, 2e15: 0.985, 5e15: 0.990},
    65: {2e13: 0.867, 1e14: 0.907, 5e14: 0.979, 2e15: 0.991, 5e15: 0.996},
    80: {1e14: 0.912, 5e15: 0.998},
}
TILT, ROT = 7.0, 30.0


def interp_log(x, xs, ys):
    """linear in log(x), clamped"""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            w = (math.log(x) - math.log(xs[i])) / (math.log(xs[i + 1]) - math.log(xs[i]))
            return (1 - w) * ys[i] + w * ys[i + 1]


def ratio_at(curves, e, dose):
    """D1/DT at energy e and dose: within a curve linear in log(dose); between curves log(E)."""
    def on(c):
        ds = sorted(curves[c])
        return interp_log(dose, ds, [curves[c][d] for d in ds])
    es = sorted(curves)
    if e in curves:
        return on(e)
    return interp_log(e, es, [on(c) for c in es])


def trim_lateral(trim: Path, ion: str, e: float) -> float:
    recs = [r for r in json.loads((trim / f"{ion}_Si.json").read_text()) if r.get("tilt_deg", 0.0) == TILT]
    recs.sort(key=lambda r: r["energy_keV"])
    return interp_log(e, [r["energy_keV"] for r in recs], [r["lateral_um"] for r in recs])


def trim_lateral0(trim: Path, ion: str, e: float) -> float:
    recs = [r for r in json.loads((trim / f"{ion}_Si.json").read_text()) if r.get("tilt_deg", 0.0) == 0.0]
    recs.sort(key=lambda r: r["energy_keV"])
    return interp_log(e, [r["energy_keV"] for r in recs], [r["lateral_um"] for r in recs])


def read_ut(path: Path):
    """University of Texas dual-Pearson table: comment lines start with '*' or '#'; four
    header lines 'n v1 .. vn' give the energies (keV), tilts and rotations (deg) and doses
    (cm-2); then, energy outermost, then tilt, then rotation, one block per point: an
    address line 'MAT  E<tt><rr>.' (material 1 = crystalline silicon) followed by one row
    per dose: Rp1 dRp1 gamma1 beta1  Rp2 dRp2 gamma2 beta2  ratio (um; ratio = fraction of
    the dose in the first component), all from SIMS depth profiles.  Yields
    (E, tilt, rot, dose, [9 values])."""
    toks = []
    for line in path.read_text(errors="replace").splitlines():
        if not line.strip() or line.lstrip()[0] in "*#":
            continue
        toks.append(line.split())
    hdr = [[float(x) for x in t[1:1 + int(t[0])]] for t in toks[:4]]
    es, tilts, rots, doses = hdr
    k = 4
    for e in es:
        for t in tilts:
            for r in rots:
                mat, addr = toks[k][0], toks[k][1].rstrip(".")
                if mat != "1" or int(addr[-4:-2]) != int(t) or int(addr[-2:]) != int(r) \
                        or abs(float(addr[:-4]) - e) > 1e-9:
                    raise ValueError(f"{path}: block {k}: address {toks[k]} is not E={e} tilt={t} rot={r}")
                for j, d in enumerate(doses):
                    v = [float(x) for x in toks[k + 1 + j][:9]]
                    yield e, t, r, d, v
                k += 1 + len(doses)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trim", type=Path, default=ROOT / "build/srim_trim_tables")
    ap.add_argument("--out", type=Path, default=ROOT / "data/sup4gs.dual")
    ap.add_argument("--ut", action="append", default=[], metavar="ION=FILE",
                    help="University of Texas dual-Pearson table for ION (P, As)")
    a = ap.parse_args()
    c = 1.0 / math.cos(math.radians(TILT))
    lines = ["# Dual-Pearson implant table for SUPREM-IV (format: doc/dual_pearson.md).",
             "# Generated by tools/build_dual_table.py; sources listed there:",
             "#   B, BF2: Tasch et al., J. Electrochem. Soc. 136, 810 (1989), 7 deg tilt, 30 deg rotation;",
             "#   lateral straggle: TRIM (7 deg).  Lengths in um along the beam.",
             "# ion mat tilt rot E_keV dose  Rp1 dRp1 g1 b1  Rp2 dRp2 g2 b2  ratio  lat1 lat2"]
    n = 0
    for ion, tab, curves, doses in (("B", TASCH_B, RATIO_B, [2e13, 1e14, 5e14, 2e15, 1e16]),
                                    ("BF2", TASCH_BF2, RATIO_BF2, [2e13, 1e14, 5e14, 2e15, 5e15])):
        for i, e in enumerate(tab["E"]):
            lat = trim_lateral(a.trim, ion, e)
            for dose in doses:
                r = ratio_at(curves, e, dose)
                v = [tab["R1"][i] * 1e-4 * c, tab["dR1"][i] * 1e-4 * c, tab["g1"][i], tab["b1"][i],
                     tab["R2"][i] * 1e-4 * c, tab["dR2"][i] * 1e-4 * c, tab["g2"][i], tab["b2"][i]]
                lines.append(f"{ion:<4} Si {TILT:g} {ROT:g} {e:g} {dose:.3g}  "
                             + " ".join(f"{x:.5g}" for x in v) + f"  {r:.4f}  {lat:.5f} {lat:.5f}")
                n += 1
    for spec in a.ut:
        ion, path = spec.split("=", 1)
        lines.append(f"# {ion}: University of Texas dual-Pearson table (SIMS fits), lengths along the beam;"
                     " lateral straggle: TRIM, normal incidence")
        for e, t, r, dose, v in read_ut(Path(path)):
            cb = 1.0 / math.cos(math.radians(t))
            lat = trim_lateral0(a.trim, ion, e)
            w = [v[0] * cb, v[1] * cb, v[2], v[3], v[4] * cb, v[5] * cb, v[6], v[7]]
            lines.append(f"{ion:<4} Si {t:g} {r:g} {e:g} {dose:.3g}  "
                         + " ".join(f"{x:.5g}" for x in w) + f"  {v[8]:.4f}  {lat:.5f} {lat:.5f}")
            n += 1
    a.out.write_text("\n".join(lines) + "\n")
    print(f"{n} records -> {a.out}")


if __name__ == "__main__":
    main()
