"""Where the Wafer Fab finds its simulators, data files and run folders.

Each item is looked up in this order:

1. an environment variable (for tests and expert use; users never need one),
2. the user's settings, written by the Wafer Fab's Settings dialog
   (``$XDG_CONFIG_HOME/open-tcad/settings.json``),
3. an installed tree: ``PREFIX/bin`` beside ``PREFIX/share/open-tcad`` (and
   ``PREFIX/share/open-tcad/install.json`` written by ``install.sh``),
4. this source checkout (``suprem4/build/latest``, ``Genius-TCAD-Open/build/install``).

Nothing here hard-codes a user's home directory, so the same code works in a
checkout, an ``install.sh`` prefix and the Docker image.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
"""The source checkout, or ``PREFIX/share/open-tcad`` when installed."""

INSTALLED = ROOT.parent.name == "share" and (ROOT.parent.parent / "bin").is_dir()
PREFIX = ROOT.parent.parent if INSTALLED else None


def _xdg(variable: str, fallback: str) -> Path:
    value = os.environ.get(variable)
    return Path(value) if value else Path.home() / fallback


CONFIG_DIR = _xdg("XDG_CONFIG_HOME", ".config") / "open-tcad"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
INSTALL_CONFIG_FILE = ROOT / "install.json"


def load_install_config() -> dict:
    """Install-time defaults written by install.sh (e.g. projects directory), or {}."""
    try:
        data = json.loads(INSTALL_CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load_settings() -> dict:
    """The saved user settings, or {} when none are saved or the file is unreadable."""
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings(settings: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    temporary = SETTINGS_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(settings, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(SETTINGS_FILE)


def _first(env: str, key: str, candidates) -> Path | None:
    """The environment value, the saved setting, else the first existing candidate."""
    if os.environ.get(env):
        return Path(os.environ[env]).expanduser().absolute()
    saved = load_settings().get(key)
    if saved:
        return Path(saved).expanduser().absolute()
    for candidate in candidates:
        if candidate.exists():
            return candidate.absolute()
    return None


def suprem4() -> Path:
    """The SUPREM-IV launcher (it sets the key, model and implant data files itself)."""
    candidates = []
    if PREFIX:
        candidates.append(PREFIX / "bin/suprem4")
    candidates += [ROOT / "suprem4/bin/suprem4", ROOT / "suprem4/tools/launch_suprem4.sh"]
    found = _first("TCAD_SUPREM4", "suprem4", candidates)
    return found or candidates[-1].absolute()


def suprem_key() -> Path:
    """The compiled command catalog (suprem.uk) that matches the SUPREM-IV in use."""
    for variable in ("SUP4KEYFILE", "KEYFILE"):
        if os.environ.get("TCAD_SUPREM4") and os.environ.get(variable):
            return Path(os.environ[variable])
    build = os.environ.get("SUPREM4_BUILD")
    if build:
        path = Path(build) if Path(build).is_absolute() else ROOT / "suprem4" / build
        if (path / "data/suprem.uk").is_file():
            return path / "data/suprem.uk"
    for candidate in (ROOT / "suprem4/data/suprem.uk" if INSTALLED else None,
                      ROOT / "suprem4/build/latest/data/suprem.uk",
                      ROOT / "suprem4/data/suprem.uk"):
        if candidate and candidate.is_file():
            return candidate
    return ROOT / "suprem4/data/suprem.uk"


def genius() -> tuple[Path, Path]:
    """The Genius executable and its GENIUS_DIR (the folder holding lib/ and its data)."""
    candidates = []
    if PREFIX:
        candidates.append(PREFIX / "lib/genius/bin/genius.LINUX")
    # A checkout's own build, as install.sh makes it (see CONTRIBUTING.md): waf install into the
    # ignored Genius-TCAD-Open/build/install. No other fallback: a stale binary would run silently.
    candidates.append(ROOT / "Genius-TCAD-Open/build/install/bin/genius.LINUX")
    binary = _first("TCAD_GENIUS", "genius", candidates) or candidates[0].absolute()
    home = Path(os.environ.get("TCAD_GENIUS_DIR") or load_settings().get("genius_dir")
                or binary.parent.parent).expanduser().absolute()
    return binary, home


def fab_slots() -> int:
    """CPU cores the Wafer Fab's runs use at once, for all decks together: Settings "fab_slots", default the
    CPU count. A SUPREM-IV run takes one, a Genius test genius_cores(). Each design's workers limits its own deck."""
    try:
        value = int(load_settings().get("fab_slots") or os.cpu_count() or 2)
    except (TypeError, ValueError):
        value = os.cpu_count() or 2
    return max(1, min(value, 256))


def fab_slots_3d() -> int:
    """3D jobs (process3d runs, and Genius tests of 2.5D and 3D wafers) at once, for all decks together:
    Settings "fab_slots_3d", default 1 (one job can need several cores and a few GB)."""
    try:
        value = int(load_settings().get("fab_slots_3d") or 1)
    except (TypeError, ValueError):
        value = 1
    return max(1, min(value, 64))


def set_fab_slots_3d(value: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 64:
        raise ValueError("The number of 3D jobs at once must be a whole number from 1 to 64.")
    save_settings({**load_settings(), "fab_slots_3d": value})
    return value


def set_fab_slots(value: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 256:
        raise ValueError("The number of CPU cores for all decks must be a whole number from 1 to 256.")
    save_settings({**load_settings(), "fab_slots": value})
    return value


def genius_cores() -> int:
    """CPU cores (MPI processes) one Genius run uses: Settings "genius_cores", TCAD_GENIUS_CORES overrides.

    1 (the default) runs Genius directly. More splits each run's mesh over that many processes; on a
    laptop the sparse solves are limited by memory bandwidth, so 2 gives about 1.2-1.4x on a large 3D
    device and small 2D devices gain nothing."""
    value = os.environ.get("TCAD_GENIUS_CORES") or load_settings().get("genius_cores") or 1
    try:
        cores = int(value)
    except (TypeError, ValueError):
        return 1
    return max(1, min(cores, os.cpu_count() or 1))


def set_genius_cores(value: int) -> int:
    """Persist the number of CPU cores (MPI processes) each Genius run uses."""
    limit = os.cpu_count() or 1
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= limit:
        raise ValueError(f"Genius CPU cores must be a whole number from 1 to {limit}.")
    save_settings({**load_settings(), "genius_cores": value})
    return value


def genius_launcher(cores: int) -> list[str]:
    """The command prefix that starts one Genius run on `cores` MPI processes ([] for one process).

    Processes are not pinned to cores (--bind-to none): several Genius runs may share the machine.
    Raises ValueError when mpirun is missing."""
    if cores <= 1:
        return []
    import shutil
    mpirun = shutil.which("mpirun")
    if not mpirun:
        raise ValueError(f"Genius is set to use {cores} CPU cores, but mpirun was not found. "
                         "Install Open MPI or set Genius CPU cores to 1 in Settings.")
    command = [mpirun, "-np", str(cores)]
    if "openmpi" in os.path.realpath(mpirun) or "openmpi" in Path(mpirun).name:
        # more processes than physical cores is allowed (hyperthreads), and no pinning
        command += ["--oversubscribe", "--bind-to", "none"]
    return command


def projects_dir() -> Path:
    """Persistent user projects directory (default ``~/tcad_projects``).

    Survives reinstalls and version upgrades; settable at install time via
    ``install.sh --projects DIR``, in Settings, or via ``TCAD_PROJECTS``.
    """
    if os.environ.get("TCAD_PROJECTS"):
        return Path(os.environ["TCAD_PROJECTS"]).expanduser().absolute()
    saved = load_settings().get("projects")
    if saved:
        return Path(saved).expanduser().absolute()
    installed = load_install_config().get("projects")
    if installed:
        return Path(installed).expanduser().absolute()
    return (Path.home() / "tcad_projects").absolute()


def project_dir(path: Path | None) -> Path | None:
    """The project folder owning a deck file (handles ``<project>/genius/<dev>.inp``)."""
    if path is None:
        return None
    resolved = Path(path).expanduser().absolute()
    if resolved.parent.name == "genius" and (
        (resolved.parent.parent / "process.in").is_file()
        or (resolved.parent.parent / "layout").is_dir()
    ):
        return resolved.parent.parent
    return resolved.parent


def runs_override() -> Path | None:
    """Explicit global run folder override from ``TCAD_RUNS`` or Settings, else None."""
    if os.environ.get("TCAD_RUNS"):
        return Path(os.environ["TCAD_RUNS"]).expanduser().absolute()
    saved = load_settings().get("runs")
    if saved:
        return Path(saved).expanduser().absolute()
    return None


def runs_dir() -> Path:
    """Default/fallback run folder when no project folder applies (or when overridden)."""
    override = runs_override()
    if override is not None:
        return override
    return projects_dir() / "runs"


def project_runs_dir(path: Path | None = None) -> Path:
    """Where run output folders go for ``path``: ``<project>/runs`` unless globally overridden."""
    override = runs_override()
    if override is not None:
        return override
    folder = project_dir(path)
    if folder is not None and folder.is_dir() and os.access(folder, os.W_OK):
        return folder / "runs"
    return runs_dir()


def examples_dir() -> Path:
    """The shipped example projects."""
    return ROOT / "decks"


# Options the Settings dialog exposes for SUPREM-IV runs: environment name -> (label, default).
# The defaults restate src/include/suprem_options.h and launch_suprem4.sh; a saved value
# overrides them for every SUPREM-IV job the workbench starts.
SUPREM_OPTIONS = {
    "SUPREM4_MAX_POINTS": ("Mesh point limit", "25000"),
    "SUPREM4_POINT_BUDGET": ("Point budget factor", "1.5"),
    "SUPREM4_THIN_FILM_LAYERS": ("Minimum element layers across thin dielectric films", "4"),
    "SUPREM4_MIN_DIFFUSION_TEMP": ("Skip inert anneals below (°C)", "700"),
    "SUPREM4_DEVICE_GATE_OXIDE_MAX_UM": ("Device mesh: thickest gate oxide (µm)", "0.1"),
}


def save_run_settings(options: dict, limits: dict) -> None:
    """Save the SUPREM-IV options and run limits (the page's Settings dialog); an empty value keeps the default.
    Settings the dialog does not show stay as they are."""
    from run_guard import DEFAULTS, LABELS

    def checked(values, known, whole):
        out = {}
        for name, value in values.items():
            text = str(value).strip()
            if name not in known:
                raise ValueError(f"{name!r} is not a setting.")
            if not text:
                continue
            try:
                number = float(text)
            except ValueError:
                number = math.nan
            if not math.isfinite(number) or number < 0 or (name in whole and number != int(number)):
                raise ValueError(f"{known[name]}: enter a {'whole ' if name in whole else ''}number of 0 or more.")
            out[name] = str(int(number)) if name in whole else text
        return out

    options = checked(options, {name: label for name, (label, _) in SUPREM_OPTIONS.items()},
                      {"SUPREM4_MAX_POINTS", "SUPREM4_THIN_FILM_LAYERS"})
    limits = checked(limits, LABELS, {name for name, value in DEFAULTS.items() if isinstance(value, int)})
    settings = {**load_settings(), "suprem_options": options, "run_limits": limits}
    save_settings({key: value for key, value in settings.items() if value != {}})


def suprem_environment() -> dict[str, str]:
    """Saved SUPREM-IV option values to place in a job's environment (unset ones keep defaults)."""
    saved = load_settings().get("suprem_options", {})
    return {name: str(value) for name, value in saved.items()
            if name in SUPREM_OPTIONS and str(value).strip()}
