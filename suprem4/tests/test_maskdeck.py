#!/usr/bin/env python3
"""Check maskdeck: GDS cuts, mask etches, resist-block elision and the X mesh."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import maskdeck as m

# Cut geometry: a rectangle crossed by a diagonal cut, and a hole-free merge.
square = [(1, -1), (3, -1), (3, 1), (1, 1)]
length, drawn = m.section([square, [(2.5, -1), (4, -1), (4, 1), (2.5, 1)]], (0, 0), (5, 0))
assert length == 5 and drawn == [(1, 4)], drawn
length, drawn = m.section([square], (0, -2), (4, 2))   # 45 degrees through (2, 0)
assert abs(length - 32 ** .5) < 1e-9 and len(drawn) == 1, drawn
assert m.invert_intervals([(1, 2), (3, 5)], 5) == [(0, 1), (2, 3)]

layout = m.Layout(12.0, layers={'A': [(2, 4), (6, 7), (10, 12)], 'G': [(4.5, 5.5)], 'E': []}, source='test')
deck = '\n'.join(['mask name=A gds=1/0 edge.spac=0.05', 'mask name=G gds=2/0 edge.spac=0.01 halo=0.3 halo.spac=0.02',
                  'mask name=E gds=3/0', 'maskgrid spac=0.2'])
_, opened, cards = m.etch_cards(layout, 'etch nitride mask=A')
assert opened == [(2, 4), (6, 7), (10, 12)]
assert cards[1:] == ['etch nitride start x=2 y=-5', 'etch continue x=2 y=1', 'etch continue x=4 y=1',
                     'etch done x=4 y=-5', 'etch nitride start x=6 y=-5', 'etch continue x=6 y=1',
                     'etch continue x=7 y=1', 'etch done x=7 y=-5', 'etch nitride right p1.x=10'], cards
_, opened, cards = m.etch_cards(layout, 'etch poly mask=G invert bias=0.1')
assert opened == [(0, 4.6), (5.4, 12)] and cards[1:] == ['etch poly left p1.x=4.6', 'etch poly right p1.x=5.4']
_, opened, cards = m.etch_cards(layout, 'etch oxide mask=E invert')
assert cards[1:] == ['etch oxide all']
layout.origin = 1.0
assert m.etch_cards(layout, 'etch poly mask=G')[2][1] == 'etch poly start x=5.5 y=-5'
layout.origin = 0.0
for bad in ('etch mask=A', 'etch poly mask=A thick=1', 'etch poly mask=NOPE'):
    try:
        m.render('mask name=A gds=1/0\n' + bad, m.Layout(10.0, layers={'A': []}))
    except ValueError:
        continue
    raise AssertionError(f'accepted: {bad}')

# Resist blocks: closed -> dropped, fully open -> implant only, partial -> kept,
# and a block that etches something else is never elided.
block = lambda mask: ['deposit photoresist thick=1.5', f'etch photoresist mask={mask}', '# implant',
                      'implant boron dose=1e13 energy=30', 'etch photoresist all']
lines = (['mask name=A gds=1/0', 'mask name=E gds=3/0', 'mask name=F gds=4/0']
         + block('E') + block('F') + block('A')
         + ['deposit photoresist thick=1', 'etch photoresist mask=E', 'etch oxide dry thick=1', 'etch photoresist all'])
full = m.Layout(10.0, layers={'A': [(2, 4)], 'E': [], 'F': [(0, 10)]})
text, report = m.render('\n'.join(lines), full)
out = text.splitlines()
assert out.count('implant boron dose=1e13 energy=30') == 2, text
assert out.count('deposit photoresist thick=1.5') == 1 and 'etch oxide dry thick=1' in out, text
assert report['elided'] == [{'mask': 'E', 'state': 'closed'}, {'mask': 'F', 'state': 'open'}], report
assert not any(line.startswith('mask ') for line in out)
assert m.render('\n'.join(lines), full, elide=False)[0].count('implant boron') == 3

# Mesh: tagged ends, edges of layers with edge.spac only, gate halo and center,
# and a coarse anchor only in the wide interior 7-10 um gap.
text, _ = m.render(deck, layout)
grid = [line for line in text.splitlines() if line.startswith('line x')]
locs = {float(line.split('loc=')[1].split()[0]): float(line.split('spac=')[1].split()[0]) for line in grid}
assert grid[0].endswith('tag=left') and grid[-1].endswith('tag=right'), grid
assert locs[4.5] == locs[5.5] == 0.01 and locs[5.0] == locs[4.2] == locs[5.8] == 0.02, locs
assert locs[2] == locs[6] == 0.05 and locs[8.5] == 0.2 and 12 in locs and 0 in locs, locs
assert not any(0 < x < 2 or 4.5 < x < 5 for x in locs), locs   # no anchors in short gaps
assert sorted(locs) == list(locs), 'lines must increase'

# GDS cut with labels (needs gdstk).
try:
    import gdstk
except ImportError:
    print('SKIP GDS cut: gdstk is not installed')
else:
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        library = gdstk.Library(unit=1e-6, precision=1e-9)
        child = gdstk.Cell('GATE')
        child.add(gdstk.rectangle((-.25, -3), (.25, 3), layer=4))
        top = gdstk.Cell('DEV')
        top.add(gdstk.rectangle((1, -2), (3, 2), layer=9), gdstk.Label('source', (2, 0), layer=9))
        top.add(gdstk.Reference(child, (5, 0)))
        library.add(child, top)
        library.write_gds(folder / 'dev.gds')
        (folder / 'devices.json').write_text(
            '{"gds": "dev.gds", "devices": {"d": {"cell": "DEV", "cut": [[0, 0], [8, 0]], "origin": -1}}}')
        (folder / 'p.in').write_text('mask name=POLY gds=4/0 edge.spac=0.01\nmask name=CONTACT gds=9/0\n'
                                     'maskgrid spac=0.1\netch poly mask=POLY invert\n')
        report = m.render_file(folder / 'p.in', folder / 'devices.json', 'd', folder / 'd.in')
        text = (folder / 'd.in').read_text()
        assert report['layers']['POLY'] == [[3.75, 4.25]] and report['length_um'] == 8, report
        assert report['labels'] == {'source': {'layer': 'CONTACT', 'x_um': [0, 2]}}, report
        assert 'etch poly left p1.x=3.75' in text and 'line x loc=-1 spac=0.1 tag=left' in text, text
        assert (folder / 'd.masks.json').is_file()
print('PASS maskdeck cuts, etches, resist elision and mask grid')
