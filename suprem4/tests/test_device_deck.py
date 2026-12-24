#!/usr/bin/env python3
"""Per-device Genius files (workbench/device_deck.py): parsing, lookup, and the four shipped example flows."""
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
os.environ['XDG_CONFIG_HOME'] = tempfile.mkdtemp()   # before tcad_paths is imported
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem4/tools')]
import device_deck  # noqa: E402
from electrical import MEASUREMENTS  # noqa: E402
from implant_study import deck_project, device_spec, validate_project  # noqa: E402
import maskdeck  # noqa: E402

GOOD = """# comment
# @env GENIUS_X=1
physics mobility=ialm qf=2e10 vandort=on contact_res=40
CONTACT Type=GateContact ID=gate WorkFunction=5.29
CONTACT Type=OhmicContact ID=drain Material=tisi2
CONTACT Type=OhmicContact ID=body Label=backside
CONTACT Type=OhmicContact ID=source Label=src
MODEL Region=Silicon II=Local
METHOD Type=DDML1 NS=Basic LS=MUMPS MaxIteration=60
test transfer vds=-0.05 vds.high=-3.3 vgs.stop=-3.3 criterion=1e-7 vbs=0,1 body=body
test output vgs=-1,-2 vds.stop=-3
test custom prefix=mine
SOLVE Type=DCSWEEP VScan=drain VStart=0 VStep=-0.5 VStop=-1 out.prefix=mine
"""


def expect_error(text, fragment):
    try:
        device_deck.parse(text)
    except ValueError as error:
        assert fragment in str(error), (fragment, str(error))
        return
    raise AssertionError(f'expected an error with {fragment!r}')


def parsing():
    deck = device_deck.parse(GOOD)
    assert deck.models.mobility == 'IALM' and deck.models.qf == 2e10 and deck.models.vandort
    assert deck.models.contact_res == 40
    names = {item['name']: item for item in deck.contacts}
    assert names['gate'] == {'name': 'gate', 'kind': 'gate', 'work_function': 5.29, 'target': 'region',
                             'label': 'gate', 'material': None}
    assert names['drain']['material'] == 10 and names['body']['target'] == 'backside'
    assert names['source']['label'] == 'src'
    assert deck.options == ['# @env GENIUS_X=1', 'MODEL Region=Silicon II=Local']
    assert deck.method_card.startswith('METHOD') and deck.global_card is None
    kinds = [(test['kind'], test['values']['prefix']) for test in deck.tests]
    assert kinds == [(MEASUREMENTS[1], 'transfer'), (MEASUREMENTS[0], 'output'), ('custom', 'mine')], kinds
    transfer = deck.tests[0]['values']
    assert transfer['drain_bias'] == '-0.05' and transfer['stop'] == '-3.3' and transfer['body_biases'] == '0,1'
    assert transfer['start'] == '0' and transfer['ramp_step'] == '0.1'
    assert deck.tests[2]['cards'] == ['SOLVE Type=DCSWEEP VScan=drain VStart=0 VStep=-0.5 VStop=-1 out.prefix=mine']
    expect_error('physics speed=1', 'physics has no speed=')
    expect_error('CONTACT Type=GateContact ID=g', 'WorkFunction')
    expect_error('CONTACT Type=OhmicContact ID=s Res=10', 'contact_res')
    expect_error('CONTACT Type=OhmicContact ID=s\nSOLVE Type=Equilibrium', 'after a test card')
    expect_error('IMPORT TIFFile=x.tif', 'leave out IMPORT')
    expect_error('test transfer vgs.stop=1', 'needs vds=')
    expect_error('test transfer vds=1 vgs.stop=2 vd=1', 'not vd')
    expect_error('test transfer vds=1 vgs.stop=2', 'Add CONTACT cards')
    expect_error('CONTACT Type=OhmicContact ID=d\ntest output vgs=1 vds.stop=1\ntest output vgs=2 vds.stop=1',
                 'its own prefix')


def lookup():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / 'genius').mkdir()
        (tmp / 'process.in').write_text('mask name=A gds=1/0\n')
        (tmp / 'genius' / 'nmos.inp').write_text('physics\n')
        layout = tmp / 'devices.json'
        layout.write_text('{"devices": {"nmos": {}, "nmos_l2": {"genius": "nmos.inp"}, "sd": {},'
                          ' "bad": {"genius": "none.inp"}}}')
        file = tmp / 'genius' / 'nmos.inp'
        assert device_deck.device_file(tmp / 'process.in', layout, 'nmos') == file
        assert device_deck.device_file(tmp / 'process.in', layout, 'nmos_l2') == file
        assert device_deck.device_file(tmp / 'process.in', layout, 'sd') is None
        try:
            device_deck.device_file(tmp / 'process.in', layout, 'bad')
            raise AssertionError('a named file that does not exist must be an error')
        except ValueError:
            pass
        assert device_deck.is_device_file(file) and device_deck.process_deck(file) == tmp / 'process.in'


def examples():
    """Every default device of the shipped flows: its Genius file parses, its contacts are labels of its cut."""
    count = 0
    for flow in ('rit_advcmos2014', 'rit_subcmos2014', 'rit_pmos150', 'ucbcmos161'):
        process = ROOT / 'decks' / flow / 'process.in'
        layout = ROOT / 'decks' / flow / 'layout/devices.json'
        data, devices = maskdeck.read_devices(layout)
        chosen = data['default_devices']
        assert set(chosen) <= set(devices), flow
        project = deck_project(process, process.read_text(encoding='utf-8'), layout, chosen)
        for device in chosen:
            tests = device_spec(project, device).tests
            assert tests or device.endswith('_sd'), (flow, device)   # only the profile monitors are process-only
            count += bool(tests)
        validate_project(project, cases=[{'device': device} for device in chosen])
    pmos = device_deck.parse((ROOT / 'decks/rit_advcmos2014/genius/pmos.inp').read_text())
    assert next(item for item in pmos.contacts if item['name'] == 'gate')['work_function'] == 5.29   # p+ poly
    print(f'device files: parsing, lookup, and {count} example devices with electrical tests OK')


def first_solve():
    """The coupled equations start from a Poisson solution; the file's own METHOD card returns for everything after."""
    from electrical import classical_start, quantum_start
    method = 'METHOD Type=DDML1 NS=Basic LS=GMRES PC=ASMILU2 MaxIteration=30'
    deck = f'{method}\nPMI Region=si Type=Mobility\nSOLVE Type=Equilibrium\nSOLVE Type=DCSWEEP VScan=d\nEND\n'
    assert classical_start(deck).splitlines() == [
        method, 'PMI Region=si Type=Mobility', 'METHOD Type=Poisson NS=Basic LS=GMRES PC=ASMILU2 MaxIteration=100',
        'SOLVE Type=EQUILIBRIUM', method, 'SOLVE Type=Equilibrium', 'SOLVE Type=DCSWEEP VScan=d', 'END']
    quantum = quantum_start(deck.replace('DDML1', 'QDDM'))
    assert quantum.count('Type=Poisson') == 1 and classical_start(quantum) == quantum   # it has its own start
    loaded = deck.replace('SOLVE Type=Equilibrium\n', '')
    assert classical_start(loaded) == loaded                                            # no equilibrium solve first


if __name__ == '__main__':
    parsing()
    lookup()
    examples()
    first_solve()
