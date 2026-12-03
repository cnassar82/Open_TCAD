#!/usr/bin/env python3
"""Check the workbench DOE analysis: table parsing, coding, effects and the response-surface fit."""
import csv
from pathlib import Path
import sys
import tempfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'workbench'))
import doe_analysis as d


def vt(dose, energy, device):
    u = np.log10(dose / 1e12)
    return 0.4 + 0.3 * u + 0.01 * (energy - 30) - 0.0005 * (energy - 30) ** 2 + 0.002 * u * (energy - 30) \
        + (0.1 if device == 'pmos' else 0)


rows = []
for device in ('nmos', 'pmos'):
    for dose in (1e12, 3e12, 1e13):
        for energy in (20, 30, 40):
            failed = device == 'nmos' and dose == 3e12 and energy == 30
            rows.append({'factor.device': device, 'factor.dose': f'{dose:g}', 'factor.energy': str(energy),
                         'factor.fixed': '5', 'case': f'case-{len(rows) + 1:03}', 'run_status': 'Completed',
                         'phase': 'done', 'process_reused_from': '',
                         'transfer.VT_V': '' if failed else f'{vt(dose, energy, device):.9f}', 'transfer.status': 'ok',
                         'measure.xj.value': '0.1', 'measure.xj.status': 'ok'})
with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / 'doe-responses.csv'
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, rows[0])
        writer.writeheader()
        writer.writerows(rows)
    table = d.read_table(path)

assert list(table.responses) == ['transfer.VT_V', 'xj'] and set(table.devices) == {'nmos', 'pmos'}
data = d.select(table, 'transfer.VT_V', 'nmos')
assert [(f.name, f.log) for f in data.factors] == [('dose', True), ('energy', False)]   # 'fixed' does not vary
assert len(data.y) == 8 and data.dropped == 1
assert abs(data.factors[0].code(1e12) + 1) < 1e-12 and abs(data.factors[0].decode(1.0) - 1e13) / 1e13 < 1e-12
assert [f.log for f in d.select(table, 'transfer.VT_V', 'nmos', log_decades=False).factors] == [False, False]

effects = d.main_effects(data)
levels, means = effects['energy']
assert list(levels) == [20, 30, 40] and abs(means[0] - np.mean([vt(x, 20, 'nmos') for x in (1e12, 3e12, 1e13)])) < 1e-9

model = d.fit(data)   # 8 cases: linear + interaction + both squares = 6 terms
assert len(model.terms) == 6 and model.r2 > 1 - 1e-9, (model.terms, model.r2)
for dose, energy in ((3e12, 30), (2e12, 25), (8e12, 37)):
    assert abs(model.predict({'dose': dose, 'energy': energy}) - vt(dose, energy, 'nmos')) < 1e-6
ranked, linear = d.sensitivity(data)
assert ranked[0][0].name == 'dose' and abs(ranked[0][1] - 0.3) < 0.01 and linear.adj_r2 is not None

# Fewer cases than quadratic terms: interactions and squares are dropped first.
small = d.Data(data.factors, data.y[:4], data.cases[:4], 0)
for f in small.factors:
    f.values = f.values[:4]
assert len(d.fit(small).terms) == 3, d.fit(small).terms
pmos = d.fit(d.select(table, 'transfer.VT_V', 'pmos'))
assert abs(pmos.predict({'dose': 1e12, 'energy': 30}) - vt(1e12, 30, 'pmos')) < 1e-6
print('PASS DOE analysis table, coding, effects, sensitivity and response surface')
