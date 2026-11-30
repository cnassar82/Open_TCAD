"""Implant model used by every process deck (2026-11-29).

All implants: 7 deg tilt, 30 deg rotation (the usual serial-implanter setting to avoid
channeling; none of the run sheets states the angles).  Implants with dual-Pearson data
for crystalline silicon (suprem4/data/sup4gs.dual) use `dualpearson`; outside its energy
range the implant stays single Pearson at the same angles.  See suprem4/doc/implant_tilt.md.

    python3 implant_model.py DECK.in ...    rewrite 'implant ... pearson' lines in place
"""
import re
import sys

TILT, ROTATION = 7, 30
# energies (keV) covered by the dual-Pearson table: B, BF2 Tasch 1989; P, As UT tables
DUAL_KEV = {"boron": (15, 80), "bf2": (15, 80), "phosphorus": (15, 180), "arsenic": (0.5, 180)}


def implant_lines(ion, dose, energy, tilt=TILT, rotation=ROTATION):
    """tilt/rotation override the default where the run sheet states them (e.g. the
    UCB CMOS180 LDDs: +7 deg at 0 and -7 deg at 180 deg rotation)"""
    lo, hi = DUAL_KEV.get(ion, (1, 0))
    if lo <= energy <= hi:
        return [f"implant {ion} dose={dose:g} energy={energy:g} dualpearson angle={tilt:g} rotation={rotation:g}"]
    return [f"# {ion} {energy:g} keV is outside the dual-Pearson table: single Pearson",
            f"implant {ion} dose={dose:g} energy={energy:g} pearson angle={tilt:g} rotation={rotation:g}"]


def rewrite(path):
    pat = re.compile(r"^implant (\w+) dose=(\S+) energy=(\S+) pearson\s*$")
    out, n = [], 0
    for line in open(path).read().splitlines():
        m = pat.match(line)
        if m:
            out += implant_lines(m.group(1), float(m.group(2)), float(m.group(3)))
            n += 1
        else:
            out.append(line)
    open(path, "w").write("\n".join(out) + "\n")
    return n


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(p, rewrite(p), "implants")
