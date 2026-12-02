#!/usr/bin/env python3
"""Watchdog for long SUPREM-IV runs (2026-12-02): stop a run early instead of letting it burn hours.

A run is stopped (SIGTERM, then SIGKILL) and the reason written to <log>.watchdog when
  - the mesh blows up: a diffusion solved on more than max_points ('np N'), or a mesh event ('points A -> B')
    above max_event_points (the silicide step legitimately passes ~56k points; nothing is solved on it);
  - it hangs: the log has not grown for stall_s seconds;
  - it crawls: the median wall time between the last `window` diffusion steps ('Solving' lines)
    is above step_s seconds (the CMOS161 PMOS TEOS anneal on the old mesh: ~180 s per step, hours per anneal).

Library: start(proc, log_path, **limits) -> thread; the reason (or None) is in thread.reason.
CLI (attach to a running process):  run_watchdog.py --pid PID --log suprem4.log [--max-points ...]
Defaults (environment overrides): SUPREM4_WATCH_MAX_POINTS 50000, SUPREM4_WATCH_MAX_EVENT_POINTS 150000, SUPREM4_WATCH_STALL_S 1800,
SUPREM4_WATCH_STEP_S 90, SUPREM4_WATCH_WINDOW 8; SUPREM4_WATCH=0 disables it.
"""
import argparse
import os
import re
import signal
import statistics
import threading
import time
from pathlib import Path

NP = re.compile(r'np (\d+)')
PTS = re.compile(r'points (\d+) -> (\d+)')


def limits_from_env():
    e = os.environ.get
    return dict(max_points=int(e('SUPREM4_WATCH_MAX_POINTS', 50000)),
                max_event_points=int(e('SUPREM4_WATCH_MAX_EVENT_POINTS', 150000)), stall_s=float(e('SUPREM4_WATCH_STALL_S', 1800)),
                step_s=float(e('SUPREM4_WATCH_STEP_S', 90)), window=int(e('SUPREM4_WATCH_WINDOW', 8)))


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _stop(pid):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.kill(pid, sig)
        except OSError:
            return
        for _ in range(20):
            if not _alive(pid):
                return
            time.sleep(0.5)


def watch(pid, log_path, max_points=50000, max_event_points=150000, stall_s=1800, step_s=90, window=8, poll=10,
          is_done=None):
    """blocks until the process ends or is stopped; returns the reason it was stopped (or None)"""
    log_path = Path(log_path)
    pos, last_growth, steps, peak, event_peak = 0, time.time(), [], 0, 0
    done = is_done or (lambda: not _alive(pid))
    while not done():
        time.sleep(poll)
        now = time.time()
        try:
            size = log_path.stat().st_size
        except OSError:
            size = 0
        if size > pos:
            with open(log_path, 'r', errors='replace') as f:
                f.seek(pos)
                chunk = f.read()
            pos = size
            last_growth = now
            for line in chunk.splitlines():
                for m in NP.finditer(line):
                    peak = max(peak, int(m.group(1)))
                for m in PTS.finditer(line):
                    event_peak = max(event_peak, int(m.group(2)))
                if line.startswith('Solving'):
                    steps.append(now)   # poll granularity: several steps in one chunk share a time
        reason = None
        if peak > max_points:
            reason = f'mesh blow-up: a diffusion on {peak} points > {max_points}'
        elif event_peak > max_event_points:
            reason = f'mesh blow-up: a mesh event made {event_peak} points > {max_event_points}'
        elif now - last_growth > stall_s:
            reason = f'hang: no log output for {now - last_growth:.0f} s'
        elif len(steps) > window:
            gaps = [b - a for a, b in zip(steps[-window - 1:-1], steps[-window:])]
            med = statistics.median(gaps)
            if med > step_s:
                reason = f'crawl: median {med:.0f} s per diffusion step over the last {window} (> {step_s:g} s)'
        if reason:
            Path(str(log_path) + '.watchdog').write_text(reason + '\n')
            _stop(pid)
            return reason
    return None


def start(proc, log_path, **limits):
    """watch a subprocess.Popen in a daemon thread"""
    lim = dict(limits_from_env(), **limits)
    t = threading.Thread(daemon=True)
    t.reason = None

    def run():
        t.reason = watch(proc.pid, log_path, is_done=lambda: proc.poll() is not None, **lim)
    t.run = run
    t.start()
    return t


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--pid', type=int, required=True)
    p.add_argument('--log', required=True)
    d = limits_from_env()
    p.add_argument('--max-points', type=int, default=d['max_points'])
    p.add_argument('--max-event-points', type=int, default=d['max_event_points'])
    p.add_argument('--stall-s', type=float, default=d['stall_s'])
    p.add_argument('--step-s', type=float, default=d['step_s'])
    p.add_argument('--window', type=int, default=d['window'])
    a = p.parse_args()
    r = watch(a.pid, a.log, a.max_points, a.max_event_points, a.stall_s, a.step_s, a.window)
    print(r or 'process ended normally')
