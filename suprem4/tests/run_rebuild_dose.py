#!/usr/bin/env python3
"""A mesh rebuild keeps the dose the solver counts.

The rebuild restored the integral over the triangles, while implants, deposits and the diffusion solver
count concentration x control volume.  On thin triangles the two differ, so each rebuild changed the dose
a flow went on with: 1.3 % of the boron of a UCB161 PMOS wafer, 1 % of the arsenic here.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inventory_audit import inventories
from mesh_audit import audit
from suprem_env import suprem_env

IMPLANTS = {"boron": ("implant boron dose=5e13 energy=10 pearson", 5, 5e13, "phosphorus"),
            "arsenic": ("implant arsenic dose=1e15 energy=40 pearson", 2, 1e15, "boron"),
            "phosphorus": ("implant phosphorus dose=1e13 energy=100 pearson", 3, 1e13, "boron")}
REBUILDS = 3
DECK = """option quiet
method two.dim max.points=20000 keep.grid
line x loc=0 spac=0.02 tag=l
line x loc=0.5 spac=0.1
line x loc=1 spac=0.03 tag=r
line y loc=0 spac=0.002 tag=t
line y loc=0.15 spac=0.004
line y loc=0.5 spac=0.03
line y loc=1.5 spac=0.2 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
boundary exposed xlo=l xhi=r ylo=t yhi=t
boundary backside xlo=l xhi=r ylo=b yhi=b
initialize {background} conc=1e13 orient=100
deposit oxide thick=0.01 divisions=2
{implant}
structure outfile=r0.str
""" + "".join(f"regrid\nstructure outfile=r{k}.str\n" for k in range(1, REBUILDS + 1)) + "quit\n"


def run(binary, work, name):
    implant, species, dose, background = IMPLANTS[name]
    folder = work / name
    folder.mkdir()
    r = subprocess.run([str(binary)], input=DECK.format(implant=implant, background=background), text=True,
                       cwd=folder, env=suprem_env(binary), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    (folder / "run.log").write_text(r.stdout)
    if r.returncode or "ERROR" in r.stdout:
        return [f"{name}: SUPREM failed, see {folder}/run.log"]
    errors, start = [], None
    for k in range(REBUILDS + 1):
        path = folder / f"r{k}.str"
        audit(path)
        now = {mat: inventories(path, (species,), box=True)[mat, species] for mat in (1, 3)}
        start = start or now
        for mat, label in ((1, "oxide"), (3, "silicon")):
            change = now[mat] / start[mat] - 1
            if abs(change) > 1e-6:
                errors.append(f"{name}: rebuild {k} changed the dose in the {label} by {change:+.2%}")
    print(f"  {name}: {sum(start.values()) * 1e-4:.4e} cm-2 implanted ({dose:.0e} asked), "
          f"{sum(now.values()) / sum(start.values()) - 1:+.1e} after {REBUILDS} rebuilds")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    binary = parser.parse_args().binary.resolve()
    work = Path(tempfile.mkdtemp(prefix="suprem4_rebuild_dose_"))
    with ThreadPoolExecutor(2) as pool:
        errors = [e for found in pool.map(lambda n: run(binary, work, n), IMPLANTS) for e in found]
    for e in errors:
        print("FAIL", e)
    if not errors:
        print("PASS rebuilds keep the dose")
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
