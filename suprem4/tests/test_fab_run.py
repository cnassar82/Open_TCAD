#!/usr/bin/env python3
"""Wafer fab runs against the real SUPREM4 binary (workbench/fab_run.py).

Wafers that share the steps above a split are simulated once; each branch restarts from the saved
structure of the node above it and must end exactly where a straight run of its deck ends. Finished
nodes are cached by key; an edited cell runs again with everything below it; a failure or a stop
leaves the nodes above it intact.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()   # before tcad_paths: settings in a scratch folder
os.environ.pop("TCAD_RUNS", None)
sys.path[:0] = [str(ROOT / "workbench"), str(ROOT / "suprem_viewer" / "webapp"), str(Path(__file__).parent)]
import fab_doe  # noqa: E402
import fab_flow  # noqa: E402
import fab_run  # noqa: E402
import runner  # noqa: E402
from test_deck_points import same_structure  # noqa: E402
from test_fab import DECK  # noqa: E402

DOSES = fab_doe.Design(factors={"dose": ["1e13", "2e13"]}, workers=2)


def wait(run, limit=600):
    deadline = time.monotonic() + limit
    while run.active:
        assert time.monotonic() < deadline, "the wafer fab run timed out"
        time.sleep(0.1)
    return run.summary()


def project(tmp: Path, name: str, text: str) -> Path:
    folder = tmp / name
    folder.mkdir()
    deck = folder / "process.in"
    deck.write_text(text)
    return deck


def statuses(deck, design):
    tree = fab_doe.build_tree(deck, deck.read_text(), design)
    fab_run.annotate(tree, deck, None)
    return [(n["row"], n["label"], n["status"]) for n in tree["nodes"]], tree


def straight(tmp: Path, text: str, values: dict, name: str) -> Path:
    folder, batch = runner.prepare_batch(tmp / "process.in", text, "SUPREM4", [values], [], destination=tmp / name)
    job = runner.Job(folder, batch)
    while not job.done:
        job.tick()
        time.sleep(0.05)
    assert batch["cases"][0]["status"] == "Completed", (folder / "case-001" / "run.log").read_text()[-2000:]
    return folder / "case-001"


def check_shared_and_exact(tmp: Path):
    for label, text, factor, levels, split in [
        ("implant", DECK, "dose", ["1e13", "2e13"], 2),
        ("oxidation", DECK.replace("diffuse time=10 temp=1000 dryo2", "diffuse time={{ox=10}} temp=1000 dryo2"),
         "ox", ["10", "20"], 1),
    ]:
        deck = project(tmp, f"exact_{label}", text)
        design = fab_doe.Design(factors={factor: levels}, workers=2)
        run, tree = fab_run.FabRunner().start(deck, design, "all")
        summary = wait(run)
        assert summary["message"] == "Finished.", summary
        rows = list(range(4))
        assert [s.rows for s in run.segments] == [rows[:split], rows[split:], rows[split:]], [s.rows for s in run.segments]
        branch = (run.segments[1].folder / "case-001" / "process.in").read_text()
        assert f"structure infile={fab_run.PARENT_FILE}" in branch and "initialize" not in branch
        assert "option quiet" in branch                                   # setup cards replayed
        flow = fab_flow.parse(text)
        for wafer in tree["wafers"]:
            last = next(n for n in tree["nodes"] if n["row"] == 3 and wafer["number"] in n["wafers"])
            cached = Path(fab_run.node_info(deck, last["key"])["checkpoint"])
            assert cached.name == "anneal.str"
            reference = straight(tmp / f"exact_{label}", text, {**flow.factors, **wafer["choice"]},
                                 f"straight{wafer['number']}")
            error = same_structure(reference / "anneal.str", cached)
            print(f"  split before {label}, wafer {wafer['number']}: worst relative difference vs straight run {error:.3g}")
            assert error < 1e-6, error


SETUP_SPLIT = """#%% cell id=setup title="Setup"
option quiet
line x loc=0 spac=0.1 tag=left
line x loc=1 spac=0.1 tag=right
line y loc=0 spac=0.01 tag=top
line y loc=2 spac=0.2 tag=bottom
region silicon xlo=left xhi=right ylo=top yhi=bottom
#%% cell id=models title="Models"
boron silicon Dix.0={{dix=0.28}} Dix.E=3.46
#%% cell id=wafer title="Wafer and anneal"
initialize boron conc=1e15
implant boron dose=1e13 energy=30
diffuse time=30 temp=1000
structure outfile=anneal.str
quit
"""


def check_split_before_the_wafer(tmp: Path):
    """A split above the initialize card (model sets compared, say): there is no wafer to load yet, so
    the branches run the setup cards again. They used to load an empty structure, which stops SUPREM-IV."""
    deck = project(tmp, "setup_split", SETUP_SPLIT)
    run, tree = fab_run.FabRunner().start(deck, fab_doe.Design(factors={"dix": ["0.28", "2.8"]}, workers=2), "all")
    summary = wait(run)
    assert summary["message"] == "Finished.", summary
    assert [s.rows for s in run.segments] == [[0], [1, 2], [1, 2]], [s.rows for s in run.segments]
    ends = []
    for wafer in tree["wafers"]:
        last = next(n for n in tree["nodes"] if n["row"] == 2 and wafer["number"] in n["wafers"])
        ends.append(Path(fab_run.node_info(deck, last["key"])["checkpoint"]))
        reference = straight(tmp / "setup_split", SETUP_SPLIT, wafer["choice"], f"straight{wafer['number']}")
        assert same_structure(reference / "anneal.str", ends[-1]) < 1e-6
    try:
        differ = same_structure(*ends) > 1e-3
    except AssertionError:
        differ = True
    assert differ, "the model card of the split had no effect"
    for segment in run.segments[1:]:
        text = (segment.folder / "case-001" / "process.in").read_text()
        assert "infile" not in text and text.count("region silicon") == 1 and text.count("option quiet") == 1


def check_cache_and_edits(tmp: Path):
    deck = project(tmp, "cache", DECK)
    runs = fab_run.FabRunner()
    run, _ = runs.start(deck, DOSES, "all")
    assert wait(run)["message"] == "Finished."
    again, _ = runs.start(deck, DOSES, "all")
    assert not again.segments and not again.active and "already" in again.message
    # an edited last cell runs again for both wafers, from the cached nodes above it
    deck.write_text(DECK.replace("temp=950", "temp=900"))
    nodes, tree = statuses(deck, DOSES)
    assert [s for r, _, s in nodes if r < 3] == ["ok"] * 4 and [s for r, _, s in nodes if r == 3] == ["pending"] * 2
    # the edited nodes ran before under other keys: flagged, with the key of the result they had
    assert [bool(n.get("changed")) for n in tree["nodes"]] == [n["row"] == 3 for n in tree["nodes"]]
    assert tree["changed"] == 2
    assert all(fab_run.node_info(deck, n["previous"])["checkpoint"] for n in tree["nodes"] if n.get("changed"))
    # a new split is new, not changed
    more = fab_doe.Design(factors={"dose": ["1e13", "2e13", "3e13"]}, workers=2)
    _, wider = statuses(deck, more)
    third = next(w["number"] for w in wider["wafers"] if w["choice"]["dose"] == "3e13")
    alone = [n for n in wider["nodes"] if n["wafers"] == [third]]
    assert alone and not any(n.get("changed") for n in alone)
    assert sum(1 for n in wider["nodes"] if n.get("changed")) == 2           # the two edited ones still are
    edited, _ = runs.start(deck, DOSES, "all")
    assert [s.rows for s in edited.segments] == [[3], [3]]
    assert wait(edited)["message"] == "Finished."
    nodes, tree = statuses(deck, DOSES)
    assert all(s == "ok" for _, _, s in nodes) and tree["changed"] == 0
    # Run from here runs the cells from that row down again, even though they are cached
    forced, _ = runs.start(deck, DOSES, "from", row=2)
    assert [s.rows for s in forced.segments] == [[2, 3], [2, 3]]
    assert wait(forced)["message"] == "Finished."


def check_modes(tmp: Path):
    deck = project(tmp, "modes", DECK)
    runs = fab_run.FabRunner()
    run, _ = runs.start(deck, DOSES, "to", row=1)
    assert [s.rows for s in run.segments] == [[0, 1]]
    wait(run)
    nodes, tree = statuses(deck, DOSES)
    assert [s for r, _, s in nodes] == ["ok", "ok", "pending", "pending", "pending", "pending"]
    one = next(n for n in tree["nodes"] if n["row"] == 2 and n["wafers"] == [2])
    run, _ = runs.start(deck, DOSES, "node", key=one["key"])
    assert [s.rows for s in run.segments] == [[2]] and run.segments[0].keys == [one["key"]]
    wait(run)
    run, _ = runs.start(deck, DOSES, "cell", row=3)      # wafer 1 needs its row 2 too
    assert sorted(s.rows for s in run.segments) == [[2, 3], [3]], [s.rows for s in run.segments]
    wait(run)
    assert all(s == "ok" for _, _, s in statuses(deck, DOSES)[0])


def check_failure(tmp: Path):
    deck = project(tmp, "failure", DECK.replace("select z=boron", "print.1d boron"))   # rejected by SUPREM4
    run, tree = fab_run.FabRunner().start(deck, DOSES, "all")
    summary = wait(run)
    assert len(summary["errors"]) == 2 and "failed" in summary["message"], summary
    nodes, _ = statuses(deck, DOSES)
    assert [s for r, _, s in nodes] == ["ok", "ok", "ok", "ok", "error", "error"], nodes
    bad = next(n for n in tree["nodes"] if n["row"] == 3)
    info = fab_run.node_info(deck, bad["key"])
    assert info["status"] == "error" and "print.1d" in info["log_tail"] and info["checkpoint"] is None
    good = next(n for n in tree["nodes"] if n["row"] == 2)
    assert fab_run.node_info(deck, good["key"])["checkpoint"].endswith("/implant.str")


def check_stop(tmp: Path):
    # Use repeated wet-oxidation steps so row 3 cannot finish during the poll/stop window on fast CI CPUs.
    slow_steps = "\n".join(["diffuse time=30 temp=1000 weto2"] * 25)
    slow = DECK.replace("diffuse time=10 temp=950", slow_steps)
    deck = project(tmp, "stop", slow)
    run, _ = fab_run.FabRunner().start(deck, DOSES, "all")
    deadline = time.monotonic() + 60
    while not any(s.status == "running" and s.rows[0] == 2 for s in run.segments):
        assert time.monotonic() < deadline and run.active, run.summary()
        time.sleep(0.02)
    run.stop()
    summary = wait(run, 30)
    assert summary["message"] == "Stopped." and not summary["errors"], summary
    nodes, _ = statuses(deck, DOSES)
    assert [s for r, _, s in nodes if r < 2] == ["ok", "ok"]
    assert all(s == "pending" for r, _, s in nodes if r == 3), nodes
    for segment in run.segments:
        if segment.job is not None:
            assert segment.job.process is None                       # the simulator is gone


def check_changed_deck_is_refused(tmp: Path):
    deck = project(tmp, "changed", DECK)
    run, _ = fab_run.FabRunner().start(deck, DOSES, "to", row=1)
    wait(run)
    # the deck changes between drawing the tree and running it: the planned keys no longer match
    # what the segments render, so the runner refuses them and records why
    tree = fab_doe.build_tree(deck, DECK, DOSES)
    segments = fab_run.plan(tree, fab_run.fab_root(deck), {n["key"] for n in tree["nodes"]}, set())
    assert [s.rows for s in segments] == [[2, 3], [2, 3]]
    run = fab_run.FabRun(deck, DECK.replace("energy=30", "energy=31"), tree, segments, 2)
    run.start()
    summary = wait(run)
    assert summary["errors"] and all("changed since the wafer flow was drawn" in e["error"] for e in summary["errors"]), summary


def check_changed_inputs_are_refused(tmp: Path):
    """An input file the deck reads, or a SUPREM-IV option in Settings, changes after Run: the
    segments refuse to start (never caching results under keys made from the old inputs)."""
    import tcad_paths
    text = DECK.replace("diffuse", "source extra.inc\ndiffuse", 1)
    assert text != DECK
    for change in ("input", "settings"):
        deck = project(tmp, f"inputs_{change}", text)
        extra = deck.parent / "extra.inc"
        extra.write_text("# nothing\n")
        tree = fab_doe.build_tree(deck, text, DOSES)
        segments = fab_run.plan(tree, fab_run.fab_root(deck), {n["key"] for n in tree["nodes"]}, set())
        run = fab_run.FabRun(deck, text, tree, segments, 2)        # keys made now, before the change
        saved = tcad_paths.load_settings()
        if change == "input":
            extra.write_text("# changed\n")
        else:
            tcad_paths.save_settings({**saved, "suprem_options": {"SUPREM4_MAX_POINTS": "12345"}})
        try:
            run.start()
            summary = wait(run)
        finally:
            tcad_paths.save_settings(saved)
        assert summary["errors"] and all("changed since this run started" in e["error"] for e in summary["errors"]), summary
        root = fab_run.fab_root(deck)
        assert not any(fab_run.cached_status(root, n["key"]) == "ok" for n in tree["nodes"]), change   # nothing reusable
        assert not any((fab_run.fab_root(deck) / "segments").glob("*")), change           # no folders left


def check_shared_slots(tmp: Path):
    """Two decks run at once share one pool of SUPREM-IV runs: with one slot, never more than one
    segment of either deck runs at a time, and both still finish."""
    runner = fab_run.FabRunner(fab_run.Slots(lambda: 1))
    decks = [project(tmp, f"slots{i}", DECK.replace("energy=30", f"energy={30 + i}")) for i in (1, 2)]
    runs = [runner.start(deck, DOSES, "all")[0] for deck in decks]      # 2 workers each
    most = 0
    deadline = time.monotonic() + 600
    while any(run.active for run in runs):
        assert time.monotonic() < deadline, "the shared-slot runs timed out"
        most = max(most, sum(s.status == "running" for run in runs for s in run.segments))
        assert runner.slots.used <= 1
        time.sleep(0.05)
    assert most == 1, most
    for run in runs:
        summary = run.summary()
        assert summary["segments"] == {"ok": 3} and not summary["errors"], summary
    assert runner.slots.used == 0                     # every slot given back


def check_api(tmp: Path):
    import server
    deck = project(tmp, "api", DECK)
    app = server.App(token="fab-run-token-0123456789")
    httpd = server._Server(("127.0.0.1", 0), server.make_handler(app))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}/api/"

    def call(route, body):
        req = urllib.request.Request(base + route, data=json.dumps(body).encode(), method="POST",
                                     headers={"X-OTV": app.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())

    try:
        design = DOSES.to_json()
        started = call("fab/run", {"path": str(deck), "design": design, "mode": "all"})
        assert len(started["segments"]) == 3 and started["tree"]["run"]["active"]
        assert app.busy()
        try:
            call("fab/run", {"path": str(deck), "design": design})
            raise AssertionError("a second run of the same deck was accepted")
        except urllib.error.HTTPError as e:
            assert e.code == 400 and "running" in json.loads(e.read())["error"]
        try:
            call("fab/runs-clear", {"path": str(deck)})
            raise AssertionError("Clear runs was accepted while the deck runs")
        except urllib.error.HTTPError as e:
            assert e.code == 400 and "Stop them first" in json.loads(e.read())["error"]
        deadline = time.monotonic() + 120
        while True:
            state = call("fab/status", {"path": str(deck)})
            if not state["run"]["active"]:
                break
            assert time.monotonic() < deadline
            time.sleep(0.2)
        assert state["run"]["message"] == "Finished." and not app.busy()
        listed = call("fab/runs", {})
        assert [(r["path"], r["active"], r["message"]) for r in listed["runs"]] == [(str(deck.resolve()), False, "Finished.")]
        assert listed["slots"]["used"] == 0 and listed["slots"]["limit"] >= 1
        assert call("fab/run-limit", {"limit": 3}) == {"limit": 3}
        assert call("fab/runs", {})["slots"]["limit"] == 3
        try:
            call("fab/run-limit", {"limit": 0})
            raise AssertionError("a limit of 0 was accepted")
        except urllib.error.HTTPError as e:
            assert e.code == 400
        tree = call("fab/tree", {"path": str(deck), "design": design})
        assert all(n["status"] == "ok" for n in tree["nodes"])
        info = call("fab/node", {"path": str(deck), "key": tree["nodes"][-1]["key"]})
        assert info["checkpoint"] and Path(info["checkpoint"]).is_file() and info["log_tail"]
        assert any(f["name"] == "anneal.str" for f in info["files"])
        table = call("fab/results", {"path": str(deck), "design": design})
        assert [r["values"]["choice:dose"] for r in table["rows"]] == ["1e13", "2e13"]
        assert all(r["values"]["status"] == "process done (no Genius file)" for r in table["rows"])
        assert "electrical" not in tree and not any(c["group"] == "Electrical" for c in table["columns"])
        size = call("fab/runs-size", {"path": str(deck)})
        assert size["exists"] and size["nodes"] == len(tree["nodes"]) and size["bytes"] > 0
        assert call("fab/runs-clear", {"path": str(deck)})["ok"] and not Path(size["folder"]).exists()
        tree = call("fab/tree", {"path": str(deck), "design": design})
        assert all(n["status"] == "pending" and not n.get("changed") for n in tree["nodes"])
        assert call("fab/runs-size", {"path": str(deck)})["exists"] is False
        assert deck.is_file()
    finally:
        httpd.shutdown()
        httpd.server_close()
        app.shutdown_runs()


def check_rerun_order_and_failures(tmp: Path):
    """"Run from here" over finished wafers: a branch waits for the node above it to be simulated again, and a
    launch that fails leaves the good results as they were."""
    deck = project(tmp, "rerun", DECK)
    runs = fab_run.FabRunner()
    wait(runs.start(deck, DOSES, "all")[0])
    order, launch = [], fab_run.FabRun._launch

    def traced(self, segment):
        above = self._above(segment)
        order.append([s.rows for s in self.segments
                      if s.status in {"waiting", "running"} and any(key in s.keys[s.saved:] for key in above)])
        return launch(self, segment)

    fab_run.FabRun._launch = traced
    try:
        wait(runs.start(deck, DOSES, "from", row=0)[0])
    finally:
        fab_run.FabRun._launch = launch
    assert len(order) == 3 and not any(order), f"launched while a node above was still running: {order}"
    assert all(status == "ok" for *_, status in statuses(deck, DOSES)[0])
    prepare = runner.prepare_batch

    def refused(*args, **kwargs):
        raise OSError("no SUPREM4 (simulated)")

    runner.prepare_batch = refused
    try:
        summary = wait(runs.start(deck, DOSES, "from", row=0)[0])
    finally:
        runner.prepare_batch = prepare
    assert summary["errors"] and all(status == "ok" for *_, status in statuses(deck, DOSES)[0]), summary


def check_one_run_per_deck(tmp: Path):
    """Two starts at the same time: one run, the other is refused; none after shutdown."""
    deck = project(tmp, "race", DECK)
    runs, gate, got = fab_run.FabRunner(), threading.Barrier(4), []

    def start():
        gate.wait()
        try:
            got.append(runs.start(deck, DOSES, "all")[0])
        except ValueError as error:
            got.append(str(error))

    threads = [threading.Thread(target=start) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    accepted = [r for r in got if not isinstance(r, str)]
    assert len(accepted) == 1 and runs.all_runs() == accepted, got
    assert all("Stop them first" in r for r in got if isinstance(r, str)), got
    runs.shutdown()
    assert not accepted[0].active and not runs.busy()
    try:
        runs.start(deck, DOSES, "all")
        raise AssertionError("a run was accepted after shutdown")
    except ValueError:
        pass


def check_sigterm_stops_the_simulators(tmp: Path):
    """Ending the viewer's server with SIGTERM (a stopped service, a closed session) stops its SUPREM4 runs."""
    deck = project(tmp, "sigterm", DECK.replace("diffuse time=10 temp=950", "\n".join(["diffuse time=30 temp=1000 weto2"] * 25)))
    env = dict(os.environ, OPEN_TCAD_WEBGL_HOST="127.0.0.1", XDG_CACHE_HOME=str(tmp / "cache"), XDG_CONFIG_HOME=str(tmp / "config"))
    code = ("import sys, json; sys.path[:0] = [r'%s', r'%s']; import server\n"
            "app = server.App(); server.serve(app=app, ready=lambda url: print(url, app.token, flush=True))"
            % (ROOT / "suprem_viewer" / "webapp", ROOT / "workbench"))
    process = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, env=env, start_new_session=True)
    pids = []
    try:
        url, token = process.stdout.readline().split()

        def call(route, body):
            request = urllib.request.Request(url + "api/" + route, method="POST", data=json.dumps(body).encode(),
                                             headers={"X-OTV": token, "Content-Type": "application/json"})
            return json.loads(urllib.request.urlopen(request, timeout=30).read())

        call("fab/run", {"path": str(deck), "design": DOSES.to_json(), "mode": "all"})
        deadline = time.monotonic() + 60
        while not pids:
            assert time.monotonic() < deadline, "no SUPREM4 started"
            pids = [int(p.name) for p in Path("/proc").iterdir() if p.name.isdigit() and in_folder(p, deck.parent)]
            time.sleep(0.1)
        process.send_signal(signal.SIGTERM)
        process.wait(30)
        deadline = time.monotonic() + 10
        while (left := [p for p in Path("/proc").iterdir() if p.name.isdigit() and in_folder(p, deck.parent)]):
            assert time.monotonic() < deadline, f"still running after the server ended: {left}"
            time.sleep(0.1)
    finally:
        for pid in [process.pid] + [int(p.name) for p in Path("/proc").iterdir() if p.name.isdigit() and in_folder(p, deck.parent)]:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def in_folder(process: Path, folder: Path) -> bool:
    try:
        return (process / "cwd").resolve().is_relative_to(folder.resolve()) and (process / "stat").read_text().split()[2] != "Z"
    except OSError:
        return False


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for check in (check_shared_and_exact, check_split_before_the_wafer, check_cache_and_edits, check_modes, check_failure, check_stop,
                      check_changed_deck_is_refused, check_changed_inputs_are_refused, check_shared_slots, check_api,
                      check_rerun_order_and_failures, check_one_run_per_deck, check_sigterm_stops_the_simulators):
            started = time.monotonic()
            check(tmp)
            print(f"PASS {check.__name__} ({time.monotonic() - started:.1f} s)")
    print("PASS wafer fab runs")


if __name__ == "__main__":
    main()
