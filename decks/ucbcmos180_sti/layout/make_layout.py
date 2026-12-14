#!/usr/bin/env python3
"""Layout of the UCB CMOS180 test devices (LOCOS & STI): writes ucbcmos180.gds and devices.json.

Follows UCB Baseline Report VI (EECS-2008-168, Table 6 & Appendix D): W = 2.5 µm active area,
L = 0.30 µm (Table 6 & Figs. 5–8) and L = 1.0 µm, with 1.5 µm isolation (LOCOS or STI trench)
on both sides of the active region.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAYERS = {"NWELL": 1, "PWELL": 2, "ACTIVE": 3, "POLY": 4, "NLDD": 5, "PLDD": 6,
          "NSELECT": 7, "PSELECT": 8, "CONTACT": 9, "PFIELD": 11}
HALF = 5.0
WIDTH = 2.5
CONTACT_SIZE = 1.2
POLY_EXTENSION = 1.4
ACTIVE_LEFT = 1.5      # 1.5 µm isolation (LOCOS field or 1.5 µm STI trench) on each side
ACTIVE_W = 5.5         # active silicon width (x = 1.5 .. 7.0 µm)
GATE_OFFSET = 2.55     # gate left edge inside active (x = 4.05 µm)
LENGTHS = {"l03": 0.30, "l1": 1.0}


def rect(cell, layer, lo, hi, bottom=-HALF, top=HALF):
    import gdstk
    cell.add(gdstk.rectangle((lo, bottom), (hi, top), layer=LAYERS[layer]))


def label(cell, text, x, layer="CONTACT"):
    import gdstk
    cell.add(gdstk.Label(text, (x, 0.0), layer=LAYERS[layer]))


def transistor(kind, ltag, lpoly):
    import gdstk
    name = f"{kind.upper()}_{ltag.upper()}"
    cell = gdstk.Cell(name)
    act_lo = ACTIVE_LEFT
    act_hi = round(ACTIVE_LEFT + ACTIVE_W + (lpoly - 0.30), 4)
    end = round(act_hi + ACTIVE_LEFT, 4)
    g_lo = round(act_lo + GATE_OFFSET, 4)
    g_hi = round(g_lo + lpoly, 4)
    src_x = round(0.5 * (act_lo + g_lo), 4)
    drn_x = round(0.5 * (g_hi + act_hi), 4)

    well = "PWELL" if kind == "nmos" else "NWELL"
    ldd = "NLDD" if kind == "nmos" else "PLDD"
    sel = "NSELECT" if kind == "nmos" else "PSELECT"

    rect(cell, well, -2.0, end + 2.0)
    if kind == "nmos":
        rect(cell, "PFIELD", -2.0, act_lo)
        rect(cell, "PFIELD", act_hi, end + 2.0)
    rect(cell, "ACTIVE", act_lo, act_hi, -WIDTH / 2, WIDTH / 2)
    rect(cell, "POLY", g_lo, g_hi, -WIDTH / 2 - POLY_EXTENSION, WIDTH / 2 + POLY_EXTENSION)
    label(cell, "gate", round(0.5 * (g_lo + g_hi), 4), layer="POLY")
    rect(cell, ldd, act_lo - 0.5, act_hi + 0.5)
    rect(cell, sel, act_lo - 0.5, act_hi + 0.5)
    for lbl, cx in (("source", src_x), ("drain", drn_x)):
        rect(cell, "CONTACT", cx - CONTACT_SIZE / 2, cx + CONTACT_SIZE / 2, -CONTACT_SIZE / 2, CONTACT_SIZE / 2)
        label(cell, lbl, cx, layer="CONTACT")
    return cell, end


def main():
    import gdstk
    lib = gdstk.Library("UCBCMOS180", unit=1e-6, precision=1e-9)
    devices = {}
    for ltag, lpoly in LENGTHS.items():
        for kind in ("nmos", "pmos"):
            cell, end = transistor(kind, ltag, lpoly)
            lib.add(cell)
            devices[f"{kind}_{ltag}"] = {
                "cell": cell.name,
                "cut": [[0.0, 0.0], [end, 0.0]],
                "description": f"{kind.upper()}, W/L = {WIDTH:g}/{lpoly:g} um",
                "type": kind,
                "gate_length_um": lpoly,
                "width_um": WIDTH,
                "genius": f"{kind}.inp",
            }
    lib.write_gds(HERE / "ucbcmos180.gds")
    (HERE / "devices.json").write_text(json.dumps({
        "gds": "ucbcmos180.gds",
        "layers": {k: f"{v}/0" for k, v in LAYERS.items()},
        "default_devices": ["nmos_l03", "pmos_l03"],
        "devices": devices,
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
