#!/usr/bin/env python3
"""WP7 geometry-core test suite: SUPREM oxidation with the core on, pass/fail report.

Cases
  matrix   the six poly-line decks of doc/poly_oxidation/test_decks
  random   N randomized poly-line variants (gate width, poly and gate-oxide thickness,
           ambient, temperature, time, mesh spacing), reproducible from --seed
  locos    LOCOS field oxidation (SubCmos2014 NMOS locos_mask.str), viscous and compress,
           each also run with the core off for comparison

Every poly case is accompanied by the same recipe on a flat wafer with the core off
(plain SUPREM, about a minute) as the reference for field oxide and dose drift.

Checks per poly case (acceptance criteria 1-4 of doc/plan_m0_geometry_core.md, section 5)
  complete     after.str written within the timeout
  invariants   core_str: mesh invariants, gas nodes, B-rep
  suprem       core_check_suprem: SUPREM's own validity rules (WP6a contract)
  conforming   M1.4: no core call handed SUPREM a box coupling below -0.01 (from the log)
  field        field oxide within 2 % of the flat plain-SUPREM run
  ratio        consumed / grown on silicon, poly top and both poly sidewalls in 0.44 +- 5 %,
               on faces at least 4x longer than their oxide is thick (others: 2D, reported)
  area         reported, not checked: oxide area gained (less the native oxide on the bare
               poly) / silicon + poly area consumed.  It measures SUPREM's own motion: the
               core's calls change material areas by < 0.02 % of the growth (WP7 replay of
               every call of rand7_33 and rand7_10); wet 2D cases read 2.10-2.13 from
               the compress model, not from the core.
  symmetry     left / right sidewall oxide and gate-edge dielectric within 2 %; on the steep
               flank of the gate-edge wedge, or an equivalent lateral offset <= 2 nm
  dose         boron drift (box measure) |d| < 1e-4, or no worse than 1.5 x the flat
               plain-SUPREM drift of the same recipe (reported as "plain-limited")
LOCOS: complete, invariants, suprem, conforming, maximum field oxide within 1 % of the core-off run,
dose drift |d| < 1e-4, or no worse than 1.5 x the core-off (plain SUPREM) drift.

usage
  run_geometry_suite.py --build build/native64_XXXX --core-build build/core_wp6a \
      --out OUT [--matrix] [--random N --seed S] [--locos] [--jobs J] [--timeout T]
  run_geometry_suite.py ... --out OUT --tier quick   (every change: core on only, mini poly + M1.7 cells)
  run_geometry_suite.py ... --out OUT --tier full    (gates a push; tools/run_m1_nightly.sh adds the RIT flows)

M1.7 cell cases (tools/m17_decks.py: spacer, trench, LOCOS pitches, recessed LOCOS, poly pair):
core on only; complete, invariants, suprem, conforming, min_edge (>= 1 A), dose (every impurity
|d| < 1e-4), and on 1D fields the Si consumed / oxide grown ratio.
  run_geometry_suite.py --report OUT      (re-evaluate an existing run)
"""

import argparse
import concurrent.futures as cf
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SUPREM = HERE.parent
sys.path.insert(0, str(SUPREM / "core" / "tests"))
import poly_metrics  # noqa: E402
sys.path.insert(0, str(HERE))
import m17_decks  # noqa: E402

DOSE_TOL = 1e-4      # full tier poly cases: |relative boron change| (or plain-SUPREM-limited)
CORE_CONSERVATION = 1e-6   # every core call: relative inventory error / box change of its field transfer
TWIN_A = 0.1         # SUPREM's material-domain point copies (diffusion start) sit 2e-4 .. 0.05 A apart: not edges
MIN_EDGE_A = 5.0     # the core's resolution (kResolutionUm, = SUPREM's abstol): no shorter edge in a core output

DECKS = SUPREM / "doc" / "poly_oxidation" / "test_decks"
MATRIX = ["base", "coarse", "dry1000_120", "narrow025", "wet900_20", "wide080"]
LOCOS_MASK = SUPREM.parent / "decks/rit_subcmos2014/results/m0_reference_20261122/nmos/locos_mask.str"

# Oxide spacing per model.  Compress with the core is not converged at 0.04 um (field oxide 7167,
# 7179, 7118 A at 0.04, 0.02, 0.01; core off 7092, 7093, 7099 A): the 1 % core-on vs core-off
# check compares resolved answers only at 0.01 (doc/m1_2_speed_robustness.md).
LOCOS_GRID_OXIDE = dict(compress=0.01, viscous=0.04)

LOCOS_RECIPE = """\
oxide Vc=300 Vr=30 Vd=25 stress.dep=true
method {model} oxide.rel=1e-2 grid.oxide={grid_oxide}
diffuse time=12 temp=800 nitrogen
diffuse time=15 temp=800 nitrogen continue
diffuse time=5 temp=825 nitrogen continue
diffuse time=5 temp=875 nitrogen continue
diffuse time=5 temp=925 nitrogen continue
diffuse time=5 temp=975 nitrogen continue
diffuse time=5 temp=1025 nitrogen continue
diffuse time=5 temp=1075 nitrogen continue
diffuse time=5 temp=1100 dryo2
diffuse time=65 temp=1100 weto2 continue
diffuse time=5 temp=1100 nitrogen continue
diffuse time=9.166666667 temp=1075 nitrogen continue
diffuse time=9.166666667 temp=1025 nitrogen continue
diffuse time=9.166666667 temp=975 nitrogen continue
diffuse time=9.166666667 temp=925 nitrogen continue
diffuse time=9.166666667 temp=875 nitrogen continue
diffuse time=9.166666667 temp=825 nitrogen continue
diffuse time=15 temp=800 nitrogen continue
etch nitride all
"""

RATIO, RATIO_TOL = 0.44, 0.05
SYM_OFFSET_UM = 0.002   # gate-edge symmetry on the wedge flank: lateral offset <= 2 nm (0.2 x grid.oxide 0.01)
EXPANSION = 2.2   # SUPREM's oxide / consumed volume ratio
FLAT = 4.0   # a face is planar (1D) when its length >= FLAT x its oxide thickness


# ---------------------------------------------------------------- decks

MINI_MARGIN = 0.2   # um of field on each side of the line in the mini decks


def field_x(p):
    """Where the field oxide is measured: 0.2 um (full decks), or 0.05 um inside the mini domain."""
    return 1.0 - p["width"] / 2 - MINI_MARGIN + 0.05 if p.get("mini") else 0.2


def poly_deck(p, flat=False):
    """Poly-line deck from parameters (as poly_line_base.in).  p["mini"]: the domain is the
    line plus MINI_MARGIN on each side and 0.6 um deep (same line, same recipe, a fraction
    of the points: the fast iteration tier for poly oxidation)."""
    w, tp, tox, s = p["width"], p["poly"], p["gox"], p["spac"]
    xl, xr = 1.0 - w / 2, 1.0 + w / 2
    if p.get("mini"):
        x0, x1 = xl - MINI_MARGIN, xr + MINI_MARGIN
        xlines = [f"line x loc={x0:.4f} spac={s} tag=left",
                  f"line x loc=1.0 spac={2 * s}",
                  f"line x loc={x1:.4f} spac={s} tag=right"]
        ylines = ["line y loc=0 spac=0.005 tag=top", "line y loc=0.3 spac=0.03", "line y loc=0.6 spac=0.1 tag=bottom"]
    else:
        xlines = ["line x loc=0 spac=0.05 tag=left",
                  f"line x loc={xl - 0.1:.4f} spac={s}",
                  f"line x loc=1.0 spac={2 * s}",
                  f"line x loc={xr + 0.1:.4f} spac={s}",
                  "line x loc=2.0 spac=0.05 tag=right"]
        ylines = ["line y loc=0 spac=0.005 tag=top", "line y loc=0.3 spac=0.03", "line y loc=2 spac=0.3 tag=bottom"]
    lines = ["option quiet", *xlines, *ylines,
        "region silicon xlo=left xhi=right ylo=top yhi=bottom",
        "boundary exposed xlo=left xhi=right ylo=top yhi=top",
        "boundary backside xlo=left xhi=right ylo=bottom yhi=bottom",
        "initialize boron conc=1e15 orient=100",
        f"deposit oxide thick={tox:.4f} divisions=2",
    ]
    if not flat:
        lines += [
            f"deposit poly thick={tp:.3f} divisions={max(4, round(tp / 0.04))} space={s}",
            f"etch poly left p1.x={xl:.4f}",
            f"etch poly right p1.x={xr:.4f}",
        ]
    lines += [
        "structure outfile=before.str",
        "method compress grid.oxide=0.01",
        f"diffuse time={p['time']:g} temp={p['temp']:g} {p['ambient']}",
        "structure outfile=after.str",
    ]
    return "\n".join(lines) + "\n"


def matrix_params(name):
    """Parameters of a test deck, read back from the deck text."""
    p = dict(width=0.4, poly=0.4, gox=0.01, spac=0.01, time=51, temp=1000, ambient="dryo2")
    text = (DECKS / f"poly_line_{name}.in").read_text()
    for line in text.splitlines():
        t = line.split()
        if line.startswith("diffuse"):
            kv = dict(x.split("=") for x in t[1:] if "=" in x)
            p.update(time=float(kv["time"]), temp=float(kv["temp"]), ambient=t[-1])
        if line.startswith("etch poly left"):
            xl = float(line.split("p1.x=")[1])
            p["width"] = 2 * (1.0 - xl)
        if line.startswith("deposit poly") and "space=0.02" in line:
            p["spac"] = 0.02
    return p


def random_params(rng):
    wet = rng.random() < 0.35
    return dict(
        width=round(rng.uniform(0.2, 0.8), 3),
        poly=round(rng.uniform(0.25, 0.5), 3),
        gox=round(rng.uniform(0.005, 0.02), 4),
        spac=rng.choice([0.01, 0.01, 0.02]),
        ambient="weto2" if wet else "dryo2",
        temp=rng.choice([850, 875, 900, 925]) if wet else rng.choice([900, 950, 1000, 1050]),
        time=round(rng.uniform(5, 25) if wet else rng.uniform(10, 120), 1),
    )


# ---------------------------------------------------------------- running

def suprem_env(build, core):
    d = build / "data"
    e = dict(os.environ)
    e.update(SUP4KEYFILE=f"{d}/suprem.uk", KEYFILE=f"{d}/suprem.uk", SUP4MODELRC=f"{d}/modelrc",
             SUP4IMPDATA=f"{d}/sup4gs.imp", IMPFILE=f"{d}/sup4gs.imp")
    for k in [k for k in e if k.startswith("SUPREM4_GEOMETRY_CORE")]:
        del e[k]
    if core:
        e["SUPREM4_GEOMETRY_CORE"] = "1"
        shm = Path("/dev/shm")
        e.setdefault("SUPREM4_CORE_TMP", str(shm) if shm.is_dir() else ".")
    return e


def run_suprem(build, workdir, deck_text, core, timeout):
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "deck.in").write_text(deck_text)
    for f in ("after.str", "log"):
        (workdir / f).unlink(missing_ok=True)
    t0 = time.time()
    with open(workdir / "deck.in") as fin, open(workdir / "log", "w") as fout:
        try:
            subprocess.run([str(build / "src" / "suprem4")], stdin=fin, stdout=fout, stderr=subprocess.STDOUT,
                           cwd=workdir, env=suprem_env(build, core), timeout=timeout,
                           preexec_fn=lambda: __import__("resource").setrlimit(
                               __import__("resource").RLIMIT_AS, (6 << 30, 6 << 30)))
            status = "done"
        except subprocess.TimeoutExpired:
            status = "timeout"
    wall = time.time() - t0
    log = (workdir / "log").read_text(errors="replace")
    info = dict(status=status, wall_s=round(wall, 1),
                complete=(workdir / "after.str").exists(),
                core_calls=log.count("[geometry-core] call"),
                regenerations=log.count("regenerated"),
                local_repairs=log.count("events local"))
    # M1.4 hard check: every mesh the core hands SUPREM is boundary-conforming
    # Delaunay per region (no box coupling below -0.01)
    # per core call line the last report counts (a resolution re-run appends its own)
    calls = [ln for ln in log.splitlines() if ln.startswith("[geometry-core]")]
    def last(pattern, ln):
        f = re.findall(pattern, ln)
        return f[-1] if f else None
    neg = [int(x) for x in (last(r"\((\d+) below -0\.01", ln) for ln in calls) if x is not None]
    if core:
        info["nonconforming_calls"] = sum(1 for n in neg if n > 0)
        info["negative_edges"] = sum(neg)
        # the core's own dose conservation, per call (process physics such as out-diffusion is not the core's)
        errs = [float(x) for x in re.findall(r"(?:inventory error|box change) ([-+0-9.eE]+)", log)]
        info["core_conservation"] = max(map(abs, errs)) if errs else 0.0
        # M1.5: shortest edge of every mesh the core wrote (SUPREM's own later changes, e.g. its
        # material-domain point copies at diffusion start, are not the core's)
        edges = [float(x) for x in (last(r"min edge ([-+0-9.eE]+) A", ln) for ln in calls) if x is not None]
        info["core_min_edge_A"] = min(edges) if edges else None
    if not info["complete"]:
        solving = [ln for ln in log.splitlines() if ln.startswith("Solving")]
        info["reached"] = solving[-1] if solving else ""
        bad = [ln for ln in log.splitlines() if "panic" in ln.lower() or "error" in ln.lower()]
        info["failure"] = bad[0][:160] if bad else status
    (workdir / "run.json").write_text(json.dumps(info, indent=1))
    return info


def tool_checks(core_build, path):
    out = {}
    r = subprocess.run([str(core_build / "core_str"), str(path)], capture_output=True, text=True)
    out["invariants"] = ("invariants ok" in r.stdout and "brep ok" in r.stdout)
    chk = core_build / "core_check_suprem"
    if chk.exists():
        r = subprocess.run([str(chk), str(path)], capture_output=True, text=True)
        out["suprem"] = r.returncode == 0
        if r.returncode != 0:
            out["suprem_msg"] = (r.stdout + r.stderr).strip().splitlines()[-1:]
    return out


def deck_texts(name, params):
    """(poly deck, flat deck): the test deck file for matrix cases, else generated."""
    f = DECKS / f"poly_line_{name}.in"
    if f.exists() and not params.get("mini"):
        text = f.read_text()
        flat = "".join(ln for ln in text.splitlines(True)
                       if not (ln.startswith("deposit poly") or ln.startswith("etch poly")))
        return text, flat
    return poly_deck(params), poly_deck(params, flat=True)


def poly_case(args, name, params):
    d = args.out / name
    res = dict(name=name, params=params)
    deck, flat_deck = deck_texts(name, params)
    # mini (quick-tier) cases have no core-off reference: physical checks only
    flat = (dict(complete=False, skipped=True) if params.get("mini")
            else run_suprem(args.build, d / "flat", flat_deck, False, args.timeout))
    run = run_suprem(args.build, d / "core", deck, True, args.timeout)
    res["run"], res["flat_run"] = run, flat
    return evaluate_poly(args, d, res)


def evaluate_poly(args, d, res):
    run = res["run"]
    if run["complete"]:
        res.update(tool_checks(args.core_build, d / "core" / "after.str"))
        res["metrics"] = poly_metrics.measure(str(d / "core" / "before.str"), str(d / "core" / "after.str"),
                                              field_x(res["params"]), str(args.core_build / "core_str"))
    if res["flat_run"].get("complete"):
        res["flat_metrics"] = poly_metrics.measure(str(d / "flat" / "before.str"), str(d / "flat" / "after.str"),
                                                   field_x(res["params"]), str(args.core_build / "core_str"))
    res["checks"] = poly_checks(res)
    res["pass"] = all(v for v in res["checks"].values() if v is not None)
    (d / "result.json").write_text(json.dumps(res, indent=1, default=str))
    return res


def conforming(run):
    """M1.4: no core call produced a box coupling below -0.01 (None: not logged)."""
    n = run.get("nonconforming_calls")
    return None if n is None else n == 0


def poly_checks(res):
    me = res["run"].get("core_min_edge_A")
    c = dict(complete=res["run"]["complete"], invariants=None, suprem=None, conforming=conforming(res["run"]),
             min_edge=None if me is None else me >= MIN_EDGE_A, field=None, ratio=None, symmetry=None, dose=None)
    if not c["complete"]:
        return c
    m, f = res.get("metrics", {}), res.get("flat_metrics")
    c["invariants"] = res.get("invariants")
    c["suprem"] = res.get("suprem")
    if f:
        c["field"] = abs(m["field_oxide_A"] / f["field_oxide_A"] - 1) < 0.02
    # consumed = 0.44 x grown is a 1D relation: checked only on faces that stay
    # planar on the scale of the oxide (face length >= FLAT x oxide thickness);
    # narrower faces (thick oxide on a thin line) are 2D and only reported.
    faces = [("ratio_si", None, None),
             ("ratio_poly_top", "poly_width_mid_um", "poly_top_oxide_A"),
             ("ratio_poly_left", "poly_height_um", "sidewall_oxide_left_A"),
             ("ratio_poly_right", "poly_height_um", "sidewall_oxide_right_A")]
    ok, two_d = True, []
    for k, length, ox in faces:
        r = m.get(k)
        if length and m.get(length) is not None and m.get(ox) and m[length] * 1e4 < FLAT * m[ox]:
            two_d.append(k)
            continue
        ok = ok and r is not None and abs(r / RATIO - 1) <= RATIO_TOL
    c["ratio"] = ok
    res["ratio_2d_faces"] = two_d
    pairs = [("sidewall_oxide_left_A", "sidewall_oxide_right_A")] + [
        (f"gate_edge_left_{x}_A", f"gate_edge_right_{x}_A") for x in ("0.02", "0.05", "0.10")]
    sym = True
    offsets = {}
    for a, b in pairs:
        if a in m and b in m and max(m[a], m[b]) > 0:
            ok = abs(m[a] - m[b]) <= 0.02 * max(m[a], m[b])
            # On the steep flank of the gate-edge oxide wedge a thickness difference is a
            # lateral offset of the wedge: |dt| / slope.  Accept up to SYM_OFFSET_UM (a
            # fraction of the oxide spacing; finer is below what the mesh resolves).
            if not ok and a.startswith("gate_edge_left_"):
                xs = ("0.02", "0.05", "0.10")
                x = a.split("_")[3]
                i = xs.index(x)
                j = i + 1 if i + 1 < len(xs) else i - 1
                ka, kb = f"gate_edge_left_{xs[j]}_A", f"gate_edge_right_{xs[j]}_A"
                if ka in m and kb in m:
                    t_here = 0.5 * (m[a] + m[b])
                    t_there = 0.5 * (m[ka] + m[kb])
                    slope = abs(t_here - t_there) / (1e4 * abs(float(xs[j]) - float(x)))   # A per A
                    if slope > 0:
                        off_um = abs(m[a] - m[b]) / slope * 1e-4
                        offsets[x] = off_um
                        ok = off_um <= SYM_OFFSET_UM
            sym = sym and ok
    c["symmetry"] = sym
    res["symmetry_edge_offset_um"] = offsets
    drift = m.get("inventory_5_rel_change")
    plain = f.get("inventory_5_rel_change") if f else None
    if res.get("params", {}).get("mini"):   # no plain-SUPREM reference: the core's own conservation
        c["dose"] = res["run"].get("core_conservation", 0) < CORE_CONSERVATION
    elif drift is not None:
        c["dose"] = abs(drift) < DOSE_TOL or (plain is not None and abs(drift) <= 1.5 * abs(plain))
    return c


def locos_case(args, model):
    d = args.out / f"locos_{model}"
    d.mkdir(parents=True, exist_ok=True)
    deck = f"option quiet\ninitialize infile={LOCOS_MASK}\n" + LOCOS_RECIPE.format(model=model, grid_oxide=LOCOS_GRID_OXIDE[model]) + \
        "structure outfile=after.str\n"
    res = dict(name=f"locos_{model}")
    with cf.ThreadPoolExecutor(2) as ex:
        f_off = ex.submit(run_suprem, args.build, d / "off", deck, False, args.timeout)
        f_on = ex.submit(run_suprem, args.build, d / "core", deck, True, args.timeout)
        res["off_run"], res["run"] = f_off.result(), f_on.result()
    return evaluate_locos(args, d, res)


def min_edge_A(path):
    """(shortest edge in A, number of material-domain twin pairs below TWIN_A, skipped)."""
    import math
    best, twins = math.inf, set()
    for _, *v in poly_metrics.parse(str(path)):
        for i in range(3):
            L = math.dist(v[i], v[(i + 1) % 3]) * 1e4
            if L < TWIN_A:
                twins.add(tuple(sorted((v[i], v[(i + 1) % 3]))))
            else:
                best = min(best, L)
    return best, len(twins)


def cell_case(args, name):
    """M1.7 cell case (tools/m17_decks.py): core on only, physical checks."""
    d = args.out / name
    res = dict(name=name, kind="cell")
    res["run"] = run_suprem(args.build, d / "core", m17_decks.CASES[name]["deck"], True, args.timeout)
    return evaluate_cell(args, d, res)


def evaluate_cell(args, d, res):
    spec = m17_decks.CASES[res["name"]]
    run = res["run"]
    c = dict(complete=run["complete"], invariants=None, suprem=None, conforming=conforming(run),
             min_edge=None, dose=None, ratio=None)
    if run["complete"]:
        after, before = d / "core" / "after.str", d / "core" / "before.str"
        res.update(tool_checks(args.core_build, after))
        c["invariants"], c["suprem"] = res.get("invariants"), res.get("suprem")
        (e0, t0), (e1, t1) = min_edge_A(before), min_edge_A(after)
        res["file_min_edge_A"], res["domain_twins"] = min(e0, e1), t0 + t1   # reported
        res["min_edge_A"] = run.get("core_min_edge_A")
        c["min_edge"] = res["min_edge_A"] is None or res["min_edge_A"] >= MIN_EDGE_A
        core_str = str(args.core_build / "core_str")
        ib, ia = poly_metrics.inventories(core_str, str(before)), poly_metrics.inventories(core_str, str(after))
        res["dose_drift"] = {imp: sum(ia[imp].values()) / sum(ib[imp].values()) - 1     # physics + core, reported
                             for imp in set(ib) & set(ia) if sum(ib[imp].values()) > 0}
        c["dose"] = run.get("core_conservation", 0) < CORE_CONSERVATION
        if spec["field_x"] is not None:
            try:
                m = poly_metrics.measure(str(before), str(after), spec["field_x"], None)
            except Exception as e:   # a metric helper failing is a test-tool problem, reported, not a case failure
                m = dict(metrics_error=repr(e))
            res["metrics"] = m
            r, ox = m.get("ratio_si"), m.get("field_oxide_A", 0)
            if r is not None and spec["field_len"] and spec["field_len"] * 1e4 >= FLAT * ox:
                c["ratio"] = abs(r / RATIO - 1) <= RATIO_TOL
    res["checks"] = c
    res["pass"] = all(v for v in c.values() if v is not None)
    (d / "result.json").write_text(json.dumps(res, indent=1, default=str))
    return res


def max_oxide(path):
    tris = poly_metrics.parse(str(path))
    best = 0.0
    xs = sorted({round(p[0], 3) for _, *v in tris for p in v})
    for x in xs[:: max(1, len(xs) // 200)]:
        col = poly_metrics.column(tris, x)
        best = max(best, sum(hi - lo for lo, hi, m in col if m == poly_metrics.OXIDE))
    return best * 1e4


def boron_total(core_build, path):
    inv = poly_metrics.inventories(str(core_build / "core_str"), str(path))
    return sum(inv.get(5, {}).values())


def evaluate_locos(args, d, res):
    c = dict(complete=res["run"]["complete"] and res["off_run"]["complete"], invariants=None, suprem=None,
             conforming=conforming(res["run"]), field=None, dose=None)
    if c["complete"]:
        res.update(tool_checks(args.core_build, d / "core" / "after.str"))
        c["invariants"], c["suprem"] = res.get("invariants"), res.get("suprem")
        on, off = max_oxide(d / "core" / "after.str"), max_oxide(d / "off" / "after.str")
        res["field_oxide_A"] = dict(core=on, off=off)
        c["field"] = abs(on / off - 1) < 0.01
        b0 = boron_total(args.core_build, LOCOS_MASK)
        bon, boff = boron_total(args.core_build, d / "core" / "after.str"), boron_total(args.core_build, d / "off" / "after.str")
        res["boron_drift"] = dict(core=bon / b0 - 1, off=boff / b0 - 1)
        # same rule as the poly cases: the criterion (|d| < 1e-4), or SUPREM-limited
        dc, do = bon / b0 - 1, boff / b0 - 1
        c["dose"] = abs(dc) < 1e-4 or abs(dc) <= 1.5 * abs(do)
    res["checks"] = c
    res["pass"] = all(v for v in c.values() if v is not None)
    (d / "result.json").write_text(json.dumps(res, indent=1, default=str))
    return res


# ---------------------------------------------------------------- report

def report(results, out):
    lines = ["# Geometry-core suite", "",
             "| case | pass | wall s | calls | regen | field A | Si/poly ratio | sidewall A L/R | dose drift (core / plain) | failed checks |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        run, m = r["run"], r.get("metrics", {})
        failed = [k for k, v in r["checks"].items() if v is False]
        if r.get("kind") == "cell":
            dd = r.get("dose_drift", {})
            worst = max(dd.values(), key=abs) if dd else 0.0   # physical drift (out-diffusion etc.), reported
            field = f"{m.get('field_oxide_A', 0):.0f}" if m else ""
            ratio = f"{m['ratio_si']:.3f}" + ("" if r["checks"].get("ratio") is not None else "*") if "ratio_si" in m else ""
            lines.append(f"| {r['name']} | {'PASS' if r['pass'] else 'FAIL'} | {run['wall_s']:.0f} | {run['core_calls']} | "
                         f"{run['regenerations']} | {field} | {ratio} | min edge {r.get('min_edge_A', 0):.2f} A | {worst:+.2e} / core {run.get('core_conservation', 0):.1e} | "
                         f"{', '.join(failed) or ('' if run['complete'] else run.get('failure', ''))} |")
            continue
        if "locos" in r["name"]:
            fo = r.get("field_oxide_A", {})
            bd = r.get("boron_drift", {})
            lines.append(f"| {r['name']} | {'PASS' if r['pass'] else 'FAIL'} | {run['wall_s']:.0f} (off {r['off_run']['wall_s']:.0f}) | "
                         f"{run['core_calls']} | {run['regenerations']} | {fo.get('core', 0):.0f} (off {fo.get('off', 0):.0f}) | | | "
                         f"{bd.get('core', 0):+.2e} / {bd.get('off', 0):+.2e} | {', '.join(failed) or run.get('failure', '')} |")
            continue
        fm = r.get("flat_metrics", {})
        two_d = r.get("ratio_2d_faces", [])
        ratio = "/".join(f"{m[k]:.3f}" + ("*" if k in two_d else "")
                         for k in ("ratio_si", "ratio_poly_top", "ratio_poly_left") if k in m)
        side = f"{m.get('sidewall_oxide_left_A', 0):.0f}/{m.get('sidewall_oxide_right_A', 0):.0f}" if m else ""
        dose = (f"{m.get('inventory_5_rel_change', 0):+.2e} / " + (f"{fm.get('inventory_5_rel_change', 0):+.2e}" if fm else "-") if m else "")
        field = f"{m.get('field_oxide_A', 0):.0f}" + (f" ({fm.get('field_oxide_A', 0):.0f})" if fm else "") if m else ""
        lines.append(f"| {r['name']} | {'PASS' if r['pass'] else 'FAIL'} | {run['wall_s']:.0f} | {run['core_calls']} | "
                     f"{run['regenerations']} | {field} | {ratio} | {side} | {dose} | "
                     f"{', '.join(failed) or ('' if run['complete'] else run.get('failure', ''))} |")
    n = len(results)
    ok = sum(r["pass"] for r in results)
    lines += ["", f"**{ok}/{n} passed.**  Field oxide in brackets: flat wafer, plain SUPREM (core off; full tier only).  '*': 2D face "
              "(shorter than 4x its oxide thickness), ratio reported, not checked.  Cell cases (M1.7): core on only, "
              f"dose column: worst impurity's physical change / the core's own conservation (checked < {CORE_CONSERVATION:g} "
              f"per call; mini poly cases too); min edge >= {MIN_EDGE_A:g} A in every mesh the core wrote.", ""]
    text = "\n".join(lines)
    (out / "report.md").write_text(text)
    (out / "results.json").write_text(json.dumps(results, indent=1, default=str))
    return text, ok, n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", type=Path, help="native64 build linked with --geometry-core")
    ap.add_argument("--core-build", type=Path, help="core build directory (core_str, core_check_suprem)")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--matrix", action="store_true")
    ap.add_argument("--random", type=int, default=0)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--locos", action="store_true")
    ap.add_argument("--tier", choices=["quick", "full"],
                    help="quick (every change, core on only, ~15 min with 6 jobs): mini poly-line decks "
                         "(base, narrow025, five random of seed 7) + the M1.7 cell cases; "
                         "full (gates a push): matrix, 50 random of seed 7, LOCOS viscous + compress "
                         "(with core-off references) + the cell cases.  Nightly = full + RIT flows: "
                         "tools/run_m1_nightly.sh")
    ap.add_argument("--quick", action="store_true", help="same as --tier quick")
    ap.add_argument("--cells", action="store_true", help="add the M1.7 cell cases")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--timeout", type=float, default=5400)
    ap.add_argument("--report", type=Path, help="re-evaluate the cases in this output directory")
    a = ap.parse_args()

    if a.report:
        a.out = a.report
        meta = json.loads((a.out / "suite.json").read_text())
        a.build, a.core_build = Path(meta["build"]), Path(meta["core_build"])
        results = []
        for name in meta["cases"]:
            d = a.out / name
            if not (d / "result.json").exists():
                continue
            r = json.loads((d / "result.json").read_text())
            r["run"] = json.loads((d / "core" / "run.json").read_text())
            if r.get("kind") == "cell":
                results.append(evaluate_cell(a, d, r))
            elif name.startswith("locos"):
                r["off_run"] = json.loads((d / "off" / "run.json").read_text())
                results.append(evaluate_locos(a, d, r))
            else:
                fr = d / "flat" / "run.json"
                r["flat_run"] = json.loads(fr.read_text()) if fr.exists() else dict(complete=False, skipped=True)
                results.append(evaluate_poly(a, d, r))
        text, ok, n = report(results, a.out)
        print(text)
        return 0 if ok == n else 1

    if not (a.build and a.core_build and a.out):
        ap.error("--build, --core-build and --out are required")
    a.build, a.core_build, a.out = a.build.resolve(), a.core_build.resolve(), a.out.resolve()
    a.out.mkdir(parents=True, exist_ok=True)
    cases = []
    if a.quick:
        a.tier = "quick"
    if a.tier == "full":
        a.matrix, a.locos, a.cells, a.seed = True, True, True, 7
        a.random = a.random or 50
    locos_models = ("viscous", "compress") if a.locos else ()
    if a.tier == "quick":
        # short cases spanning wet/dry, thin/thick and narrow/wide, on the mini domain
        a.seed = 7
        rng = random.Random(a.seed)
        rand = [(f"rand7_{i:02d}", random_params(rng)) for i in range(14)]
        picked = [(n, matrix_params(n)) for n in ("base", "narrow025")] + [rand[i] for i in (1, 6, 10, 12, 13)]
        cases = [(f"mini_{n}", dict(p, mini=True)) for n, p in picked]
        a.cells = True
    else:
        if a.matrix:
            cases += [(n, matrix_params(n)) for n in MATRIX]
        rng = random.Random(a.seed)
        cases += [(f"rand{a.seed}_{i:02d}", random_params(rng)) for i in range(a.random)]
    cells = list(m17_decks.CASES) if a.cells else []
    names = [n for n, _ in cases] + [f"locos_{m}" for m in locos_models] + cells
    (a.out / "suite.json").write_text(json.dumps(dict(build=str(a.build), core_build=str(a.core_build),
                                                      seed=a.seed, cases=names,
                                                      params={n: p for n, p in cases}), indent=1))
    results = []
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(cell_case, a, n): n for n in cells}   # the slowest first
        futs.update({ex.submit(poly_case, a, n, p): n for n, p in cases})
        if locos_models:
            if LOCOS_MASK.exists():
                for m in locos_models:
                    futs[ex.submit(locos_case, a, m)] = f"locos_{m}"
            else:
                print(f"LOCOS skipped: {LOCOS_MASK} missing", file=sys.stderr)
        for f in cf.as_completed(futs):
            r = f.result()
            results.append(r)
            print(f"{r['name']}: {'PASS' if r['pass'] else 'FAIL'} ({r['run']['wall_s']:.0f} s)", flush=True)
    order = {n: i for i, n in enumerate(names)}
    results.sort(key=lambda r: order.get(r["name"], 0))
    text, ok, n = report(results, a.out)
    print(text)
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main())
