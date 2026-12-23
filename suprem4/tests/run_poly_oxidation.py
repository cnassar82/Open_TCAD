#!/usr/bin/env python3
"""Regression test: polysilicon oxidation under `method compress` over a 3 nm OxNi gate dielectric,
plus OxNi permittivity PMI emission in workbench/contact_export.py."""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "workbench"))
sys.path.insert(0, str(ROOT / "suprem_viewer"))
import contact_export as CE
import make_genius_contacts as mgc

from suprem_env import suprem_env

DECK = """\
option quiet
method two.dim compress oxide.rel=1e-2 grid.oxide=0.01
line x loc=0 spac=0.05 tag=l
line x loc=0.4 spac=0.01
line x loc=0.6 spac=0.01
line x loc=1.0 spac=0.05 tag=r
line y loc=0 spac=0.01 tag=t
line y loc=0.5 spac=0.05 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
boundary exposed xlo=l xhi=r ylo=t yhi=t
boundary backside xlo=l xhi=r ylo=b yhi=b
init boron conc=1e15
deposit oxynitride thick=0.003 divisions=2
deposit poly thick=0.2 divisions=6
etch poly left p1.x=0.4375
etch poly right p1.x=0.5625
etch oxynitride left p1.x=0.4375
etch oxynitride right p1.x=0.5625
diffuse time=15 temp=1000 dryo2
structure outfile=polyox.str
quit
"""


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--binary", default=str(ROOT / "suprem4/bin/suprem4"))
    args = p.parse_args()

    with tempfile.TemporaryDirectory(prefix="suprem4_polyox_") as td:
        work = Path(td)
        inp = work / "polyox.in"
        inp.write_text(DECK)
        r = subprocess.run([args.binary, str(inp)], cwd=work, env=suprem_env(Path(args.binary)), capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"SUPREM-IV failed (rc={r.returncode}):\n{r.stdout[-1000:]}\n{r.stderr[-1000:]}")
        out_str = work / "polyox.str"
        nodes, tris, regs, codes, rows = mgc.parse_suprem(out_str)
        ext = mgc.region_extents(nodes, tris)
        poly_regs = [k for k, reg in regs.items() if reg.mat_id == 4 and k in ext]
        oxni_regs = [k for k, reg in regs.items() if reg.mat_id == 5 and k in ext]
        assert len(poly_regs) == 1, f"expected 1 poly region, got {poly_regs}"
        assert len(oxni_regs) == 1, f"expected 1 oxynitride region, got {oxni_regs}"
        px0, px1, py0, py1 = ext[poly_regs[0]]
        pw = px1 - px0
        assert 0.095 < pw < 0.115, f"expected poly narrowed from 0.125 to ~0.105 um, got {pw:.4f} um"

        body = [c for c in mgc.suggested_contacts(nodes, tris, regs) if c.target == "boundary"][0]
        contacts = [
            mgc.ContactSpec(name="gate", kind="gate", target="region", region=poly_regs[0], work_function=4.17),
            mgc.ContactSpec(name="body", kind="ohmic", target="boundary", edges=body.edges),
        ]
        deck_path, _ = CE.export_device(work, out_str, nodes, tris, regs, codes, rows, contacts, models=CE.CALIBRATED_2026)
        deck_txt = deck_path.read_text()
        assert f"real<PERMITTI>={CE.OXYNITRIDE_PERMITTIVITY:g}" in deck_txt, f"missing OxNi PERMITTI PMI:\n{deck_txt}"
        print(f"PASS poly oxidation & OxNi export: 125 nm -> {pw*1000:.1f} nm poly, OxNi PERMITTI={CE.OXYNITRIDE_PERMITTIVITY:g}")


if __name__ == "__main__":
    main()
