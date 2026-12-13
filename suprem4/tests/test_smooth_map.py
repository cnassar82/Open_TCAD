#!/usr/bin/env python3
"""Smooth 2D maps (interpolated between the nodes) and the report's @curve vbs= / ymin= options."""
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem_viewer')]
import matplotlib  # noqa: E402

matplotlib.use('Agg')
from matplotlib.figure import Figure  # noqa: E402
import suprem_viewer as v  # noqa: E402

GNUPLOT = "# Variables:\n#\t1\tVapp(gate) [V]\n#\t2\tI(drain) [A]\n0 1e-12\n1 {top}\n"


def structure():
    """Silicon (nodes 0-5) under oxide (nodes 3-7): nodes 3, 4, 5 lie on the interface, each with a
    silicon and an oxide value; a junction runs through the silicon."""
    points = np.array([[0, 1], [1, 1], [2, 1], [0, 0], [1, 0], [2, 0], [0, -1], [2, -1]], float)
    triangles = np.array([[0, 1, 4], [0, 4, 3], [1, 2, 5], [1, 5, 4], [3, 4, 6], [4, 5, 7], [4, 7, 6]])
    regions = {1: v.Region(1, 3, 'Silicon'), 2: v.Region(2, 1, 'Oxide')}
    net = {0: -1e16, 1: -1e16, 2: 1e18, 3: 1e17, 4: 1e19, 5: 1e20}
    solutions = {(node, 3): np.array([max(value, 0.0), max(-value, 0.0)]) for node, value in net.items()}
    solutions.update({(node, 1): np.array([1e15, 0.0]) for node in (3, 4, 5, 6, 7)})
    return v.SupremStructure(Path('t.str'), points, triangles, np.array([1, 1, 1, 1, 2, 2, 2]), regions, [1, 2],
                             ['Arsenic', 'Boron'], solutions)


def main():
    s = structure()
    silicon = v.node_field_values(s, 'NetDoping', 3)
    oxide = v.node_field_values(s, 'NetDoping', 1)
    assert np.allclose(silicon[:6], [-1e16, -1e16, 1e18, 1e17, 1e19, 1e20]) and np.isnan(silicon[6:]).all()
    assert np.allclose(oxide[3:], 1e15) and np.isnan(oxide[:3]).all()   # the interface keeps both sides
    chemical = v.node_field_values(s, None, 3, terms=[('Arsenic', 1.0), ('Boron', -1.0)])
    assert np.allclose(chemical[:6], silicon[:6])

    faces, _ = v.field_display_values(s, v.scalar_values(s, 'NetDoping'), 'NetDoping', True)
    colours = v.field_colour_map(faces, 'NetDoping', True)
    ax = Figure().subplots()
    smooth = v.draw_smooth_field(ax, s, 'NetDoping', colours, True)
    assert smooth is not None and smooth.get_clim() == (colours.vmin, colours.vmax)
    # every node keeps its own value (the refined mesh starts with the original points); the junction
    # is not moved, and the cubic stays within the range of the node values
    silicon_layer, oxide_layer = ax.collections                             # one layer per material
    refined = np.asarray(silicon_layer.get_array())
    expected = v.node_colour_values(silicon, 'NetDoping', True)
    assert len(refined) > 8 and np.allclose(refined[:6], expected[:6])
    assert expected[:6].min() - 1e-9 <= refined.min() and refined.max() <= expected[:6].max() + 1e-9
    assert np.allclose(oxide_layer.get_array(), v.node_colour_values(np.array([1e15]), 'NetDoping', True)[0])
    # a field the colour map leaves to autoscaling takes the flat map's limits, not each material's range
    log_boron, _ = v.field_display_values(s, v.scalar_values(s, 'Boron'), 'Boron', True)
    plain = v.field_colour_map(log_boron, 'Boron', True)
    ax = Figure().subplots()
    flat = ax.tripcolor(s.points[:, 0], s.points[:, 1], s.triangles, facecolors=plain.values)
    layer = v.draw_smooth_field(ax, s, 'Boron', plain, True, limits=flat.get_clim())
    assert layer.get_clim() == flat.get_clim()

    # @curve vbs=0 keeps the curves without a body bias; ymin= limits the value axis
    from project_report import ProjectReportRenderer

    with tempfile.TemporaryDirectory() as tmp:
        case = Path(tmp) / 'case-001'
        test = case / 'electrical/tr/case-001'
        test.mkdir(parents=True)
        curves = []
        for index, vbs in enumerate((0.0, -1.0, -2.0)):
            (test / f'tr_{index}.dat').write_text(GNUPLOT.format(top=1e-5 * (index + 1)))
            curves.append({'name': f'VBS = {vbs:g} V', 'file': f'tr_{index}.dat', 'role': 'linear', 'vbs': vbs})
        (test / 'tr_high.dat').write_text(GNUPLOT.format(top=1e-4))
        curves.append({'name': 'high', 'file': 'tr_high.dat', 'role': 'high'})
        (test / 'tr.measurement.json').write_text(json.dumps(
            {'x': 'Vapp(gate) [V]', 'y': 'I(drain) [A]', 'curves': curves}))
        renderer = ProjectReportRenderer({'nmos': (case, {})}, Path(tmp))
        drawn = []
        renderer.figure = lambda figure, caption: drawn.append(figure) or ''
        renderer.curve(['tr'], {'device': 'nmos', 'vbs': '0', 'ymin': '1e-13'})
        renderer.curve(['tr'], {'device': 'nmos', 'vbs': '0,2', 'role': 'linear'})
        renderer.curve(['tr'], {'device': 'nmos'})
        names = [[line.get_label().split(' · ')[-1] for line in f.axes[0].get_lines()] for f in drawn]
        assert names == [['VBS = 0 V', 'high'], ['VBS = 0 V', 'VBS = -2 V'],
                         ['VBS = 0 V', 'VBS = -1 V', 'VBS = -2 V', 'high']], names
        assert np.isclose(drawn[0].axes[0].get_ylim()[0], 1e-13)
        try:
            renderer.curve(['tr'], {'device': 'nmos', 'vbs': 'zero'})
            raise AssertionError('vbs=zero accepted')
        except ValueError as error:
            assert 'vbs=' in str(error)
    print('PASS smooth maps (per-material node values, node values kept, flat limits) and @curve vbs=/ymin=')


if __name__ == '__main__':
    main()
