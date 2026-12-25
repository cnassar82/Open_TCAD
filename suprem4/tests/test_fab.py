#!/usr/bin/env python3
"""Virtual wafer fab: deck cells (fab_flow), node keys, the DOE tree (fab_doe) and its viewer API.

No simulator runs here: cells and keys come from rendering decks, as Run deck renders them.
Run directly (plain asserts) or with pytest.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "workbench"), str(ROOT / "suprem_viewer" / "webapp")]
import fab_doe  # noqa: E402
import fab_flow  # noqa: E402
from deck_points import cards  # noqa: E402

DECK = """option quiet
line x loc=0 spac=0.1 tag=left
line x loc=1 spac=0.1 tag=right
line y loc=0 spac=0.01 tag=top
line y loc=2 spac=0.2 tag=bottom
region silicon xlo=left xhi=right ylo=top yhi=bottom
initialize boron conc=1e15
structure outfile=initial.str
#| @step initial.str title="Start"

# pad oxide
diffuse time=10 temp=1000 dryo2
structure outfile=inside_chain.str
diffuse time=5 temp=1000 nitrogen continue
structure outfile=pad.str
# implant
implant boron dose={{dose=1e13}} energy=30
structure outfile=implant.str
#| ### Implant
# anneal
diffuse time=10 temp=950
select z=boron
structure outfile=anneal.str
quit
"""

FIXED = {"engine": "test-engine", "environment": {}}


def tree(text, design=None, deck=None):
    result = fab_doe.build_tree(deck, text, design or fab_doe.Design(), **FIXED)
    for node in result["nodes"]:     # depth-first numbering: every node holds a contiguous range
        assert node["wafers"] == list(range(node["wafers"][0], node["wafers"][-1] + 1)), node["label"]
    return result


def labels(result, row):
    return [n["label"] for n in result["nodes"] if n["row"] == row]


def keys_of(text, values=None, variants=None):
    flow = fab_flow.parse(text)
    root = fab_flow.root_key(None, text, **FIXED)
    return fab_flow.wafer_keys(flow, values or {}, variants or {}, root)[0]


# ---- cells

def test_implicit_cells():
    flow = fab_flow.parse(DECK)
    assert [c.id for c in flow.cells] == ["initial", "pad", "implant", "anneal"]
    assert [c.title for c in flow.cells] == ["Start", "pad oxide", "Implant", "anneal"]
    # the save inside the diffuse ... continue chain is not a boundary; quit joins the last cell
    assert flow.cells[1].checkpoint == "pad.str"
    assert flow.cells[-1].end == len(flow.lines)
    assert flow.cells[2].factors == ["dose"] and flow.factors == {"dose": "1e13"}
    # the trailing #| notes stay with the cell they describe, the plain comment starts the next
    assert flow.lines[flow.cells[1].start].startswith("# pad oxide")
    assert not flow.problems and not any(c.problems for c in flow.cells)


def test_polygon_and_single_cell():
    deck = DECK.replace("structure outfile=implant.str",
                        "etch oxide start x=0 y=-1\nstructure outfile=poly.str\n"
                        "etch continue x=1 y=-1\netch done x=1 y=0\nstructure outfile=implant.str")
    assert "poly" not in [c.id for c in fab_flow.parse(deck).cells]
    plain = "option quiet\ninitialize boron conc=1e15\nquit\n"
    flow = fab_flow.parse(plain)
    assert len(flow.cells) == 1 and fab_flow.to_text(flow) == plain


def test_round_trip_shipped_decks():
    manifest = json.loads((ROOT / "decks" / "examples.json").read_text())
    examples = manifest.get("supported", manifest.get("examples", []))
    for name in examples:
        text = (ROOT / "decks" / name / "process.in").read_text(encoding="utf-8")
        flow = fab_flow.parse(text)
        assert fab_flow.to_text(flow) == text, name
        assert len(flow.cells) > 1, name
        assert not flow.problems and not any(c.problems for c in flow.cells), name
        # shipped examples carry their cell markers, and no factors or variants: a plain deck
        assert flow.explicit and not flow.factors, name
        deck = ROOT / "decks" / name / "process.in"
        if any(c.variants for c in flow.cells):      # splits need the saved design that says who runs which
            assert fab_doe.design_path(deck).is_file(), name
        if fab_doe.design_path(deck).is_file():
            assert not fab_doe.build_tree(deck, text, fab_doe.load_design(deck))["problems"], name
        explicit = fab_flow.to_text(flow, explicit=True)
        again = fab_flow.parse(explicit)
        assert again.explicit
        assert [(c.id, c.title, c.checkpoint) for c in again.cells] == \
               [(c.id, c.title, c.checkpoint) for c in flow.cells], name
        sig = lambda t: [c.signature for c in cards(t)[1]]
        assert sig(explicit) == sig(text), name           # markers are comments: same deck
        assert fab_flow.to_text(again) == explicit


VARIANT_DECK = """option quiet
line x loc=0 spac=0.1 tag=left
line x loc=1 spac=0.1 tag=right
line y loc=0 spac=0.01 tag=top
line y loc=2 spac=0.2 tag=bottom
region silicon xlo=left xhi=right ylo=top yhi=bottom
initialize boron conc=1e15
#%% cell id=ox title="Oxidation"
# shared comment
#%% variant name=dry
diffuse time=10 temp=1000 dryo2
#%% variant name=wet
#%> diffuse time=10 temp=1000 weto2
#%% cell id=imp title="Implant"
implant boron dose={{dose=1e13}} energy=30
quit
"""


def test_explicit_cells_and_variants():
    flow = fab_flow.parse(VARIANT_DECK)
    assert flow.explicit and [c.id for c in flow.cells] == ["setup", "ox", "imp"]
    ox = flow.cell("ox")
    assert [v.name for v in ox.variants] == ["dry", "wet"] and ox.active_variant == "dry"
    wet = fab_flow.assemble(flow, {"ox": "wet"})
    assert "\ndiffuse time=10 temp=1000 weto2\n" in wet and "#%> diffuse time=10 temp=1000 dryo2" in wet
    assert len(wet.splitlines()) == len(VARIANT_DECK.splitlines())
    skipped = fab_flow.assemble(flow, {"ox": "skip"})
    assert "\ndiffuse" not in skipped and "# shared comment" in skipped
    assert fab_flow.assemble(flow, {"ox": "on"}) == VARIANT_DECK
    both = VARIANT_DECK.replace("#%> diffuse", "diffuse")
    assert any("exactly one variant" in p for c in fab_flow.parse(both).cells for p in c.problems)
    reserved = VARIANT_DECK.replace("name=wet", "name=skip")
    assert any("DOE choices" in p for c in fab_flow.parse(reserved).cells for p in c.problems)


def test_cell_edits():
    # off and on again gives the file back byte for byte, inactive variants included
    off = fab_flow.set_off(VARIANT_DECK, "ox", True)
    flow = fab_flow.parse(off)
    ox = flow.cell("ox")
    assert ox.off and not ox.problems, ox.problems
    assert "#%> #%> diffuse time=10 temp=1000 weto2" in off and "#%% variant name=wet" in off
    assert "\ndiffuse" not in fab_flow.assemble(flow, {})
    assert fab_flow.set_off(off, "ox", False) == VARIANT_DECK
    assert fab_flow.parse(fab_flow.set_off(off, "ox", False)).cell("ox").active_variant == "dry"

    # insert and move keep every cell's lines; markers keep the cells apart
    text, new_id = fab_flow.insert_cell(VARIANT_DECK, 2, "deposit nitride thick=0.1", "Nitride cap")
    flow = fab_flow.parse(text)
    assert new_id == "nitride_cap" and [c.id for c in flow.cells] == ["setup", "ox", "nitride_cap", "imp"]
    assert flow.cell("nitride_cap").title == "Nitride cap" and flow.cell("nitride_cap").commands == ["deposit"]
    again, second = fab_flow.insert_cell(text, 4, "etch nitride all", "Nitride cap")
    assert second == "nitride_cap_2" and fab_flow.parse(again).cells[-1].id == "nitride_cap_2"
    moved = fab_flow.move_cell(text, "imp", 1)
    assert [c.id for c in fab_flow.parse(moved).cells] == ["setup", "imp", "ox", "nitride_cap"]
    assert sorted(moved.splitlines()) == sorted(text.splitlines())
    assert fab_flow.move_cell(moved, "imp", 3) == fab_flow.move_cell(text, "imp", 3)

    # a cell put above the unmarked setup lines does not swallow them: the setup gets its marker
    top, first_id = fab_flow.insert_cell(VARIANT_DECK, 0, "# structure cards", "Structure")
    assert [c.id for c in fab_flow.parse(top).cells] == ["structure", "setup", "ox", "imp"]
    assert fab_flow.parse(top).cell("setup").commands[:1] == ["option"]
    up = fab_flow.move_cell(VARIANT_DECK, "imp", 0)
    assert [c.id for c in fab_flow.parse(up).cells] == ["imp", "setup", "ox"]

    # an unended last line does not run into the cell moved after it
    unended = VARIANT_DECK.rstrip("\n")
    assert "quit\n#%% cell id=ox" in fab_flow.move_cell(unended, "ox", 2)

    # replace keeps the marker; delete; rename re-quotes
    replaced = fab_flow.replace_cell(VARIANT_DECK, "imp", "implant phosphorus dose=1e12 energy=50")
    imp = fab_flow.parse(replaced).cell("imp")
    assert imp.title == "Implant" and fab_flow.parse(replaced).body(imp) == "implant phosphorus dose=1e12 energy=50\n"
    assert [c.id for c in fab_flow.parse(fab_flow.delete_cell(VARIANT_DECK, "ox")).cells] == ["setup", "imp"]
    renamed = fab_flow.rename_cell(VARIANT_DECK, "ox", 'Gate "pad" oxide ü')
    assert fab_flow.parse(renamed).cell("ox").title == 'Gate "pad" oxide ü'
    assert renamed.count("\n") == VARIANT_DECK.count("\n")

    # a deck without markers: replace and delete stay implicit, structural edits write markers
    plain = fab_flow.parse(DECK)
    anneal = plain.cell("anneal")
    edited = fab_flow.replace_cell(DECK, "anneal", plain.body(anneal).replace("temp=950", "temp=900"))
    assert edited == DECK.replace("temp=950", "temp=900") and not fab_flow.parse(edited).explicit
    marked, _ = fab_flow.insert_cell(DECK, 1, "", "Clean")
    ids = [c.id for c in fab_flow.parse(marked).cells]
    assert ids == ["initial", "clean", "pad", "implant", "anneal"], ids
    assert fab_flow.parse(marked).cell("initial").title == "Start"
    assert fab_flow.edit(DECK, "explicit", {})[0].count("#%% cell") == 4
    for op, args in (("replace", {}), ("move", {"cell": "pad", "to": 9}), ("spin", {"cell": "pad"})):
        try:
            fab_flow.edit(DECK, op, args)
        except ValueError:
            continue
        raise AssertionError(f"{op} {args} did not fail")


def test_variant_edits():
    # a plain cell gets variants: its lines become `base`, the new one is commented out
    text = fab_flow.add_variant(VARIANT_DECK, "imp", "low", "implant boron dose=5e12 energy=30\n")
    imp = fab_flow.parse(text).cell("imp")
    assert [v.name for v in imp.variants] == ["base", "low"] and imp.active_variant == "base" and not imp.problems
    assert "#%> implant boron dose=5e12 energy=30" in text
    flow = fab_flow.parse(text)
    assert flow.variant_body(imp.variants[1]) == "implant boron dose=5e12 energy=30\n"
    assert "\nimplant boron dose=5e12" in fab_flow.assemble(flow, {"imp": "low"})
    # the plain run's variant can change; editing an inactive one keeps it commented out
    chosen = fab_flow.choose_variant(text, "imp", "low")
    assert fab_flow.parse(chosen).cell("imp").active_variant == "low"
    assert fab_flow.choose_variant(chosen, "imp", "base") == text
    edited = fab_flow.edit_variant(text, "imp", "low", "implant boron dose=6e12 energy=30")
    assert "#%> implant boron dose=6e12 energy=30\n" in edited and not fab_flow.parse(edited).cell("imp").problems
    # deleting down to one variant gives the plain cell back
    assert fab_flow.delete_variant(text, "imp", "low") == VARIANT_DECK
    back = fab_flow.delete_variant(chosen, "imp", "low")
    assert fab_flow.parse(back).cell("imp").variants == [] and "\nimplant boron dose={{dose=1e13}}" in back
    three = fab_flow.add_variant(VARIANT_DECK, "ox", "fast", "diffuse time=5 temp=1100 dryo2\n")
    ox = fab_flow.parse(three).cell("ox")
    assert [v.name for v in ox.variants] == ["dry", "wet", "fast"] and ox.active_variant == "dry" and not ox.problems
    assert fab_flow.parse(fab_flow.delete_variant(three, "ox", "dry")).cell("ox").active_variant == "wet"
    # a deck without markers gets them first, so the variants stay in their cell
    plain = fab_flow.add_variant(DECK, "anneal", "hot", "diffuse time=10 temp=1050\nselect z=boron\nstructure outfile=anneal.str\n")
    cells = fab_flow.parse(plain).cells
    assert [c.id for c in cells] == ["initial", "pad", "implant", "anneal"]
    assert [v.name for v in cells[-1].variants] == ["base", "hot"] and not cells[-1].problems
    for bad in (("imp", "skip", "x"), ("imp", "on", "x"), ("imp", "2nd", "x"), ("ox", "wet", "x")):
        try:
            fab_flow.add_variant(VARIANT_DECK, bad[0], bad[1], bad[2])
        except ValueError:
            continue
        raise AssertionError(f"variant {bad} was accepted")


def _skip(reason):
    """Skip a test: under pytest as pytest does, else by returning the SKIP line main() prints."""
    if "pytest" in sys.modules:
        import pytest
        pytest.skip(reason)
    return f"SKIP ({reason})"


def _gds(folder):
    import gdstk
    library = gdstk.Library(unit=1e-6)
    cell = library.new_cell("NMOS")
    cell.add(gdstk.rectangle((1, -1), (5, 1), layer=1))
    cell.add(gdstk.rectangle((2.8, -2), (3.2, 2), layer=2))
    library.new_cell("EMPTY")
    gds = Path(folder) / "chip.gds"
    library.write_gds(str(gds))
    return gds


def test_device_specs():
    try:
        import gdstk  # noqa: F401
    except ImportError:
        return _skip("gdstk is not installed")
    import device_specs
    import maskdeck
    with tempfile.TemporaryDirectory() as tmp:
        deck = Path(tmp) / "process.in"
        deck.write_text("mask name=ACT gds=1/0\nmask name=POLY gds=2/0\n")
        path = device_specs.new_file(deck, _gds(tmp))
        assert path == Path(tmp) / "layout" / "devices.json"
        data = json.loads(path.read_text())
        assert data == {"gds": "../chip.gds", "devices": {}}
        assert device_specs.cells(device_specs.gds_path(path, data)) == ["EMPTY", "NMOS"]
        name, entry = device_specs.device_entry({"name": "nmos", "cell": "NMOS", "x0": "0", "y0": "0", "x1": "6",
                                                 "y1": "0", "origin": "", "description": "long channel"})
        assert entry == {"cell": "NMOS", "cut": [[0.0, 0.0], [6.0, 0.0]], "description": "long channel"}
        data = device_specs.set_device(data, None, name, entry)
        layers = maskdeck.parse_layers(deck.read_text())
        lines = device_specs.preview_lines(path, data, ["nmos"], layers)
        assert lines[0] == "nmos: cut 6 µm, deck X 0 to 6" and lines[1].split() == ["ACT", "1–5"], lines
        assert lines[2].split() == ["POLY", "2.8–3.2"], lines
        pic = device_specs.picture(device_specs.gds_path(path, data), "NMOS", layers)
        assert pic["bbox"] == [1.0, -2.0, 5.0, 2.0] and [len(x["polygons"]) for x in pic["layers"]] == [1, 1]
        # rename in place keeps the order and the keys the form does not edit
        data["devices"]["pmos"] = {"cell": "NMOS", "cut": [[0, 0], [6, 0]], "default": True}
        data = device_specs.set_device(data, "pmos", "pmos2", device_specs.device_entry(
            device_specs.form_values("pmos2", data["devices"]["pmos"]), data["devices"]["pmos"])[1])
        assert list(data["devices"]) == ["nmos", "pmos2"] and data["devices"]["pmos2"]["default"] is True
        assert device_specs.check_devices(data) == data
        for values, message in (({"name": "2 bad"}, "device name"), ({"name": "a", "x0": "x"}, "numbers"),
                                ({"name": "a", "x0": "1", "y0": "1", "x1": "1", "y1": "1"}, "distinct")):
            try:
                device_specs.device_entry({"x0": "0", "y0": "0", "x1": "1", "y1": "0", **values})
            except ValueError as error:
                assert message in str(error), error
            else:
                raise AssertionError(values)
        try:
            device_specs.set_device(data, None, "nmos", entry)
        except ValueError as error:
            assert "already exists" in str(error)
        else:
            raise AssertionError("duplicate device accepted")
        try:
            device_specs.new_file(deck, Path(tmp) / "chip.gds")
        except ValueError as error:
            assert "already has" in str(error)
        else:
            raise AssertionError("second devices file accepted")


def test_window_devices_are_3d_wafers():
    """A 3D window is a device of the DOE (run by process3d), off by default in the shipped example;
    the Devices form reads and writes windows, and the devices file keeps their other keys."""
    import device_specs
    deck = ROOT / "decks" / "ucbcmos161_3d" / "process.in"
    layout, devices, defaults = fab_doe.available_devices(deck)
    assert "nmos_2x2_3d" in devices and "nmos_2x2_3d" not in defaults and set(defaults) <= set(devices)
    assert fab_doe.windows(layout) == {"nmos_2x2_3d"}
    data = json.loads((deck.parent / "layout" / "devices.json").read_text())
    assert device_specs.check_devices(data)["devices"]["nmos_2x2_3d"] == data["devices"]["nmos_2x2_3d"]
    spec = data["devices"]["nmos_2x2_3d"]
    values = device_specs.form_values("nmos_2x2_3d", spec)
    assert values["kind"] == "window" and (values["x0"], values["y1"]) == (0.0, 3.9)
    name, entry = device_specs.device_entry({**values, "x0": "10.15", "x1": "0"}, spec)
    assert entry["window"] == [[0.0, -1.6], [10.15, 3.9]] and "cut" not in entry and entry["mesh3d"] == spec["mesh3d"]
    try:
        device_specs.device_entry({**values, "y1": values["y0"]}, spec)
    except ValueError as error:
        assert "width and a height" in str(error)
    else:
        raise AssertionError("a window without height was accepted")
    _, cut = device_specs.device_entry({**values, "kind": "cut"}, spec)
    assert "window" not in cut and cut["cut"] == [[0.0, -1.6], [10.15, 3.9]]


def test_wizard_cards():
    import process_cards
    from suprem_cards import catalog, key_file
    try:
        cards = catalog(key_file())
    except (OSError, ValueError) as error:
        return _skip(f"no SUPREM4 catalog: {error}")
    implant = process_cards.step_command(cards, "Implant", {"impurity": "arsenic", "dose": "{{d=5e15}}",
                                                            "energy": "60", "model": "pearson", "angle": "7"})
    assert implant == "implant dose={{d=5e15}} energy=60 arsenic pearson angle=7", implant
    etch = process_cards.step_command(cards, "Etch", {"material": "photoresist", "mask": "POLY", "invert": "On",
                                                      "bias": "0.05"}, mode="mask")
    assert etch == "etch photoresist mask=POLY invert bias=0.05"
    for op, values, mode, message in (
            ("Deposit", {"material": "oxide", "thick": "-1", "divisions": "3"}, "all", "Thickness must be positive."),
            ("Etch", {"time": "2"}, "physical", "Enter at least one positive material etch rate."),
            ("Diffuse", {"temp": "900", "time": "10", "ambient": "nitrogen", "pressure": "0"}, "all",
             "Furnace pressure must be positive.")):
        try:
            process_cards.step_command(cards, op, values, mode=mode)
        except ValueError as error:
            assert str(error) == message, error
        else:
            raise AssertionError(f"{op} {values} did not fail")
    names = [f["name"] for f in process_cards.etch_fields(cards["etch"], "mask", "mask name=POLY gds=4/0\n")]
    assert names[:3] == ["material", "mask", "invert"]
    mask = process_cards.etch_fields(cards["etch"], "mask", "mask name=POLY gds=4/0\n")[1]
    assert mask["choices"] == [{"value": "POLY", "label": "POLY"}] and mask["free"]
    assert process_cards.model_command(cards, "method", {"defectm": "fermi"}) == "method fermi"
    structure = process_cards.structure_cards({f["name"]: f["default"] for f in process_cards.structure_fields(cards)})
    assert structure.startswith("mode two.dim\nline x loc=0 spac=0.1 tag=left") and "initialize orient=100" in structure


# ---- node keys

def test_keys_change_only_downstream():
    base = keys_of(DECK)
    later = keys_of(DECK.replace("temp=950", "temp=1000"))
    assert later[:3] == base[:3] and later[3] != base[3]
    earlier = keys_of(DECK.replace("time=10 temp=1000 dryo2", "time=12 temp=1000 dryo2"))
    assert earlier[0] == base[0] and all(a != b for a, b in zip(earlier[1:], base[1:]))
    # output-only cards and comments do not change keys
    assert keys_of(DECK.replace("select z=boron", "select z=phosphorus").replace("# anneal", "# hot")) == base
    # a different build or settings starts a different chain
    flow = fab_flow.parse(DECK)
    other = fab_flow.root_key(None, DECK, engine="other", environment={})
    assert fab_flow.wafer_keys(flow, {}, {}, other)[0][0] != base[0]


def test_tree_splits_where_the_factor_acts():
    result = tree(DECK, fab_doe.Design(factors={"dose": ["1e13", "2e13", "5e13"]}))
    assert not result["problems"]
    assert labels(result, 0) == labels(result, 1) == ["1–3"]
    assert labels(result, 2) == labels(result, 3) == ["1", "2", "3"]
    assert result["nodes"][0]["parent"] is None
    row2 = [n for n in result["nodes"] if n["row"] == 2]
    assert {n["parent"] for n in row2} == {result["nodes"][1]["id"]}
    # equal levels render the same deck: one node
    same = tree(DECK, fab_doe.Design(factors={"dose": ["1e13", "1.0e13"]}))
    assert labels(same, 3) == ["1", "2"]          # the texts differ, so these are not merged
    one = tree(DECK, fab_doe.Design(factors={"dose": ["1e13"]}))
    assert labels(one, 3) == ["1"]


def test_variants_skip_and_prune():
    design = fab_doe.Design(factors={"dose": ["1e13", "2e13"]}, cells={"ox": ["dry", "wet", "skip"]},
                            prune=[{"cell:ox": "skip", "dose": "2e13"}])
    result = tree(VARIANT_DECK, design)
    assert not result["problems"], result["problems"]
    assert [d["key"] for d in result["dimensions"]] == ["cell:ox", "dose"]
    assert len(result["wafers"]) == 5
    assert labels(result, 1) == ["1–2", "3–4", "5"]
    skip = [n for n in result["nodes"] if n["row"] == 1 and n["label"] == "5"][0]
    assert skip["passthrough"] and skip["common"]["cell:ox"] == "skip"
    assert labels(result, 2) == ["1", "2", "3", "4", "5"]
    # skipping a cell without variants: "on" keeps it as written
    plain = tree(DECK, fab_doe.Design(cells={"anneal": ["on", "skip"]}))
    assert labels(plain, 3) == ["1", "2"] and not plain["problems"]
    # an entry for a variant that is switched off stays without a problem and matches nothing
    off = tree(VARIANT_DECK, fab_doe.Design(factors={"dose": ["1e13", "2e13"]}, cells={"ox": ["dry", "skip"]},
                                            prune=[{"cell:ox": "wet", "dose": "2e13"}]))
    assert not off["problems"] and len(off["wafers"]) == 4
    unknown = tree(VARIANT_DECK, fab_doe.Design(cells={"ox": ["dry"]}, prune=[{"cell:ox": "steam"}]))
    assert any("Prune entry" in p for p in unknown["problems"])


def test_numbering_follows_the_tree():
    # the factor is first named above the variant split but acts only below it, so in factorial
    # order (dose, then ox) the dry wafers would be 1 and 3
    deck = VARIANT_DECK.replace("initialize boron conc=1e15", "initialize boron conc=1e15\n# dose {{dose=1e13}} below")
    result = tree(deck, fab_doe.Design(factors={"dose": ["1e13", "2e13"]}, cells={"ox": ["dry", "skip"]}))
    assert [d["key"] for d in result["dimensions"]] == ["dose", "cell:ox"]
    assert labels(result, 1) == ["1–2", "3–4"] and labels(result, 2) == ["1", "2", "3", "4"]
    assert [w["choice"]["cell:ox"] for w in result["wafers"]] == ["dry", "dry", "skip", "skip"]
    # where each choice starts to matter, not where it is set
    assert {d["key"]: d["split_row"] for d in result["dimensions"]} == {"dose": 2, "cell:ox": 1}


def test_split_rows():
    same = tree(DECK, fab_doe.Design(factors={"dose": ["1e13", "1e13"]}))
    assert len(same["wafers"]) == 1                                  # repeated levels collapse
    design = fab_doe.Design(factors={"dose": ["1e13", "2e13"]}, cells={"anneal": ["on", "skip"]},
                            prune=[{"dose": "2e13", "cell:anneal": "on"}, {"dose": "1e13", "cell:anneal": "skip"}])
    pruned = tree(DECK, design)
    # no two remaining wafers differ in one choice only: no split row is claimed for either
    assert {d["key"]: d["split_row"] for d in pruned["dimensions"]} == {"dose": None, "cell:anneal": None}
    echo = DECK.replace("select z=boron", "select z=boron\n# {{note=1}}")
    idle = tree(echo, fab_doe.Design(factors={"note": ["1", "2"]}))
    assert [d["split_row"] for d in idle["dimensions"]] == [-1] and labels(idle, 3) == ["1–2"]


def test_design_validation():
    for bad in ({"version": 9}, {"workers": 0}, {"prune": [{}]}, {"factors": {"dose": "1e13"}}, []):
        try:
            fab_doe.Design.from_json(bad)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")
    design = fab_doe.Design(factors={"nope": ["1"], "dose": ["x", "1e13"]}, cells={"ghost": ["skip"]},
                            prune=[{"dose": "7"}])
    problems = tree(DECK, design)["problems"]
    assert any("no factor `nope`" in p for p in problems)
    assert any("`x` is not a finite number" in p for p in problems)
    assert any("no cell `ghost`" in p for p in problems)
    assert any("Prune entry" in p for p in problems)
    assert fab_doe.ranges([1, 2, 3, 5, 7, 8]) == "1–3, 5, 7–8"
    with tempfile.TemporaryDirectory() as tmp:
        deck = Path(tmp) / "process.in"
        deck.write_text(DECK)
        assert fab_doe.load_design(deck).to_json() == fab_doe.Design().to_json()
        saved = fab_doe.Design(factors={"dose": ["1e13", "2e13"]}, workers=3)
        assert fab_doe.save_design(deck, saved).name == "process.fab.json"
        assert fab_doe.load_design(deck).to_json() == saved.to_json()


def test_mask_deck_shares_until_the_masks_differ():
    try:
        import gdstk  # noqa: F401
    except ImportError:
        if "pytest" in sys.modules:
            import pytest
            pytest.skip("gdstk is not installed")
        return "SKIP (gdstk is not installed)"
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "adv"
        shutil.copytree(ROOT / "decks" / "rit_advcmos2014", project,
                        ignore=shutil.ignore_patterns("results", "reference", "__pycache__"))
        deck = project / "process.in"
        text = deck.read_text().replace("implant boron dose=3e+12", "implant boron dose={{vt_dose=3e12}}")
        deck.write_text(text)
        result = tree(text, fab_doe.Design(devices=["nmos", "pmos"], factors={"vt_dose": ["2e12", "3e12", "4e12"]}),
                      deck=deck)
        assert not result["problems"], result["problems"]
        cells = [c["id"] for c in result["flow"]["cells"]]
        wells, threshold = cells.index("wells"), cells.index("threshold")
        assert all(labels(result, r) == ["1–6"] for r in range(wells))   # same mesh and steps until the wells
        assert labels(result, wells) == ["1–3", "4–6"]
        # the PWELL boron VT implant is dropped on the PMOS cut: its three wafers stay one node
        assert labels(result, threshold) == ["1", "2", "3", "4–6"]
        # bypassing a later cell splits the PMOS wafers by that choice only (vt_dose has no effect)
        bypass = tree(text, fab_doe.Design(devices=["nmos", "pmos"], factors={"vt_dose": ["2e12", "4e12"]},
                                           cells={"reox": ["on", "skip"]}), deck=deck)
        assert labels(bypass, cells.index("reox")) == ["1", "2", "3", "4", "5–6", "7–8"]
        rows = {d["key"]: d["split_row"] for d in bypass["dimensions"]}
        assert rows == {"device": wells, "vt_dose": threshold, "cell:reox": cells.index("reox")}
        # pruning PMOS's bypass must not move the reox split up to the wells (the GUI badge bug)
        pruned = tree(text, fab_doe.Design(devices=["nmos", "pmos"], factors={"vt_dose": ["2e12", "4e12"]},
                                           cells={"reox": ["on", "skip"]},
                                           prune=[{"device": "pmos", "cell:reox": "skip"}]), deck=deck)
        assert {d["key"]: d["split_row"] for d in pruned["dimensions"]}["cell:reox"] == cells.index("reox")


def test_electrical_row():
    """Devices with Genius files get an electrical row: one node per wafer below its last process node,
    shared where the process and the rendered Genius file are the same, keyed by the Genius file, and
    planned as segments of their own."""
    try:
        import gdstk  # noqa: F401
    except ImportError:
        return _skip("gdstk is not installed")
    import fab_run
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "adv"
        shutil.copytree(ROOT / "decks" / "rit_advcmos2014", project,
                        ignore=shutil.ignore_patterns("results", "reference", "__pycache__"))
        deck = project / "process.in"
        text = deck.read_text().replace("implant boron dose=3e+12", "implant boron dose={{vt_dose=3e12}}")
        deck.write_text(text)
        design = fab_doe.Design(devices=["nmos", "pmos"], factors={"vt_dose": ["2e12", "4e12"]})
        result = tree(text, design, deck=deck)
        assert not result["problems"], result["problems"]
        rows = len(result["flow"]["cells"])
        assert result["electrical"]["index"] == rows
        assert result["electrical"]["files"] == {"nmos": "genius/nmos.inp", "pmos": "genius/pmos.inp"}
        electrical = [n for n in result["nodes"] if n.get("kind") == "electrical"]
        assert [n["label"] for n in electrical] == ["1", "2", "3–4"]      # PMOS: the VT dose does not reach it
        last = {n["id"]: n for n in result["nodes"] if n["row"] == rows - 1}
        assert all(n["parent"] in last for n in electrical)
        # planning: each electrical node is its own segment, after the process chain it hangs from
        segments = fab_run.plan(result, Path(tmp) / "runs" / "fab", {n["key"] for n in result["nodes"]}, set())
        kinds = [(s.kind, s.rows[-1]) for s in segments]
        assert sorted(k for k in kinds if k[0] == "electrical") == [("electrical", rows)] * 3
        assert all(s.rows == [rows] for s in segments if s.kind == "electrical")
        assert all(rows not in s.rows for s in segments if s.kind == "process")
        wanted, force = fab_run.scope_nodes(result, "cell", row=rows)
        assert wanted == {n["key"] for n in electrical} and not force
        # editing a test card changes that device's electrical keys only
        before = {n["label"] + ":" + str(n["row"]): n["key"] for n in result["nodes"]}
        nmos = project / "genius" / "nmos.inp"
        nmos.write_text(nmos.read_text() + "\n# edited\n")
        after = {n["label"] + ":" + str(n["row"]): n["key"] for n in tree(text, design, deck=deck)["nodes"]}
        changed = [k for k in after if after[k] != before.get(k)]
        assert sorted(changed) == [f"1:{rows}", f"2:{rows}"], changed
        # a device without a Genius file has no electrical node
        data = json.loads((project / "layout" / "devices.json").read_text())
        data["devices"]["pmos"].pop("genius")
        (project / "genius" / "pmos.inp").rename(project / "genius" / "pmos.off")
        (project / "layout" / "devices.json").write_text(json.dumps(data))
        plain = tree(text, design, deck=deck)
        assert [n["label"] for n in plain["nodes"] if n.get("kind") == "electrical"] == ["1", "2"]
        # the design can leave the electrical tests out: no row, and a missing Genius file does not matter
        off = fab_doe.Design.from_json({**design.to_json(), "electrical": False})
        assert off.to_json()["electrical"] is False and fab_doe.Design.from_json({}).electrical is True
        data["devices"]["nmos"]["genius"] = "gone.inp"
        (project / "layout" / "devices.json").write_text(json.dumps(data))
        assert tree(text, design, deck=deck)["problems"]
        quiet = tree(text, off, deck=deck)
        assert not quiet["problems"] and quiet["electrical_off"] and "electrical" not in quiet
        assert not any(n.get("kind") == "electrical" for n in quiet["nodes"])
        assert {n["key"] for n in quiet["nodes"]} == {n["key"] for n in plain["nodes"] if n.get("kind") != "electrical"}
        try:
            fab_doe.Design.from_json({"electrical": "no"})
        except ValueError:
            pass
        else:
            raise AssertionError("electrical='no' was accepted")


def test_genius_specs():
    """The forms of the Electrical view write test, CONTACT and physics cards the parser accepts, in
    the device's polarity, and a device's starter file reads as Genius tests."""
    import device_deck
    import genius_specs
    for kind in genius_specs.TEST_FORMS:
        for device_type in ("nmos", "pmos"):
            form = genius_specs.test_form(kind, device_type, ["body", "drain", "gate", "source"])
            values = {f["name"]: f["default"] for f in form["fields"]}
            card = genius_specs.test_card(kind, values)
            assert card.startswith(f"test {kind}"), card
            if device_type == "pmos" and kind in {"transfer", "output", "bvdss"}:
                assert "=-" in card and "=0." not in card.replace("=-0.", ""), card
    assert genius_specs.test_card("transfer", {"drain_bias": "0.1", "stop": "{{vdd=3.3}}"}).count("{{vdd=3.3}}") == 1
    try:
        genius_specs.test_card("output", {"levels": "", "stop": "3"})
    except ValueError as error:
        assert "Gate biases" in str(error), error
    else:
        raise AssertionError("an output test without gate biases was written")
    assert genius_specs.contact_card({"id": "gate", "type": "GateContact", "workfunction": "5.25",
                                      "label": "poly"}) == "CONTACT Type=GateContact ID=gate WorkFunction=5.25 Label=poly"
    assert genius_specs.contact_card({"id": "drain", "label": "drain"}) == "CONTACT Type=OhmicContact ID=drain"
    try:
        genius_specs.contact_card({"id": ""})
    except ValueError:
        pass
    else:
        raise AssertionError("a contact without an ID was written")
    physics = {f["name"]: f["default"] for f in genius_specs.physics_form({"mobility": "IALM", "qf": 1e10})}
    assert physics["nint"] == "" and genius_specs.physics_card(physics) == "physics mobility=IALM qf=1e10"
    for value in ("3e11", "0"):          # an empty field is Genius's default; 0 is a value
        card = genius_specs.physics_card({**physics, "nint": value})
        assert card == f"physics mobility=IALM qf=1e10 nint={value}", card
        form = {f["name"]: f["default"] for f in genius_specs.physics_form(genius_specs.file_physics(card))}
        assert float(form["nint"]) == float(value)
    for kind in ("nmos", "pmos", "npn"):
        text = genius_specs.starter("d", kind, ["drain", "gate", "source", "emitter", "base", "collector"])
        assert genius_specs.check(text) == [], (kind, genius_specs.check(text))
        parsed = device_deck.parse(text, "d.inp")
        assert parsed.tests and parsed.contacts
    assert "WorkFunction=5.29" in genius_specs.starter("p", "pmos", []) and "Label=backside" in genius_specs.starter("n", "nmos", [])
    assert genius_specs.check("test transfer\n") != []


def test_genius_editor_api():
    """The Electrical view's routes: the devices and their files, create (new or shared), check, save
    (refused on a stale base) and the forms; the tree then has electrical nodes."""
    try:
        import gdstk  # noqa: F401
    except ImportError:
        return _skip("gdstk is not installed")
    import server
    app = server.App(token="fab-test-token-0123456789")
    httpd = server._Server(("127.0.0.1", 0), server.make_handler(app))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}/"

    def call(route, body):
        req = urllib.request.Request(base + "api/" + route, data=json.dumps(body).encode(),
                                     headers={"X-OTV": app.token}, method="POST")
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())

    def error(route, body):
        try:
            call(route, body)
        except urllib.error.HTTPError as e:
            return json.loads(e.read()).get("error", "")
        raise AssertionError(f"{route} did not fail")

    try:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "sub"
            shutil.copytree(ROOT / "decks" / "rit_subcmos2014", project,
                            ignore=shutil.ignore_patterns("results", "reference", "variants", "__pycache__"))
            for old in (project / "genius").glob("*.inp"):
                old.unlink()
            deck = str(project / "process.in")
            design = {"devices": ["nmos_l2", "pmos_l2"]}
            info = call("fab/genius", {"path": deck, "design": design})
            devices = {d["device"]: d for d in info["devices"]}
            assert info["files"] == {} and not any(d["exists"] for d in devices.values())
            assert devices["pmos_l2"]["type"] == "pmos" and devices["pmos_l2"]["named"]
            assert {"drain", "gate", "source"} <= set(devices["nmos_l2"]["labels"])
            assert "test" in info["vocabulary"] and info["chosen"] == design["devices"]
            # the deck cannot run while devices.json names a missing file
            problems = call("fab/tree", {"path": deck, "design": design})["problems"]
            assert any("Electrical view" in p for p in problems), problems
            # a new starter file, and a second device sharing it
            assert call("fab/genius-create", {"path": deck, "device": "nmos_l2"})["file"] == "nmos_l2.inp"
            assert "exists already" in error("fab/genius-create", {"path": deck, "device": "nmos_l2"})
            assert "Name the file" in error("fab/genius-create", {"path": deck, "device": "pmos_l2", "name": "../x.inp"})
            assert call("fab/genius-create", {"path": deck, "device": "pmos_l2", "share": "nmos_l2.inp"})["file"] == "nmos_l2.inp"
            data = json.loads((project / "layout" / "devices.json").read_text())
            assert data["devices"]["pmos_l2"]["genius"] == "nmos_l2.inp" and "genius" not in data["devices"]["nmos_l2"]
            info = call("fab/genius", {"path": deck, "design": design})
            item = info["files"]["nmos_l2.inp"]
            assert sorted(item["users"]) == ["nmos_l2", "pmos_l2"] and item["problems"] == []
            assert item["contacts"] == ["body", "drain", "gate", "source"]
            # check, form, card, save
            assert call("fab/genius-check", {"text": "test bogus\n"})["problems"]
            form = call("fab/genius-form", {"what": "test", "kind": "bvdss", "device_type": "nmos", "contacts": item["contacts"]})
            card = call("fab/genius-card", {"what": "test", "kind": "bvdss",
                                            "values": {f["name"]: f["default"] for f in form["fields"]}})["card"]
            assert card == "test bvdss vds.stop=20"
            contact = call("fab/genius-form", {"what": "contact", "labels": ["drain"]})
            assert [c["value"] for c in contact["fields"][2]["choices"]] == ["drain", "backside"]
            text = item["text"] + card + "\n"
            saved = call("fab/genius-save", {"path": deck, "file": "nmos_l2.inp", "text": text, "base": item["base"]})
            assert saved["problems"] == [] and (project / "genius" / "nmos_l2.inp").read_text() == text
            assert "changed on disk" in error("fab/genius-save", {"path": deck, "file": "nmos_l2.inp", "text": text,
                                                                  "base": item["base"]})
            assert "Name the file" in error("fab/genius-save", {"path": deck, "file": "../process.in", "text": "", "base": ""})
            result = call("fab/tree", {"path": deck, "design": design})
            assert not result["problems"], result["problems"]
            assert len([n for n in result["nodes"] if n.get("kind") == "electrical"]) == 2
            devices = call("fab/devices", {"path": deck})["genius"]
            assert devices["pmos_l2"] == {"file": "nmos_l2.inp", "exists": True, "named": True}
    finally:
        httpd.shutdown()


DECK_3D = """#%% cell id=start title="Wafer"
mask name=ACTIVE gds=1/0
mask name=POLY gds=2/0
maskgrid spac=0.25
line y loc=0 spac=0.01
line y loc=0.3 spac=0.03
line y loc=2 spac=0.3
initialize boron=1e15
#%% cell id=pad title="Pad oxide and nitride"
diffuse time=10 temp=1000 dryo2
deposit nitride thick=0.1
etch nitride mask=ACTIVE invert
#%% cell id=well title="Well implant"
implant boron dose={{dose=1e13}} energy=30
#%% cell id=ox title="Field oxide"
diffuse time=20 temp=1000 dryo2
etch nitride all
diffuse time=10 temp=950
"""


def _project_3d(folder: Path) -> Path:
    import gdstk
    (folder / "layout").mkdir(parents=True)
    library = gdstk.Library(unit=1e-6)
    cell = library.new_cell("TOP")
    cell.add(gdstk.rectangle((1.0, 0.5), (3.0, 2.5), layer=1))
    cell.add(gdstk.rectangle((1.8, 0.0), (2.2, 3.0), layer=2))
    library.write_gds(folder / "layout" / "t.gds")
    (folder / "layout" / "devices.json").write_text(json.dumps({
        "gds": "t.gds", "layers": {"ACTIVE": "1/0", "POLY": "2/0"},
        "devices": {"w": {"cell": "TOP", "window": [[0, 0], [4, 3]]},
                    "c": {"cell": "TOP", "cut": [[0, 1.5], [4, 1.5]]}}}))
    (folder / "process.in").write_text(DECK_3D)
    return folder / "process.in"


def test_3d_wafers():
    """A device that is a layout window is a 3D wafer: process3d runs its cells, a factor split restarts
    from the parent's saved state, and the branch ends exactly where a straight run of that wafer ends."""
    try:
        import gdstk  # noqa: F401
        import numpy as np
        import scipy  # noqa: F401
    except ImportError:
        return _skip("gdstk, numpy or scipy is not installed")
    import fab_3d
    import fab_run
    import subprocess
    with tempfile.TemporaryDirectory() as tmp:
        deck = _project_3d(Path(tmp) / "p3")
        text = deck.read_text()
        design = fab_doe.Design(devices=["w", "c"], factors={"dose": ["1e13", "3e13"]})
        result = tree(text, design, deck=deck)
        assert not result["problems"], result["problems"]
        assert result["devices"] == ["w", "c"] and result["devices_3d"] == ["w"]
        w = [n for n in result["nodes"] if n["common"].get("device") == "w"]
        c = [n for n in result["nodes"] if n["common"].get("device") == "c"]
        assert w and all(n.get("dim") == 3 for n in w) and not any(n.get("dim") for n in c)
        assert not {n["key"] for n in w} & {n["key"] for n in c}
        assert [n["label"] for n in w if n["row"] == 3] == ["1", "2"]          # the split is at the implant
        # the 3D wafers only (the 2D cut needs SUPREM-IV): a run of the window
        only = fab_doe.Design(devices=["w"], factors={"dose": ["1e13", "3e13"]})
        runner = fab_run.FabRunner()
        run, plan_tree = runner.start(deck, only, "all")
        kinds = sorted((s.kind, s.rows[0], s.parent is not None) for s in run.segments)
        assert kinds == [("process3d", 0, False), ("process3d", 2, True), ("process3d", 2, True)], kinds
        deadline = time.monotonic() + 600
        while run.active:
            assert time.monotonic() < deadline, run.summary()
            time.sleep(0.2)
        assert run.summary()["segments"] == {"ok": 3}, run.summary()
        root = fab_run.fab_root(deck)
        for node in plan_tree["nodes"]:
            data = fab_run.read_node(root, node["key"])
            assert data and data["status"] == "ok", (node, data)
            folder = fab_run.node_dir(root, node["key"])
            assert (folder / f"{node['cell']}.vtu").is_file() and (folder / f"{node['cell']}.p3d.npz").is_file()
        branch = next(s for s in run.segments if s.parent and s.choice["dose"] == "3e13")
        segment_text = (branch.folder / "case-001" / fab_3d.DECK).read_text()
        assert "structure infile=fab-parent.str" in segment_text and "mask name=ACTIVE" in segment_text
        assert "initialize" not in segment_text and "implant boron dose=3e13" in segment_text
        # a straight process3d run of wafer dose=3e13 gives the same final state
        straight = Path(tmp) / "straight"
        straight.mkdir()
        (straight / "deck.in").write_text(text.replace("{{dose=1e13}}", "3e13") + "structure outfile=end.str\n")
        env = {**os.environ, "PYTHONPATH": str(ROOT)}
        subprocess.run([sys.executable, "-m", "process3d", "deck.in", str(deck.parent / "layout" / "devices.json"),
                        "w", "--out", "."], cwd=straight, env=env, check=True, capture_output=True)
        last = next(n for n in plan_tree["nodes"] if n["row"] == 3 and n["common"].get("dose") == "3e13")
        a = np.load(straight / "end.p3d.npz")
        b = np.load(fab_run.node_dir(root, last["key"]) / "ox.p3d.npz")
        for name in a.files:
            if name in {"run", "uid_counter"}:
                continue
            assert np.array_equal(a[name], b[name]), name
        # a second run finds everything cached; changing the window runs the 3D nodes again
        again, _ = runner.start(deck, only, "all")
        assert not again.segments
        data = json.loads((deck.parent / "layout" / "devices.json").read_text())
        data["devices"]["w"]["window"] = [[0, 0], [4, 3.5]]
        (deck.parent / "layout" / "devices.json").write_text(json.dumps(data))
        moved = tree(text, only, deck=deck)
        assert not {n["key"] for n in moved["nodes"]} & {n["key"] for n in plan_tree["nodes"]}
        runner.shutdown()


def test_3d_electrical_parts():
    """3D wafers' electrical step: mesh settings checked and keyed, the mesher's command from the
    physics card, and each test card's Genius deck on the 3D mesh's header."""
    try:
        import gdstk  # noqa: F401
    except ImportError:
        return _skip("gdstk is not installed")
    import device_deck
    import fab_3d
    import genius_specs
    with tempfile.TemporaryDirectory() as tmp:
        deck = _project_3d(Path(tmp) / "p3")
        layout = deck.parent / "layout" / "devices.json"
        assert fab_3d.mesh_options(layout, "w") == {}
        entry = genius_specs.save_mesh3d(layout, "w", {"elements": "hybrid", "h_field": "0.05", "depth": "2.5",
                                                       "crop_x": "0.5, 3.5", "width_um": "2"})
        assert entry["mesh3d"] == {"elements": "hybrid", "h_field": 0.05, "crop_x": [0.5, 3.5]} and entry["width_um"] == 2
        for bad in ({"crop_z": "2, 1"}, {"ratio": "-1"}, {"elements": "tets"}):
            try:
                genius_specs.save_mesh3d(layout, "w", bad)
            except ValueError:
                pass
            else:
                raise AssertionError(f"{bad} was accepted")
        models = device_deck.parse("physics mobility=Lucent qf=5e10 vandort=off contact_res=200\n").models
        argv = fab_3d.mesh_argv(Path("s.p3d.npz"), deck, layout, "w", fab_3d.mesh_options(layout, "w"), models)
        joined = " ".join(argv)
        assert "--elements hybrid" in joined and "--h-field 0.05" in joined and "--crop-x 0.5 3.5" in joined
        assert "--qf 5e+10" in joined and "--mobility Lucent" in joined and "--no-vandort" in joined
        assert "--contact-res 100" in joined                      # 200 ohm um over 2 um
        assert "--quantum" not in joined and "--bbt" not in joined and "--no-follow" not in joined
        assert "--nint" not in joined
        charge = device_deck.parse("physics mobility=IALM nint=3e11\n").models
        assert "--nint 3e+11" in " ".join(fab_3d.mesh_argv(Path("s.p3d.npz"), deck, layout, "w", {}, charge))
        # a fin: flat levels, density gradient and tunneling; what the form does not show survives a save
        data = json.loads(layout.read_text())
        data["devices"]["w"]["mesh3d"].update(half_z=True, top_cap=0.005)
        layout.write_text(json.dumps(data))
        kept = genius_specs.save_mesh3d(layout, "w", {"follow": "no", "field_depth": "0.06", "active_mask": "FIN",
                                                      "h_surface": "0.0005"})["mesh3d"]
        assert kept == {"half_z": True, "top_cap": 0.005, "follow": False, "field_depth": 0.06,
                        "active_mask": "FIN", "h_surface": 0.0005}
        form = {f["name"]: f["default"] for f in genius_specs.mesh3d_form({"mesh3d": kept})}
        assert form["follow"] == "no" and form["active_mask"] == "FIN" and form["field_depth"] == "0.06"
        fin = device_deck.parse("physics mobility=Lombardi quantum=on bbt=local\n").models
        joined = " ".join(fab_3d.mesh_argv(Path("s.p3d.npz"), deck, layout, "w", kept, fin))
        assert all(flag in joined for flag in ("--no-follow", "--active-mask FIN", "--field-depth 0.06", "--half-z",
                                               "--h-surface 0.0005", "--quantum", "--bbt local"))
        assert genius_specs.physics_card({"bbt": "hurkx", "quantum": "on"}) == "physics quantum=on bbt=hurkx"
        genius_specs.save_mesh3d(layout, "w", {"elements": "hybrid"})
        # the decks: the mesh header, then each test's sweeps
        case = Path(tmp) / "case"
        (case / fab_3d.MESH_DIR).mkdir(parents=True)
        (case / fab_3d.MESH_DIR / "device.inp").write_text(
            "GLOBAL TExternal=300\nIMPORT TIF3DFile=\"device.tif3d\"\nMETHOD Type=DDML1\nSOLVE Type=EQUILIBRIUM\nEND\n")
        (case / fab_3d.MESH_DIR / fab_3d.MESH).write_text("x")
        text = ("physics mobility=IALM\n" + "".join(f"CONTACT Type=OhmicContact ID={c}\n" for c in ("source", "drain", "body"))
                + "CONTACT Type=GateContact ID=gate WorkFunction=4.17\n"
                + "test transfer vds=0.05 vgs.stop=1.5\ntest bvdss vds.stop=10\n")
        runs = fab_3d.test_decks(case, text, "w.inp")
        assert [r[1] for r in runs] == ["transfer", "bvdss"]
        for _, _, content, header, mesh in runs:
            assert content.startswith("GLOBAL TExternal=300\nIMPORT TIF3DFile") and content.rstrip().endswith("END")
            assert "SOLVE" in content and header.name == "device.inp" and mesh.name == fab_3d.MESH
        assert "VScan=drain" in runs[1][2] and "out.prefix=bvdss" in runs[1][2]
        # a metal gate: the CONTACT card's work function; a test's MODEL card keeps the header's settings
        (case / fab_3d.MESH_DIR / "device.inp").write_text(
            "CONTACT Type=GateContact ID=gate WorkFunction=4.6 Res=0\nMODEL Region=silicon Fermi=false DG.Elec=true\n"
            "METHOD Type=QDDM\nSOLVE Type=EQUILIBRIUM\nEND\n")
        metal = fab_3d.test_decks(case, text.replace("vds.stop=10", "vds.stop=10 impact=local"), "w.inp")
        assert "ID=gate WorkFunction=4.17 Res=0" in metal[0][2]
        assert "II=Local II.Force=GradQf Fermi=false DG.Elec=true" in metal[1][2], metal[1][2]
        # the tree: the window's electrical node is 3D and keyed by its mesh settings
        (deck.parent / "genius").mkdir()
        (deck.parent / "genius" / "w.inp").write_text(text)
        design = fab_doe.Design(devices=["w"])
        nodes = [n for n in tree(deck.read_text(), design, deck=deck)["nodes"] if n.get("kind") == "electrical"]
        assert len(nodes) == 1 and nodes[0]["dim"] == 3
        genius_specs.save_mesh3d(layout, "w", {"elements": "prism"})
        again = [n for n in tree(deck.read_text(), design, deck=deck)["nodes"] if n.get("kind") == "electrical"]
        assert again[0]["key"] != nodes[0]["key"]


DECK_25D = """#%% cell id=start title="Wafer"
mask name=ACTIVE gds=1/0
mask name=POLY gds=2/0
mask name=CONTACT gds=3/0
line y loc=0 spac=0.02
line y loc=1 spac=0.2
initialize boron=1e15
#%% cell id=gate title="Gate"
implant boron dose={{dose=1e12}} energy=20
deposit poly thick=0.2
etch poly mask=POLY invert
"""


def _project_25d(folder: Path, **cuts) -> Path:
    """A transistor cell: active 2..8 x -1..1, a poly gate 4.5..5.5 running out over the field to
    y = 2.5, contact holes at 2.5..3.5 and 6.5..7.5 (y -0.5..0.5). The base cut runs along y = 0;
    the width cuts cross it at x = 5 (gate) and x = 3 (S/D, through a contact)."""
    import gdstk
    (folder / "layout").mkdir(parents=True)
    library = gdstk.Library(unit=1e-6)
    cell = library.new_cell("FET")
    cell.add(gdstk.rectangle((2, -1), (8, 1), layer=1))
    cell.add(gdstk.rectangle((4.5, -2.5), (5.5, 2.5), layer=2))
    cell.add(gdstk.rectangle((2.5, -0.5), (3.5, 0.5), layer=3), gdstk.rectangle((6.5, -0.5), (7.5, 0.5), layer=3))
    library.write_gds(folder / "layout" / "f.gds")
    devices = {"base": {"cell": "FET", "cut": [[0, 0], [10, 0]]},
               "gate_w": {"cell": "FET", "cut": cuts.get("gate", [[5, 0], [5, 2.4]])},
               "sd_w": {"cell": "FET", "cut": cuts.get("sd", [[3, 0], [3, 2.4]])},
               "fet25": {"cell": "FET", "join": {"base": "base", "cuts": ["gate_w", "sd_w"]}, "width_um": 2.0}}
    (folder / "layout" / "devices.json").write_text(json.dumps({"gds": "f.gds", "devices": devices}))
    (folder / "process.in").write_text(DECK_25D)
    return folder / "process.in"


def test_25d_birds_beak():
    """The joined mesh has the width cut's oxide on every plane (2026-12-24).  At the tip of a bird's beak the
    gate dips below the old silicon surface before it rises: 1-4 nm of silicon stayed under the gate oxide
    there, and in the field only the half of the oxide that grew downward was there."""
    import numpy as np
    from extrude_3d import CutSpec, extrude_tif2d_to_tif3d, surface_planes

    def tif(path, us, silicon, gate):
        """A gate on oxide on silicon, in columns at us: silicon top and gate bottom from the two functions."""
        rows = [[gate(u) - 0.1, gate(u) - 0.05, gate(u), (gate(u) + silicon(u)) / 2, silicon(u)]
                + [silicon(u) + (1.0 - silicon(u)) * d for d in (0.001, 0.0023, 0.004, 0.0062, 0.009, 0.0127, 0.0175,
                                                               0.024, 0.032, 0.05, 0.08, 0.12, 0.2, 0.3, 0.5, 1.0)]
                for u in us]
        n = len(rows[0])
        out = ["h TIF V1.2.1"]
        out += [f"c {i * n + j + 1} {u:.6f} {y:.6f} 0" for i, (u, r) in enumerate(zip(us, rows)) for j, y in enumerate(r)]
        out += ["r 1 Si silicon", "r 2 Ox oxide", "r 3 Poly gate"]
        k = 0
        for i in range(len(us) - 1):
            for j in range(n - 1):
                region = 3 if j < 2 else 2 if j < 4 else 1
                a, b, c, d = i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j + 2, i * n + j + 2
                for tri in ((a, b, c), (a, c, d)):
                    k += 1
                    out.append(f"t {k} {region} {tri[0]} {tri[1]} {tri[2]}")
        out.append("s 2 Accept Donor")
        out += [f"n {i * n + j + 1} Si 1e17 1e10" for i in range(len(us)) for j in range(4, n)]
        path.write_text("\n".join(out) + "\n")
        return path

    at, down = [0.0, 0.4, 0.5, 0.55, 0.65, 0.8, 1.2, 1.6], [0.0, 0.012, 0.022, 0.032, 0.08, 0.2, 0.26, 0.26]
    oxide = [0.008, 0.008, 0.014, 0.035, 0.12, 0.37, 0.52, 0.52]
    top = lambda u: float(np.interp(u, at, down))
    thick = lambda u: float(np.interp(u, at, oxide))
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        base = tif(tmp_path / "base.tif", np.linspace(0, 1, 21), lambda x: 0.0, lambda x: -0.008)
        cut = CutSpec(tif(tmp_path / "cut.tif", np.linspace(0, 1.6, 81), top, lambda u: top(u) - thick(u)),
                      blend="scale", align="surface", recess_tol=0.005)
        planes = surface_planes(cut, 1.6, 0.02, float("inf"))
        extrude_tif2d_to_tif3d(base, tmp_path / "joined.tif3d", planes, extra_cuts=[cut])
        joined = (tmp_path / "joined.tif3d").read_text()

    points, prisms, regions = [], [], {}
    for line in joined.splitlines():
        w = line.split()
        if w[0] == "c":
            points.append([float(v) for v in w[2:5]])
        elif w[0] == "r":
            regions[int(w[1])] = w[2]
        elif w[0] == "p":
            prisms.append([int(v) for v in w[2:9]])
    points, prisms = np.array(points), np.array(prisms)
    material = np.array([regions[r] for r in prisms[:, 0]])
    for face in (prisms[:, 1:4], prisms[:, 4:7]):              # no prism is folded over
        (ax, ay), (bx, by), (cx, cy) = (points[face[:, i], :2].T for i in range(3))
        area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        assert (area > 0).all() or (area < 0).all()
    for z in planes[1:]:                                       # the layer that ends at this plane
        ends = np.abs(points[prisms[:, 4], 2] - z) < 1e-6
        y = lambda name: points[prisms[ends & (material == name)][:, 4:7].ravel(), 1]
        found = y("Silicon").min() - y("PolySi").max()
        assert abs(found - thick(z)) < 0.002 + 0.1 * thick(z), (z, found, thick(z))


def test_25d_plan():
    """Where the width cuts of a 2.5D device apply follows from the layout: the gate cut on the poly
    span, the S/D cut on both sides of it up to the active edge, the field ends extruded as they are;
    a cut drawn toward the base is mirrored; cuts that cannot be joined are refused."""
    try:
        import gdstk  # noqa: F401
    except ImportError:
        return _skip("gdstk is not installed")
    import fab_25d
    with tempfile.TemporaryDirectory() as tmp:
        deck = _project_25d(Path(tmp) / "p")
        layout = deck.parent / "layout" / "devices.json"
        plan = fab_25d.plan_for(layout, DECK_25D, "fet25")
        cuts = {c["name"]: c for c in plan["cuts"]}
        assert plan["half_width"] == 1.0 and abs(plan["z_max"] - 2.4) < 1e-9, plan
        assert cuts["gate_w"]["ranges"] == [[4.5, 5.5]], cuts["gate_w"]
        assert cuts["sd_w"]["ranges"] == [[2.0, 4.5], [5.5, 8.0]], cuts["sd_w"]
        assert plan["unmatched"] == [[0.0, 2.0], [8.0, 10.0]]
        assert not cuts["gate_w"]["mirror"] and cuts["gate_w"]["origin_shift"] == 0.0
        lines = "\n".join(fab_25d.plan_lines(plan, "fet25"))
        assert "gate_w" in lines and "applies X 4.5–5.5" in lines
        # a contact on silicon reaches across the width as far as its hole (0.5), the gate to the
        # active edge, the field ends all the way; a Z plane where the contacts end
        reach = fab_25d.contact_limit(plan)
        assert (reach(3.0), reach(7.0), reach(5.0), reach(1.0)) == (0.5, 0.5, 1.0, 2.4), plan["contact_z"]
        planes = fab_25d.z_planes(plan, (), [3.0, 7.0])
        assert planes[0] == 0.0 and planes[-1] == 2.4 and 0.5 in planes and max(
            b - a for a, b in zip(planes, planes[1:])) <= plan["options"]["dz_max"] + 1e-9, planes
        # drawn the other way (from the far end toward the base): mirrored about its far end
        flipped = _project_25d(Path(tmp) / "q", gate=[[5, 2.4], [5, 0]])
        plan = fab_25d.plan_for(flipped.parent / "layout" / "devices.json", DECK_25D, "fet25")
        gate = next(c for c in plan["cuts"] if c["name"] == "gate_w")
        assert gate["mirror"] and abs(gate["origin_shift"] - 2.4) < 1e-9 and gate["ranges"] == [[4.5, 5.5]], gate
        # refused: not at right angles, not crossing, too short
        for name, gate, words in (("r", [[4, 0], [6, 2]], "right angles"), ("s", [[12, 0], [12, 2.4]], "does not cross"),
                                  ("t", [[5, 0], [5, 0.8]], "inside the active edge")):
            bad = _project_25d(Path(tmp) / name, gate=gate)
            try:
                fab_25d.plan_for(bad.parent / "layout" / "devices.json", DECK_25D, "fet25")
            except ValueError as error:
                assert words in str(error), error
            else:
                raise AssertionError(f"{gate} was accepted")
        # set by hand: x_ranges replace the automatic ones
        data = json.loads(layout.read_text())
        data["devices"]["fet25"]["extrude"] = {"x_ranges": {"gate_w": [[4, 6]]}, "dz_max": 0.2}
        layout.write_text(json.dumps(data))
        plan = fab_25d.plan_for(layout, DECK_25D, "fet25")
        gate = next(c for c in plan["cuts"] if c["name"] == "gate_w")
        assert gate["ranges"] == [[4, 6]] and not gate["auto"] and plan["options"]["dz_max"] == 0.2


def test_25d_devices_and_forms():
    """The Devices dialog's 2.5D kind: a join of 2D cuts of one cell, checked against the other
    devices; a renamed cut keeps its place in the join; the 2.5D mesh form writes "extrude"."""
    import device_specs
    import genius_specs
    data = {"devices": {"a": {"cell": "C", "cut": [[0, 0], [1, 0]]}, "b": {"cell": "C", "cut": [[0.5, 0], [0.5, 1]]},
                        "w": {"cell": "C", "window": [[0, 0], [1, 1]]}}}
    name, entry = device_specs.device_entry({"name": "j", "kind": "join", "cell": "C", "base": "a", "cuts": ["b"]})
    assert entry == {"cell": "C", "join": {"base": "a", "cuts": ["b"]}}
    new = device_specs.set_device(data, None, name, entry)
    assert device_specs.form_values("j", new["devices"]["j"])["kind"] == "join"
    device_specs.check_devices(new)
    # uniform 2.5D extrusion (no width cuts) is allowed
    u_name, u_entry = device_specs.device_entry({"name": "u", "kind": "join", "cell": "C", "base": "a", "cuts": []})
    assert u_entry == {"cell": "C", "join": {"base": "a", "cuts": []}}
    device_specs.check_devices(device_specs.set_device(data, None, u_name, u_entry))
    for cuts, words in ((["w"], "not a 2D cut"), (["a"], "named twice")):
        try:
            device_specs.set_device(data, None, *device_specs.device_entry(
                {"name": "j", "kind": "join", "cell": "C", "base": "a", "cuts": cuts}))
        except ValueError as error:
            assert words in str(error), error
        else:
            raise AssertionError(cuts)
    renamed = device_specs.set_device(new, "b", "b2", new["devices"]["b"])
    assert renamed["devices"]["j"]["join"] == {"base": "a", "cuts": ["b2"]}
    removed = {**new, "devices": {k: v for k, v in new["devices"].items() if k != "b"}}
    try:
        device_specs.check_devices(removed)
    except ValueError as error:
        assert "not a 2D cut" in str(error)
    else:
        raise AssertionError("a join of a removed cut was saved")
    entry = {"cell": "C", "join": {"base": "a", "cuts": ["b"]}, "width_um": 2}
    fields = {f["name"]: f for f in genius_specs.extrude_form(entry)}
    assert fields["width_um"]["default"] == "2" and "x_ranges:b" in fields
    raw, width = genius_specs.extrude_values({"width_um": "2", "dz_max": "0.2", "blend": "add", "carve": "no",
                                              "dy_step": "0.02", "x_ranges:b": "1-2, 3 to 4"})
    assert raw == {"dz_max": 0.2, "blend": "add", "carve": False, "x_ranges": {"b": [[1, 2], [3, 4]]}} and width == 2


def _grid_tif(path: Path, us, ys, region_of, doping_of=lambda u, y: (1e17, 1e10)) -> Path:
    """A structured TIF: nodes on us x ys, two triangles per cell, region_of(u, y) -> "Si" or "Ox" at the
    cell centre; doping_of(u, y) -> (acceptor, donor) at the nodes."""
    lines = ["h TIF V1.0"]
    for j, y in enumerate(ys):
        for i, u in enumerate(us):
            lines.append(f"c {j * len(us) + i + 1} {u:.6f} {y:.6f}")
    lines += ["r 1 Si silicon", "r 2 Ox oxide"]
    t = 1
    for j in range(len(ys) - 1):
        for i in range(len(us) - 1):
            a = j * len(us) + i + 1
            b, c, d = a + 1, a + len(us) + 1, a + len(us)
            reg = 1 if region_of((us[i] + us[i + 1]) / 2, (ys[j] + ys[j + 1]) / 2) == "Si" else 2
            lines += [f"t {t} {reg} {a} {b} {c}", f"t {t + 1} {reg} {a} {c} {d}"]
            t += 2
    lines.append("s 2 Accept Donor")
    for j, y in enumerate(ys):
        for i, u in enumerate(us):
            acceptor, donor = doping_of(u, y)
            lines += [f"n {j * len(us) + i + 1} Si {acceptor:.6e} {donor:.6e}", f"n {j * len(us) + i + 1} Ox 0.0 0.0"]
    path.write_text("\n".join(lines) + "\n")
    return path


def test_25d_surface_align():
    """A width cut sits on the base cut's silicon surface: a 0.3 nm difference between the two process
    runs carves nothing in the channel, while the cut's LOCOS recess is carved (extrude_3d align="surface")."""
    import numpy as np
    from extrude_3d import CutSpec, _PreparedCut, _silicon_surface, parse_tif2d
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ys = [0.0, 0.0050, 0.0100, 0.0103, 0.0110, 0.0150, 0.0300, 0.0600, 0.1000, 0.1500, 0.3000]
        # base cut along the channel: gate oxide down to y = 0.0100, silicon below it
        base = _grid_tif(tmp / "base.tif", [0.0, 0.5, 1.0, 1.5, 2.0], ys, lambda u, y: "Si" if y > 0.0100 else "Ox")
        # width cut: its oxide ends 0.3 nm deeper (another run), and LOCOS takes the silicon to 0.1 um past u = 0.6
        cut = _grid_tif(tmp / "cut.tif", [0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2], ys,
                        lambda u, y: "Si" if y > (0.1000 if u > 0.6 else 0.0103) else "Ox")
        m2 = parse_tif2d(base)
        ids = sorted(m2.nodes)
        index = {n: i for i, n in enumerate(ids)}
        xy = np.array([m2.nodes[n] for n in ids])
        rows = np.array([[index[a], index[b], index[c]] for rid, a, b, c in m2.tris if m2.regions[rid][0] == "Si"])
        surface = _silicon_surface(xy[:, 0], xy[:, 1], rows)
        assert abs(surface(np.array([1.0]))[0] - 0.0100) < 1e-9
        x = np.full(4, 1.0)
        y = np.array([0.01015, 0.0107, 0.05, 0.2])       # silicon of the base just below its surface, and deeper
        surf = _PreparedCut(CutSpec(cut, "Z-Y", align="surface", recess_tol=0.005), 0.0100, surface)
        assert not surf.query_is_oxide(x, y, np.full(4, 0.3)).any(), "the channel skin was carved"
        assert surf.query_is_oxide(x, y, np.full(4, 0.9)).tolist() == [True, True, True, False]
        from extrude_3d import surface_planes
        planes = surface_planes(CutSpec(cut, "Z-Y", align="surface"), 1.2)
        assert planes[0] == 0.0 and planes[-1] == 1.2 and max(np.diff(planes)) <= 0.3 + 1e-9, planes
        assert sum(0.58 < z < 0.62 for z in planes) >= 2, f"the LOCOS step is not bracketed: {planes}"
        valid, _, acceptor = surf.query_doping(x[:1], np.array([0.05]), np.array([0.9]))
        assert valid[0] and acceptor[0] == 1e17, "a node in the cut's oxide takes its nearest silicon's doping"

        # doping, blend "scale": Z = 0 stays the base; across the width the S/D falls off with the cut's
        # and the field implant is added
        from extrude_3d import extrude_tif2d_to_tif3d
        n_plus = lambda u: 1e20 if u < 0.5 else 1e10
        base2 = _grid_tif(tmp / "base2.tif", [0.0, 0.25, 0.5, 1.0], ys, lambda u, y: "Si" if y > 0.0100 else "Ox",
                          lambda u, y: (1e17, n_plus(u)))
        cut2 = _grid_tif(tmp / "cut2.tif", [0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2], ys,
                         lambda u, y: "Si" if y > (0.1000 if u > 0.6 else 0.0103) else "Ox",
                         lambda u, y: (5e17 if u > 0.7 else 1e17, 2e20 if u < 0.7 else 1e10))
        out = tmp / "joined.tif3d"
        extrude_tif2d_to_tif3d(base2, out, [0.0, 0.3, 1.0], z_sti=None, extra_cuts=[
            CutSpec(cut2, "Z-Y", blend="scale", x_range=(0.0, 0.5), align="surface", recess_tol=0.005)])
        coords, dop = {}, {}
        for line in out.read_text().splitlines():
            w = line.split()
            if w and w[0] == "c":
                coords[int(w[1])] = tuple(round(float(v), 6) for v in w[2:5])
            elif w and w[0] == "n" and len(w) >= 5 and float(w[3]) > 0:
                dop[coords[int(w[1])]] = (float(w[4]), float(w[3]))   # "s 2 Donor Acceptor"
        a0, d0 = dop[(0.25, 0.15, 0.0)]
        assert abs(d0 / 1e20 - 1) < 1e-6 and abs(a0 / 1e17 - 1) < 1e-6, (a0, d0)   # the base, not the cut's 2e20
        a1, d1 = dop[(0.25, 0.15, 1.0)]
        assert abs(a1 / 5e17 - 1) < 1e-6 and d1 < 1e11, (a1, d1)                    # field implant in, S/D gone
        assert dop[(1.0, 0.15, 1.0)] == dop[(1.0, 0.15, 0.0)]                        # outside the cut's X range
    print("2.5D surface alignment: no channel skin carved, LOCOS recess carved, Z = 0 doping is the base OK")


def test_25d_header():
    """The joined mesh's Genius header: TIF3D import, contacts as faces (2D contact resistance in
    ohm um over the modelled width), an interface per semiconductor/oxide pair of the 3D regions."""
    import fab_25d
    head = """# @env GENIUS_VANDORT=1
GLOBAL TExternal=300 DopingScale=1e18 Z.Width=1.0

IMPORT TIFFile="device.tif"

CONTACT  Type=OhmicContact ID=source Res=198 Cap=0 Ind=0
CONTACT  Type=OhmicContact ID=gate Res=0 Cap=0 Ind=0
BOUNDARY Type=OhmicContact ID=body Res=0 Cap=0 Ind=0
BOUNDARY Type=InsulatorInterface ID=region_0_to_region_1 QF=1e+10
PMI Region=region_0 Type=Mobility Model=IALM
MODEL Region=region_0 Fermi=false

METHOD Type=DDML1 NS=Basic LS=MUMPS MaxIteration=80 Damping=Potential
"""
    info = {"contacts": ["source", "gate", "body"],
            "regions": [(0, "Silicon", "region_0"), (1, "SiO2", "region_1"), (2, "PolySi", "region_2"), (3, "SiO2", "sti_oxide")]}
    out = fab_25d.header_3d(head, info, 0.5)
    assert 'IMPORT TIF3DFile="device.tif3d"' in out and "Z.Width" not in out and "GENIUS_VANDORT" in out
    assert "BOUNDARY Type=OhmicContact ID=source Res=396 Cap=0 Ind=0" in out and "CONTACT" not in out
    interfaces = [line for line in out.splitlines() if "InsulatorInterface" in line]
    assert len(interfaces) == 4 and all("QF=1e+10" in line for line in interfaces), interfaces
    assert "ID=region_0_to_sti_oxide" in out and out.index("InsulatorInterface") < out.index("PMI")
    # a silicon surface carved in steps by the width cuts: no surface-field treatment; it stays on otherwise
    assert "ESurface" not in out
    models = [line for line in fab_25d.header_3d(head, info, 0.5, stepped=True).splitlines() if line.startswith("MODEL")]
    assert models == ["MODEL Region=region_0 Fermi=false ESurface=false"], models
    touching = fab_25d.header_3d(head, info, 0.5, {(0, 1), (1, 2), (0, 2)})     # only the pairs that share faces
    assert [line.split()[2] for line in touching.splitlines() if "InsulatorInterface" in line] == [
        "ID=region_0_to_region_1", "ID=region_1_to_region_2"]
    with tempfile.TemporaryDirectory() as tmp:     # two prisms of regions 0 and 3 sharing a triangle
        mesh = Path(tmp) / "m.tif3d"
        mesh.write_text("h TIF3D V1.1\np 0 0 0 1 2 3 4 5\np 1 3 3 4 5 6 7 8\n")
        assert fab_25d.touching(mesh) == {(0, 3)}
    try:
        fab_25d.header_3d(head, {**info, "contacts": ["gate", "body"]}, 0.5)
    except ValueError as error:
        assert "source" in str(error)
    else:
        raise AssertionError("a contact without faces was accepted")


def test_25d_tree():
    """A 2.5D wafer runs its base cut's process; its width cuts run as input wafers with the same
    choices; one assembly node per 2.5D wafer joins them, and its tests hang below it. The run plan
    makes the inputs before the assembly."""
    try:
        import gdstk  # noqa: F401
    except ImportError:
        return _skip("gdstk is not installed")
    import fab_run
    with tempfile.TemporaryDirectory() as tmp:
        deck = _project_25d(Path(tmp) / "p")
        (deck.parent / "genius").mkdir()
        (deck.parent / "genius" / "fet25.inp").write_text(
            "physics poly_depletion=on\nCONTACT Type=OhmicContact ID=source\nCONTACT Type=OhmicContact ID=body Label=backside\n"
            "test transfer vds=0.05 vgs.stop=1\n")
        design = fab_doe.Design(devices=["fet25", "base"], factors={"dose": ["1e12", "2e12"]})
        result = tree(DECK_25D, design, deck=deck)
        assert not result["problems"], result["problems"]
        assert result["devices_25d"] == ["fet25"]
        rows = len(result["flow"]["cells"])
        assert result["assembly"]["index"] == rows and result["electrical"]["index"] == rows + 1
        wafers = result["wafers"]
        inputs = [w for w in wafers if w.get("input")]
        assert sorted(w["choice"]["device"] for w in inputs) == ["gate_w", "gate_w", "sd_w", "sd_w"]
        j = [w for w in wafers if w["choice"]["device"] == "fet25"]
        b = [w for w in wafers if w["choice"]["device"] == "base"]
        assert [w["keys"] for w in j] == [w["keys"] for w in b]          # the 2.5D wafer runs the base cut's process
        assemblies = [n for n in result["nodes"] if n.get("kind") == "assembly"]
        assert len(assemblies) == 2 and all(n["dim"] == 2.5 and set(n["inputs"]) == {"gate_w", "sd_w"} for n in assemblies)
        for node in assemblies:
            wafer = wafers[node["wafers"][0] - 1]
            assert node["parent"] == wafer["keys"][-1]
            for cut, key in node["inputs"].items():
                feeder = next(w for w in inputs if w["choice"] == {**wafer["choice"], "device": cut})
                assert feeder["keys"][-1] == key and feeder["input_of"] == [wafer["number"]]
        tests = [n for n in result["nodes"] if n.get("kind") == "electrical"]
        assert sorted(n["device"] for n in tests) == ["fet25", "fet25"]        # base has no Genius file; inputs no tests
        assert {n["parent"] for n in tests} == {n["id"] for n in assemblies}
        assert all(n["dim"] == 2.5 and n["width_um"] == 1.0 for n in tests)
        # the plan: the inputs' process runs too, before the assembly
        root = Path(tmp) / "fab"
        one = assemblies[0]
        segments = fab_run.plan(result, root, {one["key"]}, set())
        made = {k for s in segments for k in s.keys}
        assert one["key"] in made and all(next(n["key"] for n in result["nodes"] if n["id"] == i) in made
                                          for i in one["inputs"].values())
        assert [s.kind for s in segments if one["key"] in s.keys] == ["assembly"]
        # moving a width cut changes the assembly (and its tests), not the base cut's process
        layout = deck.parent / "layout" / "devices.json"
        data = json.loads(layout.read_text())
        data["devices"]["sd_w"]["cut"] = [[3.2, 0], [3.2, 2.4]]
        layout.write_text(json.dumps(data))
        again = tree(DECK_25D, design, deck=deck)

        def keys(r, pick):
            return {n["key"] for n in r["nodes"] if pick(n)}
        assert not keys(again, lambda n: n.get("kind") == "assembly") & keys(result, lambda n: n.get("kind") == "assembly")
        assert not keys(again, lambda n: n.get("kind") == "electrical") & keys(result, lambda n: n.get("kind") == "electrical")
        b_number = b[0]["number"]
        base_nodes = lambda n: b_number in n["wafers"] and n["row"] < rows   # noqa: E731
        assert keys(again, base_nodes) == keys(result, base_nodes) and keys(result, base_nodes)
        assert [w["keys"] for w in again["wafers"]] == [w["keys"] for w in wafers]   # same masks crossed: same process


def test_segment_deck():
    import fab_run
    import runner
    flow = fab_flow.parse(DECK)
    rendered = runner.render_case(DECK, {"dose": "2e13"}, None, {})[0]
    top = fab_run.segment_deck(flow, rendered, [0, 1], restart=False)
    assert "initialize boron" in top and "implant boron" not in top and "infile" not in top
    assert top.count("structure outfile=fab-row") == 2 and "printf fab_saved_row 2" in top
    assert top.index("structure outfile=fab-row001.str") < top.index("diffuse time=10 temp=1000 dryo2")
    branch = fab_run.segment_deck(flow, rendered, [2, 3], restart=True)
    lines = branch.splitlines()
    assert "option quiet" in lines and f"structure infile={fab_run.PARENT_FILE}" in lines
    assert "initialize boron conc=1e15" not in lines and "line x loc=0 spac=0.1 tag=left" not in lines
    assert "implant boron dose=2e13 energy=30" in lines and "quit" not in lines
    assert lines[-2:] == ["structure outfile=fab-row004.str", "printf fab_saved_row 4"]
    # a split between a diffusion and its `continue` cannot restart
    chained = DECK.replace("structure outfile=inside_chain.str\n", "#%% cell id=late\n", 1)
    chained = "#%% cell id=top\n" + chained
    late = fab_flow.parse(chained)
    assert any("cannot be cut" in p for c in late.cells for p in c.problems)
    marked = runner.render_case(chained, {"dose": "1e13"}, None, {})[0]
    row = [c.id for c in late.cells].index("late")
    try:
        fab_run.segment_deck(late, marked, [row], restart=True)
    except ValueError as error:
        assert "continue" in str(error)
    else:
        raise AssertionError("a restart before diffuse ... continue was accepted")


# ---- viewer API

def test_fab_api():
    import server
    app = server.App(token="fab-test-token-0123456789")
    httpd = server._Server(("127.0.0.1", 0), server.make_handler(app))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}/"

    def call(route, body=None, token=True):
        headers = {"X-OTV": app.token} if token else {}
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(base + "api/" + route, data=data, headers=headers,
                                     method="GET" if data is None else "POST")
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read())

    def error(route, body=None, token=True):
        try:
            call(route, body, token)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read()).get("error", "")
        raise AssertionError(f"{route} did not fail")

    try:
        with tempfile.TemporaryDirectory() as tmp:
            deck = Path(tmp) / "process.in"
            deck.write_text(DECK)
            assert error("fab/open", {"path": str(deck)}, token=False)[0] == 403
            opened = call("fab/open", {"path": str(deck)})
            assert opened["text"] == DECK and len(opened["tree"]["flow"]["cells"]) == 4
            assert opened["tree"]["design_file"].endswith("process.fab.json")
            design = {"factors": {"dose": ["1e13", "2e13"]}, "workers": 2}
            preview = call("fab/tree", {"path": str(deck), "design": design})
            assert len(preview["wafers"]) == 2 and not (Path(tmp) / "process.fab.json").exists()
            edited = call("fab/tree", {"path": str(deck), "design": design, "text": DECK.replace("temp=950", "temp=900")})
            assert edited["wafers"][0]["keys"][:3] == preview["wafers"][0]["keys"][:3]
            assert edited["wafers"][0]["keys"][3] != preview["wafers"][0]["keys"][3]
            call("fab/design-save", {"path": str(deck), "design": design})
            assert json.loads((Path(tmp) / "process.fab.json").read_text())["factors"] == design["factors"]
            assert len(call("fab/open", {"path": str(deck)})["tree"]["wafers"]) == 2
            other = Path(tmp) / "notes.txt"
            other.write_text("x")
            assert error("fab/open", {"path": str(other)})[0] == 400
            assert error("fab/design-save", {"path": str(deck), "design": {"workers": "many"}})[0] == 400

            # cell edits work on the page's text; saving checks the file is the one the page read
            opened = call("fab/open", {"path": str(deck)})
            edit = call("fab/edit", {"path": str(deck), "text": opened["text"], "op": "insert",
                                     "args": {"at": 1, "title": "Clean", "body": "etch oxide all\n"}})
            assert edit["cell"] == "clean" and deck.read_text() == DECK
            assert [c["id"] for c in edit["tree"]["flow"]["cells"]][:2] == ["initial", "clean"]
            assert error("fab/edit", {"path": str(deck), "text": DECK, "op": "delete", "args": {"cell": "nope"}})[0] == 400
            variant = call("fab/edit", {"path": str(deck), "text": DECK, "op": "variant-add",
                                        "args": {"cell": "anneal", "name": "hot", "body": "diffuse time=10 temp=1050\n"}})
            anneal = variant["tree"]["flow"]["cells"][-1]
            assert anneal["variants"] == ["base", "hot"] and anneal["variant_bodies"]["hot"] == "diffuse time=10 temp=1050\n"
            assert error("fab/edit", {"path": str(deck), "text": variant["text"], "op": "variant-add",
                                      "args": {"cell": "anneal", "name": "skip", "body": ""}})[0] == 400
            saved = call("fab/save", {"path": str(deck), "text": edit["text"], "base": opened["base"]})
            assert deck.read_text() == edit["text"] and saved["base"] != opened["base"]
            code, message = error("fab/save", {"path": str(deck), "text": DECK, "base": opened["base"]})
            assert code == 400 and "changed on disk" in message and deck.read_text() == edit["text"]
            call("fab/save", {"path": str(deck), "text": DECK, "base": saved["base"]})
            assert deck.read_text() == DECK

            # wizards: fields, and cards or the reason there are none yet
            try:
                fields = call("fab/wizard", {"op": "Implant"})
            except urllib.error.HTTPError as e:
                fields = None
                assert "catalog" in json.loads(e.read()).get("error", "").lower()
            if fields is not None:
                assert [f["name"] for f in fields["fields"]] == [
                    "impurity", "dose", "energy", "model", "angle", "rotation", "mult.rot"]
                for no_mod in ("Deposit", "Implant", "Diffuse", "Oxidize", "Etch"):
                    assert "model_cards" not in call("fab/wizard", {"op": no_mod})
                diff_fields = [f["name"] for f in call("fab/wizard", {"op": "Diffuse"})["fields"]]
                assert "defectm" in diff_fields and "oxidem" in diff_fields
                ox_fields = [f["name"] for f in call("fab/wizard", {"op": "Oxidize"})["fields"]]
                assert "defectm" in ox_fields and "oxidem" in ox_fields
                cards = call("fab/wizard-cards", {"op": "Implant", "values": {"impurity": "boron", "dose": "1e13",
                              "energy": "30"}})
                assert cards == {"text": "implant dose=1e13 energy=30 boron"}, cards
                diff = call("fab/wizard-cards", {"op": "Diffuse", "values": {"temp": "900", "time": "10",
                              "ambient": "nitrogen", "defectm": "fermi"}})
                assert diff == {"text": "method fermi\ndiffuse temp=900 time=10 nitrogen"}, diff
                ox = call("fab/wizard-cards", {"op": "Oxidize", "values": {"temp": "1000", "time": "20",
                            "ambient": "dryo2", "defectm": "two.dim", "oxidem": "viscous"}})
                assert ox == {"text": "method two.dim viscous\ndiffuse temp=1000 time=20 dryo2"}, ox
                assert call("fab/wizard-cards", {"op": "Implant", "values": {}})["error"].startswith("Choose an implant")
                etch = call("fab/wizard", {"op": "Etch", "mode": "mask", "text": "mask name=ACT gds=1/0\n"})
                assert "model_cards" not in etch
                assert etch["fields"][1]["choices"][0]["value"] == "ACT"
                assert "method" in call("fab/wizard", {"op": "Model"})["cards"]
                assert call("fab/wizard", {"op": "Structure"})["fields"][0]["name"] == "origin"
                # Extract and Report wizards
                ext = call("fab/wizard", {"op": "Extract", "text": "structure outfile=ox.str\n"})
                assert "model_cards" not in ext and ext["mode"] == "Film thickness"
                assert ext["fields"][1]["default"] == "ox.str"
                ext_meas = call("fab/wizard-cards", {"op": "Extract", "mode": "Film thickness",
                                "values": {"label": "Gate ox", "artifact": "ox.str", "s0": "1", "s1": "SiO2", "unit": "µm"}})
                assert ext_meas["text"].startswith("#| @measure ox.str ") and "title='Gate ox'" in ext_meas["text"]
                ext_chk = call("fab/wizard-cards", {"op": "Extract", "mode": "Junction depth",
                               "values": {"label": "Xj", "artifact": "final.str", "s0": "1", "s1": "0", "s2": "1",
                                          "unit": "µm", "nominal": "0.2"}})
                assert ext_chk["text"].startswith("#| @check Xj final.str ") and "nominal=0.2" in ext_chk["text"]
                ext_prof = call("fab/wizard-cards", {"op": "Extract", "mode": "Doping cutline",
                                "values": {"label": "Channel", "artifact": "final.str", "s0": "1", "s1": "0",
                                           "s2": "1", "s3": "1", "s4": "NetDoping", "s5": "200", "s6": "log"}})
                assert ext_prof["text"].startswith("#| @measure final.str ") and "Doping cutline" in ext_prof["text"]
                # Verify extracted lines parse into DOE table columns
                import fab_results
                tbl = fab_results.table(deck, DECK + "\n" + ext_meas["text"] + "\n" + ext_chk["text"] + "\n", preview)
                col_labels = [c["label"] for c in tbl["columns"]]
                assert "Gate ox" in col_labels and "Xj" in col_labels, col_labels
                rep = call("fab/wizard", {"op": "Report", "text": "structure outfile=ox.str\n"})
                assert "model_cards" not in rep and rep["mode"] == "structure" and rep["fields"][0]["default"] == "ox.str"
                rep_img = call("fab/wizard-cards", {"op": "Report", "mode": "structure",
                               "values": {"file": "ox.str", "field": "Material", "scale": "linear", "title": "Cross section"}})
                assert rep_img["text"] == "#| @structure ox.str field=Material scale=linear title='Cross section'", rep_img
                rep_md = call("fab/wizard-cards", {"op": "Report", "mode": "markdown",
                              "values": {"text": "# Summary\nGood.", "new_slide": "On"}})
                assert rep_md["text"] == "#| @slide\n#| # Summary\n#| Good.", rep_md
            # new project from a GDS, then its devices (needs gdstk)
            try:
                import gdstk  # noqa: F401
            except ImportError:
                gdstk = None
            if gdstk is not None:
                made = call("fab/project-new", {"name": "chip", "location": tmp, "gds": str(_gds(tmp))})
                new_deck = Path(made["deck"])
                assert made["masks"] and new_deck == Path(tmp) / "chip" / "process.in" and new_deck.is_file()
                assert error("fab/project-new", {"name": "chip", "location": tmp})[1].endswith("is not empty.")
                devices = call("fab/devices", {"path": str(new_deck)})
                assert devices["cells"] == ["EMPTY", "NMOS"] and devices["data"]["devices"] == {}
                values = {"name": "nmos", "cell": "NMOS", "x0": "0", "y0": "0", "x1": "6", "y1": "0"}
                checked = call("fab/device-check", {"path": str(new_deck), "data": devices["data"], "values": values})
                assert checked["openings"][0].startswith("nmos: cut 6 µm"), checked
                assert "error" in call("fab/device-check", {"path": str(new_deck), "data": devices["data"],
                                                            "values": {**values, "x1": "0"}})
                pic = call("fab/device-picture", {"path": str(new_deck), "data": devices["data"], "cell": "NMOS"})
                assert len(pic["layers"]) == 2
                saved = call("fab/devices-save", {"path": str(new_deck), "data": checked["data"], "base": devices["base"]})
                assert saved["tree"]["devices"] == ["nmos"] and saved["data"]["devices"]["nmos"]["cell"] == "NMOS"
                assert "changed on disk" in error("fab/devices-save", {"path": str(new_deck), "data": checked["data"],
                                                                       "base": devices["base"]})[1]
            # examples: copied into the projects folder once, or as a new copy
            projects = Path(tmp) / "projects"
            saved = os.environ.get("TCAD_PROJECTS")
            os.environ["TCAD_PROJECTS"] = str(projects)
            try:
                listed = call("fab/examples")
                manifest = json.loads((ROOT / "decks" / "examples.json").read_text())
                supported = manifest.get("supported", manifest.get("examples", []))
                unsupported = manifest.get("unsupported", [])
                names = supported + unsupported
                assert [e["name"] for e in listed["examples"]] == names and not any(e["copy"] for e in listed["examples"])
                assert [e["name"] for e in listed["examples"] if e["supported"]] == supported
                assert [e["name"] for e in listed["examples"] if not e["supported"]] == unsupported
                first = call("fab/example-open", {"name": "rit_npn1991"})
                assert first["copied"] and Path(first["deck"]) == projects / "rit_npn1991" / "process.in"
                again = call("fab/example-open", {"name": "rit_npn1991"})
                assert again == {"deck": first["deck"], "copied": False}
                fresh = call("fab/example-open", {"name": "rit_npn1991", "fresh": True})
                assert Path(fresh["deck"]) == projects / "rit_npn1991_2" / "process.in"
                assert (projects / "rit_npn1991_2" / "layout" / "devices.json").is_file()
                assert [e["copy"] for e in call("fab/examples")["examples"] if e["name"] == "rit_npn1991"] == [first["deck"]]
                assert "no example named" in error("fab/example-open", {"name": "../rit_npn1991"})[1]
                opened = call("fab/open", {"path": first["deck"]})
                assert opened["tree"]["devices"] == ["npn"]
                assert len(opened["tree"]["wafers"]) == (1 if gdstk is not None else 0)   # the layout needs gdstk
            finally:
                if saved is None:
                    os.environ.pop("TCAD_PROJECTS", None)
                else:
                    os.environ["TCAD_PROJECTS"] = saved
        page = urllib.request.urlopen(base + "fab.html", timeout=5).read()
        assert b"Open TCAD Wafer Fab" in page
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_1d_and_all_dimensions():
    """1D point devices, uniform 2.5D extrusion, and all four dimensions (1D, 2D, 2.5D, 3D)
    working seamlessly together in both ucbcmos161 and ucbcmos161_3d."""
    import device_specs
    import fab_25d
    import genius_specs
    try:
        import gdstk  # noqa: F401
    except ImportError:
        import pytest
        pytest.skip("gdstk is not installed")

    # 1D point form round-trip
    name, entry = device_specs.device_entry({"name": "col", "kind": "point", "cell": "C", "x0": "2.5", "y0": "0.0"})
    assert name == "col" and entry == {"cell": "C", "point": [2.5, 0.0]}
    assert device_specs.is_point(entry)
    assert device_specs.form_values("col", entry)["kind"] == "point"

    # Both UCB CMOS161 examples must have 1D, 2D, 2.5D, and 3D devices and build a problem-free tree
    for folder, selection in (
        ("ucbcmos161", ["nmos_cap", "nmos_sd", "nmos_l2", "nmos_l2_25d", "nmos_l2_3d"]),
        ("ucbcmos161_3d", ["nmos_2x2_1d", "nmos_2x2_sd_1d", "nmos_2x2_xy", "nmos_2x2_25d", "nmos_2x2_3d"]),
    ):
        deck = ROOT / "decks" / folder / "process.in"
        layout = deck.parent / "layout" / "devices.json"
        text = deck.read_text(encoding="utf-8")
        tree = fab_doe.build_tree(deck, text, fab_doe.Design(devices=selection))
        assert not tree["problems"], f"{folder}: {tree['problems']}"
        assert tree["devices_1d"], f"{folder}: missing 1D devices"
        assert tree["devices_25d"], f"{folder}: missing 2.5D devices"
        assert tree["devices_3d"], f"{folder}: missing 3D devices"
        assert "assembly" in tree and "electrical" in tree
        dims_seen = {n.get("dim", 2) for n in tree["nodes"]}
        assert {1, 2, 2.5, 3}.issubset(dims_seen), f"{folder}: expected all 4 dims, saw {dims_seen}"
        ov = genius_specs.device_files(deck, text, layout, selection)
        by_dev = {d["device"]: d for d in ov["devices"]}
        assert {d["dim"] for d in ov["devices"]} == {1, 2, 2.5, 3}
        # 1D mid-channel / cap device picks up the 'gate' label on POLY
        cap = selection[0]
        assert "gate" in by_dev[cap]["labels"], f"{folder}/{cap}: {by_dev[cap]['labels']}"

    # Uniform 2.5D extrusion (0 width cuts) plans cleanly without needing any width cut
    layout = ROOT / "decks" / "ucbcmos161_3d" / "layout" / "devices.json"
    text = (ROOT / "decks" / "ucbcmos161_3d" / "process.in").read_text(encoding="utf-8")
    data = json.loads(layout.read_text(encoding="utf-8"))
    data["devices"]["nmos_uniform_25d"] = {"cell": "NMOS_2X2", "join": {"base": "nmos_2x2_xy", "cuts": []}, "width_um": 2.0}
    plan = fab_25d.plan_join(layout, data, "nmos_uniform_25d", fab_25d.layer_map_of(text))
    assert plan["cuts"] == [] and plan["half_width"] == 1.0 and plan["z_max"] == 1.0
    assert fab_25d.z_planes(plan)[0] == 0.0 and fab_25d.z_planes(plan)[-1] == 1.0
    assert any("uniform extrusion" in line for line in fab_25d.plan_lines(plan, "nmos_uniform_25d"))


def test_genius_tests_obey_workers_and_cores():
    """The Genius tests of a run go at most `workers` at once, and each takes its MPI processes from the
    pool of CPU cores all decks share. Every test runs, and every core is given back."""
    from types import SimpleNamespace
    import fab_electrical
    import fab_run

    class Job:
        folder = Path("/nonexistent")

        def __init__(self, going):
            self.going, self.left, self.done = going, 3, False
            self.batch = {"cases": [{"name": "case-001", "status": "Completed"}]}

        def tick(self):
            self.going.add(self)
            self.left -= 1
            if self.left < 0:
                self.done = True
                self.going.discard(self)

    def most(workers, cores, limit, decks=1, wafers=2, limit_3d=None):
        """(tests at once, cores at once) of `decks` decks, each with `wafers` wafers of four tests (3D ones
        with limit_3d)."""
        with tempfile.TemporaryDirectory() as tmp:
            pool, going, runs = fab_run.Slots(lambda: limit), set(), []
            pool_3d = fab_run.Slots(lambda: limit_3d)
            for d in range(decks):
                deck = Path(tmp) / f"d{d}.in"
                deck.write_text(DECK)
                run = fab_run.FabRun(deck, DECK, {"nodes": [], "layout": None}, [], workers, pool, pool_3d)
                for w in range(wafers):
                    segment = SimpleNamespace(status="running", job=SimpleNamespace(done=True), step=None)
                    take, give = (run._take_test, pool.release) if limit_3d is None else run._slots_of_3d(segment)
                    assert limit_3d is None or pool_3d.acquire()          # as the segment did at its start
                    step = segment.step = fab_electrical.ElectricalStep(deck, DECK, None, {}, deck, "", Path(tmp),
                                                                        take, give)
                    step.cores = cores
                    for t in range(4):
                        step.queue.append(("transfer", f"t{t}", Job(going)))
                        step.tests[f"t{t}"] = {"status": "queued"}
                    run.segments.append(segment)
                runs.append(run)
            tests = used = 0
            for _ in range(400):
                for run in runs:
                    for s in run.segments:
                        if s.status == "running":
                            s.step.tick()
                            tests, used = max(tests, len(going)), max(used, pool.used)
                            assert len(going) * cores == pool.used
                            if s.step.done:
                                s.status = "ok"
                                if limit_3d:
                                    pool_3d.release()
            assert all(s.status == "ok" and {t["status"] for t in s.step.tests.values()} == {"Completed"}
                       for run in runs for s in run.segments), "a test never ran"
            assert pool.used == 0 and pool_3d.used == 0
            return tests, used

    assert most(workers=1, cores=1, limit=8) == (1, 1)              # one after another
    assert most(workers=3, cores=1, limit=8) == (3, 3)
    assert most(workers=8, cores=4, limit=8) == (2, 8)              # four cores each: two fill eight
    assert most(workers=2, cores=1, limit=8, decks=3) == (6, 6)     # workers is per deck,
    assert most(workers=2, cores=1, limit=3, decks=3) == (3, 3)     # the cores are for all
    assert most(workers=4, cores=8, limit=4, decks=2) == (1, 8)     # more than the pool: alone, not never
    assert most(workers=8, cores=1, limit=8, wafers=1, limit_3d=1) == (1, 1)     # a 3D wafer: one test at a
    assert most(workers=8, cores=1, limit=8, wafers=2, limit_3d=3) == (3, 3)     # time, or as many as you set
    assert most(workers=2, cores=1, limit=8, wafers=1, limit_3d=4) == (2, 2)


def test_electrical_tests_export_vtu_by_default():
    import electrical as el

    # ID-VDS: exports at (VGS=last, VDS=stop) for both odd and even numbers of gate levels
    for lvls, before_last in (("1.0, 2.0, 3.0", False), ("1.0, 2.0", True)):
        lines = el.measurement_cards(el.MEASUREMENTS[0], {
            "drain": "Drain", "gate": "Gate", "source": "Source", "prefix": "idvd",
            "levels": lvls, "stop": "3.0", "sweep_step": "0.1", "ramp_step": "0.2", "impact": "Off", "region": "Si",
        }).splitlines()
        exports = [i for i, l in enumerate(lines) if l == "EXPORT VTKFile=idvd_final.vtu"]
        last_solve = max(i for i, l in enumerate(lines) if l.startswith("SOLVE "))
        assert len(exports) == 1 and (exports[0] < last_solve) == before_last

    # ID-VGS: single sweep, even body biases, and DIBL high-VDS sweep
    for extra, at_end in (({}, True), ({"body": "Sub", "body_biases": "0, -1"}, False), ({"drain_bias_high": "1.8"}, True)):
        lines = el.measurement_cards(el.MEASUREMENTS[1], {
            "drain": "Drain", "gate": "Gate", "source": "Source", "prefix": "idvg",
            "start": "0", "stop": "1.8", "drain_bias": "0.05", "sweep_step": "0.05", "ramp_step": "0.05",
            "impact": "Off", "region": "Si", **extra,
        }).splitlines()
        exports = [i for i, l in enumerate(lines) if l == "EXPORT VTKFile=idvg_final.vtu"]
        assert len(exports) == 1 and (exports[0] == len(lines) - 1) == at_end

    # Gummel and IC-VCE family
    gum = el.measurement_cards(el.GUMMEL, {
        "emitter": "E", "base": "B", "collector": "C", "prefix": "gum",
        "start": "0", "stop": "1.0", "collector_bias": "2.0", "sweep_step": "0.05", "ramp_step": "0.2",
    }).splitlines()
    assert gum[-1] == "EXPORT VTKFile=gum_final.vtu"

    for lvls, before_last in (("1e-6, 2e-6, 3e-6", False), ("1e-6, 2e-6", True)):
        lines = el.measurement_cards(el.FAMILY, {
            "emitter": "E", "base": "B", "collector": "C", "prefix": "icvce",
            "levels": lvls, "stop": "5.0", "sweep_step": "0.2",
        }).splitlines()
        exports = [i for i, l in enumerate(lines) if l == "EXPORT VTKFile=icvce_final.vtu"]
        last_solve = max(i for i, l in enumerate(lines) if l.startswith("SOLVE "))
        assert len(exports) == 1 and (exports[0] < last_solve) == before_last


def test_generic_solve_form_and_card():
    import device_deck
    import genius_specs

    assert "custom" in genius_specs.KINDS_FOR["mos"]
    assert "custom" in genius_specs.KINDS_FOR["bipolar"]
    form = genius_specs.test_form("custom", "pmos", ["drain", "gate", "source"])
    by_name = {f["name"]: f for f in form["fields"]}
    assert by_name["stop"]["default"] == "-1.0"
    assert by_name["scan_electrode"]["default"] == "drain"

    # Equilibrium -> .vtu
    eq = genius_specs.test_card("custom", {"mode": "Equilibrium", "export_vtu": "Final state", "prefix": "eq"})
    assert eq == "test custom prefix=eq\nEXPORT VTKFile=eq.vtu"
    parsed = device_deck.parse("CONTACT Type=OhmicContact ID=drain\n" + eq)
    assert len(parsed.tests) == 1 and parsed.tests[0]["kind"] == device_deck.CUSTOM
    assert parsed.tests[0]["cards"] == ["EXPORT VTKFile=eq.vtu"]

    # DC sweep with fixed bias -> .dat + .vtu
    dc = genius_specs.test_card("custom", {
        "mode": "DC sweep", "scan_electrode": "drain", "start": "0", "stop": "1.8", "sweep_step": "0.1",
        "bias_electrode": "gate", "bias_voltage": "1.2", "ramp_step": "0.2",
        "export_vtu": "Final state", "export_dat": "Yes", "prefix": "on_state",
    })
    assert dc.splitlines() == [
        "test custom prefix=on_state",
        "SOLVE Type=DCSWEEP VScan=gate VStart=0 VStep=0.2 VStop=1.2 out.prefix=on_state_bias",
        "SOLVE Type=DCSWEEP VScan=drain VStart=0 VStep=0.1 VStop=1.8 out.prefix=on_state",
        "EXPORT VTKFile=on_state.vtu",
    ]
    parsed_dc = device_deck.parse("CONTACT Type=OhmicContact ID=drain\nCONTACT Type=GateContact ID=gate WorkFunction=4.17\n" + dc)
    assert len(parsed_dc.tests) == 1 and len(parsed_dc.tests[0]["cards"]) == 3

    # DC sweep with VTU every step, no .dat
    ev = genius_specs.test_card("custom", {
        "mode": "DC sweep", "scan_electrode": "anode", "start": "0", "stop": "-5", "sweep_step": "0.5",
        "export_vtu": "Every step", "export_dat": "No", "prefix": "rev",
    })
    assert ev.splitlines() == [
        "test custom prefix=rev",
        "HOOK Load=vtk",
        "SOLVE Type=DCSWEEP VScan=anode VStart=0 VStep=-0.5 VStop=-5",
    ]


def test_fab_html_report_partial_and_empty():
    import fab_results
    import fab_run
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        tmp_path = Path(td)
        deck = tmp_path / "process.in"
        text = (
            "#| # Partial Report Test\n"
            "#| @structure diode.vtu field=Material\n"
            "#| @structure final.str field=NetDoping\n"
            "mode two.dim\n"
            "line x loc=0 spac=0.1\n"
            "line x loc=1 spac=0.1\n"
            "line y loc=0 spac=0.1\n"
            "line y loc=1 spac=0.1\n"
            "initialize orient=100 boron conc=1e15\n"
            "# ---- Gate\n"
            "deposit oxide thick=0.02\n"
            "structure outfile=gate.str\n"
            "# ---- Anneal\n"
            "diffuse time=10 temp=900\n"
            "structure outfile=final.str\n"
        )
        deck.write_text(text, encoding="utf-8")
        t = fab_doe.build_tree(deck, text, fab_doe.Design())

        # 1. Zero completed cells: still builds a valid HTML report with placeholders
        r0 = fab_results.build_report(deck, text, t)
        assert r0["completed_nodes"] == 0 and r0["total_nodes"] >= 2
        assert Path(r0["path"]).is_file()
        assert "Partial Report Test" in r0["html"]

        # 2. Partial run: mark only the first cell as completed with a real structure file
        sample_vtu = ROOT / "Genius-TCAD-Open/examples/PN_Diode/2D/diode2d_iv7.vtu"
        sample_str = ROOT / "gate.str"
        if sample_vtu.is_file() and sample_str.is_file():
            first_node = min(t["nodes"], key=lambda n: n["row"])
            root = fab_run.fab_root(deck)
            seg = root / "seg-001"
            case = seg / "case-001"
            case.mkdir(parents=True, exist_ok=True)
            shutil.copy2(sample_vtu, case / "diode.vtu")
            node_data = {"key": first_node["key"], "status": "ok", "segment": str(seg), "case": "case-001"}
            fab_run.write_node(root, first_node["key"], node_data, checkpoint=sample_str)
            r1 = fab_results.build_report(deck, text, t)
            assert r1["completed_nodes"] == 1
            assert "data:image/png;base64," in r1["html"]   # diode.vtu rendered as figure
            assert "final.str" in r1["html"]                 # unrun final.str shown as placeholder


def test_gui_gap_fixes_device_and_wizards():
    import device_specs
    import process_cards
    import suprem_cards

    # 1. Device layouts metadata: type, gate_length_um, width_um
    name, entry = device_specs.device_entry({
        "name": "nmos_l04", "kind": "cut", "cell": "NMOS_L04",
        "x0": "0", "y0": "0", "x1": "8.55", "y1": "0",
        "type": "nmos", "gate_length_um": "0.4", "width_um": "2.5", "description": "UCB161",
    })
    assert name == "nmos_l04" and entry["type"] == "nmos"
    assert entry["gate_length_um"] == 0.4 and entry["width_um"] == 2.5

    # 2. Model card interface qualifier (/oxide) and extra parameters
    cat = suprem_cards.catalog(suprem_cards.key_file())
    cmd = process_cards.model_command(cat, "boron", {
        "material": "silicon", "interface": "/oxide", "seg.0": "875", "seg.e": "0.91",
    })
    assert cmd == "boron silicon /oxide seg.0=875 seg.e=0.91", cmd
    cmd2 = process_cards.model_command(cat, "phosphorus", {"material": "poly", "act.poly": "1.35e+19"})
    assert cmd2.startswith("phosphorus ") and "poly" in cmd2.split() and "act.poly=1.35e+19" in cmd2.split(), cmd2

    # 3. Regrid, Checkpoint, and MaskGrid wizards
    assert process_cards.regrid_command({"decades": "0.5", "hmin": "0.005"}) == "regrid decades=0.5 hmin=0.005"
    assert process_cards.checkpoint_command({"outfile": "gate_oxide"}) == "structure outfile=gate_oxide.str"
    assert process_cards.mask_grid_command("mask", {"name": "POLY", "gds": "4/0", "edge_spac": "0.02"}) == "mask name=POLY gds=4/0 edge.spac=0.02"
    assert process_cards.mask_grid_command("maskgrid", {"spac": "0.1"}) == "maskgrid spac=0.1"
    assert process_cards.mask_grid_command("line_y", {"loc": "0.3", "spac": "0.03"}) == "line y loc=0.3 spac=0.03"

    # the 3D cards: what the forms write, process3d reads
    film = process_cards.film_3d_command
    assert film("epitaxy", {"material": "sige", "thick": "0.01", "fraction": "0.75", "dopant": "boron", "conc": "2e20", "r111": "0.5"}) \
        == "epitaxy sige thick=0.01 ge=0.75 boron=2e20 r111=0.5"
    assert film("epitaxy", {"thick": "2", "time": "20", "temp": "1050"}) == "epitaxy silicon thick=2 time=20 temp=1050"
    assert film("stress", {}) == "stress channel=110"
    assert film("undercut", {"material": "sige", "thick": "0.005"}) == "etch sige isotropic thick=0.005 undercut"
    assert film("stress", {"relax": "0.3"}) == "stress channel=110 relax=0.3"
    assert film("stress", {"channel": "100", "material": "nitride", "value": "-1.5"}) == "stress channel=100 nitride=-1.5e+09"
    for mode, bad in (("epitaxy", {}), ("epitaxy", {"material": "sige", "thick": "0.01"}), ("epitaxy", {"thick": "1", "fraction": "0.2"}),
                      ("epitaxy", {"thick": "1", "dopant": "boron"}), ("stress", {"material": "nitride"}), ("stress", {"relax": "2"}), ("undercut", {"thick": "0"})):
        try:
            film(mode, bad)
        except ValueError:
            continue
        raise AssertionError(f"{mode} {bad} was accepted")

    # 4. Generic device (e.g. IGBT: W without L) and starter Genius file
    import genius_specs
    gname, gentry = device_specs.device_entry({
        "name": "igbt1", "kind": "cut", "cell": "IGBT",
        "x0": "0", "y0": "0", "x1": "10", "y1": "0",
        "type": "generic", "gate_length_um": "", "width_um": "100",
    })
    assert gname == "igbt1" and gentry["type"] == "generic" and gentry["width_um"] == 100.0
    assert "gate_length_um" not in gentry
    starter_txt = genius_specs.starter("igbt1", "generic", ["emitter", "gate"])
    assert "CONTACT Type=GateContact  ID=gate" in starter_txt
    assert "CONTACT Type=OhmicContact ID=emitter" in starter_txt
    assert "CONTACT Type=OhmicContact ID=backside Label=backside" in starter_txt
    assert "test custom prefix=solve" in starter_txt and "EXPORT VTKFile=solve.vtu" in starter_txt

    # 5. Mask layer table rewrite (replaces existing mask cards in place)
    src = "option quiet\nmask name=OLD gds=1/0\nmaskgrid spac=0.1\n"
    rewritten, lmap = device_specs.rewrite_mask_layers(src, [
        {"name": "ACTIVE", "gds": "3/0", "edge_spac": "0.05"},
        {"name": "POLY", "gds": "4/0", "edge_spac": "0.02"},
    ])
    assert lmap == {"ACTIVE": "3/0", "POLY": "4/0"}
    assert rewritten == "option quiet\nmask name=ACTIVE gds=3/0 edge.spac=0.05\nmask name=POLY gds=4/0 edge.spac=0.02\nmaskgrid spac=0.1\n"


def test_mask_layer_edits_keep_the_rest_of_the_deck():
    """The mask layer editor changes what a row changes: other options, comments and places stay."""
    import device_specs
    from runner import maskdeck
    sys.path.insert(0, str(ROOT / "suprem_viewer" / "webapp"))
    import fabapi
    decks = [p for p in sorted((ROOT / "decks").glob("*/process.in")) if maskdeck.parse_layers(p.read_text())]
    assert len(decks) >= 5
    for deck in decks:
        with tempfile.TemporaryDirectory() as tmp:          # through the rows the page gets and sends back
            copy = Path(tmp) / "process.in"
            shutil.copy2(deck, copy)
            rows = [{**row, "was": row["name"]} for row in fabapi.FabAPI()._devices(copy)["mask_rows"]]
        assert device_specs.rewrite_mask_layers(deck.read_text(), rows)[0] == deck.read_text(), deck
    text = ("# head\nmask name=Active gds=3/0 edge.spac=0.050 halo=0.35 halo.spac=0.02   # field\nline x loc=0\n"
            "mask name=POLY film=0.01 gds=4/0 edge.spac=0.02\nmask name=NW gds=1/0\nmaskgrid spac=0.1\n")
    rows = [{"was": "ACTIVE", "name": "AA", "gds": "3/0", "edge_spac": "0.05"},
            {"was": "POLY", "name": "POLY", "gds": "5/1", "edge_spac": "0.01"}, {"name": "NEW", "gds": "8/0", "edge_spac": ""}]
    new, layers = device_specs.rewrite_mask_layers(text, rows)
    assert new == ("# head\nmask name=AA gds=3/0 edge.spac=0.050 halo=0.35 halo.spac=0.02   # field\nline x loc=0\n"
                   "mask name=POLY film=0.01 gds=5/1 edge.spac=0.01\nmask name=NEW gds=8/0\nmaskgrid spac=0.1\n"), new
    assert layers == {"AA": "3/0", "POLY": "5/1", "NEW": "8/0"}
    try:
        device_specs.rewrite_mask_layers(text, [{"name": "POLY", "gds": "4/0", "edge_spac": ""}])
        raise AssertionError("edge.spac was removed under film=")
    except ValueError as error:
        assert "needs edge.spac" in str(error)


def test_layer_save_needs_the_deck_the_page_read():
    from fabapi import FabAPI, _digest
    with tempfile.TemporaryDirectory() as tmp:
        deck = Path(tmp) / "process.in"
        deck.write_text("mask name=A gds=1/0\n")
        api, rows = FabAPI(), [{"was": "A", "name": "A", "gds": "2/0", "edge_spac": ""}]
        for base in (None, _digest("something else")):
            try:
                api.h_fab_layers_save({}, {"path": str(deck), "layers": rows, "deck_base": base})
                raise AssertionError("saved over a deck the page did not read")
            except ValueError as error:
                assert "changed on disk" in str(error)
        out = api.h_fab_layers_save({}, {"path": str(deck), "layers": rows, "deck_base": api._devices(deck)["deck_base"]})
        assert deck.read_text() == out["text"] == "mask name=A gds=2/0\n"
        deck.write_bytes("# 5 µm\nimplant dose=1e13\n".encode("latin-1"))      # not UTF-8: refuse, do not lose the µ
        before = deck.read_bytes()
        try:
            api.h_fab_save({}, {"path": str(deck), "text": "quit\n", "base": _digest(fabapi_text(deck))})
            raise AssertionError("a deck that is not UTF-8 was overwritten")
        except ValueError as error:
            assert "UTF-8" in str(error)
        assert deck.read_bytes() == before


def fabapi_text(deck):
    return deck.read_text(encoding="utf-8", errors="replace")


def test_settings_dialog():
    """The page edits the SUPREM-IV options and run limits; settings it does not show stay, bad values are refused."""
    import run_guard
    import tcad_paths
    from fabapi import FabAPI
    kept = tcad_paths.CONFIG_DIR, tcad_paths.SETTINGS_FILE
    with tempfile.TemporaryDirectory() as tmp:
        tcad_paths.CONFIG_DIR, tcad_paths.SETTINGS_FILE = Path(tmp), Path(tmp) / "settings.json"
        try:
            tcad_paths.save_settings({"fab_slots": 3, "suprem_options": {"SUPREM4_MAX_POINTS": "9000"}})
            api = FabAPI()
            shown = api.h_fab_settings({}, {})
            assert [o["value"] for o in shown["options"]] == ["9000"] + [""] * (len(tcad_paths.SUPREM_OPTIONS) - 1) and len(shown["limits"]) == len(run_guard.DEFAULTS)
            api.h_fab_settings_save({}, {"options": {"SUPREM4_MAX_POINTS": "", "SUPREM4_POINT_BUDGET": "2.5"},
                                         "limits": {"stall_s": "600", "window": ""}})
            assert tcad_paths.load_settings() == {"fab_slots": 3, "suprem_options": {"SUPREM4_POINT_BUDGET": "2.5"},
                                                  "run_limits": {"stall_s": "600"}}
            assert tcad_paths.suprem_environment() == {"SUPREM4_POINT_BUDGET": "2.5"}
            assert run_guard.limits(tcad_paths.load_settings()["run_limits"])["stall_s"] == 600
            before = tcad_paths.SETTINGS_FILE.read_text()
            for body in ({"options": {"PATH": "1"}}, {"options": {"SUPREM4_POINT_BUDGET": "a lot"}}, {"limits": {"window": "2.5"}},
                         {"limits": {"stall_s": "-1"}}, {"limits": {"case_hours": "inf"}}):
                try:
                    api.h_fab_settings_save({}, body)
                    raise AssertionError(f"accepted {body}")
                except ValueError:
                    pass
            assert tcad_paths.SETTINGS_FILE.read_text() == before
            api.h_fab_settings_save({}, {})
            assert tcad_paths.load_settings() == {"fab_slots": 3}
        finally:
            tcad_paths.CONFIG_DIR, tcad_paths.SETTINGS_FILE = kept


def test_currents_per_width():
    """The node panel and the results table give currents per µm of the drawn width, or none when it is not known."""
    import fab_results
    with tempfile.TemporaryDirectory() as tmp:
        layout = Path(tmp) / "devices.json"
        layout.write_text(json.dumps({"devices": {
            "fin": {"window": [[0, 0], [1, 1]], "width_um": 0.1, "mesh3d": {"half_z": True}}, "bare": {"window": [[0, 0], [1, 1]]}}}))
        assert fab_results.current_scale(layout, {"dim": 2}) == (1.0, "")
        assert fab_results.current_scale(layout, {"dim": 2.5, "width_um": 2.0})[0] == 0.5
        scale, note = fab_results.current_scale(layout, {"dim": 3, "device": "fin"})
        assert abs(scale - 20.0) < 1e-12 and "half_z" in note
        assert fab_results.current_scale(layout, {"dim": 3, "device": "bare"})[0] is None
    result = {"VT_V": 0.4, "Ion_A": 5e-5, "gm_max_S": 1e-4}
    assert [(m, round(v, 9)) for m, _, _, v in fab_results.metrics(result, 20.0)] == [
        ("VT_V", 0.4), ("Ion_A", 1000.0), ("gm_max_S", 2000.0)]
    assert [m for m, *_ in fab_results.metrics(result, None)] == ["VT_V"]
    lost = {"status": "current_lost_after_breakdown", "breakdown_near_V": 13.4, "criterion_A": 1e-6}
    assert "near 13.4 V" in fab_results.failure("BVDSS", lost) and not fab_results.failure("BVDSS", {"BVDSS_V": 1.0, "status": "x"})


def test_page_keeps_factors_of_an_unreadable_deck():
    """The page never deletes a design's factors by itself; while the deck cannot be read it does not call them unused."""
    node = shutil.which("node")
    if node is None:
        return "SKIP: node is not installed"
    source = (ROOT / "suprem_viewer/webapp/static/js/fab/main.js").read_text(encoding="utf-8")
    start = source.index("function staleFactors")
    function = source[start:source.index("\n}\n", start) + 3]
    assert "delete design.factors" not in source
    code = function + """
const design = { factors: { dose: ["1e13"], temp: ["900"] } };
console.log(JSON.stringify([staleFactors({ factors: { dose: "1e13" }, problems: [] }, design),
  staleFactors({ factors: {}, problems: ["Factor dose has two defaults"] }, design), design]));"""
    out = json.loads(subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout)
    assert out == [["temp"], [], {"factors": {"dose": ["1e13"], "temp": ["900"]}}], out


def test_inputs_in_the_key():
    """Every file a deck reads counts: continued cards, files of a sourced file, absolute paths."""
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "deck"
        folder.mkdir()
        deck, outside = folder / "process.in", Path(tmp) / "outside.dat"
        for name, text in (("a.in", "deposit nitride file=b.dat\nsource c.in\n"), ("c.in", "source a.in\nquit\n"),
                           ("b.dat", "1"), ("e.pol", "1")):
            (folder / name).write_text(text)
        outside.write_text("1")
        text = f"source a.in  # more\netch silicon \\\n  file=e.pol\ndeposit oxide file={outside}\n"
        deck.write_text(text)
        assert [p.name for p in fab_flow.runner.local_suprem_inputs(deck, text)] == ["a.in", "b.dat", "c.in", "e.pol"]
        keys = {fab_flow.root_key(deck, text, engine="x", environment={})}
        for path in (folder / "b.dat", folder / "c.in", folder / "e.pol", outside):
            path.write_text(path.read_text() + "# changed\n")
            keys.add(fab_flow.root_key(deck, text, engine="x", environment={}))
        assert len(keys) == 5


def test_cleaning_up_runs_and_projects():
    """Stale results are the ones no deck of the project would use any more: a wafer that is only switched
    off keeps its results, and nothing is deleted when the deck cannot be read. A project is deleted by its
    name only, whole, and nothing outside it."""
    import fab_cleanup
    import fab_run
    import fabapi
    import tcad_paths

    def refused(route, body, *words):
        try:
            route({}, body)
        except (ValueError, OSError) as error:
            assert all(w in str(error) for w in words), error
            return
        raise AssertionError(f"not refused: {body}")

    saved = {name: os.environ.get(name) for name in ("TCAD_PROJECTS", "TCAD_SUPREM4", "TCAD_RUNS")}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp).resolve()
        projects, engine, outside = tmp / "projects", tmp / "suprem4", tmp / "outside"
        engine.write_text("engine")
        (outside / "keep").mkdir(parents=True)
        (outside / "keep" / "data.csv").write_text("1,2")
        os.environ.update(TCAD_PROJECTS=str(projects), TCAD_SUPREM4=str(engine))
        os.environ.pop("TCAD_RUNS", None)
        try:
            api = fabapi.FabAPI()
            project = projects / "one"
            project.mkdir(parents=True)
            deck = project / "process.in"
            deck.write_text(DECK)
            root = fab_run.fab_root(deck)

            def simulate(design, text=DECK):
                """Records of finished nodes, as a run leaves them: one run folder per wafer."""
                deck.write_text(text)
                made = fab_doe.build_tree(deck, text, design)
                assert not made["problems"], made["problems"]
                for wafer in made["wafers"]:
                    folder = root / "segments" / ("run-" + wafer["keys"][-1])
                    (folder / "case-001").mkdir(parents=True, exist_ok=True)
                    (folder / "case-001" / "run.log").write_text("log " * 100)
                    for node in made["nodes"]:
                        if wafer["number"] in node["wafers"] and not fab_run.node_dir(root, node["key"]).exists():
                            structure = folder / "case-001" / f"row{node['row']}.str"
                            structure.write_text("structure " * 200)
                            fab_run.write_node(root, node["key"], {
                                "status": "ok", "row": node["row"], "cell": node["cell"], "choice": wafer["choice"],
                                "deck": str(deck), "segment": str(folder), "case": "case-001"}, structure)
                return {n["key"] for n in made["nodes"]}

            def kept():
                return {json.loads(p.read_text())["key"] for p in (root / "nodes").glob("*/node.json")}

            use = lambda: api.h_fab_project_usage({}, {"project": "one"})     # noqa: E731
            clean = lambda: api.h_fab_runs_clean({}, {"project": "one"})      # noqa: E731
            assert use()["stale"] == 0 and clean() == {"stale": 0, "bytes": 0}         # never run

            # two doses run, then the design keeps one: the other wafer's results still fit the deck
            first = simulate(fab_doe.Design(factors={"dose": ["1e13", "2e13"]}))
            fab_doe.save_design(deck, fab_doe.Design(factors={"dose": ["1e13"]}))
            assert use()["stale"] == 0 and use()["nodes"] == len(first)
            assert clean()["stale"] == 0 and kept() == first

            # an edited step: it and the steps below are stale, the ones above are not, nor their run folders
            edited = DECK.replace("temp=950", "temp=975")
            now = simulate(fab_doe.Design(factors={"dose": ["1e13", "2e13"]}), edited)
            assert kept() == first | now and 0 < len(first - now) < len(first)
            before = use()
            assert before["stale"] == len(first - now) and before["bytes"] > before["stale_bytes"] > 0
            deck.write_text(edited.replace("{{dose=1e13}}", "{{dose=1e13}} {{dose=3e13}}"))     # unreadable: hands off
            assert use()["stale"] is None and "cannot be told" in use()["why"]
            refused(api.h_fab_runs_clean, {"project": "one"}, "cannot be told")
            engine.rename(tmp / "gone")
            deck.write_text(edited)
            refused(api.h_fab_runs_clean, {"project": "one"}, "SUPREM-IV was not found")
            (tmp / "gone").rename(engine)
            assert kept() == first | now

            orphan = root / "segments" / "run-stopped"           # a run that finished no node
            orphan.mkdir()
            (orphan / "run.log").write_text("x" * 5000)
            size = fab_cleanup.disk_use([root])
            api._runner().starting.add(str(deck))                # wafers run: nothing is touched
            refused(api.h_fab_runs_clean, {"project": "one"}, "Stop them first")
            api._runner().starting.clear()
            assert kept() == first | now and orphan.is_dir() and fab_cleanup.disk_use([root]) == size
            done = clean()
            assert done["stale"] == len(first - now) and kept() == now and not orphan.exists()
            assert size - fab_cleanup.disk_use([root]) == done["bytes"]       # what it said it would free
            assert all(Path(json.loads(p.read_text())["segment"]).is_dir() for p in (root / "nodes").glob("*/node.json"))
            assert use()["stale"] == 0 and not list(root.glob(fab_cleanup.HIDDEN + "*"))

            deck.rename(project / "renamed.in")                  # the results' deck is gone
            assert use()["stale"] == len(now)
            (project / "renamed.in").rename(deck)

            # deleting projects
            other = projects / "two"
            shutil.copytree(project, other)
            (project / "link").symlink_to(outside / "keep")      # its target is not the project's
            (projects / "linked").symlink_to(outside)
            (outside / "process.in").write_text(DECK)
            (projects / "notes").mkdir()                         # no deck: not a project
            for name in ("", ".", "..", "../outside", str(project), "missing", "notes", "linked", None):
                refused(api.h_fab_project_delete, {"project": name, "confirm": name})
            refused(api.h_fab_project_delete, {"project": "one"}, "Type the name")
            refused(api.h_fab_project_delete, {"project": "one", "confirm": "two"}, "Type the name")
            runner = api._runner()
            runner.starting.add(str(deck))
            refused(api.h_fab_project_delete, {"project": "one", "confirm": "one"}, "Stop them first")
            runner.starting.clear()
            assert deck.is_file()
            assert api.h_fab_project_delete({}, {"project": "one", "confirm": "one"})["bytes"] > 0
            assert not project.exists() and (outside / "keep" / "data.csv").is_file()
            assert sorted(p.name for p in projects.iterdir()) == ["linked", "notes", "two"]
            assert (other / "process.in").is_file() and tcad_paths.projects_dir() == projects

            os.environ["TCAD_RUNS"] = str(tmp / "shared")        # one run folder for all projects
            refused(api.h_fab_runs_clean, {"project": "two"}, "share one folder")
        finally:
            for name, value in saved.items():
                os.environ.pop(name, None) if value is None else os.environ.__setitem__(name, value)


def test_report_draws_drain_currents_as_magnitudes():
    """A PMOS curve and its measured points are on the same side of zero, whatever sign either source uses,
    on linear and log scales; abs=none keeps the signs."""
    try:
        import matplotlib  # noqa: F401
    except ImportError:
        return "SKIP: matplotlib is not installed"
    from electrical import MEASUREMENTS, collect_measurements, measurement_cards
    from project_report import ProjectReportRenderer
    from test_transfer_metrics import write_curve

    class Drawn(ProjectReportRenderer):
        def figure(self, figure, title):
            self.axes = figure.axes[0]
            return title

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        points = [[-2.0, 1.1e-5], [-1.0, 3e-6], [0.0, 1e-13]]            # |ID| against a negative VG, as UCB plots it
        item = {"kind": "curve", "provenance": "measured", "source": {}}
        (tmp / "ref.json").write_text(json.dumps({"items": [
            {**item, "id": "positive", "label": "positive", "series": points},
            {**item, "id": "negative", "label": "negative", "series": [[x, -y] for x, y in points]}]}))
        cases = {}
        for name, sign in (("nmos", 1), ("pmos", -1)):
            folder = tmp / name
            folder.mkdir()
            values = {"drain": "drain", "gate": "gate", "source": "source", "prefix": "tr", "drain_bias": f"{sign * 0.05}",
                      "start": "0", "stop": f"{sign * 2}", "criterion": "1e-7", "sweep_step": "0.01", "ramp_step": "0.1"}
            write_curve(folder / "tr.dat", sign, 0.05, 0, 0.6)
            (folder / "device.inp").write_text(measurement_cards(MEASUREMENTS[1], values) + "\n")
            collect_measurements(folder, folder / "device.inp", "Completed")
            cases[name] = (folder, {})
        report = Drawn(cases, tmp)

        def drawn(**opts):
            report.curve(["tr"], {"ref": "ref.json#positive,negative", **opts})
            return ([[min(line.get_ydata()), max(line.get_ydata())] for line in report.axes.get_lines()],
                    report.axes.get_xlabel(), report.axes.get_ylabel())

        for device, sign in (("nmos", 1), ("pmos", -1)):
            for scale in ("linear", "log"):
                ranges, x_label, y_label = drawn(device=device, scale=scale)
                assert len(ranges) == 3 and all(low >= 0 and high > 1e-6 for low, high in ranges), (device, scale, ranges)
                assert y_label == "|I(drain)| [A]" and x_label == "Vapp(gate) [V]", (x_label, y_label)
        ranges, _, y_label = drawn(device="pmos", scale="linear", abs="none")
        assert ranges[0][0] < -1e-6 and ranges[1][1] > 1e-6 and y_label == "I(drain) [A]"
        assert drawn(device="pmos", scale="linear", abs="xy")[1:] == ("|Vapp(gate)| [V]", "|I(drain)| [A]")

        # the shipped decks leave it to this rule: no transistor plot keeps the signs
        for deck in sorted((ROOT / "decks").glob("*/process.in")):
            for line in deck.read_text(encoding="utf-8").splitlines():
                assert not re.match(r"#\|\s*@curve (transfer|output)\b.*\babs=(none|x)\b", line), f"{deck.parent.name}: {line}"


def main():
    tests = [(name, fn) for name, fn in globals().items() if name.startswith("test_") and callable(fn)]
    for name, fn in tests:
        skipped = fn()
        print(f"{skipped.replace('SKIP', 'SKIP ' + name, 1)}" if isinstance(skipped, str) else f"PASS {name}")
    print(f"PASS fab: {len(tests)} tests")


if __name__ == "__main__":
    main()
