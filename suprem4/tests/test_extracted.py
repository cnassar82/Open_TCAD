#!/usr/bin/env python3
"""Extracted Results (workbench/extracted.py): electrical test results and the deck's @check / @measure rows."""
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
os.environ['XDG_CONFIG_HOME'] = tempfile.mkdtemp()   # before tcad_paths is imported
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem4/tools'), str(ROOT / 'suprem_viewer')]
import extracted  # noqa: E402

RESULT = {"status": "criterion_reached", "criterion_A": 1e-7, "Vds_V": 0.05, "VT_V": 0.52, "VT_lin_V": 0.48,
          "SS_mV_dec": 84.0, "DIBL_mV_V": 61.0, "Ion_A": 3e-4, "Ion_Vgs_V": 3.3, "Ioff_A": 2e-12,
          "Ioff_Vgs_V": 0.0, "gamma_V05": [0.4, 0.41], "gamma_vbs1_V05": 0.4, "max_abs_Id_A": 3e-4}
VT_LIN = '{"kind":"Transfer metric","settings":["VT_lin_V"]}'
SS = '{"kind":"Transfer metric","settings":["SS_mV_dec"]}'
DECK = f"""#| # Test
#| @check "NMOS VT" transfer.measurement.json '{VT_LIN}' device=nmos ref=reference/r.json#vt unit=V
#| @check "PMOS VT" transfer.measurement.json '{VT_LIN}' device=pmos nominal=-0.5 unit=V
#| @check "Swing" transfer.measurement.json '{SS}' nominal=60 unit=mV/dec
#| @measure transfer.measurement.json '{SS}'
#| @check "Missing" nothing.str '{{"kind":"Film thickness","settings":["1","SiO2"]}}' nominal=0.01
line x loc=0
"""


def main():
    tmp = Path(tempfile.mkdtemp())
    case, deck_dir = tmp / 'case-001', tmp / 'deck'
    test = case / 'electrical/transfer/case-001'
    test.mkdir(parents=True)
    (test / 'transfer.measurement.json').write_text(json.dumps(
        {"kind": "ID–VGS transfer", "prefix": "transfer", "curves": [], "result": RESULT}))
    bad = case / 'electrical/bvdss/case-001'
    bad.mkdir(parents=True)
    (bad / 'bvdss.measurement.json').write_text(json.dumps(
        {"kind": "BVDSS", "prefix": "bvdss", "curves": [], "result": {"status": "criterion_not_reached"}}))
    (deck_dir / 'reference').mkdir(parents=True)
    (deck_dir / 'reference/r.json').write_text(json.dumps({"items": [
        {"id": "vt", "kind": "scalar", "provenance": "measured", "label": "VT", "value": 0.5,
         "source": {"pdf": "x.pdf", "page": 3}}], "sources": {"x.pdf": {"citation": "Report X"}}}))
    (case / 'process.in').write_text(DECK)

    rows = extracted.case_rows(case, case / 'process.in', deck_dir, 'nmos')
    by = {(row.group, row.quantity): row for row in rows}

    # Deck checks: device filter, ref= with citation and deviation, nominal=, unresolved file.
    vt = by['Deck checks', 'NMOS VT']
    assert vt.value == 0.48 and vt.reference == 0.5 and vt.deviation == '-4.0%' and vt.assessment == 'agrees', vt
    assert vt.source.startswith('Measured: Report X, p. 3'), vt.source
    assert ('Deck checks', 'PMOS VT') not in by, 'device=pmos must not apply to the nmos case'
    swing = by['Deck checks', 'Swing']
    assert swing.reference == 60 and swing.assessment == 'differs', swing      # 84 vs 60: +40 %
    assert by['Deck checks', 'Missing'].value is None and 'not in this case' in by['Deck checks', 'Missing'].assessment
    assert by['Deck measurements', 'Transfer metric · transfer.measurement.json'].value == 84.0

    # Every electrical result, with units per µm of width and its conditions; context keys are not rows.
    group = 'ID–VGS transfer · transfer'
    assert by[group, 'VT (|ID| criterion)'].detail == '|ID| = 1e-07 A/µm'
    assert by[group, 'Ion'].unit == 'A/µm' and by[group, 'Ion'].detail == 'VGS = 3.3 V'
    assert by[group, 'DIBL'].value == 61.0 and by[group, 'DIBL'].unit == 'mV/V'
    assert by[group, 'Body effect γ (|VBS| = 1 V)'].value == 0.4
    names = {quantity for g, quantity in by if g == group}
    assert not names & {'criterion_A', 'max_abs_Id_A', 'Ion_Vgs_V', 'Vds_V', 'gamma_V05'}, names
    assert by['BVDSS · bvdss', 'Status'].detail == 'criterion not reached'

    # Order: deck checks first (in deck order), then the electrical tests.
    assert [row.quantity for row in rows[:4]] == ['NMOS VT', 'Swing', 'Transfer metric · transfer.measurement.json',
                                              'Missing'], [r.quantity for r in rows[:4]]
    print('extracted results: electrical metrics, deck checks, device filter, references, failures OK')


if __name__ == '__main__':
    main()
