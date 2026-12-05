#!/usr/bin/env python3
"""Layout of the UCB CMOS161 test devices: writes ucbcmos161.gds and devices.json.

Transistor cross-sections follow the masks of UCB's own TSUPREM4 deck (Baseline Report IV, App. C):
field oxide either side of a 5.55 µm active area, the gate 2.55 µm from the left active edge, source
and drain contacts at the middle of the silicided diffusions. Gate lengths 0.4 µm (the Table 8 /
Fig. 11-17 device, W = 2.5 µm), 1 and 2 µm (Fig. 18). Two more cells give the 1D columns of the
report's test structures: the middle of the 100 × 100 µm gate capacitor (Fig. 10 C-V) and of a
source/drain area (Figs. 6-7 SRP). Layers (GDS layer/datatype 0) as the other examples: NWELL 1,
PWELL 2, ACTIVE 3, POLY 4, NLDD 5, PLDD 6, NSELECT 7, PSELECT 8, CONTACT 9 (text labels only: the
simulated flow ends at the silicide, and the device simulation contacts the silicide under them),
PFIELD 11 (the p-well field implant).
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAYERS = {"NWELL": 1, "PWELL": 2, "ACTIVE": 3, "POLY": 4, "NLDD": 5, "PLDD": 6, "NSELECT": 7, "PSELECT": 8,
          "CONTACT": 9, "PFIELD": 11}
HALF = 5.0
# Table 8 contact resistance (M1-diffusion, on W = 2.5 µm) as ohm x µm of width; 2φF = 2 kT/q ln(N/ni)
# with the Table 8 substrate doping, for γ at |Vsb| = 1-3 V.
DEVICE = {"nmos": {"contact_res": 198, "two_phi_f": 0.714}, "pmos": {"contact_res": 40, "two_phi_f": 0.750}}


def rect(cell, layer, lo, hi):
    import gdstk
    cell.add(gdstk.rectangle((lo, -HALF), (hi, HALF), layer=LAYERS[layer]))


def label(cell, text, x):
    import gdstk
    cell.add(gdstk.Label(text, (x, 0.0), layer=LAYERS["CONTACT"]))


def doping_layers(cell, kind, lo, hi):
    well, ldd, select = ("PWELL", "NLDD", "NSELECT") if kind == "nmos" else ("NWELL", "PLDD", "PSELECT")
    rect(cell, well, lo - 1, hi + 1)
    rect(cell, ldd, lo - 1, hi + 1)
    rect(cell, select, lo - 1, hi + 1)


def transistor(name, kind, length):
    import gdstk
    cell = gdstk.Cell(name)
    gate_lo, gate_hi = 4.05, 4.05 + length
    active_hi = gate_hi + 2.6
    end = active_hi + 1.5
    doping_layers(cell, kind, 0, end)
    rect(cell, "ACTIVE", 1.5, active_hi)
    if kind == "nmos":
        rect(cell, "PFIELD", -1.0, 1.5)
        rect(cell, "PFIELD", active_hi, end + 1)
    rect(cell, "POLY", gate_lo, gate_hi)
    for text, x in (("source", 2.75), ("gate", (gate_lo + gate_hi) / 2), ("drain", gate_hi + 1.3)):
        rect(cell, "CONTACT", x - 0.05, x + 0.05)
        label(cell, text, x)
    return cell, end


def column(name, kind, gate):
    """A 1 µm 1D column: the middle of the gate capacitor (gate) or of a source/drain area."""
    import gdstk
    cell = gdstk.Cell(name)
    doping_layers(cell, kind, 0, 1)
    rect(cell, "ACTIVE", -1, 2)
    if gate:
        rect(cell, "POLY", -1, 2)
        rect(cell, "CONTACT", 0.45, 0.55)
        label(cell, "gate", 0.5)
    return cell


def main():
    import gdstk
    library = gdstk.Library("UCBCMOS161", unit=1e-6, precision=1e-9)
    devices = {}
    for kind in ("nmos", "pmos"):
        for length, suffix in ((0.4, "l04"), (1.0, "l1"), (2.0, "l2")):
            cell, end = transistor(f"{kind.upper()}_{suffix.upper()}", kind, length)
            library.add(cell)
            devices[f"{kind}_{suffix}"] = {
                "cell": cell.name, "cut": [[0, 0], [end, 0]], "type": kind, "gate_length_um": length,
                "description": f"{kind.upper()}, W/L = 2.5/{length:g} µm" + (" (Table 8 device)" if length == 0.4 else ""),
                "genius": {"contact_res": DEVICE[kind]["contact_res"]},
                "tests": ["transfer", "output"],
                # constant-current VT at 0.1 µA × W/L (UCB's criterion), per µm of width
                "test_values": {"transfer": {"phi_b": str(DEVICE[kind]["two_phi_f"]),
                                             "criterion": f"{1e-7 / length:g}"}},
                "contacts": ["source", "drain", "gate", "body"]}
        sd = column(f"{kind.upper()}_SD", kind, gate=False)
        library.add(sd)
        devices[f"{kind}_sd"] = {"cell": sd.name, "cut": [[0, 0], [1, 0]], "type": kind,
                                 "description": f"{kind.upper()} source/drain area (1D column; SRP Figs. 6-7)",
                                 "tests": []}
    cap = column("NMOS_CAP", "nmos", gate=True)
    library.add(cap)
    devices["nmos_cap"] = {"cell": cap.name, "cut": [[0, 0], [1, 0]], "type": "nmos",
                           "description": "Middle of the 100 × 100 µm NMOS gate capacitor (1D column; C-V Fig. 10)",
                           "tests": ["cv"], "contacts": ["gate", "body"]}
    library.write_gds(HERE / "ucbcmos161.gds")
    (HERE / "devices.json").write_text(json.dumps(
        {"gds": "ucbcmos161.gds", "layers": {k: f"{v}/0" for k, v in LAYERS.items()}, "devices": devices},
        indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
