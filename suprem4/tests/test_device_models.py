#!/usr/bin/env python3
"""Device models in workbench projects: IALM, van Dort environment line, per-device overrides."""
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem_viewer')]
from contact_export import CALIBRATED_2026, MOBILITY_MODELS, DeviceModels  # noqa: E402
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
    expect_error(lambda: DeviceModels.from_dict({'mobilty': 'IALM'}), 'Unknown device model')
    expect_error(lambda: DeviceModels.from_dict({'mobility': 'Nope'}), 'Unknown mobility')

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
        decks = ROOT / 'decks/advcmos2014'
        final = decks / 'results/full_wide_20261121/nmos/metal1.str'
        if final.is_file():
            from contact_export import export_device
            from implant_study import resolve_contacts
            from make_genius_contacts import parse_suprem
            labels = json.loads((decks / 'nmos.masks.json').read_text())['labels']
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
        else:
            print('SKIP real export: no stored advcmos2014 NMOS structure')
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
    print('PASS device models: IALM, van Dort env line, per-device gate work function, overrides, polarity')


if __name__ == '__main__':
    main()
