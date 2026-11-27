#!/usr/bin/env python3
"""Replay corpus for the geometry core: fast regression without SUPREM.

  tools/core_corpus.py build             # sample dumped flows into build/corpus
  tools/core_corpus.py run [--sanitize] [--jobs N] [NAME ...]

`build` copies a sample of each dumped flow (SUPREM4_CORE_DUMP=DIR) listed in
SOURCES: the first input (the reference mesh) and every `every`-th after it,
with their .call sidecars.  `run` replays each sequence through core_replay
(build/core_il, or build/core_asan with --sanitize: AddressSanitizer + UBSan)
and prints one PASS/FAIL line per sequence; exit status 1 on any failure.

Sources are local experiment dumps (untracked); add a flow by adding a line.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "build" / "corpus"
E = ROOT / "experiments"

# name: (dump directory, every, step dt for dumps without sidecars, SUPREM4_CORE_* env)
SOURCES = {
    "pmos_layer_pad": (E / "m1_flows_20261126/pmos_repro/dump", 1, 18.4569, {"SUPREM4_CORE_INTERFACE_H": "0.002"}),
    "nmos_locos": (E / "m10b_mesh_20261124/locos_fail/q2/dump", 6, 5, {}),
    "nmos_locos_layer": (E / "m10b_mesh_20261124/locos_fail/q2/dump", 12, 5, {"SUPREM4_CORE_INTERFACE_H": "0.002"}),
    "poly_base": (E / "wp6d_hook_20261123/c6/base/dump", 25, 5, {}),
    "poly_narrow": (E / "wp6d_hook_20261123/run5/narrow025/dump", 20, 5, {}),
    "poly_wet900": (E / "wp6d_hook_20261123/run5/wet900_20/dump", 30, 5, {}),
    "poly_dry1000": (E / "wp6d_hook_20261123/run6/dry1000_120/dump", 10, 5, {}),
    # M1.5: deposit / etch calls (geometry 1 in the sidecar) ahead of the oxidation
    "poly_base_geometry": (E / "m15_smoke_20261127/base/dump", 3, 5, {}),
    # M1.5 resolution weld: geometry calls + the oxidation call with a 0.9 A edge cluster (mini rand7_10 call 18)
    "weld_rand7_10": (E / "m17_weld_20261127/mini_rand7_10_call18", 1, 5, {}),
    # M1.5: sharp junction corner with an unsplittable edge, two-split clusters (mini narrow025, all calls)
    "mini_narrow025": (E / "m17_weld_20261127/mini_narrow025_dump", 1, 5, {}),
    # M1.5: spacer etch-back (geometry calls): insertion clearance against all points, 1 A floor
    "geo_spacer_thin": (E / "m17_weld_20261127/geo_spacer_thin_dump", 1, 5, {}),
    # deposits with their film parameters (layered poly film, cut snap, region merge on the etch-back)
    "geo_spacer_layered": (E / "m17_weld_20261127/geo_spacer_layered_dump", 1, 5, {}),
    # RIT AdvCmos poly deposit (layered film over the field window; an unused point once orphaned)
    "advcmos_poly_deposit": (E / "m17_weld_20261127/advcmos_poly_deposit", 1, 5, {}),
}


def build() -> None:
    for name, (src, every, _, _) in SOURCES.items():
        files = sorted(src.glob("core_in_*.str"))
        if not files:
            print(f"skip {name}: no dumps in {src}")
            continue
        dst = CORPUS / name
        if dst.exists():
            shutil.rmtree(dst)
        dst.mkdir(parents=True)
        picked = files[::every]
        for f in picked:
            shutil.copy2(f, dst / f.name)
            side = f.with_suffix(".call")
            if side.exists():
                shutil.copy2(side, dst / side.name)
        print(f"{name}: {len(picked)} of {len(files)} inputs")


def run(names: list[str], sanitize: bool, jobs: int, core: str | None = None, lenient: bool = False) -> int:
    exe = (Path(core) if core else ROOT / "build" / ("core_asan" if sanitize else "core_il")) / "core_replay"
    if not exe.exists():
        sys.exit(f"{exe} missing: build the core first")
    names = names or [n for n in SOURCES if (CORPUS / n).is_dir()]
    tmp = ROOT / "build" / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)

    def one(name: str) -> tuple[str, int, str]:
        _, _, dt, env = SOURCES[name]
        e = {k: v for k, v in __import__("os").environ.items() if not k.startswith("SUPREM4_CORE_")}
        e.update(env, TMPDIR=str(tmp), ASAN_OPTIONS="detect_leaks=0")
        r = subprocess.run([str(exe), "--quiet", "--step-dt", str(dt)] + (["--lenient"] if lenient else []) + [str(CORPUS / name)],
                           capture_output=True, text=True, env=e)
        out = r.stdout + r.stderr
        return name, r.returncode, out

    failed = 0
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        for name, rc, out in ex.map(one, names):
            summary = [l for l in out.splitlines() if l.startswith(("PASS", "FAIL"))]
            print(summary[-1] if summary and rc in (0, 1) else f"FAIL {name}: exit {rc}")
            if rc != 0:
                failed += 1
                for l in out.splitlines()[:12]:
                    if not l.startswith(("PASS",)):
                        print("   ", l[:300])
    print(f"{len(names) - failed}/{len(names)} sequences pass" + (" (sanitized)" if sanitize else ""))
    return 1 if failed else 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["build", "run"])
    p.add_argument("names", nargs="*")
    p.add_argument("--sanitize", action="store_true")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--core", help="core build directory (default build/core_il)")
    p.add_argument("--lenient", action="store_true", help="negative couplings are reported, not failures")
    a = p.parse_args()
    if a.action == "build":
        build()
        return 0
    return run(a.names, a.sanitize, a.jobs, a.core, a.lenient)


if __name__ == "__main__":
    raise SystemExit(main())
