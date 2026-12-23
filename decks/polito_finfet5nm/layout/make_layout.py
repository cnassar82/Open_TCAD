#!/usr/bin/env python3
"""Layout of the 5 nm fin CMOS FinFET example: an n and a p device, one fin and one gate each.

Along the channel (um) the dimensions are read from the stress plot of the thesis (Fig. 3.2): a window of
95 nm, source/drain to 29 nm and from 66 nm, gate from 35 to 60 nm (the 25 nm of its text) and 6 nm spacers.
Across the fin the window is 45 nm wide. Writes polito_finfet5nm.gds and devices.json here; needs gdstk.
"""
import json
from pathlib import Path

import gdstk

HERE = Path(__file__).resolve().parent
LAYERS = {'MANDREL': 1, 'GATE': 2, 'NWELL': 3, 'NEXT': 4, 'PEXT': 5, 'NSD': 6, 'PSD': 7, 'CONTACT': 8}
WINDOW = (0.095, 0.045)               # x along the channel, z across the fin
FIN = (0.020, 0.025)                  # the sidewall image of the mandrel edge at z = 20 nm
GATE = (0.035, 0.060)
OUT = 0.02                            # the shapes run past the window
EXT = {'source': (-OUT, GATE[0]), 'drain': (GATE[1], WINDOW[0] + OUT)}     # the gate stays under resist
SD = {'source': (-OUT, 0.029), 'drain': (0.066, WINDOW[0] + OUT)}
CONTACT = {'source': (0.003, 0.023), 'drain': (0.072, 0.092)}
CONTACT_Z = (0.0165, 0.0285)
FIN_HEIGHT = 0.008
MESH = {'depth': 0.1, 'h_surface': 0.0005, 'h_field': 0.0015, 'h_bulk': 0.015, 'field_depth': 0.012, 'ratio': 1.4,
        'top_cap': 0.008, 'half_z': True, 'follow': False, 'active_mask': 'MANDREL'}


def rect(cell, layer, x, z):
    cell.add(gdstk.rectangle((x[0], z[0]), (x[1], z[1]), layer=LAYERS[layer]))


def main():
    library = gdstk.Library(unit=1e-6, precision=1e-10)
    devices = {}
    length, width = WINDOW
    along, across = (-OUT, length + OUT), (-OUT, width + OUT)
    for name, kind in (('nfin', 'nmos'), ('pfin', 'pmos')):
        cell = library.new_cell(name.upper())
        rect(cell, 'MANDREL', along, (-OUT, FIN[0]))
        rect(cell, 'GATE', GATE, across)
        if kind == 'pmos':
            rect(cell, 'NWELL', along, across)
        for end in SD:
            rect(cell, 'NEXT' if kind == 'nmos' else 'PEXT', EXT[end], across)
            rect(cell, 'NSD' if kind == 'nmos' else 'PSD', SD[end], across)
            rect(cell, 'CONTACT', CONTACT[end], CONTACT_Z)
            cell.add(gdstk.Label(end, (sum(CONTACT[end]) / 2, sum(FIN) / 2), layer=LAYERS['CONTACT']))
        cell.add(gdstk.Label('gate', (sum(GATE) / 2, sum(FIN) / 2), layer=LAYERS['GATE']))
        w = round(2 * FIN_HEIGHT + FIN[1] - FIN[0], 6)
        devices[name] = {
            'cell': cell.name, 'window': [[0, 0], list(WINDOW)], 'type': kind, 'gate_length_um': 0.025,
            'fin_width_um': 0.005, 'width_um': w,
            'description': f'Bulk {kind[0]}-FinFET, Lg 25 nm, fin 5 nm wide and 8 nm tall (W = 2 Hfin + Tfin = {w * 1000:.0f} nm)',
            'genius': f'{name}.inp', 'mesh3d': dict(MESH)}
    library.write_gds(HERE / 'polito_finfet5nm.gds')
    (HERE / 'devices.json').write_text(json.dumps(
        {'gds': 'polito_finfet5nm.gds', 'layers': {k: f'{v}/0' for k, v in LAYERS.items()},
         'default_devices': ['nfin', 'pfin'], 'devices': devices}, indent=2) + '\n')


if __name__ == '__main__':
    main()
