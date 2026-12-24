"""3D wafers of the wafer fab: a device that is a layout window runs the deck in process3d.

A device of layout/devices.json with a "window" (a rectangle of its GDS cell) instead of a "cut" (a
line) is simulated in 3D by process3d, which reads the same deck: the same cells, factors and variants,
the same mask cards. In the fab it is a wafer like a 2D one:

* keys: the chain of the deck's cells as for 2D, from a root that adds the process3d sources, the
  device's window and GDS file and the deck's mask cards (the 2D renderer folds the masks into the
  cards; process3d resolves them itself, so they enter the key here);
* segments: one process3d run per chain of nodes between splits. A branch restarts from its parent's
  saved state (`structure infile=`: process3d's .p3d.npz, which holds the exact stack, cells and
  profiles: a restarted run matches a straight one exactly);
* a node keeps the structure at the end of its cell as <cell>.vtu (for the Viewer) and
  <cell>.p3d.npz (restarts and the device mesh).

3D runs take minutes to hours and a few GB, so they also take a slot of their own limit (Settings:
`fab_slots_3d`, default 1) besides the shared one.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

from deck_points import cards, unmark
import fab_flow
import runner
import tcad_paths

DIM = 3
KIND = "process3d"
DECK = "process3d.in"
STATE = ".p3d.npz"
PARENT = "fab-parent.str"                  # process3d reads fab-parent.p3d.npz for it
DROP = {"quit", "exit", "bye", "logout"}
MASK_CARDS = {"mask", "maskgrid"}


def is_window(spec) -> bool:
    """A device simulated in 3D: a layout window, no 2D cut."""
    return isinstance(spec, dict) and "cut" not in spec and "window" in spec


def state_of(structure: Path) -> Path:
    """The saved state beside a structure: <name>.vtu (or .str) -> <name>.p3d.npz."""
    return Path(structure).with_suffix("").with_suffix(STATE) if Path(structure).suffix else Path(structure)


def complete(structure: Path) -> bool:
    """A finished 3D structure: its .vtu and its state are there (the run writes both before the
    marker that follows a save)."""
    structure = Path(structure)
    state = structure.with_name(structure.name[: -len(structure.suffix)] + STATE)
    try:
        return structure.stat().st_size > 0 and state.stat().st_size > 0
    except OSError:
        return False


def engine_identity() -> str:
    """The process3d sources and the SUPREM-IV data it reads (modelrc, implant tables): a change runs
    the 3D nodes again."""
    parts = [fab_flow._stat_id(path) for path in sorted((tcad_paths.ROOT / "process3d").glob("*.py"))]
    return "\n".join(parts) + "\n" + fab_flow.engine_identity()


def _word(card) -> str:
    """A card's command word (deck_points leaves it None for commands SUPREM-IV does not know)."""
    return card.command or (card.text.split() or [""])[0].lower()


def mask_cards(text: str) -> list[str]:
    """The deck's mask and maskgrid cards (process3d resolves masks itself)."""
    out = []
    lines, _ = unmark(text)
    for card in cards(text)[1]:
        if _word(card) in MASK_CARDS:
            out.append(" ".join(line.strip() for line in lines[card.start:card.end]))
    return out


def device_root(root: str, layout: Path, device: str, text: str) -> str:
    """The key a 3D wafer's chain starts from."""
    data = json.loads(Path(layout).read_text(encoding="utf-8"))
    spec = (data.get("devices") or {}).get(device)
    if not is_window(spec):
        raise ValueError(f"{device} is not a 3D window of {Path(layout).name}.")
    gds = Path(layout).parent / str(data.get("gds") or "")
    payload = json.dumps([root, KIND, engine_identity(), device, spec, data.get("layers"),
                          fab_flow.file_digest(gds), mask_cards(text)], sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def render(flow: fab_flow.Flow, values: dict, variants: dict) -> str:
    """A 3D wafer's deck: variants chosen and factors filled in; the mask cards stay (process3d)."""
    deck = fab_flow.assemble(flow, variants)
    full = {**flow.factors, **{k: v for k, v in values.items() if k != "device"}}
    return runner.render_case(deck, full, None, {})[0]


def wafer_keys(flow: fab_flow.Flow, values: dict, variants: dict, root: str, layout: Path,
               text: str) -> tuple[list[str], list[list[str]], str]:
    """(node key per cell, signatures per cell, rendered deck) of a 3D wafer."""
    rendered = render(flow, values, variants)
    sigs = fab_flow.cell_signatures(flow, rendered)
    return fab_flow.chain_keys(device_root(root, layout, values["device"], text), sigs), sigs, rendered


def segment_deck(flow: fab_flow.Flow, rendered: str, rows: list[int], restart: bool, save_cards) -> str:
    """The process3d deck of one segment: cells rows[0]..rows[-1], each followed by save_cards(row);
    when `restart`, the deck's mask cards and the model cards above replayed before `structure infile=`."""
    lines, origins = unmark(rendered)
    statements = cards(rendered)[1]
    owner = fab_flow.cell_of_line(flow)
    first, last = rows[0], rows[-1]
    dropped, replay = set(), []
    for card in statements:
        cell = owner[card.first - 1]
        if card.command in DROP:
            dropped.update(range(card.start, card.end))
        if restart and cell < first and (_word(card) in MASK_CARDS or card.kind == "state"):
            replay.extend(lines[card.start:card.end])
    title = flow.cells[first].title if first == last else f"{flow.cells[first].title} … {flow.cells[last].title}"
    out = [f"# Open TCAD wafer fab, 3D (process3d): cells {first + 1}–{last + 1} ({title})"]
    if restart:
        out += ["# The deck's mask and model cards above the restart, then the saved 3D state:", *replay,
                f"structure infile={PARENT}"]
    current = first
    for index, line in enumerate(lines):
        cell = owner[origins[index][0] - 1] if origins[index][0] >= 1 else 0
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


KILL_AFTER = 5.0       # seconds between SIGTERM and SIGKILL when a run is stopped


class Process3DJob:
    """One process3d run in a case folder (by default the deck; `argv` another process3d module), with
    the interface fab_run uses of runner.Job: tick(), done, cancel() and batch["cases"][0] (name,
    status, error)."""

    def __init__(self, case_dir: Path, layout: Path, device: str, argv: list[str] | None = None):
        self.case_dir = Path(case_dir)
        self.batch = {"engine": "process3d", "cases": [{"name": self.case_dir.name, "status": "Running"}]}
        self.canceled = False
        self.stop_time = None
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join([str(tcad_paths.ROOT), env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
        env["PYTHONUNBUFFERED"] = "1"
        self.log = open(self.case_dir / "run.log", "ab")
        argv = argv or ["-m", "process3d", DECK, str(layout), device, "--out", "."]
        try:
            self.process = subprocess.Popen(
                [sys.executable, *argv], cwd=self.case_dir, stdout=self.log, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, env=env, start_new_session=True)
        except Exception:
            self.log.close()
            raise

    @property
    def done(self) -> bool:
        return self.batch["cases"][0]["status"] != "Running"

    def tick(self):
        if self.done:
            return
        if self.process.poll() is None:
            if self.stop_time is not None and time.monotonic() - self.stop_time > KILL_AFTER:
                self._signal(signal.SIGKILL)        # it did not end on SIGTERM
            return
        self.log.close()
        case = self.batch["cases"][0]
        if self.canceled:
            case["status"] = "Canceled"
        elif self.process.returncode == 0:
            case["status"] = "Completed"
        else:
            case["status"] = "Failed"
            case["error"] = f"process3d stopped (exit code {self.process.returncode}): {self._last_line()}"

    def _last_line(self) -> str:
        try:
            text = (self.case_dir / "run.log").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return lines[-1][:300] if lines else ""

    def cancel(self):
        if self.process.poll() is None and self.stop_time is None:
            self.canceled = True
            self.stop_time = time.monotonic()
            self._signal(signal.SIGTERM)

    def _signal(self, number):
        try:
            os.killpg(self.process.pid, number)
        except (ProcessLookupError, PermissionError):
            pass


# ---- electrical tests of a 3D wafer

MESH_DIR = "device3d"
MESH = "device.tif3d"
MESH_KEYS = {"depth": float, "h_field": float, "ratio": float, "top_cap": float, "crop_x": list, "crop_z": list,
             "half_z": bool, "elements": str,
             # fins and other vertical silicon walls (flat levels, fine levels down to field_depth)
             "h_surface": float, "h_bulk": float, "field_depth": float, "follow": bool, "active_mask": str}
ELEMENTS = ("prism", "hybrid", "kuhn")


def mesh_options(layout: Path, device: str) -> dict:
    """The device mesh settings of a 3D device: its devices.json entry's "mesh3d" (process3d.device
    options: depth, h_surface, h_field, h_bulk, field_depth, ratio, top_cap, crop_x, crop_z, half_z,
    follow, active_mask, elements), checked."""
    data = json.loads(Path(layout).read_text(encoding="utf-8"))
    return check_mesh(((data.get("devices") or {}).get(device) or {}).get("mesh3d") or {}, device, Path(layout).name)


def check_mesh(raw, device: str, where: str = "devices.json") -> dict:
    """A "mesh3d" entry, checked (ValueError says what is wrong)."""
    layout = Path(where)
    if not isinstance(raw, dict):
        raise ValueError(f"{device}: \"mesh3d\" in {Path(layout).name} must be an object.")
    out = {}
    for key, value in raw.items():
        kind = MESH_KEYS.get(key)
        if kind is None:
            raise ValueError(f"{device}: \"mesh3d\" has no setting {key!r} (settings: {', '.join(MESH_KEYS)}).")
        if kind is float and (isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0):
            raise ValueError(f"{device}: mesh3d {key} must be a positive number.")
        if kind is list and (not isinstance(value, list) or len(value) != 2
                             or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)
                             or value[0] >= value[1]):
            raise ValueError(f"{device}: mesh3d {key} must be [low, high] in µm (window coordinates).")
        if kind is bool and not isinstance(value, bool):
            raise ValueError(f"{device}: mesh3d {key} must be true or false.")
        if key == "active_mask":
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{device}: mesh3d active_mask must be a mask name.")
        elif kind is str and value not in ELEMENTS:
            raise ValueError(f"{device}: mesh3d elements must be one of {', '.join(ELEMENTS)}.")
        out[key] = value
    return out


def width_um(layout: Path, device: str) -> float | None:
    """The drawn width of a 3D device (devices.json "width_um"), to give currents per µm as in 2D."""
    data = json.loads(Path(layout).read_text(encoding="utf-8"))
    value = ((data.get("devices") or {}).get(device) or {}).get("width_um")
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else None


def mesh_argv(state: Path, deck: Path, layout: Path, device: str, options: dict, models) -> list[str]:
    """The process3d.device command that meshes a 3D structure for Genius, with the Genius file's
    physics (mobility, Qf, van Dort or density gradient, tunneling, contact resistance)."""
    argv = ["-m", "process3d.device", str(state), str(deck), str(layout), device, "--out", MESH_DIR]
    for key in ("depth", "h_surface", "h_field", "h_bulk", "field_depth", "ratio", "top_cap"):
        if key in options:
            argv += ["--" + key.replace("_", "-"), f"{options[key]:g}"]
    for key in ("crop_x", "crop_z"):
        if key in options:
            argv += ["--" + key.replace("_", "-"), *(f"{v:g}" for v in options[key])]
    if options.get("half_z"):
        argv.append("--half-z")
    if options.get("follow") is False:
        argv.append("--no-follow")
    if "active_mask" in options:
        argv += ["--active-mask", options["active_mask"]]
    argv += ["--elements", options.get("elements", "prism")]
    if models is not None:
        mobility = "" if models.mobility == "Genius default" else models.mobility
        argv += ["--qf", f"{models.qf:g}", "--mobility", mobility]
        if models.nint is not None:
            argv += ["--nint", f"{models.nint:g}"]
        if not models.vandort:
            argv.append("--no-vandort")
        if models.density_gradient:
            argv += ["--quantum"] + (["holes"] if models.quantum == "holes" else [])
        if models.bbt != "off":
            argv += ["--bbt", models.bbt]
        width = width_um(layout, device)
        if models.contact_res and width:          # 2D: ohm um; 3D: ohm per contact
            argv += ["--contact-res", f"{models.contact_res / width:g}"]
    return argv


def _keep_models(head: str, test: str) -> str:
    """A MODEL card resets the settings it does not name, so the test's own MODEL cards (impact
    ionization) repeat the header's for their region."""
    base = {}
    for card in re.findall(r"^MODEL\s+(.*)$", head, flags=re.M):
        words = dict(word.split("=", 1) for word in card.split() if "=" in word)
        base[words.pop("Region", "")] = words

    def merged(match):
        words = dict(word.split("=", 1) for word in match[1].split() if "=" in word)
        have = {key.casefold() for key in words}
        more = [f"{k}={v}" for k, v in base.get(words.get("Region", ""), {}).items() if k.casefold() not in have]
        return " ".join([match[0], *more])
    return re.sub(r"^MODEL\s+(.*)$", merged, test, flags=re.M)


def test_decks(case_dir: Path, genius_text: str, genius_name: str) -> list[tuple[str, str, str, Path, Path]]:
    """[(kind, prefix, deck text, header deck, mesh)]: the Genius deck of each `test` card of a 3D
    wafer's Genius file: the device mesh's header (process3d.device: import, contacts from the
    labels, interfaces, models, method), then the test's sweeps as in 2D (electrical.measurement_cards)."""
    import device_deck
    from electrical import measurement_cards, quantum_start
    spec = device_deck.parse(genius_text, genius_name)
    if not spec.tests:
        return []
    header = Path(case_dir) / MESH_DIR / "device.inp"
    mesh = Path(case_dir) / MESH_DIR / MESH
    template = header.read_text(encoding="utf-8")
    head, separator, _ = template.partition("SOLVE Type=EQUILIBRIUM")
    methods = re.findall(r"^METHOD\b.*$", template, flags=re.M)
    if len(methods) > 1:                 # a quantum deck's classical start: quantum_start adds it to each test
        head = template[:template.index(methods[0])] + methods[-1] + "\n"
    if not separator:
        raise ValueError("The 3D device deck has no equilibrium stage.")
    silicon = "silicon"                  # process3d's; a joined 2.5D mesh keeps the 2D names (fab_25d)
    with open(mesh, encoding="utf-8", errors="replace") as stream:
        for line in stream:
            words = line.split()
            if words[:1] == ["r"] and len(words) >= 4 and words[2] == "Silicon":
                silicon = words[3]
                break
            if words[:1] in (["p"], ["t"]):
                break
    if spec.method_card:
        head = re.sub(r"^METHOD\b.*$", lambda _: spec.method_card, head, count=1, flags=re.M)
    # a metal gate region takes the work function of its CONTACT card, so one mesh serves every value
    for item in spec.contacts:
        if item["kind"] == "gate":
            head = re.sub(rf"^(CONTACT Type=GateContact ID={re.escape(item['name'])} WorkFunction=)\S+",
                          lambda m, wf=item["work_function"]: f"{m[1]}{wf:g}", head, flags=re.M)
    options = "\n".join(spec.options)
    runs = []
    for entry in spec.tests:
        kind, item, extra = entry["kind"], entry["values"], entry["cards"]
        if kind == "BVDSS" and item.get("region") in (None, "", "Silicon", "region_0"):
            item = {**item, "region": silicon}
        test = "SOLVE Type=Equilibrium" if kind == device_deck.CUSTOM else measurement_cards(kind, item)
        if extra:
            test += "\n" + "\n".join(extra)
        test = _keep_models(head, test)
        runs.append((kind, item["prefix"], quantum_start(f"{head}{options}\n{test}\nEND\n"), header, mesh))
    return runs


def electrical_step_class():
    """ElectricalStep for a 3D wafer: the tests run on the process3d device mesh (fab_electrical's
    queue, slots and results, test_decks for the decks), as many at once as the 3D limit allows."""
    import fab_electrical

    class Electrical3DStep(fab_electrical.ElectricalStep):
        def start_tests(self):
            runs = test_decks(self.case_dir, self.genius_text, self.genius_path.name)
            if not runs:
                raise ValueError(f"{self.genius_path.name} has no test cards.")
            self.cores = tcad_paths.genius_cores()
            for kind, prefix, content, header, mesh in runs:
                destination = self.case_dir / "electrical" / prefix
                folder, batch = runner.prepare_batch(header, content, "Genius", [{}], [mesh], destination=destination)
                self.queue.append((kind, prefix, runner.Job(folder, batch)))
                self.tests[prefix] = {"kind": kind, "status": "queued",
                                      "folder": str(folder.relative_to(self.case_dir))}

    return Electrical3DStep
