#!/usr/bin/env python3
"""Layout of the 14 nm gate-all-around nanosheet example: an n and a p device, one stack of sheets each.

Along the channel (um) the edges are those of the thesis's printed deck: window 62 nm, source/drain to 17 nm
and from 45 nm, gate from 24 to 38 nm, 2 nm oxide walls and nitride spacers between them. Across the stack the
sheets are 22 nm wide in a window of 70 nm (100 nm there). Writes the .gds and devices.json here; needs gdstk.
"""
import json
from pathlib import Path

import gdstk

HERE = Path(__file__).resolve().parent
NAME = 'polito_nanosheet14nm'
LAYERS = {'MANDREL': 1, 'GATE': 2, 'NWELL': 3, 'NEXT': 4, 'PEXT': 5, 'NSD': 6, 'PSD': 7, 'CONTACT': 8}
WINDOW = (0.062, 0.070)               # x along the channel, z across the sheets
SHEET = (0.024, 0.046)                # the sidewall image of the mandrel edge at z = 24 nm
GATE = (0.024, 0.038)
OUT = 0.02                            # the shapes run past the window
EXT = {'source': (-OUT, 0.015), 'drain': (0.047, WINDOW[0] + OUT)}         # resist over the gate and 9 nm beside it
SD = {'source': (-OUT, 0.017), 'drain': (0.045, WINDOW[0] + OUT)}
CONTACT = {'source': (0.005, 0.012), 'drain': (0.050, 0.057)}
CONTACT_Z = (0.026, 0.044)
SHEETS, THICK = 3, 0.007
MESH = {'depth': 0.12, 'h_surface': 0.0007, 'h_field': 0.0025, 'h_bulk': 0.02, 'field_depth': 0.05, 'ratio': 1.4,
        'top_cap': 0.008, 'half_z': True, 'follow': False, 'active_mask': 'MANDREL'}


def rect(cell, layer, x, z):
    cell.add(gdstk.rectangle((x[0], z[0]), (x[1], z[1]), layer=LAYERS[layer]))


def main():
    library = gdstk.Library(unit=1e-6, precision=1e-10)
    devices = {}
    length, width = WINDOW
    along, across = (-OUT, length + OUT), (-OUT, width + OUT)
    for name, kind in (('ngaa', 'nmos'), ('pgaa', 'pmos')):
        cell = library.new_cell(name.upper())
        rect(cell, 'MANDREL', along, (-OUT, SHEET[0]))
        rect(cell, 'GATE', GATE, across)
        if kind == 'pmos':
            rect(cell, 'NWELL', along, across)
        for end in SD:
            rect(cell, 'NEXT' if kind == 'nmos' else 'PEXT', EXT[end], across)
            rect(cell, 'NSD' if kind == 'nmos' else 'PSD', SD[end], across)
            rect(cell, 'CONTACT', CONTACT[end], CONTACT_Z)
            cell.add(gdstk.Label(end, (sum(CONTACT[end]) / 2, sum(SHEET) / 2), layer=LAYERS['CONTACT']))
        cell.add(gdstk.Label('gate', (sum(GATE) / 2, sum(SHEET) / 2), layer=LAYERS['GATE']))
        w = round(SHEETS * 2 * (THICK + SHEET[1] - SHEET[0]), 6)
        devices[name] = {
            'cell': cell.name, 'window': [[0, 0], list(WINDOW)], 'type': kind, 'gate_length_um': 0.014,
            'width_um': w,
            'description': f'Bulk {kind[0]}-channel nanosheet GAAFET, Lg 14 nm, three sheets of 22 x 7 nm '
                           f'(W = 3 x 2 x 29 nm = {w * 1000:.0f} nm)',
            'genius': f'{name}.inp', 'mesh3d': dict(MESH)}
    library.write_gds(HERE / f'{NAME}.gds')
    (HERE / 'devices.json').write_text(json.dumps(
        {'gds': f'{NAME}.gds', 'layers': {k: f'{v}/0' for k, v in LAYERS.items()},
         'default_devices': ['ngaa', 'pgaa'], 'devices': devices}, indent=2) + '\n')


if __name__ == '__main__':
    main()
