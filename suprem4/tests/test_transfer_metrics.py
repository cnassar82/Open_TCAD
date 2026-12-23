#!/usr/bin/env python3
"""ID-VGS test cards (body bias, DIBL) and transfer extraction on synthetic Genius curves."""
import json
import math
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'workbench')]
from electrical import MARKER, MEASUREMENTS, collect_measurements, measurement_cards  # noqa: E402

TRANSFER = MEASUREMENTS[1]


def device_current(vgs, vds, vt, beta=2e-4, ss=0.080):
    """Smooth (softplus, EKV-like) MOSFET: beta*VDS*(VGS - VT - VDS/2) well above threshold, an
    exponential with swing ss (V/decade) below it."""
    vds = abs(vds)
    scale = ss / math.log(10)
    x = (vgs - vt - vds / 2) / scale
    return beta * vds * scale * (x + math.log1p(math.exp(-x)) if x > 30 else math.log1p(math.exp(x)))


def write_curve(path, sign, vds, vbs, vt, step=0.01, stop=2.0, shape_vds=None):
    """A Genius-style table; shape_vds draws the current with another VDS (a saturated subthreshold
    shape for the high-VDS curve, so only the threshold moves)."""
    lines = ['#\t1\tVapp(drain) [V]', '#\t2\tVapp(gate) [V]', '#\t3\tVapp(source) [V]',
             '#\t4\tVapp(body) [V]', '#\t5\tI(drain) [A]']
    for k in range(int(round(stop / step)) + 1):
        vg = k * step
        current = device_current(vg, shape_vds or vds, vt)
        lines.append(f'{sign * vds:.6g} {sign * vg:.6g} 0 {sign * vbs:.6g} {sign * current:.6e}')
    path.write_text('\n'.join(lines) + '\n')


def check(sign):
    values = {'drain': 'drain', 'gate': 'gate', 'source': 'source', 'body': 'body', 'prefix': 'tr',
              'drain_bias': str(sign * 0.05), 'drain_bias_high': str(sign * 3.3), 'start': '0',
              'stop': str(sign * 2.0), 'criterion': '1e-7', 'sweep_step': '0.01', 'ramp_step': '0.1',
              'body_biases': f'0, {-sign * 1}, {-sign * 2}', 'phi_b': '0.8'}
    cards = measurement_cards(TRANSFER, values)
    meta = json.loads(cards.splitlines()[0][len(MARKER):])
    files = [c['file'] for c in meta['curves']]
    assert files == ['tr_vbs01.dat', 'tr_vbs02.dat', 'tr_vbs03.dat', 'tr_high.dat'], files
    # the gate alternates direction across VBS curves (start->stop, stop->start, ...) and returns
    # coarsely to start only if the last VBS curve ended at stop before ramping VDS for DIBL
    assert cards.count('VScan=gate') == 3 + 1 + 1 and 'out.prefix=tr_return' in cards and 'out.prefix=tr_high_ramp' in cards, cards
    gamma, phi, vt0 = 0.5, 0.8, 0.6
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name, vbs in (('tr_vbs01', 0), ('tr_vbs02', 1), ('tr_vbs03', 2)):
            vt = vt0 + gamma * (math.sqrt(phi + vbs) - math.sqrt(phi))
            write_curve(folder / f'{name}.dat', sign, 0.05, -vbs, vt)
        write_curve(folder / 'tr_high.dat', sign, 3.3, 0, vt0 - 0.06 * 3.25, shape_vds=0.05)   # DIBL 60 mV/V
        deck = folder / 'device.inp'
        deck.write_text(cards + '\n')
        assert collect_measurements(folder, deck, 'Completed') == []
        result = json.loads((folder / 'tr.measurement.json').read_text())['result']
    assert result['status'] == 'criterion_reached', result
    assert abs(result['VT_lin_V'] - sign * vt0) < 0.01, result['VT_lin_V']
    assert abs(result['beta_A_V2'] - 2e-4) / 2e-4 < 0.02, result['beta_A_V2']
    assert abs(result['SS_mV_dec'] - 80) < 2, result['SS_mV_dec']
    assert all(abs(g - gamma) < 0.02 for g in result['gamma_V05']), result['gamma_V05']
    assert abs(result['gamma_vbs1_V05'] - gamma) < 0.02 and abs(result['gamma_vbs2_V05'] - gamma) < 0.02
    assert abs(result['DIBL_mV_V'] - 60) < 3, result['DIBL_mV_V']
    assert result['Ion_Vds_V'] == sign * 3.3 and result['Ion_A'] > result['Ioff_A'] > 0
    assert len(result['per_curve']) == 4 and result['per_curve'][1]['Vbs_V'] == -sign * 1


def check_breakdown():
    """The breakdown voltage is the device's own (P), without the drop over the curve tracer's load resistor; a
    current that is lost after breakdown is reported as such."""
    from electrical import breakdown
    columns = ['Vapp(d) [V]', 'P(d) [V]', 'I(d) [A]', 'Vapp(g) [V]', 'P(g) [V]', 'Vapp(s) [V]', 'P(s) [V]']
    test = {'drain': 'd', 'gate': 'g', 'source': 's', 'y': 'I(d) [A]', 'criterion_A': 1e-6, 'target_V': 20.0}

    def curve(points):
        vapp, p, i = zip(*points)
        zero = [0.0] * len(points)
        return [vapp, p, i, zero, zero, zero, zero]

    points = [(0, 0, 0), (5, 5, 1e-15), (10, 10, 3e-15), (13, 13, 3e-14), (40, 13.4, 1e-12), (4e3, 13.5, 1e-7),
              (6e3, 13.5, 1e-5)]
    result = breakdown(columns, curve(points), test)
    assert result['status'] == 'criterion_reached' and result['BVDSS_V'] == 13.5, result      # vertical: P does not move
    negative = [(-a, -b, -i) for a, b, i in points]
    assert breakdown(columns, curve(negative), test)['BVDSS_V'] == -13.5
    result = breakdown(columns[:1] + columns[2:4] + columns[5:6], [curve(points)[k] for k in (0, 2, 3, 5)], test)
    assert 4e3 < result['BVDSS_V'] < 6e3, result                     # a curve without P columns: its Vapp, as before
    lost = points[:5] + [(14, 14, -5e-13), (17, 17, -3e-14), (20, 20, -1e-14)]
    result = breakdown(columns, curve(lost), test)
    assert result['status'] == 'current_lost_after_breakdown' and result['breakdown_near_V'] == 13.4, result
    leakage = [(v, v, i) for v, i in ((1, 2e-17), (2, 1e-17), (3, 4e-17), (4, 1e-17), (20, 3e-17))]
    assert breakdown(columns, curve(leakage), test)['status'] == 'criterion_not_reached'       # noise is no breakdown


def main():
    check_breakdown()
    for sign in (1, -1):
        check(sign)
    # the plain test keeps its old cards and its old result keys
    plain = {'drain': 'd', 'gate': 'g', 'source': 's', 'prefix': 'p', 'drain_bias': '0.05', 'start': '0',
             'stop': '1', 'sweep_step': '0.1', 'ramp_step': '0.05', 'criterion': ''}
    cards = measurement_cards(TRANSFER, plain).splitlines()[1:]
    assert cards == ['SOLVE Type=Equilibrium',
                     'SOLVE Type=DCSWEEP VScan=d VStart=0 VStep=0.05 VStop=0.05 out.prefix=p_prebias',
                     'SOLVE Type=DCSWEEP VScan=g VStart=0 VStep=0.1 VStop=1 out.prefix=p',
                     'EXPORT VTKFile=p_final.vtu'], cards
    for bad, message in (({'body_biases': '0, -1'}, 'body electrode'),
                         ({'body': 'g', 'body_biases': '0'}, 'distinct'),
                         ({'drain_bias_high': '-1'}, 'sign')):
        try:
            measurement_cards(TRANSFER, {**plain, **bad})
        except ValueError as error:
            assert message in str(error), error
        else:
            raise AssertionError(f'accepted {bad}')
    print('PASS transfer metrics: VT (cc, linear), beta, SS, gamma, DIBL, Ion/Ioff for NMOS and PMOS')


if __name__ == '__main__':
    main()
