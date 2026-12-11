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


def uneven_interface():
    """Rs starts at the silicon top exactly on the cut line (2026-12-10): with a 1e-4 um step in the
    oxide/silicon interface, the highest vertex of a triangle spanning x put the first sample in the
    p-type oxide above, and an n layer read as "No n-type layer at the top"."""
    import numpy as np
    from measurements import Q, caughey_thomas, sheet_resistance
    from suprem_viewer import Region, SupremStructure
    points = np.array([(0, 0), (1, 0), (0, 0.1), (1, 0.1001), (0, 1), (1, 1)], dtype=float)
    triangles = np.array([(0, 1, 3), (0, 3, 2), (2, 3, 5), (2, 5, 4)])   # two oxide, two silicon
    regions = {1: Region(1, 2, "SiO2"), 2: Region(2, 1, "Si")}
    solutions = {(n, 2): np.array([0.0, 1e18]) for n in (0, 1, 2, 3)}             # oxide: boron only
    solutions.update({(n, 1): np.array([1e18, 0.0]) for n in (2, 3, 4, 5)})       # silicon: n-type
    structure = SupremStructure(Path("synthetic.str"), points, triangles, np.array([1, 1, 2, 2]), regions,
                                [1, 2], ["PhosphorusActive", "BoronActive"], solutions)
    rs, top, bottom = sheet_resistance(structure, 0.5, "Si", "n", "junction")
    assert abs(top - 0.10005) < 1e-9, top
    expected = 1 / (Q * 1e18 * caughey_thomas(np.array([1e18]), True)[0] * (1 - 0.10005) * 1e-4)
    assert abs(rs / expected - 1) < 2e-3, (rs, expected)


def depleted_pinch():
    """The pinch resistor (depth "buried") conducts with the base's holes at zero bias: an abrupt
    n+ 1e20 / p 1e17 (0.5 um) / n 1e16 stack loses 0.114 um of base to the emitter junction and 0.030 um
    to the collector junction (depletion approximation), so it holds 3.56e12 holes/cm2, not 5e12."""
    import numpy as np
    from measurements import equilibrium_carriers
    y = np.linspace(0, 3e-4, 6001)
    net = np.where(y < 0.5e-4, 1e20, np.where(y < 1.0e-4, -1e17, 1e16))
    n, p = equilibrium_carriers(y, net)
    base = (y > 0.5e-4) & (y < 1.0e-4)
    holes = np.trapezoid(np.where(base, p, 0), y)
    assert abs(holes / 3.56e12 - 1) < 0.03, holes
    assert abs(n[-1] / 1e16 - 1) < 1e-3 and abs(p[base].max() / 1e17 - 1) < 1e-3, (n[-1], p[base].max())


def main():
    for bad in (('1', 'SiO2', 'n', 'junction'), ('1', 'Si', 'x', 'junction'), ('1', 'Si', 'n', '-1')):
        try:
            Measurement.from_dict({'kind': 'Sheet resistance', 'settings': list(bad)})
        except ValueError:
            pass
        else:
            raise AssertionError(f'accepted {bad}')
    uneven_interface()
    depleted_pinch()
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
    final = ROOT / 'decks/rit_advcmos2014/results/full_wide_20261121/nmos/metal1.str'
    if final.is_file():
        for settings, expected in ((['3.9', 'Si', 'n', 'junction'], 25.7), (['5.0', 'Poly', 'n', 'junction'], 21.5)):
            rows = evaluate(Measurement.from_dict({'kind': 'Sheet resistance', 'settings': settings}), final)[1]
            assert rows[0][-1] == 'OK' and abs(rows[0][0] - expected) < 0.1, (settings, rows)
        rows = evaluate(Measurement.from_dict({'kind': 'Sheet resistance',
                                               'settings': ['3.9', 'Si', 'p', 'junction']}), final)[1]
        assert rows[0][-1].startswith('No p-type layer'), rows
    else:
        print('SKIP sheet resistance values: no stored rit_advcmos2014 NMOS structure')
    print('PASS measurement recipes: sheet resistance and transfer metrics')


if __name__ == '__main__':
    main()
