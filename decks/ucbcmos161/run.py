#!/usr/bin/env python3
"""Run the UCB CMOS161 NMOS/PMOS decks in isolated folders (decks/ucbcmos180/run.py, one flow).

    run.py --output DIR [--binary suprem4/build/latest/src/suprem4] [--through CHECKPOINT]

Each device runs in DIR/<device> with the geometry core on (the decks use `regrid`) and the
key/model/implant data of the binary's own build.  --through stops after that checkpoint
(cheap smoke runs).  DIR/results.json lists the checkpoints written, time and status.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent
import sys
sys.path.insert(0, str(HERE))
from build_decks import CHECKPOINTS, Deck
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'common'))
import run_watchdog  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--binary', type=Path, default=Path(__file__).resolve().parents[2] / 'suprem4/build/latest/src/suprem4',
                   help='SUPREM build (default: suprem4/build/latest, from tools/build_native64.py)')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--devices', nargs='+', choices=['nmos', 'pmos'], default=['nmos', 'pmos'])
    p.add_argument('--layout', choices=['transistor', 'cv', 'sd'], default='transistor',
                   help='cv: the C-V column (Fig. 10), sd: a source/drain column; device folders <device>_<layout>')
    p.add_argument('--through', choices=CHECKPOINTS, default='silicide')
    p.add_argument('--timeout', type=float, default=60000)
    p.add_argument('--resume', type=Path, help='previous run folder (device subfolders) to continue from')
    p.add_argument('--after', choices=CHECKPOINTS, help='continue after this checkpoint of --resume')
    a = p.parse_args()
    binary = a.binary.resolve()
    data = binary.parent.parent / 'data'
    out = a.output.resolve()
    out.mkdir(parents=True, exist_ok=True)

    def run(device):
        case = device + ('' if a.layout == 'transistor' else f'_{a.layout}')
        d = out / case
        d.mkdir(exist_ok=True)
        text = Deck(device, a.layout).build()
        if a.through != 'metal1':   # cut the deck after the requested checkpoint
            mark = f'structure outfile={a.through}.str\n'
            text = text[:text.index(mark) + len(mark)] + 'quit\n'
        if a.resume:   # settings so far + the saved checkpoint + the rest of the deck
            mark = f'structure outfile={a.after}.str\n'
            before, rest = text[:text.index(mark)], text[text.index(mark) + len(mark):]
            settings = [l for l in before.splitlines()
                        if l.startswith(('method ', 'oxide ', 'option ', 'boron ', 'phosphorus ', 'arsenic '))]
            text = '\n'.join(settings) + f'\nstructure infile={a.after}.str\n' + rest
            for c in CHECKPOINTS[:CHECKPOINTS.index(a.after) + 1]:
                src = a.resume.resolve() / device / f'{c}.str'
                if src.exists(): (d / f'{c}.str').write_bytes(src.read_bytes())
        (d / f'{case}.in').write_text(text)
        env = dict(os.environ)
        for key, name in [('SUP4KEYFILE', 'suprem.uk'), ('KEYFILE', 'suprem.uk'), ('SUP4MODELRC', 'modelrc'),
                          ('SUP4IMPDATA', 'sup4gs.imp'), ('IMPFILE', 'sup4gs.imp')]:
            env[key] = str(data / name)
        env.setdefault('SUPREM4_GEOMETRY_CORE', '1')
        # inert anneals below 700 C leave the dopants alone: the 650 C silicide RTA is the last anneal
        # of this flow (the default from 2026-11-30 builds; set here for older binaries)
        env.setdefault('SUPREM4_MIN_DIFFUSION_TEMP', '700')
        tmp = Path('/dev/shm') / f'ucb161_{os.getpid()}_{device}'
        tmp.mkdir(exist_ok=True)
        env['SUPREM4_CORE_TMP'] = str(tmp)
        t0 = time.time()
        r = {'device': device, 'binary': str(binary), 'through': a.through,
             'resumed_from': [str(a.resume), a.after] if a.resume else None,
             'input_sha256': hashlib.sha256(text.encode()).hexdigest()}
        try:
            with open(d / 'suprem4.log', 'w') as log:
                proc = subprocess.Popen([str(binary), f'{case}.in'], cwd=d, env=env, stdout=log, stderr=subprocess.STDOUT)
                # watchdog (decks/common/run_watchdog.py): stops a mesh blow-up, a hang or a crawl early
                dog = run_watchdog.start(proc, d / 'suprem4.log') if os.environ.get('SUPREM4_WATCH', '1') != '0' else None
                rc = proc.wait(timeout=a.timeout)
            r['returncode'], r['timed_out'] = rc, False
            r['watchdog'] = dog.reason if dog else None
        except subprocess.TimeoutExpired:
            proc.kill(); proc.wait()
            r['returncode'], r['timed_out'] = None, True
        r['elapsed_seconds'] = time.time() - t0
        expected = CHECKPOINTS[:CHECKPOINTS.index(a.through) + 1]
        r['checkpoints'] = [c for c in expected if (d / f'{c}.str').exists()]
        r['missing'] = [c for c in expected if c not in r['checkpoints']]
        log_text = (d / 'suprem4.log').read_text(errors='replace')
        r['errors'] = [l for l in log_text.splitlines()
                       if l.startswith(('ERROR', '*** Panic', 'panic')) or 'suprem4 panic:' in l][:20]
        if r.get('watchdog'):
            r['errors'].insert(0, 'WATCHDOG: ' + r['watchdog'])
        r['passed'] = r['returncode'] == 0 and not r['missing'] and not r['errors']
        return r

    with ThreadPoolExecutor(len(a.devices)) as ex:
        results = list(ex.map(run, a.devices))
    (out / 'results.json').write_text(json.dumps(results, indent=1) + '\n')
    for r in results:
        print(f"{r['device']}: {'PASS' if r['passed'] else 'FAIL'} {len(r['checkpoints'])} checkpoints, "
              f"{r['elapsed_seconds']:.0f} s" + (f", missing {r['missing'][0]}..." if r['missing'] else '')
              + (f", {r['errors'][0]}" if r['errors'] else ''))
    return int(not all(r['passed'] for r in results))


if __name__ == '__main__':
    raise SystemExit(main())
