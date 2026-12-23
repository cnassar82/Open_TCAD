"""Stop a SUPREM-IV case early instead of letting it burn hours (used by runner.Job).

A case is stopped, and the reason recorded, when
  - the mesh blows up: a diffusion solved on more than max_points ('np N' in the log), or a mesh
    event ('points A -> B') above max_event_points (a silicide step legitimately passes ~56k points);
  - it hangs: the log has not grown for stall_s seconds;
  - it crawls (off by default): the median wall time between the last `window` diffusion steps
    ('Solving' lines) is above step_s seconds;
  - it runs longer than the per-case time limit (hours; 0 = none).
The limits are the Settings of the Wafer Fab page ("Run limits"). The crawl rule is off by default (step_s 0, v0.15):
wall time per step depends on the computer's load as much as on the run. The same healthy oxidizing ramp
took a worst 8-step median of 37 s on an idle 8-core machine and 90-97 s with seven examples running, and
the run that motivated the rule (~180 s per step) was barely slower than that. A runaway step is still
stopped by SUPREM-IV's own retry budget, a hang by stall_s and a mesh blow-up by the point limits.
"""

from __future__ import annotations

import re
import statistics
import time
from pathlib import Path

NP = re.compile(r"np (\d+)")
POINTS = re.compile(r"points (\d+) -> (\d+)")
DEFAULTS = {"max_points": 50000, "max_event_points": 150000, "stall_s": 1800.0, "step_s": 0.0, "window": 8,
            "case_hours": 0.0}
LABELS = {
    "max_points": "Stop when a diffusion is solved on more points than",
    "max_event_points": "Stop when a mesh event makes more points than",
    "stall_s": "Stop when the log is silent for (s)",
    "step_s": "Stop when diffusion steps take longer than (s, median; 0 = off)",
    "window": "Diffusion steps in that median",
    "case_hours": "Stop a case after (hours, 0 = no limit)",
}


def limits(saved=None):
    """The run limits: saved Settings values over the defaults (invalid values keep the default)."""
    result = dict(DEFAULTS)
    for key, value in (saved or {}).items():
        if key in DEFAULTS:
            try:
                number = type(DEFAULTS[key])(value)
            except (TypeError, ValueError):
                continue
            if number >= 0:
                result[key] = number
    return result


class RunGuard:
    def __init__(self, log: Path, settings=None, *, clock=time.monotonic):
        self.log = Path(log)
        self.limits = limits(settings)
        self.clock = clock
        self.started = self.last_growth = clock()
        self.position = 0
        self.partial = b""
        self.steps = []
        self.peak = self.event_peak = 0

    def check(self) -> str | None:
        """Read new log output; return why the case should stop, or None."""
        now = self.clock()
        try:
            size = self.log.stat().st_size
        except OSError:
            size = 0
        if size > self.position:
            with self.log.open("rb") as stream:
                stream.seek(self.position)
                chunk = stream.read()
                self.position = stream.tell()          # may be past `size`: the simulator writes on
            self.last_growth = now
            *lines, self.partial = (self.partial + chunk).split(b"\n")      # the last line may be half written
            for line in (raw.decode("utf-8", errors="replace") for raw in lines):
                self.peak = max([self.peak, *(int(m[1]) for m in NP.finditer(line))])
                self.event_peak = max([self.event_peak, *(int(m[2]) for m in POINTS.finditer(line))])
                if line.startswith("Solving"):
                    self.steps.append(now)
        limit = self.limits
        if self.peak > limit["max_points"]:
            return f"mesh blow-up: a diffusion on {self.peak} points > {limit['max_points']}"
        if self.event_peak > limit["max_event_points"]:
            return f"mesh blow-up: a mesh event made {self.event_peak} points > {limit['max_event_points']}"
        if limit["stall_s"] and now - self.last_growth > limit["stall_s"]:
            return f"hang: no log output for {now - self.last_growth:.0f} s"
        window = int(limit["window"])
        if limit["step_s"] and window and len(self.steps) > window:
            gaps = [b - a for a, b in zip(self.steps[-window - 1:-1], self.steps[-window:])]
            median = statistics.median(gaps)
            if median > limit["step_s"]:
                return f"crawl: median {median:.0f} s per diffusion step over the last {window}"
        if limit["case_hours"] and now - self.started > limit["case_hours"] * 3600:
            return f"time limit: the case ran longer than {limit['case_hours']:g} h"
        return None
