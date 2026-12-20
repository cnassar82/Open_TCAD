"""The electrical step of the wafer fab: each wafer's Genius tests on its final process structure.

A mask deck whose devices have Genius files (genius/<device>.inp, or the file devices.json names,
device_deck.device_file) gets one more row in the wafer flow, after its last cell: an electrical node
per wafer. Its key chains from the wafer's last process node with the Genius file as rendered for
that wafer (factors substituted) and the Genius build, so it runs again when the process above it,
the Genius file or Genius changes, and never otherwise.

Running it does what a process-to-device run of the workbench does (implant_study.StudyJob):

1. the handoff, one short SUPREM-IV run from the last process node's structure: the setup cards
   replayed, `structure outfile=study-device.str`, `regrid device` (the device mesh, kept geometry
   and contacts) and `structure outfile=study-device-mesh.str`;
2. contacts from the mask labels and the Genius file's CONTACT cards, the export, and one Genius run
   per `test` card (implant_study.device_runs), side by side as far as the shared run limit allows.

The node's structure is the device mesh; its results are the tests' `<prefix>.measurement.json`
files (VT, SS, gm, Idlin, Ion = Idsat, Ioff, DIBL, BVDSS, ...), which fab_results tabulates.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil

import deck_points
from deck_points import cards, unmark
import device_deck
import fab_flow
import runner
import tcad_paths

ROW_ID = "electrical"
TITLE = "Electrical tests"
KEY_VERSION = 1
OUTPUT = "study-device.str"            # as implant_study: device_runs reads these names
DEVICE_MESH = "study-device-mesh.str"
MASKS = "process.masks.json"
PARENT_FILE = "fab-parent.str"


def genius_identity() -> str:
    """What identifies the Genius build a test would run: its executable and the data folder's
    material files (a rebuild changes their size or time stamp)."""
    binary, home = tcad_paths.genius()
    parts = [fab_flow._stat_id(Path(binary))]
    lib = Path(home) / "lib" if home else None
    if lib is not None and lib.is_dir():
        parts += sorted(fab_flow._stat_id(path) for path in lib.glob("*.so"))[:50]
    return "\n".join(parts)


def genius_file(deck: Path, layout: Path | None, device: str | None) -> Path | None:
    """The Genius file a device runs, or None (process only)."""
    if not device or layout is None:
        return None
    return device_deck.device_file(Path(deck), Path(layout), device)


def rendered_text(path: Path, values: dict) -> str:
    """The Genius file as one wafer runs it: its own factor defaults, then the wafer's values."""
    text = Path(path).read_text(encoding="utf-8")
    return runner.render_deck(text, {**runner.factors(text), **values})


def node_key(parent_key: str, rendered: str, genius: str | None = None) -> str:
    genius = genius_identity() if genius is None else genius
    payload = json.dumps([KEY_VERSION, ROW_ID, parent_key, rendered, genius])
    return hashlib.sha256(payload.encode()).hexdigest()


def add_nodes(result: dict, deck: Path, layout: Path | None, computed: list, values_of, *,
              parents: dict | None = None, skip=()) -> None:
    """Add the electrical row to a built tree (fab_doe.build_tree): one node per wafer whose device
    has a Genius file, below the wafer's last process node. computed: [(wafer, keys, sigs)] in
    wafer order; values_of(wafer) -> the wafer's factor values with its device. parents: {wafer
    number: (key, dim, simulated width)} of wafers whose tests hang below another node (a 2.5D wafer's assembly,
    fab_25d); skip: wafer numbers without tests (the width cuts that only feed an assembly)."""
    parents = parents or {}
    rows = len(result["flow"]["cells"]) + (1 if result.get("assembly") else 0)
    files: dict[str, str] = {}
    nodes: dict[str, dict] = {}
    genius = None
    for number, (wafer, keys, _) in enumerate(computed, start=1):
        if number in skip:
            continue
        values = values_of(wafer)
        device = values.get("device")
        if device in result.get("devices_25d", ()) and number not in parents:
            continue                       # its assembly could not be planned (the problems say why)
        try:
            path = genius_file(deck, layout, device)
        except ValueError as error:      # devices.json names a file that is not there
            result["problems"].append(f"{error} Create it in the Electrical view, or take \"genius\" out of "
                                      f"the device's entry in layout/devices.json.")
            continue
        if path is None:
            continue
        try:
            text = rendered_text(path, values)
        except (OSError, ValueError, KeyError) as error:
            result["problems"].append(f"{path.name}: {error}")
            continue
        genius = genius_identity() if genius is None else genius
        in_1d = device in result.get("devices_1d", ())
        in_3d = device in result.get("devices_3d", ())
        mesh = None
        if in_3d:                          # the device mesh of a 3D wafer (fab_3d.mesh_options)
            import fab_3d
            try:
                mesh = fab_3d.mesh_options(layout, device)
            except ValueError as error:
                result["problems"].append(str(error))
                continue
        above, dim, simulated = parents.get(number, (keys[-1], 3 if in_3d else 1 if in_1d else 2, None))
        key = node_key(above, text if mesh is None else text + "\n#3d-mesh " + json.dumps(mesh, sort_keys=True), genius)
        files[device] = str(path.relative_to(Path(deck).parent)) if path.is_relative_to(Path(deck).parent) else str(path)
        node = nodes.get(key)
        if node is None:
            node = nodes[key] = {"id": key[:16], "key": key, "row": rows, "cell": ROW_ID, "kind": ROW_ID,
                                 "parent": above[:16], "wafers": [], "passthrough": False,
                                 "status": "pending", "device": device, "genius": files[device]}
            if dim != 2:
                node["dim"] = dim
            if simulated:
                node["width_um"] = simulated   # the width the mesh models (Results: currents per µm)
        node["wafers"].append(number)
    if not nodes:
        return
    result["electrical"] = {"index": rows, "id": ROW_ID, "title": TITLE, "files": files}
    result["nodes"].extend(nodes.values())


# ---- the handoff deck

def handoff_deck(rendered: str, row: int, mark: str) -> str:
    """The SUPREM-IV run that turns the last process structure into the device mesh Genius solves:
    the setup cards replayed (a structure file does not hold them), then regrid device."""
    lines, _ = unmark(rendered)
    replay = []
    for card in cards(rendered)[1]:
        if card.kind == "state" or card.command in {"set", "unset"}:
            replay.extend(lines[card.start:card.end])
    return "\n".join([
        "# Open TCAD wafer fab: electrical handoff (device mesh for Genius)",
        *replay,
        f"structure infile={PARENT_FILE}",
        f"structure outfile={OUTPUT}",
        "regrid device",
        f"structure outfile={DEVICE_MESH}",
        f"printf {mark} {row + 1}",
        "",
    ])


class ElectricalStep:
    """The run of one electrical node: the handoff job, then the Genius test jobs.

    tick() advances it; take_slot() / give_slot() share the run limit for the tests beyond the
    first (which runs in the slot the segment already holds)."""

    def __init__(self, deck: Path, text: str, layout: Path | None, values: dict, genius_path: Path,
                 genius_text: str, case_dir: Path, take_slot, give_slot):
        self.deck, self.text, self.layout, self.values = Path(deck), text, layout, values
        self.genius_path, self.genius_text = Path(genius_path), genius_text
        self.case_dir = case_dir
        self.take_slot, self.give_slot = take_slot, give_slot
        self.queue: list[tuple[str, str, runner.Job]] = []
        self.running: list[tuple[str, str, runner.Job, bool]] = []   # (kind, prefix, job, extra slot)
        self.tests: dict[str, dict] = {}
        self.error = ""
        self.canceled = False

    def start_tests(self):
        """After the handoff: contacts, export and the Genius test jobs (queued)."""
        import implant_study

        masks = self.case_dir / MASKS
        if not masks.is_file():
            found = sorted(self.case_dir.glob("*.masks.json"))
            if found:
                shutil.copy2(found[0], masks)
        project = implant_study.deck_project(self.deck, self.text, self.layout, [self.values.get("device")],
                                             texts={self.genius_path: self.genius_text})
        runs = implant_study.device_runs(project, self.case_dir, self.values, flow=True)
        if not runs:
            raise ValueError(f"{self.genius_path.name} has no test cards.")
        for kind, prefix, content, deck, tif in runs:
            destination = self.case_dir / "electrical" / prefix
            folder, batch = runner.prepare_batch(deck, content, "Genius", [{}], [tif], destination=destination)
            self.queue.append((kind, prefix, runner.Job(folder, batch)))
            self.tests[prefix] = {"kind": kind, "status": "queued",
                                  "folder": str(folder.relative_to(self.case_dir))}

    @property
    def done(self) -> bool:
        return not self.queue and not self.running

    def cancel(self):
        self.canceled = True
        for prefix in [p for _, p, _ in self.queue]:
            self.tests[prefix]["status"] = "canceled"
        self.queue = []
        for _, _, job, _ in self.running:
            job.cancel()

    def tick(self):
        for entry in list(self.running):
            kind, prefix, job, extra = entry
            job.tick()
            if not job.done:
                continue
            self.running.remove(entry)
            if extra:
                self.give_slot()
            self.finish(kind, prefix, job)
        while self.queue and not self.canceled:
            extra = bool(self.running)          # the first test runs in the segment's own slot
            if extra and not self.take_slot():
                break
            kind, prefix, job = self.queue.pop(0)
            self.running.append((kind, prefix, job, extra))
            self.tests[prefix]["status"] = "running"
            job.tick()

    def finish(self, kind, prefix, job):
        case = job.batch["cases"][0]
        test = self.tests[prefix]
        test["status"] = case["status"]
        report = job.folder / case["name"] / f"{prefix}.measurement.json"
        if report.is_file():
            test["report"] = str(report.relative_to(self.case_dir))
            try:
                data = json.loads(report.read_text(encoding="utf-8"))
                test["curves"] = f"{len(data.get('curves', []))}/{data.get('expected_curves', '?')}"
            except (OSError, ValueError):
                pass
        case_sub = job.folder / case["name"]
        for cand in (case_sub / f"{prefix}_final.vtu", case_sub / f"{prefix}.vtu"):
            if cand.is_file():
                test["vtu"] = str(cand.relative_to(self.case_dir))
                break
        if case["status"] != "Completed":
            log = job.folder / case["name"] / "run.log"
            test["log"] = str(log.relative_to(self.case_dir)) if log.is_file() else ""
            if not self.error:
                self.error = (f"Genius test {prefix} ({kind}) {case['status'].lower()}"
                              + (f": {case['error']}" if case.get("error") else "")
                              + (f". Log: {log}" if log.is_file() else ""))

    def release_all(self):
        for _, _, job, extra in self.running:
            job.cancel()
            if extra:
                self.give_slot()
        self.running = []


def device_mesh_ok(case_dir: Path) -> bool:
    return deck_points.complete_structure(case_dir / DEVICE_MESH)
