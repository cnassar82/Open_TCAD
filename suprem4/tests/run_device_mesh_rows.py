#!/usr/bin/env python3
"""`regrid device` gives the channel its structured rows whatever spacing the process left.

The rows under the gate oxide stop where their spacing passes the surface's own.  Process steps
(a spacer etch, a silicide) can leave a surface vertex every 2 nm; the rows then ended 1-2 nm
deep, Genius saw unstructured triangles in the inversion layer and the drain current of one
device moved by up to 60 % between process meshes of the same doping.

The rows go under every gate: poly or metal, on up to SUPREM4_DEVICE_GATE_OXIDE_MAX_UM (0.1 um) of
oxide.  Metal over a thicker oxide (a line crossing the field) gets none.

Every channel point has a row under it (2026-12-24): loose points in the poly gate used to split the
gate interface, and 4 or 5 of the 20 channel points of a 100 nm transistor had none.  "annealed poly" is
the smallest gate that shows it: an anneal remeshes the poly, and its free points come close to the oxide.

"gate edge" etches the poly and its dielectric at x = 0.1 um and covers them with oxide: the rows go on
past the edge, where the current leaves the channel, and the film's last cell has no points of its own.
Without that the drive current of a 100 nm NMOS moved by up to 13 % between process meshes.
"""
import argparse
import collections
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from suprem_env import suprem_env

DECK = """option quiet
line x loc=0 spac={dx} tag=l
line x loc=0.2 spac={dx} tag=r
line y loc=0 spac=0.002 tag=t
line y loc=0.03 spac=0.004
line y loc=0.3 spac=0.05 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
boundary exposed xlo=l xhi=r ylo=t yhi=t
boundary backside xlo=l xhi=r ylo=b yhi=b
initialize boron conc=1e17 orient=100
deposit oxide thick={oxide} divisions=2
{gate}
regrid device
structure outfile=device.str
quit
"""


GATES = {
    "annealed poly": "deposit poly thick=0.1 divisions=12\nmethod fermi\ndiffuse time=1 temp=900 nitrogen",
    "gate edge": "deposit poly thick=0.1 divisions=12\nmethod fermi\ndiffuse time=1 temp=900 nitrogen\n"
                 "etch poly right p1.x=0.1\netch oxide right p1.x=0.1\ndeposit oxide thick=0.05 divisions=6",
}


def channel(path, stop=1.0):
    """(largest surface spacing, depth of the deepest full row, first row) in nm, channel points without the first row"""
    at, material, tris = {}, {}, []
    for line in open(path):
        p = line.split()
        if p and p[0] == "c":
            at[p[1]] = (float(p[2]), float(p[3]))
        elif p and p[0] == "r":
            material[p[1]] = int(p[2])
        elif p and p[0] == "t":
            tris.append((material[p[2]], p[3:6]))
    silicon = {v for m, c in tris if m == 3 for v in c}
    oxide = {v for m, c in tris if m == 1 for v in c}
    surface = [at[v] for v in silicon & oxide]
    x = sorted(p[0] for p in surface)
    top = min(p[1] for p in surface)
    rows = collections.Counter(round((at[v][1] - top) * 1e3, 1) for v in silicon if at[v][0] < stop)
    full = [d for d, n in rows.items() if 0 <= d < 26 and n >= 0.8 * sum(x0 < stop for x0 in x)]
    below = [at[v][0] for v in silicon if 0.8e-3 < at[v][1] - top < 1.2e-3]
    # the strip's ends have no gate edge; "gate edge" ends at 0.1 um, its rows at least 20 nm later
    bare = sum(not any(abs(x0 - q) < 3e-4 for q in below) for x0 in x[2:-2] if x0 < stop)
    return max(b - a for a, b in zip(x, x[1:])) * 1e3, max(full), sorted(full)[1] if len(full) > 1 else None, bare


CASES = [   # gate, oxide (um), process surface spacing (um), options, rows expected
    ("poly", 0.008, 0.002, {}, True),
    ("poly", 0.008, 0.004, {}, True),
    ("poly", 0.008, 0.01, {}, True),
    ("annealed poly", 0.003, 0.01, {}, True),
    ("annealed poly", 0.003, 0.005, {}, True),
    ("gate edge", 0.003, 0.01, {}, True),
    ("gate edge", 0.003, 0.005, {}, True),
    ("aluminum", 0.067, 0.01, {}, True),
    ("molybdenum", 0.05, 0.01, {}, True),
    ("aluminum", 0.067, 0.01, {"SUPREM4_DEVICE_GATE_OXIDE_MAX_UM": "0.05"}, False),
    ("aluminum", 0.3, 0.01, {}, False),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    binary = parser.parse_args().binary.resolve()

    # surface spacing: 8 nm, or twice that where the process mesh is wider (under a thick oxide, poly or metal)
    def run(case):
        gate, oxide, dx, options, _ = case
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run([str(binary)], input=DECK.format(dx=dx, oxide=oxide, gate=GATES.get(gate, f"deposit {gate} thick=0.1 divisions=4")),
                                  text=True, cwd=folder,
                                  capture_output=True, env={**suprem_env(binary), **options}, timeout=300)
            out = Path(folder) / "device.str"
            log = done.stdout + done.stderr
            layer = re.search(r"device surface layer: (\d+) points", log)
            if not out.is_file() or not layer:
                raise SystemExit(f"FAIL {gate} on {oxide * 1e3:.0f} nm: no device mesh\n{log[-800:]}")
            return case, int(layer[1]), *channel(out, 0.12 if gate == "gate edge" else 1.0)

    failed = False
    with ThreadPoolExecutor(2) as pool:
        for (gate, oxide, dx, options, rows), points, spacing, depth, first, bare in pool.map(run, CASES):
            ok = (points > 0 and first is not None and abs(first - 1) < 0.11 and bare == 0
                  and depth > (10 if gate == "gate edge" else 15)      # rows stop at the surface's spacing: 4 nm at an edge
                  and spacing < (13 if oxide < 0.03 else 17)) if rows else points == 0
            failed |= not ok
            limit = f", limit {options['SUPREM4_DEVICE_GATE_OXIDE_MAX_UM']} um" if options else ""
            print(f"{'PASS' if ok else 'FAIL'} {gate} on {oxide * 1e3:.0f} nm{limit}, process surface spacing {dx * 1e3:.0f} nm: "
                  + (f"device spacing {spacing:.1f} nm, first row {first} nm, rows to {depth:.1f} nm, {bare} points without" if rows else f"{points} layer points"))
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
