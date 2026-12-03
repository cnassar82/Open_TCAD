#!/usr/bin/env python3
"""Generate the RIT Advanced CMOS process deck and render it for NMOS and PMOS.

Source: process_flows/RIT/AdvCmos2014_0p25um.pdf (Lynn Fuller, August 17, 2014).
lambda = 0.25 um, Lpoly = 0.5 um. All lengths are microns.

process.in is one mask-driven deck for every device: each masked step names a
mask layer, and suprem4/tools/maskdeck.py renders it for a device's GDS cut
(layout/devices.json). The layout itself is assumed, not extracted artwork
(layout/make_layout.py). See README.md for every PDF reference and every
assumption the PDF does not settle.
"""
import sys as _sys, pathlib as _pl
_sys.path.insert(0, str(_pl.Path(__file__).resolve().parents[1]))
from implant_model import implant_lines  # noqa: E402
import argparse
import os
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
_sys.path.insert(0, str(HERE.parents[1] / 'suprem4' / 'tools'))
_sys.path.insert(0, str(HERE / 'layout'))
import maskdeck  # noqa: E402
import make_layout as L  # noqa: E402
CHECKPOINTS = ['initial', 'pad', 'active_mask', 'first_oxide', 'recessed_oxide',
               'wells', 'threshold', 'gate_oxide', 'poly', 'gate', 'reox', 'ldd',
               'spacers', 'source_drain', 'annealed', 'contacts', 'metal1']

# Default layout (um), drawn by layout/make_layout.py; validate.py checks
# results against it. The device active is 6.6 um wide: with a 3 um active the
# field oxide blocked enough of the well implants, and the 6 h drive spread
# them far enough sideways, to cut the channel n-well by ~25 %
# (doc rit_advcmos_first_flow).
FIELD = [(-.1, L.BODY[0]), (L.BODY[1], L.DEVICE[0]), (L.DEVICE[1], L.WIDTH + .1)]
BODY_ACTIVE, DEVICE_ACTIVE = L.BODY, L.DEVICE
# PDF p.4: Lmin (drawn) 0.5 um; Lpoly 0.40 um after etch, 0.35 um after re-oxidation.
# ADVCMOS_LPOLY selects the validation gate length (devices nmos_l040 etc.).
_LPOLY = float(os.environ.get('ADVCMOS_LPOLY', '0.5'))
GATE = (round(L.GATE_CENTER - _LPOLY / 2, 4), round(L.GATE_CENTER + _LPOLY / 2, 4))
CONTACTS = dict(L.CONTACTS)
PROBES = {'body': .9, 'source': 3.9, 'channel': 5.0, 'drain': 6.1}
RIGHT = L.WIDTH
# Mask layers and their mesh options (maskdeck `mask` card): implant and
# active edges get X lines; the gate also refines its LDD/channel region.
# Contact and metal edges only cut films deposited later, so they add none.
MASKS = {'NWELL': 'edge.spac=0.1', 'PWELL': 'edge.spac=0.1', 'ACTIVE': 'edge.spac=0.04',
         'POLY': 'edge.spac=0.01 halo=0.35 halo.spac=0.02',
         'NLDD': 'edge.spac=0.04', 'PLDD': 'edge.spac=0.04',
         'NSELECT': 'edge.spac=0.04', 'PSELECT': 'edge.spac=0.04', 'CONTACT': '', 'METAL1': ''}


class Deck:
    def __init__(self, rox_soak, gate_soak, n2o_as, pad_soak, poly_reox='none',
                 poly_reox_ox=0.05):
        self.poly_reox = poly_reox
        self.poly_reox_ox = poly_reox_ox
        self.rox_soak, self.gate_soak, self.n2o_as = rox_soak, gate_soak, n2o_as
        self.pad_soak = pad_soak
        self.lines = ['# RIT Advanced CMOS 2014 process (0.25 um lambda), one deck for every device.',
                      '# Source: process_flows/RIT/AdvCmos2014_0p25um.pdf; see README.md.',
                      '# Mask steps name layers; render with suprem4/tools/maskdeck.py and a',
                      '# GDS cut (layout/devices.json) to get a runnable deck.',
                      'option quiet', 'method fermi vertical grid.oxide=0.02',
                      # TSUPREM-4 2002.4 default P diffusivity in SiO2; see
                      # decks/subcmos2014/build_decks.py for the derivation.
                      'phosphorus oxide Dix.0=7.23 Dix.E=4.44']
        self.recipes = []

    def add(self, *lines): self.lines.extend(lines)
    def checkpoint(self, name): self.add(f'structure outfile={name}.str')

    def implant(self, ion, dose, energy):
        self.add(*implant_lines(ion, dose, energy))

    def masked_implant(self, mask, ion, dose, energy, planar=False):
        """Resist, open mask, implant, strip. maskdeck drops the resist when
        the mask is fully open or closed over a device's cut."""
        self.add('deposit photoresist file=resist_top.dat divisions=8' if planar else
                 'deposit photoresist thick=1.5 divisions=6',
                 f'etch photoresist mask={mask}')
        self.implant(ion, dose, energy)
        self.add('etch photoresist all')

    def recipe(self, name, page, target, intervals, push=12, stabilize=15, pull=12):
        """Bruce furnace recipe: push/stabilize at 800 C, then (minutes,
        'ramp'|'hold', ambient) intervals, then pull at 800 C. Ramps are
        discretized in <= 50 C steps."""
        self.add(f'# PDF p.{page}: {name}; ramps discretized in <=50 C intervals.')
        segments = [(push, 800, 'nitrogen'), (stabilize, 800, 'nitrogen')]
        temp = 800
        for duration, kind, ambient in intervals:
            if duration <= 0: continue
            if kind == 'hold':
                segments.append((duration, temp, ambient)); continue
            end = target if kind == 'up' else 800
            count = max(1, math.ceil(abs(end - temp) / 50))
            segments.extend((duration / count, temp + (end - temp) * (i + .5) / count, ambient)
                            for i in range(count))
            temp = end
        segments.append((pull, 800, 'nitrogen'))
        previous = None
        for duration, temp, ambient in segments:
            continuation = previous is not None and not (
                ambient in ('dryo2', 'weto2') and previous == 'nitrogen')
            self.add(f'diffuse time={duration:.10g} temp={temp:.10g} {ambient}' +
                     (' continue' if continuation else ''))
            previous = ambient
        self.recipes.append({'name': name, 'pdf_page': page, 'segments': segments})

    def pad_oxide(self, name, page):
        # PDF p.23 recipe 250: ramp 20 min O2, soak 40 min O2, anneal 5 min N2,
        # ramp-down 40 min N2 (1000 C), push 12 / stabilize 15 / pull 12.
        # The 40 min soak grows 414 A here; the soak is calibrated to 500 A.
        self.recipe(name, page, 1000, [(20, 'up', 'dryo2'), (self.pad_soak, 'hold', 'dryo2'),
                                       (5, 'hold', 'nitrogen'), (40, 'down', 'nitrogen')])

    def recessed_oxide(self, name):
        # PDF p.36-39: thermal oxide, 3650 A target (Athena, p.39), "OX04 Tube 1".
        # The recipe is not given; assume the 0.5 um process field-oxide form
        # (SubCmos2014 p.68, recipe 406, 1100 C wet) with the soak calibrated
        # to 3650 A on bare silicon.
        self.recipe(name, 37, 1100, [(30, 'up', 'nitrogen'), (5, 'hold', 'dryo2'),
                                     (self.rox_soak, 'hold', 'weto2'),
                                     (5, 'hold', 'nitrogen'), (55, 'down', 'nitrogen')])

    def build(self):
        self.add('# Mask layers: GDS layer/datatype and X mesh options.')
        for name, options in MASKS.items():
            self.add(f'mask name={name} gds={L.LAYERS[name]}/0 {options}'.rstrip())
        self.add('maskgrid spac=0.1')
        for y, spacing, tag in [(0, .005, 'top'), (.05, .01, ''), (.2, .02, ''), (.5, .05, ''),
                                (1, .15, ''), (3, .4, ''), (6, .8, 'bottom')]:
            self.add(f'line y loc={y:g} spac={spacing:g}' + (f' tag={tag}' if tag else ''))
        self.add('region silicon xlo=left xhi=right ylo=top yhi=bottom',
                 'boundary exposed xlo=left xhi=right ylo=top yhi=top',
                 'boundary backside xlo=left xhi=right ylo=bottom yhi=bottom',
                 '# PDF p.6/20: p-type 10 ohm-cm (100) substrate.',
                 'initialize boron conc=1.3e15 orient=100')
        self.checkpoint('initial')
        self.pad_oxide('500 A pad oxide, recipe 250', 23)
        self.checkpoint('pad')
        self.add('# PDF p.24: LPCVD Si3N4 1500 A.', 'deposit nitride thick=0.15 divisions=5',
                 'etch nitride mask=ACTIVE invert')
        self.checkpoint('active_mask')
        self.recessed_oxide('first recessed oxide, 3650 A')
        self.checkpoint('first_oxide')
        # PDF p.37: strip the first oxide (wet). A vertical timed strip keeps
        # the pad oxide under the nitride; 10% overetch.
        self.add('etch oxide dry thick=0.40')
        self.recessed_oxide('second recessed oxide, 3650 A')
        self.checkpoint('recessed_oxide')
        # PDF p.20 steps 10-14: well implants through nitride/pad oxide (active)
        # and the recessed oxide (field), each in its well mask window.
        self.masked_implant('NWELL', 'phosphorus', 3e13, 170)
        self.masked_implant('PWELL', 'boron', 8e13, 80)
        self.add('# PDF p.40: hot phosphoric acid nitride strip.', 'etch nitride all')
        # PDF p.42-43: recipe 11, 1100 C N2, ramp 30, soak 360, anneal 5, ramp-down 60.
        self.recipe('well drive, recipe 11', 43, 1100,
                    [(30, 'up', 'nitrogen'), (360, 'hold', 'nitrogen'),
                     (5, 'hold', 'nitrogen'), (60, 'down', 'nitrogen')])
        self.checkpoint('wells')
        # PDF p.50-53: Vt adjust through the 500 A pad oxide, in the well
        # windows. p.53 and p.48 give PMOS 3.5e12 P31 60 keV; the p.20 step
        # list (1.75e12 B11) is inconsistent with the p+ poly PMOS and with
        # RIT's own simulation.
        self.masked_implant('PWELL', 'boron', 3e12, 30)
        self.masked_implant('NWELL', 'phosphorus', 3.5e12, 60)
        self.checkpoint('threshold')
        # PDF p.55: 10:1 BOE 45 s clears the pad oxide; timed with overetch.
        self.add('etch oxide dry thick=0.06')
        # PDF p.56-58: recipe 213, 900 C: ramp 30 min O2, 30 min N2O, 30 min O2,
        # ramp-down 30 min N2; target 100 A. SUPREM-IV has no N2O ambient.
        self.recipe('100 A N2O gate oxide, recipe 213', 58, 900,
                    [(30, 'up', 'dryo2'), (30, 'hold', self.n2o_as),
                     (self.gate_soak, 'hold', 'dryo2'), (30, 'down', 'nitrogen')],
                    stabilize=30, pull=15)
        self.checkpoint('gate_oxide')
        # Geometric poly re-oxidation (the vertical oxidation model does not
        # oxidize poly): each exposed poly face loses 0.44 x the poly oxide,
        # so the poly is deposited and etched to its post-re-ox size, and the
        # sidewall oxide is formed by conformal deposition plus vertical
        # etch-back (as the nitride spacers are).  PDF p.4: Lpoly 0.40 um after
        # etch -> 0.35 um after re-oxidation.  The poly oxide thickness (500 A
        # for recipe 250 at the <110> poly rate) comes from the compress-model
        # poly oxidation tests (suprem4/experiments/poly_reox_20261122).
        trim = 0.44 * self.poly_reox_ox if self.poly_reox == 'geometric' else 0.0
        self.add('# PDF p.63: LPCVD poly 4000 A, undoped; doped by the D/S implants.',
                 f'deposit poly thick={0.4 - trim:g} divisions=10 space=0.01')
        self.checkpoint('poly')
        self.add('etch poly mask=POLY invert' + (f' bias={trim:g}' if trim else ''))
        self.checkpoint('gate')
        if self.poly_reox == 'geometric':
            self.add(f'# Poly re-ox (geometric): {1e4*self.poly_reox_ox:.0f} A poly oxide, '
                     f'{1e4*trim:.0f} A poly consumed per face (poly etch bias {trim:g} um).',
                     f'deposit oxide thick={self.poly_reox_ox:g} divisions=5 space=0.01',
                     f'etch oxide dry thick={self.poly_reox_ox:g}')
        self.pad_oxide('500 A poly re-oxidation, recipe 250', 74)
        self.checkpoint('reox')
        # PDF p.76/80: p-LDD B11 4e13 50 keV, n-LDD P31 4e13 60 keV.
        self.masked_implant('NLDD', 'phosphorus', 4e13, 60)
        self.masked_implant('PLDD', 'boron', 4e13, 50)
        self.checkpoint('ldd')
        # PDF p.83-85: LPCVD nitride 3500 A, anisotropic etch, ~0.3 um spacers.
        self.add('deposit nitride thick=0.35 divisions=10 space=0.03',
                 'etch nitride dry thick=0.37')
        self.checkpoint('spacers')
        # PDF p.88-92: N+ D/S P31 4e15 60 keV, P+ D/S B11 4e15 50 keV. The
        # gate is open in its own D/S window (n+ poly NMOS, p+ poly PMOS) and
        # the body contact gets the opposite select.
        self.masked_implant('NSELECT', 'phosphorus', 4e15, 60, planar=True)
        self.masked_implant('PSELECT', 'boron', 4e15, 50, planar=True)
        self.checkpoint('source_drain')
        # PDF p.95: recipe 284, 1000 C N2: ramp 20, soak 20, anneal 5, ramp-down 40.
        self.recipe('D/S anneal, recipe 284', 95, 1000,
                    [(20, 'up', 'nitrogen'), (20, 'hold', 'nitrogen'),
                     (5, 'hold', 'nitrogen'), (40, 'down', 'nitrogen')], pull=15)
        self.checkpoint('annealed')
        # PDF p.96-103 TiSi2 salicide is not modeled (no silicide material in
        # this simulator build); it does not change the channel.
        self.add('# PDF p.105: PECVD TEOS ILD 5000 A.',
                 'deposit oxide thick=0.5 divisions=10 space=0.05')
        self.add('deposit photoresist file=resist_top.dat divisions=8',
                 'etch photoresist mask=CONTACT',
                 'etch oxide dry thick=1.5', 'etch photoresist all')
        self.checkpoint('contacts')
        # PDF p.113-114: W plugs + Al; modeled as aluminum filling the cuts.
        self.add('deposit aluminum thick=0.6 divisions=10 space=0.05',
                 'etch aluminum mask=METAL1 invert top=-6')
        self.checkpoint('metal1')
        self.add('structure outfile=device.str', 'quit')
        return '\n'.join(self.lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pad-soak', type=float, default=51,
                        help='dry soak (min) of recipe 250 (PDF: 40), calibrated to 500 A')
    parser.add_argument('--rox-soak', type=float, default=22,
                        help='wet soak (min) of each recessed oxidation, calibrated to 3650 A')
    parser.add_argument('--gate-soak', type=float, default=12,
                        help='final dry O2 soak (min) of recipe 213 (PDF: 30); 30/10/0 min '
                             'grow 144/94/63 A with N2O as nitrogen, 12 min meets 100 A')
    parser.add_argument('--n2o-as', choices=['nitrogen', 'dryo2'], default='nitrogen',
                        help='ambient standing in for the 30 min N2O interval')
    parser.add_argument('--poly-reox', choices=['none', 'geometric'], default='none',
                        help='poly re-oxidation: none (vertical model, poly not oxidized) or '
                             'geometric (poly consumption and sidewall oxide from the poly oxide thickness)')
    parser.add_argument('--poly-reox-ox', type=float, default=0.05,
                        help='oxide grown on poly by the re-oxidation (um), for --poly-reox geometric')
    parser.add_argument('--output', type=Path, default=HERE)
    parser.add_argument('--layout', type=Path, default=HERE / 'layout' / 'devices.json',
                        help='devices file (GDS cell and cut per device)')
    parser.add_argument('--nmos', default='nmos', help='device rendered as nmos.in')
    parser.add_argument('--pmos', default='pmos', help='device rendered as pmos.in')
    args = parser.parse_args()
    output = args.output.resolve(); output.mkdir(parents=True, exist_ok=True)
    metadata = {'source': 'process_flows/RIT/AdvCmos2014_0p25um.pdf',
                'pad_soak_min': args.pad_soak, 'rox_soak_min': args.rox_soak, 'gate_soak_min': args.gate_soak,
                'n2o_as': args.n2o_as, 'poly_reox': args.poly_reox,
                'poly_reox_ox_um': args.poly_reox_ox, 'checkpoints': CHECKPOINTS,
                'layout': str(args.layout.resolve().relative_to(HERE.parents[1].parent))
                if args.layout.resolve().is_relative_to(HERE.parents[1].parent) else str(args.layout),
                'devices': {}}
    deck = Deck(args.rox_soak, args.gate_soak, args.n2o_as, args.pad_soak, args.poly_reox,
                args.poly_reox_ox)
    process = output / 'process.in'
    process.write_text(deck.build())
    metadata['recipes'] = deck.recipes
    for role, device in (('nmos', args.nmos), ('pmos', args.pmos)):
        target = output / f'{role}.in'
        report = maskdeck.render_file(process, args.layout, device, target)
        target.write_text(target.read_text().replace('structure outfile=device.str',
                                                     f'structure outfile={role}.str'))
        metadata['devices'][role] = {'device': device, 'masks': report}
    # Planar resist top line; wide enough for any device cut.
    (output / 'resist_top.dat').write_text('-100 -2\n1000 -2\n')
    (output / 'process.json').write_text(json.dumps(metadata, indent=2) + '\n')


if __name__ == '__main__': main()
