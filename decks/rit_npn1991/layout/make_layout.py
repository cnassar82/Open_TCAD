#!/usr/bin/env python3
"""Draw the RIT 1991 N-well bipolar test transistor as a GDS cell for the mask-driven process deck.

Source: process_flows/RIT/1991-NPN/RIT_1991_NPN_Process'.pdf (A. La Pietra, RIT M.S. thesis, 1991), the
10 um minimum-geometry vertical NPN of Figure 4.3 (pp. 53-55): a 30 um x 30 um emitter, contact space
20 um, the N-well 10 um beyond the base and 50 um beyond it on the collector side, a 30 um x 30 um
emitter-diffusion plug under the collector contact, contact cuts 10 um inside each region.

The thesis's transistor is asymmetric (the emitter at one end of the base, one base contact, one
collector). This cell is its symmetric version, mirrored through the emitter centre (x = 0): a base
contact and a collector on each side of the emitter, so that only the right half is simulated (SUPREM's
and Genius's side boundaries are reflecting). The p guard ring is left out: the substrate contact is
the wafer backside. The cut runs along y = 0 from the mirror plane to 15 um beyond the N-well. Writes
rit_npn1991.gds and devices.json next to this script; needs gdstk.

Layers (layer/datatype; the thesis's ICE layer names):
  NWELL 1/0     N-well window in the first oxide, phosphorus implant
  BASE 2/0      base window (boron planar source)
  EMITTER 3/0   emitter and collector-plug windows (phosphorus planar source)
  CC 4/0        contact cuts; text labels emitter, base, collector (right half)
  METAL 5/0     aluminum
"""
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
LAYERS = {'NWELL': 1, 'BASE': 2, 'EMITTER': 3, 'CC': 4, 'METAL': 5}

# Right half along the cut (um); the left half is the mirror image (x -> -x).
EMITTER = 15.0                    # emitter -15..15 (30 um)
BASE = 45.0                       # base -45..45: 30 um beyond the emitter on each side
NWELL = 95.0                      # 50 um beyond the base for the collector contact
PLUG = (55.0, 85.0)               # 30 um emitter-diffusion plug under each collector contact
CUTS = {'emitter': (-5.0, 5.0), 'base': (30.0, 40.0), 'collector': (65.0, 75.0)}
LABEL_AT = {'emitter': 2.5, 'base': 35.0, 'collector': 70.0}   # inside the simulated half
CELL = (0.0, 110.0)
HALF = {'BASE': 25.0, 'EMITTER': 15.0, 'NWELL': 35.0}   # half extents in y (base 50 um wide)


def rect(cell, layer, lo, hi, half):
    import gdstk
    cell.add(gdstk.rectangle((lo, -half), (hi, half), layer=LAYERS[layer]))


def main():
    import gdstk
    library = gdstk.Library('RIT_NPN1991', unit=1e-6, precision=1e-9)
    cell = gdstk.Cell('NPN')
    rect(cell, 'NWELL', -NWELL, NWELL, HALF['NWELL'])
    rect(cell, 'BASE', -BASE, BASE, HALF['BASE'])
    rect(cell, 'EMITTER', -EMITTER, EMITTER, HALF['EMITTER'])
    for lo, hi in (PLUG, (-PLUG[1], -PLUG[0])):
        rect(cell, 'EMITTER', lo, hi, HALF['EMITTER'])
    for label, (lo, hi) in CUTS.items():
        spans = [(lo, hi)] if lo < 0 < hi else [(lo, hi), (-hi, -lo)]
        for a, b in spans:
            rect(cell, 'CC', a, b, 5.0)
            rect(cell, 'METAL', a - 4.0, b + 4.0, 9.0)
        cell.add(gdstk.Label(label, (LABEL_AT[label], 0), layer=LAYERS['CC']))
    library.add(cell)
    library.write_gds(HERE / 'rit_npn1991.gds')
    (HERE / 'devices.json').write_text(json.dumps(
        {'gds': 'rit_npn1991.gds', 'layers': {k: f'{v}/0' for k, v in LAYERS.items()},
         'default_devices': ['npn'],
         'devices': {'npn': {'cell': 'NPN', 'cut': [[CELL[0], 0], [CELL[1], 0]],
                             'description': 'Vertical NPN, 30 um x 30 um emitter (thesis Figure 4.3), '
                                            'symmetric version: right half from the emitter centre',
                             'type': 'npn', 'emitter_width_um': 2 * EMITTER,
                             'mirror': 'left', 'genius': 'npn.inp'}}}, indent=2) + '\n')


if __name__ == '__main__':
    main()
