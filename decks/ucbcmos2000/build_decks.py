#!/usr/bin/env python3
"""Generate isolated NMOS/PMOS process cuts of the UC Berkeley Microlab CMOS baseline.

Source: L. Voros, "CMOS Baseline Process in the UC Berkeley Microfabrication Laboratory,
Report II", Memorandum UCB/ERL M00/61 (7 December 2000), process_flows/UCB/ERL-00-61.pdf.
Process: Microlab CMOS process version 5.0 (Nov. 1997), 1.3 um twin-well, double poly,
double metal (runs CMOS58-60); Appendix A is the run sheet.  "App. A x.y" below cites its
step numbers; "PDF p.N" counts the cover as page 1.

All lengths are microns.  Mask coordinates are assumed (the memo has no artwork); the
cut matches the RIT decks: 10 um wide, active island x=3-9 with a 1 um gate at x=5.5-6.5
(Table 3 devices are W/L = 10/1), a well-tie island x=0.5-2, field oxide elsewhere.
Each device is its own cut: the NMOS cut lies entirely in the p-well, the PMOS cut in the
n-well (twin-well process, App. A 3.0-9.0).

The run sheet gives furnace soaks only (no push/pull or ramps) except the well drive
(60 min ramp 750 -> 1120 C).  Soaks are used as written; ramps are discretized in
<= 50 C steps.  See README.md for every assumption.
"""
import sys as _sys, pathlib as _pl
_sys.path.insert(0, str(_pl.Path(__file__).resolve().parents[1]))
from implant_model import implant_lines  # noqa: E402
import argparse
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECKPOINTS = ['initial', 'nitride_mask', 'nwell_cover', 'wells', 'locos_mask', 'locos',
               'sacrificial', 'threshold', 'gate_oxide', 'gate', 'reox', 'source_drain',
               'psg', 'contacts', 'metal1']

# 24-36 ohm-cm p-type <100> (App. A 0.0): 30 ohm-cm is 4.5e14 boron.
SUBSTRATE_BORON = 4.5e14
# n+ in-situ phosphorus-doped poly (App. A 24.5).  The memo gives no doping, only
# Rpoly = 33 ohm/sq (Table 3) for 450 nm: rho = 1.5e-3 ohm-cm, about 1.5e20 P at a
# poly electron mobility of ~30 cm2/Vs.  A calibration knob, not a measured value.
POLY_PHOSPHORUS = 1.5e20


class Deck:
    def __init__(self, device):
        self.device = device
        self.lines = [f'# UCB Microlab CMOS baseline (ERL M00/61, process v5.0): {device.upper()} cut.',
                      '# Source: process_flows/UCB/ERL-00-61.pdf; see README.md for the assumptions.',
                      '# 1 um drawn gate (Table 3 devices W/L = 10/1); assumed 2D masks.',
                      'option quiet',
                      'method fermi vertical grid.oxide=0.04',
                      # same P-in-oxide transport as the RIT decks (TSUPREM-4 default)
                      'phosphorus oxide Dix.0=7.23 Dix.E=4.44']
        self.recipes = []

    def add(self, *lines): self.lines.extend(lines)

    def checkpoint(self, name): self.add(f'structure outfile={name}.str')

    def cut(self, material, left, right, top=-5, bottom=1):
        self.add(f'etch {material} start x={left:g} y={top:g}',
                 f'etch continue x={left:g} y={bottom:g}',
                 f'etch continue x={right:g} y={bottom:g}',
                 f'etch done x={right:g} y={top:g}')

    def resist(self, windows):
        """photoresist over the whole cut, opened in `windows` (x ranges)"""
        self.add('deposit photoresist thick=1.5 divisions=6')
        for lo, hi in windows: self.cut('photoresist', lo, hi)

    def implant(self, ion, dose, energy, src):
        self.add(f'# {src}', *implant_lines(ion, dose, energy))

    def furnace(self, name, src, temp, segments, ramp=None):
        """segments: (minutes, ambient) soaks at `temp`; ramp: (minutes, from_C, ambient)"""
        self.add(f'# {src}: {name}')
        out = []
        if ramp:
            minutes, t0, gas = ramp
            n = max(1, math.ceil(abs(temp - t0) / 50))
            out += [(minutes / n, t0 + (temp - t0) * (i + .5) / n, gas) for i in range(n)]
        out += [(m, temp, g) for m, g in segments]
        prev = None
        for minutes, t, gas in out:
            cont = prev is not None and not (gas in ('dryo2', 'weto2') and prev == 'nitrogen')
            self.add(f'diffuse time={minutes:.10g} temp={t:.10g} {gas}' + (' continue' if cont else ''))
            prev = gas
        self.recipes.append({'name': name, 'source': src, 'temp_C': temp,
                             'segments_min': [[m, g] for m, g in segments],
                             'ramp': list(ramp) if ramp else None})

    def build(self):
        nmos = self.device == 'nmos'
        # grid: coarse start; the geometry core regenerates it graded (automatic regrid)
        for x, s, tag in [(0, .25, 'left'), (.5, .05, ''), (1.25, .2, ''), (2, .05, ''),
                          (3, .05, ''), (4.25, .2, ''), (5.5, .02, ''), (6, .1, ''),
                          (6.5, .02, ''), (7.75, .2, ''), (9, .05, ''), (10, .25, 'right')]:
            self.add(f'line x loc={x:g} spac={s:g}' + (f' tag={tag}' if tag else ''))
        for y, s, tag in [(0, .01, 'top'), (.3, .03, ''), (1, .15, ''), (3, .4, ''),
                          (6, .8, ''), (12, 1.5, 'bottom')]:
            self.add(f'line y loc={y:g} spac={s:g}' + (f' tag={tag}' if tag else ''))
        self.add('region silicon xlo=left xhi=right ylo=top yhi=bottom',
                 'boundary exposed xlo=left xhi=right ylo=top yhi=top',
                 'boundary backside xlo=left xhi=right ylo=bottom yhi=bottom',
                 f'initialize boron conc={SUBSTRATE_BORON:g} orient=100')
        self.checkpoint('initial')

        # ---- wells (App. A 1.0-9.4, Fig. 1a-b)
        self.furnace('initial oxidation, target 30 nm', 'App. A 1.3', 950,
                     [(60, 'dryo2'), (20, 'nitrogen')])
        self.add('# App. A 2.0: 100 nm LPCVD nitride', 'deposit nitride thick=0.1 divisions=4')
        # App. A 3.0-6.2: the NWELL resist stays on through the implant (stripped in 6.2):
        # resist + nitride mask the p-well (80 keV P partly penetrates 100 nm nitride alone)
        if nmos:
            self.add('deposit photoresist thick=1.5 divisions=6')
        else:          # NWELL mask (dark field) opens the n-well: the whole PMOS cut
            self.add('# App. A 3.0-4.0: NWELL photo, plasma nitride etch', 'etch nitride all')
        self.implant('phosphorus', 4e12, 80, 'App. A 5.0: n-well implant')
        if nmos:
            self.add('etch photoresist all')
        self.checkpoint('nitride_mask')
        self.furnace('n-well cover oxidation', 'App. A 6.4', 950,
                     [(30, 'dryo2'), (175, 'weto2'), (30, 'dryo2'), (20, 'nitrogen')])
        self.add('# App. A 7.1-7.2: 40 s 10:1 BHF (oxynitride) and hot phosphoric nitride strip',
                 'etch oxide dry thick=0.005', 'etch nitride all')
        self.implant('boron', 3e12, 80, 'App. A 8.0: p-well implant, self-aligned (n-well cover oxide masks)')
        self.checkpoint('nwell_cover')
        self.furnace('well drive-in', 'App. A 9.3', 1120,
                     [(240, 'dryo2'), (300, 'nitrogen')], ramp=(60, 750, 'nitrogen'))
        self.add('# App. A 9.4: strip oxide in 5:1 BHF', 'etch oxide all')
        self.checkpoint('wells')

        # ---- isolation (App. A 10.0-18.2, Fig. 1b-c)
        self.furnace('pad oxidation, target 30 nm', 'App. A 10.3', 950,
                     [(60, 'dryo2'), (30, 'nitrogen')])
        self.add('# App. A 10.4: 100 nm nitride', 'deposit nitride thick=0.1 divisions=4')
        self.add('# App. A 11.0-12.0: ACTIVE photo, nitride etch (resist stays on active)')
        for lo, hi in [(-.1, .5), (2, 3), (9, 10.1)]: self.cut('nitride', lo, hi)
        field = [(-.1, .5), (2, 3), (9, 10.1)]
        if nmos:   # PFIELD photo covers the n-well only: the NMOS field is open
            self.resist(field)
            self.implant('boron', 1.5e13, 70, 'App. A 13.0-14.0: p-well field implant')
            self.add('etch photoresist all')
        else:      # NWELL photo opens the n-well field; active is masked by nitride
            self.resist(field)
            self.implant('phosphorus', 3e12, 40, 'App. A 15.0-16.0: n-well field implant')
            self.add('etch photoresist all')
        self.checkpoint('locos_mask')
        self.add('# Stress coefficients from SUPREM example 9, not calibrated to this process.',
                 'oxide Vc=300 Vr=30 Vd=25 stress.dep=true',
                 'method viscous oxide.rel=1e-2 grid.oxide=0.04')
        self.furnace('LOCOS wet oxidation, target 650 nm', 'App. A 17.3', 950,
                     [(5, 'dryo2'), (280, 'weto2'), (5, 'dryo2'), (20, 'nitrogen')])
        self.add('# App. A 18.1-18.2: 60 s 10:1 BHF (oxynitride), phosphoric nitride strip',
                 'etch oxide dry thick=0.008', 'etch nitride all')
        self.checkpoint('locos')

        # ---- channel (App. A 19.0-23.0, Fig. 1c)
        self.add('# Thin post-LOCOS oxides: vertical growth approximation.',
                 'method fermi vertical grid.oxide=0.04',
                 '# App. A 19.2: 10:1 BHF until the controls dewet (pad oxide cleared)',
                 'etch oxide dry thick=0.035')
        self.furnace('sacrificial oxide, target 20 nm', 'App. A 19.3', 950,
                     [(30, 'dryo2'), (30, 'nitrogen')])
        self.checkpoint('sacrificial')
        if nmos:
            self.implant('boron', 8e11, 120, 'App. A 21.0(1): n-channel punch-through')
            self.implant('boron', 1.9e12, 30, 'App. A 21.0(2): n-channel threshold adjust')
        else:
            self.implant('phosphorus', 1e12, 190, 'App. A 23.0(1): p-channel punch-through')
            self.implant('boron', 2.4e12, 20, 'App. A 23.0(2): p-channel threshold adjust')
        self.checkpoint('threshold')

        # ---- gate (App. A 24.0-26.0, Fig. 1d)
        self.add('# App. A 24.3: 10:1 HF until dewet (~1 min): sacrificial oxide cleared',
                 'etch oxide dry thick=0.025')
        self.furnace('gate oxidation, target 20 nm', 'App. A 24.4', 950,
                     [(30, 'dryo2'), (30, 'nitrogen')])
        self.checkpoint('gate_oxide')
        self.add('# App. A 24.5: 450 nm in-situ phosphorus-doped poly at 610 C (doping assumed, README)',
                 f'deposit poly thick=0.45 divisions=9 phosphorus conc={POLY_PHOSPHORUS:g}',
                 '# App. A 25.0-26.1: POLY photo, plasma poly etch (1 um gate)',
                 'etch poly left p1.x=5.5', 'etch poly right p1.x=6.5')
        self.checkpoint('gate')
        self.furnace('poly reoxidation / capacitor oxide', 'App. A 27.3', 900,
                     [(30, 'dryo2'), (20, 'nitrogen')])
        self.add('# App. A 27.5-29.2: poly-2 is deposited and removed outside the capacitors: '
                 'no effect on this cut')
        self.checkpoint('reox')

        # ---- source/drain (App. A 30.0-34.0, Fig. 1d)
        n_sd, p_sd = [(3, 9)], [(.5, 2)]          # S/D on the active island, tie on the other
        if not nmos: n_sd, p_sd = p_sd, n_sd
        self.resist(n_sd)
        self.implant('arsenic', 5e15, 100, 'App. A 30.0-31.0: N+ S/D implant (self-aligned to the gate)')
        self.add('etch photoresist all')
        self.furnace('N+ S/D anneal', 'App. A 32.4', 900, [(30, 'nitrogen')])
        self.resist(p_sd)
        self.implant('boron', 5e15, 20, 'App. A 33.0-34.0: P+ S/D implant')
        self.add('etch photoresist all')
        self.checkpoint('source_drain')

        # ---- dielectric, contacts, metal (App. A 35.0-42.0, Fig. 1e)
        self.add('# App. A 35.3: 700 nm PSG at 450 C (phosphorus in the glass not modelled)',
                 'deposit oxide thick=0.7 divisions=10 space=0.06')
        self.furnace('PSG densification', 'App. A 35.4', 900,
                     [(5, 'dryo2'), (20, 'weto2'), (5, 'dryo2')])
        self.checkpoint('psg')
        self.add('# App. A 36.0-37.0: CONT photo, contact plasma etch')
        self.add('deposit photoresist thick=1.5 divisions=6')
        for lo, hi in [(.75, 1.75), (3.75, 4.75), (5.55, 6.45), (7.25, 8.25)]:
            self.cut('photoresist', lo, hi, top=-6)
        self.add('etch oxide dry thick=1.6', 'etch photoresist all')
        self.checkpoint('contacts')
        self.add('# App. A 39.0-41.0: 600 nm Al/2% Si, METAL1 photo, plasma Al etch',
                 'deposit aluminum thick=0.6 divisions=8 space=0.06')
        for lo, hi in [(-.1, .5), (2, 3.4), (5, 5.25), (6.75, 7), (8.8, 10.1)]:
            self.cut('aluminum', lo, hi, top=-6, bottom=1)
        self.furnace('sinter in forming gas (as N2)', 'App. A 42.0', 400, [(20, 'nitrogen')])
        self.checkpoint('metal1')
        self.add(f'structure outfile={self.device}.str', 'quit')
        return '\n'.join(self.lines) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--output', type=Path, default=HERE)
    a = ap.parse_args()
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    meta = {'source': 'process_flows/UCB/ERL-00-61.pdf (UCB/ERL M00/61, Appendix A process v5.0)',
            'gate_length_um': 1.0, 'substrate_boron_cm3': SUBSTRATE_BORON,
            'poly_phosphorus_cm3': POLY_PHOSPHORUS, 'checkpoints': CHECKPOINTS, 'devices': {}}
    for device in ['nmos', 'pmos']:
        d = Deck(device)
        (out / f'{device}.in').write_text(d.build())
        meta['devices'][device] = {'recipes': d.recipes}
    (out / 'process.json').write_text(json.dumps(meta, indent=1) + '\n')
    print('wrote', ', '.join(f'{d}.in' for d in meta['devices']), 'and process.json to', out)


if __name__ == '__main__':
    main()
