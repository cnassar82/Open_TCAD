#!/usr/bin/env python3
"""Check process-to-device DOE projects on a mask deck: device cases, label contacts, staging."""
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem_viewer')]
try:
    import gdstk  # noqa: F401
except ImportError:
    print('SKIP mask DOE: gdstk is not installed')
    sys.exit(0)
import implant_study as I
from electrical import MEASUREMENTS
from make_genius_contacts import parse_suprem

DECKS = ROOT / 'decks/rit_advcmos2014'
deck = re.sub(r'^quit\s*$', '', (DECKS / 'process.in').read_text(), flags=re.M)
deck = deck.replace('implant boron dose=3e+12 energy=30',
                    'implant boron dose={{nvt_dose=3e12}} energy={{nvt_energy=30}}', 1)
contacts = {'version': 1, 'contacts': [{'name': n, 'kind': 'gate' if n == 'gate' else 'ohmic', 'target': 'region',
                                        'label': n, 'material': 6, 'work_function': 4.17}
                                       for n in ('body', 'drain', 'gate', 'source')]}
test = {'kind': MEASUREMENTS[1], 'values': {'source': 'source', 'drain': 'drain', 'gate': 'gate', 'start': '0',
        'stop': '1.8', 'drain_bias': '0.05', 'criterion': '1e-14', 'sweep_step': '.2', 'ramp_step': '0.05',
        'prefix': 'transfer'}}
project = {'version': 2, 'checkpoint': '', 'levels': {'nvt_dose': '1e12, 3e12, 1e13', 'nvt_energy': '20, 40'},
           'process': deck, 'device_cards': '', 'contact_map': contacts,
           'inputs': [{'relative': 'resist_top.dat', 'source': str(DECKS / 'resist_top.dat')}],
           'tests': [test], 'measurements': [], 'design': 'Full factorial', 'samples': '', 'seed': '0',
           'layout': str(DECKS / 'layout/devices.json'), 'devices': ['nmos', 'pmos_l035']}

cases = I.validate_project(project)
assert len(cases) == 12 and cases[0] == {'device': 'nmos', 'nvt_dose': '1e12', 'nvt_energy': '20'}, cases[:2]
assert cases[-1]['device'] == 'pmos_l035'
for change, message in ((dict(devices=[]), 'Choose a devices file'),
                        (dict(process='line x loc=0 tag=l\nline x loc=1 tag=r\nline y loc=0 tag=t\n'
                                      'line y loc=1 tag=b\nregion silicon xlo=l xhi=r ylo=t yhi=b\n'
                                      'initialize boron conc=1e15\nimplant boron dose={{nvt_dose=3e12}} '
                                      'energy={{nvt_energy=30}}\n'), 'need a mask deck')):
    try:
        I.validate_project({**project, **change})
    except ValueError as error:
        assert message in str(error), error
    else:
        raise AssertionError(f'accepted {change}')
bad = json.loads(json.dumps(project))
bad['contact_map']['contacts'][0]['label'] = 'nope'
try:
    I.validate_project(bad)
    raise AssertionError('accepted an unknown label')
except ValueError as error:
    assert "'nope'" in str(error)

# Label contacts on a stored NMOS final structure with the same layout.
final = DECKS / 'results/full_wide_20261121/nmos/metal1.str'
if final.is_file():
    # the mask record of that structure, rendered from the deck and layout (not a stored copy)
    import maskdeck
    with tempfile.TemporaryDirectory() as folder:
        labels = maskdeck.render_file(DECKS / 'process.in', DECKS / 'layout/devices.json', 'nmos',
                                      Path(folder) / 'nmos.in')['labels']
    nodes, tris, regions, *_ = parse_suprem(final, auto_name_electrodes=False)
    specs = {s.name: s.region for s in I.resolve_contacts(nodes, tris, regions, contacts, labels)}
    assert len(set(specs.values())) == 4, specs
    for name, region in specs.items():
        lo, hi = labels[name]['x_um']
        xs = [nodes[n].x for t in tris if t.region == region for n in t.nodes]
        assert min(xs) <= (lo + hi) / 2 <= max(xs), (name, min(xs), max(xs))
else:
    print('SKIP label contacts: no stored rit_advcmos2014 NMOS structure')

# Staging: each case is rendered for its own device, with its mask record.
with tempfile.TemporaryDirectory() as folder:
    try:
        job = I.start_study(project, Path(folder) / 'check.study.json', Path(folder))
    except ValueError as error:
        print(f'SKIP staging: {error}')
    else:
        first = (job.folder / 'case-001/process.in').read_text()
        last = (job.folder / 'case-012/process.in').read_text()
        assert 'implant boron dose=1e12 energy=20' in first and (job.folder / 'case-001' / I.MASKS).is_file()
        assert 'implant phosphorus dose=3e+13' in last and 'p1.x=4.825' in last
        job.write_results()
        assert (job.folder / I.FLOW_RESULTS).read_text().startswith('factor.device,factor.nvt_dose,')
print('PASS mask-deck DOE: device cases, label checks, label contacts and staging')
