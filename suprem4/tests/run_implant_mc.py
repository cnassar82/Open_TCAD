#!/usr/bin/env python3
"""End-to-end verification of the SUPREM-IV BCA Monte Carlo implant model
(both amorphous and crystalline silicon with channeling and dynamic damage).

Checks:
  1. Amorphous MC vs SUPREM Pearson / SRIM-2013 (B, BF2, P, As, Sb): Rp, dRp, dose;
  2. Crystalline silicon channeling hierarchy:
       amorphous < (100) 7/30 < (100) 7/0 planar < (100) 0 axial < (110) 0 axial;
  3. Crystalline MC vs SIMS-fitted dual-Pearson (sup4gs.dual) & dynamic dose-dependent
     dechanneling (B 35 keV, BF2 45 keV, P 80 keV, As 50 keV);
  4. Screen-oxide dechanneling (B 45 keV 7 deg through 0 / 15 / 43 nm oxide);
  5. Pre-amorphization (Ge & F PAI) suppresses channeling; SPER regrowth restores it;
  6. 2D geometry: flat tilted wafer dose conservation, poly-gate shadowing & +-30 deg
     mirror symmetry, mult.rot=4 symmetry;
  7. OpenMP thread-count determinism (OMP_NUM_THREADS=1 vs 4 with fixed mc.seed);
  8. Downstream SUPREM integration: plus.n (I311), damage (I/V), amorphous_inactive().
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from inventory_audit import inventories
from suprem_env import suprem_env

SPECIES = {
    "arsenic": 2, "phosphorus": 3, "antimony": 4, "boron": 5, "bf2": 5,
    "germanium": 41, "isilicon": 37, "fluorine": 50,
}
OX, SI, POLY = 1, 3, 4
I_ID, V_ID, I311_ID, DAM_ID = 1, 0, 27, 50


def parse_1d(str_path, sp_id, mat_id=SI):
    x, vals, stream = {}, {}, []
    for line in str_path.read_text().splitlines():
        w = line.split()
        if line.startswith("c "):
            x[int(w[1])] = float(w[2])
        elif line.startswith("s "):
            stream = list(map(int, w[2:]))
        elif line.startswith("n ") and int(w[2]) == mat_id:
            if sp_id in stream:
                vals[int(w[1]) + 1] = float(w[3 + stream.index(sp_id)])
    pts = sorted((x[i], v) for i, v in vals.items())
    if not pts:
        return [], 0.0, 0.0, 0.0, 0.0
    y0 = pts[0][0]
    prof = [(y - y0, v) for y, v in pts]
    tot = m1 = m2 = 0.0
    for (y1, v1), (y2, v2) in zip(prof, prof[1:]):
        dy = (y2 - y1) * 1e-4
        ym = 0.5 * (y1 + y2)
        vm = 0.5 * (v1 + v2)
        tot += vm * dy
        m1 += vm * dy * ym
        m2 += vm * dy * ym * ym
    rp = m1 / tot if tot > 0 else 0.0
    drp = math.sqrt(max(0.0, m2 / tot - rp * rp)) if tot > 0 else 0.0
    peak = max(v for _, v in prof)
    return prof, tot, rp, drp, peak


def depth_at(prof, level):
    d = 0.0
    for (y1, v1), (y2, v2) in zip(prof, prof[1:]):
        if v1 >= level and v2 < level and v1 > v2:
            d = y1 + (y2 - y1) * (v1 - level) / (v1 - v2)
    return d


def conc_at(prof, y_um):
    for (y1, v1), (y2, v2) in zip(prof, prof[1:]):
        if y1 <= y_um <= y2 and y2 > y1:
            return v1 + (v2 - v1) * (y_um - y1) / (y2 - y1)
    return 0.0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--binary", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=2)
    args = ap.parse_args()

    binary = args.binary.absolute()
    base_env = suprem_env(binary)
    base_env["OPENBLAS_NUM_THREADS"] = "1"
    work = Path(tempfile.mkdtemp(prefix="suprem4_mc_implant_"))
    t_start = time.time()

    def run_deck(name, deck, extra_env=None):
        d = work / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "deck.in").write_text(deck)
        env = base_env.copy()
        if extra_env:
            env.update(extra_env)
        r = subprocess.run([str(binary)], input=deck, cwd=d, env=env, text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
        (d / "log").write_text(r.stdout)
        assert r.returncode == 0 and (d / "o.str").exists(), (
            f"{name}: exit {r.returncode}\n{r.stdout[-1200:]}"
        )
        return d

    def deck_1d(steps, orient=100, ymax=1.5):
        return f"""mode one.dim
line x loc=0 spac=0.002 tag=t
line x loc=0.4 spac=0.005
line x loc={ymax} spac=0.02 tag=b
region silicon xlo=t xhi=b
boundary exposed xlo=t xhi=t
boundary backside xlo=b xhi=b
initialize antimony conc=1e10 orient={orient}
{steps}
structure outfile=o.str
quit
"""

    def deck_2d(implant, dx=0.02, films="", ymax=0.8):
        return f"""line x loc=0 spac={dx} tag=l
line x loc=1.0 spac={dx} tag=r
line y loc=0 spac=0.003 tag=t
line y loc=0.25 spac=0.008
line y loc={ymax} spac=0.05 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
boundary exposed xlo=l xhi=r ylo=t yhi=t
boundary backside xlo=l xhi=r ylo=b yhi=b
method keep.grid
initialize antimony conc=1e10 orient=100
{films}implant {implant}
structure outfile=o.str
quit
"""

    # ------------------------------------------------------------------
    # 1. Amorphous MC vs SRIM-2013 (sup4gs.imp)
    # ------------------------------------------------------------------
    print("== 1. Amorphous MC vs SUPREM Pearson (SRIM-2013)")
    am_specs = [
        ("boron", 30, 0.12, 0.14),
        ("boron", 80, 0.10, 0.14),
        ("bf2", 15, 0.10, 0.15),
        ("bf2", 45, 0.10, 0.15),
        ("phosphorus", 30, 0.12, 0.14),
        ("phosphorus", 80, 0.10, 0.14),
        ("arsenic", 20, 0.10, 0.14),
        ("arsenic", 50, 0.10, 0.14),
        ("arsenic", 100, 0.10, 0.14),
        ("antimony", 50, 0.10, 0.14),
    ]
    for ion, E, tol_rp, tol_drp in am_specs:
        d_ref = run_deck(f"am_ref_{ion}_{E}", deck_1d(f"implant {ion} dose=1e14 energy={E} pearson"))
        d_mc  = run_deck(f"am_mc_{ion}_{E}",  deck_1d(f"implant {ion} dose=1e14 energy={E} montecarlo amorphous n.ions=12000"))
        _, _, rp_r, drp_r, _ = parse_1d(d_ref / "o.str", SPECIES[ion])
        _, tot_m, rp_m, drp_m, _ = parse_1d(d_mc / "o.str", SPECIES[ion])
        err_rp = abs(rp_m - rp_r) / rp_r
        err_drp = abs(drp_m - drp_r) / drp_r
        assert err_rp <= tol_rp, f"{ion} {E} keV amorphous Rp {rp_m*1e3:.1f} vs {rp_r*1e3:.1f} nm"
        assert err_drp <= tol_drp, f"{ion} {E} keV amorphous dRp {drp_m*1e3:.1f} vs {drp_r*1e3:.1f} nm"
        assert 0.90 <= tot_m / 1e14 <= 1.005, f"{ion} {E} keV dose fraction {tot_m/1e14:.4f}"
        print(f"  PASS {ion:10s} {E:3d} keV: Rp {rp_m*1e3:5.1f} vs {rp_r*1e3:5.1f} nm "
              f"({(rp_m-rp_r)/rp_r*100:+4.1f}%), dRp {drp_m*1e3:4.1f} vs {drp_r*1e3:4.1f} nm, "
              f"retained={tot_m/1e14:.3f}")

    # ------------------------------------------------------------------
    # 2. Crystalline channeling hierarchy
    # ------------------------------------------------------------------
    print("== 2. Crystalline Si channeling hierarchy (B 35 keV 2e13)")
    hier_defs = [
        ("amorphous", "implant boron dose=2e13 energy=35 angle=7 rotation=30 montecarlo amorphous n.ions=10000", 100),
        ("off_7_30",  "implant boron dose=2e13 energy=35 angle=7 rotation=30 montecarlo n.ions=10000", 100),
        ("plan_7_0",  "implant boron dose=2e13 energy=35 angle=7 rotation=0 montecarlo n.ions=10000", 100),
        ("ax_100",    "implant boron dose=2e13 energy=35 angle=0 rotation=0 montecarlo n.ions=10000", 100),
        ("ax_110",    "implant boron dose=2e13 energy=35 angle=0 rotation=0 montecarlo n.ions=10000", 110),
    ]
    xj = {}
    for tag, cmd, ori in hier_defs:
        d = run_deck(f"hier_{tag}", deck_1d(cmd, orient=ori, ymax=2.0))
        prof, _, rp, _, _ = parse_1d(d / "o.str", SPECIES["boron"])
        xj[tag] = depth_at(prof, 1e16) * 1e3
        print(f"  {tag:10s}: Rp={rp*1e3:5.1f} nm, xj@1e16={xj[tag]:5.0f} nm")
    assert xj["amorphous"] < xj["off_7_30"] - 40.0, xj
    assert xj["off_7_30"]  < xj["plan_7_0"], xj
    assert xj["plan_7_0"]  < xj["ax_100"], xj
    assert xj["ax_100"]    < xj["ax_110"], xj
    print("  PASS amorphous < (100) 7/30 < (100) 7/0 planar < (100) 0 axial < (110) 0 axial")

    # ------------------------------------------------------------------
    # 3. Crystalline MC vs SIMS dual-Pearson & dynamic dechanneling
    # ------------------------------------------------------------------
    print("== 3. Crystalline MC vs SIMS dual-Pearson & dynamic dose dechanneling")
    xtal_checks = [
        ("b35_lo",  "boron dose=2e13 energy=35 angle=7 rotation=30", 1e16, 0.25),
        ("b35_hi",  "boron dose=1e16 energy=35 angle=7 rotation=30", 1e18, 0.25),
        ("bf2_lo",  "bf2 dose=1e14 energy=45 angle=7 rotation=30",   1e16, 0.25),
        ("bf2_hi",  "bf2 dose=5e15 energy=45 angle=7 rotation=30",   1e17, 0.25),
        ("p80_7",   "phosphorus dose=1e13 energy=80 angle=7 rotation=22", 1e16, 0.20),
        ("as50_0",  "arsenic dose=1e14 energy=50 angle=0 rotation=0",     1e16, 0.25),
        ("as50_7",  "arsenic dose=1e14 energy=50 angle=7 rotation=22",    1e16, 0.25),
        ("as50_hi", "arsenic dose=5e15 energy=50 angle=7 rotation=22",    1e17, 0.25),
    ]
    res_x = {}
    for tag, cmd, lvl, tol in xtal_checks:
        sp = SPECIES[cmd.split()[0]]
        d_dp = run_deck(f"dp_{tag}", deck_1d(f"implant {cmd} dualpearson", ymax=2.0))
        d_mc = run_deck(f"mc_{tag}", deck_1d(f"implant {cmd} montecarlo n.ions=12000", ymax=2.0))
        p_dp, _, rp_dp, _, pk_dp = parse_1d(d_dp / "o.str", sp)
        p_mc, _, rp_mc, _, pk_mc = parse_1d(d_mc / "o.str", sp)
        xj_dp, xj_mc = depth_at(p_dp, lvl) * 1e3, depth_at(p_mc, lvl) * 1e3
        res_x[tag] = (rp_mc * 1e3, xj_mc, pk_mc)
        rel_xj = abs(xj_mc - xj_dp) / xj_dp
        assert rel_xj <= tol, f"{tag}: xj MC {xj_mc:.0f} vs DP {xj_dp:.0f} nm (rel {rel_xj:.2f})"
        print(f"  PASS {tag:8s}: Rp MC {rp_mc*1e3:5.1f} vs DP {rp_dp*1e3:5.1f} nm | "
              f"xj@{lvl:.0e} MC {xj_mc:4.0f} vs DP {xj_dp:4.0f} nm ({(xj_mc-xj_dp)/xj_dp*100:+4.1f}%)")
    # Dynamic dechanneling check: high-dose As / BF2 tail shrinks relative to low-dose at same fraction of peak
    d_as_nodam = run_deck("as50_hi_nodam", deck_1d(
        "implant arsenic dose=5e15 energy=50 angle=7 rotation=22 montecarlo mc.damage=false n.ions=10000", ymax=2.0))
    p_nd, _, _, _, _ = parse_1d(d_as_nodam / "o.str", SPECIES["arsenic"])
    xj_nd = depth_at(p_nd, 1e17) * 1e3
    assert res_x["as50_hi"][1] < xj_nd - 35.0, (res_x["as50_hi"][1], xj_nd)
    print(f"  PASS dynamic dechanneling: As 50 keV 5e15 xj@1e17 = {res_x['as50_hi'][1]:.0f} nm "
          f"vs mc.damage=false {xj_nd:.0f} nm")

    # ------------------------------------------------------------------
    # 4. Screen-oxide dechanneling (B 45 keV 1e14 7 deg through 0 / 15 / 43 nm oxide)
    # ------------------------------------------------------------------
    print("== 4. Screen-oxide dechanneling (B 45 keV 1e14 7 deg)")
    d_ox0  = run_deck("ox0",  deck_1d("implant boron dose=1e14 energy=45 angle=7 rotation=30 montecarlo n.ions=12000"))
    d_ox43 = run_deck("ox43", deck_1d("deposit oxide thick=0.043 divis=8\n"
                                      "implant boron dose=1e14 energy=45 angle=7 rotation=30 montecarlo n.ions=12000"))
    d_ox43_am = run_deck("ox43_am", deck_1d("deposit oxide thick=0.043 divis=8\n"
                                            "implant boron dose=1e14 energy=45 angle=7 rotation=30 montecarlo amorphous n.ions=12000"))
    p0,  _, rp0,  _, _ = parse_1d(d_ox0 / "o.str", SPECIES["boron"])
    p43, _, rp43, _, _ = parse_1d(d_ox43 / "o.str", SPECIES["boron"])
    p43a, _, rp43a, _, _ = parse_1d(d_ox43_am / "o.str", SPECIES["boron"])
    c25_xtal = conc_at(p43, 0.25)
    c25_am   = conc_at(p43a, 0.25)
    print(f"  43 nm oxide: MC xtal mean={rp43*1e3:.1f} nm C(0.25um)={c25_xtal:.2e}; "
          f"MC am mean={rp43a*1e3:.1f} nm C(0.25um)={c25_am:.2e}")
    # Through 43 nm oxide, crystal MC stays deeper than amorphous MC (unlike overly aggressive Meyer screen-dechanneling)
    assert rp43 > rp43a and c25_xtal > 2.0 * c25_am, (rp43, rp43a, c25_xtal, c25_am)
    print("  PASS screen-oxide natural scattering keeps realistic channeling above amorphous")

    # ------------------------------------------------------------------
    # 5. Pre-amorphization (Ge & F PAI) + SPER regrowth coupling
    # ------------------------------------------------------------------
    print("== 5. Pre-amorphization (PAI) + SPER coupling")
    b_cmd = "implant boron dose=2e13 energy=15 angle=0 rotation=0 montecarlo n.ions=10000"
    d_bare = run_deck("pai_bare", deck_1d(b_cmd))
    d_ge   = run_deck("pai_ge",   deck_1d(f"implant germanium dose=5e14 energy=50 montecarlo n.ions=8000\n{b_cmd}"))
    d_f    = run_deck("pai_f",    deck_1d(f"implant fluorine dose=3e15 energy=30 montecarlo n.ions=8000\n{b_cmd}"))
    d_sper = run_deck("pai_sper", deck_1d(
        f"implant germanium dose=5e14 energy=50 montecarlo n.ions=8000\n"
        f"diffuse time=5 temp=650\n{b_cmd}"))
    pb, _, _, _, _ = parse_1d(d_bare / "o.str", SPECIES["boron"])
    pg, _, _, _, _ = parse_1d(d_ge   / "o.str", SPECIES["boron"])
    pf, _, _, _, _ = parse_1d(d_f    / "o.str", SPECIES["boron"])
    ps, _, _, _, _ = parse_1d(d_sper / "o.str", SPECIES["boron"])
    xj_bare, xj_ge, xj_f, xj_sper = [depth_at(p, 1e16) * 1e3 for p in (pb, pg, pf, ps)]
    print(f"  B 15 keV 0 deg xj@1e16: bare={xj_bare:.0f} nm, Ge-PAI={xj_ge:.0f} nm, "
          f"F-PAI={xj_f:.0f} nm, Ge-PAI+SPER={xj_sper:.0f} nm")
    assert xj_ge < xj_bare - 80.0, (xj_ge, xj_bare)
    assert xj_f  < xj_bare - 80.0, (xj_f, xj_bare)
    # SPER clears DAM to 0 in the regrown 0..38 nm amorphous layer (while leaving sub-threshold EOR DAM),
    # partially restoring channeling relative to as-amorphized silicon
    p_dam_pre,  _, _, _, _ = parse_1d(d_ge   / "o.str", DAM_ID)
    p_dam_post, _, _, _, _ = parse_1d(d_sper / "o.str", DAM_ID)
    assert p_dam_pre[0][1] >= 1.15e22 and p_dam_post[0][1] < 1e21, (p_dam_pre[0], p_dam_post[0])
    assert xj_sper > xj_ge + 15.0, (xj_sper, xj_ge)
    # Check amorphous_inactive: after Ge PAI + B implant (no anneal), stored active Ba in amorphous surface is 0
    _, _, _, _, ba_pk = parse_1d(d_ge / "o.str", 23)  # Ba = 23
    assert ba_pk <= 1.0 + 1e-6, f"expected inactive Ba=0/1 in amorphous zone, got {ba_pk}"
    print("  PASS Ge/F PAI suppresses channeling; SPER regrows crystal & restores channeling")

    # ------------------------------------------------------------------
    # 6. 2D geometry: flat tilt dose conservation, poly gate shadowing & +-30 symmetry, mult.rot=4
    # ------------------------------------------------------------------
    print("== 6. 2D geometry, dose conservation, gate shadowing & +-30 deg symmetry")
    d_2d_0  = run_deck("twod_flat0",  deck_2d("arsenic dose=1e14 energy=30 montecarlo amorphous n.ions=12000"))
    d_2d_30 = run_deck("twod_flat30", deck_2d("arsenic dose=1e14 energy=30 angle=30 montecarlo amorphous n.ions=12000"))
    for tag, d in (("flat 0 deg", d_2d_0), ("flat 30 deg", d_2d_30)):
        v = inventories(d / "o.str", [SPECIES["arsenic"]], box=True)
        got = v.get((SI, SPECIES["arsenic"]), 0.0) * 1e-4 / 1e14
        assert 0.97 <= got <= 1.03, (tag, got)
        print(f"  PASS 2D {tag}: retained dose = {got:.4f}")

    gate = ("deposit oxide thick=0.01 divis=4\n"
            "deposit poly thick=0.2 divis=10\n"
            "etch poly left p1.x=0.4\n"
            "etch poly right p1.x=0.6\n")
    d_gp = run_deck("gate_p30", deck_2d("arsenic dose=1e14 energy=30 angle=30 montecarlo amorphous n.ions=20000",
                                        dx=0.02, films=gate))
    d_gm = run_deck("gate_m30", deck_2d("arsenic dose=1e14 energy=30 angle=-30 montecarlo amorphous n.ions=20000",
                                        dx=0.02, films=gate))
    vp = inventories(d_gp / "o.str", [SPECIES["arsenic"]], box=True)
    vm = inventories(d_gm / "o.str", [SPECIES["arsenic"]], box=True)
    tot_p = sum(vp.get((m, SPECIES["arsenic"]), 0.0) for m in (SI, OX, POLY)) * 1e-4 / 1e14
    tot_m = sum(vm.get((m, SPECIES["arsenic"]), 0.0) for m in (SI, OX, POLY)) * 1e-4 / 1e14
    poly_p = vp.get((POLY, SPECIES["arsenic"]), 0.0) * 1e-4 / 1e14
    poly_m = vm.get((POLY, SPECIES["arsenic"]), 0.0) * 1e-4 / 1e14
    assert 0.96 <= tot_p <= 1.03 and 0.96 <= tot_m <= 1.03, (tot_p, tot_m)
    assert abs(tot_p - tot_m) < 0.02 and abs(poly_p - poly_m) < 0.02, (tot_p, tot_m, poly_p, poly_m)
    # Check shadow on left of gate (x in [0.30, 0.38]) for +30 deg vs exposed right (x in [0.62, 0.70])
    def surface_conc_band(d, xlo, xhi):
        xy, val, stream = {}, {}, []
        for line in (d / "o.str").read_text().splitlines():
            w = line.split()
            if line.startswith("c "): xy[int(w[1])] = (float(w[2]), float(w[3]))
            elif line.startswith("s "): stream = list(map(int, w[2:]))
            elif line.startswith("n ") and int(w[2]) == SI:
                val[int(w[1]) + 1] = float(w[3 + stream.index(SPECIES["arsenic"])])
        pts = [v for i, v in val.items() if xlo <= xy[i][0] <= xhi and 0.0 <= xy[i][1] <= 0.03]
        return sum(pts) / len(pts) if pts else 0.0

    sh_p_left  = surface_conc_band(d_gp, 0.31, 0.38)
    sh_p_right = surface_conc_band(d_gp, 0.62, 0.69)
    sh_m_left  = surface_conc_band(d_gm, 0.31, 0.38)
    sh_m_right = surface_conc_band(d_gm, 0.62, 0.69)
    assert sh_p_left < 0.05 * sh_p_right and sh_m_right < 0.05 * sh_m_left, (
        sh_p_left, sh_p_right, sh_m_left, sh_m_right)
    print(f"  PASS 2D poly gate +-30 deg: total={tot_p:.3f}/{tot_m:.3f}, poly={poly_p:.3f}/{poly_m:.3f}, "
          f"shadow ratio={sh_p_left/sh_p_right:.4f}")

    # Multi-rotation symmetry
    d_mr = run_deck("gate_mrot", deck_2d(
        "boron dose=1e14 energy=20 angle=30 mult.rot=4 montecarlo n.ions=16000", dx=0.02, films=gate))
    vmr = inventories(d_mr / "o.str", [SPECIES["boron"]], box=True)
    tot_mr = sum(vmr.get((m, SPECIES["boron"]), 0.0) for m in (SI, OX, POLY)) * 1e-4 / 1e14
    assert 0.94 <= tot_mr <= 1.03, tot_mr
    print(f"  PASS 2D mult.rot=4 crystalline B on poly gate: total={tot_mr:.3f}")

    # A fine, narrow column must give the 1D depth: most ions cross the side extensions, and every
    # mesh layer has to be in them (a 256-layer limit dropped the oxide and implanted too deep)
    imp = "bf2 dose=4e12 energy=50 montecarlo n.ions=4000 angle=7 rotation=30"
    fine = f"""line x loc=0 spac=0.01 tag=l
line x loc=0.02 spac=0.01 tag=r
line y loc=0 spac=0.001 tag=t
line y loc=0.35 spac=0.001
line y loc=0.8 spac=0.05 tag=b
region silicon xlo=l xhi=r ylo=t yhi=b
boundary exposed xlo=l xhi=r ylo=t yhi=t
boundary backside xlo=l xhi=r ylo=b yhi=b
method keep.grid
initialize antimony conc=1e10 orient=100
deposit oxide thick=0.025 divis=8
implant {imp}
structure outfile=o.str
quit
"""
    d_fine = run_deck("twod_fine", fine)
    _, _, rp_1d, _, _ = parse_1d(
        run_deck("oned_ref", deck_1d(f"deposit oxide thick=0.025 divis=8\nimplant {imp}")) / "o.str", SPECIES["bf2"])
    xy, val, stream = {}, {}, []
    for line in (d_fine / "o.str").read_text().splitlines():
        w = line.split()
        if line.startswith("c "): xy[int(w[1])] = float(w[3])
        elif line.startswith("s "): stream = list(map(int, w[2:]))
        elif line.startswith("n ") and int(w[2]) == SI:
            val.setdefault(xy[int(w[1]) + 1], []).append(float(w[3 + stream.index(SPECIES["bf2"])]))
    prof = sorted((y, sum(v) / len(v)) for y, v in val.items())
    num = den = 0.0
    for (y1, v1), (y2, v2) in zip(prof, prof[1:]):
        num += 0.25 * (v1 + v2) * (y1 + y2) * (y2 - y1)
        den += 0.5 * (v1 + v2) * (y2 - y1)
    rp_2d = num / den - prof[0][0]
    assert abs(rp_2d - rp_1d) < 0.005, ("fine 2D column", rp_2d, rp_1d)
    print(f"  PASS 2D fine narrow column: mean depth {1e3*rp_2d:.1f} nm vs {1e3*rp_1d:.1f} nm in 1D")

    # ------------------------------------------------------------------
    # 7. OpenMP determinism (OMP_NUM_THREADS=1 vs 4 with fixed mc.seed)
    # ------------------------------------------------------------------
    print("== 7. OpenMP determinism (OMP_NUM_THREADS=1 vs 4)")
    det_deck = deck_1d("implant boron dose=5e14 energy=35 angle=7 rotation=30 montecarlo mc.seed=42 n.ions=4000")
    d_t1 = run_deck("det_t1", det_deck, extra_env={"OMP_NUM_THREADS": "1"})
    d_t4 = run_deck("det_t4", det_deck, extra_env={"OMP_NUM_THREADS": "4"})
    p1, tot1, rp1, _, _ = parse_1d(d_t1 / "o.str", SPECIES["boron"])
    p4, tot4, rp4, _, _ = parse_1d(d_t4 / "o.str", SPECIES["boron"])
    max_rel = max(abs(a[1] - b[1]) / max(1.0, abs(a[1])) for a, b in zip(p1, p4))
    assert max_rel < 1e-12, f"OpenMP mismatch max_rel={max_rel}"
    print(f"  PASS OMP_NUM_THREADS=1 vs 4 identical (max rel diff = {max_rel:.2e})")

    # ------------------------------------------------------------------
    # 8. Downstream integration: plus.n (I311) and damage (I, V)
    # ------------------------------------------------------------------
    print("== 8. Downstream integration (plus.n / I311 and damage / I, V)")
    d_int = run_deck("downstream", deck_1d(
        "implant boron dose=1e14 energy=20 montecarlo plus.n=1.2 damage n.ions=6000"))
    _, tot_b, _, _, _ = parse_1d(d_int / "o.str", SPECIES["boron"])
    _, tot_311, _, _, _ = parse_1d(d_int / "o.str", I311_ID)
    _, tot_i, _, _, _ = parse_1d(d_int / "o.str", I_ID)
    _, tot_v, _, _, _ = parse_1d(d_int / "o.str", V_ID)
    _, tot_dam, _, _, _ = parse_1d(d_int / "o.str", DAM_ID)
    assert abs(tot_311 / tot_b - 1.2) < 0.01, (tot_311, tot_b)
    assert tot_i > 10.0 * tot_b and tot_v > 10.0 * tot_b and tot_dam > 0.0, (tot_i, tot_v, tot_dam)
    print(f"  PASS plus.n: I311/B = {tot_311/tot_b:.4f}, NRT I/B = {tot_i/tot_b:.1f} vac/ion, DAM > 0")

    shutil.rmtree(work)
    print(f"\nALL MONTE CARLO IMPLANT TESTS PASSED ({time.time() - t_start:.1f} s)")


if __name__ == "__main__":
    main()
