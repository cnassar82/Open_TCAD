"""The environment a regression test runs SUPREM-IV in.

`--binary` may be the raw executable (build/<dir>/src/suprem4: its data folder is
build/<dir>/data) or a launcher script (suprem4/bin/suprem4, PREFIX/bin/suprem4: it sets the
key, model, implant and damage files of its own build). A launcher is given none of them, so
the data always matches the executable the launcher runs.
"""
import os
from pathlib import Path

DATA_FILES = [('KEYFILE', 'suprem.uk'), ('SUP4KEYFILE', 'suprem.uk'), ('SUP4MODELRC', 'modelrc'),
              ('IMPFILE', 'sup4gs.imp'), ('SUP4IMPDATA', 'sup4gs.imp'), ('DAMFILE', 'sup4gs.dam')]


def is_launcher(binary: Path) -> bool:
    with open(binary, 'rb') as f:
        return f.read(2) == b'#!'


def suprem_env(binary: Path) -> dict:
    env = os.environ.copy()
    env.pop('SUPREM4_MAX_POINTS', None)
    if is_launcher(binary):
        for key, _ in DATA_FILES:
            env.pop(key, None)
        return env
    data = Path(binary).resolve().parent.parent / 'data'
    for key, name in DATA_FILES:
        env[key] = str(data / name)
    return env
