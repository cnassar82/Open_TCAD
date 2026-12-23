#!/usr/bin/env python3
"""An inert `continue` card after an oxidation sees an oxide at rest.

With poly on the wafer the velocity fields of an oxidation stay for the next cards.  The current
velocity was cleared at the start of a card, the one at the start of a step was not: the first half of
every inert step then saw the oxide still growing.  The vacancies at the edge of the poly swung from
step to step until the solver gave up ("diffusion retry budget exhausted", the last cool-down of the
RIT Sub-CMOS flow).  Checks, on a poly edge over n+ silicon:
  1. the anneal after the oxidation finishes;
  2. it ends like the same anneal started from the structure saved after the oxidation.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from suprem_env import suprem_env

METHOD = """option quiet
method two.dim vertical grid.oxide=0.01
"""
OXIDATION = METHOD + """line x loc=0 spac=0.02 tag=l
line x loc=0.02 spac=0.02 tag=r
line y loc=0 spac=0.004 tag=t
line y loc=0.3 spac=0.02
line y loc=2 spac=0.2
line y loc=8 spac=1 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
boundary exposed xlo=l xhi=r ylo=t yhi=t
boundary backside xlo=l xhi=r ylo=b yhi=b
initialize boron conc=1e17 orient=100
deposit oxide thick=0.01 divisions=3
deposit poly thick=0.05 divisions=4
etch poly right p1.x=0.01
implant phosphorus dose=2e15 energy=40 pearson
diffuse time=10 temp=900 nitrogen
diffuse time=20 temp=1000 dryo2 continue
structure outfile=oxidized.str
"""
ANNEAL = """diffuse time=5 temp=1000 nitrogen continue
diffuse time=20 temp=1000 t.final=800 nitrogen continue
structure outfile=end.str
quit
"""
FIELDS = {0: "vacancies", 1: "interstitials", 3: "phosphorus", 5: "boron"}    # solution numbers


def run(binary, folder, deck):
    folder.mkdir()
    result = subprocess.run([str(binary)], input=deck, text=True, cwd=folder, env=suprem_env(binary),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=100)
    failed = result.returncode or "ERROR" in result.stdout or not (folder / "end.str").exists()
    return next((line for line in result.stdout.splitlines() if "ERROR" in line), "no end.str") if failed else None


def silicon(path):
    """{(x, y): {solution number: concentration}} of the silicon nodes"""
    at, names, nodes = {}, [], {}
    for line in open(path):
        p = line.split()
        if not p:
            continue
        if p[0] == "c":
            at[int(p[1])] = (round(float(p[2]), 6), round(float(p[3]), 6))
        elif p[0] == "s":
            names = [int(q) for q in p[2:]]
        elif p[0] == "n" and int(p[2]) == 3:
            nodes[at[int(p[1]) + 1]] = dict(zip(names, map(float, p[3:])))
    return nodes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    binary = parser.parse_args().binary.resolve()
    with tempfile.TemporaryDirectory(prefix="suprem_inert_after_oxidation_") as folder:
        folder = Path(folder)
        error = run(binary, folder / "one_run", OXIDATION + ANNEAL)
        if error:
            raise SystemExit(f"FAIL the anneal after the oxidation did not finish: {error}")
        print("ok   the anneal after the oxidation finishes")
        saved = folder / "one_run" / "oxidized.str"
        error = run(binary, folder / "from_file", METHOD + f"initialize infile={saved}\n" + ANNEAL)
        if error:
            raise SystemExit(f"FAIL the anneal from the saved structure did not finish: {error}")
        one, two = (silicon(folder / name / "end.str") for name in ("one_run", "from_file"))
    common = one.keys() & two.keys()
    failures = 0
    if len(common) < 0.95 * max(len(one), len(two)):
        raise SystemExit(f"FAIL the two runs share only {len(common)} of {len(one)} / {len(two)} silicon nodes")
    for number, name in FIELDS.items():
        # below 1e10 cm-3 a concentration is numerical noise
        worst = max((abs(one[k][number] / two[k][number] - 1) for k in common
                     if min(one[k][number], two[k][number]) > 1e10), default=0.0)
        ok = worst < LIMIT[name]
        failures += not ok
        print(f"{'ok   ' if ok else 'FAIL '}{name}: largest difference from the anneal started from the file "
              f"{100 * worst:.2f} % (limit {100 * LIMIT[name]:g} %)")
    if failures:
        raise SystemExit(f"{failures} failure(s)")
    print("inert anneal after an oxidation: pass")


LIMIT = {"vacancies": 0.05, "interstitials": 0.05, "phosphorus": 0.05, "boron": 0.05}

if __name__ == "__main__":
    main()
