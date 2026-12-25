"""3D ion implantation with SUPREM-IV's calibrated moments.

Ported from suprem4/src/implant (same tables, same rules):
  sup4gs.imp  single Pearson-IV moments (fgtmom: linear in energy; photoresist and
              oxynitride use nitride moments)
  sup4gs.dual dual Pearson in crystalline silicon (imp_dual.c: log dose, log energy,
              tilt; nearest folded rotation) and the screen-layer dechanneling split
  sup4gs.tilt tilt factors (imp_tilt.c), else the independent-spread projection
  multilayer  dose-matching equivalent-depth chain (pearson.c / imp_zeqv.c)
  photoresist keeps no dopant
  below the table (sup4gs.imp starts at 10 keV for boron) the lowest row is scaled by the
  TRIM energy dependence of sup4gs.tilt's normal-incidence rows (low_energy_moments)

3D placement: with the beam direction b = (sin t cos r, cos t, sin t sin r), the shear
x' = x - y tan t cos r, z' = z - y tan t sin r makes every ray vertical. Each sheared
column gets the exact 1D chain through the materials its real (slanted) ray crosses, so
resist and gate walls shadow. The lateral straggle is a separable Gaussian blur in the
sheared plane (reflecting window edges), and unshearing puts the dopant into the cells.
"""
from __future__ import annotations

import math
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.special import erf

from .columns import ColumnMesh
from .stack import GAS as GAP, like

ROOT = Path(__file__).resolve().parents[1]
PRS_DX = 5.0e-4  # um, as SUPREM

MAT_CODE = {"oxide": 1, "nitride": 2, "silicon": 3, "poly": 4, "oxynitride": 2,
            "photoresist": 2, "hfo2": 2, "tungsten": 6, "aluminum": 6, "gaas": 8, "molybdenum": 11}
ION_CODE = {"arsenic": 2, "phosphorus": 3, "antimony": 4, "boron": 5, "bf2": 6}
ION_NAME = {"arsenic": "As", "phosphorus": "P", "antimony": "Sb", "boron": "B", "bf2": "BF2"}
SPECIES = {"bf2": "boron"}  # BF2 implants boron
GAS = -1                    # run marker: a gas gap a tilted ray crosses


def data_file(name: str, env: tuple = ()) -> Path:
    for var in env:
        if os.environ.get(var):
            return Path(os.environ[var])
    for base in (ROOT / "suprem4" / "data", ROOT.parent / "suprem4" / "data"):
        if (base / name).is_file():
            return base / name
    raise FileNotFoundError(name)


# ------------------------------------------------------------------ tables
@lru_cache(maxsize=None)
def _imp_table():
    rows = {}
    for line in data_file("sup4gs.imp", ("IMPFILE",)).read_text().splitlines():
        if line.startswith("#"):
            continue
        w = line.split()
        if len(w) < 7:
            continue
        try:
            vals = [float(v) for v in w[:8]]
        except ValueError:
            continue
        mat, ion = int(vals[0]), int(vals[1])
        lat = vals[7] if len(vals) > 7 else vals[4]
        rows.setdefault((mat, ion), []).append((vals[2], vals[3], vals[4], vals[5], vals[6], lat))
    return {k: np.array(v) for k, v in rows.items()}


def fgtmom(ion: int, mat: int, energy: float):
    """(rp, sig, gam, kurt, lat) at energy, linear between tabulated energies."""
    tab = _imp_table().get((mat, ion))
    if tab is None:
        raise ValueError(f"no implant moments for ion {ion} in material {mat}")
    # the C reader stops at the first block; duplicates later in the file are ignored
    e = tab[:, 0]
    first_block = np.concatenate([[True], np.diff(e) > 0]).cumprod().astype(bool)
    tab = tab[first_block]
    e = tab[:, 0]
    if energy < e[0]:
        low = low_energy_moments(ion, mat, energy, float(e[0]), tab[0, 1:])
        if low is not None:
            return low
    if energy < e[0] or energy > e[-1]:
        raise ValueError(f"energy {energy} keV outside the table ({e[0]}-{e[-1]} keV)")
    k = int(np.searchsorted(e, energy))
    if e[k] == energy:
        return tuple(tab[k, 1:])
    w = (energy - e[k - 1]) / (e[k] - e[k - 1])
    return tuple((1 - w) * tab[k - 1, 1:] + w * tab[k, 1:])


def low_energy_moments(ion: int, mat: int, energy: float, e_ref: float, ref):
    """(rp, sig, gam, kurt, lat) below the lowest tabulated energy e_ref, whose moments are `ref`:
    the lengths times TRIM(energy) / TRIM(e_ref), gamma and beta plus their TRIM change, from the
    tilt-0 TRIM rows of sup4gs.tilt (log-log in energy). Continuous at e_ref. Silicon and poly use
    the Si rows, every other material the SiO2 rows. None where TRIM has no data that low."""
    name = {code: ION_NAME[k] for k, code in ION_CODE.items()}.get(ion)
    tm = "Si" if mat in (MAT_CODE["silicon"], MAT_CODE["poly"]) else "SiO2"
    rows = np.array(sorted(r[2:] for r in _tilt_table() if r[0] == name and r[1] == tm and r[3] == 0))
    if not len(rows) or energy < rows[0, 0] or e_ref > rows[-1, 0]:
        return None

    def at(en):
        x, xs = math.log(en), np.log(rows[:, 0])
        lengths = [math.exp(np.interp(x, xs, np.log(rows[:, c]))) for c in (2, 3, 6)]
        return lengths, [float(np.interp(x, xs, rows[:, c])) for c in (4, 5)]
    (l1, s1), (l0, s0) = at(energy), at(e_ref)
    rp, sig, gam, kurt, lat = (float(v) for v in ref)
    return (rp * l1[0] / l0[0], sig * l1[1] / l0[1], gam + s1[0] - s0[0], kurt + s1[1] - s0[1],
            lat * l1[2] / l0[2])


def _fold_rot(r):
    r = math.fmod(abs(r), 90.0)
    return 90.0 - r if r > 45.0 else r


@lru_cache(maxsize=None)
def _dual_table():
    recs = []
    for line in data_file("sup4gs.dual", ("DUALFILE", "SUP4DUALDATA")).read_text().splitlines():
        w = line.split("#", 1)[0].split()
        if len(w) != 17 or w[1] != "Si":
            continue
        v = [float(x) for x in w[2:]]
        if not (v[3] > 0 and v[4] > 0 and 0 < v[12] <= 1):
            continue
        recs.append((w[0], v[0], _fold_rot(v[1]), v[2], v[3], tuple(v[4:])))
    return recs


def dual_lookup(ion: str, energy, dose, tilt, rot):
    """((rp, sig, gam, kurt, lat) x 2, ratio) as imp_dual.c."""
    R = [r for r in _dual_table() if r[0] == ion]
    if not R:
        raise ValueError(f"dualpearson: no table data for {ion}")
    tilt, rot = abs(tilt), _fold_rot(rot)
    use_rot = min(R, key=lambda r: abs(r[2] - rot))[2]
    R = [r for r in R if r[2] == use_rot]
    tilts = sorted({r[1] for r in R})
    lo = max([t for t in tilts if t <= tilt], default=None)
    hi = min([t for t in tilts if t >= tilt], default=None)
    lo = hi if lo is None else lo
    hi = lo if hi is None else hi

    def at_tilt(t):
        rs = [r for r in R if r[1] == t]
        es = sorted({r[3] for r in rs})
        elo = max([x for x in es if x <= energy], default=None)
        ehi = min([x for x in es if x >= energy], default=None)
        if elo is None or ehi is None:
            raise ValueError(f"dualpearson: {energy} keV outside the table for {ion}")
        vals = []
        for es_ in (elo, ehi):
            rr = sorted((r for r in rs if r[3] == es_), key=lambda r: r[4])
            ds = [r[4] for r in rr]
            ilo = max([i for i, d in enumerate(ds) if d <= dose], default=None)
            ihi = min([i for i, d in enumerate(ds) if d >= dose], default=None)
            ilo = ihi if ilo is None else ilo
            ihi = ilo if ihi is None else ihi
            w = 0.0 if ilo == ihi else (math.log(dose) - math.log(ds[ilo])) / (math.log(ds[ihi]) - math.log(ds[ilo]))
            vals.append((1 - w) * np.array(rr[ilo][5]) + w * np.array(rr[ihi][5]))
        w = 0.0 if elo == ehi else (math.log(energy) - math.log(elo)) / (math.log(ehi) - math.log(elo))
        return (1 - w) * vals[0] + w * vals[1]

    vlo, vhi = at_tilt(lo), at_tilt(hi)
    w = 0.0 if hi == lo else (tilt - lo) / (hi - lo)
    v = (1 - w) * vlo + w * vhi
    comps = [(v[4 * k], v[4 * k + 1], v[4 * k + 2], v[4 * k + 3], v[9 + k]) for k in range(2)]
    return comps, float(v[8])


@lru_cache(maxsize=None)
def _tilt_table():
    rows = []
    for line in data_file("sup4gs.tilt", ("TILTFILE", "SUP4TILTDATA")).read_text().splitlines():
        w = line.split("#", 1)[0].split()
        if len(w) != 10 or w[1] not in ("Si", "SiO2"):
            continue
        rows.append((w[0], w[1], *[float(x) for x in w[2:]]))
    return rows


def tilt_factors(ion: str, mat: str, energy, tilt):
    """dict(rp, sig, dgam, dbeta, lat_tp, lat_n, tilt_used) or None (imp_tilt.c)."""
    tm = {"silicon": "Si", "poly": "Si", "oxide": "SiO2"}.get(mat)
    if tm is None:
        return None
    R = [r for r in _tilt_table() if r[0] == ion and r[1] == tm]
    es = sorted({r[2] for r in R if r[3] != 0})
    if not es:
        return None
    elo = max([e for e in es if e <= energy], default=es[0])
    ehi = min([e for e in es if e >= energy], default=es[-1])
    t = abs(tilt)

    def at_energy(e):
        rs = [r for r in R if r[2] == e]
        z = next((r for r in rs if r[3] == 0), None)
        if z is None:
            return None, 0
        tmax = max(r[3] for r in rs)
        lo = max([r for r in rs if r[3] <= t], key=lambda r: r[3], default=None)
        hi = min([r for r in rs if r[3] >= t], key=lambda r: r[3], default=None)
        hi = lo if hi is None else hi
        lo = hi if lo is None else lo
        w = min((t - lo[3]) / (hi[3] - lo[3]), 1.0) if hi[3] > lo[3] else 0.0
        l0 = 0.5 * (z[8] + z[9])

        def f(r):
            return np.array([r[4] / z[4], r[5] / z[5], r[6] - z[6], r[7] - z[7], r[8] / l0, r[9] / l0])
        return f(lo) + w * (f(hi) - f(lo)), tmax

    a, ta = at_energy(elo)
    b, tb = at_energy(ehi)
    if a is None or b is None:
        return None
    w = math.log(energy / elo) / math.log(ehi / elo) if ehi > elo else 0.0
    v = a + w * (b - a)
    tmax = min(ta, tb)
    return dict(rp=v[0], sig=v[1], dgam=v[2], dbeta=v[3], lat_tp=v[4], lat_n=v[5],
                tilt_used=min(t, tmax))


def _proj(a, sig, lat):
    return math.sqrt(math.cos(a) ** 2 * sig ** 2 + math.sin(a) ** 2 * lat ** 2)


def moments(ion: str, material: str, energy, tilt, *, dual_comp=None):
    """Vertical (depth normal to the wafer) moments and lateral spreads at tilt.

    Returns (rp, sig, gam, kurt, lat_tp, lat_n). dual_comp=(rp, sig, gam, kurt, lat)
    gives a dual-table silicon component (moments along the beam)."""
    t = math.radians(abs(tilt))
    if dual_comp is not None:
        rp, sig, gam, kurt, lat = dual_comp
        return rp * math.cos(t), sig * math.cos(t), gam, kurt, lat, lat
    code = MAT_CODE.get(material)
    if code is None:
        raise ValueError(f"no implant moments for {material}")
    rp, sig, gam, kurt, lat = fgtmom(ION_CODE[ion], code, energy)
    if t == 0:
        return rp, sig, gam, kurt, lat, lat
    tf = tilt_factors(ION_NAME[ion], material, energy, tilt)
    if tf is not None:
        rv, sv = rp * tf["rp"], sig * tf["sig"]
        gam, kurt = gam + tf["dgam"], kurt + tf["dbeta"]
        stp, sn = lat * tf["lat_tp"], lat * tf["lat_n"]
        if tf["tilt_used"] < abs(tilt):
            u = math.radians(tf["tilt_used"])
            rv *= math.cos(t) / math.cos(u)
            sv *= _proj(t, sig, lat) / _proj(u, sig, lat)
            stp *= _proj(math.pi / 2 - t, sig, lat) / _proj(math.pi / 2 - u, sig, lat)
        return rv, sv, gam, kurt, stp, sn
    return (rp * math.cos(t), _proj(t, sig, lat), gam, kurt,
            _proj(math.pi / 2 - t, sig, lat), lat)


# ---------------------------------------------------------------- Pearson IV
class Pearson:
    """Normalised depth profile f(x) (1/um) of one set of moments, as SUPREM's
    gtprs/prson/qpprs: truncated at the surface, area integrated on PRS_DX trapezoids."""

    def __init__(self, rp, sig, gam, kurt):
        self.rp = rp
        g2 = gam * gam
        ca = 10.0 * kurt - 12.0 * g2 - 18.0
        if abs(ca) < 1e-9:
            # on the Pearson type boundary the coefficients divide by zero: step off it
            kurt += 1e-6
            ca = 10.0 * kurt - 12.0 * g2 - 18.0
        self.a0 = -gam * sig * (kurt + 3.0) / ca
        self.b0 = -sig * sig * (4.0 * kurt - 3.0 * g2) / ca
        self.b2 = -(2.0 * kurt - 3.0 * g2 - 6.0) / ca
        self.peak = self._log(np.array([self.a0]))[0]
        xmax = min(rp + 1e3 * sig, 200.0)
        x = np.arange(0.0, xmax + PRS_DX, PRS_DX)
        v = self.vert(x)
        dec = np.zeros(len(v), bool)
        dec[1:] = v[1:] < v[:-1]
        deking = np.cumsum(dec) > 0                    # a decrease happened at or before k
        prev = np.concatenate([[False], deking[:-1]])
        stop = prev & ((v > np.concatenate([[v[0]], v[:-1]])) | (v == 0.0))
        stop[0] = False
        k = int(np.argmax(stop)) if stop.any() else len(x) - 1
        self.maxz = float(x[k])
        self.x = np.append(x[:k], self.maxz)
        self.v = self.vert(self.x)
        self.q = np.concatenate([[0.0], np.cumsum(0.5 * (self.v[1:] + self.v[:-1]) * np.diff(self.x))])
        self.area = self.q[-1]

    def _log(self, x):
        a0, b0, b2 = self.a0, self.b0, self.b2
        b1 = a0
        x = np.asarray(x, float)
        with np.errstate(all="ignore"):
            if abs(b2) < 1e-12:
                if abs(b1) < 1e-15:
                    return -(x - a0) ** 2 / (2.0 * abs(b0)) if b0 < 0 else (x - a0) ** 2 / (2.0 * b0)
                d = b0 + b1 * x
                out = x / b1 - (a0 + b0 / b1) / b1 * np.log(np.abs(d))
                return np.where((d == 0) | (d / b1 < 0), -np.inf, out)
            disc = b1 * b1 - 4.0 * b0 * b2
            f1 = np.log(np.abs(b0 + b1 * x + b2 * x * x)) / (2.0 * b2)
            f2 = b1 / b2 + 2.0 * a0
            f3 = 2.0 * b2 * x + b1
            if disc < 0.0:
                f4 = math.sqrt(-disc)
                return f1 - f2 * np.arctan2(f3, f4) / f4
            f4 = math.sqrt(disc)
            y1, y2 = -0.5 * (a0 - f4) / b2, -0.5 * (a0 + f4) / b2
            ymn, ymx = min(y1, y2), max(y1, y2)
            bad = np.zeros(x.shape, bool)
            if a0 < ymn:
                bad |= x > ymn
            if ymn < a0 < ymx:
                bad |= (x < ymn) | (x > ymx)
            if a0 > ymx:
                bad |= x < ymx
            out = f1 + f2 / f3 if disc == 0.0 else f1 - 0.5 * f2 * np.log(np.abs((f3 - f4) / (f3 + f4))) / f4
            return np.where(bad, -np.inf, out)

    def vert(self, depth):
        """Profile relative to its peak at depth (um) below the layer offset."""
        d = np.asarray(depth, float)
        with np.errstate(all="ignore"):
            out = np.exp(self._log(d - self.rp) - self.peak)
        return np.where((d >= 0) & (d < getattr(self, "maxz", np.inf)) & np.isfinite(out), out, 0.0)

    def cum(self, depth):
        """Integral of vert from 0 to depth (as imp_cum_at: trapezoid of the interpolant)."""
        d = np.clip(np.asarray(depth, float), 0.0, self.maxz)
        k = np.clip((d / PRS_DX).astype(int), 0, len(self.x) - 2)
        xk, xk1 = self.x[k], self.x[k + 1]
        vl = self.v[k] + (self.v[k + 1] - self.v[k]) * (d - xk) / (xk1 - xk)
        return self.q[k] + 0.5 * (self.v[k] + vl) * (d - xk)

    def zeqv(self, frac):
        """Depth holding the fraction frac of the profile (inverse of cum)."""
        if frac <= 0:
            return 0.0
        if frac >= 1:
            return self.maxz
        target = frac * self.area
        lo = int(np.searchsorted(self.q, target, side="right") - 1)
        lo = min(max(lo, 0), len(self.x) - 2)
        hi = lo + 1
        xk, width = self.x[lo], self.x[hi] - self.x[lo]
        rem = (target - self.q[lo]) / width
        slope = self.v[hi] - self.v[lo]
        disc = max(0.0, self.v[lo] ** 2 + 2 * slope * rem)
        den = self.v[lo] + math.sqrt(disc)
        f = min(1.0, max(0.0, 2 * rem / den if den > 0 else 0.0))
        return xk + width * f


# ------------------------------------------------------ screen dechanneling
def _meyer(tau):
    t_tab = [0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0]
    v_tab = [0.015, 0.038, 0.095, 0.26, 0.52, 1.00, 2.18, 3.85, 6.70, 13.5]
    if tau <= 0:
        return 0.0
    if tau <= t_tab[0]:
        return v_tab[0] * (tau / t_tab[0]) ** 1.3
    for k in range(9):
        if tau <= t_tab[k + 1]:
            return v_tab[k] * (tau / t_tab[k]) ** (math.log(v_tab[k + 1] / v_tab[k]) / math.log(t_tab[k + 1] / t_tab[k]))
    return v_tab[9] * (tau / t_tab[9]) ** 0.68


def dechannel_survival(ion, energy, tilt, segments):
    """Fraction keeping the crystalline (dual) response after the amorphous layers above
    the silicon along the beam (pearson.c screen_dechannel_surv). segments: [(material,
    thickness along the beam, um)] from the surface."""
    z1, e = {"boron": (5.0, 1.0), "bf2": (5.0, 11.0 / 49.0), "phosphorus": (15.0, 1.0),
             "arsenic": (33.0, 1.0), "antimony": (51.0, 1.0)}.get(ion, (None, None))
    if z1 is None or energy <= 0:
        return 1.0
    e_ev = energy * 1e3 * e
    tau = z_num = a_num = t_tot = 0.0
    saw_si = False
    for mat, thick in segments:
        if mat == "silicon":
            saw_si = True
            break
        t_a = thick * 1e4
        if t_a <= 0:
            continue
        zt, nt = {"oxide": (10.39, 0.066), "nitride": (10.61, 0.098), "oxynitride": (10.61, 0.098),
                  "poly": (14.0, 0.05), "photoresist": (6.0, 0.08)}.get(mat, (10.39, 0.066))
        atf = 0.4685 / math.sqrt(z1 ** (2 / 3) + zt ** (2 / 3))
        dtau = math.pi * atf * atf * nt * t_a
        tau += dtau
        z_num += dtau * zt
        a_num += dtau * atf
        t_tot += t_a
    if not saw_si or tau <= 1e-12 or t_tot <= 0:
        return 1.0
    z_eff, a_eff = z_num / tau, a_num / tau
    d_si = 5.431
    a_si = 0.4685 / math.sqrt(z1 ** (2 / 3) + 14.0 ** (2 / 3))
    psi1 = math.sqrt(2.0 * z1 * 14.0 * 14.3996 / (e_ev * d_si))
    psi_ax = math.sqrt((math.sqrt(3.0) * a_si / (d_si * math.sqrt(2.0))) * psi1)
    psi_pl = 0.35 * psi_ax
    tr = math.radians(abs(tilt))
    psi_crit = psi_pl + (psi_ax - psi_pl) * math.exp(-(tr * tr) / (psi_ax * psi_ax))
    psi_ms = (z1 * z_eff * 14.3996 / (e_ev * a_eff)) * _meyer(tau)
    s = psi_ms / math.sqrt(2.0 * math.log(2.0))
    if s <= 1e-12:
        return 1.0
    return 1.0 - math.exp(-0.5 * psi_crit * psi_crit / (s * s))


# --------------------------------------------------------------- 3D implant
def _level_band(a):
    """[lo, hi) of the last axis holding any nonzero of a (lo >= hi: all zero)."""
    nzl = np.flatnonzero(a.reshape(-1, a.shape[-1]).any(0))
    return (int(nzl[0]), int(nzl[-1]) + 1) if nzl.size else (0, 0)


def _blur_matrix(edges, sigma):
    """K[i, j]: fraction of source column j's dose landing in column i (reflecting ends)."""
    c = 0.5 * (edges[:-1] + edges[1:])
    W0, W1 = edges[0], edges[-1]
    if sigma <= 0:
        return np.eye(len(c))
    K = np.zeros((len(c), len(c)))
    s = math.sqrt(2.0) * sigma
    L = W1 - W0
    nimg = int(math.ceil(6 * sigma / L)) + 1
    for n in range(-nimg, nimg + 1):       # reflecting ends: images +-c + 2nL
        for src in (c + 2 * n * L, 2 * W0 - c + 2 * n * L):
            cdf = 0.5 * (1 + erf((edges[:, None] - src[None, :]) / s))
            K += cdf[1:] - cdf[:-1]
    return K


def implant(mesh: ColumnMesh, ion: str, dose: float, energy: float, *, tilt=0.0,
            rotation=0.0, model="pearson", mult_rot=1, log=print, dy=None, dechannel=True):
    """Add an implant to mesh.fields[species] (cm^-3). Returns the retained dose. dechannel=False:
    the layers above the silicon take no ions out of the channels (dualpearson)."""
    ion = ion.lower()
    species = SPECIES.get(ion, ion)
    field = mesh.add_field(species)
    rots = [rotation + k * 360.0 / mult_rot for k in range(max(1, int(mult_rot)))]
    retained = 0.0
    for rot in rots:
        retained += _implant_once(mesh, ion, field, dose / len(rots), energy, tilt, rot, model, log, dy,
                                  total_dose=dose, dechannel=dechannel)
    return retained


def _implant_once(mesh, ion, field, dose, energy, tilt, rot, model, log, dy, total_dose=None, dechannel=True):
    stack = mesh.stack
    nx, nz = stack.shape
    materials = sorted({like(l.material) for l in stack.layers if l.material != GAP})
    if not abs(tilt) < 90.0:
        raise ValueError(f"implant tilt {tilt} deg: |tilt| must be below 90")
    # signed tilt: angle=-t is the beam mirrored through the normal (rotation + 180); the
    # moments and the dechanneling only see |tilt|
    t, r = math.radians(tilt), math.radians(rot)
    tx, tz = math.tan(t) * math.cos(r), math.tan(t) * math.sin(r)

    # components: (name, {material: Pearson}, {material: (sx, sz)}, weight rule)
    def lateral(stp, sn):
        return (math.sqrt(stp ** 2 * math.cos(r) ** 2 + sn ** 2 * math.sin(r) ** 2),
                math.sqrt(stp ** 2 * math.sin(r) ** 2 + sn ** 2 * math.cos(r) ** 2))

    def single_set(gauss):
        P, S = {}, {}
        for m in materials:
            mm = m if m in MAT_CODE else "nitride"
            rp, sig, gam, kurt, stp, sn = moments(ion, mm, energy, tilt)
            if gauss:
                gam, kurt = 0.0, 3.0
            P[m], S[m] = Pearson(rp, sig, gam, kurt), lateral(stp, sn)
        return P, S

    if model == "dualpearson":
        # the tables are indexed by the implant's full dose (channeling depends on the
        # damage of the whole implant), not by one rotation's share
        comps2, ratio = dual_lookup(ION_NAME[ion], energy, total_dose or dose, tilt, rot)
        Ps, Ss = single_set(False)
        sets = []
        for k in range(2):
            P, S = dict(Ps), dict(Ss)
            if "silicon" in materials:
                rp, sig, gam, kurt, stp, sn = moments(ion, "silicon", energy, tilt, dual_comp=comps2[k])
                P["silicon"], S["silicon"] = Pearson(rp, sig, gam, kurt), lateral(stp, sn)
            sets.append((P, S))
        sets.append((Ps, Ss))  # amorphous (dechanneled) fraction
        log(f"process3d: dual Pearson {ratio:.4g} main / {1 - ratio:.4g} channeling")
    else:
        sets = [single_set(model == "gauss")]
        ratio = None

    # sampling of the slanted rays: every sheared column, levels from the highest surface
    H = stack.surface()
    y_if = stack.interfaces()
    reach = max(P.maxz + P.rp for P_, _ in sets for P in P_.values())
    ytop = float(H.min())
    ybot = min(float(H.max()) + reach, stack.y_bottom)
    if dy is None:
        rp_min = min(P.rp for P_, _ in sets for P in P_.values())
        dy = min(0.002, max(5e-4, rp_min / 40))
        dy = max(dy, (ybot - ytop) / 2500)            # memory cap
    nlev = int(math.ceil((ybot - ytop) / dy))
    lev = ytop + dy * np.arange(nlev + 1)          # level boundaries
    ymid = 0.5 * (lev[:-1] + lev[1:])
    xc, zc = stack.xc, stack.zc
    mat_names = materials
    mat_id = {m: i for i, m in enumerate(mat_names)}
    layer_mat = [mat_id.get(like(l.material), -1) for l in stack.layers]
    # the real column each sheared ray is in at each level
    xr = np.clip(xc[:, None] + tx * ymid[None, :], stack.xe[0], stack.xe[-1] - 1e-12)
    zr = np.clip(zc[:, None] + tz * ymid[None, :], stack.ze[0], stack.ze[-1] - 1e-12)
    ixr = np.clip(np.searchsorted(stack.xe, xr, side="right") - 1, 0, nx - 1)   # (nx, nlev)
    izr = np.clip(np.searchsorted(stack.ze, zr, side="right") - 1, 0, nz - 1)   # (nz, nlev)
    Lk = np.full((nx, nz, nlev), -1, np.int16)    # layer index at each level, -1 gas
    for k in range(len(stack.layers)):
        if layer_mat[k] < 0:
            continue                              # a gap under an overhang stops nothing
        top = y_if[k + 1][ixr[:, None, :], izr[None, :, :]]
        bot = y_if[k][ixr[:, None, :], izr[None, :, :]]
        Lk[(ymid[None, None, :] > top) & (ymid[None, None, :] <= bot)] = k

    out = np.zeros((len(mat_names), nx, nz, nlev), np.float32)   # cm^-3 per material channel
    dxw, dzw = np.diff(stack.xe), np.diff(stack.ze)
    cell_w = (dxw[:, None, None] * dzw[None, :, None]).astype(np.float32)
    for ci, (P, S) in enumerate(sets):
        comp = np.zeros_like(out)
        cache = {}
        for ix in range(nx):
            for iz in range(nz):
                col = Lk[ix, iz]
                change = np.nonzero(col[1:] != col[:-1])[0] + 1
                if col[0] >= 0:
                    change = np.concatenate([[0], change])
                # exact boundary of each run: the top of its layer in the real column the
                # ray is in, when that lies between the two sampled levels
                runs, yb = [], []
                for b in change:
                    k = int(col[b])
                    if k < 0:
                        if runs and runs[-1] != GAS:
                            # the ray leaves through a side wall into gas: a gap it crosses
                            # without stopping (it may re-enter a lower corner)
                            runs.append(GAS)
                            yb.append(float(lev[b]))
                        continue
                    y = float(y_if[k + 1][ixr[ix, b], izr[iz, b]])
                    lo_ = ymid[b - 1] if b > 0 else lev[0]
                    if not (lo_ <= y <= ymid[b]):
                        y = float(lev[b])
                    if runs and runs[-1] == layer_mat[k]:
                        continue
                    runs.append(layer_mat[k])
                    yb.append(y)
                if runs and runs[-1] == GAS:
                    runs.pop()                         # trailing gas: the ray has left
                if not runs:
                    continue
                if len(yb) == len(runs):
                    yb.append(float(lev[-1]))
                yb = yb[:len(runs) + 1]
                key = (tuple(runs), tuple(np.round(yb, 9)))
                prof = cache.get(key)
                if prof is None:
                    prof = cache[key] = _chain(runs, yb, P, mat_names, lev, dose, ion, energy,
                                               tilt, ci, ratio, dechannel)
                for m, (j0, j1, v) in prof.items():
                    comp[m, ix, iz, j0:j1] += v
        # lateral straggle: separable blur per material channel in the sheared plane, with
        # this component's own spreads (dual Pearson: channeling straggle differs)
        for mi, m in enumerate(mat_names):
            lo, hi = _level_band(comp[mi])
            if lo >= hi:
                continue
            sx, sz = S[m]
            Kx = _blur_matrix(stack.xe, sx).astype(np.float32)
            Kz = _blur_matrix(stack.ze, sz).astype(np.float32)
            a = comp[mi][:, :, lo:hi] * cell_w                 # dose per column-level
            a = (Kx @ a.reshape(nx, -1)).reshape(nx, nz, -1)
            a = np.matmul(Kz[None, :, :], a)                     # (nx, nz, band)
            out[mi][:, :, lo:hi] += a / cell_w
        del comp

    # unshear into the real columns: real column (x, z) at level y reads sheared
    # (x - tx y, z - tz y); bilinear, so each material channel is renormalised to its
    # sheared dose (interpolation error only)
    cell_a = (dxw[:, None] * dzw[None, :])[:, :, None]
    if tx != 0 or tz != 0:
        fx = np.interp(xc[:, None] - tx * ymid[None, :], xc, np.arange(nx))    # (nx, nlev)
        fz = np.interp(zc[:, None] - tz * ymid[None, :], zc, np.arange(nz))    # (nz, nlev)
        i0, k0 = np.floor(fx).astype(int), np.floor(fz).astype(int)
        i1, k1 = np.minimum(i0 + 1, nx - 1), np.minimum(k0 + 1, nz - 1)
        wx = (fx - i0).astype(np.float32)[:, None, :]
        wz = (fz - k0).astype(np.float32)[None, :, :]
        L = np.arange(nlev)[None, None, :]
        Kall, Iall = np.arange(nz)[None, :, None], np.arange(nx)[:, None, None]
        I0, I1, K0, K1 = i0[:, None, :], i1[:, None, :], k0[None, :, :], k1[None, :, :]
        for mi in range(len(mat_names)):
            o = out[mi]
            lo, hi = _level_band(o)
            if lo >= hi:
                continue
            ob = o[:, :, lo:hi]
            sheared = float((ob * cell_a).sum())
            # bilinear, separable: x weights depend on (x, level), z weights on (z, level);
            # levels outside the band of this channel are zero before and after
            Lb = L[:, :, lo:hi] - lo
            t = (1 - wx[:, :, lo:hi]) * ob[I0[:, :, lo:hi], Kall, Lb] \
                + wx[:, :, lo:hi] * ob[I1[:, :, lo:hi], Kall, Lb]
            u = (1 - wz[:, :, lo:hi]) * t[Iall, K0[:, :, lo:hi], Lb] \
                + wz[:, :, lo:hi] * t[Iall, K1[:, :, lo:hi], Lb]
            del t
            got_m = float((u * cell_a).sum())
            o[:, :, lo:hi] = u * (sheared / got_m) if got_m > 0 else u

    # occupancy of every material in every (column, level) of the real geometry
    occ = np.zeros((len(mat_names), nx, nz, nlev), np.float32)
    for k, l in enumerate(stack.layers):
        if layer_mat[k] < 0:
            continue
        lo_ = np.maximum(y_if[k + 1][:, :, None], lev[None, None, :-1])
        hi_ = np.minimum(y_if[k][:, :, None], lev[None, None, 1:])
        occ[layer_mat[k]] += np.clip(hi_ - lo_, 0.0, None) / dy
    # lateral spill: dose of material m blurred into a level of a column that holds no m
    # (beside a gate, under a raised neighbour) goes to the solid that is there, in
    # proportion to its share of the level; into gas it has left the wafer
    solid = occ.sum(0)
    for mi in range(len(mat_names)):
        stray = np.where(occ[mi] <= 1e-6, out[mi], 0.0)
        if not stray.any():
            continue
        out[mi] -= stray
        share = np.where(solid > 1e-6, stray / np.maximum(solid, 1e-6), 0.0)
        for mj in range(len(mat_names)):
            if mj != mi:
                out[mj] += share * occ[mj]
    del occ, solid

    added = np.zeros(mesh.n)
    nzc = nz
    hcell = mesh.h
    for mi, m in enumerate(mat_names):
        if m == "photoresist" or not out[mi].any():
            continue
        is_m = mesh.mat == m
        if not is_m.any():
            continue
        cols = np.unique(mesh.col[is_m])
        mlayers = [k for k, l in enumerate(stack.layers) if like(l.material) == m]
        for c in cols:
            ix, iz = divmod(int(c), nzc)
            prof = out[mi][ix, iz]
            if not prof.any():
                continue
            cum = np.concatenate([[0.0], np.cumsum(prof) * dy])
            # occupancy of material m above y in this column: a level that straddles an
            # interface puts its dose of m only where m is
            tops = np.array([y_if[k + 1][ix, iz] for k in mlayers])
            bots = np.array([y_if[k][ix, iz] for k in mlayers])

            def occ_above(y):
                y = np.asarray(y, float)[..., None]
                return np.clip(np.minimum(y, bots) - tops, 0.0, None).sum(-1)
            o_lev = occ_above(lev)
            # levels without m carry no dose of m now (spill moved above); drop them so
            # the occupancy is strictly increasing for the interpolation
            keep = np.concatenate([[True], np.diff(o_lev) > 1e-12])
            sel = np.arange(mesh.start[c], mesh.start[c + 1])
            sel = sel[is_m[sel]]
            a = np.interp(occ_above(mesh.y0[sel]), o_lev[keep], cum[keep])
            b = np.interp(occ_above(mesh.y1[sel]), o_lev[keep], cum[keep])
            added[sel] += (b - a) / hcell[sel]
    vol = mesh.volume()
    field += added
    area = float(np.diff(stack.xe).sum() * np.diff(stack.ze).sum())
    kept = float((added * vol).sum()) * 1e-4 / area   # cm^-3 um -> cm^-2
    log(f"process3d: implant {ion} {dose:.3g} cm-2 {energy:g} keV tilt {tilt:g} rot {rot:g}: "
        f"{kept:.4g} cm-2 kept per window area")
    return kept


def _chain(runs, yb, P, mat_names, lev, dose, ion, energy, tilt, comp, ratio, dechannel=True):
    """The SUPREM equivalent-depth chain along one ray with exact layer boundaries yb
    (absolute y, len(runs) + 1). Returns {material index: (j0, j1, cm^-3 level averages)}."""
    dy = lev[1] - lev[0]
    if ratio is None:
        w = 1.0
    else:
        cos_t = max(math.cos(math.radians(tilt)), 1e-9)
        segs = [(mat_names[m], (yb[i + 1] - yb[i]) / cos_t) for i, m in enumerate(runs)
                if m != GAS]
        f = dechannel_survival(ion, energy, tilt, segs) if dechannel else 1.0
        w = (f * ratio, f * (1 - ratio), 1.0 - f)[comp]
    col_dose = dose * w
    out = {}
    if col_dose <= 0:
        return out
    y0 = yb[0]
    dosofar, bias, gap = 0.0, 0.0, 0.0
    for i, m in enumerate(runs):
        if dosofar > col_dose:
            break
        if m == GAS:
            gap += yb[i + 1] - yb[i]           # crossed without stopping
            continue
        p = P[mat_names[m]]
        if not p.area > 0:
            continue                       # degenerate moments: no profile in m
        top = yb[i] - y0
        if dosofar != 0.0:
            bias = top - p.zeqv(dosofar / col_dose)
        else:
            bias = gap
        j0 = max(int((yb[i] - lev[0]) / dy), 0)
        j1 = min(int(math.ceil((yb[i + 1] - lev[0]) / dy)), len(lev) - 1)
        if j1 <= j0:
            continue
        e = np.clip(lev[j0:j1 + 1], yb[i], yb[i + 1]) - y0 - bias
        q = p.cum(e)
        add = col_dose * np.diff(q) / p.area / dy * 1e4      # cm^-2 per um -> cm^-3
        if m in out:
            a0, a1, v = out[m]
            lo, hi = min(a0, j0), max(a1, j1)
            vv = np.zeros(hi - lo)
            vv[a0 - lo:a1 - lo] += v
            vv[j0 - lo:j1 - lo] += add
            out[m] = (lo, hi, vv)
        else:
            out[m] = (j0, j1, add)
        dosofar += col_dose * (q[-1] - q[0]) / p.area
    return out
