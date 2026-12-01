"""Shared helpers for the 1D validation cases (decks/validation/<case>/case.py).

Each case runs SUPREM-IV on 1D columns (one element wide: seconds per run) through
suprem4/tools/launch_suprem4.sh, so it uses build/latest unless SUPREM4_BUILD is set, and compares
with digitized literature data in <case>/reference.json.
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
LAUNCH = ROOT / 'suprem4/tools/launch_suprem4.sh'
MODEL_FILE = ROOT / 'suprem4/data/models/calibrated_2026.mod'
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem_viewer')]

COLUMN = """option quiet
line x loc=0 spac=0.1 tag=left
line x loc=0.1 spac=0.1 tag=right
{ylines}
region silicon xlo=left xhi=right ylo=top yhi=bot
boundary exposed xlo=left xhi=right ylo=top yhi=top
boundary backside xlo=left xhi=right ylo=bot yhi=bot
initialize {init} orient={orient}
"""


def column(init='boron conc=1e15', orient=100, depth=1.0, surface=0.002, bulk=0.05, extra_lines=()):
    """header of a 1D silicon column deck (x one element wide, y graded from the surface)"""
    ys = ['line y loc=0 spac=%g tag=top' % surface, *extra_lines, 'line y loc=%g spac=%g tag=bot' % (depth, bulk)]
    return COLUMN.format(ylines='\n'.join(ys), init=init, orient=orient)


def model_cards(models):
    """'default' (SUPREM-IV's own), 'calibrated' (calibrated_2026.mod) or a path to a model file"""
    if models == 'default':
        return ''
    path = MODEL_FILE if models == 'calibrated' else Path(models)
    return path.read_text() + '\n'


def run(deck, workdir, timeout=1800):
    """run one deck in workdir; returns (returncode, log text)"""
    workdir = Path(workdir); workdir.mkdir(parents=True, exist_ok=True)
    (workdir / 'case.in').write_text(deck)
    with open(workdir / 'suprem4.log', 'w') as log:
        rc = subprocess.run(['bash', str(LAUNCH), 'case.in'], cwd=workdir, stdout=log, stderr=subprocess.STDOUT,
                            timeout=timeout).returncode
    return rc, (workdir / 'suprem4.log').read_text(errors='replace')


def run_all(jobs, workers=None):
    """jobs: {name: (deck, workdir)} -> {name: (rc, log)}"""
    workers = workers or max(1, min(len(jobs), (os.cpu_count() or 2) // 2))
    with ThreadPoolExecutor(workers) as ex:
        futures = {name: ex.submit(run, deck, wd) for name, (deck, wd) in jobs.items()}
        return {name: f.result() for name, f in futures.items()}


def load(path):
    from doping import load_structure
    return load_structure(str(path))


def layer_thickness_um(path, material='SiO2', x=0.05):
    """total thickness of a material on the vertical line x (um)"""
    s = load(path); P = s.points; T = np.asarray(s.triangles); R = np.asarray(s.triangle_regions)
    ys = [P[t, 1] for t, r in zip(T, R)
          if s.regions[int(r)].material == material and P[t, 0].min() <= x <= P[t, 0].max()]
    if not ys:
        return 0.0
    y = np.concatenate(ys)
    return float(y.max() - y.min())


def profile(path, field, depth=None, x=0.05, n=2000, material='Si'):
    """(depth from the top of `material` in um, values) down the vertical line x"""
    from suprem_viewer import sample_line_profile
    s = load(path); P = s.points; T = np.asarray(s.triangles); R = np.asarray(s.triangle_regions)
    ys = np.concatenate([P[t, 1] for t, r in zip(T, R) if s.regions[int(r)].material == material])
    y0, y1 = ys.min(), ys.max() if depth is None else ys.min() + depth
    d, v = sample_line_profile(s, field, False, x, y0 + 1e-6, x, y1, n)[:2]
    return np.linspace(0, y1 - y0 - 1e-6, n), np.nan_to_num(np.asarray(v, float))
