#!/usr/bin/env python3
"""Draw the RIT 100 nm Advanced CMOS test transistors as GDS cells for the mask-driven process deck.

The source (process_flows/RIT/100nm-cmos/RIT_100nm_AdvCmosProcessSimulation.pdf) simulates the NMOS and the PMOS as
two separate 2D structures, without lithography and without field oxide (slide 2). These cells give the
mask deck the same transistors: one well per cell, no ACTIVE/field layer, a 125 nm drawn poly gate
(slide 11; 100 nm after the poly re-oxidation, slide 12), source and drain contacts through the TEOS,
and the well tap butted against the source so the silicide ties body and source (the 2D cut has no
separate body terminal). The cut runs along y = 0. Writes rit_advcmos100.gds and devices.json next to this
script; needs gdstk.

Layers (layer/datatype; drawn shapes are what the mask defines):
  NWELL 1/0, PWELL 2/0      well and retrograde-well implant windows (slides 5, 7)
  POLY 4/0                  gate poly; text label "gate"
  NSELECT 7/0, PSELECT 8/0  extension and source/drain implant windows (slides 13, 16)
  CONTACT 9/0               contact cuts through the TEOS (slide 23); text labels source, drain
  METAL1 10/0               aluminum (slides 24-25)
"""
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
LAYERS = {'NWELL': 1, 'PWELL': 2, 'POLY': 4, 'NSELECT': 7, 'PSELECT': 8, 'CONTACT': 9, 'METAL1': 10}
HALF_W = 2.0          # half the transistor width in y (um); the 2D cut is per um of width
TAP = 0.4             # well tap 0 .. 0.4 um, butted against the source
GATE_LO = 1.2         # source side gate edge (um): 0.8 um of source for the contact and the spacer
CONTACT_SOURCE = (0.1, 0.7)
DRAIN_CONTACT_GAP = 0.45   # gate edge to drain contact (the 0.15 um nitride spacer + 0.3 um)
DRAIN_CONTACT = 0.4        # drain contact width
DRAIN_END = 0.15           # drain contact to the cell end
# Drawn poly lengths (um): 0.125 (slide 11, the simulated device) and 1.0 (long channel).
LENGTHS = {'': 0.125, '_l1': 1.0}


def rect(cell, layer, lo, hi, half=HALF_W):
    import gdstk
    cell.add(gdstk.rectangle((lo, -half), (hi, half), layer=LAYERS[layer]))


def device(name, kind, lpoly):
    import gdstk
    cell = gdstk.Cell(name)
    gate = (GATE_LO, round(GATE_LO + lpoly, 4))
    drain = (round(gate[1] + DRAIN_CONTACT_GAP, 4), round(gate[1] + DRAIN_CONTACT_GAP + DRAIN_CONTACT, 4))
    end = round(drain[1] + DRAIN_END, 4)
    well, select, tap_select = (('PWELL', 'NSELECT', 'PSELECT') if kind == 'nmos'
                                else ('NWELL', 'PSELECT', 'NSELECT'))
    rect(cell, well, -2.0, end + 2.0, HALF_W + 2.0)          # the cut lies inside one well
    cell.add(gdstk.rectangle((gate[0], -HALF_W - 0.3), (gate[1], HALF_W + 0.3), layer=LAYERS['POLY']))
    cell.add(gdstk.Label('gate', ((gate[0] + gate[1]) / 2, 0), layer=LAYERS['POLY']))
    rect(cell, select, TAP, end + 0.5)                       # source, drain and gate are open
    rect(cell, tap_select, -0.5, TAP)                        # the opposite implant on the well tap
    for label, (lo, hi) in (('source', CONTACT_SOURCE), ('drain', drain)):
        rect(cell, 'CONTACT', lo, hi, HALF_W - 0.5)
        cell.add(gdstk.Label(label, ((lo + hi) / 2, 0), layer=LAYERS['CONTACT']))
        rect(cell, 'METAL1', lo - 0.05, hi + 0.05, HALF_W - 0.3)
    return cell, gate, end


def main():
    import gdstk
    library = gdstk.Library('ADVCMOS100', unit=1e-6, precision=1e-9)
    devices = {}
    for suffix, lpoly in LENGTHS.items():
        for kind in ('nmos', 'pmos'):
            cell, gate, end = device(f'{kind.upper()}{suffix.upper()}', kind, lpoly)
            library.add(cell)
            devices[kind + suffix] = {'cell': cell.name, 'cut': [[0, 0], [end, 0]],
                                      'description': f'{kind.upper()}, drawn poly {lpoly:g} um',
                                      'type': kind, 'gate_length_um': lpoly,
                                      'genius': f'{kind}.inp'}
    library.write_gds(HERE / 'rit_advcmos100.gds')
    (HERE / 'devices.json').write_text(json.dumps(
        {'gds': 'rit_advcmos100.gds', 'layers': {k: f'{v}/0' for k, v in LAYERS.items()},
         'default_devices': ['nmos', 'pmos'], 'devices': devices}, indent=2) + '\n')


if __name__ == '__main__':
    main()
