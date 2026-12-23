#!/usr/bin/env python3
"""A deposit neither creates nor loses dopant.

A film on the same material shares the old surface nodes.  Their concentration used to
count in the film's volume too: undoped oxide on a thin implanted oxide tripled its boron,
and silicon on an arsenic-implanted wafer gained 1.7 % arsenic.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inventory_audit import inventories
from mesh_audit import audit, read
from suprem_env import suprem_env

WAFER = """option quiet
line x loc=0 spac=0.1 tag=l
line x loc=0.4 spac=0.1 tag=r
line y loc=0 spac=0.005 tag=t
line y loc=0.5 spac=0.05 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
boundary exposed xlo=l xhi=r ylo=t yhi=t
boundary backside xlo=l xhi=r ylo=b yhi=b
initialize boron conc=1e15 orient=100
"""
# name: (steps before, film, material, species, film concentration, film thickness)
CASES = {
    "oxide on oxide": ("deposit oxide thick=0.005 divisions=8\nimplant phosphorus dose=1e14 energy=10\n",
                       "deposit oxide thick=0.3 divisions=10 space=0.04", 1, 3, 0.0, 0.3),
    # wide surface edges on a thick oxide: column feet split the old oxide triangles (T-junctions)
    "oxide T-junctions": ("deposit oxide thick=0.25 divisions=2\nimplant bf2 dose=1e14 energy=10\n",
                          "deposit oxide thick=0.15 divisions=8", 1, 5, 0.0, 0.15),
    "silicon on silicon": ("implant arsenic dose=1e15 energy=40\n",
                           "deposit silicon thick=0.3 divisions=8 space=0.05", 3, 2, 0.0, 0.3),
    "doped poly on poly": ("deposit oxide thick=0.02 divisions=4\ndeposit poly thick=0.2 divisions=10\n"
                           "implant phosphorus dose=1e15 energy=30\n",
                           "deposit poly thick=0.3 divisions=8 phosphorus conc=1e19", 4, 3, 1e19, 0.3),
}


def run(binary, work, name):
    before, film, material, species, conc, thick = CASES[name]
    folder = work / name.replace(" ", "_")
    folder.mkdir()
    deck = WAFER + before + "structure outfile=before.str\n" + film + "\nstructure outfile=after.str\nquit\n"
    r = subprocess.run([str(binary)], input=deck, text=True, cwd=folder, env=suprem_env(binary),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    (folder / "run.log").write_text(r.stdout)
    if r.returncode or "ERROR" in r.stdout:
        return f"{name}: SUPREM failed, see {folder}/run.log"
    audit(folder / "after.str")
    old = inventories(folder / "before.str", (species,), box=True)[material, species]
    new = inventories(folder / "after.str", (species,), box=True)[material, species]
    want = old + conc * thick * 0.4
    if abs(new / want - 1) > 1e-6:
        return f"{name}: dose {new:.6e}, expected {want:.6e} ({new / want - 1:+.2%})"
    peak = [max(v.get(species, 0) for (_, m), v in read(folder / f"{s}.str")[2].items() if m == material)
            for s in ("before", "after")]
    if peak[1] > max(peak[0], conc) * 1.02:
        return f"{name}: the deposit raised the peak concentration from {peak[0]:.3e} to {peak[1]:.3e}"
    print(f"PASS {name}: dose {new / want - 1:+.1e}", flush=True)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    binary = parser.parse_args().binary.resolve()
    work = Path(tempfile.mkdtemp(prefix="suprem4_deposit_dose_"))
    with ThreadPoolExecutor(2) as pool:
        errors = [e for e in pool.map(lambda n: run(binary, work, n), CASES) if e]
    for e in errors:
        print("FAIL", e)
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
