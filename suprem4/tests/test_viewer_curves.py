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

    [(label, x_name, y_name, x, y)] = v.read_overlay_csv(reference / "ic.csv")
    assert (label, x_name, y_name) == ("ic", "x (V)", "y (A)") and np.allclose(y, [1e-9, 1e-8])
    series = v.read_overlay_csv(reference / "two.csv")
    assert [s[0] for s in series] == ["two · B", "two · P"] and np.isnan(series[1][4][1])

    (reference / "cut.csv").write_text("distance_um,x_um,y_um,log10(NetDoping)\n0,1,0,18\n0.1,1,0.1,17\n")
    [(label, _, y_name, x, y)] = v.read_overlay_csv(reference / "cut.csv")   # a saved line profile
    assert y_name == "log10(NetDoping)" and np.allclose(y, [18, 17])

    columns = v._workbench_module("curves").read_table(case / "gummel.dat")[0]
    assert v.is_terminal_table(columns) and not v.is_terminal_table(["x (V)", "y (A)"])
    assert v.result_label(case / "gummel.measurement.json") == "case · gummel"
    assert v.result_label(case / "gummel.dat") == "case · gummel"
    assert v.result_label(reference / "ic.csv") == "ic"

    assert v.reference_csv_dir(case / "gummel.dat") == reference.resolve()
    assert v.reference_csv_dir(Path("/")) is None
    assert np.allclose(v.overlay_profile_values(np.array([-1e18, 1e16]), True, False), [18, 16])
    assert np.allclose(v.overlay_profile_values(np.array([-1e18, 1e16]), False, True), [1e18, 1e16])
    assert np.allclose(v.overlay_profile_values(np.array([-1e18, 1e16]), False, False), [-1e18, 1e16])
    print("PASS viewer electrical results and CSV overlays")


if __name__ == "__main__":
    main()
