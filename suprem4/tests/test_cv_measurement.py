#!/usr/bin/env python3
"""Quasi-static C-V test: cards, and the Gauss-law extraction against an earlier CMOS161 C-V run."""
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'workbench')]
from electrical import CV, MARKER, cv_result, measurement_cards  # noqa: E402

VALUES = {'gate': 'gate', 'body': 'body', 'prefix': 'cv', 'start': '-3', 'stop': '3', 'sweep_step': '0.1',
          'x_center': '', 'half_width': '0.2'}


def main():
    cards = measurement_cards(CV, VALUES).splitlines()
    meta = json.loads(cards[0][len(MARKER):])
    assert meta['legs'] == ['cv_acc_pos', 'cv_neg'] and 'x_center_um' not in meta
    assert cards[1:3] == ['SOLVE Type=Equilibrium', 'HOOK Load=vtk']
    assert cards[3].endswith('VStop=3 out.prefix=cv_acc_pos') and cards[-1].endswith('VStop=-3 out.prefix=cv_neg')
    for bad, message in (({'body': 'Gate'}, 'distinct'), ({'start': '0.5'}, 'negative'),
                         ({'sweep_step': '0.001'}, 'at most 400')):
        try:
            measurement_cards(CV, {**VALUES, **bad})
        except ValueError as error:
            assert message in str(error), error
        else:
            raise AssertionError(f'accepted {bad}')

    # The same VTK series that decks/ucbcmos161/cv.py turned into cv.json (developer data, if present).
    source = ROOT / 'suprem4/experiments/m58_ucb161_nmos_cv_20261202/cv/cv_nmos_acc5e11'
    if not (source / 'cv.json').is_file():
        print('SKIP C-V extraction: no stored CMOS161 C-V run')
    else:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for item in list(source.glob('*.vtu')) + list(source.glob('*.pvd')):
                (folder / item.name).symlink_to(item)
            measurement = {'legs': ['pos', 'neg'], 'x_center_um': 0.5, 'half_width_um': 0.2,
                           'curves': [{'file': 'cv_cv.csv'}]}
            result = cv_result(folder, measurement)
            json.dumps(result)   # plain floats only
            ours = {round(float(v), 4): float(c) for v, _, c in
                    (line.split(',') for line in (folder / 'cv_cv.csv').read_text().splitlines()[1:])}
        reference = json.loads((source / 'cv.json').read_text())
        pairs = [(ours[round(v, 4)], c) for v, c in zip(reference['vg_V'], reference['c_fF_per_um2'])]
        assert len(pairs) == result['points'] == 81
        assert max(abs(a - b) for a, b in pairs) < 1e-3, max(abs(a - b) for a, b in pairs)
    print('PASS C-V: cards, Gauss-law gate charge and dQ/dVg match the CMOS161 C-V script')


if __name__ == '__main__':
    main()
