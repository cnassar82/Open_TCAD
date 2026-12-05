#!/usr/bin/env python3
"""Sheet resistance and transfer-metric measurement recipes."""
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem_viewer')]
from electrical import MEASUREMENTS  # noqa: E402
from measurements import Measurement, evaluate, evaluate_response  # noqa: E402


def main():
    for bad in (('1', 'SiO2', 'n', 'junction'), ('1', 'Si', 'x', 'junction'), ('1', 'Si', 'n', '-1')):
        try:
            Measurement.from_dict({'kind': 'Sheet resistance', 'settings': list(bad)})
        except ValueError:
            pass
        else:
            raise AssertionError(f'accepted {bad}')
    # Transfer metric from a saved ID-VGS result, as a DOE response
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / 'tr.measurement.json').write_text(json.dumps(
            {'kind': MEASUREMENTS[1], 'curves': [], 'result': {'SS_mV_dec': 84.5, 'VT_lin_V': 0.61}}))
        entry = {'name': 'ss', 'artifact': 'tr.measurement.json',
                 'recipe': {'kind': 'Transfer metric', 'settings': ['SS_mV_dec']}}
        name, result = evaluate_response(entry, folder)
        assert name == 'ss' and result['value'] == 84.5 and result['status'] == 'measured', result
        entry['recipe']['settings'] = ['DIBL_mV_V']
        assert evaluate_response(entry, folder)[1]['status'] == 'Not in this result'
    # Rs on a stored AdvCmos NMOS structure; values from decks/ucbcmos161/tools/sheet_res.py (25.7, 21.5)
    final = ROOT / 'decks/advcmos2014/results/full_wide_20261121/nmos/metal1.str'
    if final.is_file():
        for settings, expected in ((['3.9', 'Si', 'n', 'junction'], 25.7), (['5.0', 'Poly', 'n', 'junction'], 21.5)):
            rows = evaluate(Measurement.from_dict({'kind': 'Sheet resistance', 'settings': settings}), final)[1]
            assert rows[0][-1] == 'OK' and abs(rows[0][0] - expected) < 0.1, (settings, rows)
        rows = evaluate(Measurement.from_dict({'kind': 'Sheet resistance',
                                               'settings': ['3.9', 'Si', 'p', 'junction']}), final)[1]
        assert rows[0][-1].startswith('No p-type layer'), rows
    else:
        print('SKIP sheet resistance values: no stored advcmos2014 NMOS structure')
    print('PASS measurement recipes: sheet resistance and transfer metrics')


if __name__ == '__main__':
    main()
