#!/usr/bin/env python3
"""Regression test: `method compress` for LOCOS bird's beak and poly re-oxidation
with an oxidizing temperature ramp (exercising UMFPACK elast_growth and ramp_track_defects)."""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "suprem_viewer"))
import make_genius_contacts as mgc

from suprem_env import suprem_env

LOCOS_DECK = """\
option quiet
method fermi compress oxide.rel=1e-2 grid.oxide=0.04 max.points=4000
line x loc=0.0 spac=0.20 tag=l
line x loc=1.2 spac=0.06
line x loc=2.0 spac=0.06
line x loc=3.0 spac=0.20 tag=r
line y loc=0.0 spac=0.02 tag=t
line y loc=0.5 spac=0.06
line y loc=2.0 spac=0.25 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
boundary exposed xlo=l xhi=r ylo=t yhi=t
boundary backside xlo=l xhi=r ylo=b yhi=b
init boron conc=1e16
deposit oxide thick=0.025 div=2
deposit nitride thick=0.15 div=3
etch nitride left p1.x=1.5
diffuse time=60 temp=1000 weto2
structure outfile=locos.str
quit
"""

POLY_REDOX_DECK = """\
option quiet
method two.dim compress oxide.rel=1e-2 grid.oxide=0.02 max.points=4000
line x loc=0.0 spac=0.12 tag=l
line x loc=0.75 spac=0.02
line x loc=1.25 spac=0.02
line x loc=2.0 spac=0.12 tag=r
line y loc=0.0 spac=0.01 tag=t
line y loc=0.3 spac=0.05
line y loc=1.2 spac=0.20 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
boundary exposed xlo=l xhi=r ylo=t yhi=t
boundary backside xlo=l xhi=r ylo=b yhi=b
init boron conc=1e17
deposit oxide thick=0.008 div=2
deposit poly thick=0.20 div=5
etch poly left p1.x=0.85
etch poly right p1.x=1.15
diffuse time=10 temp=800 t.final=1000 dryo2
diffuse time=15 temp=1000 dryo2 continue
regrid device
structure outfile=poly_redox.str
quit
"""


def oxide_thickness_at(nodes, tris, regs, x_target):
    y0, y1 = 1e9, -1e9
    for t in tris:
        xs = [nodes[i].x for i in t.nodes]
        if min(xs) <= x_target <= max(xs) and regs[t.region].mat_id == 1:
            ys = [nodes[i].y for i in t.nodes]
            y0 = min(y0, min(ys))
            y1 = max(y1, max(ys))
    return (y1 - y0) if y1 > y0 else 0.0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--binary", default=str(ROOT / "suprem4/bin/suprem4"))
    args = p.parse_args()

    with tempfile.TemporaryDirectory(prefix="suprem4_compress_") as td:
        work = Path(td)

        # 1. LOCOS under method compress
        locos_in = work / "locos.in"
        locos_in.write_text(LOCOS_DECK)
        r = subprocess.run([args.binary, str(locos_in)], cwd=work, env=suprem_env(Path(args.binary)), capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"LOCOS compress failed (rc={r.returncode}):\n{r.stdout[-800:]}\n{r.stderr[-800:]}")
        nodes, tris, regs, _, _ = mgc.parse_suprem(work / "locos.str")
        t_field = oxide_thickness_at(nodes, tris, regs, 0.5) * 1000.0
        t_beak = oxide_thickness_at(nodes, tris, regs, 1.65) * 1000.0
        t_pad = oxide_thickness_at(nodes, tris, regs, 2.5) * 1000.0
        assert 350.0 < t_field < 550.0, f"unexpected LOCOS field oxide: {t_field:.1f} nm"
        assert t_pad < t_beak < t_field, f"missing bird's beak transition: pad={t_pad:.1f}, beak={t_beak:.1f}, field={t_field:.1f} nm"
        assert 20.0 < t_pad < 35.0, f"unexpected pad oxide under nitride: {t_pad:.1f} nm"

        # 2. Poly re-oxidation with oxidizing temperature ramp + regrid device
        poly_in = work / "poly.in"
        poly_in.write_text(POLY_REDOX_DECK)
        r = subprocess.run([args.binary, str(poly_in)], cwd=work, env=suprem_env(Path(args.binary)), capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"Poly redox compress failed (rc={r.returncode}):\n{r.stdout[-800:]}\n{r.stderr[-800:]}")
        nodes, tris, regs, _, _ = mgc.parse_suprem(work / "poly_redox.str")
        ext = mgc.region_extents(nodes, tris)
        poly_regs = [k for k, reg in regs.items() if reg.mat_id == 4 and k in ext]
        assert len(poly_regs) == 1, f"expected 1 poly region, got {poly_regs}"
        px0, px1, py0, py1 = ext[poly_regs[0]]
        poly_w = (px1 - px0) * 1000.0
        assert 260.0 < poly_w < 296.0, f"poly did not oxidize cleanly: width={poly_w:.1f} nm (expected < 300 nm)"

        print(f"PASS compress LOCOS & poly redox: field={t_field:.1f} nm, beak={t_beak:.1f} nm, pad={t_pad:.1f} nm; poly width 300 -> {poly_w:.1f} nm")


if __name__ == "__main__":
    main()
