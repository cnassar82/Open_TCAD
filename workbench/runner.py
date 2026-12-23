"""Deck rendering, local simulator jobs, and result discovery."""

from __future__ import annotations

from dataclasses import dataclass, field
import itertools
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime

from electrical import collect_measurements
from deck_report import NOTE, REPORT_FILES
import deck_points
from run_guard import RunGuard

import tcad_paths
from tcad_paths import ROOT

sys.path.insert(0, str(ROOT / "suprem4" / "tools"))
import maskdeck  # noqa: E402
RUNS = tcad_paths.runs_dir()
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
NAME = r"[A-Za-z_][A-Za-z_0-9]*"
FACTOR = re.compile(r"\{\{(" + NAME + r")=(" + NUMBER + r")\}\}")
# Genius prints "DIVERGED_..., do recovery..." for a step it then retries with a smaller step, so a
# DIVERGED line is not a failure. A step it abandons prints "give up tring", and a failed SOLVE prints
# "ERROR: SOLVE failed" and exits 1.
FAILURE = re.compile(
    r"errors detected on command input|suprem4 panic:|No mesh defined|"
    r"not a valid command|\bERROR:|bad initial grid|Newton convergence failed|"
    r"runtime error:|AddressSanitizer:|Giving up|Failed in the first step|:\s*command not found\s*$|"
    r"give up tring|SOLVE failed", re.I
)
MPI_WARNING = re.compile(r"\bUCX\s+WARN\b")
# "# @env NAME=VALUE" in a Genius deck sets a Genius model switch for that job (contact_export.ENV_DIRECTIVE).
# Only GENIUS_* names are honoured, so a deck cannot change anything else in the job's environment.
ENV_LINE = re.compile(r"^\s*#\s*@env\s+(GENIUS_[A-Z0-9_]+)=(\S*)\s*$", re.M)
ARTIFACTS = {".str", ".vtu", ".csv", ".dat", ".tsv", ".cgns", ".log", ".sol", ".json", ".txt",
             ".png", ".jpg", ".jpeg"}
MAX_CASES = 128


def local_tif_inputs(path: Path, deck: str) -> list[Path]:
    """Stage local Genius meshes referenced by a one-line IMPORT card."""
    inputs = []
    for line in deck.splitlines():
        if not re.match(r"\s*IMPORT\s", line, re.I):
            continue
        matched = re.search(r"""\bTIF(?:3D)?File\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s#]+))""", line, re.I)
        if not matched:
            continue
        relative = Path(next(value for value in matched.groups() if value))
        candidate = path.parent / relative
        if not relative.is_absolute() and ".." not in relative.parts and candidate.is_file() and candidate not in inputs:
            inputs.append(candidate)
    return inputs


_INPUT_CARDS = ((r"(?:depo\w*|etch)", "file"), (r"source", None), (r"struct\w*", r"inf\w*"))


def suprem_input_names(path: Path, deck: str, *, _seen=None) -> list[str]:
    """The files a SUPREM deck reads, as written in it: deposit/etch (file=), structure (infile=) and source,
    with the files a sourced file reads itself. Continued lines count as one card."""
    names, seen = [], set() if _seen is None else _seen
    for card in re.sub(r"\\[ \t]*\r?\n", " ", deck).splitlines():
        for command, option in _INPUT_CARDS:
            start = rf"\b{option}\s*=\s*" if option else rf"^\s*{command}\s+"
            if not re.match(rf"\s*{command}\s", card, re.I):
                continue
            matched = re.search(start + r"""(?:"([^"]+)"|'([^']+)'|([^\s#]+))""", card, re.I)
            name = next((value for value in matched.groups() if value), None) if matched else None
            if name is None or name in names:
                break
            names.append(name)
            if option is None and name not in seen:
                seen.add(name)
                try:
                    text = (Path(path).parent / name).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    break
                names += [n for n in suprem_input_names(path, text, _seen=seen) if n not in names]
            break
    return names


def local_suprem_inputs(path: Path, deck: str) -> list[Path]:
    """The input files a deck names relative to its folder: copied into every case folder, where SUPREM runs."""
    return [Path(path).parent / name for name in suprem_input_names(path, deck)
            if not Path(name).is_absolute() and ".." not in Path(name).parts and (Path(path).parent / name).is_file()]


def outside_suprem_inputs(path: Path, deck: str) -> list[Path]:
    """The input files a deck names with an absolute path: read where they are, not copied."""
    return [Path(name) for name in suprem_input_names(path, deck) if Path(name).is_absolute() and Path(name).is_file()]


def uses_masks(deck: str) -> bool:
    return maskdeck.uses_masks(deck)


DEVICES_FILE = "devices.json"


def find_devices_file(deck_path: Path | None) -> Path | None:
    """A devices file next to the deck or in its layout/ folder."""
    if deck_path is None:
        return None
    for candidate in (deck_path.parent / "layout" / DEVICES_FILE, deck_path.parent / DEVICES_FILE):
        if candidate.is_file():
            return candidate
    return None


def first_device(path: Path) -> list[str]:
    """The devices a mask deck runs when opened: the layout's "default_devices", else its first device."""
    try:
        data, devices = maskdeck.read_devices(path)
    except (OSError, ValueError):
        return []
    chosen = [name for name in data.get("default_devices") or [] if name in devices]
    return chosen or list(devices)[:1]


def device_cases(cases: list[dict], devices: list[str]) -> list[dict]:
    """Repeat every factor combination for each device of a mask deck."""
    expanded = [{"device": device, **values} for device in devices for values in cases]
    if len(expanded) > MAX_CASES:
        raise ValueError(f"This run has {len(expanded)} cases. The limit is {MAX_CASES} per batch.")
    return expanded


def render_masks(deck: str, layout: Path, device: str, cache: dict) -> tuple[str, dict]:
    layers = maskdeck.parse_layers(deck)
    key = (device, tuple(sorted((name, layer.gds) for name, layer in layers.items())))
    if key not in cache:
        try:
            cache[key] = maskdeck.load_layout(layout, device, {name: layer.gds for name, layer in layers.items()})
        except ImportError:
            raise ValueError("Mask decks need the gdstk package to read GDS layouts (see workbench/README.md).")
    cut = cache[key]
    copy = maskdeck.Layout(cut.length, {k: list(v) for k, v in cut.layers.items()}, dict(cut.labels),
                           cut.origin, cut.source)
    text, report = maskdeck.render(deck, copy)
    report["device"] = device
    return text, report


def factors(deck: str) -> dict[str, str]:
    deck = "".join(line for line in deck.splitlines(keepends=True) if not line.lstrip().startswith(NOTE))
    defaults = {}
    for match in FACTOR.finditer(deck):
        name, value = match.groups()
        if not math.isfinite(float(value)):
            raise ValueError(f"{name} must have a finite default.")
        if name in defaults and defaults[name] != value:
            raise ValueError(f"{name} has conflicting defaults.")
        defaults[name] = value
    remaining = FACTOR.sub("", deck)
    if "{{" in remaining or "}}" in remaining:
        raise ValueError("Use {{name=number}} for each sweep factor.")
    return defaults


def design(deck: str, levels: dict[str, str]) -> list[dict[str, str]]:
    defaults = factors(deck)
    columns = []
    for name, default in defaults.items():
        values = dict.fromkeys(re.split(r"[\s,]+", levels.get(name, default).strip()))
        if any(not re.fullmatch(NUMBER, value) or not math.isfinite(float(value)) for value in values):
            raise ValueError(f"Enter finite numbers for {name}, separated by commas or spaces.")
        columns.append(list(values))
    size = math.prod(map(len, columns))
    if size > MAX_CASES:
        raise ValueError(f"This design has {size} cases. The limit is {MAX_CASES} per batch.")
    return [dict(zip(defaults, values)) for values in itertools.product(*columns)]


def render_deck(deck, values):
    return "".join(line if line.lstrip().startswith(NOTE) else
                   FACTOR.sub(lambda match: values[match[1]], line)
                   for line in deck.splitlines(keepends=True))


def simulator(engine: str) -> tuple[Path, Path | None]:
    """The executable for an engine and, for Genius, its GENIUS_DIR (see tcad_paths)."""
    if engine == "SUPREM4":
        return tcad_paths.suprem4(), None
    return tcad_paths.genius()


def deck_environment(deck: str) -> dict[str, str]:
    """The Genius job environment requested by the deck's "# @env NAME=VALUE" lines."""
    return dict(ENV_LINE.findall(deck))


def save_batch(folder: Path, batch: dict) -> None:
    temporary = folder / "batch.tmp"
    temporary.write_text(json.dumps(batch, indent=2) + "\n", encoding="utf-8")
    temporary.replace(folder / "batch.json")


def render_case(deck: str, values: dict, layout: Path | None, cache: dict) -> tuple[str, dict | None]:
    """One case of a deck with editor-line markers (deck_points), and its mask report if it has masks."""
    rendered = render_deck(deck_points.annotate(deck), values)
    if "device" not in values:
        return rendered, None
    return render_masks(rendered, layout, values["device"], cache)


def prepare_batch(path: Path, deck: str, engine: str, cases: list[dict], inputs: list[Path],
                  *, destination: Path | None = None, layout: Path | None = None,
                  cut=None, meta: dict | None = None) -> tuple[Path, dict]:
    """Write a batch folder with one rendered deck per case.

    `cut(index, values, rendered, case_dir)`, when given, receives each case rendered with editor-line
    markers and returns the deck that runs (deck_points: run up to a line, or restart from a checkpoint).
    """
    masked = engine == "SUPREM4" and uses_masks(deck)
    if masked and (layout is None or any("device" not in values for values in cases)):
        raise ValueError("This deck has mask steps. Click Devices to choose a layout and the devices to run.")
    binary, home = simulator(engine)
    if not os.access(binary, os.X_OK):
        raise ValueError(f"Simulator executable is unavailable at {binary}")
    inputs = [(file, file.relative_to(path.parent)) for file in inputs]
    if any(relative.parts[0] in {path.name, "run.log"} for _, relative in inputs) or path.name == "run.log":
        raise ValueError("The deck and input files must have distinct names from the run log and deck snapshot.")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder = destination or tcad_paths.project_runs_dir(path) / f"{stamp}-{path.stem}"
    folder.mkdir(parents=True)
    batch = {
        "created": datetime.now().isoformat(timespec="seconds"),
        "source": str(path), "engine": engine, "binary": str(binary),
        "genius_home": str(home) if home else None,
        # MPI launcher of a Genius run (Settings: Genius CPU cores); [] runs it directly.
        "launcher": tcad_paths.genius_launcher(tcad_paths.genius_cores()) if engine == "Genius" else [],
        # Saved Settings options for this engine, recorded so a run shows what it used.
        "env": tcad_paths.suprem_environment() if engine == "SUPREM4" else deck_environment(deck),
        "inputs": [str(relative) for _, relative in inputs],
        "deck": path.name, "cases": [],
        **(meta or {}),
    }
    if masked:
        batch["layout"] = str(layout)
    layouts = {}
    try:
        (folder / "template.deck").write_text(deck, encoding="utf-8")
        for index, values in enumerate(cases, start=1):
            name = f"case-{index:03}"
            case_dir = folder / name
            case_dir.mkdir()
            if cut is not None:
                rendered, report = render_case(deck, values, layout if masked else None, layouts)
                rendered = cut(index - 1, values, rendered, case_dir)
            else:
                rendered = render_deck(deck, values)
                report = None
                if masked:
                    rendered, report = render_masks(rendered, layout, values["device"], layouts)
            if report is not None:
                (case_dir / f"{path.stem}.masks.json").write_text(json.dumps(report, indent=2) + "\n",
                                                                   encoding="utf-8")
            (case_dir / path.name).write_text(rendered.rstrip("\n") + "\n", encoding="utf-8")
            for file, relative in inputs:
                target = case_dir / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, target)
            batch["cases"].append({"name": name, "values": values, "status": "Queued"})
        save_batch(folder, batch)
    except (OSError, KeyError, ValueError):
        shutil.rmtree(folder)
        raise
    return folder, batch


@dataclass
class RestartOption:
    """Checkpoints of one earlier batch, saved after the same editor line, that the deck can restart from."""
    batch: str
    created: str
    name: str                 # checkpoint file name
    line: int                 # the run resumes after this editor line
    step: str                 # the statement on that line
    total: int                # cases in the earlier batch
    settings_changed: bool
    cases: list = field(default_factory=list)   # (values, "batch/case", deck_points.Checkpoint)
    problem: str = ""


def restart_options(path: Path, deck: str, batches: dict, *, busy=(), runs: Path | None = None,
                    batch_dirs: dict[str, Path] | None = None, limit: int = 30) -> tuple[list[RestartOption], int]:
    """Where an edited SUPREM4 deck can restart from the structures earlier runs of it saved.

    Every case of the last `limit` finished batches of `path` is compared with the current deck,
    rendered for that case's device with the current factor defaults (as a run would). Returns
    the options, latest batch first, and how many saved checkpoints did not match because the deck
    changed before them.
    """
    runs = runs or RUNS
    defaults = factors(deck)
    masked = uses_masks(deck)
    environment = tcad_paths.suprem_environment()
    keys = sorted((key for key, batch in batches.items()
                   if batch.get("engine") == "SUPREM4"
                   and Path(batch.get("source", "")) == path), reverse=True)[:limit]
    options, skipped, rendered, layouts = {}, 0, {}, {}
    for key in keys:
        batch = batches[key]
        layout = Path(batch["layout"]) if batch.get("layout") else None
        for case in batch["cases"]:
            if key in busy and case.get("status") in {"Queued", "Running"} and not case.get("process_completed"):
                continue
            device = case["values"].get("device")
            if masked != (device is not None) or (masked and layout is None):
                continue
            values = {**defaults, **({"device": device} if masked else {})}
            batch_folder = batch_dirs[key] if batch_dirs and key in batch_dirs else runs / key
            saved = deck_points.checkpoints(batch_folder / case["name"] / batch["deck"])
            if not saved:
                continue
            identity = (str(layout), device)
            if identity not in rendered:
                try:
                    rendered[identity] = render_case(deck, values, layout, layouts)[0]
                except (OSError, ValueError, KeyError) as error:
                    rendered[identity] = error
            text = rendered[identity]
            for checkpoint in saved:
                point = None if isinstance(text, Exception) else deck_points.restart_point(text, checkpoint)
                if point is None:
                    skipped += 1
                    continue
                option = options.setdefault((key, checkpoint.path.name, point.last), RestartOption(
                    key, batch["created"].replace("T", " ")[:16], checkpoint.path.name, point.last,
                    point.text, len(batch["cases"]), (batch.get("env") or {}) != environment))
                if any(values == other for other, _, _ in option.cases):
                    continue
                option.cases.append((values, f"{key}/{case['name']}", checkpoint))
                if not option.problem:
                    try:
                        deck_points.restart_deck(text, point, "")
                    except ValueError as error:
                        option.problem = str(error)
    return list(options.values()), skipped


def restart_cut(deck_name: str, cases: list, *, stop: int | None = None, checkpoint: str | None = None):
    """The prepare_batch cut that turns case i into a restart from cases[i] = (values, "batch/case", checkpoint).

    `deck_name` is the case deck's file name in the new batch (the full deck is kept beside it).
    When `stop` is given, the restarted deck stops after editor line `stop` and saves `checkpoint`.
    """
    def cut(index, values, rendered, case_dir):
        _, case, saved = cases[index]
        point = deck_points.restart_point(rendered, saved)
        if point is None:
            raise ValueError("The deck changed before the checkpoint. Open Restart from checkpoint again.")
        if not deck_points.complete_structure(saved.path):
            raise ValueError(f"The checkpoint is missing or incomplete: {saved.path}")
        note = f"Restart after deck line {point.last} from {case}/{saved.path.name}"
        if stop is not None:
            note += f" to line {stop}"
        run, full = deck_points.restart_deck(rendered, point, note, stop=stop, checkpoint=checkpoint)
        shutil.copy2(saved.path, case_dir / deck_points.RESTART_FILE)
        deck_points.full_deck(case_dir / deck_name).write_text(full, encoding="utf-8")
        return run
    return cut


def artifact_paths(case_dir: Path, batch: dict) -> list[Path]:
    """A case's output files in the order they were written (modification time, then name)."""
    excluded = {batch["deck"], "run.log", *batch["inputs"]}
    found = []
    for path in case_dir.rglob("*"):
        relative = path.relative_to(case_dir)
        if (path.suffix.lower() in ARTIFACTS or path.name in REPORT_FILES) and str(relative) not in excluded:
            try:
                if path.is_file():
                    found.append((path.stat().st_mtime_ns, relative))
            except OSError:   # removed while listing (a running case)
                pass
    return [relative for _, relative in sorted(found)]


def has_failure(log: Path) -> bool:
    with log.open(encoding="utf-8", errors="replace") as stream:
        return any(FAILURE.search(line) and not MPI_WARNING.search(line) for line in stream)


class Job:
    """Run one case at a time, with status persisted after each transition."""

    def __init__(self, folder: Path, batch: dict):
        self.folder = folder
        self.batch = batch
        self.index = 0
        self.process = None
        self.started = None
        self.stop_time = None
        self.guard = None
        self.guard_reason = None

    @property
    def done(self):
        return self.index == len(self.batch["cases"])

    def tick(self):
        if self.done:
            return False
        case = self.batch["cases"][self.index]
        directory = self.folder / case["name"]
        log = directory / "run.log"

        if self.process is not None:
            code = self.process.poll()
            if code is None:
                if self.stop_time is not None and time.monotonic() - self.stop_time >= 2:
                    self.terminate(signal.SIGKILL)
                elif self.guard is not None and self.guard_reason is None:
                    self.guard_reason = self.guard.check()
                    if self.guard_reason:   # stopped by the run limits: recorded as a failed case
                        (directory / "run.log.watchdog").write_text(self.guard_reason + "\n", encoding="utf-8")
                        self.terminate(signal.SIGTERM)
                        self.guard_kill = time.monotonic()
                elif self.guard_reason and time.monotonic() - self.guard_kill >= 5:
                    self.terminate(signal.SIGKILL)
                return False
            case.update(returncode=code, elapsed=round(time.monotonic() - self.started, 2))
            if self.stop_time is not None:
                case["status"] = "Canceled"
            elif self.guard_reason:
                case.update(status="Failed", error=f"Stopped by the run limits: {self.guard_reason}")
            else:
                try:
                    case["status"] = "Failed" if code or has_failure(log) else "Completed"
                except OSError as error:
                    case.update(status="Failed", error=str(error))
                if self.batch["engine"] == "Genius":
                    try:
                        warnings = collect_measurements(directory, directory / self.batch["deck"], case["status"])
                        if warnings:
                            case["measurement_warnings"] = warnings
                    except OSError as error:
                        case["measurement_warnings"] = [str(error)]
            self.process = None
            self.guard = self.guard_reason = None
            self.index = len(self.batch["cases"]) if self.stop_time is not None else self.index + 1
        else:
            binary = self.batch["binary"]
            stdbuf = shutil.which("stdbuf")
            command = [stdbuf, "-oL", "-eL", binary] if stdbuf else [binary]
            env = os.environ.copy()
            env.update(self.batch.get("env") or {})
            if self.batch["engine"] == "Genius":
                launcher = self.batch.get("launcher") or []
                if launcher:
                    command = ([stdbuf, "-oL", "-eL"] if stdbuf else []) + launcher + [binary]
                command.extend(["-i", self.batch["deck"]])
                env["GENIUS_DIR"] = self.batch["genius_home"]
                env.pop("DISPLAY", None)
                env.setdefault("HWLOC_COMPONENTS", "-gl")
                env.setdefault("OMP_NUM_THREADS", "1")
                env.setdefault("OPENBLAS_NUM_THREADS", "1")   # one BLAS thread per MPI rank
                env["OMPI_MCA_orte_tmpdir_base"] = str(directory)
            elif self.batch["engine"] == "SUPREM4":
                env.setdefault("OMP_WAIT_POLICY", "passive")
                env.setdefault("OPENBLAS_NUM_THREADS", "1")
            try:
                with log.open("wb") as output, (directory / self.batch["deck"]).open("rb") as deck:
                    self.process = subprocess.Popen(
                        command, cwd=directory, env=env, start_new_session=True,
                        stdin=deck if self.batch["engine"] == "SUPREM4" else subprocess.DEVNULL,
                        stdout=output, stderr=subprocess.STDOUT,
                    )
                case["status"] = "Running"
                self.started = time.monotonic()
                if self.batch["engine"] == "SUPREM4":
                    self.guard = RunGuard(log, tcad_paths.load_settings().get("run_limits"))
            except OSError as error:
                case.update(status="Failed", error=str(error))
                self.index += 1
        save_batch(self.folder, self.batch)
        return True

    def terminate(self, sig):
        try:
            os.killpg(self.process.pid, sig)
        except ProcessLookupError:
            pass

    def cancel(self):
        if self.done or self.stop_time is not None:
            return
        self.stop_time = time.monotonic()
        if self.process is not None:
            self.terminate(signal.SIGTERM)
        for case in self.batch["cases"][self.index + (self.process is not None):]:
            case["status"] = "Canceled"
        if self.process is None:
            self.index = len(self.batch["cases"])
        save_batch(self.folder, self.batch)
