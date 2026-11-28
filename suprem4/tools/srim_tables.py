#!/usr/bin/env python3
"""SRIM (TRIM Monte Carlo) range moments for implant tables.

    srim_tables.py run  --ion B --target Si --energies 5 10 20 ... [--ions 10000] --out DIR
    srim_tables.py grid --out DIR [--ions 10000]          (the standard ion x target x energy grid)

For every (ion, target, energy) TRIM runs in batch mode (ion distribution, quick
damage, no plots, 3D range file) inside the SRIM sandbox
(~/.local/share/srim2013/run_sandboxed.sh: Wine, no network).  From the final
position of every stopped ion (RANGE_3D.txt) the depth moments are computed:
projected range Rp, straggle dRp, skewness gamma, kurtosis beta, and the lateral
straggle (rms of y and z), plus the fractions backscattered / transmitted.
These are the inputs of a Pearson IV fit (primary component of a dual Pearson).
SRIM treats the target as amorphous: no channeling.

Results: DIR/<ion>_<target>.json (one record per energy) and the raw RANGE_3D
files under DIR/raw/.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

SRIM = Path.home() / ".local/share/srim2013"
APP = SRIM / "app"
RUN = SRIM / "run_sandboxed.sh"

IONS = {   # symbol: (Z, mass of the implanted species in amu; BF2 as the molecule)
    "B": (5, 11.009), "BF2": (5, 48.9), "P": (15, 30.974), "As": (33, 74.922), "Sb": (51, 120.904),
    "In": (49, 114.818), "Ge": (32, 72.63), "C": (6, 12.011), "F": (9, 18.998), "N": (7, 14.007),
    "Si": (14, 28.086),
}
TARGETS = {   # name: (density g/cm3, [(symbol, Z, mass, stoich)])
    "Si": (2.33, [("Si", 14, 28.086, 1.0)]),
    "SiO2": (2.27, [("Si", 14, 28.086, 1.0), ("O", 8, 15.999, 2.0)]),
    "Si3N4": (3.10, [("Si", 14, 28.086, 3.0), ("N", 7, 14.007, 4.0)]),
    "Poly": (2.33, [("Si", 14, 28.086, 1.0)]),
    "Resist": (1.10, [("C", 6, 12.011, 1.0), ("H", 1, 1.008, 1.0)]),   # novolac-like CH
}
DISPLACEMENT = {"Si": 15.0, "O": 28.0, "N": 28.0, "C": 28.0, "H": 10.0}
LATTICE = {"Si": 2.0, "O": 3.0, "N": 3.0, "C": 3.0, "H": 3.0}
SURFACE = {"Si": 4.7, "O": 2.0, "N": 2.0, "C": 7.4, "H": 2.0}


def bf2_energy(e_kev: float) -> float:
    """BF2 molecules split on impact; the boron carries E * m_B / m_BF2."""
    return e_kev * 11.009 / 48.9


def trim_in(ion: str, target: str, e_kev: float, n_ions: int, depth_a: float, seed: int, tilt: float = 0.0) -> str:
    z, m = IONS[ion]
    if ion == "BF2":   # simulate the boron of the molecule
        z, m, e_kev = 5, 11.009, bf2_energy(e_kev)
    rho, atoms = TARGETS[target]
    tot = sum(a[3] for a in atoms)
    lines = [
        "==> SRIM-2013.00 This file controls TRIM Calculations.",
        "Ion: Z1 ,  M1,  Energy (keV), Angle,Number,Bragg Corr,AutoSave Number.",
        f"     {z}   {m:.3f}   {e_kev:.4f}   {tilt:g}   {n_ions}   0   {n_ions + 1}",
        "Cascade Type[1=None;2=Full;3=Mono/Sputt;4-5=Ions(TRIM.dat);6-7=Recoils(TRIM.dat)], Random Number Seed, Reminders",
        f"                      1                                   {seed}       0",
        "Diskfiles (0=no,1=yes): Ranges, Backscatt, Transmit, Sputtered, Collisions(1=Ion;2=Ion+Recoils), Special EXYZ.txt file",
        "                          1       0           0       0               0                               0",
        "Target material : Number of Elements & Layers",
        f'"{ion} into {target}"       {len(atoms)}               1',
        "PlotType (0-5); Plot Depths: Xmin, Xmax(Ang.) [=0 0 for Viewing Full Target]",
        "       5                         0            0",
        "Target Elements:    Z   Mass(amu)",
    ]
    for i, (sym, za, ma, _) in enumerate(atoms, 1):
        lines.append(f"Atom {i} = {sym} =        {za}  {ma:.3f}")
    lines += ["Layer   Layer Name /               Width Density " + " ".join(f"{a[0]}({a[1]})" for a in atoms),
              "Numb.   Description                (Ang) (g/cm3) " + " ".join("Stoich" for _ in atoms),
              f' 1      "{target}"           {depth_a:.0f}  {rho:.3f} ' + " ".join(f"{a[3] / tot:.6f}" for a in atoms),
              "0  Target layer phases (0=Solid, 1=Gas)", "0 ",
              "Target Compound Corrections (Bragg)", " 1 ",
              "Individual target atom displacement energies (eV)", "  " + "  ".join(f"{DISPLACEMENT[a[0]]:g}" for a in atoms),
              "Individual target atom lattice binding energies (eV)", "  " + "  ".join(f"{LATTICE[a[0]]:g}" for a in atoms),
              "Individual target atom surface binding energies (eV)", "  " + "  ".join(f"{SURFACE[a[0]]:g}" for a in atoms),
              "Stopping Power Version (1=2008, 0=2008)", " 0", ""]
    return "\r\n".join(lines)


def parse_range3d(path: Path):
    """[(depth_A, y_A, z_A)] of the stopped ions."""
    out = []
    started = False
    for line in path.read_text(errors="replace").splitlines():
        if line.strip().startswith("-------"):
            started = True
            continue
        if not started:
            continue
        parts = line.replace(",", ".").split()
        if len(parts) >= 4:
            try:
                out.append((float(parts[1]), float(parts[2]), float(parts[3])))
            except ValueError:
                pass
    return out


def moments(xs):
    n = len(xs)
    mean = sum(xs) / n
    c2 = sum((x - mean) ** 2 for x in xs) / n
    c3 = sum((x - mean) ** 3 for x in xs) / n
    c4 = sum((x - mean) ** 4 for x in xs) / n
    sd = math.sqrt(c2)
    return mean, sd, c3 / sd ** 3, c4 / c2 ** 2


def run_one(ion, target, e_kev, n_ions, out: Path, seed=1, tilt=0.0):
    """One TRIM run; returns the record."""
    # depth: generous (TRIM stops ions that leave the layer: they would bias the moments)
    _, m = IONS[ion]
    depth_a = max(2000.0, 120.0 * e_kev * (40.0 / m) ** 0.5 + 3000.0)
    for attempt in range(3):
        (APP / "TRIM.IN").write_bytes(trim_in(ion, target, e_kev, n_ions, depth_a, seed, tilt).encode("ascii"))
        (APP / "TRIMAUTO").write_text("1\r\n\r\n")
        rng = APP / "SRIM Outputs" / "RANGE_3D.txt"
        if rng.exists():
            rng.unlink()
        r = subprocess.run([str(RUN), "wine", "TRIM.exe"], capture_output=True, text=True, timeout=3600)
        if not rng.exists():
            raise RuntimeError(f"TRIM produced no RANGE_3D.txt ({r.returncode}): {r.stderr[-400:]}")
        pts = parse_range3d(rng)
        if not pts:
            raise RuntimeError("RANGE_3D.txt had no ions")
        deepest = max(p[0] for p in pts)
        if deepest < 0.9 * depth_a:
            break
        depth_a *= 2   # ions reached the bottom: thicker target
    raw = out / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    shutil.copy2(rng, raw / f"{ion}_{target}_{e_kev:g}keV{'' if tilt == 0 else f'_t{tilt:g}'}_RANGE_3D.txt")
    rp, drp, gamma, beta = moments([p[0] for p in pts])
    lat = math.sqrt(sum(p[1] ** 2 + p[2] ** 2 for p in pts) / (2 * len(pts)))
    # tilted beams: lateral moments in the tilt plane (y: mean shift, straggle) and out of it (z)
    ym = sum(p[1] for p in pts) / len(pts)
    ysd = math.sqrt(sum((p[1] - ym) ** 2 for p in pts) / len(pts))
    zsd = math.sqrt(sum(p[2] ** 2 for p in pts) / len(pts))
    return dict(ion=ion, target=target, energy_keV=e_kev, tilt_deg=tilt, ions_stopped=len(pts), ions=n_ions,
                Rp_um=rp * 1e-4, dRp_um=drp * 1e-4, gamma=gamma, beta=beta, lateral_um=lat * 1e-4,
                lateral_shift_um=ym * 1e-4, lateral_tilt_plane_um=ysd * 1e-4, lateral_normal_um=zsd * 1e-4,
                target_depth_A=depth_a)


GRID_ENERGIES = [1, 2, 5, 10, 15, 20, 30, 40, 50, 60, 80, 100, 120, 150, 200]
GRID_IONS = ["B", "BF2", "P", "As", "Sb", "In", "Ge", "C", "F", "N"]
GRID_TARGETS = ["Si", "SiO2", "Si3N4", "Resist"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["run", "grid"])
    ap.add_argument("--ion")
    ap.add_argument("--target")
    ap.add_argument("--energies", nargs="+", type=float)
    ap.add_argument("--ions", type=int, default=10000)
    ap.add_argument("--tilts", nargs="+", type=float, default=[0.0], help="beam tilt from the wafer normal, degrees")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    jobs = ([(a.ion, a.target, a.energies)] if a.mode == "run"
            else [(i, t, GRID_ENERGIES) for i in GRID_IONS for t in GRID_TARGETS])
    for ion, target, energies in jobs:
        f = a.out / f"{ion}_{target}.json"
        recs = json.loads(f.read_text()) if f.exists() else []
        have = {(r["energy_keV"], r.get("tilt_deg", 0.0)) for r in recs}
        for t in a.tilts:
          for e in energies:
            if (e, t) in have:
                continue
            rec = run_one(ion, target, e, a.ions, a.out, tilt=t)
            recs.append(rec)
            recs.sort(key=lambda r: (r.get("tilt_deg", 0.0), r["energy_keV"]))
            f.write_text(json.dumps(recs, indent=1))
            print(f"{ion:>4} {target:<6} {e:6g} keV tilt {t:g}  Rp {rec['Rp_um']:.4f} dRp {rec['dRp_um']:.4f} "
                  f"g {rec['gamma']:+.2f} b {rec['beta']:.2f} lat {rec['lateral_um']:.4f} um "
                  f"({rec['ions_stopped']} ions)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
