"""SUPREM-IV model cards (modelrc, .mod files, deck cards) for the 3D engine.

Cards are applied in order, as SUPREM does: modelrc first, then every model card of the
deck when the deck reaches it. Values keep SUPREM's units (cm, eV, cm^2/s).
"""
from __future__ import annotations

import math
import re
import shlex
from pathlib import Path

from .implant import data_file

KB = 8.617e-5  # eV/K, as SUPREM's kb

MATS = ("silicon", "oxide", "oxynitride", "nitride", "poly", "photoresist", "aluminum", "gaas",
        "titanium", "tisi2", "molybdenum")
SPECIES = ("boron", "phosphorus", "arsenic", "antimony", "interst", "vacancy", "gold",
           "indium", "germanium", "carbon", "generic", "trap", "beryllium", "magnesium",
           "selenium", "tin", "zinc", "cesium", "gallium", "fluorine")


def _mat(word: str):
    w = word.lower().lstrip("/")
    if len(w) < 2:
        return None                 # a one-letter word names no material
    if w in ("gas", "ambient"):
        return "gas"
    if w.startswith("oxyn"):
        return "oxynitride"
    hits = [m for m in MATS if m.startswith(w[:5]) or w.startswith(m[:5])]
    return hits[0] if hits else None


class Models:
    def __init__(self, modelrc: Path | None = None):
        self.bulk: dict = {}      # (species, material) -> {param: value}
        self.pair: dict = {}      # (species, material, other) -> {param: value}
        self.ss: dict = {}        # species -> [(T_K, conc)]
        self.material: dict = {}  # material -> {param: value}
        self.oxide: list = []     # raw oxide cards (oxidation emulation reads them)
        path = modelrc or data_file("modelrc", ("SUP4MODELRC",))
        for line in Path(path).read_text().splitlines():
            self.card(line)

    def card(self, line: str):
        line = line.split("#", 1)[0].strip().rstrip(";")
        if not line:
            return
        line = re.sub(r"\s*=\s*", "=", line)   # SUPREM accepts `key = value`
        try:
            words = shlex.split(line)
        except ValueError:
            words = line.split()
        cmd = words[0].lower()
        mats, params, flags = [], {}, set()
        for w in words[1:]:
            if "=" in w:
                k, v = w.split("=", 1)
                params[k.lower()] = v
            elif w.startswith("/"):
                mats.append(("other", _mat(w)))
            elif _mat(w):
                mats.append(("mat", _mat(w)))
            else:
                flags.add(w.lower())
        if cmd == "oxide" and not any(m for _, m in mats if m != "oxide"):
            self.oxide.append((flags, {k: v for k, v in params.items()}, [m for _, m in mats]))
            return
        if cmd == "material":
            for _, m in mats:
                self.material.setdefault(m, {}).update(_floats(params))
            return
        species = next((s for s in SPECIES if s.startswith(cmd[:5])), None)
        if species is None:
            return
        if "ss.clear" in flags:
            self.ss[species] = []
        if "ss.temp" in params and "ss.conc" in params:
            T_ss = float(params["ss.temp"]) + 273.0
            tab = [e for e in self.ss.get(species, []) if abs(e[0] - T_ss) > 1e-9]
            self.ss[species] = tab + [(T_ss, float(params["ss.conc"]))]   # redefinition replaces
        vals = _floats(params)
        mat = next((m for kind, m in mats if kind == "mat"), None)
        other = next((m for kind, m in mats if kind == "other"), None)
        if mat and other:
            p = self.pair.setdefault((species, mat, other), {})
            p.update(vals)
        elif mat:
            self.bulk.setdefault((species, mat), {}).update(vals)

    # ----------------------------------------------------------- evaluated
    def ni(self, material, T):
        p = self.material.get(material, {})
        return p.get("ni.0", 1.0) * T ** p.get("ni.pow", 0.0) * math.exp(-p.get("ni.e", 0.0) / (KB * T))

    def diff_terms(self, species, material, T):
        """{power of n/ni: D (cm^2/s)} with interstitial + vacancy parts summed, and Fi."""
        p = self.bulk.get((species, material), {})
        terms = {}
        for name, power in (("x", 0), ("m", 1), ("mm", 2), ("p", -1), ("pp", -2)):
            d = 0.0
            for kind in ("i", "v"):
                d0 = p.get(f"d{kind}{name}.0", 0.0)
                if d0:
                    d += d0 * math.exp(-p.get(f"d{kind}{name}.e", 0.0) / (KB * T))
            if d:
                terms[power] = d
        return terms, p.get("fi", None)

    def diff_terms_iv(self, species, material, T):
        """({power: D_I}, {power: D_V}) cm^2/s: the interstitial and vacancy parts of every
        charge state kept apart (OED scales them by C_I/C_I* and C_V/C_V*)."""
        p = self.bulk.get((species, material), {})
        out = ({}, {})
        for name, power in (("x", 0), ("m", 1), ("mm", 2), ("p", -1), ("pp", -2)):
            for side, kind in enumerate(("i", "v")):
                d0 = p.get(f"d{kind}{name}.0", 0.0)
                if d0:
                    out[side][power] = d0 * math.exp(-p.get(f"d{kind}{name}.e", 0.0) / (KB * T))
        return out

    def interstitial_fraction(self, species, material, T):
        """Fraction of the diffusivity through interstitials (Fi, else the I/V split)."""
        p = self.bulk.get((species, material), {})
        if "fi" in p:
            return p["fi"]
        di = dv = 0.0
        for name in ("x", "m", "mm", "p", "pp"):
            for kind in ("i", "v"):
                d0 = p.get(f"d{kind}{name}.0", 0.0)
                if d0:
                    d = d0 * math.exp(-p.get(f"d{kind}{name}.e", 0.0) / (KB * T))
                    if kind == "i":
                        di += d
                    else:
                        dv += d
        return di / (di + dv) if di + dv > 0 else 0.5

    def segregation(self, species, a, b, T):
        """(m, h) for flux a->b = h (C_a - C_b / m), as SUPREM's Ptboundary.

        A card `species A /B Seg.0=..` sets Seg(B, A); Seg(A, B) is its inverse; Trn is
        symmetric. Seg and Trn are looked up independently in either card order, so a
        deck that sets Trn on `/A B` keeps the Seg of `A /B`. Returns (None, 0) when no
        data (no transport)."""
        ba, ab = self.pair.get((species, b, a), {}), self.pair.get((species, a, b), {})
        if "seg.0" in ba:
            m = ba["seg.0"] * math.exp(-ba.get("seg.e", 0.0) / (KB * T))
        elif "seg.0" in ab:
            s = ab["seg.0"] * math.exp(-ab.get("seg.e", 0.0) / (KB * T))
            m = 1.0 / s if s > 0 else 0.0
        else:
            return None, 0.0
        q = ba if "trn.0" in ba else ab
        trn = q.get("trn.0", 0.0) * math.exp(-q.get("trn.e", 0.0) / (KB * T))
        if not m > 0:
            return None, 0.0
        return m, math.sqrt(m) * trn

    def solid_solubility(self, species, T):
        tab = sorted(self.ss.get(species, []))
        if not tab:
            return None
        Ts = [t for t, _ in tab]
        cs = [c for _, c in tab]
        if T <= Ts[0]:
            return cs[0] * (cs[1] / cs[0]) ** ((T - Ts[0]) / (Ts[1] - Ts[0])) if len(cs) > 1 else cs[0]
        if T >= Ts[-1]:
            return cs[-1] * (cs[-2] / cs[-1]) ** ((T - Ts[-1]) / (Ts[-2] - Ts[-1])) if len(cs) > 1 else cs[-1]
        for k in range(1, len(Ts)):
            if T <= Ts[k]:
                w = (T - Ts[k - 1]) / (Ts[k] - Ts[k - 1])
                return cs[k - 1] + w * (cs[k] - cs[k - 1])


    def pair_value(self, species, a, b, name, T, default=0.0):
        """name.0 exp(-name.E / kT) of an interface card (either order), or `name` itself."""
        for key in ((species, a, b), (species, b, a)):
            q = self.pair.get(key)
            if q and (name + ".0") in q:
                return q[name + ".0"] * math.exp(-q.get(name + ".e", 0.0) / (KB * T))
            if q and name in q:
                return q[name]
        return default

    def bulk_value(self, species, material, name, T, default=0.0):
        q = self.bulk.get((species, material), {})
        if (name + ".0") in q:
            return q[name + ".0"] * math.exp(-q.get(name + ".e", 0.0) / (KB * T))
        return q.get(name, default)

    # ------------------------------------------------------------- oxidation
    def native_oxide(self) -> float:
        """SUPREM's native oxide thickness (um): the last `oxide initial=` card."""
        t = 0.0
        for _, params, _ in self.oxide:
            if "initial" in params:
                t = float(params["initial"])
        return t

    def oxide_rates(self, ambient: str, orient: int, T: float, material="silicon"):
        """(B um^2/s, B/A um/s, thin C um/s, thin L um) from SUPREM's oxide cards."""
        wet = ambient in ("weto2", "steam", "h2o")
        gen, by_orient = {}, {}
        for flags, params, _ in self.oxide:
            if ("wet" in flags and wet) or ("dry" in flags and not wet) or not ({"wet", "dry"} & flags):
                o = params.get("orient")
                vals = _floats(params)
                if o is None:
                    gen.update(vals)
                else:
                    by_orient.setdefault(int(float(o)), {}).update(vals)
        Tc = T - 273.0

        o111 = dict(gen)
        o111.update(by_orient.get(111, {}))

        def arr(prefix, brk):
            lo = (o111.get(prefix + ".l.0"), o111.get(prefix + ".l.e"))
            hi = (o111.get(prefix + ".h.0"), o111.get(prefix + ".h.e"))
            if lo[0] is None:
                lo = hi
            use = hi if Tc >= o111.get(brk, 0.0) else lo
            return use[0] * math.exp(-use[1] / (KB * T))

        B = arr("par", "p.break")
        lo = (o111.get("lin.l.0"), o111.get("lin.l.e"))
        hi = (o111.get("lin.h.0"), o111.get("lin.h.e"))
        if lo[0] is None:
            lo = hi
        use = hi if Tc >= o111.get("l.break", 0.0) else lo
        BA = use[0] * math.exp(-use[1] / (KB * T))
        orient_eff = 111 if material == "poly" else orient
        fac = by_orient.get(orient_eff, {}).get("ori.fac", 1.0) / by_orient.get(111, {}).get("ori.fac", 1.0)
        BA *= fac
        # thin-oxide parameters: orientation-independent cards, then the orientation's
        # (poly uses <111>)
        thin = {k: v for k, v in gen.items() if k.startswith("thinox")}
        thin.update(by_orient.get(orient_eff, {}))
        C = thin.get("thinox.0", 0.0) * math.exp(-thin.get("thinox.e", 0.0) / (KB * T)) if not wet else 0.0
        L = thin.get("thinox.l", 1.0)
        return B / 60.0, BA / 60.0, C / 60.0, L


def _floats(params):
    out = {}
    for k, v in params.items():
        try:
            out[k] = float(v)
        except ValueError:
            pass
    return out
