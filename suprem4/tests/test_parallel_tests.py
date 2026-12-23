#!/usr/bin/env python3
"""Process-to-device runs: a device's Genius tests run side by side, at most genius_workers() at once, and
overlap the next case's SUPREM-IV process."""
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
os.environ['XDG_CONFIG_HOME'] = tempfile.mkdtemp()
os.environ.pop('TCAD_GENIUS_CORES', None)      # the test sets it itself
sys.path[:0] = [str(ROOT / 'workbench'), str(ROOT / 'suprem_viewer')]
import device_deck  # noqa: E402
import implant_study as I  # noqa: E402


class FakeJob:
    """A Genius test that finishes after `ticks` polls."""
    running = 0
    peak = 0

    def __init__(self, folder, ticks):
        self.folder, self.left, self.started, self.canceled = folder, ticks, False, False
        self.batch = {"cases": [{"name": "case-001", "status": "Running"}]}

    @property
    def done(self):
        return self.left <= 0

    def tick(self):
        if not self.started:
            self.started = True
            FakeJob.running += 1
            FakeJob.peak = max(FakeJob.peak, FakeJob.running)
        self.left -= 1
        if self.done:
            FakeJob.running -= 1
            self.batch["cases"][0].update(status="Canceled" if self.canceled else "Completed", elapsed=1.0)
        return True

    def cancel(self):
        self.canceled, self.left = True, 0
        if self.started:
            FakeJob.running -= 1
        self.batch["cases"][0].update(status="Canceled")


def study(folder, tests):
    job = I.StudyJob(folder, {"cases": [], "flow": True}, {})
    job.write_results = lambda: None
    case = {"name": "case-001", "values": {}, "status": "Running"}
    (folder / "case-001" / "electrical").mkdir(parents=True, exist_ok=True)
    job.process_job.index = 0   # no process cases: the process phase is done
    job.add_device(case, [(device_deck.CUSTOM, f"t{i}", FakeJob(folder / "case-001" / "electrical" / f"t{i}", n))
                          for i, n in enumerate(tests)])
    return job, case


class FakeProcess:
    """The SUPREM-IV process of several cases, each finishing after `ticks` polls."""

    def __init__(self, folder, batch, ticks):
        self.folder, self.batch, self.ticks, self.index, self.left, self.process = folder, batch, ticks, 0, ticks, None
        self.log = []   # (case index, Genius tests running) at each poll

    @property
    def done(self):
        return self.index == len(self.batch["cases"])

    def tick(self):
        self.process = object()
        self.log.append((self.index, FakeJob.running))
        self.left -= 1
        if self.left == 0:
            case = self.batch["cases"][self.index]
            (self.folder / case["name"]).mkdir(parents=True, exist_ok=True)
            (self.folder / case["name"] / I.OUTPUT).write_text("final checkpoint\n")
            case["status"] = "Completed"
            self.index, self.left, self.process = self.index + 1, self.ticks, None
        return True

    def cancel(self):
        self.index = len(self.batch["cases"])


def overlap(folder):
    """Case 2's process runs while case 1's Genius tests do; every case finishes."""
    cases = [{"name": f"case-00{i}", "values": {}, "status": "Queued", "phase": "process"} for i in (1, 2, 3)]
    batch = {"cases": cases, "flow": False}
    job = I.StudyJob(folder, batch, {})
    job.write_results = lambda: None
    job.process_job = FakeProcess(folder, batch, 3)

    def setup(case):
        (folder / case["name"] / "electrical").mkdir(parents=True, exist_ok=True)
        job.add_device(case, [(device_deck.CUSTOM, f"t{i}", FakeJob(folder / case["name"] / "electrical" / f"t{i}", 6))
                              for i in range(3)])
    job.setup_device = setup
    for _ in range(200):
        if job.done:
            break
        job.tick()
    assert job.done and all(c["status"] == "Completed" and c["phase"] == "done" for c in cases), cases
    assert any(index == 1 and running > 0 for index, running in job.process_job.log), job.process_job.log
    assert all(len(c["responses"]) == 3 for c in cases)


def main():
    folder = Path(tempfile.mkdtemp())
    os.environ["TCAD_GENIUS_JOBS"] = "2"
    assert I.genius_workers() == 2
    job, case = study(folder, [3, 1, 2, 4, 1])
    for _ in range(50):
        if job.done:
            break
        job.tick()
    assert job.done and case["status"] == "Completed" and case["phase"] == "done", case
    assert sorted(case["responses"]) == ["t0", "t1", "t2", "t3", "t4"], case["responses"]
    assert FakeJob.peak == 2, FakeJob.peak                          # two at a time, never more
    assert case["elapsed"] == 5.0

    FakeJob.running = FakeJob.peak = 0                              # cancel: the queued tests never start
    job, case = study(folder, [5, 5, 5, 5])
    job.tick()
    job.cancel()
    job.tick()
    assert job.done and case["status"] == "Canceled", case
    assert len(case["responses"]) == 2, case["responses"]

    FakeJob.running = FakeJob.peak = 0                              # process overlaps the earlier tests
    overlap(folder)
    assert FakeJob.peak == 2, FakeJob.peak

    del os.environ["TCAD_GENIUS_JOBS"]
    assert I.genius_workers() == max(1, (os.cpu_count() or 2) - 1)
    print("PASS parallel Genius tests: worker limit, completion, cancel, overlap with the next process")
    multicore()


def multicore():
    """Genius CPU cores (MPI): the setting, the mpirun launcher, and side-by-side tests sharing the cores."""
    import shutil
    import tcad_paths
    cpus = os.cpu_count() or 1
    assert tcad_paths.genius_cores() == 1 and tcad_paths.genius_launcher(1) == []
    tcad_paths.save_settings({"genius_cores": 2})
    try:
        assert tcad_paths.genius_cores() == min(2, cpus)
        assert I.genius_workers() == max(1, (cpus - 1) // min(2, cpus))
        os.environ["TCAD_GENIUS_CORES"] = "999"                  # clamped to the machine
        assert tcad_paths.genius_cores() == cpus
        os.environ["TCAD_GENIUS_CORES"] = "x"                    # unreadable: one process
        assert tcad_paths.genius_cores() == 1
        del os.environ["TCAD_GENIUS_CORES"]
        if shutil.which("mpirun"):
            launcher = tcad_paths.genius_launcher(2)
            assert launcher[1:3] == ["-np", "2"], launcher
        else:
            try:
                tcad_paths.genius_launcher(2)
            except ValueError as error:
                assert "mpirun" in str(error)
            else:
                raise AssertionError("missing mpirun must be reported")
    finally:
        tcad_paths.save_settings({})
    print("PASS Genius CPU cores: setting, clamping, mpirun launcher, shared workers")


if __name__ == "__main__":
    main()
