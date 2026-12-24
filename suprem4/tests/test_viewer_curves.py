#!/usr/bin/env python3
"""Structure viewer: electrical results (Genius .dat, CSV, *.measurement.json) and CSV overlays."""
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem_viewer')]
import suprem_viewer as v  # noqa: E402

GNUPLOT = """# Title: Gnuplot File Created by Genius TCAD Simulation
# Variables:
#\t1\tVapp(base) [V]
#\t2\tI(base) [A]
#\t3\tI(collector[c_to_r1]) [A]
#\t4\tI(collector[c_to_r2]) [A]
0.0 1e-15 1e-14 2e-14
0.5 1e-9 1e-7 2e-7
"""

# A breakdown curve of the curve tracer: Vapp is the voltage in front of its load resistor, P the device's own
TRACE = """# Title: Gnuplot File Created by Genius TCAD Simulation
#
# Plotname: DC curve trace
# Variables:
#\t1\tVapp(source[r0_to_source]) [V]
#\t2\tP(source[r0_to_source]) [V]
#\t3\tI(source[r0_to_source]) [A]
#\t4\tVapp(drain[drain_to_r0]) [V]
#\t5\tP(drain[drain_to_r0]) [V]
#\t6\tI(drain[drain_to_r0]) [A]
0 0 0 0 0 0
0 0 -1e-13 26 26 1e-13
0 0 -4e-10 52390 27.09 4e-10
0 0 -7e-8 1486 27.1 7e-8
0 0 -2e-5 33.4 27.8 2e-5
"""


def main():
    tmp = Path(tempfile.mkdtemp())
    case = tmp / "flow" / "case" / "electrical" / "gummel"
    case.mkdir(parents=True)
    (case / "gummel.dat").write_text(GNUPLOT)
    (case / "gummel.measurement.json").write_text(json.dumps({
        "kind": "Gummel (IC, IB–VBE)", "x": "Vapp(base) [V]", "y": "I(collector) [A]",
        "curves": [{"name": "IC", "file": "gummel.dat", "y": "I(collector) [A]"},
                   {"name": "IB", "file": "gummel.dat", "y": "I(base) [A]"},
                   {"name": "not run", "file": "missing.dat"}]}))
    reference = tmp / "flow" / "reference" / "csv"
    reference.mkdir(parents=True)
    (reference / "ic.csv").write_text("x (V),y (A)\n0.4,1e-9\n0.5,1e-8\n")
    (reference / "two.csv").write_text("depth,B,P\n0,1e18,1e15\n0.1,1e17,\n")

    assert v.is_curve_file(case / "gummel.dat") and v.is_curve_file(case / "gummel.measurement.json")
    assert not v.is_curve_file(tmp / "device.str") and not v.is_curve_file(tmp / "other.json")
    assert v.terminal_column("I(collector[c_to_r1]) [A]") == "I(collector) [A]"

    sources, preferred = v.load_curve_sources(case / "gummel.measurement.json")
    assert [s.label for s in sources] == ["IC", "IB"], sources          # curves not yet run are skipped
    assert preferred == ("Vapp(base) [V]", "I(collector) [A]")
    assert v.curve_column_names(sources) == ["Vapp(base) [V]", "I(base) [A]", "I(collector) [A]"]
    ic = v.curve_values(sources[0], sources[0].y)
    assert np.allclose(ic, [3e-14, 3e-7]), ic                           # summed over the boundaries
    assert v.curve_values(sources[0], "Vapp(emitter) [V]") is None

    plain, preferred = v.load_curve_sources(case / "gummel.dat")
    assert preferred is None and len(plain) == 1 and plain[0].y is None
    assert v.swept_voltage(plain[0], v.curve_column_names(plain)) == "Vapp(base) [V]"

    # without a test's own axes: the device's voltage for a traced curve, the applied one for a sweep
    # (whose P differs from Vapp by the drop in the device's own contact resistance)
    (case / "bvdss.dat").write_text(TRACE)
    (case / "sweep.dat").write_text(TRACE.replace("DC curve trace", "DC transfer characteristic"))
    for name, x_default in (("bvdss.dat", "P(drain) [V]"), ("sweep.dat", "Vapp(drain) [V]")):
        [curve], preferred = v.load_curve_sources(case / name)
        assert preferred is None and v.swept_voltage(curve, v.curve_column_names([curve])) == x_default, name

    [(label, x_name, y_name, x, y)] = v.read_overlay_csv(reference / "ic.csv")
    assert (label, x_name, y_name) == ("ic", "x (V)", "y (A)") and np.allclose(y, [1e-9, 1e-8])
    series = v.read_overlay_csv(reference / "two.csv")
    assert [s[0] for s in series] == ["two · B", "two · P"] and np.isnan(series[1][4][1])

    (reference / "cut.csv").write_text("distance_um,x_um,y_um,log10(NetDoping)\n0,1,0,18\n0.1,1,0.1,17\n")
    [(label, _, y_name, x, y)] = v.read_overlay_csv(reference / "cut.csv")   # a saved line profile
    assert y_name == "log10(NetDoping)" and np.allclose(y, [18, 17])

    # Tab-delimited files with spaces in headers, multi-line metadata/units headers, trailing tabs, and .txt/.tsv/.csv extensions
    (reference / "srp_tab.txt").write_text(
        "Sample: Wafer 3 NMOS S/D\n"
        "Depth (um)\tBoron (cm-3)\t\n"
        "0.0\t1.2e20\t\n"
        "0.25\t3.0e16\t\n"
    )
    [(label, x_name, y_name, x, y)] = v.read_overlay_csv(reference / "srp_tab.txt")
    assert (label, x_name, y_name) == ("srp_tab", "Depth (um)", "Boron (cm-3)"), (label, x_name, y_name)
    assert np.allclose(x, [0.0, 0.25]) and np.allclose(y, [1.2e20, 3.0e16])

    (reference / "iv_units.tsv").write_text(
        "Keithley Export\n\n"
        "Vg\tId\tIg\n"
        "(V)\t(A)\t(A)\n"
        "0.0\t1e-12\t1e-15\n"
        "1.0\t2e-5\t2e-15\n"
    )
    s_tsv = v.read_overlay_csv(reference / "iv_units.tsv")
    assert [s[0] for s in s_tsv] == ["iv_units · Id (A)", "iv_units · Ig (A)"], [s[0] for s in s_tsv]
    assert s_tsv[0][1] == "Vg (V)" and np.allclose(s_tsv[0][4], [1e-12, 2e-5])

    (reference / "tab_named_csv.csv").write_text("Gate Voltage [V]\tDrain Current [A]\n0.5\t1e-9\n1.0\t5e-5\n")
    [(label, x_name, y_name, x, y)] = v.read_overlay_csv(reference / "tab_named_csv.csv")
    assert (x_name, y_name) == ("Gate Voltage [V]", "Drain Current [A]") and np.allclose(y, [1e-9, 5e-5])

    (reference / "comment_hdr.dat").write_text("# Depth (um)\tNet Doping (cm-3)\n0.0\t1e19\n0.2\t1e16\n")
    [(label, x_name, y_name, x, y)] = v.read_overlay_csv(reference / "comment_hdr.dat")
    assert (x_name, y_name) == ("Depth (um)", "Net Doping (cm-3)") and np.allclose(y, [1e19, 1e16])

    columns = v._workbench_module("curves").read_table(case / "gummel.dat")[0]
    assert v.is_terminal_table(columns) and not v.is_terminal_table(["x (V)", "y (A)"])
    assert v.result_label(case / "gummel.measurement.json") == "case · gummel"
    assert v.result_label(case / "gummel.dat") == "case · gummel"
    assert v.result_label(reference / "ic.csv") == "ic"

    # a family's file names only count its curves: opened alone, each is still named by its bias, from the
    # test's report or, while Genius runs, from its deck
    electrical = v._workbench_module("electrical")
    meta = {"kind": "ID–VDS family", "prefix": "output", "x": "Vapp(drain) [V]", "y": "I(drain) [A]", "curves": [
        {"name": f"VGS = {bias} V", "file": f"output_vg0{i}.dat"} for i, bias in enumerate((-1, -2.5), start=1)]}
    for name, text in (("output.measurement.json", json.dumps(meta)),
                       ("output.inp", electrical.MARKER + json.dumps(meta) + "\nSOLVE Type=Equilibrium\n")):
        family = tmp / "flow" / name.replace(".", "_") / "electrical" / "output"
        family.mkdir(parents=True)
        (family / name).write_text(text)
        for file in ("output_vg01.dat", "output_vg02.dat", "output_vg02_gate.dat", "other.dat"):
            (family / file).write_text(GNUPLOT)
        assert v.load_curve_sources(family / "output_vg02.dat")[0][0].label == "output · VGS = -2.5 V", name
        assert v.result_label(family / "output_vg01.dat").endswith(" · output · VGS = -1 V"), name
        assert v.result_label(family / "output_vg02_gate.dat").endswith("VGS = -2.5 V (gate ramp)"), name
        assert v.load_curve_sources(family / "other.dat")[0][0].label == "other", name

    assert v.reference_csv_dir(case / "gummel.dat") == reference.resolve()
    assert v.reference_csv_dir(Path("/")) is None
    assert np.allclose(v.overlay_profile_values(np.array([-1e18, 1e16]), True, False), [18, 16])
    assert np.allclose(v.overlay_profile_values(np.array([-1e18, 1e16]), False, True), [1e18, 1e16])
    assert np.allclose(v.overlay_profile_values(np.array([-1e18, 1e16]), False, False), [-1e18, 1e16])
    print("PASS viewer electrical results and CSV overlays")


if __name__ == "__main__":
    main()
