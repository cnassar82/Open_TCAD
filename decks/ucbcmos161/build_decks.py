#!/usr/bin/env python3
"""Generate the NMOS/PMOS process cuts of the UC Berkeley 0.35 um CMOS baseline run CMOS161.

Source: A. Horvath, S. Parsa, H.-Y. Wong, "0.35 um CMOS process on six-inch wafers, Baseline
Report IV", UCB/ERL M05/15 (2005), process_flows/UCB/baselinerptIV.pdf:
- Appendix B: run sheet (Microlab CMOS process 8.1), steps "App. B n" below;
- Table 3 / Table 4: implants and dose splits; this deck is the simulated target group
  (wafers 1-3: n-well 1e13, NMOS Vt BF2 4e12, PMOS Vt P 2e12), the group of Table 8;
- Appendix C: their TSUPREM4 deck, used for the mask coordinates (0.4 um gate) and as the
  reference simulation (Figs. 6-9, 11-12).  Where the deck and the run sheet differ, the run
  sheet is followed and the difference is noted.

The cut (um), their NMOS half (x > 0) shifted by -0.55 um; the PMOS cut is its mirror image:
    field 0-1.5 | active 1.5-7.05 (source contact 2.15-3.35, gate 4.05-4.45, drain contact
    5.15-6.35) | field 7.05-8.55
Each device lies in its own well (twin well).  The CMOS180 deck generator (decks/ucbcmos180)
supplies the step helpers (furnaces, HF dips, implants).
"""
import os as _os
import sys as _sys
from pathlib import Path as _Path
_HERE = _Path(__file__).resolve().parent
_sys.path[:0] = [str(_HERE), str(_HERE.parent), str(_HERE.parent / 'ucbcmos180'), str(_HERE.parent / 'common')]
import argparse  # noqa: E402
import json  # noqa: E402
from pathlib import Path  # noqa: E402
from textwrap import dedent  # noqa: E402
import importlib.util  # noqa: E402

# the CMOS180 generator, loaded under its own name (both folders have a build_decks.py)
_spec = importlib.util.spec_from_file_location('ucbcmos180_build', _HERE.parent / 'ucbcmos180' / 'build_decks.py')
c180 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(c180)

HERE = _HERE
# this folder's report notes, by path (the CMOS180 module puts its own folder first on sys.path)
_nspec = importlib.util.spec_from_file_location('ucbcmos161_notes', _HERE / 'report_notes.py')
_notes = importlib.util.module_from_spec(_nspec)
_nspec.loader.exec_module(_notes)
CHECKPOINTS = ['initial', 'wells', 'pad_nitride', 'active', 'field_implant', 'locos', 'nitride_strip',
               'screen_oxide', 'threshold', 'gate_oxide', 'gate', 'ldd', 'spacers', 'source_drain', 'rta',
               'silicide']

# App. B 0: 36-63 ohm-cm p-type <100> (2.1-3.7e14 B); 3e14 as their TSUPREM4 deck
SUBSTRATE_BORON = 3e14
W = 8.55
FIELD = [(0.0, 1.5), (7.05, 8.55)]        # their active 2.05-7.6, shifted
GATE = (4.05, 4.45)                        # 0.4 um drawn (their 4.6-5.0)
# CMOS161_GATE_L (um, experiments: Vt vs L, Fig. 18): the gate centred on the same point; up to ~1.3 um the
# spacers stay clear of the contact holes
if _os.environ.get('CMOS161_GATE_L'):
    _L = float(_os.environ['CMOS161_GATE_L']); GATE = (round(4.25 - _L / 2, 4), round(4.25 + _L / 2, 4))
CONTACTS = [(2.15, 3.35), (5.15, 6.35)]    # 1.2 um holes (their 2.7-3.9, 5.7-6.9; rule E.1): not etched,
                                           # the flow stops at the silicide (MEDICI electrode positions)
# Long gates (L > 1.3 um, Fig. 18 goes to 2 um, 2026-12-02): the left side stays as at L = 1.3 (gate from 3.6),
# the drain contact, the right field and the domain move right by L - 1.3, so the spacers keep their clearance
if _os.environ.get('CMOS161_GATE_L') and float(_os.environ['CMOS161_GATE_L']) > 1.3:
    _ext = round(float(_os.environ['CMOS161_GATE_L']) - 1.3, 4)
    GATE = (3.6, round(3.6 + float(_os.environ['CMOS161_GATE_L']), 4))
    CONTACTS = [CONTACTS[0], (round(CONTACTS[1][0] + _ext, 4), round(CONTACTS[1][1] + _ext, 4))]
    FIELD = [FIELD[0], (round(FIELD[1][0] + _ext, 4), round(FIELD[1][1] + _ext, 4))]
    W = round(W + _ext, 4)
# Gate oxide: the run sheet's 850 C 30 min dry grows ~65 A here (their TSUPREM4: 67 A, measured
# 80 A, so they deposited 14 A).  Measured Tox 8.0 nm (Table 8, Fig. 10 C-V): 40.0 min at 850 C
# grows 8.00 nm (with calibrated OED theta.0=0.35).
GATE_OX_MIN = 40.0
# experiments: CMOS161_GATE_OX_MIN overrides it; CMOS161_OXIDATION=massoud adds the Massoud dry-oxidation
# model (suprem4/data/models/oxidation_massoud1985.mod) with its 15 A chemical start oxide
if _os.environ.get('CMOS161_GATE_OX_MIN'):
    GATE_OX_MIN = float(_os.environ['CMOS161_GATE_OX_MIN'])
# Calibrated model set: decks/common/models.py (method, segregation, activation kinetics, act.poly).
# CMOS161 is its calibration process (2026-11-30, suprem4/doc/ucb_cmos161_benchmark.md).
# Environment overrides for experiments: CMOS161_METHOD=fermi, CMOS161_MODELS=none,
# CMOS161_POLY_ACT="phosphorus=2e19,boron=1e19", CMOS161_EXTRA="card;card".
import models as _models  # noqa: E402
METHOD = _models.METHOD
SPLIT = {'nwell_p': 1e13, 'nmos_vt_bf2': 4e12, 'pmos_vt_p': 2e12}   # Table 4, wafers 1-3
import os as _os
# CMOS161_NWELL_DOSE: n-well P dose override (e.g. calibrated to the measured well sheet resistance, Table 8)
SPLIT['nwell_p'] = float(_os.environ.get('CMOS161_NWELL_DOSE', SPLIT['nwell_p']))


# C-V layout (Fig. 10, W/L = 100/100 um): the middle of a large gate is one-dimensional, so the cut is
# a narrow, all-active, all-gate column; it sees every process step of the transistor (the LOCOS
# furnace under the nitride, the N+ implant and RTA into the poly)
CV_W = 1.0


class Deck(c180.Deck):
    def __init__(self, device, layout='transistor'):
        assert layout in ('transistor', 'cv', 'sd')
        self.device = device   # set before the base constructor: note() is overridden
        self.layout = layout
        self.notes = {}
        self.n2_cap = False     # bare-Si well drive-in ramp with calibrated P Si/gas Trn.0=0.60 (Option A)
        super().__init__(device, 'locos')
        self.lines = [f'# UCB 0.35 um CMOS baseline run CMOS161 (UCB/ERL M05/15): {device.upper()} '
                      + {'transistor': 'cut.', 'cv': 'C-V column (middle of a 100 x 100 um gate).',
                         'sd': 'source/drain column (no gate: LDD + S/D + RTA + silicide).'}[layout],
                      '# Source: process_flows/UCB/baselinerptIV.pdf, App. B run sheet; masks from the App. C TSUPREM4 deck.',
                      '# 0.4 um drawn gate (Table 8 devices W/L = 2.5/0.4); split group wafers 1-3.']
        self.notes = _notes.NOTES if layout == 'transistor' else {}
        if self.notes:
            self.note(self.notes['title'])
        import os
        # diffusion model: two.dim (calibrated); CMOS161_METHOD=fermi / full.cpl for experiments
        dm = os.environ.get('CMOS161_METHOD', METHOD)
        self.add('option quiet',
                 f'method {dm} viscous oxide.rel=1e-2 grid.oxide=0.02',
                 'phosphorus oxide Dix.0=7.23 Dix.E=4.44')
        import os
        act = {}
        for item in filter(None, os.environ.get('CMOS161_POLY_ACT', '').split(',')):
            k, v = item.split('=')
            act[k.strip()] = float(v)
        if os.environ.get('CMOS161_MODELS', '') != 'none':
            self.add(*_models.model_cards(act))
        if os.environ.get('CMOS161_OXIDATION', '') == 'massoud':
            mod = _HERE.parents[1] / 'suprem4/data/models/oxidation_massoud1985.mod'
            self.add('# dry oxidation: Massoud et al. 1985 (oxidation_massoud1985.mod)',
                     *[l for l in mod.read_text().splitlines() if l.strip() and not l.startswith('#')])
            self.dry_start_oxide = True
        # extra model cards for experiments: CMOS161_EXTRA="boron silicon /oxide Seg.0=546;..." (later cards win)
        for line in filter(None, (x.strip() for x in os.environ.get('CMOS161_EXTRA', '').split(';'))):
            self.add(f'# experiment: {line}', line)

    def note(self, text):
        if self.device == 'nmos':
            self.add(*[f'#| {line}' if line else '#|' for line in dedent(text).strip('\n').splitlines()])

    def implant(self, ion, dose, energy, src, **kw):
        # CMOS161_SAVE_PRE_IMPLANT=1: the structure right before every implant (pre_implant_<n>_<ion>.str),
        # to check the screening layers against the run sheet (2026-12-02); off by default
        if _os.environ.get('CMOS161_SAVE_PRE_IMPLANT'):
            self._n_impl = getattr(self, '_n_impl', 0) + 1
            self.add(f'structure outfile=pre_implant_{self._n_impl}_{ion}.str')
        super().implant(ion, dose, energy, src, **kw)

    def checkpoint(self, name):
        self.add(f'structure outfile={name}.str')
        if name in self.notes:
            self.note(self.notes[name])

    def build(self):
        nmos = self.device == 'nmos'
        cv = self.layout in ('cv', 'sd')   # one-dimensional columns
        xlines = [(0, .25, 'left'), (CV_W, .25, 'right')] if cv else \
            [(0, .1, 'left'), (FIELD[0][1], .05, ''), (GATE[0], .02, ''), (GATE[1], .02, ''), (FIELD[1][0], .05, ''), (W, .1, 'right')]
        for x, s, tag in xlines:
            self.add(f'line x loc={x:g} spac={s:g}' + (f' tag={tag}' if tag else ''))
        for y, s, tag in [(0, .01, 'top'), (.3, .03, ''), (1.6, .08, ''), (4, .4, ''), (10, 1.5, 'bottom')]:
            self.add(f'line y loc={y:g} spac={s:g}' + (f' tag={tag}' if tag else ''))
        self.add('region silicon xlo=left xhi=right ylo=top yhi=bottom',
                 'boundary exposed xlo=left xhi=right ylo=top yhi=top',
                 'boundary backside xlo=left xhi=right ylo=bottom yhi=bottom',
                 f'initialize boron conc={SUBSTRATE_BORON:g} orient=100')
        self.checkpoint('initial')

        # ---- initial oxide and zero layer (App. B 1-2; not in their deck)
        self.furnace('App. B 1.3: initial oxidation 250 A (950 C 30 min dry, 20 min N2)',
                     [(30, 950, 'dryo2'), (20, 950, 'nitrogen')])
        self.hf('App. B 3.2: 25:1 HF until dewet', 0.03)

        # ---- wells (App. B 3-13)
        self.pad_nitride('App. B 3', 0.18)
        if nmos:
            self.add('# App. B 4-5: N-well photo; the p-well cut stays under nitride + resist',
                     'deposit photoresist thick=0.9 divisions=4')
        else:
            self.add('# App. B 4-5: N-well photo, nitride etch', 'etch nitride all')
        self.implant('phosphorus', SPLIT['nwell_p'], 150, 'App. B 6: n-well implant (Table 3: 150 keV, 1e13 for wafers 1-5)')
        if nmos:
            self.add('etch photoresist all')
        self.add('# App. B 7: nitride removal (hot phosphoric)', 'etch nitride all')
        self.hf('App. B 7.3: pad oxide, 5:1 BHF until dewet', 0.03)
        self.pad_nitride('App. B 8', 0.18)
        if nmos:
            self.add('# App. B 9-10: P-well photo, nitride etch', 'etch nitride all')
        else:
            self.add('# App. B 9-10: P-well photo; the n-well cut stays under nitride + resist',
                     'deposit photoresist thick=0.9 divisions=4')
        self.implant('boron', 5e12, 60, 'App. B 11: p-well implant (60 keV, 5e12)')
        if not nmos:
            self.add('etch photoresist all')
        self.add('# App. B 12: nitride removal', 'etch nitride all')
        self.hf('App. B 12.3: pad oxide, 5:1 BHF until dewet', 0.03)
        # 60 min ramp 750 -> 1100 C: four 15 min steps at the segment mid temperatures (SUPREM-IV
        # has no ramp); their deck: diffusion time=60 temp=750 t.final=1100 inert
        self.furnace('App. B 13.3: well drive-in 1100 C 150 min dry O2 + 15 min N2, after a 60 min ramp from 750 C',
                     [(15, 794, 'nitrogen'), (15, 881, 'nitrogen'), (15, 969, 'nitrogen'), (15, 1056, 'nitrogen'),
                      (150, 1100, 'dryo2'), (15, 1100, 'nitrogen')])
        self.hf('App. B 13.4: drive-in oxide, 5:1 BHF until dewet', 0.25)
        self.checkpoint('wells')

        # ---- LOCOS (App. B 14-20)
        self.pad_nitride('App. B 14', 0.18)
        self.checkpoint('pad_nitride')
        self.add('# App. B 15-16: ACTV photo, nitride etch over the field' + (' (none in the C-V column)' if cv else ''))
        for lo, hi in ([] if cv else FIELD):
            self.cut('nitride', lo - (0.5 if lo == 0 else 0), hi + (0.5 if hi == W else 0))
        self.checkpoint('active')
        if nmos and not cv:
            self.add('# App. B 17: PFIELD photo (inverse of NWELL + ACT): resist over the active area')
            self.resist([(lo - (0.5 if lo == 0 else 0), hi + (0.5 if hi == W else 0)) for lo, hi in FIELD])
            self.implant('boron', 2e13, 80, 'App. B 18: p-well field implant (80 keV, 2e13)')
            self.add('etch photoresist all')
        self.checkpoint('field_implant')
        self.furnace('App. B 19.3: LOCOS, target 550 nm (1000 C 2 h wet, 20 min N2; their deck: measured 520 nm)',
                     [(120, 1000, 'weto2'), (20, 1000, 'nitrogen')])
        self.checkpoint('locos')
        self.hf('App. B 20: 10:1 HF 60 s (oxide skin on the nitride)', 0.023)
        self.add('# App. B 20: nitride removal (hot phosphoric, 3-4 h)', 'etch nitride all')
        self.hf('App. B 20: pad oxide, 5:1 BHF until dewet', 0.03)
        self.checkpoint('nitride_strip')
        self.back_end()
        text = '\n'.join(self.lines) + '\n'
        # text substitutions for experiments: CMOS161_REPLACE="old=>new;old2=>new2"
        import os
        rules = [r.split('=>') for r in filter(None, os.environ.get('CMOS161_REPLACE', '').split(';'))]
        if rules:   # rules for other devices / layouts may not apply; at least one must
            assert any(o in text for o, _ in rules), f'CMOS161_REPLACE: no rule applies to this deck'
            for old_s, new_s in rules:
                text = text.replace(old_s, new_s)
        return text

    def back_end(self):
        """App. B 21-49"""
        nmos = self.device == 'nmos'
        self.furnace('App. B 21.3: sacrificial oxide 250 A (900 C 40 min dry, no N2)', [(40, 900, 'dryo2')])
        self.hf('App. B 22.2: 25:1 HF until dewet (sacrificial oxide)', 0.03)
        # Screen oxide: run sheet 900 C 40 min grows ~142 A here (UCB TSUPREM4: 130 A vs measured 200 A);
        # 67 min grows the measured 200 A (19.9-20.3 nm) cleanly without a deposited make-up layer.
        scr = float(_os.environ.get('CMOS161_SCREEN_OX_MIN', '67') or 67)
        self.furnace(f'App. B 22.3: screen oxide 250 A (900 C 40 min dry, 15 min N2; {scr:g} min here)',
                     [(scr, 900, 'dryo2'), (15, 900, 'nitrogen')])
        # The run sheet's 900 C 40 min grows ~142 A here; UCB's TSUPREM4 deck (App. C): "simulated 130A
        # measured 200A", so they deposited 60 A.  Experiment: CMOS161_SCREEN_MAKEUP=<um> deposits the
        # make-up (0.0058 reaches the measured 200 A); off by default until validated (m52).  The deposited
        # layer on the grown oxide broke the geometry core's isotropic HF etch on the PMOS (m53 etch_repro):
        # prefer CMOS161_SCREEN_OX_MIN.
        makeup = float(_os.environ.get('CMOS161_SCREEN_MAKEUP', '0') or 0)
        if makeup > 0:
            self.add(f'# screen oxide make-up to the measured 200 A (UCB App. C deposits 60 A)',
                     f'deposit oxide thick={makeup:g} divisions=2')
        self.checkpoint('screen_oxide')
        if nmos:
            self.implant('bf2', SPLIT['nmos_vt_bf2'], 50, 'App. B 24: NMOS Vt implant (BF2 50 keV, 4e12 for wafers 1-3)')
        else:
            self.implant('phosphorus', SPLIT['pmos_vt_p'], 30, 'App. B 26: PMOS Vt implant (P 30 keV, 2e12 for wafers 1-5)')
        self.checkpoint('threshold')

        self.hf('App. B 27.2: 25:1 HF until dewet (screen oxide)', 0.03)
        self.furnace(f'App. B 27.3: gate oxide, target 8 nm (run sheet 850 C 30 min dry; {GATE_OX_MIN:g} min here '
                     'to grow the measured 8 nm, Table 8), 900 C 30 min N2',
                     [(GATE_OX_MIN, 850, 'dryo2'), (30, 900, 'nitrogen')])
        self.checkpoint('gate_oxide')
        self.add('# App. B 27.4: 250 nm undoped poly (610 C)', 'deposit poly thick=0.25 divisions=10')
        if self.layout == 'sd':
            self.add('# App. B 28-29: POLY photo: the source/drain column has no gate', 'etch poly all')
        elif self.layout == 'cv':
            self.add('# App. B 28-29: POLY photo: the C-V column is all gate')
        else:
            self.add('# App. B 28-29: POLY photo, poly etch (0.4 um gate)')
            self.cut('poly', -0.5, GATE[0])
            self.cut('poly', GATE[1], W + 0.5)
        self.checkpoint('gate')

        if nmos:
            for rot in (0, 180):
                self.implant('arsenic', 5e13, 30, f'App. B 33: N-LDD, 7 deg tilt at {rot} deg', rotation=rot)
        else:
            for rot in (0, 180):
                self.implant('bf2', 5e13, 10, f'App. B 31: P-LDD, 7 deg tilt at {rot} deg', rotation=rot)
        self.add('regrid decades=0.5 hmin=0.005')   # junction resolution, as decks/ucbcmos180
        self.checkpoint('ldd')
        # run sheet: 4000-4500 A TEOS for a 3000 A spacer (their deck: 0.30 um deposit and etch)
        self.add('# App. B 34.2: 4250 A TEOS spacer oxide (target 4000-4500 A)', 'deposit oxide thick=0.425 divisions=8')
        self.furnace('App. B 34.3: TEOS anneal 900 C 30 min', [(30, 900, 'nitrogen')])
        self.add('# App. B 35: spacer etch to endpoint on gate oxide (leaves ~8 nm gate ox as S/D implant screen)',
                 'etch oxide dry thick=0.425')
        self.checkpoint('spacers')

        if nmos:
            self.implant('phosphorus', 3e15, 40, 'App. B 39: N+ gate and S/D (P 40 keV, 3e15)')
        else:
            self.implant('boron', 3e15, 20, 'App. B 37: P+ gate and S/D (B 20 keV, 3e15)')
        self.checkpoint('source_drain')
        self.furnace('App. B 41.3: RTA 900 C 10 s, 1050 C 5 s in N2', [(10 / 60, 900, 'nitrogen'), (5 / 60, 1050, 'nitrogen')])
        self.checkpoint('rta')

        self.add('# App. B 42.1: pre-Ti oxide clear (8 nm gate ox + sputter etch off S/D silicon)', 'etch oxide dry thick=0.010')
        self.add('# App. B 42.2: 300 A Ti', 'deposit titanium thick=0.03 divisions=3')
        self.furnace('App. B 42.3: RTA 650 C 15 s in N2', [(0.25, 650, 'nitrogen')])
        self.add('# App. B 42.4: unreacted Ti / TiN off in piranha', 'etch titanium all')
        self.checkpoint('silicide')

        # End of the simulated flow.  App. B 43-49 (PSG + 900 C 10 s densification, contacts, Al,
        # 400 C sinter) are left out: the densification moves dopants ~1 nm, and the device export
        # contacts the source/drain silicide directly, as UCB's MEDICI contacted the silicon (their
        # TSUPREM4 deck stopped after the contact etch).
        self.add('# App. B 43-49 (PSG, contacts, metal 1, sinter): not simulated')
        self.add('quit')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path, default=HERE)
    a = p.parse_args()
    for dev in ('nmos', 'pmos'):
        (a.output / f'{dev}.in').write_text(Deck(dev).build())
        (a.output / f'{dev}_cv.in').write_text(Deck(dev, 'cv').build())
        (a.output / f'{dev}_sd.in').write_text(Deck(dev, 'sd').build())
    meta = {'source': 'process_flows/UCB/baselinerptIV.pdf (CMOS161, App. B; masks from App. C)',
            'gate_length_um': round(GATE[1] - GATE[0], 3), 'width_um': W, 'field': FIELD, 'contacts': CONTACTS,
            'split': SPLIT, 'checkpoints': CHECKPOINTS}
    (a.output / 'process.json').write_text(json.dumps(meta, indent=1) + '\n')
    print('wrote', *(a.output / f'{d}.in' for d in ('nmos', 'pmos', 'nmos_cv', 'pmos_cv', 'nmos_sd', 'pmos_sd')))


if __name__ == '__main__':
    main()
