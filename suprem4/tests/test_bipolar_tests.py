#!/usr/bin/env python3
"""Bipolar test cards (test gummel, test icvce): parsing, Genius cards, and extraction on known data."""
import json
import math
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'workbench')]
import device_deck  # noqa: E402
from electrical import FAMILY, GUMMEL, MARKER, collect_measurements, gummel_result, measurement_cards  # noqa: E402
from measurements import Measurement, evaluate  # noqa: E402

VT = 0.025852


def main():
    deck = device_deck.parse("""CONTACT Type=OhmicContact ID=emitter
CONTACT Type=OhmicContact ID=base
CONTACT Type=OhmicContact ID=collector
test gummel vce=2 vbe.stop=0.9
test icvce ib=1e-7,2e-7 vce.stop=5
""")
    (gk, gv, _), (fk, fv, _) = [(t["kind"], t["values"], t["cards"]) for t in deck.tests]
    assert (gk, fk) == (GUMMEL, FAMILY)
    gummel, family = measurement_cards(gk, gv), measurement_cards(fk, fv)
    assert "VScan=collector VStart=0 VStep=0.1 VStop=2 out.prefix=gummel_vce" in gummel
    assert "VScan=base VStart=0 VStep=0.02 VStop=0.9 out.prefix=gummel" in gummel
    assert "IScan=base IStart=0 IStep=2e-08 IStop=1e-07" in family
    assert "IScan=base IStart=1e-07 IStep=2e-08 IStop=2e-07" in family
    assert device_deck.test_card(fk, fv) == "test icvce ib=1e-7,2e-7 vce.stop=5"
    for bad in ("test icvce ib=1e-7,-1e-7 vce.stop=5", "test gummel vce=2"):
        try:
            kind, values = (lambda t: (t["kind"], t["values"]))(device_deck.test(device_deck.tokens(bad)[1], 1))
            measurement_cards(kind, values)
        except ValueError:
            continue
        raise AssertionError(f"accepted: {bad}")

    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        # IC = 1e-17 exp(V/Vt), IB with ideality 1.5; IC = 100 IB (1 + VCE/50) on the family
        rows = [(v, 1e-17 * math.exp(v / VT), 1e-19 * math.exp(v / (1.5 * VT))) for v in [i * 0.02 for i in range(46)]]
        (folder / "gummel.dat").write_text("# \t1\tVapp(base) [V]\n# \t2\tI(collector) [A]\n# \t3\tI(base) [A]\n"
                                           + "".join(f"{v} {c} {b}\n" for v, c, b in rows))
        for index, ib in ((1, 1e-7), (2, 2e-7)):
            (folder / f"icvce_ib{index:02}.dat").write_text(
                "# \t1\tVapp(collector) [V]\n# \t2\tI(collector) [A]\n"
                + "".join(f"{v} {100 * ib * (1 + v / 50)}\n" for v in [i * 0.1 for i in range(51)]))
        deck_file = folder / "deck.inp"
        deck_file.write_text(gummel.splitlines()[0] + "\n" + family.splitlines()[0] + "\n")
        assert not collect_measurements(folder, deck_file, "Completed")
        g = json.loads((folder / "gummel.measurement.json").read_text())["result"]
        f = json.loads((folder / "icvce.measurement.json").read_text())["result"]
        assert abs(g["NF"] - 1) < 1e-6 and abs(g["NE"] - 1.5) < 1e-6, g
        assert abs(g["IS_A"] / 1e-17 - 1) < 1e-6, g
        assert abs(f["beta"] - 110) < 1e-6 and abs(f["VA_V"] + 50) < 1e-6, f
        # the report's @check / DOE response recipe reads both results
        for name, key, want in (("gummel", "NF", 1.0), ("icvce", "VA_V", -50.0)):
            spec = Measurement.from_dict({"kind": "Bipolar metric", "settings": [key]})
            (_, found) = evaluate(spec, folder / f"{name}.measurement.json")
            assert found[0][1] == "OK" and abs(found[0][0] - want) < 1e-6, found
        # base-collector leakage: IC carries a 2 pA floor and IB a -0.3 pA one that reverses it at low VBE;
        # the gain and the ideality fits see the forward currents only
        leaky = folder / "leaky"
        leaky.mkdir()
        (leaky / "gummel.dat").write_text("# \t1\tVapp(base) [V]\n# \t2\tI(collector) [A]\n# \t3\tI(base) [A]\n" + "".join(
            f"{v} {c + 2e-12} {b - 3e-13}\n" for v, c, b in rows))
        g = gummel_result(leaky, {"base": "base", "collector": "collector", "prefix": "gummel",
                                  "curves": [{"file": "gummel.dat"}]})
        assert abs(g["IC_leak_A"] - 2e-12) < 1e-15 and abs(g["NF"] - 1) < 0.01 and abs(g["NE"] - 1.5) < 0.02, g
        assert abs(g["beta_max"] / (100 * math.exp(0.9 / (3 * VT))) - 1) < 0.01, g
        assert g["NF_fit_A"][1] == 1e-7, g   # the default range had enough points
        # a 1 nA collector floor starts the default range at 1e-7 A: the fit extends up to a decade
        # below the largest current instead of dropping NF and IS
        leakier = folder / "leakier"
        leakier.mkdir()
        (leakier / "gummel.dat").write_text("# \t1\tVapp(base) [V]\n# \t2\tI(collector) [A]\n# \t3\tI(base) [A]\n"
                                            + "".join(f"{v} {c + 1e-9} {b}\n" for v, c, b in rows))
        g = gummel_result(leakier, {"base": "base", "collector": "collector", "prefix": "gummel",
                                    "curves": [{"file": "gummel.dat"}]})
        assert g["NF_fit_A"][1] > 1e-7 and abs(g["NF"] - 1) < 0.01 and abs(g["IS_A"] / 1e-17 - 1) < 0.05, g
        try:
            evaluate(Measurement.from_dict({"kind": "Transfer metric", "settings": ["VT_V"]}),
                     folder / "gummel.measurement.json")
            raise AssertionError("Transfer metric read a Gummel result")
        except ValueError:
            pass
    assert gummel.startswith(MARKER)
    print("PASS bipolar tests: gummel and icvce cards, NF/NE/IS, gain and Early voltage, Bipolar metric recipe")


if __name__ == "__main__":
    main()
