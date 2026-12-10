#!/usr/bin/env python3
"""Layout of the RIT SubCmos2014 test transistors: writes rit_subcmos2014.gds and devices.json.

The 2D cross-section is the one the earlier per-device decks used (the slides give no artwork):
a 10 µm cut with a body-contact island (0.5–2 µm), the device active area (3–9 µm), a gate
centred at 6 µm, four contacts and four metal islands. Layers (GDS layer/datatype 0) follow the
RIT AdvCmos layout of this release where they mean the same thing: NWELL 1, ACTIVE 3, POLY 4,
NLDD 5, PLDD 6, NSELECT 7, PSELECT 8, CONTACT 9 (text labels body/source/gate/drain), METAL1 10,
and CHSTOP 11 (the p-field channel-stop implant, open over the field oxide of the p-well only).
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAYERS = {"NWELL": 1, "ACTIVE": 3, "POLY": 4, "NLDD": 5, "PLDD": 6, "NSELECT": 7, "PSELECT": 8,
          "CONTACT": 9, "METAL1": 10, "CHSTOP": 11}
CUT = 10.0
HALF = 5.0          # drawn height of the shapes (µm); the cut runs along y = 0
LENGTHS = {"": 1.0, "_l2": 2.0}      # drawn gate lengths: 1 µm (the slides' minimum) and 2 µm


def device(name, kind, length):
    import gdstk

    cell = gdstk.Cell(name)

    def rect(layer, lo, hi):
        cell.add(gdstk.rectangle((lo, -HALF), (hi, HALF), layer=LAYERS[layer]))

    gate_lo, gate_hi = 6.0 - length / 2, 6.0 + length / 2
    if kind == "pmos":
        rect("NWELL", -1.0, CUT + 1.0)
    rect("ACTIVE", 0.5, 2.0)                 # body-contact island
    rect("ACTIVE", 3.0, 9.0)                 # device active
    if kind == "nmos":                        # channel stop under the p-well field oxide
        for lo, hi in ((-1.0, 0.5), (2.0, 3.0), (9.0, CUT + 1.0)):
            rect("CHSTOP", lo, hi)
    rect("POLY", gate_lo, gate_hi)
    device_ldd, body_select, device_select = (("NLDD", "PSELECT", "NSELECT") if kind == "nmos"
                                              else ("PLDD", "NSELECT", "PSELECT"))
    rect(device_ldd, 3.0, 9.0)
    rect(device_select, 3.0, 9.0)
    rect(body_select, 0.5, 2.0)
    contacts = {"body": (0.75, 1.75), "source": (3.75, 4.75), "gate": (gate_lo + 0.05, gate_hi - 0.05),
                "drain": (7.25, 8.25)}
    for text, (lo, hi) in contacts.items():
        rect("CONTACT", lo, hi)
        cell.add(gdstk.Label(text, ((lo + hi) / 2, 0.0), layer=LAYERS["CONTACT"]))
    for lo, hi in ((0.5, 2.0), (3.4, gate_lo - 0.5), (gate_lo - 0.25, gate_hi + 0.25), (gate_hi + 0.5, 8.8)):
        rect("METAL1", lo, hi)
    return cell


def main():
    import gdstk

    library = gdstk.Library("SUBCMOS2014", unit=1e-6, precision=1e-9)
    devices = {}
    for suffix, length in LENGTHS.items():
        for kind in ("nmos", "pmos"):
            cell = device(f"{kind.upper()}{suffix.upper()}", kind, length)
            library.add(cell)
            devices[kind + suffix] = {"cell": cell.name, "cut": [[0, 0], [CUT, 0]], "type": kind,
                                      "gate_length_um": length, "genius": f"{kind}.inp",
                                      "description": f"{kind.upper()}, n+ poly gate, drawn length {length:g} µm"}
    library.write_gds(HERE / "rit_subcmos2014.gds")
    (HERE / "devices.json").write_text(json.dumps(
        {"gds": "rit_subcmos2014.gds", "layers": {k: f"{v}/0" for k, v in LAYERS.items()},
         "default_devices": ["nmos", "pmos"], "devices": devices},
        indent=2) + "\n")


if __name__ == "__main__":
    main()
