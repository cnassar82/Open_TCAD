"""Calibrated SUPREM model set for the Python deck builders.

The set itself is the SUPREM model file suprem4/data/models/calibrated_2026.mod (the single source:
hand-written decks 'source' it, the workbench setup wizard writes it into new decks, and the deck
builders read it here).  The same silicon physics parameters are also built into suprem4/data/modelrc.
"""
from pathlib import Path

MODEL_FILE = Path(__file__).resolve().parents[2] / 'suprem4/data/models/calibrated_2026.mod'
_CARDS = [line.strip() for line in MODEL_FILE.read_text().splitlines()
          if line.strip() and not line.lstrip().startswith('#')]
METHOD = next(c.split()[1] for c in _CARDS if c.startswith('method '))
MODEL_CARDS = [c for c in _CARDS if not c.startswith('method ') and 'act.poly=' not in c]
POLY_ACT = {c.split()[0]: float(c.split('act.poly=')[1]) for c in _CARDS if 'act.poly=' in c}


def model_cards(poly_act=None):
    """the model cards except the method (decks set it on their own method card); poly_act overrides"""
    act = dict(POLY_ACT, **(poly_act or {}))
    return ([f'# calibrated model set ({MODEL_FILE.name})'] + MODEL_CARDS +
            [card for imp, v in act.items() for card in
             (f'# poly gate activation: at most {v:g} cm-3 {imp} active in poly (grain boundaries)',
              f'{imp} poly act.poly={v:g}')])
