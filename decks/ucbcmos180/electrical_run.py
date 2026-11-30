"""Genius DD sweeps on the UCB CMOS180 STI cuts, for the Table 6 parameters (EECS-2008-168):
low-drain transfer (|Vd| = 50 mV) at |Vbs| = 0, 1, 3 V, high-drain transfer (|Vd| = 3.3 V), and a
negative gate leg for the subthreshold slope.  Run from the electrical folder: export/ holds
prepare_electrical.py's output.  Environment: DEVICES, VBS (|Vbs| list, default '0 1 3'),
IDVD_VG (gate voltages of optional Id-Vd output curves to |Vd| = 4 V, e.g. '1 2 3 4'),
GENIUS_JOBS (parallel Genius runs, default 6), GENIUS_TIMEOUT (seconds per run, default 5400)."""
import os, json, subprocess, hashlib, time, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

root = Path('/home/chris/Open_TCAD'); here = Path.cwd()
export = here / 'export'
runtime = root / 'suprem4/experiments/rit_electrical_20261116/genius_runtime'; binary = runtime / 'bin/genius.LINUX'
env = {k: v for k, v in os.environ.items() if k != 'DISPLAY'}
env.update({'GENIUS_DIR': str(runtime), 'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'HWLOC_COMPONENTS': '-gl'})

def scan(name, v0, step, v1, prefix):
    return f'SOLVE Type=DC Vscan={name} Vstart={v0:g} Vstep={step:g} Vstop={v1:g} out.prefix={prefix}\n'

jobs = []
for dev in os.environ.get('DEVICES', 'nmos pmos').split():
    s = 1 if dev == 'nmos' else -1
    base = (export / dev / 'equilibrium.in').read_text().split('EXPORT ')[0]
    for vbs in map(float, os.environ.get('VBS', '0 1 3').split()):   # reverse body bias: NMOS body negative, PMOS positive
        pre = scan('Body', 0, -s * 0.25, -s * vbs, 'body_prep') if vbs else ''
        jobs.append((dev, f'lin_vbs{vbs:g}', base + pre + scan('Drain', 0, s * 0.01, s * 0.05, 'drain_prep')
                     + scan('Gate', 0, s * 0.025, s * 3.3, 'transfer') + 'END\n'))
    jobs.append((dev, 'sat', base + scan('Drain', 0, s * 0.25, s * 3.3, 'drain_prep') + scan('Gate', 0, s * 0.05, s * 3.3, 'transfer') + 'END\n'))
    for vg in map(float, os.environ.get('IDVD_VG', '').split()):   # output curves (e.g. '1 2 3 4')
        jobs.append((dev, f'idvd_vg{vg:g}', base + scan('Gate', 0, s * 0.1, s * vg, 'gate_prep')
                     + scan('Drain', 0, s * 0.05, s * 4.0, 'output') + 'END\n'))
    jobs.append((dev, 'neg', base + scan('Drain', 0, s * 0.01, s * 0.05, 'drain_prep') + scan('Gate', 0, -s * 0.025, -s * 1.0, 'transfer') + 'END\n'))

def run(job):
    dev, name, deck = job; d = here / dev / name; d.mkdir(parents=True, exist_ok=True)
    (d / 'device.tif').write_bytes((export / dev / 'device.tif').read_bytes()); (d / 'device.in').write_text(deck)
    t = time.monotonic()
    with (d / 'stdout.log').open('w') as log:
        try: code = subprocess.run(['nice', str(binary), '-i', 'device.in'], cwd=d, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=float(os.environ.get('GENIUS_TIMEOUT', 5400))).returncode
        except subprocess.TimeoutExpired: code = None
    rec = {'device': dev, 'case': name, 'returncode': code, 'elapsed_seconds': round(time.monotonic() - t, 1)}
    (d / 'execution.json').write_text(json.dumps(rec, indent=2) + '\n'); print(rec, flush=True); return rec

with ThreadPoolExecutor(int(os.environ.get('GENIUS_JOBS', 6))) as p: res = list(p.map(run, jobs))
(here / 'executions.json').write_text(json.dumps(res, indent=2) + '\n')
