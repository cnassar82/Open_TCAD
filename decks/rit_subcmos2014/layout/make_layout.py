#!/usr/bin/env python3
"""Layout of the RIT SubCmos2014 test transistors: writes rit_subcmos2014.gds and devices.json.

The cut keeps the John Galt test-chip contact-to-gate spacing (CMOSTestingJohnGalt1.pdf p.22, the
same artwork as CMOSTestchip2009.pdf slide 26): the source and drain contact edges sit 4 µm from
the gate edge, so the cut carries the full 4 µm of n+ (p+) sheet resistance on each side. To keep
the 2D mesh compact and fast, the outer contact width is trimmed to 2 µm (current crowds at the
inner contact edge), active overlap to 0.5 µm, field margin to 1 µm, and the body contact is placed
on the wafer backside (Label=backside in the Genius decks) instead of a separate lateral island.
The real gate contact sits on the poly outside the active area; a 2D cut needs it on the gate, so
the cut carries a gate contact and metal over the poly (the poly is the electrode either way).
Layers (GDS layer/datatype 0) follow the RIT AdvCmos layout of this release where they mean the
same thing: NWELL 1, ACTIVE 3, POLY 4, NLDD 5, PLDD 6, NSELECT 7, PSELECT 8, CONTACT 9 (text labels
source/gate/drain), METAL1 10, and CHSTOP 11 (the p-field channel-stop implant, open over the field
oxide of the p-well only).
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAYERS = {"NWELL": 1, "ACTIVE": 3, "POLY": 4, "NLDD": 5, "PLDD": 6, "NSELECT": 7, "PSELECT": 8,
          "CONTACT": 9, "METAL1": 10, "CHSTOP": 11}
HALF = 5.0          # drawn height of the shapes (µm); the cut runs along y = 0
# Compact John Galt cut (µm): exact 4 µm contact-to-gate spacing, backside body contact
CONTACT = 2.0       # trimmed contact cut (current crowds at the inner edge)
CONTACT_GATE = 4.0  # contact edge to gate edge (John Galt artwork, p.22)
OVERLAP = 0.5       # active and metal beyond the contact
FIELD = 1.0         # field oxide margin outside active on each side
GATE_X = 8.5        # gate centre for every length: the deck's checks sample the channel there
CUT = 17.0
LENGTHS = {"": 1.0, "_l2": 2.0}      # drawn gate lengths: 1 µm (the slides' minimum) and 2 µm (John Galt)


def device(name, kind, length):
    import gdstk

    cell = gdstk.Cell(name)

    def rect(layer, lo, hi):
        cell.add(gdstk.rectangle((lo, -HALF), (hi, HALF), layer=LAYERS[layer]))

    gate_lo, gate_hi = GATE_X - length / 2, GATE_X + length / 2
    source = (gate_lo - CONTACT_GATE - CONTACT, gate_lo - CONTACT_GATE)
    drain = (gate_hi + CONTACT_GATE, gate_hi + CONTACT_GATE + CONTACT)
    active = (source[0] - OVERLAP, drain[1] + OVERLAP)
    if kind == "pmos":
        rect("NWELL", -1.0, CUT + 1.0)
    rect("ACTIVE", *active)                  # device active
    if kind == "nmos":                       # channel stop under the p-well field oxide
        for lo, hi in ((-1.0, active[0]), (active[1], CUT + 1.0)):
            rect("CHSTOP", lo, hi)
    rect("POLY", gate_lo, gate_hi)
    device_ldd, device_select = (("NLDD", "NSELECT") if kind == "nmos" else ("PLDD", "PSELECT"))
    rect(device_ldd, *active)
    rect(device_select, *active)
    contacts = {"source": source, "gate": (gate_lo + 0.05, gate_hi - 0.05), "drain": drain}
    for text, (lo, hi) in contacts.items():
        rect("CONTACT", lo, hi)
        cell.add(gdstk.Label(text, ((lo + hi) / 2, 0.0), layer=LAYERS["CONTACT"]))
    for lo, hi in ((source[0] - OVERLAP, source[1] + OVERLAP), (gate_lo - 0.25, gate_hi + 0.25),
                   (drain[0] - OVERLAP, drain[1] + OVERLAP)):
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
         "default_devices": ["nmos_l2", "pmos_l2"], "devices": devices},
        indent=2) + "\n")


if __name__ == "__main__":
    main()
