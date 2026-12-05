#!/usr/bin/env python3
"""Draw the AdvCmos2014 test devices as GDS cells for the mask-driven process deck.

The geometry is the assumed 2D layout the decks used before masks were
introduced (see ../README.md, "Layout"). Each cell is a transistor of
width 10 um (y) cut along y = 0 from x = 0 to x = 9.5 um. Writes
advcmos2014.gds and devices.json next to this script; needs gdstk.

Layers (layer/datatype; drawn shapes are what the mask defines):
  NWELL 1/0, PWELL 2/0      well implant (and Vt adjust) windows
  ACTIVE 3/0                active area (nitride kept), field elsewhere
  POLY 4/0                  gate poly
  NLDD 5/0, PLDD 6/0        LDD implant windows
  NSELECT 7/0, PSELECT 8/0  N+ / P+ source-drain implant windows
  CONTACT 9/0               contact cuts; text labels body/source/gate/drain
  METAL1 10/0               metal 1
"""
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
LAYERS = {'NWELL': 1, 'PWELL': 2, 'ACTIVE': 3, 'POLY': 4, 'NLDD': 5, 'PLDD': 6,
          'NSELECT': 7, 'PSELECT': 8, 'CONTACT': 9, 'METAL1': 10}
WIDTH = 9.5          # cut length (um)
HALF_W = 5.0         # half the device width in y (um)
BODY = (.3, 1.5)     # body-contact active; 1.2 um (a 0.8 um window fills with spacer nitride)
DEVICE = (1.9, 8.5)  # transistor active; wide so the field oxide does not dilute the wells
GATE_CENTER = 5.0
CONTACTS = {'body': (.6, 1.2), 'source': (3.6, 4.2), 'gate': (4.85, 5.15), 'drain': (5.8, 6.4)}
METAL = [(.3, 1.55), (2.0, 4.45), (4.6, 5.4), (5.55, 8.5)]
# Drawn poly lengths: 0.5 um (PDF p.4 Lmin), 0.40 um (as etched), 0.35 um (after re-ox).
LENGTHS = {'': .5, '_l040': .40, '_l035': .35}


def rect(cell, layer, lo, hi, half=HALF_W):
    import gdstk
    cell.add(gdstk.rectangle((lo, -half), (hi, half), layer=LAYERS[layer]))


def device(name, kind, lpoly):
    import gdstk
    cell = gdstk.Cell(name)
    well = 'NWELL' if kind == 'pmos' else 'PWELL'
    rect(cell, well, -2.0, WIDTH + 2.0, HALF_W + 2.0)   # the cut lies inside one well
    for lo, hi in (BODY, DEVICE):
        rect(cell, 'ACTIVE', lo, hi)
    gate = (round(GATE_CENTER - lpoly / 2, 4), round(GATE_CENTER + lpoly / 2, 4))
    cell.add(gdstk.rectangle((gate[0], -HALF_W - .5), (gate[1], HALF_W + .5), layer=LAYERS['POLY']))
    ldd, select, body_select = (('NLDD', 'NSELECT', 'PSELECT') if kind == 'nmos'
                                else ('PLDD', 'PSELECT', 'NSELECT'))
    rect(cell, ldd, *DEVICE)
    rect(cell, select, *DEVICE)          # gate is open: n+ poly NMOS, p+ poly PMOS
    rect(cell, body_select, *BODY)       # opposite implant on the body contact
    for label, (lo, hi) in CONTACTS.items():
        rect(cell, 'CONTACT', lo, hi, 1.0)
        cell.add(gdstk.Label(label, ((lo + hi) / 2, 0), layer=LAYERS['CONTACT']))
    for lo, hi in METAL:
        rect(cell, 'METAL1', lo, hi)
    return cell, gate


def main():
    import gdstk
    library = gdstk.Library('ADVCMOS2014', unit=1e-6, precision=1e-9)
    devices = {}
    for suffix, lpoly in LENGTHS.items():
        for kind in ('nmos', 'pmos'):
            cell, gate = device(f'{kind.upper()}{suffix.upper()}', kind, lpoly)
            library.add(cell)
            devices[kind + suffix] = {'cell': cell.name, 'cut': [[0, 0], [WIDTH, 0]],
                                      'description': f'{kind.upper()}, drawn poly {lpoly:g} um',
                                      'type': kind, 'gate_length_um': lpoly,
                                      # gate work function: n+ poly 4.17 eV (the project default), p+ poly
                                      # 5.29 eV for the PMOS of this dual-poly flow (PDF p.88-92)
                                      **({'genius': {'gate_wf': 5.29}} if kind == 'pmos' else {})}
    library.write_gds(HERE / 'advcmos2014.gds')
    (HERE / 'devices.json').write_text(json.dumps(
        {'gds': 'advcmos2014.gds', 'layers': {k: f'{v}/0' for k, v in LAYERS.items()},
         'devices': devices}, indent=2) + '\n')


if __name__ == '__main__':
    main()
