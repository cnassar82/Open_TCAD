#!/usr/bin/env python3
"""Wide planar masking-oxide implant: auto-regrid must preserve near-surface
vertical resolution without exploding, and a grown masking oxide must be
layered before implant so boron does not bridge directly into the channel.

Without the surface-anisotropy auto-regrid guard, isotropic AREA_SI remeshing
coarsens 2 um x 15 nm surface rows to ~200-350 nm equilateral triangles,
smearing a 75 keV boron implant by >300 nm. Without pre-implant dielectric
layering, a grown ~700 nm masking oxide stays 1 element thick on the preserved
anisotropic grid and leaks >1e14 cm^-3 boron into the masked silicon during
an 1100 C drive-in.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "suprem4/tools"))
sys.path.insert(0, str(ROOT / "suprem4/tests"))
from mesh_audit import read
from suprem_env import suprem_env

DECK = """option quiet
method fermi vertical
line x loc=0 spac=2.5 tag=left
line x loc=28 spac=0.5
line x loc=32 spac=0.5
line x loc=60 spac=2.5 tag=right
line y loc=0 spac=0.04 tag=top
line y loc=0.8 spac=0.04
line y loc=1.4 spac=0.10
line y loc=3 spac=0.25
line y loc=10 spac=2 tag=bottom
region silicon xlo=left xhi=right ylo=top yhi=bottom
boundary exposed xlo=left xhi=right ylo=top yhi=top
boundary backside xlo=left xhi=right ylo=bottom yhi=bottom
initialize phosphorus conc=4.4e14 orient=100
diffuse time=5 temp=1100 dryo2
diffuse time=65 temp=1100 weto2 continue
deposit photoresist thick=1.0 divisions=2
etch photoresist left p1.x=30
etch oxide dry thick=1.0
etch photoresist all
implant boron dose=2e15 energy=75 dualpearson angle=7 rotation=30
diffuse time=5 temp=1100 dryo2
diffuse time=20 temp=1100 weto2 continue
structure outfile=final.str
quit
"""


def max_si_boron_in_x(path, xlo, xhi, ymax=1.0):
    coords, tris, nodes = read(path)
    best = 0.0
    for m, vs in tris:
        if m != 3:
            continue
        for v in vs:
            x, y = coords[v]
            if xlo <= x <= xhi and y <= ymax:
                b = nodes[v, 3].get(5, 0.0)
                if b > best:
                    best = b
    return best, len(coords)


def run_case(binary, base_env, extra_env):
    with tempfile.TemporaryDirectory(prefix="suprem4_mask_ox_") as td:
        td = Path(td)
        env = {**base_env, **extra_env}
        r = subprocess.run([str(binary)], input=DECK, text=True, cwd=td, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
        if r.returncode != 0 or not (td / "final.str").is_file():
            raise SystemExit(f"suprem4 failed ({r.returncode}):\n{r.stdout[-1000:]}")
        b_mask, npts = max_si_boron_in_x(td / "final.str", 40.0, 55.0)
        b_open, _ = max_si_boron_in_x(td / "final.str", 5.0, 20.0)
        return r.stdout, b_mask, b_open, npts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary", type=Path, required=True)
    args = p.parse_args()
    binary = args.binary.resolve()
    base_env = suprem_env(binary)

    log, b_mask, b_open, npts = run_case(binary, base_env, {"SUPREM4_THIN_FILM_DIAG": "1"})
    print(f"default:  npts={npts}, open_B={b_open:.3e}, masked_B={b_mask:.3e}", flush=True)
    assert "kept anisotropic silicon grid" in log, f"auto regrid did not preserve anisotropic grid:\n{log}"
    assert "[dielectric-layer]" in log, f"pre-implant dielectric layering did not run:\n{log}"
    assert npts < 4000, f"mesh exploded to {npts} points"
    assert b_open > 1e18, f"open window boron too low: {b_open:.3e}"
    assert b_mask < 1e10, f"boron leaked under grown masking oxide: {b_mask:.3e} cm^-3"

    # Control: disabling oxide layering must reproduce the 1-layer leak so the test cannot pass vacuously
    _, b_mask_ctrl, _, _ = run_case(binary, base_env, {"SUPREM4_OXIDE_LAYERING": "0"})
    print(f"control (layering off): masked_B={b_mask_ctrl:.3e}")
    assert b_mask_ctrl > 1e13, f"control did not reproduce 1-layer masking oxide leak: {b_mask_ctrl:.3e}"
    print("PASS masking oxide implant: anisotropic grid preserved and zero boron leakage")


if __name__ == "__main__":
    main()
