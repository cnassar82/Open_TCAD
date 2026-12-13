#!/usr/bin/env python3
"""Layout of the RIT metal-gate PMOS (PMOS150) test transistors: writes rit_pmos150.gds and devices.json.

Mask layers follow the RIT CAD short course (SHORT_CAD_PMOS150.pdf p.54): 1 Diffusion, 2 Oxide (the
thin gate-oxide region), 3 Contact (dark field: drawn shapes are openings) and 4 Metal (clear field:
drawn shapes stay metal). The test chip's measured device is 200 µm wide and 20 µm long (PMOS150.pdf
p.76); the 10 µm and 40 µm devices share every other dimension. The cross-section follows the
original hand-drawn deck: 50 µm diffusions, 10 µm gate-oxide overlap of each diffusion, 10 µm
contacts, 10 µm metal gaps either side of the gate. Text labels on the metal name the contacts.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAYERS = {"DIFF": 1, "OXIDE": 2, "CONTACT": 3, "METAL": 4}
WIDTH = 200.0                 # drawn transistor width (µm)
LENGTHS = {"pmos_l20": 20.0, "pmos_l10": 10.0, "pmos_l40": 40.0}


def device(name, length):
    import gdstk

    cell = gdstk.Cell(name)
    half = WIDTH / 2
    end = length + 130.0

    def rect(layer, lo, hi, margin=0.0):
        cell.add(gdstk.rectangle((lo, -half - margin), (hi, half + margin), layer=LAYERS[layer]))

    rect("DIFF", 10.0, 60.0)
    rect("DIFF", 60.0 + length, 110.0 + length)
    rect("OXIDE", 50.0, 70.0 + length, margin=10.0)
    rect("CONTACT", 20.0, 30.0, margin=-10.0)
    rect("CONTACT", 90.0 + length, 99.5 + length, margin=-10.0)
    rect("METAL", 0.0, 50.0, margin=5.0)
    rect("METAL", 60.0, 60.0 + length, margin=15.0)
    rect("METAL", 70.0 + length, end, margin=5.0)
    for text, x in (("source", 25.0), ("gate", 60.0 + length / 2), ("drain", 95.0 + length)):
        cell.add(gdstk.Label(text, (x, 0.0), layer=LAYERS["METAL"]))
    return cell, end


def main():
    import gdstk

    library = gdstk.Library("RIT_PMOS150", unit=1e-6, precision=1e-9)
    devices = {}
    for name, length in LENGTHS.items():
        cell, end = device(name.upper(), length)
        library.add(cell)
        devices[name] = {"cell": cell.name, "cut": [[0, 0], [end, 0]], "type": "pmos",
                         "gate_length_um": length, "width_um": WIDTH, "genius": "pmos.inp",
                         "description": f"Metal-gate PMOS, W/L = {WIDTH:g}/{length:g} µm"
                                        + (" (the measured test device)" if length == 20 else "")}
    library.write_gds(HERE / "rit_pmos150.gds")
    (HERE / "devices.json").write_text(json.dumps(
        {"gds": "rit_pmos150.gds", "layers": {k: f"{v}/0" for k, v in LAYERS.items()},
         "default_devices": list(devices), "devices": devices},
        indent=2) + "\n")


if __name__ == "__main__":
    main()
