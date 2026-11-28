"""Genius DD sweeps on the UCB CMOS baseline cuts (ERL M00/61; W/L = 10/1 um, 200 A gate oxide,
n+ poly on both devices), with the App. B protocol: Vt by linear extrapolation at |VDS| = 25 mV,
saturation at 5 V for K', body effect up to |VSB| = 5 V for gamma.
Structures: UCB NMOS (ucb_flows4, resumed from contacts) and PMOS (ucb_flows3), 2026-11-28 builds."""
import os, json, subprocess, hashlib, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

root = Path('/home/chris/Open_TCAD'); here = Path(__file__).resolve().parent
export = here / 'export'
runtime = root / 'suprem4/experiments/rit_electrical_20261116/genius_runtime'; binary = runtime / 'bin/genius.LINUX'
env = {k: v for k, v in os.environ.items() if k != 'DISPLAY'}   # hwloc GL plugin blocks on X
env.update({'GENIUS_DIR': str(runtime), 'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'HWLOC_COMPONENTS': '-gl'})

def scan(name, v0, step, v1, prefix):
    return f'SOLVE Type=DC Vscan={name} Vstart={v0:g} Vstep={step:g} Vstop={v1:g} out.prefix={prefix}\n'

import sys
# App. B: gamma1 from VBS 1.0..2.2 V, gamma2 from 4.0..5.0 V (0.2 V steps); argv: 'body2' runs only VSB 2.2, 4.0
VSB = (2.2, 4.0) if 'body2' in sys.argv else (1.0, 2.5, 5.0)
jobs = []
for dev in ('nmos', 'pmos'):
    s = 1 if dev == 'nmos' else -1
    base = (export / dev / 'equilibrium.in').read_text().split('EXPORT ')[0]
    # linear and saturation transfer
    for vd, tag in ([] if 'body2' in sys.argv else  ((0.025, 'lin'), (5.0, 'sat'))):
        jobs.append((dev, f'transfer_{tag}', base + scan('Drain', 0, s * (0.25 if vd > 1 else 0.005), s * vd, 'drain_prep')
                     + scan('Gate', 0, s * 0.05, s * 5, 'transfer') + 'END\n'))
    # body effect: reverse body bias first, then the low drain bias, then the gate
    for vsb in VSB:
        jobs.append((dev, f'body_vsb{vsb:g}'.replace('.', 'p'),
                     base + scan('Body', 0, -s * 0.25, -s * vsb, 'body_prep') + scan('Drain', 0, s * 0.005, s * 0.025, 'drain_prep')
                     + scan('Gate', 0, s * 0.05, s * 5, 'transfer') + 'END\n'))
    # off-state leg (buried-channel PMOS may conduct at VG = 0)
    if 'body2' not in sys.argv: jobs.append((dev, 'transfer_neg', base + scan('Drain', 0, s * 0.005, s * 0.025, 'drain_prep')
                 + scan('Gate', 0, -s * 0.05, -s * 2, 'transfer') + 'END\n'))

def run(job):
    dev, name, deck = job; d = here / dev / name; d.mkdir(parents=True, exist_ok=True)
    (d / 'device.tif').write_bytes((export / dev / 'device.tif').read_bytes()); (d / 'device.in').write_text(deck)
    t = time.monotonic()
    with (d / 'stdout.log').open('w') as log:
        try: code = subprocess.run(['nice', str(binary), '-i', 'device.in'], cwd=d, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=3600).returncode
        except subprocess.TimeoutExpired: code = None
    rec = {'device': dev, 'case': name, 'returncode': code, 'elapsed_seconds': round(time.monotonic() - t, 1),
           'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest(), 'deck_sha256': hashlib.sha256(deck.encode()).hexdigest()}
    (d / 'execution.json').write_text(json.dumps(rec, indent=2) + '\n'); print(rec, flush=True); return rec

with ThreadPoolExecutor(5) as p: res = list(p.map(run, jobs))
(here / ('executions_body2.json' if 'body2' in sys.argv else 'executions.json')).write_text(json.dumps(res, indent=2) + '\n')
