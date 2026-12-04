#!/usr/bin/env python3
"""Verify native temperature ramp support on the diffuse card:
1. Intrinsic Boron ramp (800->1000 C in 20 min + 1000->800 C in 40 min) matches
   exact Arrhenius-equivalent constant-T anneal at 1000 C (< 0.5% RMS / sigma^2).
2. All four ramp syntaxes (t.final, t.rate, t.final+t.rate without time, and
   ramp start=... stop=...) produce identical profiles.
3. Inert ramps crossing SUPREM4_MIN_DIFFUSION_TEMP (400->1000->400 C) succeed
   without NaN and match the >=700 C portion.
4. Oxidizing dryo2 ramp (800->1000 C) grows oxide cleanly between 800 C and 1000 C bounds.
5. Inconsistent (time, t.rate, t.final) combinations are rejected explicitly.
"""
import argparse
import json
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path

KB = 8.61738e-5  # eV/K (matches suprem4/src/include/constant.h)


def parse_1d_boron(str_path: Path):
    """Return sorted [(y_um, B_cm3)] in silicon from a 1D SUPREM-IV .str file."""
    pts = {}
    b_idx = None
    rows = []
    with str_path.open("r", errors="replace") as f:
        for line in f:
            toks = line.split()
            if not toks:
                continue
            tag = toks[0]
            if tag == "c":
                pts[int(toks[1])] = (float(toks[2]), float(toks[3]))
            elif tag == "s":
                # s <nimp> <id0> <id1> ...  (imp ID 5 = Boron)
                ids = [int(x) for x in toks[2:]]
                if 5 in ids:
                    b_idx = ids.index(5)
            elif tag == "n" and b_idx is not None:
                # n <0-based pt> <mat> <sol0> ...
                pt_id = int(toks[1]) + 1
                mat = int(toks[2])
                if mat == 3:  # Si
                    val = float(toks[3 + b_idx])
                    # In mode one.dim, coordinate 0 (x) is depth in um
                    depth = pts[pt_id][0]
                    rows.append((depth, val))
    rows.sort()
    return rows


def oxide_thickness_um(str_path: Path):
    """Return oxide thickness in um for a 1D structure."""
    pts = {}
    ox_x = []
    with str_path.open("r", errors="replace") as f:
        for line in f:
            toks = line.split()
            if not toks:
                continue
            if toks[0] == "c":
                pts[int(toks[1])] = (float(toks[2]), float(toks[3]))
            elif toks[0] == "n":
                pt_id = int(toks[1]) + 1
                mat = int(toks[2])
                if mat == 1:  # SiO2
                    ox_x.append(pts[pt_id][0])
    if not ox_x:
        return 0.0
    return max(ox_x) - min(ox_x)


def run_deck(binary: Path, data: Path, work: Path, name: str, deck: str):
    deck_path = work / f"{name}.in"
    log_path = work / f"{name}.log"
    deck_path.write_text(deck)
    env = os.environ.copy()
    for k, fn in [
        ("KEYFILE", "suprem.uk"),
        ("SUP4KEYFILE", "suprem.uk"),
        ("SUP4MODELRC", "modelrc"),
        ("IMPFILE", "sup4gs.imp"),
        ("SUP4IMPDATA", "sup4gs.imp"),
    ]:
        env[k] = str(data / fn)
    with deck_path.open("rb") as stdin, log_path.open("wb") as log:
        rc = subprocess.run(
            [str(binary)],
            stdin=stdin,
            stdout=log,
            stderr=subprocess.STDOUT,
            cwd=work,
            env=env,
            timeout=60,
        ).returncode
    return rc, log_path.read_text(errors="replace")


def second_moment(profile):
    """Compute <y^2> - <y>^2 (um^2) of a 1D profile using trapezoidal integration."""
    m0 = m1 = m2 = 0.0
    for (x0, c0), (x1, c1) in zip(profile, profile[1:]):
        dx = x1 - x0
        if dx <= 0:
            continue
        xm = 0.5 * (x0 + x1)
        cm = 0.5 * (c0 + c1)
        m0 += cm * dx
        m1 += cm * xm * dx
        m2 += cm * xm * xm * dx
    mean = m1 / m0
    return m2 / m0 - mean * mean


def exact_equiv_minutes(t0_c, t1_c, dur_min, ea_ev, tref_c):
    """Exact Arrhenius integral normalized to tref_c (using 273.0 K offset as in SUPREM-IV)."""
    n = 20000
    dt = dur_min / n
    tref = tref_c + 273.0
    ref_rate = math.exp(-ea_ev / (KB * tref))
    acc = 0.0
    for i in range(n):
        f = (i + 0.5) / n
        tk = (t0_c + (t1_c - t0_c) * f) + 273.0
        acc += math.exp(-ea_ev / (KB * tk)) * dt
    return acc / ref_rate


BASE_HEADER = """option quiet
mode one.dim
line x loc=0.0 spac=0.005 tag=top
line x loc=0.6 spac=0.01
line x loc=2.0 spac=0.05 tag=bottom
region silicon xlo=top xhi=bottom
boundary exposed xlo=top xhi=top
boundary backside xlo=bottom xhi=bottom
init phosphorus conc=1e14 orient=100
implant boron dose=1e11 energy=50 pearson
method fermi
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--binary", type=Path, required=True)
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    binary = args.binary.resolve()
    data = binary.parent.parent / "data"
    work = (args.output or Path(tempfile.mkdtemp(prefix="suprem4_ramp_test_"))).resolve()
    work.mkdir(parents=True, exist_ok=True)

    results = {}

    # 1. Exact Arrhenius equivalence: 800->1000 (20m) + 1000->800 (40m) vs constant 1000 C
    # For intrinsic boron in calibrated modelrc, Dix.E = Dip.E = 3.46 eV.
    eq_up = exact_equiv_minutes(800.0, 1000.0, 20.0, 3.46, 1000.0)
    eq_dn = exact_equiv_minutes(1000.0, 800.0, 40.0, 3.46, 1000.0)
    eq_tot = eq_up + eq_dn

    rc_ramp, log_ramp = run_deck(
        binary, data, work, "ramp_cycle",
        BASE_HEADER
        + "boron silicon /gas Trn.0=0\n"
        + "diffuse time=20 temp=800 t.final=1000 nitrogen\n"
        + "diffuse time=40 temp=1000 t.final=800 nitrogen continue\n"
        + "structure outfile=ramp_cycle.str\nquit\n",
    )
    rc_eq, log_eq = run_deck(
        binary, data, work, "const_equiv",
        BASE_HEADER
        + "boron silicon /gas Trn.0=0\n"
        + f"diffuse time={eq_tot:.6f} temp=1000 nitrogen\n"
        + "structure outfile=const_equiv.str\nquit\n",
    )
    p_ramp = parse_1d_boron(work / "ramp_cycle.str")
    p_eq = parse_1d_boron(work / "const_equiv.str")
    var_ramp = second_moment(p_ramp)
    var_eq = second_moment(p_eq)
    rel_var_err = abs(var_ramp - var_eq) / var_eq
    max_rel_conc = max(
        abs(c1 - c2) / max(c2, 1e13)
        for (_, c1), (_, c2) in zip(p_ramp, p_eq)
        if c2 > 5e14
    )
    results["arrhenius_equivalence"] = {
        "rc_ramp": rc_ramp,
        "rc_eq": rc_eq,
        "eq_minutes_at_1000C": round(eq_tot, 5),
        "var_ramp_um2": round(var_ramp, 7),
        "var_equiv_um2": round(var_eq, 7),
        "rel_var_err": round(rel_var_err, 6),
        "max_rel_conc_above_5e14": round(max_rel_conc, 6),
        "passed": rc_ramp == 0 and rc_eq == 0 and rel_var_err < 0.003 and max_rel_conc < 0.01,
    }

    # 2. All four syntaxes match identically
    syntax_decks = {
        "syn_tfinal": "diffuse time=20 temp=800 t.final=1000 nitrogen\n",
        "syn_trate": "diffuse time=20 temp=800 t.rate=10 nitrogen\n",
        "syn_no_time": "diffuse temp=800 t.final=1000 t.rate=10 nitrogen\n",
        "syn_legacy_ramp": "diffuse time=20 ramp start=800 stop=1000 nitrogen\n",
    }
    syn_profiles = {}
    syn_rcs = {}
    for name, card in syntax_decks.items():
        rc, _ = run_deck(
            binary, data, work, name,
            BASE_HEADER + card + f"structure outfile={name}.str\nquit\n",
        )
        syn_rcs[name] = rc
        syn_profiles[name] = parse_1d_boron(work / f"{name}.str")
    ref = syn_profiles["syn_tfinal"]
    syn_diffs = {}
    for name, prof in syn_profiles.items():
        syn_diffs[name] = max(
            abs(c1 - c2) / max(c2, 1e10) for (_, c1), (_, c2) in zip(prof, ref)
        )
    results["syntax_equivalence"] = {
        "rcs": syn_rcs,
        "max_rel_diff_vs_tfinal": syn_diffs,
        "passed": all(rc == 0 for rc in syn_rcs.values()) and all(d < 1e-5 for d in syn_diffs.values()),
    }

    # 3. Inert ramp crossing SUPREM4_MIN_DIFFUSION_TEMP (400 -> 1000 -> 400 C)
    rc_sub, log_sub = run_deck(
        binary, data, work, "sub700_ramp",
        BASE_HEADER
        + "diffuse time=60 temp=400 t.final=1000 nitrogen\n"
        + "diffuse time=60 temp=1000 t.final=400 nitrogen continue\n"
        + "structure outfile=sub700_ramp.str\nquit\n",
    )
    rc_700, _ = run_deck(
        binary, data, work, "from700_ramp",
        BASE_HEADER
        + "diffuse time=30 temp=700 t.final=1000 nitrogen\n"
        + "diffuse time=30 temp=1000 t.final=700 nitrogen continue\n"
        + "structure outfile=from700_ramp.str\nquit\n",
    )
    p_sub = parse_1d_boron(work / "sub700_ramp.str")
    p_700 = parse_1d_boron(work / "from700_ramp.str")
    sub_diff = max(
        abs(c1 - c2) / max(c2, 1e13)
        for (_, c1), (_, c2) in zip(p_sub, p_700)
        if c2 > 1e14
    )
    results["sub_tmin_ramp"] = {
        "rc_sub": rc_sub,
        "rc_700": rc_700,
        "max_rel_diff_vs_700": round(sub_diff, 6),
        "skipped_head": "skipping initial" in log_sub,
        "skipped_tail": "skipping final" in log_sub,
        "passed": rc_sub == 0 and rc_700 == 0 and sub_diff < 1e-3 and "skipping initial" in log_sub and "skipping final" in log_sub,
    }

    # 4. Oxidizing dryo2 ramp (800 -> 1000 C over 20 min)
    rc_ox800, _ = run_deck(
        binary, data, work, "ox_800",
        BASE_HEADER + "diffuse time=20 temp=800 dryo2\nstructure outfile=ox_800.str\nquit\n",
    )
    rc_oxramp, _ = run_deck(
        binary, data, work, "ox_ramp",
        BASE_HEADER + "diffuse time=20 temp=800 t.final=1000 dryo2\nstructure outfile=ox_ramp.str\nquit\n",
    )
    rc_ox1000, _ = run_deck(
        binary, data, work, "ox_1000",
        BASE_HEADER + "diffuse time=20 temp=1000 dryo2\nstructure outfile=ox_1000.str\nquit\n",
    )
    tox_800 = oxide_thickness_um(work / "ox_800.str") * 1e3
    tox_ramp = oxide_thickness_um(work / "ox_ramp.str") * 1e3
    tox_1000 = oxide_thickness_um(work / "ox_1000.str") * 1e3
    results["oxidizing_ramp"] = {
        "tox_800_nm": round(tox_800, 3),
        "tox_ramp_nm": round(tox_ramp, 3),
        "tox_1000_nm": round(tox_1000, 3),
        "passed": rc_ox800 == 0 and rc_oxramp == 0 and rc_ox1000 == 0 and (tox_800 < tox_ramp < tox_1000),
    }

    # 5. Inconsistent (time, t.rate, t.final) rejected cleanly
    rc_bad, log_bad = run_deck(
        binary, data, work, "bad_inconsistent",
        BASE_HEADER + "diffuse time=10 temp=800 t.final=1000 t.rate=10 nitrogen\nquit\n",
    )
    results["inconsistent_rejected"] = {
        "has_error_msg": "inconsistent time" in log_bad,
        "passed": "inconsistent time" in log_bad,
    }

    # 6. Seamless continue from ramp into soak at t.final (two.dim: no 1e-6 s restart)
    rc_cont, log_cont = run_deck(
        binary, data, work, "ramp_then_soak",
        BASE_HEADER.replace("method fermi", "method two.dim")
        + "diffuse time=10 temp=800 t.final=1000 nitrogen\n"
        + "diffuse time=5 temp=1000 nitrogen continue\n"
        + "structure outfile=ramp_then_soak.str\nquit\n",
    )
    soak_steps = re.findall(r"Solving\s+600\s+\+\s+([0-9.eE+-]+)", log_cont)
    first_soak_dt = float(soak_steps[0]) if soak_steps else 0.0
    results["seamless_continue_after_ramp"] = {
        "rc": rc_cont,
        "first_soak_dt_s": first_soak_dt,
        "passed": rc_cont == 0 and first_soak_dt > 0.1,
    }

    all_passed = all(v["passed"] for v in results.values())
    report = {"binary": str(binary), "all_passed": all_passed, "checks": results}
    (work / "result.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    print(f"{'PASS' if all_passed else 'FAIL'} diffuse ramp suite; {work}")
    raise SystemExit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
