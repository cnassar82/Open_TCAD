#!/usr/bin/env python3
"""SRIM (TRIM Monte Carlo) range moments for implant tables.

    srim_tables.py run  --ion B --target Si --energies 5 10 20 ... [--ions 10000] --out DIR
    srim_tables.py grid --out DIR [--ions 10000]          (the standard ion x target x energy grid)
    srim_tables.py damage-table --out DIR [--table data/sup4gs.dam]   (implant damage table from DIR's runs)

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
    "Mo": (10.22, [("Mo", 42, 95.95, 1.0)]),   # sputtered gate metal (SiOG TFT flow)
}
DISPLACEMENT = {"Mo": 33.0, "Si": 15.0, "O": 28.0, "N": 28.0, "C": 28.0, "H": 10.0}
LATTICE = {"Mo": 3.0, "Si": 2.0, "O": 3.0, "N": 3.0, "C": 3.0, "H": 3.0}
SURFACE = {"Mo": 6.82, "Si": 4.7, "O": 2.0, "N": 2.0, "C": 7.4, "H": 2.0}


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


def parse_vacancy(path: Path):
    """[(depth_A, vacancies per A per ion)] from VACANCY.txt (by ions + by recoils, Kinchin-Pease)."""
    out = []
    started = False
    for line in path.read_text(errors="replace").splitlines():
        if line.startswith("-----------  "):
            started = True
            continue
        if not started:
            continue
        parts = line.replace(",", ".").split()
        if len(parts) < 3:
            if out:
                break
            continue
        try:
            out.append((float(parts[0]), float(parts[1]) + float(parts[2])))
        except ValueError:
            break
    return out


def damage_moments(rows):
    """Vacancies per ion and the depth moments of the vacancy distribution (bin centres)."""
    if len(rows) < 2:
        return None
    dx = rows[1][0] - rows[0][0]
    w = [v * dx for _, v in rows]
    tot = sum(w)
    if tot <= 0:
        return None
    xs = [x - 0.5 * dx for x, _ in rows]   # TRIM lists the bin's far edge
    mean = sum(x * wi for x, wi in zip(xs, w)) / tot
    c2 = sum((x - mean) ** 2 * wi for x, wi in zip(xs, w)) / tot
    c3 = sum((x - mean) ** 3 * wi for x, wi in zip(xs, w)) / tot
    c4 = sum((x - mean) ** 4 * wi for x, wi in zip(xs, w)) / tot
    sd = math.sqrt(c2)
    return dict(dam_vac_per_ion=tot, dam_Rp_um=mean * 1e-4, dam_dRp_um=sd * 1e-4,
                dam_gamma=c3 / sd ** 3, dam_beta=c4 / c2 ** 2, dam_bin_A=dx)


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
    # (2026-12-09) a shallower start: TRIM's 100 depth bins then resolve low-energy damage profiles;
    # the target is doubled below when ions reach its bottom
    depth_a = max(400.0, 50.0 * e_kev * (40.0 / m) ** 0.5 + 300.0)
    for attempt in range(3):
        (APP / "TRIM.IN").write_bytes(trim_in(ion, target, e_kev, n_ions, depth_a, seed, tilt).encode("ascii"))
        (APP / "TRIMAUTO").write_text("1\r\n\r\n")
        rng = APP / "SRIM Outputs" / "RANGE_3D.txt"
        if rng.exists():
            rng.unlink()
        for vac in (APP / "VACANCY.txt", APP / "SRIM Outputs" / "VACANCY.txt"):
            if vac.exists():
                vac.unlink()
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
    rec = dict(ion=ion, target=target, energy_keV=e_kev, tilt_deg=tilt, ions_stopped=len(pts), ions=n_ions,
               Rp_um=rp * 1e-4, dRp_um=drp * 1e-4, gamma=gamma, beta=beta, lateral_um=lat * 1e-4,
               lateral_shift_um=ym * 1e-4, lateral_tilt_plane_um=ysd * 1e-4, lateral_normal_um=zsd * 1e-4,
               target_depth_A=depth_a)
    # implant damage (2026-12-09, amorphization / SPER): the Kinchin-Pease vacancy profile of the run
    vac = next((v for v in (APP / "VACANCY.txt", APP / "SRIM Outputs" / "VACANCY.txt") if v.exists()), None)
    dm = damage_moments(parse_vacancy(vac)) if vac else None
    if dm:
        rec.update(dm)
        shutil.copy2(vac, raw / f"{ion}_{target}_{e_kev:g}keV{'' if tilt == 0 else f'_t{tilt:g}'}_VACANCY.txt")
    return rec


GRID_ENERGIES = [1, 2, 5, 10, 15, 20, 30, 40, 50, 60, 80, 100, 120, 150, 200]
GRID_IONS = ["B", "BF2", "P", "As", "Sb", "In", "Ge", "C", "F", "N"]
GRID_TARGETS = ["Si", "SiO2", "Si3N4", "Resist"]


# ---- implant damage table (sup4gs.dam, implant/imp_damage.c) --------------------------------------
DAMAGE_IONS = ["B", "BF2", "P", "As", "Sb", "F", "Si", "Ge"]
DAMAGE_TARGETS = ["Si", "SiO2", "Si3N4", "Resist", "Mo"]
# Room-temperature critical amorphization doses (cm-2, medium dose rate, ~20-150 keV): the dose at which a
# continuous amorphous layer first forms at the damage peak.  Typical literature values (dynamic annealing makes
# light ions far less effective than their Kinchin-Pease vacancies; boron does not amorphize at practical doses).
# They set the survival fraction f of every ion: f x peak vacancies = amorph.thr at the critical dose.
CRITICAL_DOSE = {"Ge": 2e14, "As": 1e14, "Sb": 5e13, "P": 5e14, "Si": 1e15, "F": 1.5e15, "BF2": 8e14, "B": 2e16}
CRITICAL_REF_KEV = 50.0
AMORPH_THR = 1.15e22
DAMAGE_KEYS = ("dam_vac_per_ion", "dam_Rp_um", "dam_dRp_um", "dam_gamma", "dam_beta", "lateral_um")


def _damage_rows(d: Path, ion: str, target: str):
    f = d / f"{ion}_{target}.json"
    if not f.exists():
        return []
    return sorted((r for r in json.loads(f.read_text())
                   if r.get("tilt_deg", 0.0) == 0.0 and "dam_vac_per_ion" in r), key=lambda r: r["energy_keV"])


def _interp(rows, e):
    """Damage quantities at energy e (log-linear in energy; the end rows beyond the table, vacancies x e)."""
    lo = max((r for r in rows if r["energy_keV"] <= e), key=lambda r: r["energy_keV"], default=None)
    hi = min((r for r in rows if r["energy_keV"] >= e), key=lambda r: r["energy_keV"], default=None)
    lo, hi = lo or hi, hi or lo
    w = 0.0 if hi["energy_keV"] == lo["energy_keV"] else \
        (math.log(e) - math.log(lo["energy_keV"])) / (math.log(hi["energy_keV"]) - math.log(lo["energy_keV"]))
    out = {k: lo[k] + w * (hi[k] - lo[k]) for k in DAMAGE_KEYS}
    if e < lo["energy_keV"] or e > hi["energy_keV"]:
        out["dam_vac_per_ion"] *= e / lo["energy_keV"]
    return out


def _mixture(parts):
    """Vacancy-weighted mixture of damage distributions [(weight multiplier, quantities)]."""
    w = [m * q["dam_vac_per_ion"] for m, q in parts]
    tot = sum(w)
    mean = sum(wi * q["dam_Rp_um"] for wi, (_, q) in zip(w, parts)) / tot
    c2 = c3 = c4 = lat2 = 0.0
    for wi, (_, q) in zip(w, parts):
        s, g, b, dd = q["dam_dRp_um"], q["dam_gamma"], q["dam_beta"], q["dam_Rp_um"] - mean
        c2 += wi * (s * s + dd * dd)
        c3 += wi * (g * s ** 3 + 3 * s * s * dd + dd ** 3)
        c4 += wi * (b * s ** 4 + 4 * g * s ** 3 * dd + 6 * s * s * dd * dd + dd ** 4)
        lat2 += wi * q["lateral_um"] ** 2
    c2, c3, c4 = c2 / tot, c3 / tot, c4 / tot
    return {"dam_vac_per_ion": tot, "dam_Rp_um": mean, "dam_dRp_um": math.sqrt(c2),
            "dam_gamma": c3 / c2 ** 1.5, "dam_beta": c4 / c2 ** 2, "lateral_um": math.sqrt(lat2 / tot)}


def damage_quantities(d: Path, ion: str, target: str, e: float):
    if ion == "BF2":   # the molecule splits: boron + two fluorine, energy by mass
        b, f = _damage_rows(d, "B", target), _damage_rows(d, "F", target)
        if not b or not f:
            return None
        return _mixture([(1.0, _interp(b, e * 11.009 / 48.9)), (2.0, _interp(f, e * 18.998 / 48.9))])
    rows = _damage_rows(d, ion, target)
    return _interp(rows, e) if rows else None


def write_damage_table(d: Path, out: Path):
    lines = ["# sup4gs.dam -- implant damage for amorphization / SPER (implant/imp_damage.c), "
             "built by tools/srim_tables.py damage-table",
             "# SRIM-2013 quick (Kinchin-Pease) runs, displacement energy Si 15 eV; vacancies by ions + recoils.",
             "# BF2 = B (E x 11/48.9) + 2 F (E x 19/48.9).  Rows: ion mat E(keV) vac/ion Rp dRp gamma beta lat (um)",
             f"# eff: room-temperature survival f = amorph.thr {AMORPH_THR:g} / (critical dose x Gaussian peak "
             f"vacancies per ion in Si at {CRITICAL_REF_KEV:g} keV)",
             "# critical doses (cm-2): " + ", ".join(f"{k} {v:g}" for k, v in CRITICAL_DOSE.items())]
    for ion in DAMAGE_IONS:
        q = damage_quantities(d, ion, "Si", CRITICAL_REF_KEV)
        if q is None:
            continue
        peak = q["dam_vac_per_ion"] / (math.sqrt(2 * math.pi) * q["dam_dRp_um"] * 1e-4)
        lines.append(f"eff {ion} {min(1.0, AMORPH_THR / (CRITICAL_DOSE[ion] * peak)):.4g}")
    for ion in DAMAGE_IONS:
        for target in DAMAGE_TARGETS:
            src = "B" if ion == "BF2" else ion
            for r in _damage_rows(d, src, target):
                e = r["energy_keV"]
                q = damage_quantities(d, ion, target, e)
                if q is None:
                    continue
                lines.append(f"{ion} {target} {e:g} {q['dam_vac_per_ion']:.5g} {q['dam_Rp_um']:.5g} "
                             f"{q['dam_dRp_um']:.5g} {q['dam_gamma']:.4f} {q['dam_beta']:.4f} {q['lateral_um']:.5g}")
    out.write_text("\n".join(lines) + "\n")
    return len(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["run", "grid", "damage-table"])
    ap.add_argument("--table", type=Path, help="damage-table: the sup4gs.dam to write")
    ap.add_argument("--ion")
    ap.add_argument("--target")
    ap.add_argument("--energies", nargs="+", type=float)
    ap.add_argument("--ions", type=int, default=10000)
    ap.add_argument("--tilts", nargs="+", type=float, default=[0.0], help="beam tilt from the wafer normal, degrees")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.mode == "damage-table":
        n = write_damage_table(a.out, a.table or (Path(__file__).resolve().parents[1] / "data" / "sup4gs.dam"))
        print(f"wrote {n} lines")
        return 0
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
