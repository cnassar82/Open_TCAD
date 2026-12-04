#!/usr/bin/env python3
"""Generate isolated NMOS/PMOS process cuts of the UC Berkeley 0.35 um CMOS baseline, STI and LOCOS splits.

Source: L. Petho, A. Pongracz, "0.35 um CMOS process on six-inch wafers, Baseline Report VI",
UCB/EECS-2008-168 (2008), process_flows/UCB/EECS-2008-168.pdf: run CMOS180, Appendix B
(process flow, LOCOS steps 0-18 and 24-53, the STI split steps 19-23), Table 1 (STI well and
Vt implants), Table 4 (implants; "all implant steps were done at standard 7 deg tilt").
Helper reference: A. Horvath, S. Parsa, H.-Y. Wong, UCB/ERL M05/15 (2005), Appendix C
(TSUPREM4 deck of the same process family: mask coordinates, Ti silicide sequence).
"App. B n" below is the run-sheet step.  See README.md for every assumption.

The cut, along the channel, microns (the reports have no artwork):
    STI 0-1.5 | source 1.5-5.5 | gate 5.5-5.8 | drain 5.8-9.8 | STI 9.8-11.3
- gate 0.3 um drawn: the Table 6 / Fig. 8 devices (W/L = 2.5/0.3);
- contact hole 1.5 um and metal line 3.5 um: App. D, in-house rules of the Table 6
  ("1st column") transistors;
- contact-to-gate 2.0 um: App. E (E.5); it also keeps the two 3.5 um metal lines 2.3 um
  apart (F.2 minimum 1.6 um).  Active extends 0.5 um beyond the contact (assumed);
- trench 1.5 um wide, 1.5 um deep (section 2.2).
Each device is its own cut, entirely in its well (twin well).
"""
import sys as _sys, pathlib as _pl
_sys.path.insert(0, str(_pl.Path(__file__).resolve().parents[1]))
_sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))
from implant_model import implant_lines  # noqa: E402
import argparse
import json
import os
from pathlib import Path
from textwrap import dedent

HERE = Path(__file__).resolve().parent
_FRONT = ['initial', 'wells', 'pad_nitride']
_BACK = ['nitride_strip', 'screen_oxide', 'threshold', 'gate_oxide', 'gate', 'ldd', 'spacers', 'source_drain',
         'rta', 'silicide', 'psg', 'contacts', 'metal1']
SPLIT_CHECKPOINTS = {'sti': _FRONT + ['trench', 'liner', 'fill', 'cmp'] + _BACK,
                     'locos': _FRONT + ['active', 'field_implant', 'locos'] + _BACK}
CHECKPOINTS = SPLIT_CHECKPOINTS['sti']
ALL_CHECKPOINTS = list(dict.fromkeys(SPLIT_CHECKPOINTS['sti'] + SPLIT_CHECKPOINTS['locos']))

# 20-60 ohm-cm p-type <100> (App. B 0).  5.5e14 boron: the flat substrate level of both SRA
# profiles (Fig. 3; ~24 ohm-cm).  The 2005 TSUPREM4 deck used 3e14.
SUBSTRATE_BORON = 5.5e14
# Table 1 / Table 3: well and Vt implants per split (keV, dose)
WELL_P = {'sti': (50, 1e13), 'locos': (150, 1e13)}
WELL_B = {'sti': (20, 5e12), 'locos': (60, 5e12)}
NMOS_VT_BF2 = {'sti': 3.1e12, 'locos': 3e12}
# split-dependent phrases for the report notes (report_notes.py)
SPLIT_TEXT = {'sti': dict(well_p=f'{WELL_P["sti"][0]} keV', well_b=f'{WELL_B["sti"][0]} keV', vt_bf2=f'{NMOS_VT_BF2["sti"]:g}',
                          isolation='shallow trench isolation (1.5 um wide, 1.5 um deep, TEOS fill, CMP)'),
              'locos': dict(well_p=f'{WELL_P["locos"][0]} keV', well_b=f'{WELL_B["locos"][0]} keV',
                            vt_bf2=f'{NMOS_VT_BF2["locos"]:g}', isolation='LOCOS (5500 A wet field oxide)')}
W = 11.3                        # cut width
STI = [(0.0, 1.5), (9.8, 11.3)]  # trench windows (1.5 um, section 2.2)
GATE = (5.5, 5.8)                # 0.3 um drawn
CONTACTS = [(2.0, 3.5), (7.8, 9.3)]   # 1.5 um holes (App. D), 2.0 um from the gate (App. E)
METAL = [(1.0, 4.5), (6.8, 10.3)]     # 3.5 um M1 lines centred on the contacts (App. D)
TRENCH_DEPTH = 1.5


def escape_nm(steps):
    """phosphorus escape length through bare silicon, sum h(T) t over the N2 steps before the first
    oxidizing step; h = 1.5 exp(-1.99 eV/kT) cm/s, the stock silicon/gas transport (modelrc)"""
    import math
    d = 0.0
    for minutes, t, gas in steps:
        if gas != 'nitrogen':
            break
        d += 1.5 * math.exp(-1.99 / (8.617e-5 * (t + 273.15))) * minutes * 60
    return d * 1e7


class Deck:
    def __init__(self, device, split='sti'):
        assert split in SPLIT_CHECKPOINTS
        self.device = device
        self.split = split
        self.bare = False       # silicon exposed by a dewet dip or the spacer etch
        self.lines = [f'# UCB 0.35 um CMOS baseline CMOS180, {split.upper()} split (UCB/EECS-2008-168): {device.upper()} cut.',
                      '# Source: process_flows/UCB/EECS-2008-168.pdf; see README.md for the assumptions.',
                      '# 0.3 um drawn gate (Table 6 devices W/L = 2.5/0.3); assumed 2D masks.']
        from report_notes import NOTES
        self.note(NOTES['title'].format(split=split.upper(), **SPLIT_TEXT[split]))
        # model set: calibrated (two.dim + decks/common/models.py, default) or classic (fermi): CMOS180_MODELS=classic
        import os, sys
        calibrated = os.environ.get('CMOS180_MODELS', 'calibrated') == 'calibrated'
        method = 'fermi'
        if calibrated:
            sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'common'))
            import models
            method = models.METHOD
        self.add('option quiet',
                      # trench liner / LOCOS: 2D viscous oxidation
                      f'method {method} viscous oxide.rel=1e-2 grid.oxide=0.02',
                      'phosphorus oxide Dix.0=7.23 Dix.E=4.44')
        if calibrated:
            self.add(*models.model_cards())

    def add(self, *lines): self.lines.extend(lines)

    def note(self, text):
        """workbench report notes ('#|' Markdown + @directives, workbench/deck_report.py); NMOS decks only"""
        if self.device == 'nmos':
            self.add(*[f'#| {line}' if line else '#|' for line in dedent(text).strip('\n').splitlines()])

    def checkpoint(self, name):
        self.add(f'structure outfile={name}.str')
        from report_notes import NOTES
        if name in NOTES:
            self.note(NOTES[name].format(split=self.split.upper(), **SPLIT_TEXT[self.split]))

    def cut(self, material, left, right, top=-5, bottom=None):
        bottom = 1 if bottom is None else bottom
        self.add(f'etch {material} start x={left:g} y={top:g}',
                 f'etch continue x={left:g} y={bottom:g}',
                 f'etch continue x={right:g} y={bottom:g}',
                 f'etch done x={right:g} y={top:g}')

    def resist(self, windows):
        """photoresist over the cut, opened in `windows` (x ranges)"""
        self.add('deposit photoresist thick=0.9 divisions=4')
        for lo, hi in windows: self.cut('photoresist', lo, hi)

    def implant(self, ion, dose, energy, src, **kw):
        self.add(f'# {src}', *implant_lines(ion, dose, energy, **kw))

    def furnace(self, src, steps):
        """steps: (minutes, temp_C, ambient)"""
        prev = None
        self.add(f'# {src}')
        if self.bare and steps[0][2] == 'dryo2' and getattr(self, 'dry_start_oxide', False):
            # Massoud dry-oxidation model (oxidation_massoud1985.mod): its thin-regime fit starts on a
            # 15 A oxide, the chemical oxide of the pre-furnace clean (decks/validation/oxidation_massoud1985)
            self.add('# pre-furnace clean: 15 A chemical oxide (start of the Massoud dry-oxidation model)',
                     'deposit oxide thick=0.0015 divisions=1')
        elif self.bare and steps[0][2] == 'nitrogen' and getattr(self, 'n2_cap', True) and escape_nm(steps) > 10:
            # Wafers enter the furnace through a piranha / RCA clean, which leaves a 1-2 nm chemical
            # oxide.  Bare silicon in N2 would lose its dopant to the gas through the stock
            # silicon/gas transport (60 % of the n-well over the drive-in ramp).  An oxidizing first
            # step needs no cap: the dry/wet O2 models start from cleaned bare silicon.  Short
            # anneals (the 5 s S/D RTA: ~2 nm escape) are left bare: the 15 A film costs 20-35k
            # mesh points there for no dopant change.
            self.add('# pre-furnace clean: 15 A chemical oxide on the exposed silicon',
                     'deposit oxide thick=0.0015 divisions=1')
        self.bare = False
        for minutes, t, gas in steps:
            cont = prev is not None and not (gas in ('dryo2', 'weto2') and prev == 'nitrogen')
            self.add(f'diffuse time={minutes:.10g} temp={t:.10g} {gas}' + (' continue' if cont else ''))
            prev = gas

    def hf(self, src, thick):
        """an HF / BHF dip: isotropic oxide etch (thermal-oxide equivalent thickness)"""
        self.add(f'# {src}', f'etch oxide isotropic thick={thick:g}')
        self.bare = self.bare or 'dewet' in src

    def pad_nitride(self, src, nitride):
        self.furnace(src + ': pad oxide 250 A (1000 C 21 min dry, 15 min N2)',
                     [(21, 1000, 'dryo2'), (15, 1000, 'nitrogen')])
        self.add(f'# {src}: LPCVD nitride {nitride * 1e4:.0f} A', f'deposit nitride thick={nitride:g} divisions=4')

    def build(self):
        nmos = self.device == 'nmos'
        for x, s, tag in [(0, .1, 'left'), (1.5, .05, ''), (GATE[0], .02, ''), (GATE[1], .02, ''), (STI[1][0], .05, ''), (W, .1, 'right')]:
            self.add(f'line x loc={x:g} spac={s:g}' + (f' tag={tag}' if tag else ''))
        for y, s, tag in [(0, .01, 'top'), (.3, .03, ''), (1.6, .08, ''), (4, .4, ''), (10, 1.5, 'bottom')]:
            self.add(f'line y loc={y:g} spac={s:g}' + (f' tag={tag}' if tag else ''))
        self.add('region silicon xlo=left xhi=right ylo=top yhi=bottom',
                 'boundary exposed xlo=left xhi=right ylo=top yhi=top',
                 'boundary backside xlo=left xhi=right ylo=bottom yhi=bottom',
                 f'initialize boron conc={SUBSTRATE_BORON:g} orient=100')
        self.checkpoint('initial')

        # ---- wells (App. B 7-17).  Each cut lies in one well: the other well's implant is
        # masked by nitride + resist (220 nm Si3N4 + PR, Table 4).
        self.pad_nitride('App. B 7', 0.22)
        if nmos:
            self.add('# App. B 8-11: NWELL photo; the p-well cut stays under nitride + resist',
                     'deposit photoresist thick=0.9 divisions=4')
        else:
            self.add('# App. B 8-9: NWELL photo, nitride etch', 'etch nitride all')
        e, q = WELL_P[self.split]
        self.implant('phosphorus', q, e, f'App. B 10: n-well implant, {self.split.upper()} split (Table 1: {e} keV)')
        if nmos:
            self.add('etch photoresist all')
        self.add('# App. B 11: nitride removal (hot phosphoric)', 'etch nitride all')
        self.hf('App. B 11d: pad oxide, 5:1 BHF until dewet', 0.03)
        self.pad_nitride('App. B 12', 0.22)
        if nmos:
            self.add('# App. B 13-14: PWELL photo, nitride etch', 'etch nitride all')
        else:
            self.add('# App. B 13-16: PWELL photo; the n-well cut stays under nitride + resist',
                     'deposit photoresist thick=0.9 divisions=4')
        e, q = WELL_B[self.split]
        self.implant('boron', q, e, f'App. B 15: p-well implant, {self.split.upper()} split (Table 1: {e} keV)')
        if not nmos:
            self.add('etch photoresist all')
        self.add('# App. B 16: nitride removal', 'etch nitride all')
        self.hf('App. B 16d: pad oxide, 5:1 BHF until dewet', 0.03)
        self.furnace('App. B 17: well drive-in 1100 C 150 min (+15 min N2); ramp as the 2005 TSUPREM4 deck',
                     [(15, 800, 'nitrogen'), (15, 900, 'nitrogen'), (15, 1000, 'nitrogen'), (15, 1075, 'nitrogen'),
                      (150, 1100, 'dryo2'), (15, 1100, 'nitrogen')])
        self.hf('App. B 17d: drive-in oxide, 5:1 BHF until dewet', 0.25)
        self.checkpoint('wells')

        if self.split == 'sti':
            self.sti()
        else:
            self.locos()
        self.back_end()
        return '\n'.join(self.lines) + '\n'

    def locos(self):
        """App. B 18-24, LOCOS flow; field regions = the STI windows of the STI split"""
        nmos = self.device == 'nmos'
        # the run sheet's 'Target: 200 A' nitride is read as 2000 A (a 200 A mask cannot
        # hold off a 5500 A field oxidation)
        self.pad_nitride('App. B 18', 0.2)
        self.checkpoint('pad_nitride')
        self.add('# App. B 19-20: ACTIVE photo, nitride etch over the field')
        for lo, hi in STI:
            self.cut('nitride', lo - (0.5 if lo == 0 else 0), hi + (0.5 if hi == W else 0))
        self.checkpoint('active')
        if nmos and not os.environ.get('CMOS180_DIAG_NO_FIELD'):   # diagnostic switch (not for production)
            self.add('# App. B 21: PFIELD photo (resist over the active area)')
            self.resist([(lo - (0.5 if lo == 0 else 0), hi + (0.5 if hi == W else 0)) for lo, hi in STI])
            self.implant('boron', 2e13, 80, 'App. B 22: p-well field implant (Table 3)')
            self.add('etch photoresist all')
        self.checkpoint('field_implant')
        self.furnace('App. B 23: LOCOS, target 5500 A (1000 C 120 min wet, 20 min N2)',
                     [(120, 1000, 'weto2'), (20, 1000, 'nitrogen')])
        self.checkpoint('locos')
        self.hf('App. B 24a: 10:1 HF 60 s', 0.023)
        self.add('# App. B 24b: nitride removal (hot phosphoric, ~4 h)', 'etch nitride all')
        self.hf('App. B 24c-d: pad oxide, 10:1 HF until dewet', 0.03)
        self.checkpoint('nitride_strip')

    def sti(self):
        """App. B 18-24, STI split"""
        self.pad_nitride('App. B 18', 0.22)
        self.checkpoint('pad_nitride')
        self.add('# App. B 19-20: STI photo; nitride, oxide and 1.5 um silicon trench etch')
        for lo, hi in STI:
            for mat in ('nitride', 'oxide', 'silicon'):
                self.cut(mat, lo - (0.5 if lo == 0 else 0), hi + (0.5 if hi == W else 0), bottom=TRENCH_DEPTH)
        self.checkpoint('trench')
        self.furnace('App. B 21: oxide liner, target 250 A (1000 C 21 min dry, 15 min N2)',
                     [(21, 1000, 'dryo2'), (15, 1000, 'nitrogen')])
        self.checkpoint('liner')
        self.add('# App. B 22: 2 um TEOS (P-5000)', 'deposit oxide thick=2.0 divisions=20')
        self.checkpoint('fill')
        self.add('# App. B 23: CMP, 2 um removal, stops on the nitride', 'etch cmp nitride')
        self.checkpoint('cmp')

        # ---- back on the LOCOS flow (App. B 24-26)
        self.hf('App. B 24a: 10:1 HF 60 s', 0.023)
        self.add('# App. B 24b: nitride removal (hot phosphoric, ~4 h)', 'etch nitride all')
        self.hf('App. B 24c-d: pad oxide, 10:1 HF until dewet', 0.03)
        self.checkpoint('nitride_strip')

    def back_end(self):
        """App. B 25-53, common to both splits"""
        nmos = self.device == 'nmos'
        self.furnace('App. B 25: sacrificial oxide 250 A (900 C 40 min dry)', [(40, 900, 'dryo2')])
        self.hf('App. B 26b: 25:1 HF until dewet', 0.03)
        self.furnace('App. B 26: screen oxide 250 A (900 C 40 min dry, 15 min N2)',
                     [(40, 900, 'dryo2'), (15, 900, 'nitrogen')])
        self.checkpoint('screen_oxide')
        if nmos:
            q = NMOS_VT_BF2[self.split]
            self.implant('bf2', q, 50, f'App. B 28: NMOS Vt, {self.split.upper()} split (Table 1: {q:g})')
        else:
            self.implant('phosphorus', 2e12, 30, 'App. B 30: PMOS Vt')
        self.checkpoint('threshold')

        # ---- gate (App. B 31-33)
        self.hf('App. B 31b: screen oxide, 25:1 HF until dewet', 0.03)
        # Calibration: the run sheet's 850 C 30 min dry grows 65 A here, as in the 2005
        # report's TSUPREM4 deck ("simulated 67A, real 80A"; they deposited 14 A to make
        # up).  Measured: 7.7 nm (Table 6).  40 min at 850 C grows 77 A (build/tmp/gateox:
        # 30 min 65 A, 40 min 77 A, 50 min 89 A).
        self.furnace('App. B 31c: gate oxide, target 80 A (run sheet 850 C 30 min dry; 40 min '
                     'here to grow the measured 7.7 nm, Table 6), 900 C 30 min N2',
                     [(40, 850, 'dryo2'), (30, 900, 'nitrogen')])
        self.checkpoint('gate_oxide')
        self.add('# App. B 31d: 2500 A undoped LPCVD poly', 'deposit poly thick=0.25 divisions=6')
        self.add('# App. B 32-33: POLY photo, poly etch')
        self.cut('poly', -0.5, GATE[0])
        self.cut('poly', GATE[1], W + 0.5)
        self.checkpoint('gate')

        # ---- LDD and spacers (App. B 34-39); LDD at +7 deg (0) and -7 deg (180 deg)
        if nmos:
            for rot in (0, 180):
                self.implant('arsenic', 5e13, 30, f'App. B 37: N-LDD, 7 deg tilt at {rot} deg', rotation=rot)
        else:
            for rot in (0, 180):
                self.implant('bf2', 5e13, 10, f'App. B 35: P-LDD, 7 deg tilt at {rot} deg', rotation=rot)
        # junction resolution (2026-11-29): regenerate the mesh after the LDD implant so no element
        # spans more than 0.5 decade of it, down to 50 A (the gate-edge junctions: 160 -> 80 A).  A
        # start-of-flow grid throttled every oxidation (0.065 s steps in the first pad oxide), and
        # decades=0.1 / hmin=30 A went to 176k points.
        if not os.environ.get('CMOS180_DIAG_NO_REGRID'): self.add('regrid decades=0.5 hmin=0.005')
        self.checkpoint('ldd')
        self.add('# App. B 38: 4000 A TEOS spacer oxide', 'deposit oxide thick=0.4 divisions=8')
        self.furnace('App. B 38d: 900 C 30 min anneal', [(30, 900, 'nitrogen')])
        # 'to endpoint': the etch clears the 0.4 um TEOS and the ~80 A gate oxide over the
        # source/drain (overetch ~2.5 %), so the Ti of App. B 46 reacts with the S/D silicon.  The
        # earlier exact 0.4 um left ~47 A oxide there after the sputter clean: no S/D silicide.
        self.add('# App. B 39: spacer etch to endpoint (+ overetch)', 'etch oxide dry thick=0.42')
        self.bare = True
        self.checkpoint('spacers')

        # ---- source/drain and gate doping, RTA (App. B 40-45)
        if nmos:
            self.implant('phosphorus', 3e15, 40, 'App. B 43: N+ gate and S/D')
        else:
            self.implant('boron', 3e15, 20, 'App. B 41: P+ gate and S/D')
        # (a second regrid here, after the S/D implant, doubled the final mesh to 128k points without
        # resolving the S/D bottom; the LDD regrid alone resolves the gate-edge junctions)
        self.checkpoint('source_drain')
        self.furnace('App. B 45: RTA 450 C 30 s, 900 C 10 s, 1050 C 5 s',
                     [(0.5, 450, 'nitrogen'), (10 / 60, 900, 'nitrogen'), (5 / 60, 1050, 'nitrogen')])
        self.checkpoint('rta')

        # ---- Ti silicide (App. B 46; Baseline Report IV 2.2), TSUPREM-4 model
        self.add('# App. B 46a: Ar sputter etch (directional): native / chemical oxide off the silicon',
                 'etch oxide dry thick=0.003')
        self.add('# App. B 46b: 300 A Ti', 'deposit titanium thick=0.03 divisions=3')
        self.furnace('App. B 46c: RTA 450 C 20 s, 650 C 15 s in N2',
                     [(20 / 60, 450, 'nitrogen'), (0.25, 650, 'nitrogen')])
        self.add('# App. B 46d: unreacted Ti (and TiN) off in piranha', 'etch titanium all')
        self.checkpoint('silicide')

        # ---- PSG, contacts, metal 1 (App. B 47-53)
        self.add('# App. B 47b: 7000 A PSG (dopant in the glass not modelled)', 'deposit oxide thick=0.7 divisions=8')
        self.furnace('App. B 47g: RTA 450 C 30 s, 900 C 10 s (also forms C54 TiSi2)',
                     [(0.5, 450, 'nitrogen'), (10 / 60, 900, 'nitrogen')])
        self.checkpoint('psg')
        self.add('# App. B 48-49: CONT photo, contact etch to the silicide')
        for lo, hi in CONTACTS:
            self.cut('oxide', lo, hi, bottom=0.2)
        self.checkpoint('contacts')
        self.add('# App. B 50: 6000 A Al/2% Si (Ti liner omitted)', 'deposit aluminum thick=0.6 divisions=4')
        self.add('# App. B 51-52: METAL1 photo, Al etch')
        edges = [-0.5] + [v for lo_hi in METAL for v in lo_hi] + [W + 0.5]
        for i in range(0, len(edges), 2):
            self.cut('aluminum', edges[i], edges[i + 1], bottom=0.5)
        self.add('# App. B 53: sinter 400 C 20 min (H2) not simulated: dopants do not move at 400 C')
        self.checkpoint('metal1')
        self.add('quit')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--output', type=Path, default=HERE)
    a = p.parse_args()
    for split in ('sti', 'locos'):
        o = a.output if split == 'sti' else a.output / 'locos'
        o.mkdir(exist_ok=True)
        for dev in ('nmos', 'pmos'):
            (o / f'{dev}.in').write_text(Deck(dev, split).build())
        meta = {'source': f'process_flows/UCB/EECS-2008-168.pdf (CMOS180, App. B, {split.upper()} split)',
                'gate_length_um': round(GATE[1] - GATE[0], 3), 'width_um': W, 'isolation': STI,
                'contacts': CONTACTS, 'metal': METAL, 'checkpoints': SPLIT_CHECKPOINTS[split]}
        (o / 'process.json').write_text(json.dumps(meta, indent=1) + '\n')
        print('wrote', o / 'nmos.in', o / 'pmos.in')


if __name__ == '__main__':
    main()
