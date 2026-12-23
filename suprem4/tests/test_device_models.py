#!/usr/bin/env python3
"""Device models in workbench projects: IALM, van Dort environment line, per-device overrides."""
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem_viewer')]
from contact_export import CALIBRATED_2026, MOBILITY_MODELS, DeviceModels, trap_lines  # noqa: E402
from implant_study import device_settings  # noqa: E402
from runner import deck_environment  # noqa: E402


def expect_error(function, text):
    try:
        function()
    except ValueError as error:
        assert text in str(error), error
    else:
        raise AssertionError(f'expected an error containing {text!r}')


def main():
    assert 'IALM' in MOBILITY_MODELS
    assert CALIBRATED_2026.mobility == 'IALM' and CALIBRATED_2026.vandort

    # dict round trip, defaults for missing keys, unknown keys rejected
    assert DeviceModels.from_dict(CALIBRATED_2026.to_dict()) == CALIBRATED_2026
    assert DeviceModels.from_dict({}) == DeviceModels()
    assert DeviceModels().quantum == 'off' and DeviceModels().bbt == 'off'      # off unless asked for
    assert DeviceModels.from_dict({'quantum': True}).quantum == 'on'            # saved before holes were an option
    assert DeviceModels.from_dict({'quantum': False}).quantum == 'off'
    expect_error(lambda: DeviceModels.from_dict({'mobilty': 'IALM'}), 'Unknown device model')
    expect_error(lambda: DeviceModels.from_dict({'mobility': 'Nope'}), 'Unknown mobility')
    expect_error(lambda: DeviceModels.from_dict({'bbt': 'on'}), 'bbt= is one of')

    # only GENIUS_* names pass from a deck into the job environment
    deck = '# @env GENIUS_VANDORT=1\n#@env PATH=/tmp\n  # @env GENIUS_VANDORT_BETA=4e-8\nGLOBAL T=300\n'
    assert deck_environment(deck) == {'GENIUS_VANDORT': '1', 'GENIUS_VANDORT_BETA': '4e-8'}
    assert deck_environment('GLOBAL T=300\n') == {}

    with tempfile.TemporaryDirectory() as tmp:
        layout = Path(tmp) / 'devices.json'
        layout.write_text(json.dumps({'gds': 'x.gds', 'devices': {
            'nmos': {'cell': 'N', 'cut': [[0, 0], [1, 0]]},
            'pmos': {'cell': 'P', 'cut': [[0, 0], [1, 0]], 'genius': {'gate_wf': 5.29, 'poly_active_max': 4e19}},
            'bad': {'cell': 'B', 'cut': [[0, 0], [1, 0]], 'genius': {'gate_wf': 52.9}},
        }}))
        project = {'layout': str(layout), 'device_models': CALIBRATED_2026.to_dict()}
        models, wf = device_settings(project, 'nmos')
        assert models == CALIBRATED_2026 and wf is None
        models, wf = device_settings(project, 'pmos')
        assert wf == 5.29 and models.poly_active_max == 4e19 and models.vandort
        expect_error(lambda: device_settings(project, 'bad'), 'gate_wf')
        expect_error(lambda: device_settings(project, 'missing'), 'cannot read')
        # a project saved before device models existed keeps the plain export
        assert device_settings({'layout': str(layout)}, 'nmos') == (None, None)
        assert device_settings({}, None) == (None, None)

        # A real export: label contacts on a stored AdvCmos NMOS structure, calibrated models.
        decks = ROOT / 'decks/rit_advcmos2014'
        final = decks / 'results/full_wide_20261121/nmos/metal1.str'
        if final.is_file():
            from contact_export import export_device
            from implant_study import resolve_contacts
            from make_genius_contacts import parse_suprem
            sys.path.insert(0, str(ROOT / 'suprem4/tools'))
            import maskdeck
            deck_text = (decks / 'process.in').read_text(encoding='utf-8')
            layers = {n: l.gds for n, l in maskdeck.parse_layers(deck_text).items()}
            layout = maskdeck.load_layout(decks / 'layout/devices.json', 'nmos', layers)
            labels = {t: {'layer': m, 'x_um': list(h)} for t, (m, h) in layout.labels.items()}
            recipe = {'contacts': [{'name': n, 'kind': 'gate' if n == 'gate' else 'ohmic', 'target': 'region',
                                    'label': n, 'material': 6, 'work_function': 4.17}
                                   for n in ('body', 'drain', 'gate', 'source')]}
            mesh = parse_suprem(final, auto_name_electrodes=False)
            contacts = resolve_contacts(*mesh[:3], recipe, labels)
            models, wf = device_settings(project, 'pmos')
            for contact in contacts:
                if contact.kind == 'gate':
                    contact.work_function = wf
            deck, _ = export_device(Path(tmp), final, *mesh, contacts,
                                    DeviceModels.from_dict(models.to_dict(), poly_depletion=False))
            text = deck.read_text()
            assert text.startswith('# @env GENIUS_VANDORT=1\n'), text[:80]
            assert deck_environment(text) == {'GENIUS_VANDORT': '1'}
            assert 'Model=IALM' in text and 'ID=gate WorkFunction=5.29' in text, text
            assert 'QF=1e+10' in text
            assert 'NINT' not in text
            # with a contact resistance, source and drain get it and the gate does not
            deck, _ = export_device(Path(tmp), final, *mesh, contacts,
                                    DeviceModels.from_dict(models.to_dict(), poly_depletion=False, contact_res=198))
            text = deck.read_text()
            assert 'ID=source Res=198' in text and 'ID=drain Res=198' in text and 'ID=gate WorkFunction' in text
        else:
            print('SKIP real export: no stored rit_advcmos2014 NMOS structure')
    # One test definition for NMOS and PMOS: a "type": "pmos" device mirrors every bias.
    from electrical import MEASUREMENTS
    from implant_study import device_polarity, mirror_test
    transfer = {'drain_bias': '0.05', 'drain_bias_high': '3.3', 'start': '0', 'stop': '3.3',
                'body_biases': '0, -1, -2', 'criterion': '1e-7', 'gate': 'gate'}
    assert mirror_test(MEASUREMENTS[1], transfer, 1) is transfer
    assert mirror_test(MEASUREMENTS[1], transfer, -1) == {
        'drain_bias': '-0.05', 'drain_bias_high': '-3.3', 'start': '0', 'stop': '-3.3',
        'body_biases': '0, 1, 2', 'criterion': '1e-7', 'gate': 'gate'}
    assert mirror_test(MEASUREMENTS[3], {'start': '-3', 'stop': '2.5'}, -1) == {'start': '-2.5', 'stop': '3'}
    with tempfile.TemporaryDirectory() as tmp:
        layout = Path(tmp) / 'devices.json'
        layout.write_text(json.dumps({'devices': {'n': {}, 'p': {'type': 'PMOS'}, 'x': {'type': 'nfet'}}}))
        project = {'layout': str(layout)}
        assert device_polarity(project, 'n') == 1 and device_polarity(project, 'p') == -1
        expect_error(lambda: device_polarity(project, 'x'), 'type')

        # per-device test selection and overrides
        from implant_study import device_tests
        layout.write_text(json.dumps({'devices': {
            'n': {}, 'p': {'type': 'pmos', 'test_values': {'tr': {'phi_b': '0.80'}}},
            'cap': {'tests': ['cv']}, 'mon': {'tests': []}, 'bad': {'tests': ['nope']}}}))
        project = {'version': 2, 'layout': str(layout), 'tests': [
            {'kind': MEASUREMENTS[1], 'values': dict(transfer, prefix='tr', phi_b='')},
            {'kind': MEASUREMENTS[3], 'values': {'prefix': 'cv', 'gate': 'gate', 'body': 'body',
                                                 'start': '-3', 'stop': '{{vmax=3}}'}}]}
        assert [v['prefix'] for _, v in device_tests(project, 'n', {'vmax': '3'})] == ['tr', 'cv']
        (_, tr), _ = device_tests(project, 'p', {'vmax': '3'})
        assert tr['phi_b'] == '0.80' and tr['drain_bias'] == '-0.05'
        (kind, cv), = device_tests(project, 'cap', {'vmax': '2.5'})
        assert kind == MEASUREMENTS[3] and cv['stop'] == '2.5'
        assert device_tests(project, 'mon', {'vmax': '3'}) == []
        expect_error(lambda: device_tests(project, 'bad', {'vmax': '3'}), 'test prefixes')

    # lumped source/drain contact resistance on ohmic region contacts, never on the gate
    assert DeviceModels.from_dict({'contact_res': 198}).contact_res == 198
    expect_error(lambda: DeviceModels.from_dict({'contact_res': -1}), 'contact resistance')
    # interface traps: a uniform Dit as acceptor (upper half) and donor (lower half) levels on each
    # insulator interface of the Si region only, total density Dit x 1.12 eV
    assert DeviceModels.from_dict({'dit': 1e12}).dit == 1e12
    expect_error(lambda: DeviceModels.from_dict({'dit': -1}), 'interface trap density')
    # the scattering charge of IALM: unset by default (0 is a value: no scattering), refused elsewhere
    assert DeviceModels().nint is None and DeviceModels.from_dict({'mobility': 'IALM', 'nint': 0}).nint == 0
    expect_error(lambda: DeviceModels.from_dict({'mobility': 'IALM', 'nint': -1}), 'scattering charge')
    expect_error(lambda: DeviceModels.from_dict({'mobility': 'Lucent', 'nint': 1e11}), 'needs mobility=IALM')
    assert trap_lines('region_0', ['region_0_to_region_1'], 0) == []
    lines = trap_lines('region_0', ['region_0_to_region_1', 'region_2_to_region_3', 'gate_to_region_0'], 1e12)
    assert len(lines) == 24 and not any('region_2_to_region_3' in line for line in lines)
    acceptors = [line for line in lines if 'Acceptor' in line]
    assert len(acceptors) == 12 and all('double<energy>=-' not in line for line in acceptors)
    total = sum(float(line.split('double<IF.Density>=')[1].split()[0]) for line in lines)
    assert abs(total - 2 * 1.12e12) < 1e8, total
    print('PASS device models: IALM, van Dort env line, per-device gate work function, overrides, polarity, Dit')


if __name__ == '__main__':
    main()
