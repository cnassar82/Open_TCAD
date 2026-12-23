#!/usr/bin/env python3
"""`regrid device` gives the channel its structured rows whatever spacing the process left.

The rows under the gate oxide stop where their spacing passes the surface's own.  Process steps
(a spacer etch, a silicide) can leave a surface vertex every 2 nm; the rows then ended 1-2 nm
deep, Genius saw unstructured triangles in the inversion layer and the drain current of one
device moved by up to 60 % between process meshes of the same doping.
"""
import argparse
import collections
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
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
deposit oxide thick=0.008 divisions=2
deposit poly thick=0.1 divisions=4
regrid device
structure outfile=device.str
quit
"""


def channel(path):
    """(largest surface spacing, depth of the deepest full row) in nm"""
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
    rows = collections.Counter(round((at[v][1] - top) * 1e3, 1) for v in silicon)
    full = [d for d, n in rows.items() if 0 <= d < 26 and n >= 0.8 * len(surface)]
    return max(b - a for a, b in zip(x, x[1:])) * 1e3, max(full)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    binary = parser.parse_args().binary.resolve()

    def run(dx):
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run([str(binary)], input=DECK.format(dx=dx), text=True, cwd=folder,
                                  capture_output=True, env=suprem_env(binary), timeout=300)
            out = Path(folder) / "device.str"
            if not out.is_file():
                raise SystemExit(f"FAIL surface spacing {dx}: no device mesh\n{(done.stdout + done.stderr)[-800:]}")
            return dx, *channel(out)

    failed = False
    with ThreadPoolExecutor(2) as pool:
        for dx, spacing, depth in pool.map(run, (0.002, 0.004, 0.01)):
            ok = depth > 15 and spacing < 13
            failed |= not ok
            print(f"{'PASS' if ok else 'FAIL'} process surface spacing {dx * 1e3:.0f} nm: device spacing {spacing:.1f} nm, rows to {depth:.1f} nm")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
