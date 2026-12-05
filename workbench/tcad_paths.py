"""Where the workbench finds its simulators, data files and run folders.

Each item is looked up in this order:

1. an environment variable (for tests and expert use; users never need one),
2. the user's settings, written by the workbench Settings dialog
   (``$XDG_CONFIG_HOME/open-tcad/settings.json``),
3. an installed tree: ``PREFIX/bin`` beside ``PREFIX/share/open-tcad``,
4. this source checkout (``suprem4/build/latest``, ``Genius-TCAD-Open``).

Nothing here hard-codes a user's home directory, so the same code works in a
checkout, an ``install.sh`` prefix and the Docker image.
"""

from __future__ import annotations

import json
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
    candidates += [
        # A developer's locally built runtime (not part of the release tree); a checkout
        # that has one prefers it to an in-tree build that may predate the current PETSc.
        ROOT / "suprem4/experiments/rit_electrical_20261116/genius_runtime/bin/genius.LINUX",
        ROOT / "Genius-TCAD-Open/bin/genius.LINUX",
    ]
    binary = _first("TCAD_GENIUS", "genius", candidates) or candidates[0].absolute()
    home = Path(os.environ.get("TCAD_GENIUS_DIR") or load_settings().get("genius_dir")
                or binary.parent.parent).expanduser().absolute()
    return binary, home


def runs_dir() -> Path:
    """Where workbench run folders go: the checkout's tmp/ in development, else user data."""
    if os.environ.get("TCAD_RUNS"):
        return Path(os.environ["TCAD_RUNS"]).expanduser().absolute()
    saved = load_settings().get("runs")
    if saved:
        return Path(saved).expanduser().absolute()
    if INSTALLED:
        return _xdg("XDG_DATA_HOME", ".local/share") / "open-tcad/runs"
    return ROOT / "tmp/workbench"


def examples_dir() -> Path:
    """The shipped example projects."""
    return ROOT / "decks"


# Options the Settings dialog exposes for SUPREM-IV runs: environment name -> (label, default).
# The defaults restate src/include/suprem_options.h and launch_suprem4.sh; a saved value
# overrides them for every SUPREM-IV job the workbench starts.
SUPREM_OPTIONS = {
    "SUPREM4_GEOMETRY_CORE": ("Geometry core (robust mesh/geometry engine)", "1"),
    "SUPREM4_MAX_POINTS": ("Mesh point limit", "25000"),
    "SUPREM4_POINT_BUDGET": ("Point budget factor", "1.5"),
    "SUPREM4_THIN_FILM_LAYERS": ("Minimum element layers across thin dielectric films", "4"),
    "SUPREM4_MIN_DIFFUSION_TEMP": ("Skip inert anneals below (°C)", "700"),
}


def suprem_environment() -> dict[str, str]:
    """Saved SUPREM-IV option values to place in a job's environment (unset ones keep defaults)."""
    saved = load_settings().get("suprem_options", {})
    return {name: str(value) for name, value in saved.items()
            if name in SUPREM_OPTIONS and str(value).strip()}
