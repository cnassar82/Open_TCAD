#!/usr/bin/env python3
"""Project reports: every new directive renders, across two devices, with reference overlays."""
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem_viewer'), str(ROOT / 'suprem4/tests')]
try:
    import gdstk  # noqa: F401
    import mistune  # noqa: F401
except ImportError as error:
    print(f'SKIP project report: {error.name} is not installed')
    sys.exit(0)
from electrical import MEASUREMENTS, collect_measurements, measurement_cards  # noqa: E402
from deck_report import write_report  # noqa: E402
from project_report import ProjectReportRenderer, write_project_report  # noqa: E402
from test_transfer_metrics import write_curve  # noqa: E402

STRUCTURE = ROOT / 'decks/rit_advcmos2014/results/full_wide_20261121/nmos/metal1.str'
PDF = 'process_flows/RIT/advanced-cmos/AdvCmos2014_0p25um.pdf'

NOTES = f'''#| # Project report test
#| @layout device=nmos,pmos
#| @step study-device.str device=nmos,pmos depth=1 title="After metal 1"
#| @pdfpage {PDF} 47 crop=0,0.1,1,0.9 title="RIT Athena/Atlas results"
#| @profile study-device.str 5.0 0 5.0 1.0 start=silicon device=nmos,pmos ref=reference/test.json#chan
#| @curve tr device=nmos,pmos ref=reference/test.json#idvg scale=log
#| @trend tr.VT_lin_V device=nmos,pmos x=gate_length_um ref=reference/test.json#vtl
#| @trend tr.VT_lin_V device=nmos,pmos x=gate_length_um vbs=0 ref=reference/test.json#vtl
#| @check "Gate oxide" study-device.str '{{"kind":"Film thickness","settings":["5.0","SiO2"]}}' device=nmos nominal=0.0100 unit=µm
#| @check "VT (linear)" tr.measurement.json '{{"kind":"Transfer metric","settings":["VT_lin_V"]}}' device=nmos ref=reference/test.json#vt unit=V
#| @check "Source Rs" study-device.str '{{"kind":"Sheet resistance","settings":["3.9","Si","n","junction"]}}' device=pmos nominal=25 unit=ohm/sq
#| @models
#| @value tr.measurement.json result.SS_mV_dec device=pmos title=SS unit=mV/dec
method fermi
boron Dip.0=0.41
'''

REFERENCE = {
    'sources': {'advcmos': {'citation': 'L. Fuller, RIT Advanced CMOS 2014 (AdvCmos2014_0p25um.pdf)'}},
    'items': [
        {'id': 'chan', 'kind': 'profile', 'provenance': 'rit_simulation', 'label': 'Athena channel',
         'source': {'pdf': 'advcmos', 'page': 48}, 'series': [[0, 3e17], [0.2, 1e17], [0.5, 2e16]]},
        {'id': 'idvg', 'kind': 'idvg', 'provenance': 'measured', 'label': 'Id-Vg',
         'source': {'pdf': 'advcmos', 'page': 47}, 'series': [[0.5, 1e-9], [1.0, 2e-5], [1.5, 6e-5]]},
        {'id': 'vtl', 'kind': 'vt_vs_l', 'provenance': 'target', 'label': 'Vt target', 'value': 0.6,
         'source': {'pdf': 'advcmos', 'page': 6}},
        {'id': 'vt', 'kind': 'scalar', 'provenance': 'rit_simulation', 'label': 'Atlas VT', 'value': 0.62,
         'source': {'pdf': 'advcmos', 'page': 47}},
    ]}


def main():
    if not STRUCTURE.is_file():
        print('SKIP project report: no stored rit_advcmos2014 NMOS structure')
        return
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        deck_dir = tmp / 'deck'
        (deck_dir / 'reference').mkdir(parents=True)
        (deck_dir / 'reference/test.json').write_text(json.dumps(REFERENCE))
        layout = deck_dir / 'layout'
        shutil.copytree(ROOT / 'decks/rit_advcmos2014/layout', layout, ignore=shutil.ignore_patterns('__pycache__'))
        devices = json.loads((layout / 'devices.json').read_text())
        devices['devices']['nmos']['gate_length_um'] = 0.5
        devices['devices']['pmos']['gate_length_um'] = 0.4
        (layout / 'devices.json').write_text(json.dumps(devices))
        folder = tmp / 'run'
        batch = {'cases': []}
        for index, (device, vt) in enumerate((('nmos', 0.6), ('pmos', 0.7)), start=1):
            case = folder / f'case-{index:03}'
            electrical = case / 'electrical/tr/case-001'
            electrical.mkdir(parents=True)
            shutil.copyfile(STRUCTURE, case / 'study-device.str')
            values = {'drain': 'drain', 'gate': 'gate', 'source': 'source', 'prefix': 'tr', 'drain_bias': '0.05',
                      'start': '0', 'stop': '2', 'criterion': '1e-7', 'sweep_step': '0.01', 'ramp_step': '0.1'}
            cards = measurement_cards(MEASUREMENTS[1], values)
            write_curve(electrical / 'tr.dat', 1, 0.05, 0, vt)
            (electrical / 'device.inp').write_text(cards + '\n')
            collect_measurements(electrical, electrical / 'device.inp', 'Completed')
            batch['cases'].append({'name': case.name, 'status': 'Completed', 'values': {'device': device}})
        project = {'process': NOTES, 'layout': str(layout / 'devices.json'), 'source_dir': str(deck_dir),
                   'device_models': {'mobility': 'IALM', 'vandort': True}}
        preview = write_report(tmp / 'preview.html', NOTES, deck_dir=deck_dir,   # Report -> Preview (no run data)
                               renderer=ProjectReportRenderer({}, deck_dir, layout=layout / 'devices.json',
                                                              allow_empty=True))
        assert preview == [], preview
        output = tmp / 'report.html'
        warnings = write_project_report(output, project, batch, folder, title='Test')
        html = output.read_text()
        if len(sys.argv) > 1:   # keep the rendered report for a visual check
            shutil.copyfile(output, sys.argv[1])
        # A device without a finished case: several-device directives draw the others and say which is
        # missing; a directive for that device alone, or for no finished device, still fails.
        missing = dict(project, process='#| @step study-device.str device=nmos,ghost,pmos depth=1 title=Partial\n'
                                         '#| @curve tr device=ghost,pmos scale=log\n'
                                         '#| @value tr.measurement.json result.SS_mV_dec device=ghost\n'
                                         '#| @step study-device.str device=ghost,phantom\n')
        partial = write_project_report(tmp / 'partial.html', missing, batch, folder, title='Partial')
        partial_html = (tmp / 'partial.html').read_text()
    assert partial_html.count('<figure>') == 2, partial_html.count('<figure>')   # the step and the curve
    assert len(partial) == 4, partial
    assert sum('Not drawn: ghost (no finished case' in w for w in partial) == 2, partial
    assert partial_html.count('Not drawn: ghost') == 2
    assert "No finished case for device 'ghost'" in partial[2] and "'ghost', 'phantom'" in partial[3], partial
    assert warnings == [], warnings
    assert html.count('<table class="checks">') == 1 and html.count('<tr class="') == 3, 'one scorecard, 3 rows'
    assert 'class="agrees"' in html and 'RIT simulation: L. Fuller' in html
    assert html.count('<figure>') == 7, html.count('<figure>')   # layout, step, pdf page, profile, curve, 2 trends
    assert 'After metal 1' in html                                 # the @step cross-section of both devices
    assert 'boron Dip.0=0.41' in html and 'IALM' in html
    print('PASS project report: preview, layout, process step, PDF page, profiles, curves, trend, scorecard, models across devices')


if __name__ == '__main__':
    main()
