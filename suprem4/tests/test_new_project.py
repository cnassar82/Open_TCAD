#!/usr/bin/env python3
"""New project (workbench/new_project.py): folder layout, mask cards from the GDS, and a deck that renders."""
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
os.environ['XDG_CONFIG_HOME'] = tempfile.mkdtemp()   # before tcad_paths is imported
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem4/tools')]
import gdstk  # noqa: E402
import maskdeck  # noqa: E402
import new_project  # noqa: E402

LYP = """<?xml version="1.0" encoding="utf-8"?>
<layer-properties>
 <properties><source>1/0@1</source><name>ACTIVE 1/0</name></properties>
 <properties><source>2/0@1</source><name>poly gate</name></properties>
</layer-properties>
"""


def make_gds(folder):
    library = gdstk.Library(unit=1e-6)
    cell = library.new_cell('NMOS')
    cell.add(gdstk.rectangle((1, -1), (5, 1), layer=1))
    cell.add(gdstk.rectangle((2.8, -2), (3.2, 2), layer=2))
    cell.add(gdstk.rectangle((0, -1), (0.5, 1), layer=7, datatype=3))
    gds = folder / 'chip.gds'
    library.write_gds(str(gds))
    gds.with_suffix('.lyp').write_text(LYP, encoding='utf-8')
    return gds


def main():
    tmp = Path(tempfile.mkdtemp())
    (tmp / 'src').mkdir()
    gds = make_gds(tmp / 'src')

    # Mask project: deck, layout/ (GDS, .lyp, devices.json) and genius/.
    deck = new_project.create_project(tmp / 'chip', gds)
    folder = deck.parent
    assert deck.name == 'process.in' and (folder / 'genius').is_dir()
    assert (folder / 'layout/chip.gds').is_file() and (folder / 'layout/chip.lyp').is_file()
    assert json.loads((folder / 'layout/devices.json').read_text()) == {'gds': 'chip.gds', 'devices': {}}
    text = deck.read_text()
    assert text.startswith('#| # chip\n')
    layers = maskdeck.parse_layers(text)
    # .lyp names where the first word is a name, else L<layer>[_<datatype>].
    assert {name: layer.gds for name, layer in layers.items()} == {
        'ACTIVE': (1, 0), 'POLY': (2, 0), 'L7_3': (7, 3)}, layers

    # A device added the way the Devices dialog saves it renders to plain SUPREM cards.
    devices = folder / 'layout/devices.json'
    devices.write_text(json.dumps({'gds': 'chip.gds', 'devices': {
        'nmos': {'cell': 'NMOS', 'cut': [[0, 0], [6, 0]]}}}))
    layout = maskdeck.load_layout(devices, 'nmos', {n: layer.gds for n, layer in layers.items()})
    rendered, _ = maskdeck.render(text, layout)
    assert 'line x loc=0 spac=0.1 tag=left' in rendered and 'tag=right' in rendered, rendered
    assert 'etch photoresist start x=1' in rendered, rendered     # the example mask step, opening at x 1..5
    cards = [line.split()[0] for line in rendered.splitlines() if line.strip() and not line.startswith('#')]
    assert 'mask' not in cards and 'maskgrid' not in cards, cards

    # Plain project: no layout folder, a runnable deck with its own line x cards.
    plain = new_project.create_project(tmp / 'plain')
    assert not (plain.parent / 'layout').exists() and (plain.parent / 'genius').is_dir()
    assert 'tag=left' in plain.read_text() and not maskdeck.parse_layers(plain.read_text())

    # Refusals: a non-empty folder, a bad name, a missing GDS.
    for folder_, layout_, fragment in ((tmp / 'chip', gds, 'not empty'), (tmp / 'my chip', None, 'no spaces'),
                                       (tmp / 'x', tmp / 'none.gds', 'not found')):
        try:
            new_project.create_project(folder_, layout_)
        except ValueError as error:
            assert fragment in str(error), (fragment, error)
        else:
            raise AssertionError(f'expected a refusal with {fragment!r}')
    assert not (tmp / 'x').exists()
    print('new project: folder layout, mask cards, rendering, refusals OK')


if __name__ == '__main__':
    main()
