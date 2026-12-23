#!/usr/bin/env python3
"""Run limits in the workbench: mesh blow-up, hang, crawl, time limit, and a guarded Job."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
CONFIG = tempfile.mkdtemp()
os.environ['XDG_CONFIG_HOME'] = CONFIG   # before tcad_paths is imported: settings go to a scratch folder
sys.path[:0] = [str(ROOT / 'workbench')]
from run_guard import RunGuard, limits  # noqa: E402
import runner  # noqa: E402
import tcad_paths  # noqa: E402


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def main():
    assert limits({'max_points': '1000', 'window': 'x', 'stall_s': -1})['max_points'] == 1000
    assert limits({'window': 'x'})['window'] == 8 and limits({'stall_s': -1})['stall_s'] == 1800
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / 'run.log'
        clock = Clock()
        guard = RunGuard(log, {'max_points': 1000, 'stall_s': 100, 'step_s': 10, 'window': 2, 'case_hours': 1},
                         clock=clock)
        log.write_text('np 500\nSolving 1\n')
        assert guard.check() is None
        clock.now = 50
        log.write_text(log.read_text() + 'Solving 2\n')
        assert guard.check() is None
        clock.now = 99
        log.write_text(log.read_text() + 'Solving 3\n')
        assert guard.check().startswith('crawl'), guard.check()
        # Default limits: slow steps alone never stop a run (wall time per step follows the machine's load).
        assert limits()['step_s'] == 0
        slow = Path(tmp) / 'slow.log'
        slow.write_text('np 500\n')
        guard = RunGuard(slow, {}, clock=clock)
        for step in range(20):
            clock.now += 200
            slow.write_text(slow.read_text() + f'Solving {step}\n')
            assert guard.check() is None, guard.check()
        guard = RunGuard(log, {'stall_s': 100}, clock=clock)
        assert guard.check() is None
        clock.now += 101
        assert guard.check().startswith('hang')
        guard = RunGuard(log, {'stall_s': 0, 'step_s': 0, 'case_hours': 0.5}, clock=clock)
        guard.check()
        clock.now += 1801
        assert guard.check().startswith('time limit')
        log.write_text(log.read_text() + 'points 1000 -> 200000\n')
        assert RunGuard(log, {}, clock=clock).check().startswith('mesh blow-up: a mesh event')

        # A guarded SUPREM4 job: a fake simulator that reports a 60k-point diffusion and keeps running.
        tcad_paths.save_settings({'run_limits': {'max_points': 50000}})
        fake = Path(tmp) / 'fake_suprem4'
        fake.write_text('#!/bin/sh\necho "np 60000"\nsleep 60\n')
        fake.chmod(0o755)
        # a line written in two parts, and output added while the log is read, count once
        log = Path(tmp) / 'parts.log'
        log.write_text('Solving a\nSolv')
        guard = RunGuard(log, {}, clock=lambda: 0.0)
        guard.check()
        assert len(guard.steps) == 1
        with log.open('a') as stream:
            stream.write('ing b\nSolving c\n')
        guard.check()
        guard.check()
        assert len(guard.steps) == 3, guard.steps
        folder = Path(tmp) / 'batch'
        (folder / 'case-001').mkdir(parents=True)
        (folder / 'case-001' / 'deck.in').write_text('quit\n')
        batch = {'engine': 'SUPREM4', 'binary': str(fake), 'deck': 'deck.in', 'inputs': [], 'env': {},
                 'cases': [{'name': 'case-001', 'values': {}, 'status': 'Queued'}]}
        job = runner.Job(folder, batch)
        deadline = time.monotonic() + 30
        while not job.done and time.monotonic() < deadline:
            job.tick()
            time.sleep(0.2)
        case = batch['cases'][0]
        assert job.done and case['status'] == 'Failed', case
        assert 'mesh blow-up' in case['error'] and (folder / 'case-001/run.log.watchdog').is_file(), case
        assert json.loads((folder / 'batch.json').read_text())['cases'][0]['status'] == 'Failed'
    print('PASS run limits: blow-up, hang, crawl, time limit; a guarded job stops and is marked failed')


if __name__ == '__main__':
    main()
