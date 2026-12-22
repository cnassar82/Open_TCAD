#!/usr/bin/env python3
"""Layout of the RIT 10 nm node FinFET example: one bulk fin crossed by one gate, at four fin widths.

Dimensions (um) follow the mask file of A. M. Walke's thesis (Appendix A.1): gate 20 nm, spacer mask
40 nm, a 60 nm wide window. The source/drain is 30 nm long each side of the gate here (20 nm there).
Writes rit_finfet10nm.gds and devices.json next to this script; needs gdstk.
"""
import json
from pathlib import Path

import gdstk

HERE = Path(__file__).resolve().parent
LAYERS = {'FIN': 1, 'GATE': 2, 'SPACER': 3, 'CONTACT': 4}
WINDOW = (0.08, 0.06)                 # simulated window: x along the channel, z across the fin
GATE, SPACER = (0.03, 0.05), (0.02, 0.06)
CONTACTS = {'source': (-0.01, 0.01), 'drain': (0.07, 0.09)}
LABEL_AT = {'source': 0.005, 'drain': 0.075, 'gate': 0.04}
OUTSIDE = 0.02                        # the shapes run past the window
FIN_HEIGHT = 0.04
FIN_WIDTHS_NM = (6, 8, 12, 14)
MESH = {'depth': 0.25, 'h_surface': 0.0005, 'h_field': 0.003, 'h_bulk': 0.04, 'field_depth': 0.06, 'ratio': 1.4,
        'top_cap': 0.005, 'half_z': True, 'follow': False, 'active_mask': 'FIN'}


def rect(cell, layer, x, z):
    cell.add(gdstk.rectangle((x[0], z[0]), (x[1], z[1]), layer=LAYERS[layer]))


def main():
    library = gdstk.Library(unit=1e-6, precision=1e-10)
    devices = {}
    length, width = WINDOW
    for nm in FIN_WIDTHS_NM:
        cell = library.new_cell(f'FINFET_L20_T{nm}')
        t = nm / 1000
        fin = (width / 2 - t / 2, width / 2 + t / 2)
        across = (-OUTSIDE, width + OUTSIDE)
        rect(cell, 'FIN', (-OUTSIDE, length + OUTSIDE), fin)
        rect(cell, 'GATE', GATE, across)
        rect(cell, 'SPACER', SPACER, across)
        for x in CONTACTS.values():
            rect(cell, 'CONTACT', x, fin)
        for name, x in LABEL_AT.items():
            cell.add(gdstk.Label(name, (x, width / 2), layer=LAYERS['GATE' if name == 'gate' else 'CONTACT']))
        w = round(2 * FIN_HEIGHT + t, 6)
        devices[f'fin_t{nm}'] = {
            'cell': cell.name, 'window': [[0, 0], list(WINDOW)], 'type': 'nmos', 'gate_length_um': 0.02,
            'fin_width_um': t, 'width_um': w,
            'description': f'Bulk FinFET, Lg 20 nm, fin {nm} nm wide and 40 nm tall (W = 2 Hfin + Tfin = {w * 1000:.0f} nm)',
            'genius': 'finfet.inp', 'mesh3d': dict(MESH)}
    library.write_gds(HERE / 'rit_finfet10nm.gds')
    (HERE / 'devices.json').write_text(json.dumps(
        {'gds': 'rit_finfet10nm.gds', 'layers': {k: f'{v}/0' for k, v in LAYERS.items()},
         'default_devices': ['fin_t6'], 'devices': devices}, indent=2) + '\n')


if __name__ == '__main__':
    main()
