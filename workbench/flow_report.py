"""Lab-report PDFs of a process flow, one per device, rebuilt as checkpoints appear.

    python3 workbench/flow_report.py RUN_DIR --spec decks/subcmos2014/report_spec.json
                                     [--watch] [--devices nmos pmos] [--interval 60]

RUN_DIR is a flow output folder (decks/*/run.py --output RUN_DIR/<device>, or one
folder holding every device), each device folder holding <device>.in, its
checkpoint .str files, suprem4.log and, when the flow has ended, results.json.

The spec (JSON) names the reference document (a PDF of the documented process)
and, per checkpoint, its title, the PDF pages, the objective and what to
measure where, with the documented nominal value where there is one:
  {"kind": "thickness", "material": "oxide", "x": 6.0, "nominal_um": 0.05,
   "layer": "first" | "last" | "total", "label": "..."}
  {"kind": "junction", "x": 4.25, "label": "..."}     (first sign change of net
                                                       doping below the silicon surface)
  {"kind": "width", "material": "poly", "y_above_um": 0.02, "nominal_um": 1.0,
   "x_range": [x0, x1], "label": "..."}              (horizontal extent of the
                                                       material at that height above silicon)
Each checkpoint becomes a lab-report section: Objective, Procedure (the deck
lines since the previous checkpoint), Reference (the cited PDF pages as images
and the nominal values), Results (materials with the mesh, a close-up of the
spec's zoom window with the mesh, log net doping, a vertical net-doping cut,
measured values) and Discussion (measured vs. nominal, deviation, assessment).
The report is rendered with deck_report.write_report and printed to
<device folder>/report.pdf with headless Chrome.  --watch rebuilds a device's
report whenever a new checkpoint appears and stops when every device has its
results.json.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import deck_report  # noqa: E402

CHROME = next((c for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c)), None)
MATERIALS = {   # spec name -> names the structure reader uses
    "oxide": {"sio2", "oxide"}, "nitride": {"sini", "si3n4", "nitride"}, "silicon": {"si", "silicon"},
    "poly": {"poly", "polysilicon"}, "aluminum": {"al", "aluminum", "aluminium"},
    "oxynitride": {"oxni", "oxynitride"}, "photoresist": {"phrs", "photoresist"},
}


def is_material(name, spec_name):
    return name.lower() in MATERIALS.get(spec_name, {spec_name.lower()})


def process_excerpts(deck_text):
    """checkpoint -> the deck lines since the previous 'structure outfile=' (comments kept)."""
    out, lines = {}, []
    for line in deck_text.splitlines():
        m = re.match(r"\s*structure\s+outfile=(\S+)\.str", line)
        if m:
            out[m[1]] = lines
            lines = []
        elif line.strip() and not line.lstrip().startswith("option"):
            lines.append(line.rstrip())
    return out


def core_summary(log_text):
    calls = [ln for ln in log_text.splitlines() if ln.startswith("[geometry-core]")]
    if not calls:
        return None

    def last(pattern, ln):
        f = re.findall(pattern, ln)
        return f[-1] if f else None
    neg = [int(x) for x in (last(r"\((\d+) below -0\.01", ln) for ln in calls) if x is not None]
    edges = [float(x) for x in (last(r"min edge ([-+0-9.eE]+) A", ln) for ln in calls) if x is not None]
    kinds = {k: sum(1 for ln in calls if re.match(rf"\[geometry-core\] {k} ", ln)) for k in ("call", "etch", "deposit")}
    return dict(oxidation=kinds["call"], etch=kinds["etch"], deposit=kinds["deposit"],
                regenerations=sum("regenerated" in ln for ln in calls),
                nonconforming=sum(1 for n in neg if n > 0),
                min_edge=min(edges) if edges else None,
                failed=sum("continuing with" in ln for ln in calls))


# ---------------------------------------------------------------- measurements

def load(path):
    from doping import load_structure
    return load_structure(path)


_GEOM = {}


def column(structure, x):
    """material intervals at x, top (smallest y) first: [(material, top, bottom)] (vectorized cut)."""
    import numpy as np
    key = id(structure)
    if key not in _GEOM:
        P = structure.points[structure.triangles]            # (nt, 3, 2)
        ok = np.isfinite(P).all(axis=(1, 2))
        mats = np.array([structure.regions[int(r)].material if int(r) in structure.regions else "?"
                         for r in structure.triangle_regions])
        _GEOM[key] = (P[ok], mats[ok], P[ok][:, :, 0].min(axis=1), P[ok][:, :, 0].max(axis=1))
    P, mats, xmin, xmax = _GEOM[key]
    sel = (xmin <= x) & (xmax >= x) & (xmax > xmin)
    if not sel.any():
        return []
    Q, M = P[sel], mats[sel]
    ys = []
    for e in range(3):   # y where each edge crosses x (NaN where it does not)
        a, b = Q[:, e], Q[:, (e + 1) % 3]
        dx = b[:, 0] - a[:, 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (x - a[:, 0]) / dx
        y = a[:, 1] + t * (b[:, 1] - a[:, 1])
        y[(dx == 0) | (t < -1e-12) | (t > 1 + 1e-12)] = np.nan
        ys.append(y)
    Y = np.stack(ys, axis=1)
    lo, hi = np.nanmin(Y, axis=1), np.nanmax(Y, axis=1)
    good = np.isfinite(lo) & (hi - lo > 1e-12)
    out = []
    for mat in np.unique(M[good]):   # merge touching intervals per material
        iv = sorted(zip(lo[good][M[good] == mat], hi[good][M[good] == mat]))
        cur = list(iv[0])
        for a, b in iv[1:]:
            if a <= cur[1] + 1e-9:
                cur[1] = max(cur[1], b)
            else:
                out.append((str(mat), cur[0], cur[1]))
                cur = [a, b]
        out.append((str(mat), cur[0], cur[1]))
    return sorted(out, key=lambda r: r[1])


def silicon_top(structure, x):
    tops = [t for m, t, b in column(structure, x) if is_material(m, "silicon")]
    return min(tops) if tops else None


DONORS, ACCEPTORS = ("Phosphorus", "Arsenic", "Antimony"), ("Boron",)


def chemical_net(structure, x, y0, y1, n):
    """(distance, donors - acceptors) along x = const from y0 to y1, from the total
    (chemical) concentrations: SUPREM's active fields are only updated by the next
    diffusion step, so right after an implant they still show the old profile."""
    import numpy as np
    from suprem_viewer import sample_line_profile
    dist, net = None, None
    for names, sign in ((DONORS, 1.0), (ACCEPTORS, -1.0)):
        for name in names:
            if name not in structure.fields:
                continue
            d, v, _, _, _ = sample_line_profile(structure, name, False, x, y0, x, y1, n)
            v = np.nan_to_num(np.asarray(v, float))
            dist = np.asarray(d, float) if dist is None else dist
            net = sign * v if net is None else net + sign * v
    if net is None:
        return None, None
    return dist, net


def measure(structure, m):
    kind = m["kind"]
    if kind == "thickness":
        parts = [(t, b) for mat, t, b in column(structure, m["x"]) if is_material(mat, m["material"])]
        if not parts:
            return None
        layer = m.get("layer", "total")
        if layer == "first":
            return parts[0][1] - parts[0][0]
        if layer == "last":
            return parts[-1][1] - parts[-1][0]
        return sum(b - t for t, b in parts)
    if kind == "junction":
        import numpy as np
        top = silicon_top(structure, m["x"])
        if top is None:
            return None
        dist, values = chemical_net(structure, m["x"], top + 1e-4, top + 6.0, 6000)
        if values is None:
            return None
        v = np.asarray(values, float)
        ok = np.isfinite(v)
        s = np.sign(v[ok])
        d = np.asarray(dist, float)[ok]
        change = np.nonzero(s[1:] * s[:-1] < 0)[0]
        if not len(change):
            return None
        i = change[0]
        layer = m.get("layer_type")   # "n" / "p": bottom of the first layer of that type from the surface
        if layer:
            want = 1.0 if layer == "n" else -1.0
            inside = np.nonzero(s == want)[0]
            if not len(inside):
                return None
            after = change[change >= inside[0]]
            if not len(after):
                return None
            i = after[0]
        return float(d[i] + (d[i + 1] - d[i]) * abs(v[ok][i]) / (abs(v[ok][i]) + abs(v[ok][i + 1])) + 1e-4)
    if kind == "width":
        import numpy as np
        x0, x1 = m.get("x_range", [None, None])
        xs = structure.points[:, 0][np.isfinite(structure.points[:, 0])]
        lo, hi = (xs.min(), xs.max()) if x0 is None else (x0, x1)
        grid = np.linspace(lo, hi, 401)
        inside = []
        for x in grid:
            top = silicon_top(structure, x)
            if top is None:
                inside.append(False)
                continue
            y = top - m["y_above_um"]
            inside.append(any(is_material(mat, m["material"]) and t <= y <= b for mat, t, b in column(structure, x)))
        inside = np.array(inside)
        if not inside.any():
            return None
        idx = np.nonzero(inside)[0]
        return float((grid[idx[-1]] - grid[idx[0]]) + (grid[1] - grid[0]))
    if kind == "doping":
        top = silicon_top(structure, m["x"])
        if top is None:
            return None
        y = top + m["depth_um"]
        _, net = chemical_net(structure, m["x"], y, y + 1e-6, 2)
        return None if net is None else float(abs(net[0]))
    if kind == "depth_to":   # depth below the silicon surface where |net doping| falls below level_cm3
        import numpy as np
        top = silicon_top(structure, m["x"])
        if top is None:
            return None
        dist, values = chemical_net(structure, m["x"], top + 1e-4, top + 6.0, 3000)
        if values is None:
            return None
        v = np.abs(np.asarray(values, float))
        below = np.nonzero(np.isfinite(v) & (v < m["level_cm3"]))[0]
        return float(np.asarray(dist)[below[0]] + 1e-4) if len(below) else None
    raise ValueError(f"unknown measurement kind {kind}")


def assess(value, nominal, agree, close):
    if value is None:
        return "not measurable at this position", None
    if nominal is None:
        return "no documented value; reported for reference", None
    dev = value / nominal - 1
    if abs(dev) <= agree:
        word = "agrees with"
    elif abs(dev) <= close:
        word = "is close to"
    else:
        word = "deviates from"
    return f"{word} the documented value", dev


# ---------------------------------------------------------------- report

def pdf_pages(spec, pages, assets):
    """the cited pages as PNG files in assets (cached); paths relative to the device folder."""
    pdf = ROOT / spec["pdf"]
    out = []
    for p in pages:
        png = assets / f"ref-p{p:03d}.png"
        if not png.exists() and pdf.exists() and shutil.which("pdftoppm"):
            subprocess.run(["pdftoppm", "-f", str(p), "-l", str(p), "-r", "70", "-png", "-singlefile",
                            str(pdf), str(png.with_suffix(""))], capture_output=True)
        if png.exists():
            out.append((p, png))
    return out


def nominal(m, device):
    """documented value of a measurement for this device (um or cm^-3), or None."""
    for k in ("nominal_um", "nominal_cm3"):
        if k in m:
            return m[k]
    for k in ("nominal_by_device_um", "nominal_by_device_cm3"):
        if k in m:
            return m[k].get(device)
    return None


def fmt(m, v):
    if v is None:
        return ""
    if m["kind"] == "doping":
        return f"{v:.2e} cm^-3"
    return f"{v * 1e4:.0f} A" if v < 0.1 else f"{v:.3f} um"


def settled(path, quiet_s=30.0):
    """the checkpoint exists and has not been written to for quiet_s (SUPREM writes it in pieces)"""
    try:
        return time.time() - path.stat().st_mtime >= quiet_s
    except OSError:
        return False


def report_deck(device, ddir, spec):
    checkpoints = list(spec["steps"])
    deck_file = ddir / f"{device}.in"
    excerpts = process_excerpts(deck_file.read_text(errors="replace")) if deck_file.exists() else {}
    done = [c for c in checkpoints if settled(ddir / f"{c}.str")]
    log = (ddir / "suprem4.log").read_text(errors="replace") if (ddir / "suprem4.log").exists() else ""
    results = None
    for rj in (ddir / "results.json", ddir.parent / "results.json"):
        if rj.exists():
            try:
                results = next((r for r in json.loads(rj.read_text()) if r.get("device") == device), None)
            except (ValueError, OSError):
                pass
    assets = ddir / "report_assets"
    assets.mkdir(exist_ok=True)
    agree, close = spec.get("tolerance_agree", 0.1), spec.get("tolerance_close", 0.25)
    z = spec.get("zoom")
    md = [f"# {spec['title']}: {device.upper()}", "",
          f"**Status:** {len(done)} of {len(checkpoints)} checkpoints simulated"
          + (" (flow complete)." if len(done) == len(checkpoints) else " (flow in progress)."), "",
          f"**Reference:** `{spec['pdf']}`. {spec.get('pdf_note', '')}", "",
          f"**Layout:** {spec.get('layout', '')}", "",
          f"**Assessment rule:** within {agree:.0%} of the documented value: agrees; within {close:.0%}: close; "
          "otherwise: deviates.", ""]
    cs = core_summary(log)
    if cs:
        edge = "" if cs["min_edge"] is None else f"{cs['min_edge']:.2f} A"
        md += ["## Mesh: geometry core over the run", "",
               "| oxidation calls | etch calls | deposit calls | regenerations | non-conforming calls | shortest core edge | failed calls |",
               "|---|---|---|---|---|---|---|",
               f"| {cs['oxidation']} | {cs['etch']} | {cs['deposit']} | {cs['regenerations']} | {cs['nonconforming']} | {edge} | {cs['failed']} |", ""]
    summary_rows = []
    sections = []
    for c in done:
        st = spec["steps"][c]
        sec = ["@slide", f"## {checkpoints.index(c) + 1}. {st['title']} (`{c}.str`)", "",
               "### Objective", "", st["objective"], "",
               "### Procedure", "", "Deck lines executed since the previous checkpoint:", "",
               "```text", *(excerpts.get(c, []) or ["(none)"]), "```", ""]
        refs = pdf_pages(spec, st.get("pages", []), assets)
        sec += ["### Reference", "", f"RIT slides, pages {', '.join(map(str, st.get('pages', [])))}.", ""]
        for p, png in refs:
            sec += [f"@image {png.relative_to(ddir)} title=\"RIT page {p}\""]
        sec += ["", "### Results", ""]
        ov = spec.get("overview")
        sec += [f"@structure {c}.str" + (f" window={ov[0]},{ov[1]},{ov[2]},{ov[3]}" if ov else "")
                + f" title=\"{st['title']}: materials (full width, near-surface depth)\""]
        if z:
            sec += [f"@structure {c}.str mesh=1 window={z[0]},{z[1]},{z[2]},{z[3]} "
                    f"title=\"{st['title']}: gate region with the mesh\""]
        dz = st.get("detail", spec.get("detail"))
        if dz:
            sec += [f"@structure {c}.str mesh=1 window={dz[0]},{dz[1]},{dz[2]},{dz[3]} "
                    f"title=\"{st['title']}: mesh detail at {'the field-oxide edge' if 'detail' in st else 'the gate edge'}\""]
        rows = []
        try:
            s = load(ddir / f"{c}.str")
            if "NetDoping" in s.fields:
                sec += [f"@structure {c}.str field=NetDoping scale=log title=\"{st['title']}: net active doping (updated by the next anneal)\""]
                xs = [m["x"] for m in st.get("measure", []) if "x" in m] or [6.0]
                x = xs[0]
                top = silicon_top(s, x)
                if top is not None:
                    sec += [f"@profile {c}.str {x:.3f} {top - 0.8:.3f} {x:.3f} {top + 2.5:.3f} field=NetDoping scale=log "
                            f"title=\"{st['title']}: net active doping along x = {x:g} um\""]
            for m in st.get("measure", []):
                if "devices" in m and device not in m["devices"]:
                    continue
                if "layer_type_by_device" in m:
                    m = dict(m, layer_type=m["layer_type_by_device"].get(device))
                v = measure(s, m)
                text, dev = assess(v, nominal(m, device), agree, close)
                rows.append((m, v, text, dev))
        except Exception as error:   # a checkpoint being written right now: no numbers this round
            sec += ["", f"(measurements unavailable: {error})"]
        sec += [""]
        if rows:
            sec += ["| quantity | position | simulated | RIT | deviation | assessment |", "|---|---|---|---|---|---|"]
            for m, v, text, dev in rows:
                pos = (f"x = {m['x']:g} um" + (f", {m['depth_um']:g} um deep" if "depth_um" in m else "")) if "x" in m else \
                      (f"{m['y_above_um']:g} um above Si" if "y_above_um" in m else "")
                sim, nom = fmt(m, v), fmt(m, nominal(m, device))
                sec += [f"| {m['label']} | {pos} | {sim} | {nom} | {'' if dev is None else f'{dev:+.1%}'} | {text} |"]
                summary_rows.append((c, m, v, dev, text))
            sec += [""]
        sec += ["### Discussion", ""]
        lines = []
        for m, v, text, dev in rows:
            if v is None:
                lines.append(f"- The {m['label']} could not be measured at this position.")
            elif dev is None:
                lines.append(f"- The {m['label']} is {fmt(m, v)}; the slides give no value to compare.")
            else:
                lines.append(f"- The {m['label']} is {fmt(m, v)} against {fmt(m, nominal(m, device))} on the slides "
                             f"({dev:+.1%}): it {text}.")
        if not lines:
            lines.append("- No quantitative target at this step; the structure is shown for inspection.")
        ck = (results or {}).get("checkpoints", {}).get(c)
        if ck is not None:
            ok = not (ck.get("errors") or [])
            lines.append(f"- The run's own audit of this checkpoint (partition, inventories, device checks) "
                         f"{'passed' if ok else 'reported problems'}.")
        sec += lines + [""]
        sections += sec
    if summary_rows:
        md += ["## Summary: simulated vs. RIT", "",
               "| step | quantity | simulated | RIT | deviation |", "|---|---|---|---|---|"]
        for c, m, v, dev, text in summary_rows:
            if nominal(m, device) is None:
                continue
            md += [f"| {spec['steps'][c]['title']} | {m['label']} | {fmt(m, v)} | "
                   f"{fmt(m, nominal(m, device))} | {'' if dev is None else f'{dev:+.1%}'} |"]
        md += [""]
    if results is not None:
        md += [f"**Run result:** passed {results.get('passed')}, {results.get('elapsed_seconds', 0) / 3600:.2f} h.", ""]
    md += sections
    note = deck_report.NOTE
    return "\n".join(f"{note} {n}" if n.startswith("@") else deck_report.markdown_lines(n) for n in md), len(done)


def build(device, ddir, spec):
    deck, n = report_deck(device, ddir, spec)
    html = ddir / "report.html"
    warnings = deck_report.write_report(html, deck, case_dir=ddir, deck_dir=ddir,
                                        title=f"{device.upper()} process flow report", metadata=(spec["title"],))
    pdf = ddir / "report.pdf"
    if CHROME:
        tmp = ddir / ".report.pdf.tmp"
        r = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            f"--print-to-pdf={tmp}", html.as_uri()], capture_output=True, text=True, timeout=900)
        if r.returncode == 0 and tmp.exists():
            tmp.replace(pdf)
        else:
            warnings.append(f"PDF failed: {r.stderr.strip()[-300:]}")
    else:
        warnings.append("no Chrome / Chromium found: HTML only")
    return n, warnings


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--spec", type=Path, required=True)
    ap.add_argument("--devices", nargs="+")
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--interval", type=float, default=60)
    a = ap.parse_args()
    run = a.run_dir.resolve()
    spec = json.loads(a.spec.read_text())
    last = list(spec["steps"])[-1]

    def device_dirs():
        found = {}
        for p in [run, *run.glob("*"), *run.glob("*/*")]:
            if p.is_dir():
                for dev in (a.devices or ["nmos", "pmos"]):
                    if (p / f"{dev}.in").exists() and p.name == dev:
                        found[dev] = p
        return found

    seen = {}
    while True:
        spec = json.loads(a.spec.read_text())   # re-read: spec corrections apply on the next cycle
        stamp = a.spec.stat().st_mtime
        dirs = device_dirs()
        finished = bool(dirs) and len(dirs) == len(a.devices or dirs)
        for dev, d in dirs.items():
            state = (tuple(c for c in spec["steps"] if settled(d / f"{c}.str")),
                     (d / "results.json").exists() or (d.parent / "results.json").exists(), stamp)
            if seen.get(dev) != state:
                n, warnings = build(dev, d, spec)
                seen[dev] = state
                print(f"{dev}: report with {n} checkpoints -> {d / 'report.pdf'}"
                      + (f" ({len(warnings)} warnings, first: {warnings[0]})" if warnings else ""), flush=True)
            if not (state[1] or last in state[0] and not a.watch):
                finished = False
        if not a.watch or finished:
            return 0
        time.sleep(a.interval)


if __name__ == "__main__":
    sys.exit(main())
