#!/usr/bin/env python3
"""Layout of the silicon-on-glass TFTs (RIT Lot 28): writes rit_siog_tft.gds and devices.json.

The cells follow the dimensions of the thesis test chip's TFTs (layer numbers as on that chip): 1 Active
(clear field: the drawn silicon mesa stays), 3 Gate (clear field: the drawn molybdenum stays), 4 N plus
and 5 P plus (dark field: the resist opens where drawn), 6 Contact (dark field) and 7 Metal (clear field).

Each transistor is W = 24 um. Its 24 x (L + 60) um mesa carries four 12 um metal fingers, two
each side of the gate (force and sense: Kelvin source and drain), each with two 4 um contacts. The inner
contacts sit 6 um from the gate. The gate overlaps the mesa by 4 um and ends in a 20 um contact pad. A
2 um neck under the gate's end cap ties the channel to a body pad, which takes the other select.
The select box covers the mesa by 4 um. The cut runs along the lower contact row. Labels name the
fingers source / source_k and drain_k / drain (outer / inner) and the gate.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAYERS = {"ACTIVE": 1, "GATE": 3, "NPLUS": 4, "PPLUS": 5, "CONTACT": 6, "METAL": 7}
WIDTH = 24.0                  # transistor width (um)
LENGTHS = (4.0, 6.0, 12.0, 24.0)
MEASURED = 12.0               # the thesis's measured devices (W/L = 24/12)


def device(name, kind, length):
    import gdstk

    cell = gdstk.Cell(name)

    def rect(layer, x0, y0, x1, y1):
        cell.add(gdstk.rectangle((x0, y0), (x1, y1), layer=LAYERS[layer]))

    # y = 0 is the cut, through the lower contact row; the mesa spans y = -10 .. 14
    end = length + 68.0
    g0, g1 = 34.0, 34.0 + length
    gc = (g0 + g1) / 2
    select, other = ("NPLUS", "PPLUS") if kind == "n" else ("PPLUS", "NPLUS")
    rect("ACTIVE", 4.0, -10.0, end - 4.0, 14.0)               # mesa
    rect("ACTIVE", gc - 1.0, -14.0, gc + 1.0, -10.0)          # neck to the body pad
    rect("ACTIVE", gc - 6.0, -30.0, gc + 6.0, -14.0)          # body pad
    rect("GATE", g0, -14.0, g1, 18.0)
    rect("GATE", gc - 10.0, 18.0, gc + 10.0, 30.0)            # gate pad
    rect("GATE", gc - 12.0, -16.0, gc + 12.0, -12.0)          # end cap over the neck
    rect(select, 0.0, -14.0, end, 18.0)
    rect(other, gc - 10.0, -34.0, gc + 10.0, -14.0)
    fingers = (4.0, 20.0, length + 36.0, length + 52.0)
    for x in fingers:
        rect("METAL", x, -10.0, x + 12.0, 14.0)
        for y in (-2.0, 6.0):
            rect("CONTACT", x + 4.0, y, x + 8.0, y + 4.0)
    for dx in (-6.0, 2.0):
        rect("CONTACT", gc + dx, 22.0, gc + dx + 4.0, 26.0)
    rect("CONTACT", gc - 2.0, -26.0, gc + 2.0, -22.0)
    rect("METAL", gc - 10.0, 18.0, gc + 10.0, 30.0)
    rect("METAL", gc - 6.0, -30.0, gc + 6.0, -14.0)
    for text, x in zip(("source", "source_k", "drain_k", "drain"), fingers):
        cell.add(gdstk.Label(text, (x + 6.0, 0.0), layer=LAYERS["METAL"]))
    cell.add(gdstk.Label("gate", (gc, 0.0), layer=LAYERS["GATE"]))
    return cell, end


def main():
    import gdstk

    library = gdstk.Library("SIOG_TFT", unit=1e-6, precision=1e-9)
    devices = {}
    for kind in ("n", "p"):
        for length in LENGTHS:
            name = f"{kind}fet_l{length:g}"
            cell, end = device(name.upper(), kind, length)
            library.add(cell)
            what = "Inversion-mode NFET" if kind == "n" else "Accumulation-mode PFET"
            devices[name] = {"cell": cell.name, "cut": [[0, 0], [end, 0]],
                             "type": "nmos" if kind == "n" else "pmos",
                             "gate_length_um": length, "width_um": WIDTH, "genius": f"{kind}fet.inp",
                             "description": f"{what}, W/L = {WIDTH:g}/{length:g} µm"
                                            + (" (the measured test device)" if length == MEASURED else "")}
    library.write_gds(HERE / "rit_siog_tft.gds")
    (HERE / "devices.json").write_text(json.dumps(
        {"gds": "rit_siog_tft.gds", "layers": {k: f"{v}/0" for k, v in LAYERS.items()},
         "default_devices": ["nfet_l12", "pfet_l12"], "devices": devices},
        indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
