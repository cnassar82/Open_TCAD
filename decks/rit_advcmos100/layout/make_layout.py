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
  NSEL_S 7/1, NSEL_D 7/2,   the same windows cut at the gate centre into the source and the drain half: not masks of
  PSEL_S 8/1, PSEL_D 8/2    the process but a simulation aid. RIT simulates half a transistor and mirrors it, so on both
                            sides the tilted beam points at the gate; process.in implants each half from its own side
  CONTACT 9/0               contact cuts through the TEOS (slide 23); text labels source, drain
  METAL1 10/0               aluminum (slides 24-25)
"""
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
LAYERS = {'NWELL': (1, 0), 'PWELL': (2, 0), 'POLY': (4, 0), 'NSELECT': (7, 0), 'NSEL_S': (7, 1), 'NSEL_D': (7, 2),
          'PSELECT': (8, 0), 'PSEL_S': (8, 1), 'PSEL_D': (8, 2), 'CONTACT': (9, 0), 'METAL1': (10, 0)}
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
    number, datatype = LAYERS[layer]
    cell.add(gdstk.rectangle((lo, -half), (hi, half), layer=number, datatype=datatype))


def device(name, kind, lpoly):
    import gdstk
    cell = gdstk.Cell(name)
    gate = (GATE_LO, round(GATE_LO + lpoly, 4))
    drain = (round(gate[1] + DRAIN_CONTACT_GAP, 4), round(gate[1] + DRAIN_CONTACT_GAP + DRAIN_CONTACT, 4))
    end = round(drain[1] + DRAIN_END, 4)
    well, select, tap_select = (('PWELL', 'NSELECT', 'PSELECT') if kind == 'nmos'
                                else ('NWELL', 'PSELECT', 'NSELECT'))
    rect(cell, well, -2.0, end + 2.0, HALF_W + 2.0)          # the cut lies inside one well
    cell.add(gdstk.rectangle((gate[0], -HALF_W - 0.3), (gate[1], HALF_W + 0.3), layer=LAYERS['POLY'][0]))
    cell.add(gdstk.Label('gate', ((gate[0] + gate[1]) / 2, 0), layer=LAYERS['POLY'][0]))
    rect(cell, select, TAP, end + 0.5)                       # source, drain and gate are open
    rect(cell, tap_select, -0.5, TAP)                        # the opposite implant on the well tap
    half = {'NSELECT': 'NSEL', 'PSELECT': 'PSEL'}
    centre = round((gate[0] + gate[1]) / 2, 4)
    rect(cell, half[select] + '_S', TAP, centre)
    rect(cell, half[select] + '_D', centre, end + 0.5)
    rect(cell, half[tap_select] + '_S', -0.5, TAP)
    for label, (lo, hi) in (('source', CONTACT_SOURCE), ('drain', drain)):
        rect(cell, 'CONTACT', lo, hi, HALF_W - 0.5)
        cell.add(gdstk.Label(label, ((lo + hi) / 2, 0), layer=LAYERS['CONTACT'][0]))
        rect(cell, 'METAL1', lo - 0.05, hi + 0.05, HALF_W - 0.3)
    return cell, gate, end


def main():
    import gdstk
    library = gdstk.Library('ADVCMOS100', unit=1e-6, precision=1e-10)   # the gate centre lies on half a nanometre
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
        {'gds': 'rit_advcmos100.gds', 'layers': {k: f'{n}/{d}' for k, (n, d) in LAYERS.items()},
         'default_devices': ['nmos', 'pmos'], 'devices': devices}, indent=2) + '\n')


if __name__ == '__main__':
    main()
