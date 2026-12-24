"""Run the wafers of a fab DOE: segments between splits, a node cache, and a pool of workers.

A node of the tree (fab_doe) is a group of wafers that are identical up to a cell. Running it means
producing the structure at the end of that cell once, for all of them. The runner does that in
segments: a segment is a chain of nodes with no split between them, run as ONE straight SUPREM4 run
that saves the structure at the end of each of its cells. A segment that starts below the first row
restarts from its parent node's saved structure (the method/option/model cards before it replayed,
as deck_points.restart_deck does), so wafers branch from a split without repeating the shared steps,
and restarts happen only at splits (restarting where oxidation follows differs from a straight run by
about 3e-4, docs/wafer-fab.md).

The cache is content addressed: <project>/runs/fab/nodes/<key>/ holds node.json and the structure at
the end of the node's cell, named after the cell (<cell id>.str, so Viewer panes tell them apart).
A node's key changes with its cell, every cell above it, the SUPREM4 build and settings, and the
staged input files (fab_flow), so a finished node is never run again and an edited cell runs again
with everything below it, never what is above.

Segments run through runner.prepare_batch and runner.Job: one batch folder per
segment under <project>/runs/fab/segments/, with the same run limits and failure detection. A node
is finished when the log shows the marker printed after its save (`printf fab_saved_row N`, so the
save statement has completed) with no failure before it, and the saved structure is complete. When a segment fails,
its remaining nodes are marked failed; when it is stopped, they stay pending.

Each finished node is also written to <project>/runs/fab/index.json under its place in the tree: the
deck, the cell and the factor values its wafers share. When the deck, its inputs or the settings
change, that place gets a new key; the tree then flags the node "changed since it ran" (annotate)
instead of showing it as never run. A new split (other factor values) is a new place, not flagged.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import threading
import time

import deck_points
from deck_points import cards, unmark
from electrical import curve_names
import fab_25d
import fab_3d
import fab_doe
import fab_electrical
import fab_flow
import runner
import tcad_paths

PARENT_FILE = "fab-parent.str"
MARK = "fab_saved_row"                       # printed after each save: SUPREM4 has finished the save
MARK_LINE = re.compile(r"^" + MARK + r" (\d+)\s*$")
DROP = {"quit", "exit", "bye", "logout"}     # would end the run before the segment's last saves
STATUSES = ("pending", "queued", "running", "ok", "error")
_CACHE_LOCK = threading.Lock()


def save_name(row: int) -> str:
    return f"fab-row{row + 1:03}.str"


def fab_root(deck: Path) -> Path:
    return tcad_paths.project_runs_dir(Path(deck)) / "fab"


def node_dir(root: Path, key: str) -> Path:
    return root / "nodes" / key[:32]


def checkpoint_path(root: Path, key: str, data: dict) -> Path:
    return node_dir(root, key) / Path(data.get("file") or "checkpoint.str").name


def complete(path: Path) -> bool:
    """A finished structure: a whole SUPREM-IV .str, a 3D .vtu with its saved state, or a 3D device
    mesh (.tif3d)."""
    suffix = Path(path).suffix
    if suffix == ".vtu":
        return fab_3d.complete(path)
    if suffix == ".tif3d":
        return Path(path).is_file() and Path(path).stat().st_size > 0
    return deck_points.complete_structure(path)


def read_node(root: Path, key: str) -> dict | None:
    try:
        data = json.loads((node_dir(root, key) / "node.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if data.get("key") != key:
        return None
    if data.get("status") == "ok" and not complete(checkpoint_path(root, key, data)):
        return None
    return data


def cached_status(root: Path, key: str) -> str:
    data = read_node(root, key)
    return data["status"] if data and data.get("status") in {"ok", "error"} else "pending"


INDEX_LOCK = threading.Lock()


def place(deck: Path, node: dict) -> str:
    """A node's place in a deck's tree, which an edit of the deck keeps: cell and shared choices."""
    return json.dumps([str(Path(deck).resolve()), node["cell"], node.get("common", {})], sort_keys=True)


def read_index(root: Path) -> dict:
    try:
        data = json.loads((root / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def record_place(root: Path, deck: Path, node: dict, key: str) -> None:
    """Remember the key of the node that finished at this place (for the "changed" flag)."""
    with INDEX_LOCK:
        index = read_index(root)
        index[place(deck, node)] = key
        root.mkdir(parents=True, exist_ok=True)
        temporary = root / f"index.json.tmp{os.getpid()}-{threading.get_ident()}"
        temporary.write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")
        os.replace(temporary, root / "index.json")


def clear_runs(root: Path) -> None:
    """Delete every wafer-fab result of a project (its runs/fab folder)."""
    if not root.exists():
        return
    if root.name != "fab":
        raise ValueError(f"{root} is not a wafer-fab run folder.")
    shutil.rmtree(root)


def write_node(root: Path, key: str, info: dict, checkpoint: Path | None = None) -> None:
    """Replace a node's cache entry atomically (a reader sees the old entry or the new one)."""
    final = node_dir(root, key)
    final.parent.mkdir(parents=True, exist_ok=True)
    temporary = final.with_name(final.name + f".tmp{os.getpid()}-{threading.get_ident()}")
    shutil.rmtree(temporary, ignore_errors=True)
    temporary.mkdir()
    if checkpoint is not None:
        stem = info.get('cell') or 'checkpoint'
        name = f"{stem}{Path(checkpoint).suffix or '.str'}"
        info = {**info, "file": name}
        files = [(Path(checkpoint), name)]
        if Path(checkpoint).suffix == ".vtu":           # a 3D structure keeps its state (restarts)
            files.append((fab_3d.state_of(checkpoint), stem + fab_3d.STATE))
        if Path(checkpoint).suffix == ".tif3d":         # a 3D device mesh keeps its Genius header
            for extra, suffix in (("device.inp", ".inp"), ("assembly.json", ".json")):
                if (Path(checkpoint).parent / extra).is_file():
                    files.append((Path(checkpoint).parent / extra, stem + suffix))
        for source, target in files:
            try:
                os.link(source, temporary / target)
            except OSError:
                shutil.copy2(source, temporary / target)
    (temporary / "node.json").write_text(json.dumps({**info, "key": key}, indent=2) + "\n", encoding="utf-8")
    old = final.with_name(final.name + f".old{os.getpid()}-{threading.get_ident()}")
    with _CACHE_LOCK:
        if final.exists():
            final.rename(old)
        temporary.rename(final)
    shutil.rmtree(old, ignore_errors=True)


# ---- planning

@dataclass
class Segment:
    rows: list[int]
    keys: list[str]                  # node keys of those rows
    parent: str | None               # the node it restarts from (None: from the top of the deck)
    choice: dict                     # a wafer of its last node (they all render these rows alike)
    status: str = "waiting"          # waiting | running | ok | error | canceled
    folder: Path | None = None
    job: runner.Job | None = None
    saved: int = 0                   # rows of this segment whose node is finished
    error: str = ""
    log_pos: int = 0                 # bytes of run.log read so far
    kind: str = "process"            # process | process3d (fab_3d) | assembly (fab_25d) | electrical
    step: object = None              # the electrical step (fab_electrical.ElectricalStep) once launched
    log_rest: bytes = b""            # an unfinished last line
    failed: bool = False             # the log has shown a failure
    marked: set = field(default_factory=set)   # rows whose save marker the log has shown

    @property
    def id(self) -> str:
        return self.keys[-1][:16]


def scope_nodes(tree: dict, mode: str, *, row: int | None = None, key: str | None = None) -> tuple[set[str], set[str]]:
    """(the node keys a run is asked for, the ones of them to run again even if cached).

    all: every node. to: every node up to `row` ("Run up to here"). cell: the nodes of `row`
    ("Run cell"). from: every node from `row` down, run again ("Run from here"). node: one node
    ("Run to this node"). Nodes above the asked ones run too when they are not cached.
    """
    nodes = tree["nodes"]
    if mode == "all":
        return {n["key"] for n in nodes}, set()
    if mode in {"to", "cell", "from"}:
        last = tree["electrical"]["index"] if tree.get("electrical") else len(tree["flow"]["cells"]) - 1
        if row is None or not 0 <= row <= last:
            raise ValueError("Name the cell to run.")
        pick = {"to": lambda n: n["row"] <= row, "cell": lambda n: n["row"] == row,
                "from": lambda n: n["row"] >= row}[mode]
        chosen = {n["key"] for n in nodes if pick(n)}
        return chosen, (chosen if mode == "from" else set())
    if mode == "node":
        if not any(n["key"] == key for n in nodes):
            raise ValueError("That node is not in the wafer flow any more; reload the deck.")
        return {key}, set()
    raise ValueError(f"Unknown run mode `{mode}`.")


def plan(tree: dict, root: Path, wanted: set[str], force: set[str]) -> list[Segment]:
    """The segments that produce every wanted node that is not cached (or is forced)."""
    nodes = {n["key"]: n for n in tree["nodes"]}
    parent_of = {}
    by_short = {n["id"]: n["key"] for n in tree["nodes"]}
    children: dict[str, list[str]] = {}
    for n in tree["nodes"]:
        parent = by_short.get(n["parent"]) if n["parent"] else None
        parent_of[n["key"]] = parent
        if parent:
            children.setdefault(parent, []).append(n["key"])
    need = set()
    for key in wanted:
        if key in force or cached_status(root, key) != "ok":
            need.add(key)
    todo = list(need)
    while todo:                              # missing ancestors run too, and an assembly's inputs
        key = todo.pop()
        above = [parent_of[key], *(nodes[key].get("input_keys") or {}).values()]
        for parent in above:
            while parent and parent not in need and cached_status(root, parent) != "ok":
                need.add(parent)
                todo.append(parent)
                parent = parent_of[parent]
    segments = []
    for key in sorted(need, key=lambda k: (nodes[k]["row"], min(nodes[k]["wafers"]))):
        if parent_of[key] in need:
            continue                          # inside another segment, or after one
        segments.append(_segment(key, children, need, nodes, tree, parent_of[key]))
    # a split below a segment's last node starts new segments from it
    for segment in list(segments):
        _branch(segment, segments, children, need, nodes, tree)
    return segments


def _electrical(node) -> bool:
    return node.get("kind") == fab_electrical.ROW_ID


def _kind(node) -> str:
    if _electrical(node):
        return fab_electrical.ROW_ID
    if node.get("kind") == fab_25d.KIND:
        return fab_25d.KIND
    return fab_3d.KIND if node.get("dim") == fab_3d.DIM else "process"


def _segment(key, children, need, nodes, tree, parent) -> Segment:
    """The chain of needed nodes from `key` down to the next split, of one kind: SUPREM-IV cells,
    process3d cells, or an electrical node on its own (a handoff and Genius runs)."""
    chain = [key]
    kind = _kind(nodes[key])
    if kind not in {fab_electrical.ROW_ID, fab_25d.KIND}:
        while (len(children.get(chain[-1], [])) == 1 and children[chain[-1]][0] in need
               and _kind(nodes[children[chain[-1]][0]]) == kind):
            chain.append(children[chain[-1]][0])
    last = nodes[chain[-1]]
    return Segment([nodes[k]["row"] for k in chain], chain, parent, tree["wafers"][last["wafers"][0] - 1]["choice"],
                   kind=kind)


def _branch(segment, segments, children, need, nodes, tree):
    for child in children.get(segment.keys[-1], []):
        if child not in need or any(s.keys[0] == child for s in segments):
            continue
        new = _segment(child, children, need, nodes, tree, segment.keys[-1])
        segments.append(new)
        _branch(new, segments, children, need, nodes, tree)


# ---- the deck a segment runs

def segment_deck(flow: fab_flow.Flow, rendered: str, rows: list[int], restart: bool) -> str:
    """The deck of one segment, cut from a wafer's rendered, marked deck (runner.render_case):
    the statements of cells rows[0]..rows[-1], each cell followed by a save of its structure, and,
    when `restart`, the setup cards before them replayed in front of `structure infile=`. A split above
    the initialize card has no wafer to load: every card above it runs again instead."""
    lines, origins = unmark(rendered)
    statements = cards(rendered)[1]
    owner = fab_flow.cell_of_line(flow)
    first, last = rows[0], rows[-1]

    def cell_of(origin) -> int:
        return owner[origin[0] - 1] if origin[0] >= 1 else 0

    # Whether the cells above made a wafer. Before that the saved structure holds no mesh, and SUPREM-IV
    # stops when it is told to load one.
    wafer = any(owner[c.first - 1] < first and (c.command == "initialize" or (
        c.command == "structure" and deck_points.INFILE.search(c.text))) for c in statements)
    dropped, replay = set(), []
    for card in statements:
        cell = owner[card.first - 1]
        if card.command in DROP:
            dropped.update(range(card.start, card.end))
        if cell >= first:
            continue
        if restart and not wafer:
            if card.command not in DROP and card.kind != "output" and card.output is None:
                replay.extend(lines[card.start:card.end])
            continue
        if card.kind == "state" or card.command in {"set", "unset"}:
            replay.extend(lines[card.start:card.end])
        elif restart and card.kind == "shell" and card.command not in DROP:
            raise ValueError(f"Line {card.first}: the wafer fab cannot replay `{card.command}` before a split.")
        elif restart and card.kind == "unknown":
            raise ValueError(f"Line {card.first}: `{card.text.split()[0]}` is not a SUPREM4 command, so a "
                             "run cannot restart after it.")
    if restart:
        following = next((c for c in statements if owner[c.first - 1] >= first and c.compared), None)
        if following is not None and following.command == "diffuse" and deck_points.continues(following):
            raise ValueError(f"Line {following.first} continues the diffusion of the cell above "
                             "(diffuse ... continue): the wafers cannot split there.")
    title = flow.cells[first].title if first == last else f"{flow.cells[first].title} … {flow.cells[last].title}"
    out = [f"# Open TCAD wafer fab: cells {first + 1}–{last + 1} ({title})"]
    if restart and not wafer:
        out += ["# The cells above only set up the run (no wafer yet): their cards again.", *replay]
    elif restart:
        out += ["# Setup cards replayed before loading the structure of the cell above (a structure file "
                "does not hold them):", *replay, f"structure infile={PARENT_FILE}"]
    current = first
    for index, line in enumerate(lines):
        cell = cell_of(origins[index])
        if cell < first or cell > last or index in dropped:
            continue
        while cell > current:
            out += save_cards(current)
            current += 1
        out.append(line)
    while current <= last:
        out += save_cards(current)
        current += 1
    return "\n".join(out) + "\n"


def save_cards(row: int) -> list[str]:
    return [f"structure outfile={save_name(row)}", f"printf {MARK} {row + 1}"]


# ---- running

class Slots:
    """CPU cores the runs of every deck may use at once (a shared pool; the capacity is read on each
    request, so a new limit applies to the next run). A SUPREM-IV run takes one, a Genius test its
    MPI processes."""

    def __init__(self, capacity=lambda: 1 << 30):
        self.capacity = capacity
        self.lock = threading.Lock()
        self.used = 0

    def acquire(self, count: int = 1) -> bool:
        """Take `count` at once. A run that needs more than the whole pool goes when nothing else does."""
        with self.lock:
            if self.used and self.used + count > self.capacity():
                return False
            self.used += count
            return True

    def release(self, count: int = 1):
        with self.lock:
            self.used = max(0, self.used - count)


class FabRun:
    """One run of a deck's wafers: its segments, run by a worker thread, at most `workers` at once."""

    def __init__(self, deck: Path, text: str, tree: dict, segments: list[Segment], workers: int,
                 slots: Slots | None = None, slots_3d: Slots | None = None):
        self.deck = Path(deck)
        self.slots = slots or Slots()
        self.slots_3d = slots_3d or Slots(lambda: 1)
        self.holding: set[int] = set()        # segments holding a slot of the shared pool
        self.holding_3d: set[int] = set()     # 3D segments holding a slot of the 3D pool
        self.text = text
        self.tree = tree
        self.flow = fab_flow.parse(text)
        self.root_key = fab_flow.root_key(self.deck, text)
        self.layout = Path(tree["layout"]) if tree.get("layout") else None
        self.root = fab_root(self.deck)
        self.segments = segments
        self.workers = max(1, workers)
        self.lock = threading.Lock()
        self.stopping = False
        self.started = datetime.now().isoformat(timespec="seconds")
        self.finished: str | None = None
        self.message = ""
        self.thread = threading.Thread(target=self._loop, daemon=True, name=f"fab {self.deck.name}")

    @property
    def active(self) -> bool:
        return self.finished is None

    def start(self):
        self.thread.start()

    def stop(self):
        self.stopping = True

    def statuses(self) -> dict[str, str]:
        """Status of the nodes this run is producing."""
        out = {}
        with self.lock:
            for s in self.segments:
                for i, key in enumerate(s.keys):
                    if i < s.saved:
                        out[key] = "ok"
                    elif s.status == "running":
                        out[key] = "running" if i == s.saved else "queued"
                    elif s.status == "waiting":
                        out[key] = "queued"
                    elif s.status == "error":
                        out[key] = "error"
                    else:
                        out[key] = "pending"
        return out

    def summary(self) -> dict:
        with self.lock:
            counts = {}
            for s in self.segments:
                counts[s.status] = counts.get(s.status, 0) + 1
            return {"active": self.active, "started": self.started, "finished": self.finished,
                    "segments": counts, "message": self.message,
                    "errors": [{"node": s.keys[min(s.saved, len(s.keys) - 1)], "error": s.error}
                               for s in self.segments if s.status == "error"]}

    # the worker thread

    def _node(self, key: str) -> dict:
        return next(n for n in self.tree["nodes"] if n["key"] == key)

    def _above(self, segment: Segment) -> list[str]:
        """The nodes a segment starts from: its parent, and an assembly's inputs."""
        return [k for k in [segment.parent, *(self._node(segment.keys[0]).get("input_keys") or {}).values()] if k]

    def _ready(self, segment: Segment) -> bool:
        """The nodes above are done; one this run still has to produce (again) does not count with its earlier result."""
        above = self._above(segment)
        if any(key in s.keys[s.saved:] and s.status in {"waiting", "running"} for s in self.segments for key in above):
            return False
        return all(cached_status(self.root, key) == "ok" for key in above)

    def _release_slots(self):
        """Give back the slots of segments that are no longer running (finished, failed, refused)."""
        with self.lock:
            done = [id(s) for s in self.segments if id(s) in self.holding and s.status != "running"]
            done_3d = [id(s) for s in self.segments if id(s) in self.holding_3d and s.status != "running"]
        for sid in done:
            self.holding.discard(sid)
            self.slots.release()
        for sid in done_3d:
            self.holding_3d.discard(sid)
            self.slots_3d.release()

    def _active(self) -> int:
        """Programs of this run going now, which `workers` limits: a segment's SUPREM-IV or process3d run, or
        after an electrical segment's handoff each of its Genius tests."""
        return sum(len(s.step.running) if s.step is not None and s.job.done else 1
                   for s in self.segments if s.status == "running")

    def _take_test(self, cores: int) -> bool:
        """Room for one more Genius test: among this run's workers, and its cores in the shared pool."""
        return self._active() < self.workers and self.slots.acquire(cores)

    def _slots_of_3d(self, segment: Segment):
        """take_slot and give_slot for a 3D wafer's tests: each needs a place in the 3D pool too, and the first
        has the one its segment holds."""
        def take(cores):
            extra = bool(segment.step.running)
            if extra and not self.slots_3d.acquire():
                return False
            if self._take_test(cores):
                return True
            if extra:
                self.slots_3d.release()
            return False

        def give(cores):                   # the test is no longer in step.running
            self.slots.release(cores)
            if segment.step.running:
                self.slots_3d.release()

        return take, give

    def _is_3d(self, segment: Segment) -> bool:
        if segment.kind == fab_3d.KIND:
            return True
        return (segment.kind == fab_electrical.ROW_ID
                and self._node(segment.keys[0]).get("dim") in {fab_3d.DIM, fab_25d.DIM})

    def _acquire(self, segment: Segment) -> bool:
        """A slot of the shared pool, and for a 3D segment (process3d, or a 3D wafer's tests) one of
        the 3D pool too."""
        if self._is_3d(segment):
            if not self.slots_3d.acquire():
                return False
            if not self.slots.acquire():
                self.slots_3d.release()
                return False
            self.holding_3d.add(id(segment))
            return True
        return self.slots.acquire()

    def _blocked(self, segment: Segment) -> bool:
        """Its parent is produced by a segment of this run that failed or was stopped."""
        above = self._above(segment)
        return any(key in s.keys[s.saved:] and s.status in {"error", "canceled"}
                   for s in self.segments for key in above)

    def _loop(self):
        try:
            while True:
                with self.lock:
                    running = [s for s in self.segments if s.status == "running"]
                    waiting = [s for s in self.segments if s.status == "waiting"]
                if self.stopping:
                    for s in running:
                        if s.job:
                            s.job.cancel()
                        if s.step is not None:
                            s.step.cancel()
                    with self.lock:
                        for s in waiting:
                            s.status = "canceled"
                for s in running:
                    self._tick(s)
                self._release_slots()
                if not self.stopping:
                    for s in waiting:
                        if self._blocked(s):
                            with self.lock:
                                s.status = "canceled"
                        elif self._ready(s) and self._active() < self.workers and self._acquire(s):
                            self.holding.add(id(s))
                            self._launch(s)
                    self._release_slots()
                with self.lock:
                    if all(s.status not in {"waiting", "running"} for s in self.segments):
                        break
                time.sleep(0.2)
        except Exception as error:  # keep the record honest: a crash of the loop fails the run
            self.message = f"The wafer fab runner stopped: {type(error).__name__}: {error}"
            with self.lock:
                for s in self.segments:
                    if s.status == "running" and s.job:
                        s.job.cancel()
                    if s.status == "running" and s.step is not None:
                        s.step.release_all()
                    if s.status in {"waiting", "running"}:
                        s.status = "canceled"
        finally:
            for _ in self.holding:
                self.slots.release()
            for _ in self.holding_3d:
                self.slots_3d.release()
            self.holding.clear()
            self.holding_3d.clear()
            self.finished = datetime.now().isoformat(timespec="seconds")
            failed = sum(s.status == "error" for s in self.segments)
            if not self.message:
                self.message = ("Stopped." if self.stopping else
                                f"{failed} segment{'s' if failed != 1 else ''} failed." if failed else "Finished.")

    def _cell_id(self, row: int) -> str:
        if row < len(self.flow.cells):
            return self.flow.cells[row].id
        return fab_25d.ROW_ID if self.tree.get("assembly", {}).get("index") == row else fab_electrical.ROW_ID

    def _launch(self, segment: Segment):
        if segment.kind == fab_electrical.ROW_ID:
            return self._launch_electrical(segment)
        if segment.kind == fab_3d.KIND:
            return self._launch_3d(segment)
        if segment.kind == fab_25d.KIND:
            return self._launch_assembly(segment)
        values, variants = fab_doe.split_values(segment.choice)
        spec = fab_doe.joined(self.layout).get(values.get("device"))
        if spec is not None:                 # a 2.5D wafer's process is its base cut's
            values = {**values, "device": fab_25d.members(spec)[0]}
        deck = fab_flow.assemble(self.flow, variants)
        full = {**self.flow.factors, **values}
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        folder = self.root / "segments" / f"{stamp}-{segment.id}"
        parent_checkpoint = (checkpoint_path(self.root, segment.parent, read_node(self.root, segment.parent) or {})
                             if segment.parent else None)

        def cut(index, values, rendered, case_dir):
            keys = fab_flow.chain_keys(self.root_key, fab_flow.cell_signatures(self.flow, rendered))
            if [keys[r] for r in segment.rows] != segment.keys:
                raise ValueError("The deck, its layout or the settings changed since the wafer flow was drawn. "
                                 "Reload the deck and run again.")
            if parent_checkpoint is not None:
                if not deck_points.complete_structure(parent_checkpoint):
                    raise ValueError(f"The structure of the cell above is missing: {parent_checkpoint}")
                shutil.copy2(parent_checkpoint, case_dir / PARENT_FILE)
            return segment_deck(self.flow, rendered, segment.rows, restart=parent_checkpoint is not None)

        try:
            folder.parent.mkdir(parents=True, exist_ok=True)
            inputs = runner.local_suprem_inputs(self.deck, deck)
            batch_folder, batch = runner.prepare_batch(
                self.deck, deck, "SUPREM4", [full], inputs, destination=folder,
                layout=self.layout, cut=cut,
                meta={"fab": {"rows": segment.rows, "keys": segment.keys, "parent": segment.parent,
                              "choice": segment.choice}})
            # What this segment will run with (its copies of the input files, the settings recorded
            # for the job, the engine) must still be what the run's keys were made from, or its
            # nodes would be cached under keys that do not describe them.
            case_dir = batch_folder / batch["cases"][0]["name"]
            if fab_flow.root_key(self.deck, self.text, environment=batch.get("env") or {},
                                 staged=case_dir) != self.root_key:
                shutil.rmtree(batch_folder, ignore_errors=True)
                raise ValueError("The deck's input files, the SUPREM-IV options in Settings or the SUPREM-IV "
                                 "build changed since this run started. Reload the deck and run again.")
        except (OSError, ValueError, KeyError) as error:
            with self.lock:
                segment.status, segment.error = "error", str(error)
            self._fail_rest(segment)
            return
        with self.lock:
            segment.folder = batch_folder
            segment.job = runner.Job(batch_folder, batch)
            segment.status = "running"
        self._tick(segment)

    def _launch_3d(self, segment: Segment):
        """A chain of 3D cells: one process3d run, restarted from the parent's saved state."""
        values, variants = fab_doe.split_values(segment.choice)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        folder = self.root / "segments" / f"{stamp}-{segment.id}-3d"
        parent = (checkpoint_path(self.root, segment.parent, read_node(self.root, segment.parent) or {})
                  if segment.parent else None)
        try:
            keys = fab_3d.wafer_keys(self.flow, values, variants, self.root_key, self.layout, self.text)
            if [keys[0][r] for r in segment.rows] != segment.keys:
                raise ValueError("The deck, its layout or the process3d sources changed since the wafer flow was "
                                 "drawn. Reload the deck and run again.")
            case_dir = folder / "case-001"
            case_dir.mkdir(parents=True)
            if parent is not None:
                if not complete(parent):
                    raise ValueError(f"The 3D structure of the cell above is missing: {parent}")
                shutil.copy2(fab_3d.state_of(parent), case_dir / ("fab-parent" + fab_3d.STATE))
            (case_dir / fab_3d.DECK).write_text(
                fab_3d.segment_deck(self.flow, keys[2], segment.rows, parent is not None, save_cards),
                encoding="utf-8")
            (folder / "batch.json").write_text(json.dumps(
                {"engine": fab_3d.KIND, "source": str(self.deck), "device": values.get("device"),
                 "created": datetime.now().isoformat(timespec="seconds"),
                 "fab": {"rows": segment.rows, "keys": segment.keys, "parent": segment.parent,
                         "choice": segment.choice}}, indent=2) + "\n", encoding="utf-8")
            job = fab_3d.Process3DJob(case_dir, self.layout, values["device"])
        except (OSError, ValueError, KeyError) as error:
            with self.lock:
                segment.status, segment.error = "error", str(error)
            self._fail_rest(segment)
            return
        with self.lock:
            segment.folder = folder
            segment.job = job
            segment.status = "running"
        self._tick(segment)

    def _case(self, segment: Segment) -> Path:
        return segment.folder / segment.job.batch["cases"][0]["name"]

    def _tick(self, segment: Segment):
        if segment.kind == fab_electrical.ROW_ID:
            return self._tick_electrical(segment)
        if segment.kind == fab_25d.KIND:
            return self._tick_assembly(segment)
        job = segment.job
        job.tick()
        self._collect(segment)
        if not job.done:
            return
        case = job.batch["cases"][0]
        if case["status"] == "Completed":
            self._collect(segment)
            with self.lock:
                if segment.saved == len(segment.keys):
                    segment.status = "ok"
                else:
                    segment.status = "error"
                    segment.error = (f"{'process3d' if segment.kind == fab_3d.KIND else 'SUPREM4'} finished without "
                                     f"saving the structure of cell {segment.rows[segment.saved] + 1}.")
        elif case["status"] == "Canceled":
            with self.lock:
                segment.status = "canceled"
            return
        else:
            with self.lock:
                segment.status = "error"
                segment.error = case.get("error") or "SUPREM4 reported an error; see the log."
        if segment.status == "error" and segment.kind == fab_3d.KIND and segment.folder:
            segment.error += f" Log: {self._case(segment) / 'run.log'}"
        if segment.status == "error":
            self._fail_rest(segment)

    def _read_log(self, segment: Segment, log: Path):
        """Read what the log gained: save markers, and whether a failure came before them."""
        try:
            with log.open("rb") as stream:
                stream.seek(segment.log_pos)
                data = stream.read()
        except OSError:
            return
        segment.log_pos += len(data)
        data = segment.log_rest + data
        lines = data.split(b"\n")
        segment.log_rest = lines.pop()
        if segment.job.done:                  # the process is gone: its last line is complete
            lines.append(segment.log_rest)
            segment.log_rest = b""
        for raw in lines:
            line = raw.decode("utf-8", errors="replace")
            if runner.FAILURE.search(line) and not runner.MPI_WARNING.search(line):
                segment.failed = True
            found = MARK_LINE.match(line)
            if found and not segment.failed:
                segment.marked.add(int(found[1]) - 1)

    def _collect(self, segment: Segment):
        """Finish the nodes whose structure the running segment has saved, in order."""
        case_dir = self._case(segment)
        self._read_log(segment, case_dir / "run.log")
        while segment.saved < len(segment.keys):
            row = segment.rows[segment.saved]
            saved = case_dir / save_name(row)
            if segment.kind == fab_3d.KIND:
                saved = saved.with_suffix(".vtu")
            if row not in segment.marked or not complete(saved):
                return
            key = segment.keys[segment.saved]
            node = next(n for n in self.tree["nodes"] if n["key"] == key)
            write_node(self.root, key, {
                "status": "ok", "row": row, "cell": self.flow.cells[row].id, "wafers": node["wafers"],
                "choice": segment.choice, "deck": str(self.deck), "segment": str(segment.folder),
                "case": case_dir.name, "save": save_name(row),
                "finished": datetime.now().isoformat(timespec="seconds")}, checkpoint=saved)
            record_place(self.root, self.deck, node, key)
            with self.lock:
                segment.saved += 1

    # the electrical step (fab_electrical): the handoff run, then the Genius tests

    def _launch_electrical(self, segment: Segment):
        dim = self._node(segment.keys[0]).get("dim")
        if dim == fab_3d.DIM:
            return self._launch_electrical_3d(segment)
        if dim == fab_25d.DIM:
            return self._launch_electrical_25d(segment)
        key, row = segment.keys[0], segment.rows[0]
        values, variants = fab_doe.split_values(segment.choice)
        deck = fab_flow.assemble(self.flow, variants)
        full = {**self.flow.factors, **values}
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        folder = self.root / "segments" / f"{stamp}-{segment.id}-electrical"
        parent_checkpoint = checkpoint_path(self.root, segment.parent, read_node(self.root, segment.parent) or {})
        try:
            genius = fab_electrical.genius_file(self.deck, self.layout, full.get("device"))
            if genius is None:
                raise ValueError(f"Device {full.get('device')} has no Genius file any more. Reload the deck.")
            genius_text = genius.read_text(encoding="utf-8")
            if fab_electrical.node_key(segment.parent, fab_electrical.rendered_text(genius, full)) != key:
                raise ValueError(f"{genius.name} or the Genius build changed since the wafer flow was drawn. "
                                 "Reload the deck and run again.")

            def cut(index, values, rendered, case_dir):
                keys = fab_flow.chain_keys(self.root_key, fab_flow.cell_signatures(self.flow, rendered))
                if keys[-1] != segment.parent:
                    raise ValueError("The deck, its layout or the settings changed since the wafer flow was drawn. "
                                     "Reload the deck and run again.")
                if not deck_points.complete_structure(parent_checkpoint):
                    raise ValueError(f"The final process structure is missing: {parent_checkpoint}")
                shutil.copy2(parent_checkpoint, case_dir / fab_electrical.PARENT_FILE)
                return fab_electrical.handoff_deck(rendered, row, MARK)

            folder.parent.mkdir(parents=True, exist_ok=True)
            inputs = runner.local_suprem_inputs(self.deck, deck)
            batch_folder, batch = runner.prepare_batch(
                self.deck, deck, "SUPREM4", [full], inputs, destination=folder, layout=self.layout, cut=cut,
                meta={"fab": {"rows": segment.rows, "keys": segment.keys, "parent": segment.parent,
                              "choice": segment.choice, "electrical": str(genius)}})
            case_dir = batch_folder / batch["cases"][0]["name"]
            if fab_flow.root_key(self.deck, self.text, environment=batch.get("env") or {},
                                 staged=case_dir) != self.root_key:
                shutil.rmtree(batch_folder, ignore_errors=True)
                raise ValueError("The deck's input files, the SUPREM-IV options in Settings or the SUPREM-IV "
                                 "build changed since this run started. Reload the deck and run again.")
        except (OSError, ValueError, KeyError) as error:
            with self.lock:
                segment.status, segment.error = "error", str(error)
            self._fail_rest(segment)
            return
        with self.lock:
            segment.folder = batch_folder
            segment.job = runner.Job(batch_folder, batch)
            segment.step = fab_electrical.ElectricalStep(self.deck, self.text, self.layout, full, genius, genius_text,
                                                         case_dir, self._take_test, self.slots.release)
            segment.status = "running"
        self._tick(segment)

    def _launch_electrical_3d(self, segment: Segment):
        """A 3D wafer's tests: the process3d device mesh from the last node's saved state, then one
        Genius run per test card."""
        key = segment.keys[0]
        values, _ = fab_doe.split_values(segment.choice)
        full = {**self.flow.factors, **values}
        device = full.get("device")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        folder = self.root / "segments" / f"{stamp}-{segment.id}-electrical3d"
        parent = checkpoint_path(self.root, segment.parent, read_node(self.root, segment.parent) or {})
        try:
            genius = fab_electrical.genius_file(self.deck, self.layout, device)
            if genius is None:
                raise ValueError(f"Device {device} has no Genius file any more. Reload the deck.")
            rendered = fab_electrical.rendered_text(genius, full)
            options = fab_3d.mesh_options(self.layout, device)
            if fab_electrical.node_key(segment.parent, rendered + "\n#3d-mesh " + json.dumps(options, sort_keys=True)) != key:
                raise ValueError(f"{genius.name}, the 3D mesh settings or the Genius build changed since the wafer "
                                 "flow was drawn. Reload the deck and run again.")
            if not complete(parent):
                raise ValueError(f"The final 3D structure is missing: {parent}")
            import device_deck
            models = device_deck.parse(rendered, genius.name).models
            case_dir = folder / "case-001"
            case_dir.mkdir(parents=True)
            shutil.copy2(fab_3d.state_of(parent), case_dir / ("final" + fab_3d.STATE))
            (case_dir / "process.in").write_text(self.text, encoding="utf-8")     # the mask cards
            argv = fab_3d.mesh_argv(case_dir / ("final" + fab_3d.STATE), case_dir / "process.in", self.layout,
                                    device, options, models)
            job = fab_3d.Process3DJob(case_dir, self.layout, device, argv=argv)
            # one 3D Genius run at a time (a few GB each): the tests take no extra slots
            step = fab_3d.electrical_step_class()(self.deck, self.text, self.layout, full, genius, rendered,
                                                  case_dir, *self._slots_of_3d(segment))
        except (OSError, ValueError, KeyError) as error:
            with self.lock:
                segment.status, segment.error = "error", str(error)
            self._fail_rest(segment)
            return
        with self.lock:
            segment.folder = folder
            segment.job = job
            segment.step = step
            segment.status = "running"
        self._tick(segment)

    # the 2.5D assembly (fab_25d): a handoff per member cut, then the export and the extrusion

    def _handoff(self, folder: Path, member: str, key: str, values: dict, variants: dict, row: int):
        """A SUPREM-IV handoff (regrid device) of one cut's last process node, as the electrical step
        does: (batch folder, batch)."""
        deck = fab_flow.assemble(self.flow, variants)
        full = {**self.flow.factors, **values, "device": member}
        checkpoint = checkpoint_path(self.root, key, read_node(self.root, key) or {})

        def cut(index, values, rendered, case_dir):
            keys = fab_flow.chain_keys(self.root_key, fab_flow.cell_signatures(self.flow, rendered))
            if keys[-1] != key:
                raise ValueError("The deck, its layout or the settings changed since the wafer flow was drawn. "
                                 "Reload the deck and run again.")
            if not deck_points.complete_structure(checkpoint):
                raise ValueError(f"The final process structure of {member} is missing: {checkpoint}")
            shutil.copy2(checkpoint, case_dir / fab_electrical.PARENT_FILE)
            return fab_electrical.handoff_deck(rendered, row, MARK)

        inputs = runner.local_suprem_inputs(self.deck, deck)
        return runner.prepare_batch(self.deck, deck, "SUPREM4", [full], inputs, destination=folder,
                                    layout=self.layout, cut=cut)

    def _launch_assembly(self, segment: Segment):
        node = self._node(segment.keys[0])
        values, variants = fab_doe.split_values(segment.choice)
        full = {**self.flow.factors, **values}
        device = node["device"]
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        folder = self.root / "segments" / f"{stamp}-{segment.id}-assembly"
        try:
            plan = fab_25d.plan_for(self.layout, self.text, device)
            genius = fab_electrical.genius_file(self.deck, self.layout, device)
            genius_text = fab_electrical.rendered_text(genius, full) if genius else None
            if fab_25d.assembly_key(segment.parent, node["input_keys"], plan, genius_text) != segment.keys[0]:
                raise ValueError("The 2.5D device, its cuts, its Genius file or the extruder changed since the wafer "
                                 "flow was drawn. Reload the deck and run again.")
            case_dir = folder / "case-001"
            case_dir.mkdir(parents=True)
            members = {plan["base"]: segment.parent, **node["input_keys"]}
            handoffs, where = [], {}
            row = segment.rows[0] - 1
            for member, key in members.items():
                batch_folder, batch = self._handoff(folder / member, member, key, values, variants, row)
                member_dir = batch_folder / batch["cases"][0]["name"]
                handoffs.append((member, runner.Job(batch_folder, batch), member_dir))
                where[member] = os.path.relpath(member_dir, case_dir)
            (case_dir / fab_25d.JOB).write_text(json.dumps({
                "deck": str(self.deck), "deck_text": self.text, "layout": str(self.layout), "device": device,
                "genius": str(genius) if genius else "", "genius_text": genius_text or "", "values": full,
                "plan": plan, "members": where}, indent=2, default=str) + "\n", encoding="utf-8")
            job = fab_25d.AssemblyRun(case_dir, handoffs, fab_electrical.device_mesh_ok)
        except (OSError, ValueError, KeyError, ImportError) as error:
            with self.lock:
                segment.status, segment.error = "error", str(error)
            self._fail_rest(segment)
            return
        with self.lock:
            segment.folder = folder
            segment.job = job
            segment.status = "running"
        self._tick(segment)

    def _tick_assembly(self, segment: Segment):
        job = segment.job
        job.tick()
        if not job.done:
            return
        case = job.batch["cases"][0]
        case_dir = self._case(segment)
        mesh = case_dir / fab_25d.MESH_DIR / fab_25d.MESH
        if case["status"] == "Canceled":
            with self.lock:
                segment.status = "canceled"
            return
        if case["status"] != "Completed" or not complete(mesh):
            with self.lock:
                segment.status = "error"
                segment.error = (f"The 2.5D assembly failed: {case.get('error') or 'no joined mesh'}. "
                                 f"Log: {case_dir / 'run.log'}")
            self._fail_rest(segment)
            return
        key, row = segment.keys[0], segment.rows[0]
        node = self._node(key)
        write_node(self.root, key, {
            "status": "ok", "row": row, "cell": fab_25d.ROW_ID, "kind": fab_25d.KIND, "wafers": node["wafers"],
            "choice": segment.choice, "deck": str(self.deck), "device": node.get("device"), "dim": fab_25d.DIM,
            "segment": str(segment.folder), "case": case_dir.name,
            "finished": datetime.now().isoformat(timespec="seconds")}, checkpoint=mesh)
        record_place(self.root, self.deck, node, key)
        with self.lock:
            segment.saved = 1
            segment.status = "ok"

    def _launch_electrical_25d(self, segment: Segment):
        """A 2.5D wafer's tests: the assembly's joined mesh and header, one Genius run per test card."""
        key = segment.keys[0]
        values, _ = fab_doe.split_values(segment.choice)
        full = {**self.flow.factors, **values}
        device = full.get("device")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        folder = self.root / "segments" / f"{stamp}-{segment.id}-electrical25d"
        data = read_node(self.root, segment.parent) or {}
        mesh = checkpoint_path(self.root, segment.parent, data)
        try:
            genius = fab_electrical.genius_file(self.deck, self.layout, device)
            if genius is None:
                raise ValueError(f"Device {device} has no Genius file any more. Reload the deck.")
            rendered = fab_electrical.rendered_text(genius, full)
            if fab_electrical.node_key(segment.parent, rendered) != key:
                raise ValueError(f"{genius.name} or the Genius build changed since the wafer flow was drawn. "
                                 "Reload the deck and run again.")
            header = mesh.with_suffix(".inp")
            if not complete(mesh) or not header.is_file():
                raise ValueError(f"The joined 2.5D mesh is missing: {mesh}")
            case_dir = folder / "case-001"
            (case_dir / fab_25d.MESH_DIR).mkdir(parents=True)
            shutil.copy2(mesh, case_dir / fab_25d.MESH_DIR / fab_25d.MESH)
            shutil.copy2(header, case_dir / fab_25d.MESH_DIR / "device.inp")
            job = fab_25d.ReadyJob(case_dir)
            step = fab_3d.electrical_step_class()(self.deck, self.text, self.layout, full, genius, rendered,
                                                  case_dir, *self._slots_of_3d(segment))
        except (OSError, ValueError, KeyError) as error:
            with self.lock:
                segment.status, segment.error = "error", str(error)
            self._fail_rest(segment)
            return
        with self.lock:
            segment.folder = folder
            segment.job = job
            segment.step = step
            segment.status = "running"
        self._tick(segment)

    def _tick_electrical(self, segment: Segment):
        job, step = segment.job, segment.step
        case_dir = self._case(segment)
        in_3d = isinstance(job, (fab_3d.Process3DJob, fab_25d.ReadyJob))
        if not job.done:
            job.tick()
            if not job.done:
                return
            case = job.batch["cases"][0]
            if case["status"] == "Canceled":
                with self.lock:
                    segment.status = "canceled"
                return
            mesh_ok = (complete(case_dir / fab_3d.MESH_DIR / fab_3d.MESH) if in_3d
                       else fab_electrical.device_mesh_ok(case_dir))
            if case["status"] != "Completed" or not mesh_ok:
                self._electrical_failed(segment, ("The 3D device mesh (process3d.device)" if in_3d else
                                                  "The handoff to Genius (regrid device)") + " failed"
                                        + (f": {case['error']}" if case.get("error") else "")
                                        + f". Log: {case_dir / 'run.log'}")
                return
            if self.stopping:
                with self.lock:
                    segment.status = "canceled"
                return
            if id(segment) in self.holding:       # the handoff is over: each test takes its own cores
                self.holding.discard(id(segment))
                self.slots.release()
            try:
                step.start_tests()
            except (OSError, ValueError, KeyError, IndexError, RuntimeError) as error:
                self._electrical_failed(segment, f"Contacts or export for Genius: {error}")
                return
        step.tick()
        if not step.done:
            return
        if step.canceled:
            with self.lock:
                segment.status = "canceled"
            return
        if step.error:
            self._electrical_failed(segment, step.error)
            return
        key, row = segment.keys[0], segment.rows[0]
        node = next(n for n in self.tree["nodes"] if n["key"] == key)
        write_node(self.root, key, {
            "status": "ok", "row": row, "cell": fab_electrical.ROW_ID, "kind": fab_electrical.ROW_ID,
            "wafers": node["wafers"], "choice": segment.choice, "deck": str(self.deck),
            "device": node.get("device"), "genius": node.get("genius"), "tests": step.tests,
            "segment": str(segment.folder), "case": case_dir.name, "dim": node.get("dim", 2),
            **({"width_um": node["width_um"]} if node.get("width_um") else {}),
            "finished": datetime.now().isoformat(timespec="seconds")},
            checkpoint=case_dir / fab_3d.MESH_DIR / fab_3d.MESH if in_3d else case_dir / fab_electrical.DEVICE_MESH)
        record_place(self.root, self.deck, node, key)
        with self.lock:
            segment.saved = 1
            segment.status = "ok"

    def _electrical_failed(self, segment: Segment, error: str):
        if segment.step is not None:
            segment.step.release_all()
        with self.lock:
            segment.status, segment.error = "error", error
        key, row = segment.keys[0], segment.rows[0]
        self._write_error(key, {
            "status": "error", "row": row, "cell": fab_electrical.ROW_ID, "kind": fab_electrical.ROW_ID,
            "choice": segment.choice, "deck": str(self.deck), "error": error,
            "tests": segment.step.tests if segment.step is not None else {},
            "segment": str(segment.folder) if segment.folder else None, "case": "case-001",
            "finished": datetime.now().isoformat(timespec="seconds")})

    def _write_error(self, key: str, info: dict):
        """Record a failure, but keep a good result the node has from before: it is still what these inputs give
        (the run's own messages report the failure)."""
        if cached_status(self.root, key) != "ok":
            write_node(self.root, key, info)

    def _fail_rest(self, segment: Segment):
        for i in range(segment.saved, len(segment.keys)):
            key, row = segment.keys[i], segment.rows[i]
            self._write_error(key, {
                "status": "error", "row": row, "cell": self._cell_id(row), "choice": segment.choice,
                "deck": str(self.deck), "segment": str(segment.folder) if segment.folder else None,
                "case": "case-001", "error": segment.error,
                "finished": datetime.now().isoformat(timespec="seconds")})


class FabRunner:
    """The runs of every deck open in the wafer fab (one at a time per deck)."""

    def __init__(self, slots: Slots | None = None):
        self.lock = threading.Lock()
        self.runs: dict[str, FabRun] = {}
        self.starting: set[str] = set()       # decks whose run is being planned (start() does it outside the lock)
        self.slots = slots or Slots(tcad_paths.fab_slots)
        self.slots_3d = Slots(tcad_paths.fab_slots_3d)
        self.closed = False                   # shutdown() was called: no new runs

    def all_runs(self) -> list[FabRun]:
        with self.lock:
            return list(self.runs.values())

    def get(self, deck: Path) -> FabRun | None:
        with self.lock:
            return self.runs.get(str(Path(deck).resolve()))

    def busy_deck(self, deck: Path) -> bool:
        run = self.get(deck)
        with self.lock:
            return (run is not None and run.active) or str(Path(deck).resolve()) in self.starting

    def busy(self) -> bool:
        with self.lock:
            return bool(self.starting) or any(run.active for run in self.runs.values())

    def start(self, deck: Path, design: fab_doe.Design, mode: str, *, row=None, key=None) -> tuple[FabRun, dict]:
        deck = Path(deck).resolve()
        with self.lock:
            current = self.runs.get(str(deck))
            if str(deck) in self.starting or (current is not None and current.active):
                raise ValueError("The wafers of this deck are running. Stop them first.")
            if self.closed:
                raise ValueError("The server is stopping.")
            self.starting.add(str(deck))
        try:
            return self._start(deck, design, mode, row, key)
        finally:
            with self.lock:
                self.starting.discard(str(deck))

    def _start(self, deck: Path, design: fab_doe.Design, mode: str, row, key) -> tuple[FabRun, dict]:
        text = deck.read_text(encoding="utf-8", errors="replace")
        tree = fab_doe.build_tree(deck, text, design)
        if tree["problems"]:
            raise ValueError("Fix these first: " + " ".join(tree["problems"]))
        if not tree["nodes"]:
            raise ValueError("The design has no wafers.")
        wanted, force = scope_nodes(tree, mode, row=row, key=key)
        segments = plan(tree, fab_root(deck), wanted, force)
        run = FabRun(deck, text, tree, segments, design.workers, self.slots, self.slots_3d)
        with self.lock:
            self.runs[str(deck)] = run
        if segments:
            run.start()
        else:
            run.finished = run.started
            run.message = "Every wafer asked for has already been run (cached)."
        return run, tree

    def when_idle(self, root: Path, action):
        """action(), while no deck that keeps its results in `root` runs or can start."""
        with self.lock:
            busy = [run.deck.name for run in self.runs.values() if run.active and fab_root(run.deck) == root]
            busy += [Path(deck).name for deck in self.starting if fab_root(Path(deck)) == root]
            if busy:
                raise ValueError(f"Wafers of {', '.join(busy)} are running in this project. Stop them first.")
            return action()

    def clear(self, deck: Path) -> Path:
        """Delete the wafer-fab results of the deck's project; refused while any of its decks runs."""
        root = fab_root(Path(deck).resolve())
        self.when_idle(root, lambda: clear_runs(root))
        return root

    def forget(self, project: Path) -> None:
        """Drop the finished runs of a project that was deleted (the running-decks list shows them)."""
        with self.lock:
            for deck in [d for d, run in self.runs.items() if not run.active and Path(d).parent == project]:
                del self.runs[deck]

    def stop(self, deck: Path) -> bool:
        run = self.get(deck)
        if run is None or not run.active:
            return False
        run.stop()
        return True

    def shutdown(self, timeout: float = 10.0):
        with self.lock:
            self.closed = True
        deadline = time.monotonic() + timeout
        while self.starting and time.monotonic() < deadline:     # a run being planned is stopped too
            time.sleep(0.05)
        with self.lock:
            runs = list(self.runs.values())
        for run in runs:
            if run.active:
                run.stop()
        for run in runs:
            if run.thread.is_alive():
                run.thread.join(timeout)


def annotate(tree: dict, deck: Path, run: FabRun | None) -> dict:
    """Set every node's status: the run's for the nodes it produces, else the cache's. A node not
    run under its key whose place finished under another key gets changed=True (the deck, its inputs
    or the settings changed since it ran) and previous=that key."""
    root = fab_root(deck)
    live = run.statuses() if run is not None and run.active else {}
    index = read_index(root)
    for node in tree["nodes"]:
        node["status"] = live.get(node["key"]) or cached_status(root, node["key"])
        node.pop("changed", None)
        node.pop("previous", None)
        if node["status"] == "pending" and not node.get("passthrough"):
            old = index.get(place(deck, node))
            if old and old != node["key"] and cached_status(root, old) == "ok":
                node["changed"], node["previous"] = True, old
    tree["changed"] = sum(1 for node in tree["nodes"] if node.get("changed"))
    return tree


def node_info(deck: Path, key: str, run: FabRun | None = None, tail: int = 200) -> dict:
    """What the GUI shows for a node: status, structure, log and the files of its segment."""
    root = fab_root(deck)
    data = read_node(root, key) or {}
    status = (run.statuses().get(key) if run is not None and run.active else None) or data.get("status") or "pending"
    info = {"key": key, "status": status, "error": data.get("error"), "finished": data.get("finished"),
            "checkpoint": None, "log": None, "log_tail": "", "files": [], "segment": data.get("segment")}
    if run is not None and run.active and key in run.statuses():
        for s in run.segments:
            if key in s.keys and s.folder is not None:
                info["segment"] = str(s.folder)
    if data.get("status") == "ok":
        info["checkpoint"] = str(checkpoint_path(root, key, data))
    if info["segment"]:
        case_dir = Path(info["segment"]) / data.get("case", "case-001")
        log = case_dir / "run.log"
        if log.is_file():
            info["log"] = str(log)
            with log.open("rb") as stream:
                stream.seek(0, os.SEEK_END)
                size = stream.tell()
                stream.seek(max(0, size - 64 * 1024))
                text = stream.read().decode("utf-8", errors="replace")
            info["log_tail"] = "\n".join(text.splitlines()[-tail:])
        if case_dir.is_dir():
            files = []
            for path in sorted(case_dir.iterdir()):
                if path.is_file() and path.suffix.lower() in runner.ARTIFACTS and not path.name.startswith("fab-"):
                    files.append({"name": path.name, "path": str(path), "size": path.stat().st_size})
            names = {}
            for path in sorted((case_dir / "electrical").glob("*/case-*/*")):   # the Genius tests' files
                if path.is_file() and path.suffix.lower() in runner.ARTIFACTS:
                    if path.parent not in names:
                        names[path.parent] = curve_names(path.parent)
                    label = names[path.parent].get(path.name)       # a curve's bias; its file name only counts
                    files.append({"name": f"{path.parent.parent.name}/{path.name}", "path": str(path),
                                  "size": path.stat().st_size, **({"label": label} if label else {})})
            info["files"] = files
    if data.get("kind") == fab_electrical.ROW_ID:
        info["tests"] = []
        for prefix, test in (data.get("tests") or {}).items():
            entry = {"prefix": prefix, "kind": test.get("kind"), "status": test.get("status"), "result": {}}
            if info["segment"]:
                cdir = Path(info["segment"]) / data.get("case", "case-001")
                if test.get("report"):
                    rpath = cdir / test["report"]
                    if rpath.is_file():
                        entry["report_path"] = str(rpath)
                    try:
                        report = json.loads(rpath.read_text(encoding="utf-8"))
                        entry["result"] = {k: v for k, v in (report.get("result") or {}).items()
                                           if isinstance(v, (int, float, str)) and not isinstance(v, bool)}
                    except (OSError, ValueError):
                        pass
                vtu_rel = test.get("vtu")
                vtu_candidates = ([cdir / vtu_rel] if vtu_rel else []) + [
                    cdir / "electrical" / prefix / "case-001" / f"{prefix}_final.vtu",
                    cdir / "electrical" / prefix / "case-001" / f"{prefix}.vtu",
                ]
                for vp in vtu_candidates:
                    if vp.is_file():
                        entry["vtu"] = str(vp)
                        break
            info["tests"].append(entry)
    return info
