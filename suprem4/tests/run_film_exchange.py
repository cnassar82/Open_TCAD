#!/usr/bin/env python3
"""The dopant a film takes from the silicon does not depend on the film's grid.

A film cell used to come to equilibrium with the silicon through its whole thickness at once.
Boron gets 0.2 nm into oxide in 30 min at 900 C, yet a BF2 extension under one 7.5 nm oxide row
lost 42 % of its boron.  The exact loss, from a separate 1D solution on a resolved grid with the
same coefficients, is 5.0 %.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import math
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inventory_audit import control_volumes
from suprem_env import suprem_env

WAFER = """option quiet
method two.dim max.points=40000 keep.grid
boron silicon /oxide Seg.0=875 Seg.E=0.91 Trn.0=1e-8 Trn.E=0.0
boron oxide /gas Trn.0=0.0 Trn.E=0.0
boron silicon Dix.0=0.116 Dix.E=3.46 Dip.0=0.137 Dip.E=3.46
line x loc=0 spac=0.02 tag=l
line x loc=0.04 spac=0.02 tag=r
line y loc=0 spac=0.001 tag=t
line y loc=0.08 spac=0.003
line y loc=0.3 spac=0.02
line y loc=1.5 spac=0.2 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
boundary exposed xlo=l xhi=r ylo=t yhi=t
boundary backside xlo=l xhi=r ylo=b yhi=b
"""
EXTENSION = """initialize phosphorus conc=2e17 orient=100
deposit oxide thick=0.0075 divisions={rows}
implant bf2 dose=5e13 energy=10 pearson angle=7 rotation=0
implant bf2 dose=5e13 energy=10 pearson angle=7 rotation=180
structure outfile=before.str
{anneal}
structure outfile=after.str
quit
"""
ANNEAL = "diffuse time=30 temp=900 nitrogen"
CASES = {
    "one row": EXTENSION.format(rows=1, anneal=ANNEAL),
    "four rows": EXTENSION.format(rows=4, anneal=ANNEAL),
    "continued": EXTENSION.format(rows=1, anneal="diffuse time=3 temp=900 nitrogen\n"
                                                 "diffuse time=27 temp=900 nitrogen continue"),
    # Hot and long enough to cross the 2 nm film: the usual equilibrium C_Si / C_ox = m again
    "crossed": "initialize boron conc=1e18 orient=100\ndeposit oxide thick=0.002 divisions=1\n"
               "structure outfile=before.str\ndiffuse time=60 temp=1150 nitrogen\n"
               "structure outfile=after.str\nquit\n",
}


def load(path):
    """Boron and control volume of every node of a 1D or 2D structure: {(point, material): (C, volume)}."""
    at, material, slot, value, volume = {}, {}, None, {}, {}
    for p in map(str.split, path.read_text().splitlines()):
        if not p:
            continue
        if p[0] == "c":
            at[int(p[1])] = tuple(map(float, p[2:4]))
        elif p[0] == "r":
            material[int(p[1])] = int(p[2])
        elif p[0] == "s":
            slot = 3 + p[2:].index("5")
        elif p[0] == "n":
            value[int(p[1]) + 1, int(p[2])] = float(p[slot])
        elif p[0] == "t":
            volume.setdefault(int(p[1]), (material[int(p[2])], p[3:]))
    flat = len({y for x, y in at.values()}) == 1
    nodes = {key: [c, 0.0] for key, c in value.items()}
    for mat, corners in volume.values():
        corners = [int(v) for v in corners[:2 if flat else 3]]
        if flat:
            sizes = [abs(at[corners[0]][0] - at[corners[1]][0]) / 2] * 2
        else:
            sizes = control_volumes(*(at[v] for v in corners))
        for v, size in zip(corners, sizes):
            nodes[v, mat][1] += size
    return nodes


def boron(nodes, mat):
    return sum(c * v for (_, m), (c, v) in nodes.items() if m == mat)


def run(binary, work, name):
    folder = work / name.replace(" ", "_")
    folder.mkdir()
    r = subprocess.run([str(binary)], input=WAFER + CASES[name], text=True, cwd=folder, env=suprem_env(binary),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    (folder / "run.log").write_text(r.stdout)
    if r.returncode or "ERROR" in r.stdout:
        raise SystemExit(f"FAIL {name}: SUPREM failed, see {folder}/run.log")
    before, after = load(folder / "before.str"), load(folder / "after.str")
    total = [boron(q, 1) + boron(q, 3) for q in (before, after)]
    return after, 1 - boron(after, 3) / boron(before, 3), total[1] / total[0] - 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    binary = parser.parse_args().binary.resolve()
    work = Path(tempfile.mkdtemp(prefix="suprem4_film_exchange_"))
    with ThreadPoolExecutor(2) as pool:
        done = dict(zip(CASES, pool.map(lambda n: run(binary, work, n), CASES)))
    errors = []
    for name, (after, loss, change) in done.items():
        print(f"  {name}: silicon loses {loss:.1%}, total {change:+.1e}")
        if abs(change) > 1e-3:
            errors.append(f"{name}: the anneal changed the total boron by {change:+.2%}")
    for name in ("one row", "four rows", "continued"):
        if not 0.04 < done[name][1] < 0.08:
            errors.append(f"{name}: the silicon lost {done[name][1]:.1%}, not about 5 %")
    if abs(done["one row"][1] - done["four rows"][1]) > 0.01:
        errors.append("the loss depends on the oxide's grid")

    nodes = done["crossed"][0]
    ratio = [nodes[p, 3][0] / c for (p, m), (c, v) in nodes.items() if m == 1 and (p, 3) in nodes]
    want = 875 * math.exp(-0.91 / (8.617e-5 * 1423.15))
    print(f"  crossed: C_Si / C_ox {min(ratio):.3f}..{max(ratio):.3f}, equilibrium {want:.3f}")
    if max(abs(r / want - 1) for r in ratio) > 0.05:
        errors.append("a film the dopant has crossed is not at equilibrium with the silicon")

    for e in errors:
        print("FAIL", e)
    if not errors:
        print("PASS film exchange")
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
