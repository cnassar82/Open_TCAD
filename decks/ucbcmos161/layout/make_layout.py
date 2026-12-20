#!/usr/bin/env python3
"""Layout of the UCB CMOS161 test devices: writes ucbcmos161.gds and devices.json.

Transistor cross-sections follow the masks of UCB's own TSUPREM4 deck (Baseline Report IV, App. C):
field oxide either side of a 5.55 µm active area, the gate 2.55 µm from the left active edge, source
and drain contacts at the middle of the silicided diffusions. Gate lengths 0.4 µm (the Table 8 /
Fig. 11-17 device, W = 2.5 µm), 1 and 2 µm (Fig. 18). Two more cells give the 1D columns of the
report's test structures: the middle of the 100 × 100 µm gate capacitor (Fig. 10 C-V) and of a
source/drain area (Figs. 6-7 SRP). Layers (GDS layer/datatype 0; KLayout styles in ucbcmos161.lyp) as the other examples: NWELL 1,
PWELL 2, ACTIVE 3, POLY 4, NLDD 5, PLDD 6, NSELECT 7, PSELECT 8, CONTACT 9 (text labels only: the
simulated flow ends at the silicide, and the device simulation contacts the silicide under them),
PFIELD 11 (the p-well field implant).

Seen from above (KLayout), each transistor is drawn as built: W = 2.5 µm active (Table 8, Fig. 18), the
1.2 µm source/drain contacts of UCB's TSUPREM4 contact etch (App. C step 18: 0.65-0.7 µm inside the
active and from the gate; their centers are the cut's source/drain labels), and the poly gate extended
1.4 µm past the active (rule C.3) on one side and on the other to a contact pad 0.4 µm from the active
(C.4) that encloses its 1.2 µm contact by 0.6 µm (E.1, E.3). The simulation sees only the cut along
y = 0: the contact layer is never etched (the flow ends at the silicide), and only the centers of the
labels matter (the gate label is on POLY, so it names the gate under the cut, not the pad's contact).
The top cell UCBCMOS161 places every device cell side by side (NMOS row, PMOS row) with its device name
on layer 63/0, for viewing only: each device names its own cell, and 63/0 is not a deck mask.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAYERS = {"NWELL": 1, "PWELL": 2, "ACTIVE": 3, "POLY": 4, "NLDD": 5, "PLDD": 6, "NSELECT": 7, "PSELECT": 8,
          "CONTACT": 9, "PFIELD": 11}
# KLayout display style of each layer (ucbcmos161.lyp): colour, stipple, frame line, title. Wells and
# implant masks are outlines or light hatches, so ACTIVE, POLY and the contact labels stay visible.
STYLE = {
    "NWELL": ("#3c9f5a", "I9", "C0", "n-well"),
    "PWELL": ("#c08a2c", "I5", "C0", "p-well"),
    "ACTIVE": ("#33cc66", "I4", "C0", "active area (LOCOS opening)"),
    "POLY": ("#ff3030", "I10", "C0", "poly gate (gate label)"),
    "NLDD": ("#ff9a1a", "I1", "C2", "n LDD implant"),
    "PLDD": ("#c070ff", "I1", "C2", "p LDD implant"),
    "NSELECT": ("#ffd400", "I1", "C3", "n+ source/drain select"),
    "PSELECT": ("#ff66c4", "I1", "C3", "p+ source/drain select"),
    "CONTACT": ("#d0d0d0", "I12", "C0", "contact (not simulated; source/drain labels)"),
    "PFIELD": ("#2eb8ff", "I3", "C1", "p-well field implant"),
}
TEXT = (63, "#ffffff", "device names (display only)")   # layer, colour, title in ucbcmos161.lyp
HALF = 5.0
WIDTH = 2.5           # drawn channel width of every transistor (µm)
CONTACT_SIZE = 1.2    # contact openings (App. C step 18, rule E.1)
POLY_EXTENSION = 1.4  # gate extension out of active (C.3)
POLY_TO_ACTIVE = 0.4  # poly pad to active (C.4)
POLY_ENCLOSURE = 0.6  # poly overlap of a contact (E.3)
# Table 8 contact resistance (M1-diffusion, on W = 2.5 µm) as ohm x µm of width; 2φF = 2 kT/q ln(N/ni)
# with the Table 8 substrate doping, for γ at |Vsb| = 1-3 V.
DEVICE = {"nmos": {"contact_res": 198, "two_phi_f": 0.714}, "pmos": {"contact_res": 40, "two_phi_f": 0.750}}


def write_lyp(path):
    """KLayout layer properties for the GDS layers (open the GDS, then File → Load Layer Properties)."""
    entries = []
    styles = [(name, number, *STYLE[name]) for name, number in LAYERS.items()]
    for name, number, color, pattern, line, title in styles + [("TEXT", TEXT[0], TEXT[1], "I1", "C0", TEXT[2])]:
        entries.append(f""" <properties>
  <frame-color>{color}</frame-color>
  <fill-color>{color}</fill-color>
  <frame-brightness>0</frame-brightness>
  <fill-brightness>0</fill-brightness>
  <dither-pattern>{pattern}</dither-pattern>
  <line-style>{line}</line-style>
  <valid>true</valid>
  <visible>true</visible>
  <transparent>false</transparent>
  <width>{2 if pattern == "I1" else 1}</width>
  <marked>false</marked>
  <xfill>false</xfill>
  <animation>0</animation>
  <name>{name} {number}/0 · {title}</name>
  <source>{number}/0@1</source>
 </properties>""")
    path.write_text('<?xml version="1.0" encoding="utf-8"?>\n<layer-properties>\n' + "\n".join(entries)
                    + "\n <name/>\n</layer-properties>\n", encoding="utf-8")


def rect(cell, layer, lo, hi, bottom=-HALF, top=HALF):
    import gdstk
    cell.add(gdstk.rectangle((lo, bottom), (hi, top), layer=LAYERS[layer]))


def contact(cell, x, y=0.0):
    rect(cell, "CONTACT", x - CONTACT_SIZE / 2, x + CONTACT_SIZE / 2, y - CONTACT_SIZE / 2, y + CONTACT_SIZE / 2)


def label(cell, text, x, layer="CONTACT"):
    """A text on the cut (y = 0): its layer's interval there names the electrode (only its center counts)."""
    import gdstk
    cell.add(gdstk.Label(text, (x, 0.0), layer=LAYERS[layer]))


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
    gate_x = (gate_lo + gate_hi) / 2
    doping_layers(cell, kind, 0, end)
    active = gdstk.rectangle((1.5, -WIDTH / 2), (active_hi, WIDTH / 2))
    rect(cell, "ACTIVE", 1.5, active_hi, -WIDTH / 2, WIDTH / 2)
    if kind == "nmos":   # the field implant: everywhere but the active area
        cell.add(*gdstk.boolean(gdstk.rectangle((-1.0, -HALF), (end + 1, HALF)), active, "not",
                                layer=LAYERS["PFIELD"]))
    pad_lo = WIDTH / 2 + POLY_TO_ACTIVE
    pad = CONTACT_SIZE + 2 * POLY_ENCLOSURE
    gate = gdstk.rectangle((gate_lo, -WIDTH / 2 - POLY_EXTENSION), (gate_hi, pad_lo))
    cell.add(*gdstk.boolean(gate, gdstk.rectangle((gate_x - pad / 2, pad_lo), (gate_x + pad / 2, pad_lo + pad)),
                            "or", layer=LAYERS["POLY"]))
    contact(cell, gate_x, pad_lo + pad / 2)
    for text, x in (("source", 2.75), ("drain", gate_hi + 1.3)):
        contact(cell, x)
        label(cell, text, x)
    label(cell, "gate", gate_x, layer="POLY")
    return cell, end


def column(name, kind, gate):
    """A 1 µm 1D column: the middle of the gate capacitor (gate) or of a source/drain area."""
    import gdstk
    cell = gdstk.Cell(name)
    doping_layers(cell, kind, 0, 1)
    rect(cell, "ACTIVE", -1, 2)
    if gate:   # the capacitor's gate contact is at its edge, ~50 µm away: the label is on the poly
        rect(cell, "POLY", -1, 2)
        label(cell, "gate", 0.5, layer="POLY")
    return cell


def overview(library, devices, pitch=14.0):
    """Top cell UCBCMOS161: every device cell, NMOS on the top row and PMOS below, named on layer 63/0."""
    import gdstk
    cells = {cell.name: cell for cell in library.cells}
    top = gdstk.Cell("UCBCMOS161")
    for row, kind in enumerate(("nmos", "pmos")):
        names = [name for name, entry in devices.items() if entry["type"] == kind]
        for column, name in enumerate(names):
            origin = (column * pitch, -row * pitch)
            top.add(gdstk.Reference(cells[devices[name]["cell"]], origin))
            top.add(gdstk.Label(name, (origin[0], origin[1] - HALF - 1.5), anchor="w", magnification=0.4,
                                layer=TEXT[0]))
    return top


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
                "width_um": WIDTH, "description": f"{kind.upper()}, W/L = {WIDTH:g}/{length:g} µm" + (" (Table 8 device)" if length == 0.4 else "")}
                # electrical tests: ../genius/<device>.inp (contact_res, 2φF and the VT criterion
                # 0.1 µA × W/L per µm of width differ by device)
        sd = column(f"{kind.upper()}_SD", kind, gate=False)
        library.add(sd)
        devices[f"{kind}_sd"] = {"cell": sd.name, "point": [0.5, 0.0], "type": kind,
                                 "description": f"{kind.upper()} source/drain area (1D column; SRP Figs. 6-7)"}
    cap = column("NMOS_CAP", "nmos", gate=True)
    library.add(cap)
    devices["nmos_cap"] = {"cell": cap.name, "point": [0.5, 0.0], "type": "nmos",
                           "description": "Middle of the 100 × 100 µm NMOS gate capacitor (1D column; C-V Fig. 10)"}
    library.add(overview(library, devices))
    devices["nmos_l2_zy"] = {
        "cell": "NMOS_L2", "cut": [[5.05, 0.0], [5.05, 2.65]], "type": "nmos",
        "gate_length_um": 2.0, "width_um": WIDTH,
        "description": "Z-Y width cut at mid-channel of NMOS_L2 (Active 0..1.25 µm -> LOCOS + PFIELD + Poly)"}
    devices["nmos_l2_sd_zy"] = {
        "cell": "NMOS_L2", "cut": [[2.75, 0.0], [2.75, 2.65]], "type": "nmos",
        "gate_length_um": 2.0, "width_um": WIDTH,
        "description": "Z-Y width cut through S/D diffusion of NMOS_L2 (Active 0..1.25 µm -> LOCOS + PFIELD)"}
    devices["nmos_l2_25d"] = {
        "cell": "NMOS_L2", "join": {"base": "nmos_l2", "cuts": ["nmos_l2_zy", "nmos_l2_sd_zy"]},
        "type": "nmos", "gate_length_um": 2.0, "width_um": WIDTH,
        "description": "2.5D: NMOS_L2 channel cut extruded into 3D, shaped by gate and S/D width cuts (off by default)",
        "extrude": {"crop_x": [1.5, 8.65]}}
    devices["nmos_l2_3d"] = {
        "cell": "NMOS_L2", "window": [[0.0, -1.85], [10.15, 4.15]], "type": "nmos",
        "gate_length_um": 2.0, "width_um": WIDTH,
        "description": "3D window of NMOS_L2 (process3d, off by default; runs for hours)",
        "mesh3d": {"elements": "hybrid"}}
    library.write_gds(HERE / "ucbcmos161.gds")
    write_lyp(HERE / "ucbcmos161.lyp")
    (HERE / "devices.json").write_text(json.dumps(
        {"gds": "ucbcmos161.gds", "layers": {k: f"{v}/0" for k, v in LAYERS.items()},
         "default_devices": ["nmos_l04", "pmos_l04", "nmos_l1", "pmos_l1", "nmos_l2", "pmos_l2", "nmos_cap", "nmos_sd",
                             "pmos_sd"], "devices": devices},
        indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
