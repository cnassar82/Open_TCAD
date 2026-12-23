#!/usr/bin/env python3
"""A heat-up written as separate `continue` cards leaves the wafer as close to equilibrium as a ramp does.

The bulk traps hold more interstitials at low temperature than at high.  A `continue` card at a new
temperature kept the old occupancy, so a step from 800 to 1100 C released about 1e18 interstitials per
cm3: I/I* was 16 after two minutes and boron moved 40 % further in an inert well drive.  Checks:
  1. inert steps up and down keep I/I* near 1;
  2. boron after stepped, ramped and equilibrium (`method fermi`) drives lands at the same depth;
  3. interstitials from an oxidation survive a temperature step: only the equilibrium part follows it.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import math
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from suprem_env import suprem_env

START = """option quiet
method {method} vertical grid.oxide=0.01
line x loc=0 spac=0.02 tag=l
line x loc=0.02 spac=0.02 tag=r
line y loc=0 spac=0.005 tag=t
line y loc=0.4 spac=0.02
line y loc=2 spac=0.1
line y loc=8 spac=1 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
boundary exposed xlo=l xhi=r ylo=t yhi=t
boundary backside xlo=l xhi=r ylo=b yhi=b
initialize boron conc=1e15 orient=100
"""
IMPLANT = "implant boron dose=2e13 energy=35 pearson\n"
STEPS = "".join(f"diffuse time={t} temp={c} nitrogen{' continue' if i else ''}\n"
                for i, (t, c) in enumerate(((15, 800), (5, 850), (5, 950), (5, 1050))))
DOWN = "".join(f"diffuse time=5 temp={c} nitrogen continue\n" for c in (1000, 900, 800))
DRIVE = """diffuse time=2 temp=1100 nitrogen continue
structure outfile=early.str
diffuse time=58 temp=1100 nitrogen continue
structure outfile=drive.str
"""
CASES = {
    "steps": START.format(method="two.dim") + IMPLANT + STEPS + DRIVE + DOWN + "structure outfile=down.str\nquit\n",
    "ramp": START.format(method="two.dim") + IMPLANT + "diffuse time=30 temp=800 t.final=1100 nitrogen\n" + DRIVE + "quit\n",
    "equilibrium": START.format(method="fermi") + IMPLANT + STEPS + DRIVE + "quit\n",
    "oxidation": START.format(method="two.dim") + """diffuse time=30 temp=900 dryo2
structure outfile=before.str
diffuse time=0.0001 temp=950 nitrogen continue
structure outfile=after.str
quit
""",
}
INTERSTITIAL, BORON = 1, 5      # solution numbers of a structure file


def run(binary, folder, name):
    work = folder / name
    work.mkdir()
    result = subprocess.run([str(binary)], input=CASES[name], text=True, cwd=work, env=suprem_env(binary),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=100)
    if result.returncode or "ERROR" in result.stdout:
        raise SystemExit(f"{name}: SUPREM failed\n{result.stdout[-1500:]}")
    return work


def silicon(path):
    """[(depth um, {solution number: concentration})] of the silicon nodes, surface first"""
    at, names, material, rows = {}, [], {}, []
    for line in open(path):
        p = line.split()
        if not p:
            continue
        if p[0] == "c":
            at[int(p[1])] = float(p[3])
        elif p[0] == "r":
            material[int(p[1])] = int(p[2])
        elif p[0] == "s":
            names = [int(q) for q in p[2:]]
        elif p[0] == "n" and int(p[2]) == 3:
            rows.append((at[int(p[1]) + 1], dict(zip(names, map(float, p[3:])))))
    rows.sort(key=lambda r: r[0])
    return [(y - rows[0][0], v) for y, v in rows]


def supersaturation(path, celsius, depth=2.0):
    """I/I* at the node nearest to `depth`; default modelrc equilibrium"""
    level = min(silicon(path), key=lambda r: abs(r[0] - depth))[1][INTERSTITIAL]
    return level / (3.11e19 * math.exp(-1.58 / (8.617e-5 * (celsius + 273.15))))


def junction(path, level=1e16):
    """deepest point (um) where boron falls through `level`"""
    rows = silicon(path)
    for (y0, a), (y1, b) in reversed(list(zip(rows, rows[1:]))):
        if a[BORON] >= level > b[BORON]:
            f = math.log(a[BORON] / level) / math.log(a[BORON] / b[BORON])
            return y0 + f * (y1 - y0)
    raise SystemExit(f"{path}: boron never crosses {level:g}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    binary = parser.parse_args().binary.resolve()
    failures = []

    def check(ok, text):
        print(("ok   " if ok else "FAIL ") + text)
        if not ok:
            failures.append(text)

    with tempfile.TemporaryDirectory(prefix="suprem_temperature_steps_") as folder:
        with ThreadPoolExecutor(2) as pool:
            work = dict(zip(CASES, pool.map(lambda n: run(binary, Path(folder), n), CASES)))
        for name, celsius in (("early", 1100), ("drive", 1100), ("down", 800)):
            s = supersaturation(work["steps"] / f"{name}.str", celsius)
            check(0.8 < s < 1.25, f"stepped anneal, {name}: I/I* = {s:.3g} (0.8 to 1.25)")
        reference = junction(work["equilibrium"] / "drive.str")
        for name in ("steps", "ramp"):
            depth = junction(work[name] / "drive.str")
            check(abs(depth / reference - 1) < 0.03,
                  f"{name}: boron at 1e16 is {depth:.3f} um deep, equilibrium {reference:.3f} (3 %)")
        before = supersaturation(work["oxidation"] / "before.str", 900, 0.0)
        after = supersaturation(work["oxidation"] / "after.str", 950, 0.0)
        # the excess stays, the equilibrium level under it rises 1.9 times
        expected = 1 + (before - 1) * math.exp(-1.58 / 8.617e-5 * (1 / 1173.15 - 1 / 1223.15))
        check(before > 1.5 and abs(after / expected - 1) < 0.15,
              f"oxidation excess kept across 900 -> 950 C: I/I* {before:.2f} -> {after:.2f}, expected {expected:.2f} (15 %)")
    if failures:
        raise SystemExit(f"{len(failures)} failure(s)")
    print("temperature steps: pass")


if __name__ == "__main__":
    main()
