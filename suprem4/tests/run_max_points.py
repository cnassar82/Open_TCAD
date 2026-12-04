#!/usr/bin/env python3
"""Verify deck-level method max.points / max.nodes point-budget control."""
import argparse
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path


def run_deck(binary: Path, data: Path, work: Path, name: str, deck: str):
    in_path = work / f"{name}.in"
    log_path = work / f"{name}.log"
    in_path.write_text(deck)
    env = os.environ.copy()
    env["SUPREM4_GEOMETRY_CORE"] = "1"
    env.pop("SUPREM4_MAX_POINTS", None)
    for k, fn in [
        ("KEYFILE", "suprem.uk"),
        ("SUP4KEYFILE", "suprem.uk"),
        ("SUP4MODELRC", "modelrc"),
        ("IMPFILE", "sup4gs.imp"),
        ("SUP4IMPDATA", "sup4gs.imp"),
    ]:
        env[k] = str(data / fn)
    with in_path.open("rb") as stdin, log_path.open("wb") as log:
        rc = subprocess.run(
            [str(binary)],
            stdin=stdin,
            stdout=log,
            stderr=subprocess.STDOUT,
            cwd=work,
            env=env,
            timeout=120,
        ).returncode
    return rc, log_path.read_text(errors="replace")


def count_points(str_path: Path) -> int:
    n = 0
    with str_path.open("r", errors="replace") as f:
        for line in f:
            if line.startswith("c "):
                n += 1
    return n


BASE = """option quiet
line x loc=0.0 spac=0.05 tag=left
line x loc=2.0 spac=0.05 tag=right
line y loc=0.0 spac=0.01 tag=top
line y loc=0.5 spac=0.02
line y loc=2.0 spac=0.05 tag=bottom
region silicon xlo=left xhi=right ylo=top yhi=bottom
boundary exposed xlo=left xhi=right ylo=top yhi=top
boundary backside xlo=left xhi=right ylo=bottom yhi=bottom
initialize boron conc=1e15 orient=100
implant phosphorus dose=1e14 energy=50 dualpearson
deposit oxide thick=0.2 divisions=6 space=0.03
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--binary", type=Path, required=True)
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    binary = args.binary.resolve()
    data = binary.parent.parent / "data"
    work = (args.output or Path(tempfile.mkdtemp(prefix="suprem4_maxpts_test_"))).resolve()
    work.mkdir(parents=True, exist_ok=True)

    # 1. Unlimited (max.points=0) vs capped (max.nodes=1200)
    rc_unlim, log_unlim = run_deck(
        binary, data, work, "unlim",
        BASE + "method fermi vertical max.points=0\ndiffuse time=5 temp=950 nitrogen\nstructure outfile=unlim.str\nquit\n",
    )
    rc_cap, log_cap = run_deck(
        binary, data, work, "capped",
        BASE + "method fermi vertical max.nodes=1200\ndiffuse time=5 temp=950 nitrogen\nstructure outfile=capped.str\nquit\n",
    )
    pts_unlim = count_points(work / "unlim.str") if (work / "unlim.str").exists() else -1
    pts_cap = count_points(work / "capped.str") if (work / "capped.str").exists() else -1
    triggered = "[point-budget]" in log_cap

    passed = (
        rc_unlim == 0
        and rc_cap == 0
        and pts_unlim > 1400
        and 200 < pts_cap < pts_unlim
        and pts_cap <= 1500
        and triggered
        and "errors detected on command input" not in log_unlim
        and "errors detected on command input" not in log_cap
    )
    report = {
        "binary": str(binary),
        "passed": passed,
        "pts_unlimited": pts_unlim,
        "pts_capped_1200": pts_cap,
        "budget_triggered": triggered,
        "rc_unlim": rc_unlim,
        "rc_cap": rc_cap,
    }
    (work / "result.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    print(f"{'PASS' if passed else 'FAIL'} max.points / max.nodes test; {work}")
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
